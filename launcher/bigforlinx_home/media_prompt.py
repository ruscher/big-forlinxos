# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop mode: ask "look for games on this device?" when a storage device is
plugged in (the game-mode launcher has its own, controller-friendly prompt).
Started by /usr/lib/bigforlinx/desktop-session; nothing is searched unless the
user clicks Yes."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale, Qt, QTranslator
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from .media import MediaMonitor
from .settings import Settings

HERE = Path(__file__).resolve().parent


def tr(text: str) -> str:
    return QCoreApplication.translate("MediaPrompt", text)


class DesktopPrompt:
    def __init__(self) -> None:
        self.monitor = MediaMonitor()
        self.busy: QProgressDialog | None = None
        self.pending: list[dict] = []
        self.monitor.volumeAdded.connect(self.added)
        self.monitor.volumeRemoved.connect(self.removed)
        self.monitor.importFinished.connect(self.finished)

    def added(self, vol: dict) -> None:
        self.pending.append(vol)
        if len(self.pending) == 1 and self.busy is None:
            self.ask()

    def removed(self, path: str) -> None:
        self.pending = [v for v in self.pending if v["path"] != path]

    def ask(self) -> None:
        while self.pending:
            vol = self.pending[0]
            box = QMessageBox(QMessageBox.Icon.Question, tr("Storage device connected"),
                              tr("%1 (%2) was connected.\n\nLook for games on it? They are added to "
                                 "your library by console; nothing is copied.")
                              .replace("%1", vol["name"]).replace("%2", vol["size"]))
            yes = box.addButton(tr("Look for games"), QMessageBox.ButtonRole.YesRole)
            box.addButton(tr("Not now"), QMessageBox.ButtonRole.NoRole)
            box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
            box.exec()
            if box.clickedButton() is yes and any(v["path"] == vol["path"] for v in self.pending):
                self.busy = QProgressDialog(tr("Looking for games on %1…").replace("%1", vol["name"]),
                                            "", 0, 0)
                self.busy.setCancelButton(None)
                self.busy.setWindowTitle("Big ForlinxOS")
                self.busy.show()
                self.monitor.importVolume(vol["path"])
                return                        # resumes in finished()
            self.pending = self.pending[1:]

    def finished(self, res: dict) -> None:
        if self.busy:
            self.busy.close()
            self.busy = None
        self.pending = [v for v in self.pending if v["path"] != res.get("path")]
        if res.get("error"):
            QMessageBox.warning(None, "Big ForlinxOS", res["error"])
        else:
            text = (tr("%1 game(s) added to your library:").replace("%1", str(res["total"])) + "\n"
                    + "\n".join(f"  • {p['name']}: {p['count']}" for p in res.get("platforms", []))
                    if res.get("total") else tr("No games were found on this device."))
            if res.get("unsupported"):
                text += "\n\n" + tr("Recognised, but MAME cannot run them (not added): %1").replace(
                    "%1", str(len(res["unsupported"]))) + "\n" + "\n".join(
                    f"  • {u['title']} — {u['reason']}" for u in res["unsupported"][:10])
            if res.get("missingParents"):
                text += "\n\n" + tr("Some games are variants and also need their main set: %1").replace(
                    "%1", ", ".join(n + ".zip" for n in res["missingParents"]))
            QMessageBox.information(None, "Big ForlinxOS", text)
        self.ask()


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)      # a background helper, not a window
    translator = QTranslator()
    lang = Settings().get("language") or QLocale.system().name()
    if translator.load(f"bigforlinx_home_{lang}", str(HERE / "i18n")):
        app.installTranslator(translator)
    _prompt = DesktopPrompt()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
