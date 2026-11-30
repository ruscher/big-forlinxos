# SPDX-License-Identifier: GPL-3.0-or-later
"""A plugged-in drive is offered once per plug-in, not once per launcher:
switching between game and desktop mode restarts the launcher (and the desktop
prompt runs too), and the same drive must not be asked about again."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import media
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])


class OfferOnce(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.offered = Path(self.tmp.name) / "run" / "media-offered"
        self.vol = media.Volume("/run/media/big/GAMES", "SSD (GAMES)", 10 ** 12, "/dev/sda1", "731")

    def tearDown(self):
        self.tmp.cleanup()

    def test_claim_is_given_once_per_mount(self):
        self.assertTrue(media.claim_offer(self.vol.offer_key, self.offered))
        self.assertFalse(media.claim_offer(self.vol.offer_key, self.offered))
        # unplugged and plugged in again: the kernel gives the mount a new id
        again = media.Volume(self.vol.path, self.vol.name, self.vol.size, self.vol.device, "802")
        self.assertTrue(media.claim_offer(again.offer_key, self.offered))

    def monitor(self):
        m = media.MediaMonitor(startup_delay_ms=10 ** 9)
        m._poll.stop()
        added = []
        m.volumeAdded.connect(added.append)
        return m, added

    def test_a_second_launcher_does_not_ask_again(self):
        with mock.patch.object(media, "OFFERED_FILE", self.offered), \
                mock.patch.object(media, "volumes", lambda: [self.vol]), \
                mock.patch.object(media, "prune_links", lambda: 0), \
                mock.patch.object(media.Volume, "as_map", lambda v: {"path": v.path}):
            first, asked_first = self.monitor()
            first.refresh()
            second, asked_second = self.monitor()        # the session switched
            second.refresh()
        self.assertEqual(asked_first, [{"path": self.vol.path}])
        self.assertEqual(asked_second, [])

    def test_searches_run_at_low_priority(self):
        m, _ = self.monitor()
        started = []
        with mock.patch.object(media.shutil, "which", lambda name: f"/usr/bin/{name}"), \
                mock.patch.object(media.QProcess, "start", lambda proc: started.append(
                    (proc.program(), proc.arguments()))):
            m._run("/run/media/big/GAMES", ["--dry-run", "/x"], lambda *a: None)
        program, args = started[0]
        self.assertEqual(program, "ionice")
        self.assertEqual(args[:6], ["-c", "2", "-n", "7", "nice", "-n"])
        self.assertIn(media.IMPORTER, args)


if __name__ == "__main__":
    unittest.main()
