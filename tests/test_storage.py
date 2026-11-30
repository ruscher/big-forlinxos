# SPDX-License-Identifier: GPL-3.0-or-later
"""Storage and games: devices with their trash and history, restore / delete /
empty / undo through the same rules as everywhere else, and the library
relinked afterwards."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import library, media, organizer, storage
from PySide6.QtCore import QCoreApplication, QObject, Signal

APP = QCoreApplication.instance() or QCoreApplication([])


class FakeMonitor(QObject):
    volumeAdded = Signal("QVariantMap")
    volumeRemoved = Signal(str)

    def __init__(self):
        super().__init__()
        self.relinked = []

    def relink(self, path):
        self.relinked.append(path)


class FakeHome(QObject):
    libraryChanged = Signal()

    def __init__(self, lib):
        super().__init__()
        self.lib = lib

    def unhideGame(self, path):
        self.lib.set_hidden(path, False)


class StoragePageBackend(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.vol = Path(self.tmp.name) / "USB"
        (self.vol / "Downloads").mkdir(parents=True)
        (self.vol / "Downloads" / "Metroid.gba").write_bytes(b"\0" * 4096)
        (self.vol / "Old.gba").write_bytes(b"\1" * 4096)
        self.lib = library.Library(Path(self.tmp.name) / "Jogos", Path(self.tmp.name) / "state.json")
        self.lib.games = {"h": library.Game("h", "gba", "Hidden", 1, hidden=True)}
        self.mon, self.home = FakeMonitor(), FakeHome(self.lib)
        self.sc = storage.StorageCenter(self.mon, self.home)
        self.vols = mock.patch.object(media, "volumes", lambda: [media.Volume(str(self.vol), "USB", 10 ** 9, "/dev/x")])
        self.vols.start()

    def tearDown(self):
        self.vols.stop()
        self.tmp.cleanup()

    def test_trash_restore_delete_empty(self):
        g1 = organizer.trash_game(self.vol, [self.vol / "Old.gba"], {"Title": "Old", "Platform": "gba"})
        [dev] = self.sc.devices
        self.assertEqual((dev["trashCount"], dev["history"]), (1, 0))
        [item] = self.sc.trash(str(self.vol))
        self.assertEqual((item["title"], item["platformName"]), ("Old", "Game Boy Advance"))
        self.sc.restore(str(self.vol), g1)
        self.assertTrue((self.vol / "Old.gba").exists())
        self.assertEqual(self.mon.relinked, [str(self.vol)])          # the library follows
        g2 = organizer.trash_game(self.vol, [self.vol / "Old.gba"], {"Title": "Old"})
        self.sc.deleteForever(str(self.vol), g2)
        self.assertEqual(self.sc.trash(str(self.vol)), [])
        organizer.trash_game(self.vol, [self.vol / "Downloads" / "Metroid.gba"], {"Title": "Metroid"})
        self.sc.emptyTrash(str(self.vol))
        self.assertEqual(self.sc.devices[0]["trashCount"], 0)

    def test_history_and_undo(self):
        _, plan = organizer.scan(self.vol)
        organizer.apply(self.vol, plan)
        [h] = self.sc.history(str(self.vol))
        self.assertEqual(h["done"], 2)
        self.sc.undo(str(self.vol), h["file"])
        self.assertTrue((self.vol / "Downloads" / "Metroid.gba").exists())
        self.assertEqual(self.sc.history(str(self.vol)), [])           # nothing done any more

    def test_hidden_games_come_back(self):
        self.assertEqual([g["title"] for g in self.sc.hidden], ["Hidden"])
        self.sc.unhide("h")
        self.assertEqual(self.sc.hidden, [])


if __name__ == "__main__":
    unittest.main()
