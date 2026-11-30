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
        self.monitor.foldersCreated.connect(self.folders_created)
        self.monitor.trashFinished.connect(self.trash_finished)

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
            folders = None
            if vol.get("writable") and vol.get("missingFolders"):
                box.setInformativeText(
                    tr("Tip: create one folder per console in %1 on this device (a README lists the formats of each). "
                       "A game in its console's folder is always found.").replace("%1", vol.get("folderRoot", "")))
                folders = box.addButton(tr("Create console folders"), QMessageBox.ButtonRole.ActionRole)
            box.addButton(tr("Not now"), QMessageBox.ButtonRole.NoRole)
            box.exec()
            still_there = any(v["path"] == vol["path"] for v in self.pending)
            if box.clickedButton() is yes and still_there:
                self._scan(vol)
                return                        # resumes in scanned()
            if folders is not None and box.clickedButton() is folders and still_there:
                self.monitor.createFolders(vol["path"])
                return                        # resumes in folders_created()
            self.pending = self.pending[1:]

    def _scan(self, vol: dict) -> None:
        self._wait(tr("Looking for games on %1…").replace("%1", vol["name"]))
        self.monitor.scanVolume(vol["path"])

    def folders_created(self, res: dict) -> None:
        vol = next((v for v in self.pending if v["path"] == res["path"]), None)
        if vol is None:
            return
        if res.get("error"):
            QMessageBox.warning(None, "Big ForlinxOS", res["error"])
            self.pending = self.pending[1:]
            self.ask()
            return
        box = _box(QMessageBox.Icon.Information, tr("Console folders"),
                   tr("%1 folder(s) created in %2 on the device. Put each game in its console's folder "
                      "(on a computer, for example) and look for games again.")
                   .replace("%1", str(res["created"])).replace("%2", res["root"]))
        yes = box.addButton(tr("Look for games"), QMessageBox.ButtonRole.YesRole)
        box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
        box.exec()
        if box.clickedButton() is yes and any(v["path"] == vol["path"] for v in self.pending):
            self._scan(vol)
            return
        self.pending = self.pending[1:]
        self.ask()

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
        vol = next((v for v in self.pending if v["path"] == res.get("path")), None)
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
                text += "\n\n" + tr("Found, but they cannot be played here (not added): %1").replace(
                    "%1", str(len(res["unsupported"]))) + "\n" + "\n".join(
                    f"  {'⚠' if u.get('damaged') else '•'} {u['title']} — {u['reason']}" for u in res["unsupported"][:10])
            if res.get("missingParents"):
                text += "\n\n" + tr("Some games are variants and also need their main set: %1").replace(
                    "%1", ", ".join(n + ".zip" for n in res["missingParents"]))
            box = _box(QMessageBox.Icon.Information, "Big ForlinxOS", text)
            box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
            trash = None
            if res.get("damaged") and vol is not None and vol.get("writable"):
                trash = box.addButton(tr("Remove damaged files"), QMessageBox.ButtonRole.DestructiveRole)
            box.exec()
            if trash is not None and box.clickedButton() is trash and self._confirm_trash(res):
                self.pending.insert(0, vol)
                self._wait(tr("Moving to the device's trash…"))
                self.monitor.trashDamaged(vol["path"])
                return                        # resumes in trash_finished()
        self.ask()

    def _confirm_trash(self, res: dict) -> bool:
        box = _box(QMessageBox.Icon.Warning, tr("Damaged files"),
                   tr("Move %1 damaged game(s) to the device's trash? As they are, they cannot run. On a computer "
                      "they can still be restored; empty the trash there to free the space.")
                   .replace("%1", str(res.get("damaged", 0))))
        yes = box.addButton(tr("Move to the device's trash"), QMessageBox.ButtonRole.DestructiveRole)
        no = box.addButton(tr("Keep them"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(no)
        box.exec()
        return box.clickedButton() is yes

    def trash_finished(self, res: dict) -> None:
        self._close_wait()
        self.pending = [v for v in self.pending if v["path"] != res["path"]]
        if res.get("error"):
            QMessageBox.warning(None, "Big ForlinxOS", res["error"])
        else:
            QMessageBox.information(None, "Big ForlinxOS",
                                    tr("Moved to the device's trash: %1 file(s).").replace("%1", str(res["trashed"])))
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
