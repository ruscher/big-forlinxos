# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings > Date and time: the clock, internet time (NTP), the time zone and
setting the time by hand. Everything goes through systemd (timedatectl ->
systemd-timedated); the game mode has no PolicyKit agent, so
/etc/polkit-1/rules.d/50-bigforlinx-datetime.rules lets the console user do
exactly these actions without a password."""
from __future__ import annotations

import re
import subprocess
import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Property, QCoreApplication, QObject, Qt, QTimer, Signal, Slot

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}(:\d{2})?$")
ZONE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_+\-]*(/[A-Za-z0-9_+\-]+)*$")


def tr(text: str) -> str:
    return QCoreApplication.translate("DateTimeSettings", text)


def parse_show(text: str) -> dict[str, str]:
    """`timedatectl show` / `show-timesync` output (Key=Value lines)."""
    out = {}
    for line in text.splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


class DateTimeSettings(QObject):
    changed = Signal()
    message = Signal(str, str)                # kind, text (toast)
    _done = Signal(object)

    def __init__(self, parent: QObject | None = None, run: Callable[..., Any] = subprocess.run) -> None:
        super().__init__(parent)
        self._run = run
        self._state: dict[str, str] = {}
        self._sync: dict[str, str] = {}
        self._zones: list[str] = []
        self._busy = False
        self._done.connect(self._apply, Qt.ConnectionType.QueuedConnection)
        self._timer = QTimer(self, interval=15000)   # while the page is open (watch())
        self._timer.timeout.connect(self.refresh)
        QTimer.singleShot(0, self.refresh)          # the Settings list shows the zone

    # -- reading ---------------------------------------------------------------------
    def _cmd(self, *args: str, timeout: int = 15):
        return self._run(["timedatectl", *args], capture_output=True, text=True, timeout=timeout, check=False)

    def _read(self) -> dict:
        try:
            state = parse_show(self._cmd("show").stdout or "")
            sync = parse_show(self._cmd("show-timesync").stdout or "")
        except (OSError, subprocess.SubprocessError):
            return {"state": {}, "sync": {}}
        return {"state": state, "sync": sync}

    @Slot()
    def refresh(self) -> None:
        threading.Thread(target=lambda: self._done.emit(self._read()), daemon=True).start()

    @Slot(bool)
    def watch(self, on: bool) -> None:
        """The page is open: keep the status fresh (and stop when it closes)."""
        if on:
            self.refresh()
            self._timer.start()
        else:
            self._timer.stop()

    @Slot(object)
    def _apply(self, data: dict) -> None:
        if "state" in data:
            self._state, self._sync = data["state"], data["sync"]
        if data.get("toast"):
            self.message.emit(*data["toast"])
        if data.get("job"):
            self._busy = False
        self.changed.emit()

    @Property(str, notify=changed)
    def timezone(self) -> str:
        return self._state.get("Timezone", "")

    @Property(bool, notify=changed)
    def ntp(self) -> bool:
        return self._state.get("NTP") == "yes"

    @Property(bool, notify=changed)
    def synchronized(self) -> bool:
        return self._state.get("NTPSynchronized") == "yes"

    @Property(str, notify=changed)
    def server(self) -> str:
        name, addr = self._sync.get("ServerName", ""), self._sync.get("ServerAddress", "")
        return f"{name} ({addr})" if name and addr and name != addr else name or addr

    @Property(bool, notify=changed)
    def busy(self) -> bool:
        return self._busy

    @Property("QStringList", notify=changed)
    def zones(self) -> list[str]:
        if not self._zones:
            try:
                r = self._cmd("list-timezones")
                self._zones = [z for z in (r.stdout or "").split() if ZONE_RE.match(z)]
            except (OSError, subprocess.SubprocessError):
                self._zones = []
        return self._zones

    @Slot(result="QStringList")
    def regions(self) -> list[str]:
        return sorted({z.split("/", 1)[0] for z in self.zones if "/" in z})

    @Slot(str, result="QStringList")
    def zonesIn(self, region: str) -> list[str]:
        return [z for z in self.zones if z.startswith(region + "/")]

    # -- changing -----------------------------------------------------------------------
    def _job(self, args: list[str], ok_text: str) -> None:
        if self._busy:
            return
        self._busy = True
        self.changed.emit()

        def work() -> None:
            try:
                r = self._cmd(*args, timeout=30)
                toast = ("ok", ok_text) if r.returncode == 0 else \
                    ("error", tr("Could not change it: %1").replace("%1", (r.stderr or "").strip()[:160]))
            except (OSError, subprocess.SubprocessError) as e:
                toast = ("error", str(e))
            self._done.emit({**self._read(), "toast": toast, "job": True})
        threading.Thread(target=work, daemon=True).start()

    @Slot(bool)
    def setNtp(self, on: bool) -> None:
        self._job(["set-ntp", "true" if on else "false"],
                  tr("Internet time on") if on else tr("Internet time off: set the clock by hand"))

    @Slot(str)
    def setTimezone(self, zone: str) -> None:
        if zone not in self.zones:
            self.message.emit("error", tr("Unknown time zone"))
            return
        self._job(["set-timezone", zone], tr("Time zone: %1").replace("%1", zone.replace("_", " ")))

    @Slot(str)
    def setDateTime(self, when: str) -> None:
        """'YYYY-MM-DD HH:MM' - only with internet time off (systemd refuses it on)."""
        if not DATE_RE.match(when):
            self.message.emit("error", tr("Invalid date or time"))
            return
        if self.ntp:
            self.message.emit("warn", tr("Turn internet time off to set the clock by hand"))
            return
        self._job(["set-time", when], tr("Clock set to %1").replace("%1", when))

    @Slot()
    def syncNow(self) -> None:
        """Ask the time servers again (restart the NTP client)."""
        if self._busy:
            return
        self._busy = True
        self.changed.emit()

        def work() -> None:
            try:
                r = self._run(["systemctl", "restart", "systemd-timesyncd.service"], capture_output=True,
                              text=True, timeout=30, check=False)
                toast = ("info", tr("Asking the time servers…")) if r.returncode == 0 else \
                    ("error", tr("Could not change it: %1").replace("%1", (r.stderr or "").strip()[:160]))
            except (OSError, subprocess.SubprocessError) as e:
                toast = ("error", str(e))
            self._done.emit({**self._read(), "toast": toast, "job": True})
        threading.Thread(target=work, daemon=True).start()
        QTimer.singleShot(6000, self.refresh)     # the answer comes a few seconds later
