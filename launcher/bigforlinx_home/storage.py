# SPDX-License-Identifier: GPL-3.0-or-later
"""Storage and games: each connected device with its space and games, its own
trash (restore, delete for good, empty), the organisations made on it (undo),
and the games hidden from the library. The rules live in organizer.py; this is
the interface's view of them (Settings > Storage and games)."""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Property, QCoreApplication, QObject, Signal, Slot

from . import media, organizer, reasons, systems

PLATFORM_NAMES = {p.id: p.name for p in systems.PLATFORMS}


def tr(text: str) -> str:
    return QCoreApplication.translate("StorageCenter", text)


def _free(path: str) -> int:
    try:
        st = os.statvfs(path)
        return st.f_bavail * st.f_frsize
    except OSError:
        return 0


class StorageCenter(QObject):
    changed = Signal()
    message = Signal(str, str)                # kind, text (toast)

    def __init__(self, monitor, home, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._media, self._home = monitor, home
        monitor.volumeAdded.connect(lambda _v: self.changed.emit())
        monitor.volumeRemoved.connect(lambda _p: self.changed.emit())
        home.libraryChanged.connect(self.changed)

    # -- what the page lists ------------------------------------------------------
    @Property("QVariantList", notify=changed)
    def devices(self) -> list:
        if os.environ.get("BIGFORLINX_STORAGE_PREVIEW") == "1":     # UI tests / screenshots
            return [{"path": "/preview", "name": "SanDisk Cruzer Blade (DAC2-06CE)", "size": "16 GB", "free": "5.4 GB",
                     "writable": True, "games": 34, "trashCount": 2, "trashSize": "640 MB", "history": 1}]
        games = [os.path.realpath(g.path) for g in self._home.lib.games.values()]
        out = []
        for v in media.volumes():
            vol = Path(v.path)
            trash = organizer.trash_list(vol)
            plans = [h for h in organizer.history(vol) if h["done"]]
            free = _free(v.path)
            prefix = v.path + "/"
            out.append({"path": v.path, "name": v.name, "size": media.human_size(v.size),
                        "free": media.human_size(free), "writable": os.access(v.path, os.W_OK),
                        "games": sum(g.startswith(prefix) for g in games),
                        "trashCount": len(trash), "trashSize": media.human_size(sum(t["size"] for t in trash)),
                        "history": len(plans)})
        return out

    @Slot(str, result="QVariantList")
    def trash(self, path: str) -> list:
        if path == "/preview":
            return [{"group": "g1", "title": "Tekken 3", "platform": "psx", "platformName": "PlayStation",
                     "reason": "damaged:truncated", "deleted": "", "size": 0, "sizeText": "620 MB",
                     "when": "2026-11-30 07:40", "files": [{"name": "Tekken 3.cue"}, {"name": "Tekken 3.bin"}]},
                    {"group": "g2", "title": "F-Zero AX", "platform": "arcade", "platformName": "MAME (Arcade)",
                     "reason": "corrupt", "deleted": "", "size": 0, "sizeText": "20 MB",
                     "when": "2026-11-29 22:10", "files": [{"name": "fzeroax.zip"}]}]
        return [{**g, "platformName": PLATFORM_NAMES.get(g["platform"], g["platform"]),
                 "reason": reasons.repair_text(g["reason"]) if g["reason"] else "",
                 "sizeText": media.human_size(g["size"]), "when": g["deleted"].replace("T", " ")[:16]}
                for g in organizer.trash_list(Path(path))]

    @Slot(str, result="QVariantList")
    def history(self, path: str) -> list:
        import time
        return [{**h, "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(h["created"]))}
                for h in organizer.history(Path(path)) if h["done"]]

    @Property("QVariantList", notify=changed)
    def hidden(self) -> list:
        return [{"path": g.path, "title": g.title, "platformName": PLATFORM_NAMES.get(g.platform, g.platform)}
                for g in self._home.lib.hidden_games()]

    # -- actions --------------------------------------------------------------------
    def _done(self, path: str, text: str) -> None:
        self.message.emit("ok", text)
        self._media.relink(path)              # the library follows what came back or went
        self.changed.emit()

    @Slot(str, str)
    def restore(self, path: str, group: str) -> None:
        try:
            res = organizer.trash_restore(Path(path), group)
        except (OSError, KeyError) as e:
            self.message.emit("error", str(e))
            return
        if res["kept"]:
            self.message.emit("warn", tr("Not restored: a file with the same name is already there (%1)")
                              .replace("%1", ", ".join(res["kept"][:2])))
        self._done(path, tr("Restored: %1 file(s)").replace("%1", str(res["restored"])))

    @Slot(str, str)
    def deleteForever(self, path: str, group: str) -> None:
        try:
            n = organizer.trash_delete(Path(path), group)
        except (OSError, KeyError) as e:
            self.message.emit("error", str(e))
            return
        self._done(path, tr("Deleted for good: %1 file(s)").replace("%1", str(n)))

    @Slot(str)
    def emptyTrash(self, path: str) -> None:
        try:
            n = organizer.trash_empty(Path(path))
        except OSError as e:
            self.message.emit("error", str(e))
            return
        self._done(path, tr("Trash emptied: %1 file(s)").replace("%1", str(n)))

    @Slot(str, str)
    def undo(self, path: str, plan: str) -> None:
        try:
            res = organizer.undo(Path(path), Path(plan))
        except (OSError, ValueError, KeyError) as e:
            self.message.emit("error", str(e))
            return
        text = tr("%1 game(s) back where they were").replace("%1", str(res["undone"]))
        if res["kept"]:
            text += " · " + tr("%1 kept: changed since").replace("%1", str(res["kept"]))
        self._done(path, text)

    @Slot(str)
    def unhide(self, game_path: str) -> None:
        self._home.unhideGame(game_path)
        self.changed.emit()
