# SPDX-License-Identifier: GPL-3.0-or-later
"""Big Remote Play inside the launcher: private networks and QR codes.

The network logic is Big Remote Play's own GTK-free backend (installed by the
big-remote-play package in /usr/lib/big-remote-play): VPNAccountManager runs
every Tailscale/ZeroTier command with fixed argv, extracts the sign-in link
and judges the daemon's real state; private_network.tailscale.parse_status
reads ``tailscale status --json``; utils.qr draws QR codes. Nothing of it is
copied here (docs/remote-play/04-ARCHITECTURE.md).

Every command runs on a worker thread and its result is applied on the GUI
thread through a queued signal: the interface never waits for a VPN client.
Services are started only when the person asks; nothing runs at boot unless
they turned it on.
"""
from __future__ import annotations

import json
import shutil
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QCoreApplication, QObject, Qt, Signal, Slot

BRP_DIR = Path("/usr/lib/big-remote-play")


def load_backend(path: Path = BRP_DIR):
    """(vpn_accounts, tailscale, qr) modules of Big Remote Play, or None."""
    if path.is_dir() and str(path) not in sys.path:
        sys.path.append(str(path))      # after the launcher's own modules
    try:
        from big_remote_play.private_network import tailscale  # type: ignore
        from big_remote_play.utils import qr, vpn_accounts  # type: ignore
    except (ImportError, SyntaxError):  # not installed, or an incompatible version
        return None
    return vpn_accounts, tailscale, qr


def notice(code: str) -> str:
    """Translated text of a result code (literal strings, for lupdate)."""
    return {
        "tailscale:connected": QCoreApplication.translate("RemotePlay", "Tailscale connected: this console is on your private network"),
        "tailscale:not-connected": QCoreApplication.translate("RemotePlay", "Tailscale did not finish connecting. Scan the code again to sign in."),
        "tailscale:start-failed": QCoreApplication.translate("RemotePlay", "Could not turn Tailscale on"),
        "tailscale:stop-failed": QCoreApplication.translate("RemotePlay", "Could not turn Tailscale off"),
        "zerotier:joined": QCoreApplication.translate("RemotePlay", "Joined the ZeroTier network. Its administrator may still need to approve this console."),
        "zerotier:join-failed": QCoreApplication.translate("RemotePlay", "Could not join the ZeroTier network"),
        "zerotier:invalid-id": QCoreApplication.translate("RemotePlay", "A ZeroTier network ID has 16 characters (0-9, a-f)"),
        "zerotier:start-failed": QCoreApplication.translate("RemotePlay", "Could not turn ZeroTier on"),
        "zerotier:stop-failed": QCoreApplication.translate("RemotePlay", "Could not turn ZeroTier off"),
        "auth:failed": QCoreApplication.translate("RemotePlay", "The action failed. If the password was wrong, try again."),
    }.get(code, code)


def qr_svg(matrix: list[list[bool]], quiet: int = 4) -> str:
    """A crisp SVG of a QR matrix: black modules on white with the quiet zone
    the standard asks for (no effects: a TV across the room must read it)."""
    n = len(matrix)
    size = n + 2 * quiet
    path = "".join(f"M{x + quiet},{y + quiet}h1v1h-1z" for y, row in enumerate(matrix)
                   for x, dark in enumerate(row) if dark)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" shape-rendering="crispEdges">'
            f'<rect width="{size}" height="{size}" fill="#fff"/><path d="{path}" fill="#000"/></svg>')


def tailscale_view(status: Any, installed: bool, running: bool) -> dict:
    """What the interface shows for Tailscale (from a ProviderStatus)."""
    out = {"installed": installed, "running": running, "state": "off" if not running else "unknown",
           "address": "", "name": "", "network": "", "account": "", "peers": [], "authUrl": ""}
    if not installed:
        out["state"] = "missing"
        return out
    if status is None or not running:
        return out
    state = getattr(status.state, "value", str(status.state))
    out.update(state=state, network=status.network_name, account=status.account, authUrl=status.auth_url)
    if status.self_device is not None:
        out["address"] = next(iter(status.self_device.addresses), "")
        out["name"] = status.self_device.dns_name or status.self_device.name
    out["peers"] = [{"name": p.name, "address": next(iter(p.addresses), ""), "online": bool(p.online), "os": p.os}
                    for p in status.peers][:24]
    return out


def zerotier_view(networks: Any, node: Any, installed: bool, running: bool) -> dict:
    out = {"installed": installed, "running": running, "state": "missing" if not installed else
           ("off" if not running else "on"), "node": "", "online": False, "networks": [], "error": ""}
    if not installed or not running:
        return out
    if node is not None:
        out["node"] = getattr(node, "address", "") or ""
        out["online"] = bool(getattr(node, "online", False))
    if networks is not None:
        out["error"] = getattr(networks, "error", "") or ""
        for n in getattr(networks, "networks", ()) or ():
            out["networks"].append({
                "id": n.network_id, "name": n.display_name, "status": n.status,
                "ready": bool(n.ready), "waiting": bool(n.awaiting_authorization),
                "addresses": list(getattr(n, "assigned_addresses", ()) or ())})
    return out


# Programs Big Remote Play may run through pkexec. In the game mode there is
# no PolicyKit agent to ask for the password, so the launcher asks for the
# administrator password itself (TV keyboard) and runs the same argv through
# sudo; nothing is allowed without that password (no blanket rule).
PRIVILEGED_PROGRAMS = frozenset({
    "/usr/bin/tailscale", "/usr/bin/zerotier-cli", "/usr/sbin/zerotier-cli", "/usr/bin/cat",
    "/usr/share/big-remote-play/scripts/vpn-service-helper.sh", "/usr/bin/systemctl"})
NEEDS_PASSWORD = 126


class PrivilegedRunner:
    """Runner for VPNAccountManager: ordinary commands as they are. ``pkexec
    PROGRAM ARGS`` is first tried as is, without an agent: Big ForlinxOS'
    PolicyKit rule (50-bigforlinx-remoteplay.rules) allows exactly these
    commands to the person at the console. When PolicyKit refuses (no rule,
    another argv), the same argv runs as ``sudo -S -k -- PROGRAM ARGS`` with
    the administrator password on stdin, only while a password was given for
    the current operation."""

    def __init__(self, run=None) -> None:
        import subprocess
        self._subprocess = subprocess
        self._run = run or subprocess.run
        self.password: str | None = None
        self.asked = False                       # a privileged command was refused for lack of a password

    def __call__(self, argv, *, timeout: float = 15.0):
        argv = list(argv)
        stdin = None
        if argv[:1] == ["pkexec"]:
            program = argv[1] if len(argv) > 1 else ""
            if program not in PRIVILEGED_PROGRAMS:
                return _Result(2, "", "program not allowed")
            if self.password is None:
                tried = self._try_pkexec(argv, timeout)
                if tried is not None:
                    return tried
                self.asked = True
                return _Result(NEEDS_PASSWORD, "", "administrator password required")
            argv = ["sudo", "-S", "-k", "-p", "", "--", *argv[1:]]
            stdin = self.password + "\n"
        try:
            r = self._run(argv, input=stdin, capture_output=True, text=True, timeout=timeout, check=False)
        except (OSError, self._subprocess.SubprocessError) as error:
            return _Result(127, "", str(error))
        return _Result(r.returncode, r.stdout or "", r.stderr or "")


    def _try_pkexec(self, argv, timeout):
        """The command through PolicyKit without asking anything; None when
        PolicyKit did not authorize it (126: refused, 127: no agent/no rule)."""
        try:
            r = self._run(["pkexec", "--disable-internal-agent", *argv[1:]], input=None, capture_output=True,
                          text=True, timeout=timeout, check=False)
        except (OSError, self._subprocess.SubprocessError):
            return None
        if r.returncode in (126, 127) and not (r.stdout or "").strip():
            return None
        return _Result(r.returncode, r.stdout or "", r.stderr or "")


class _Result:
    def __init__(self, returncode: int, stdout: str, stderr: str) -> None:
        self.returncode, self.stdout, self.stderr = returncode, stdout, stderr


class RemotePlay(QObject):
    changed = Signal()
    message = Signal(str, str)                  # kind, text (shown as a toast)
    _done = Signal(object)                      # worker result -> GUI thread

    def __init__(self, parent: QObject | None = None, backend=None, manager=None,
                 runner: Callable[..., Any] | None = None, which=shutil.which) -> None:
        super().__init__(parent)
        self._backend = backend if backend is not None else load_backend()
        self._which = which
        self._manager = manager
        self._priv = runner if isinstance(runner, PrivilegedRunner) else PrivilegedRunner(runner)
        if self._manager is None and self._backend is not None:
            vpn_accounts = self._backend[0]
            self._manager = vpn_accounts.VPNAccountManager(runner=self._priv)
        self._tailscale: dict = tailscale_view(None, bool(which("tailscale")), False)
        self._zerotier: dict = zerotier_view(None, None, bool(which("zerotier-cli")), False)
        self._busy = ""                         # "", "tailscale", "zerotier"
        self._needs_password = False
        self._pending = None                    # (job, busy) waiting for the password
        self._auth_url = ""
        self._lock = threading.Lock()
        self._done.connect(self._apply, Qt.ConnectionType.QueuedConnection)

    # -- properties ----------------------------------------------------------
    @Property(bool, constant=True)
    def available(self) -> bool:
        return self._backend is not None

    @Property("QVariantMap", notify=changed)
    def tailscale(self) -> dict:
        return dict(self._tailscale, authUrl=self._auth_url or self._tailscale.get("authUrl", ""))

    @Property("QVariantMap", notify=changed)
    def zerotier(self) -> dict:
        return self._zerotier

    @Property(str, notify=changed)
    def busy(self) -> str:
        return self._busy

    @Property(bool, notify=changed)
    def needsPassword(self) -> bool:
        """The last action stopped at a privileged step: ask the administrator
        password and call retryWithPassword()."""
        return self._needs_password

    @Slot(str)
    def retryWithPassword(self, password: str) -> None:
        if not self._pending or not password:
            return
        job, busy = self._pending
        self._pending = None
        self._needs_password = False
        self._priv.password = password
        self._start(busy, job)

    @Slot()
    def cancelPassword(self) -> None:
        self._pending = None
        self._needs_password = False
        self.changed.emit()

    # -- QR ------------------------------------------------------------------
    @Slot(str, result=str)
    def qrImage(self, text: str) -> str:
        """data: URL of a QR code for an Image (empty when it cannot be drawn)."""
        if not text or self._backend is None:
            return ""
        try:
            matrix = self._backend[2].encode(text)
        except ValueError:                      # QrTooLong: more than a QR version 10 holds
            return ""
        from urllib.parse import quote
        return "data:image/svg+xml;utf8," + quote(qr_svg(matrix))

    # -- worker plumbing -----------------------------------------------------
    def _start(self, busy: str, job: Callable[[], dict]) -> bool:
        with self._lock:
            if self._busy:
                return False
            self._busy = busy
        self.changed.emit()

        def run() -> None:
            self._priv.asked = False
            try:
                result = job()
            except Exception as error:  # noqa: BLE001 - a VPN failure must never take the launcher down
                result = {"error": str(error)}
            finally:
                wrong = self._priv.password is not None and result.get("toast", ("", ""))[0] == "error"
                self._priv.password = None      # held only for this operation
            if self._priv.asked:
                result["needs_password"] = (job, busy)
                result.pop("toast", None)
            elif wrong:
                result["toast"] = ("error", "auth:failed")
            self._done.emit(result)
        threading.Thread(target=run, name=f"remoteplay-{busy}", daemon=True).start()
        return True

    @Slot(object)
    def _apply(self, result: dict) -> None:
        with self._lock:
            self._busy = ""
        if "tailscale" in result:
            self._tailscale = result["tailscale"]
            if self._tailscale.get("state") == "connected":
                self._auth_url = ""
        if "zerotier" in result:
            self._zerotier = result["zerotier"]
        if result.get("needs_password"):
            self._pending = result["needs_password"]
            self._needs_password = True
        if result.get("toast"):
            kind, code = result["toast"]
            self.message.emit(kind, notice(code))
        elif result.get("error"):
            self.message.emit("error", result["error"])
        self.changed.emit()

    def _set_auth_url(self, url: str) -> None:   # called from the worker
        self._auth_url = url
        self._done.emit({})                          # refresh the QR on screen; busy stays

    # -- status ----------------------------------------------------------------
    def _service_active(self, unit: str) -> bool:
        result = self._manager._run(["systemctl", "is-active", "--quiet", unit], timeout=10)
        return result.returncode == 0

    def _tailscale_status(self) -> dict:
        installed = bool(self._which("tailscale"))
        running = installed and self._service_active("tailscaled")
        status = None
        if running:
            raw = self._manager._run(["tailscale", "status", "--json"], timeout=15)
            if raw.stdout.strip():
                status = self._backend[1].parse_status(raw.stdout)
        return tailscale_view(status, installed, running)

    def _zerotier_status(self) -> dict:
        installed = bool(self._which("zerotier-cli"))
        running = installed and self._service_active("zerotier-one")
        networks = node = None
        if running:
            # never privileged here: a status refresh must not ask for a password
            networks = self._manager.list_zerotier_networks(allow_privileged=False)
            node = self._zerotier_node()
        view = zerotier_view(networks, node, installed, running)
        view["needsAccess"] = bool(networks is not None and getattr(networks, "needs_privilege", False))
        return view

    def _zerotier_node(self):
        raw, _priv = self._manager._run_zerotier(["-j", "info"], timeout=15, allow_privileged=False)
        try:
            data = json.loads(raw.stdout) if raw.returncode == 0 else {}
        except ValueError:
            data = {}
        vpn_accounts = self._backend[0]
        return vpn_accounts.ZeroTierNode(str(data.get("address") or ""), online=bool(data.get("online")),
                                         version=str(data.get("version") or ""))

    @Slot()
    def refresh(self) -> None:
        if self._manager is None:
            return
        self._start("status", lambda: {"tailscale": self._tailscale_status(), "zerotier": self._zerotier_status()})

    # -- Tailscale ---------------------------------------------------------------
    @Slot()
    def tailscaleConnect(self) -> None:
        """Turn the service on, sign in through a QR code (the official sign-in
        page opens on the phone; no credentials are typed here) and wait until
        the daemon reports Running."""
        if self._manager is None:
            return

        def job() -> dict:
            start = self._manager.start_service("tailscaled")
            if start.returncode != 0:
                return {"tailscale": self._tailscale_status(),
                        "toast": ("error", "tailscale:start-failed")}
            conn = self._manager.connect_tailscale(on_auth_url=self._set_auth_url, timeout=600)
            ok = bool(conn.connected)
            return {"tailscale": self._tailscale_status(),
                    "toast": ("ok", "tailscale:connected") if ok else ("warn", "tailscale:not-connected")}
        self._start("tailscale", job)

    @Slot()
    def tailscalePause(self) -> None:
        if self._manager is None:
            return
        self._start("tailscale", lambda: (self._manager.pause_tailscale(), {"tailscale": self._tailscale_status()})[1])

    @Slot(bool)
    def tailscaleService(self, on: bool) -> None:
        self._service("tailscaled", on, "tailscale")

    # -- ZeroTier ----------------------------------------------------------------
    @Slot(bool)
    def zerotierService(self, on: bool) -> None:
        self._service("zerotier-one", on, "zerotier")

    @Slot(str)
    def zerotierJoin(self, network_id: str) -> None:
        if self._manager is None:
            return
        vpn_accounts = self._backend[0]
        if not vpn_accounts.valid_zerotier_network_id(network_id.strip().lower()):
            self.message.emit("warn", notice("zerotier:invalid-id"))
            return

        def job() -> dict:
            if self._manager.start_service("zerotier-one").returncode != 0:
                return {"zerotier": self._zerotier_status(), "toast": ("error", "zerotier:start-failed")}
            self._ensure_zerotier_access()
            result = self._manager.join_zerotier_network(network_id)
            return {"zerotier": self._zerotier_status(),
                    "toast": ("ok", "zerotier:joined") if result.returncode == 0 else ("error", "zerotier:join-failed")}
        self._start("zerotier", job)

    def _ensure_zerotier_access(self) -> None:
        """Copy the ZeroTier service token to this user once (Big Remote Play's
        own grant; asks the administrator password through the runner), so
        later status and join/leave run without privileges."""
        if not self._manager.zerotier_user_token_file.is_file():
            self._manager.grant_zerotier_user_access()

    @Slot()
    def zerotierAllow(self) -> None:
        if self._manager is None:
            return

        def job() -> dict:
            result = self._manager.grant_zerotier_user_access()
            return {"zerotier": self._zerotier_status(),
                    **({"toast": ("error", "auth:failed")} if result.returncode not in (0, NEEDS_PASSWORD) else {})}
        self._start("zerotier", job)

    @Slot(str)
    def zerotierLeave(self, network_id: str) -> None:
        if self._manager is None:
            return
        self._start("zerotier", lambda: (self._manager.leave_zerotier_network(network_id),
                                         {"zerotier": self._zerotier_status()})[1])

    def _service(self, unit: str, on: bool, key: str) -> None:
        if self._manager is None:
            return

        def job() -> dict:
            result = self._manager.start_service(unit) if on else self._manager.stop_service(unit)
            status = self._tailscale_status() if key == "tailscale" else self._zerotier_status()
            out = {key: status}
            if result.returncode != 0:
                out["toast"] = ("error", f"{key}:start-failed" if on else f"{key}:stop-failed")
            return out
        self._start(key, job)
