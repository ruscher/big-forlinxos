# SPDX-License-Identifier: GPL-3.0-or-later
"""Live figures of the console's own stream for the top bar: devices
watching, frames per second, round trip to the client. Sunshine (patched,
bigforlinx-stream-stats.patch) writes them once a second to
$XDG_RUNTIME_DIR/bigforlinx/sunshine-stats.json; a file older than a few
seconds means nobody is watching (Sunshine stopped or the stream ended)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, Signal

STATS_FILE = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "bigforlinx" / "sunshine-stats.json"
STALE_S = 4.0


def unstable(rtts: list[int]) -> bool:
    return len(rtts) >= 4 and max(rtts) - min(rtts) > 60


def read_stats(path: Path = STATS_FILE, now: float | None = None) -> dict:
    """{"sessions", "fps", "rtt_ms", "fec"}; zeros when absent or stale."""
    empty = {"sessions": 0, "fps": 0, "rtt_ms": 0, "fec": 0}
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return empty
    if not isinstance(data, dict):
        return empty
    age = (now if now is not None else time.time()) - float(data.get("time_ms", 0)) / 1000
    if age > STALE_S or age < -60:
        return empty
    return {k: int(data.get(k, 0) or 0) for k in empty}


class StreamStats(QObject):
    changed = Signal()

    def __init__(self, parent: QObject | None = None, path: Path = STATS_FILE, interval_ms: int = 2000) -> None:
        super().__init__(parent)
        self._path = path
        self._data = read_stats(path)
        self._rtts: list[int] = []               # recent round trips (jitter)
        self._timer = QTimer(self, interval=interval_ms)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    def refresh(self) -> None:
        data = read_stats(self._path)
        if data["sessions"] > 0 and data["rtt_ms"] > 0:
            self._rtts = (self._rtts + [data["rtt_ms"]])[-8:]
        elif data["sessions"] == 0:
            self._rtts = []
        if data != self._data:
            self._data = data
            self.changed.emit()

    @Property(int, notify=changed)
    def viewers(self) -> int:
        return self._data["sessions"]

    @Property(int, notify=changed)
    def fps(self) -> int:
        return self._data["fps"]

    @Property(int, notify=changed)
    def latency(self) -> int:
        return self._data["rtt_ms"]

    @Property(bool, notify=changed)
    def unstable(self) -> bool:
        """The client's network swings (Wi-Fi gaps): round trips over the
        last samples vary by more than 60 ms. The stream stutters whatever
        the console does - a cable is the cure."""
        return unstable(self._rtts)

    @Property(bool, notify=changed)
    def streaming(self) -> bool:
        return self._data["sessions"] > 0
