# SPDX-License-Identifier: GPL-3.0-or-later
"""A plugged-in drive is offered once per plug-in, not once per launcher:
switching between game and desktop mode restarts the launcher (and the desktop
prompt runs too), and the same drive must not be asked about again."""
import json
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


class OrganiseFlow(unittest.TestCase):
    def test_summary_lists_every_game_of_the_plan(self):
        entries = [{"id": f"e{i}", "title": f"Game {i}", "platform": "snes", "action": "move", "selected": i % 2 == 0,
                    "confidence": "high", "size": 1024, "moves": [{"src": f"D/G{i}.sfc", "dst": f"Jogos/SNES/G{i}.sfc"}]}
                   for i in range(40)]
        entries.append({"id": "k", "title": "Kept", "platform": "snes", "action": "keep", "moves": []})
        s = media.organize_summary({"plan": "/v/.bigforlinx/operations/x.json", "entries": entries,
                                    "counts": {"organised": 3, "incompatible": 1, "damaged": 2, "unknown": 9}})
        self.assertEqual(len(s["entries"]), 40)                  # not just the first few
        self.assertEqual((s["toMove"], s["organised"], s["problems"], s["unknown"]), (20, 3, 3, 9))
        self.assertEqual(s["entries"][0]["platform"], "Super Nintendo")
        self.assertEqual((s["entries"][1]["from"], s["entries"][1]["to"]), ("D/G1.sfc", "Jogos/SNES/G1.sfc"))

    def test_progress_lines_with_and_without_a_title(self):
        m = media.MediaMonitor(startup_delay_ms=10 ** 9)
        m._poll.stop()
        pct, org = [], []
        m.importProgress.connect(lambda p, n: pct.append(n))
        m.organizeProgress.connect(lambda p, d, t, title: org.append((d, t, title)))

        class Proc:
            def __init__(self, text):
                self.text = text

            def readAllStandardError(self):
                return self.text.encode()
        m._stderr_text = ""
        m._stderr(Proc("PROGRESS 50 200\nPROGRESS 3 10\tTekken 3\tpsx\nPROGRESS bad\n"), "/v")
        self.assertEqual(pct, [25, 30])
        self.assertEqual(org, [(3, 10, "Tekken 3")])

    def test_resume_uses_the_plans_own_selection(self):
        m = media.MediaMonitor(startup_delay_ms=10 ** 9)
        m._poll.stop()
        runs = []
        with mock.patch.object(m, "_run", lambda path, args, done, tool=None: runs.append(args)):
            m.organizeVolume("/v", "/v/.bigforlinx/operations/x.json", [])
            m.organizeVolume("/v", "/v/.bigforlinx/operations/x.json", ["e1", "e4"])
        self.assertNotIn("--only", runs[0])
        self.assertEqual(runs[1][-2:], ["--only", "e1,e4"])


class TrashDamaged(unittest.TestCase):
    def test_uses_the_plan_the_user_saw(self):
        m = media.MediaMonitor(startup_delay_ms=10 ** 9)
        m._poll.stop()
        runs = []
        with tempfile.NamedTemporaryFile(suffix=".json") as plan, \
                mock.patch.object(m, "_run", lambda path, args, done, tool=media.IMPORTER: runs.append((tool, args))), \
                mock.patch.object(media.shutil, "which", lambda n: "/usr/bin/" + n):
            m._planned("/v", 0, json.dumps({"plan": plan.name, "entries": [], "counts": {}}), "", {"total": 1})
            m.trashDamaged("/v")
        self.assertEqual(runs[-1], (media.ORGANIZER, ["trash-games", "/v", plan.name, "--damaged"]))


if __name__ == "__main__":
    unittest.main()
