# SPDX-License-Identifier: GPL-3.0-or-later
"""Persistent launcher preferences (~/.config/bigforlinx/home.json)."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import Property, QObject, Signal, Slot

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "bigforlinx"
FILE = CONFIG_DIR / "home.json"

DEFAULTS = {
    "theme": "dark",            # dark | light | gamer | retro | contrast
    "uiScale": 1.0,             # user multiplier on top of the automatic scale
    "sounds": False,
    "animations": True,
    "sharing": False,           # Share this console: on again after a restart
    "language": "",             # "" = follow LANG
    "streamProfile": "recommended",
    "defaultSession": "gaming",  # gaming | desktop
    "clock24h": True,
    "welcome": True,            # welcome screen when the launcher starts
    "topViewers": True,         # top bar: devices watching this console
    "topLatency": True,         # top bar: round trip to the device watching
    "topFps": True,             # top bar: frames per second of the stream
    "mangohud": False,          # MangoHud overlay in games (when installed)
    "onlineCovers": True,       # game covers from libretro-thumbnails
    "browserDevice": "",        # Browser: the storage device chosen last for downloads
}

THEMES = ("dark", "light", "gamer", "retro", "contrast")
STREAM_PROFILES = ("economy", "balanced", "recommended", "high", "ultra", "cinema")


class Settings(QObject):
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._data = dict(DEFAULTS)
        try:
            self._data.update({k: v for k, v in json.loads(FILE.read_text()).items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=CONFIG_DIR, prefix=".home.")
        with os.fdopen(fd, "w") as fh:
            json.dump(self._data, fh, indent=1)
        os.replace(tmp, FILE)
        # the session script reads this file to pick the mode at login
        (CONFIG_DIR / "default-session").write_text(self._data["defaultSession"] + "\n")

    @Slot(str, "QVariant")
    def set(self, key: str, value) -> None:
        if key not in DEFAULTS:
            return
        if key == "theme" and value not in THEMES:
            return
        if key == "streamProfile" and value not in STREAM_PROFILES:
            return
        if key == "uiScale":
            value = max(0.7, min(1.5, float(value)))
        if self._data.get(key) == value:
            return
        self._data[key] = value
        self._save()
        self.changed.emit()

    @Slot(str, result="QVariant")
    def get(self, key: str):
        return self._data.get(key, DEFAULTS.get(key))

    @Property(str, notify=changed)
    def theme(self) -> str:
        return self._data["theme"]

    @Property(float, notify=changed)
    def uiScale(self) -> float:
        return float(self._data["uiScale"])

    @Property(bool, notify=changed)
    def sounds(self) -> bool:
        return bool(self._data["sounds"])

    @Property(bool, notify=changed)
    def animations(self) -> bool:
        return bool(self._data["animations"])

    @Property(str, notify=changed)
    def streamProfile(self) -> str:
        return self._data["streamProfile"]

    @Property(str, notify=changed)
    def defaultSession(self) -> str:
        return self._data["defaultSession"]

    @Property(bool, notify=changed)
    def clock24h(self) -> bool:
        return bool(self._data["clock24h"])

    @Property(bool, notify=changed)
    def welcome(self) -> bool:
        return bool(self.get("welcome"))

    @Property(bool, notify=changed)
    def topViewers(self) -> bool:
        return bool(self.get("topViewers"))

    @Property(bool, notify=changed)
    def topLatency(self) -> bool:
        return bool(self.get("topLatency"))

    @Property(bool, notify=changed)
    def topFps(self) -> bool:
        return bool(self.get("topFps"))

    @Property(bool, notify=changed)
    def mangohud(self) -> bool:
        return bool(self.get("mangohud"))

    @Property(bool, notify=changed)
    def onlineCovers(self) -> bool:
        return bool(self.get("onlineCovers"))
