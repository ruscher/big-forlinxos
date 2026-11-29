# SPDX-License-Identifier: GPL-3.0-or-later
"""Desktop mode: when a storage device is plugged in, ask whether to look for
games on it; then whether to copy them into the internal memory or play them
from the device. Nothing happens without the user's answer (the game-mode
launcher has its own, controller-friendly prompt). Started by
/usr/lib/bigforlinx/desktop-session."""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale, Qt, QTranslator
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from .media import MediaMonitor
from .settings import Settings

HERE = Path(__file__).resolve().parent


def tr(text: str) -> str:
    # pyside6-lupdate files module-level tr("...") calls under the empty context
    return QCoreApplication.translate("", text)


def _box(icon, title: str, text: str) -> QMessageBox:
    box = QMessageBox(icon, title, text)
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    return box


class DesktopPrompt:
    def __init__(self) -> None:
        self.monitor = MediaMonitor()
        self.busy: QProgressDialog | None = None
        self.pending: list[dict] = []
        self.monitor.volumeAdded.connect(self.added)
        self.monitor.volumeRemoved.connect(self.removed)
        self.monitor.scanFinished.connect(self.scanned)
        self.monitor.importProgress.connect(self.progress)
        self.monitor.importFinished.connect(self.finished)

    def added(self, vol: dict) -> None:
        self.pending.append(vol)
        if len(self.pending) == 1 and self.busy is None:
            self.ask()

    def removed(self, path: str) -> None:
        self.pending = [v for v in self.pending if v["path"] != path]

    def _wait(self, text: str, determinate: bool = False) -> None:
        self.busy = QProgressDialog(text, "", 0, 100 if determinate else 0)
        self.busy.setCancelButton(None)
        self.busy.setWindowTitle("Big ForlinxOS")
        self.busy.setMinimumDuration(0)
        self.busy.show()

    def _close_wait(self) -> None:
        if self.busy:
            self.busy.close()
            self.busy = None

    def ask(self) -> None:
        while self.pending:
            vol = self.pending[0]
            box = _box(QMessageBox.Icon.Question, tr("Storage device connected"),
                       tr("%1 (%2) was connected.\n\nLook for games on it? Nothing is changed until you "
                          "choose what to do with them.").replace("%1", vol["name"]).replace("%2", vol["size"]))
            yes = box.addButton(tr("Look for games"), QMessageBox.ButtonRole.YesRole)
            box.addButton(tr("Not now"), QMessageBox.ButtonRole.NoRole)
            box.exec()
            if box.clickedButton() is yes and any(v["path"] == vol["path"] for v in self.pending):
                self._wait(tr("Looking for games on %1…").replace("%1", vol["name"]))
                self.monitor.scanVolume(vol["path"])
                return                        # resumes in scanned()
            self.pending = self.pending[1:]

    def scanned(self, res: dict) -> None:
        self._close_wait()
        if res.get("error") or not res.get("total"):
            self._report(res)
            return
        found = "\n".join(f"  • {p['name']}: {p['count']}" for p in res.get("platforms", []))
        text = tr("%1 game(s), %2:").replace("%1", str(res["total"])).replace("%2", res.get("sizeText", "")) \
            + "\n" + found + "\n\n" + (tr("Free in the internal memory: %1").replace("%1", res.get("freeText", ""))
                                       if res.get("canCopy") else
                                       tr("Not enough free space to copy (%1 free). They can be played from the device.")
                                       .replace("%1", res.get("freeText", "")))
        box = _box(QMessageBox.Icon.Question, tr("Games found"), text)
        copy = box.addButton(tr("Copy to internal memory"), QMessageBox.ButtonRole.AcceptRole)
        copy.setEnabled(bool(res.get("canCopy")))
        link = box.addButton(tr("Play from the device"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        if clicked in (copy, link) and any(v["path"] == res["path"] for v in self.pending):
            mode = "copy" if clicked is copy else "link"
            self._wait(tr("Copying games to the internal memory…") if mode == "copy"
                       else tr("Adding the games to your library…"), determinate=mode == "copy")
            self.monitor.importVolume(res["path"], mode)
            return
        self.pending = [v for v in self.pending if v["path"] != res["path"]]
        self.ask()

    def progress(self, _path: str, pct: int) -> None:
        if self.busy and self.busy.maximum() == 100:
            self.busy.setValue(pct)

    def finished(self, res: dict) -> None:
        self._close_wait()
        self._report(res)

    def _report(self, res: dict) -> None:
        self.pending = [v for v in self.pending if v["path"] != res.get("path")]
        if res.get("error"):
            QMessageBox.warning(None, "Big ForlinxOS", res["error"])
        else:
            if res.get("total"):
                head = (tr("Games copied to the internal memory: %1") if res.get("mode") == "copy"
                        else tr("Games added to your library: %1")).replace("%1", str(res["total"]))
                text = head + "\n" + "\n".join(f"  • {p['name']}: {p['count']}" for p in res.get("platforms", []))
            else:
                text = tr("No games were found on this device.")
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
