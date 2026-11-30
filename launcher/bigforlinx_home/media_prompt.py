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
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressDialog,
    QVBoxLayout,
)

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
        self.monitor.organizeProgress.connect(self.organize_progress)
        self.monitor.organizeFinished.connect(self.organized)
        self.monitor.undoFinished.connect(self.undone)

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
        org = res.get("organize") or {}
        vol = next((v for v in self.pending if v["path"] == res["path"]), None)
        if org.get("offered") and vol is not None and vol.get("writable") and self._offer_organize(res, org):
            return                            # resumes in organized()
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

    # -- organising on the device (same backend as the game mode) -------------
    def _offer_organize(self, res: dict, org: dict) -> bool:
        """True when organising started; False to fall back to copy / play."""
        text = (tr("We found your games!") + "\n\n"
                + tr("%1 identified").replace("%1", str(res.get("total", 0))) + "  ·  "
                + tr("%1 to organise").replace("%1", str(org.get("toMove", 0))) + "  ·  "
                + tr("%1 already organised").replace("%1", str(org.get("organised", 0))) + "  ·  "
                + tr("%1 with problems").replace("%1", str(org.get("problems", 0))) + "\n\n"
                + tr("Organise them into each console's folder in %1 on this device? Nothing is deleted, and you can undo it. "
                     "Games whose identification is not certain stay where they are unless you tick them in the review.")
                .replace("%1", org.get("root", "Jogos")))
        box = _box(QMessageBox.Icon.Question, tr("Games found"), text)
        auto = box.addButton(tr("Organise automatically"), QMessageBox.ButtonRole.AcceptRole)
        auto.setEnabled(org.get("toMove", 0) > 0)
        review = box.addButton(tr("Review the games found"), QMessageBox.ButtonRole.ActionRole)
        play = box.addButton(tr("Play from the device"), QMessageBox.ButtonRole.ActionRole)
        cancel = box.addButton(tr("Cancel"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(auto if org.get("toMove", 0) > 0 else review)
        box.setEscapeButton(cancel)
        box.exec()
        clicked = box.clickedButton()
        if clicked is play:
            self._wait(tr("Adding the games to your library…"))
            self.monitor.importVolume(res["path"], "link")
            return True                       # resumes in finished()
        if clicked is review:
            ids = self._review(org)
            if ids is None:
                return self._offer_organize(res, org)
        elif clicked is auto:
            ids = [e["id"] for e in org["entries"] if e["selected"]]
        else:
            self._next_volume(res["path"])
            return True
        if not ids:
            self._next_volume(res["path"])
            return True
        self._wait(tr("Organising your games…"), determinate=True)
        self.monitor.organizeVolume(res["path"], org["plan"], ids)
        return True

    def _review(self, org: dict) -> list[str] | None:
        """Every game of the plan with a tick box; None when cancelled."""
        dlg = QDialog()
        dlg.setWindowTitle(tr("Review the games found"))
        dlg.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        dlg.resize(820, 560)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel(tr("Tick the games to organise:")))
        lst = QListWidget()
        for e in org.get("entries", []):
            extra = "  ·  " + tr("not certain") if e.get("confidence") == "medium" else ""
            if e.get("action") == "pack":
                extra += "  ·  " + tr("pack into a .zip (a new file)")
            item = QListWidgetItem(f"{e['title']}  ·  {e['platform']}{extra}\n      {e['from']}  →  {e['to']}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if e.get("selected") else Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, e["id"])
            lst.addItem(item)
        lay.addWidget(lst)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dlg.accept)
        buttons.rejected.connect(dlg.reject)
        lay.addWidget(buttons)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return None
        return [lst.item(i).data(Qt.ItemDataRole.UserRole) for i in range(lst.count())
                if lst.item(i).checkState() == Qt.CheckState.Checked]

    def organize_progress(self, _path: str, done: int, total: int, title: str) -> None:
        if self.busy:
            self.busy.setMaximum(max(1, total))
            self.busy.setValue(done)
            self.busy.setLabelText(tr("%1 of %2 games").replace("%1", str(min(done + 1, total)))
                                   .replace("%2", str(total)) + "\n" + title)

    def organized(self, res: dict) -> None:
        self._close_wait()
        if res.get("error"):
            QMessageBox.warning(None, "Big ForlinxOS", res["error"])
            self._next_volume(res["path"])
            return
        lines = [tr("%1 game(s) organised.").replace("%1", str(res.get("done", 0)))]
        lib = res.get("library") or {}
        if lib.get("total"):
            lines.append(tr("Your library now has %1 game(s) from this device.").replace("%1", str(lib["total"])))
        if res.get("skipped"):
            lines.append(tr("%1 left where they were: they changed after the search.").replace("%1", str(res["skipped"])))
        if res.get("failed"):
            lines.append(tr("%1 could not be moved; their files were not touched.").replace("%1", str(res["failed"])))
        box = _box(QMessageBox.Icon.Information, "Big ForlinxOS", "\n".join(lines))
        box.addButton(tr("OK"), QMessageBox.ButtonRole.AcceptRole)
        undo = box.addButton(tr("Undo the organisation"), QMessageBox.ButtonRole.DestructiveRole) \
            if res.get("done") else None
        box.exec()
        if undo is not None and box.clickedButton() is undo:
            self._wait(tr("Putting the games back where they were…"))
            self.monitor.undoOrganize(res["path"], res["plan"])
            return
        self._next_volume(res["path"])

    def undone(self, res: dict) -> None:
        self._close_wait()
        text = res.get("error") or tr("%1 game(s) are back where they were.").replace("%1", str(res.get("undone", 0)))
        if res.get("kept"):
            text += "\n" + tr("%1 stayed in the console folders: they changed after the organisation.").replace(
                "%1", str(res["kept"]))
        QMessageBox.information(None, "Big ForlinxOS", text)
        self._next_volume(res["path"])

    def _next_volume(self, path: str) -> None:
        self.pending = [v for v in self.pending if v["path"] != path]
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
