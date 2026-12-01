# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings > Rescan game library also searches the connected storage
devices again: a game copied to an imported device after it was plugged in
shows up; a device never imported is asked about, never imported unasked."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import media
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])


class LinkedVolumes(unittest.TestCase):
    def test_devices_with_links_in_the_library(self):
        with tempfile.TemporaryDirectory() as t:
            root, games = Path(t) / "media", Path(t) / "Jogos"
            (games / "ps2" / "Multi").mkdir(parents=True)
            (games / "snes").mkdir()
            os.symlink(root / "GAMES/Jogos/PlayStation 2/Black.iso", games / "ps2" / "Black.iso")
            os.symlink(root / "PEN/a.bin", games / "ps2" / "Multi" / "a.bin")
            (games / "snes" / "copied.sfc").write_bytes(b"x")          # a copy: no device
            os.symlink("/elsewhere/x.sfc", games / "snes" / "x.sfc")
            self.assertEqual(media.linked_volumes(games, root), {str(root / "GAMES"), str(root / "PEN")})


class RescanDevices(unittest.TestCase):
    def test_imported_devices_searched_others_asked(self):
        mon = media.MediaMonitor(startup_delay_ms=10 ** 6)
        mon._poll.stop()
        vols = {"/m/GAMES": media.Volume("/m/GAMES", "GAMES", 1, "/dev/sda1", "u1"),
                "/m/PEN": media.Volume("/m/PEN", "PEN", 1, "/dev/sdb1", "u2")}
        asked, done, searched = [], [], []
        mon.volumeAdded.connect(lambda v: asked.append(v["path"]))
        mon.devicesRescanned.connect(done.append)

        def link_after(path, then):
            searched.append(path)
            then({})
            return True
        with mock.patch.object(media, "volumes", lambda: list(vols.values())), \
             mock.patch.object(media, "claim_offer", lambda _k: False), \
             mock.patch.object(media, "prune_links", lambda: 0), \
             mock.patch.object(media, "linked_volumes", lambda: {"/m/GAMES"}), \
             mock.patch.object(mon, "_link_after", link_after):
            mon.rescanDevices()
        self.assertEqual(searched, ["/m/GAMES"])
        self.assertEqual(asked, ["/m/PEN"])
        self.assertEqual(done, [1])


if __name__ == "__main__":
    unittest.main()
