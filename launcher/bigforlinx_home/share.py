# SPDX-License-Identifier: GPL-3.0-or-later
"""Share this console: Sunshine on the board, paired from the TV.

Sunshine is started only when the person turns sharing on, and stopped when
they turn it off or leave the launcher. The launcher keeps its own Sunshine
configuration (~/.config/bigforlinx/sunshine) tuned for this board: software
H.264 (kernel 7.3 has no driver for the RK3576 encoder), no HEVC/AV1, no UPnP,
configuration panel on 127.0.0.1 only. The firewall opens the streaming ports
to the home network and private networks only (/etc/nftables.d/sunshine.nft).

Pairing: Moonlight on the other device shows a 4-digit PIN; Sunshine lists the
waiting device (GET /api/pin) and the launcher opens a PIN prompt on the TV by
itself. The Sunshine admin account the launcher uses is random, created on the
first start and stored in a 0600 file: nobody types it.

Process and API calls are Big Remote Play's SunshineHost (TLS with a pinned
certificate, fixed argv); every call runs on a worker thread.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import Property, QCoreApplication, QObject, Qt, QTimer, Signal, Slot

from .remoteplay import BRP_DIR

CONF_DIR = Path.home() / ".config/bigforlinx/sunshine"
# A user service: a stream survives switching between game and desktop mode
UNIT = "bigforlinx-share.service"
POLL_MS = 2000
SUNSHINE_PORT = 47989                  # sunshine.conf keeps Sunshine's default port
CONTROL_PORT = SUNSHINE_PORT + 10      # UDP, open only while a device streams
LEFT_GRACE = 20.0                      # seconds without a stream before the app is ended
PIN_RE = re.compile(r"^\d{4}$")
VIRTUAL_IFACES = ("docker", "br-", "virbr", "veth", "vnet", "lxc", "podman", "cni")


def load_host_class(path: Path = BRP_DIR):
    """Big Remote Play's SunshineHost class, or None."""
    import sys
    if path.is_dir() and str(path) not in sys.path:
        sys.path.append(str(path))
    try:
        from big_remote_play.host.sunshine_manager import SunshineHost  # type: ignore
    except (ImportError, SyntaxError):
        return None
    return SunshineHost


def tv_sink(run: Callable[..., Any] = subprocess.run) -> str | None:
    """The sink the TV plays on (PipeWire's default), never one of Sunshine's
    virtual sinks. None when pactl is missing or there is no sound server."""
    try:
        out = (run(["pactl", "get-default-sink"], capture_output=True, text=True,
                   timeout=3, check=False).stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return None
    return out if out and not out.startswith("sink-sunshine") else None


def sunshine_conf(conf_dir: Path, sink: str | None = None) -> str:
    """The board's sunshine.conf (every path inside conf_dir)."""
    lines = {
        "sunshine_name": socket.gethostname() or "bigforlinx",
        # Kernel 7.3 has no driver for the RK3576 encoder: libx264 on the CPU.
        "encoder": "software",
        # measured on the board (1280x720, 60 FPS asked): superfast 32 FPS,
        # ultrafast 50 FPS / 38 ms; the CPU is the encoder here
        "sw_preset": "ultrafast",
        "sw_tune": "zerolatency",
        "min_threads": "4",
        "hevc_mode": "1",            # H.264 only: software HEVC is too slow here
        "av1_mode": "1",
        # KMS reads the kernel's scanout: the same in game mode (cage) and
        # desktop mode (Xorg), so a stream survives a session switch. In cage
        # 42 FPS / 46 ms at 720p against 24 FPS / 146 ms with wlroots screencopy.
        "capture": "kms",
        # the virtual controller is always an Xbox 360 pad (uinput): with
        # "auto" a TV reporting a Nintendo-type pad got a Switch Pro emulation
        # (uhid + hid-nintendo): only A/B/X/Y worked, and the kernel 7.3 board
        # hung the moment it was created (2026-11-30 10:10)
        "gamepad": "x360",
        "upnp": "disabled",
        "origin_web_ui_allowed": "pc",
        "address_family": "ipv4",
        "credentials_file": str(conf_dir / "sunshine_state.json"),
        "file_state": str(conf_dir / "sunshine_state.json"),
        "file_apps": str(conf_dir / "apps.json"),
        "log_path": str(conf_dir / "sunshine.log"),
        "pkey": str(conf_dir / "credentials/cakey.pem"),
        "cert": str(conf_dir / "credentials/cacert.pem"),
    }
    # Copying the whole screen each frame is what costs: TV at 1920x1080 gave
    # 21 FPS / 270 ms (1 FPS with a game on), at 1280x720 50 FPS / 38 ms. The
    # TV switches to 720p only while a device watches (Sunshine's prep commands)
    # and goes back to its preferred mode when the stream ends.
    # Sound stays on the TV and the client hears its monitor. Without a sink
    # Sunshine moves every game to a virtual sink while a client streams audio
    # (silent TV), and a client that asks "audio on host" gets nothing at all.
    # Needs bigforlinx-keep-tv-audio.patch (packages/sunshine).
    if sink:
        lines["audio_sink"] = sink
    helper = conf_dir / "stream-display.sh"
    lines["global_prep_cmd"] = json.dumps([{"do": f"{helper} do", "undo": f"{helper} undo", "elevated": False}])
    return "".join(f"{k} = {v}\n" for k, v in lines.items())


STREAM_DISPLAY = r"""#!/bin/sh
# Big ForlinxOS: the TV runs at 1280x720 while a device watches (Sunshine
# encodes on the CPU and copies the screen each frame); back to the
# preferred mode when the stream ends. Written by the launcher (share.py).
#   do      a stream starts (Sunshine prep command): mark it, switch to 720p
#   undo    the stream ends: clear the mark, preferred mode
#   resume  a TV session starts (game or desktop mode): 720p if marked
# Sunshine runs as a user service, outside the TV session, so the session is
# found here: cage (wlroots) or Xorg, whichever is running now.
run=${XDG_RUNTIME_DIR:-/run/user/$(id -u)}
mark=$run/bigforlinx-streaming

tv() { # $1 = do | undo; 1 when no TV session answers
	unset WAYLAND_DISPLAY DISPLAY
	if pgrep -u "$(id -u)" -x cage >/dev/null && command -v wlr-randr >/dev/null; then
		for s in "$run"/wayland-[0-9]; do [ -S "$s" ] && export WAYLAND_DISPLAY=${s##*/} && break; done
		out=$(XDG_RUNTIME_DIR=$run wlr-randr 2>/dev/null | awk '/^[^ ]/ {print $1; exit}')
		[ -n "$out" ] || return 1
		case $1 in
		do) XDG_RUNTIME_DIR=$run wlr-randr | grep -q ' 1280x720 px, 60' &&
			XDG_RUNTIME_DIR=$run wlr-randr --output "$out" --mode 1280x720@60.000000 ;;
		undo) XDG_RUNTIME_DIR=$run wlr-randr --output "$out" --preferred ;;
		esac
	elif pid=$(pgrep -x Xorg | head -n1) && [ -n "$pid" ] && command -v xrandr >/dev/null; then
		auth=$(tr '\0' '\n' < "/proc/$pid/cmdline" | sed -n '/^-auth$/{n;p;q}')
		[ -r "$auth" ] || auth=$HOME/.Xauthority
		export DISPLAY=:0 XAUTHORITY=$auth
		out=$(xrandr --query 2>/dev/null | awk '/ connected/ {print $1; exit}')
		[ -n "$out" ] || return 1
		case $1 in
		do) xrandr --query | grep -q '^   1280x720 ' && xrandr --output "$out" --mode 1280x720 ;;
		undo) xrandr --output "$out" --auto ;;
		esac
	else
		return 1
	fi
	return 0
}

case $1 in
do) : > "$mark"; tv do ;;
undo) rm -f "$mark"; tv undo ;;
resume) # the new session's compositor may still be starting
	[ -e "$mark" ] || exit 0
	for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
		tv do && break
		sleep 1
	done ;;
esac
exit 0
"""

# "Desktop" is Sunshine's standard app name: Big Remote Play asks for it by
# name ("could not find the Desktop app" with any other).
APPS = {"env": {}, "apps": [{"name": "Desktop", "image-path": "desktop.png"}]}
# Moonlight's tile for it: the Big ForlinxOS picture (tools/make-moonlight-cover.sh)
COVER = Path(__file__).resolve().parent / "data" / "moonlight-desktop.png"


def desktop_cover(conf_dir: Path, cover: Path = COVER) -> str:
    """The cover copied next to Sunshine's config under a name made from its
    content: Sunshine derives the app id from name + image path, so a new
    picture gets a new id and Moonlight fetches it instead of a cached one.
    Sunshine's own generic picture when the file is missing."""
    import hashlib
    try:
        data = cover.read_bytes()
    except OSError:
        return "desktop.png"
    target = conf_dir / f"bigforlinx-desktop-{hashlib.sha256(data).hexdigest()[:12]}.png"
    if not target.exists():
        for old in conf_dir.glob("bigforlinx-desktop-*.png"):
            old.unlink(missing_ok=True)
        target.write_bytes(data)
    return str(target)


def apps_json(conf_dir: Path) -> dict:
    apps = json.loads(json.dumps(APPS))
    apps["apps"][0]["image-path"] = desktop_cover(conf_dir)
    return apps


def local_addresses(run=subprocess.run) -> list[str]:
    """IPv4 addresses another device can type in Moonlight (home + private)."""
    try:
        r = run(["ip", "-j", "-4", "addr"], capture_output=True, text=True, timeout=3, check=False)
        data = json.loads(r.stdout or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        return []
    out = []
    for iface in data:
        name = iface.get("ifname", "")
        # loopback and virtual bridges (containers, VMs): nobody connects there
        if name == "lo" or name.startswith(VIRTUAL_IFACES) or "UP" not in iface.get("flags", ["UP"]):
            continue
        for a in iface.get("addr_info", []):
            ip = a.get("local", "")
            if ip:
                out.append(ip)
    # home network first, then Tailscale/ZeroTier
    return sorted(out, key=lambda ip: ip.startswith("100."))


def app_running(port: int = SUNSHINE_PORT, opener=urllib.request.urlopen) -> bool | None:
    """Is Sunshine's app (the "Desktop" stream) running? serverinfo's
    currentgame, which needs no login; None when Sunshine does not answer."""
    try:
        with opener(f"http://127.0.0.1:{port}/serverinfo", timeout=3) as r:
            body = r.read(65536).decode(errors="replace")
    except (OSError, ValueError):
        return None
    m = re.search(r"<currentgame>(\d+)</currentgame>", body)
    return bool(m and int(m.group(1)) > 0)


def streaming(port: int = CONTROL_PORT, proc_net: Path = Path("/proc/net")) -> bool:
    """Is a device streaming? Sunshine opens its UDP control, video and audio
    sockets with the first session and closes them with the last one
    (stream.cpp start_broadcast/end_broadcast)."""
    want = f":{port:04X}"
    for name in ("udp", "udp6"):
        try:
            lines = (proc_net / name).read_text().splitlines()[1:]
        except OSError:
            continue
        if any(len(f := line.split()) > 1 and f[1].endswith(want) for line in lines):
            return True
    return False


class LeftBehind:
    """A device left without quitting the stream: Sunshine keeps the app
    running and that device's virtual controller (to resume where it was),
    which then sits in the games beside the people playing, as a dead player
    or a twin of the next one. After LEFT_GRACE seconds with the app running
    and nobody streaming, the app is ended: Sunshine removes the controller,
    the TV goes back to its resolution and the next device starts afresh,
    with a new controller. The game on the TV is not touched."""

    def __init__(self, grace: float = LEFT_GRACE) -> None:
        self.grace = grace
        self.since: float | None = None

    def update(self, app: bool | None, stream: bool, now: float) -> bool:
        """True when the app must be ended now."""
        if not app or stream:
            self.since = None              # nothing running, or someone watches
            return False
        if self.since is None:
            self.since = now               # also covers launch -> first session
            return False
        if now - self.since < self.grace:
            return False
        self.since = None
        return True


def notice(code: str) -> str:
    return {
        "share:started": QCoreApplication.translate("ConsoleShare", "Sharing this console. In Moonlight, add this console by its address."),
        "share:stopped": QCoreApplication.translate("ConsoleShare", "Sharing stopped"),
        "share:failed": QCoreApplication.translate("ConsoleShare", "Could not start sharing (Sunshine)"),
        "share:missing": QCoreApplication.translate("ConsoleShare", "Sunshine is not installed"),
        "share:other": QCoreApplication.translate("ConsoleShare", "Another Sunshine is already running (Big Remote Play?). Stop it there first."),
        "pin:ok": QCoreApplication.translate("ConsoleShare", "Paired. The device can now see this console."),
        "pin:wrong": QCoreApplication.translate("ConsoleShare", "The PIN did not match. Start pairing again on the device."),
        "pin:none": QCoreApplication.translate("ConsoleShare", "No device is waiting for a PIN"),
        "pin:invalid": QCoreApplication.translate("ConsoleShare", "The PIN has 4 digits"),
        "pin:failed": QCoreApplication.translate("ConsoleShare", "Sunshine did not accept the PIN"),
        "session:closed": QCoreApplication.translate("ConsoleShare", "Stream ended: any paired device can connect now"),
        "session:failed": QCoreApplication.translate("ConsoleShare", "Could not end the stream"),
        "session:left": QCoreApplication.translate("ConsoleShare", "A device stopped watching: its controller was removed"),
    }.get(code, code)


class ConsoleShare(QObject):
    changed = Signal()
    message = Signal(str, str)                  # kind, text (toast)
    pinRequested = Signal(str, str)             # device name, address
    wanted = Signal(bool)                       # the user turned sharing on/off
    _done = Signal(object)

    def __init__(self, parent: QObject | None = None, host_class=None,
                 conf_dir: Path = CONF_DIR, run: Callable[..., Any] = subprocess.run) -> None:
        super().__init__(parent)
        # host_class: None loads Big Remote Play's SunshineHost; False = no backend
        cls = load_host_class() if host_class is None else (host_class or None)
        self._conf_dir = conf_dir
        self._run = run
        self._host = cls(conf_dir) if cls is not None else None
        self._running = False
        self._busy = False
        self._pending: list[dict] = []
        self._asked: set[str] = set()           # pairing ids already prompted
        self._addresses: list[str] = []
        self._left = LeftBehind()
        self._polling = False                   # a poll thread is still running
        self._lock = threading.Lock()
        self._done.connect(self._apply, Qt.ConnectionType.QueuedConnection)
        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._poll)

    # -- properties ------------------------------------------------------------
    @Property(bool, constant=True)
    def available(self) -> bool:
        return self._host is not None and self._executable() is not None

    @Property(bool, notify=changed)
    def running(self) -> bool:
        return self._running

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property("QVariantList", notify=changed)
    def pending(self) -> list:
        return self._pending

    @Property("QVariantList", notify=changed)
    def addresses(self) -> list:
        return self._addresses

    # -- helpers ---------------------------------------------------------------
    @staticmethod
    def _executable() -> str | None:
        from shutil import which
        return which("sunshine")

    def _owned(self) -> bool:
        """Is the Sunshine this launcher started still running?

        Never Big Remote Play's or anyone else's: SunshineHost.is_running()
        also reports any 'sunshine' process, and its stop() falls back to
        'pkill -x sunshine' - used blindly, turning sharing off here would
        kill a server someone else runs.
        """
        if self._unit_pid():
            return True
        proc = getattr(self._host, "process", None)
        if proc is not None and proc.poll() is None:
            return True
        try:
            pid = int((self._conf_dir / "sunshine.pid").read_text().strip())
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except (OSError, ValueError):
            return False
        return str(self._conf_dir / "sunshine.conf").encode() in cmd

    def _systemctl(self, *args: str):
        return self._run(["systemctl", "--user", *args], capture_output=True, text=True,
                         timeout=20, check=False)

    def _unit_pid(self) -> int:
        """Main pid of the sharing service, 0 when it is not running."""
        try:
            r = self._systemctl("show", "-p", "MainPID", "--value", UNIT)
            return int((r.stdout or "0").strip() or 0)
        except (OSError, subprocess.SubprocessError, ValueError):
            return 0

    def _legacy_pid(self) -> int:
        """A Sunshine an older launcher started directly (pid file)."""
        try:
            pid = int((self._conf_dir / "sunshine.pid").read_text().strip())
            cmd = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        except (OSError, ValueError):
            return 0
        return pid if str(self._conf_dir / "sunshine.conf").encode() in cmd else 0

    def _foreign(self) -> bool:
        """A 'sunshine' process this launcher did not start."""
        if self._owned():
            return False
        try:
            r = self._run(["pgrep", "-x", "sunshine"], capture_output=True, text=True, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError):
            return False
        return r.returncode == 0 and bool((r.stdout or "").strip())

    def _auth(self) -> tuple[str, str] | None:
        try:
            data = json.loads((self._conf_dir / "api.json").read_text())
            return data["user"], data["password"]
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def _prepare(self) -> tuple[str, str] | None:
        """Write the board's config; create the random admin account once."""
        d = self._conf_dir
        (d / "credentials").mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o700)
        (d / "sunshine.conf").write_text(sunshine_conf(d, tv_sink(self._run)))
        helper = d / "stream-display.sh"
        helper.write_text(STREAM_DISPLAY)
        helper.chmod(0o755)
        (d / "apps.json").write_text(json.dumps(apps_json(d), indent=2))
        auth = self._auth()
        if auth:
            return auth
        auth = ("bigforlinx", secrets.token_urlsafe(24))
        r = self._run([self._executable() or "sunshine", str(d / "sunshine.conf"), "--creds", *auth],
                      capture_output=True, text=True, timeout=30, check=False, cwd=str(d))
        if r.returncode != 0:
            return None
        f = d / "api.json"
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump({"user": auth[0], "password": auth[1]}, fh)
        return auth

    def _start_job(self, job: Callable[[], dict]) -> None:
        with self._lock:
            if self._busy:
                return
            self._busy = True
        self.changed.emit()

        def run() -> None:
            try:
                result = job()
            except Exception as error:  # noqa: BLE001 - a Sunshine failure must never take the launcher down
                result = {"toast": ("error", str(error))}
            result["_job"] = True
            self._done.emit(result)
        threading.Thread(target=run, name="console-share", daemon=True).start()

    @Slot(object)
    def _apply(self, result: dict) -> None:
        if result.pop("_job", False):
            with self._lock:
                self._busy = False
        if "running" in result:
            was, self._running = self._running, result["running"]
            if self._running != was:
                # a new sharing lifecycle: no grace period started in the last
                # one may end the app the next device opens
                self._left = LeftBehind(self._left.grace)
            if self._running and not was:
                # running is what the user sees as "on": remembered for the next
                # boot even when it was started before this launcher (a sharing
                # left running while the setting said off never came back)
                self.wanted.emit(True)
            if self._running:
                self._timer.start()
            else:
                self._timer.stop()
                self._pending, self._asked = [], set()
        if "addresses" in result:
            self._addresses = result["addresses"]
        if "pending" in result:
            self._pending = result["pending"]
            for p in self._pending:
                if p["id"] not in self._asked:
                    self._asked.add(p["id"])
                    self.pinRequested.emit(p["name"], p["address"])
        if result.get("toast"):
            kind, code = result["toast"]
            self.message.emit(kind, notice(code))
        self.changed.emit()

    # -- slots -------------------------------------------------------------------
    @Slot()
    def refresh(self) -> None:
        if self._host is None:
            return
        self._start_job(lambda: {"running": self._owned(),
                                 "addresses": local_addresses(self._run)})

    @Slot(bool)
    def setSharing(self, on: bool) -> None:
        if self._host is None or not self._executable():
            self.message.emit("error", notice("share:missing"))
            return
        self.wanted.emit(on)                    # remembered: back on after a reboot
        self._start_job(self._turn_on if on else self._turn_off)

    def _turn_on(self) -> dict:
        if self._owned():
            return {"running": True}
        if self._foreign():
            return {"running": False, "toast": ("error", "share:other")}
        if self._prepare() is None:
            return {"running": False, "toast": ("error", "share:failed")}
        self._systemctl("reset-failed", UNIT)
        ok = self._systemctl("start", UNIT).returncode == 0
        running = ok and self._owned()
        return {"running": running, "addresses": local_addresses(self._run),
                "toast": ("ok", "share:started") if running else ("error", "share:failed")}

    def _turn_off(self) -> dict:
        if self._unit_pid():
            self._systemctl("stop", UNIT)
        pid = self._legacy_pid()
        if pid:                                   # only ever our own server
            try:
                os.kill(pid, 15)
            except OSError:
                pass
        return {"running": False, "toast": ("info", "share:stopped")}

    def _poll(self) -> None:
        if self._busy or self._host is None:
            return
        with self._lock:
            if self._polling:                    # Sunshine slow to answer: no pile-up
                return
            self._polling = True
        host, auth = self._host, self._auth()

        def check() -> None:
            try:
                if not self._owned():
                    self._done.emit({"running": False})
                    return
                items, _status = host.pending_pairings(auth)
                result = {"pending": [{"id": p.pairing_id, "name": p.name or "Moonlight",
                                       "address": p.address} for p in items or []]}
                if self._left.update(app_running(), streaming(), time.monotonic()):
                    ok = host.close_app(auth)
                    print(f"[share] a device left without quitting: stream app ended "
                          f"({'its controller removed' if ok else 'Sunshine refused'})", flush=True)
                    if ok:
                        result["toast"] = ("info", "session:left")
                self._done.emit(result)
            finally:
                with self._lock:
                    self._polling = False
        threading.Thread(target=check, name="console-share-poll", daemon=True).start()

    @Slot(str)
    def sendPin(self, pin: str) -> None:
        pin = pin.strip()
        if not PIN_RE.match(pin):
            self.message.emit("error", notice("pin:invalid"))
            return
        if self._host is None:
            return
        pairing = self._pending[0] if len(self._pending) == 1 else None

        def job() -> dict:
            res = self._host.send_pin(pin, auth=self._auth(),
                                      pairing_id=pairing["id"] if pairing else None,
                                      name=pairing["name"] if pairing else None)
            if res.ok:
                return {"pending": [], "toast": ("ok", "pin:ok")}
            code = {200: "pin:wrong", 409: "pin:none"}.get(res.status, "pin:failed")
            return {"toast": ("error", code)}
        self._start_job(job)

    @Slot()
    def closeSession(self) -> None:
        """End the stream Sunshine still holds (a client that vanished without
        quitting leaves it 'busy' and other devices cannot connect)."""
        if self._host is None or not self._owned():
            return

        def job() -> dict:
            ok = self._host.close_app(self._auth())
            return {"toast": ("ok", "session:closed") if ok else ("error", "session:failed")}
        self._start_job(job)

    @Slot()
    def resumeTv(self) -> None:
        """A TV session started while a device watches (a switch between game
        and desktop mode): back to 720p. The helper waits for the compositor."""
        helper = self._conf_dir / "stream-display.sh"
        if not helper.exists():
            return
        try:
            subprocess.Popen([str(helper), "resume"], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
        except OSError:
            pass

    @Slot()
    def stop(self) -> None:
        """Called when the launcher quits. Sharing is a user service that
        outlives the TV session on purpose: switching between game and desktop
        mode must not drop a stream. Only the poll timer stops here."""
        self._timer.stop()
