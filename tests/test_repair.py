# SPDX-License-Identifier: GPL-3.0-or-later
"""Smart Game Repair: a setup problem is never taken for a damaged game, the
player leaving is never a failure, and only the answers that apply are offered
(destructive ones last, never for a setup problem)."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import library, organizer, repair, runner
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])
DOLPHIN_LOG = ["[INFO] [Content]: Loading content file: /home/big/Jogos/gc/Epic Mickey.rvz",
               "[libretro ERROR] Core file codehandler.bin missing! Open Online Updater -> Core System Files"]


class Diagnose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rom = Path(self.tmp.name) / "Game.gba"
        self.rom.write_bytes(b"\1" * 4096)

    def tearDown(self):
        self.tmp.cleanup()

    def d(self, code=0, secs=2.0, log=(), quit=False, emus=1, path=None, platform="gba"):
        return repair.diagnose(str(path or self.rom), platform, code, secs, quit, list(log), emus)

    def test_the_player_leaving_is_not_a_failure(self):
        self.assertIsNone(self.d(code=-1, secs=1, quit=True))       # exit combo, killed after 5 s
        self.assertIsNone(self.d(code=0, secs=1800))                 # half an hour, quit from the menu
        self.assertIsNone(self.d(code=0, secs=600, log=["BIOS not found, using HLE"]))  # warned, but played

    def test_dolphin_without_its_data_files_is_a_setup_problem(self):
        d = self.d(code=0, secs=6, log=DOLPHIN_LOG, emus=1, platform="gc")
        self.assertEqual(d.reason, "core-files")
        self.assertTrue(d.setup)
        self.assertEqual(d.actions[0], "fix")                        # the fix comes first
        self.assertNotIn("trash", d.actions)                         # the game is fine
        self.assertNotIn("delete", d.actions)

    def test_desktop_gl_core_suggests_another_emulator(self):
        d = self.d(code=1, secs=1, emus=2,
                   log=["[ERROR] Requesting OpenGL context, but RetroArch is compiled against OpenGLES. Cannot use HW context."])
        self.assertEqual(d.reason, "gl-desktop")
        self.assertIn("other", d.actions)
        self.assertNotIn("trash", d.actions)

    def test_a_damaged_file_is_proved_by_the_file(self):
        self.rom.write_bytes(b"")
        d = self.d(code=1, secs=1, log=["[ERROR] Failed to load content."])
        self.assertEqual(d.reason, "damaged:empty")
        self.assertEqual(d.actions[-2:], ["trash", "delete"])        # destructive answers last
        # an intact file that the core refuses is not called damaged
        self.rom.write_bytes(b"\1" * 4096)
        self.assertEqual(self.d(code=1, secs=1, log=["[ERROR] Failed to load content."]).reason, "load-failed")

    def test_crash_and_silent_exit(self):
        self.assertEqual(self.d(code=-1, secs=3).reason, "crashed")
        self.assertEqual(self.d(code=0, secs=1).reason, "failed")
        self.assertIsNone(self.d(code=0, secs=12))                   # a short but normal session

    def test_device_unplugged(self):
        d = self.d(path=Path(self.tmp.name) / "gone" / "Game.gba", code=1, secs=1)
        self.assertEqual(d.reason, "device-gone")
        self.assertNotIn("retry", d.actions)
        self.assertNotIn("trash", d.actions)

    def test_core_data_files_are_linked_into_the_system_folder(self):
        src = Path(self.tmp.name) / "usr-share" / "Sys"
        src.mkdir(parents=True)
        (src / "codehandler.bin").write_bytes(b"x")
        sysdir = Path(self.tmp.name) / "bios"
        with mock.patch.dict(repair.CORE_FILES, {"dolphin_libretro.so": [("dolphin-emu/Sys", str(src), "pkg")]}):
            self.assertEqual(repair.prepare_core_files("dolphin_libretro.so", sysdir), [])
            self.assertTrue((sysdir / "dolphin-emu" / "Sys" / "codehandler.bin").exists())
            self.assertEqual(repair.prepare_core_files("dolphin_libretro.so", sysdir), [])   # idempotent
        with mock.patch.dict(repair.CORE_FILES, {"x.so": [("x/Sys", str(src.parent / "none"), "bigforlinx-x")]}):
            self.assertEqual(repair.prepare_core_files("x.so", sysdir), ["bigforlinx-x"])


class RunnerOutput(unittest.TestCase):
    def test_output_is_kept_and_the_exit_combo_marks_a_user_quit(self):
        r = runner.Runner()
        done = []
        r.finished.connect(lambda *a: done.append(a))
        with mock.patch("sys.stdout"):
            self.assertTrue(r.run(["sh", "-c", "echo one; echo two >&2; sleep 0.2"], "t"))
            end = time.time() + 5
            while not done and time.time() < end:
                APP.processEvents()
                time.sleep(0.01)
        self.assertEqual(r.log_tail(), ["one", "two"])
        self.assertFalse(r.user_quit)
        done.clear()
        with mock.patch("sys.stdout"):
            r.run(["sleep", "30"], "t")
            r.stop()
            end = time.time() + 10
            while not done and time.time() < end:
                APP.processEvents()
                time.sleep(0.01)
        self.assertTrue(r.user_quit)


class Removal(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.media = Path(self.tmp.name) / "media"
        self.vol = self.media / "USB"
        (self.vol / "Jogos" / "PlayStation" / "Tekken").mkdir(parents=True)
        self.cue = self.vol / "Jogos" / "PlayStation" / "Tekken" / "Tekken.cue"
        self.cue.write_text('FILE "Tekken.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
        (self.cue.parent / "Tekken.bin").write_bytes(b"\0" * 2352)
        self.lib = Path(self.tmp.name) / "Jogos" / "psx"
        self.lib.mkdir(parents=True)
        self.link = self.lib / "Tekken.cue"
        self.link.symlink_to(self.cue)

    def tearDown(self):
        self.tmp.cleanup()

    def test_trash_on_the_device_keeps_the_set_together(self):
        from bigforlinx_home import app
        g = library.Game(str(self.link), "psx", "Tekken", 1, problem="damaged:truncated")
        with mock.patch.object(app, "MEDIA_ROOT", self.media):
            ok, err = app.remove_game(self.link, g)
        self.assertTrue(ok, err)
        self.assertFalse(self.link.is_symlink())                     # gone from the library
        [grp] = organizer.trash_list(self.vol)                       # one game, on the device itself
        self.assertEqual((grp["title"], grp["reason"], len(grp["files"])), ("Tekken", "damaged:truncated", 2))

    def test_internal_games_go_to_the_home_trash(self):
        from bigforlinx_home import app
        rom = self.lib / "Local.gba"
        rom.write_bytes(b"\1" * 100)
        g = library.Game(str(rom), "gba", "Local", 100)
        with mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(Path(self.tmp.name) / "share")}), \
                mock.patch.object(app, "MEDIA_ROOT", self.media):
            ok, _ = app.remove_game(rom, g)
        self.assertTrue(ok)
        info = next((Path(self.tmp.name) / "share" / "Trash" / "info").glob("*.trashinfo")).read_text()
        self.assertIn("Path=" + str(rom).replace(" ", "%20"), info)  # absolute, as the home trash wants

    def test_hidden_games_leave_the_library_lists(self):
        lb = library.Library(Path(self.tmp.name) / "Jogos", Path(self.tmp.name) / "state.json")
        lb.games = {"a": library.Game("a", "gba", "A", 1), "b": library.Game("b", "gba", "B", 1)}
        lb.set_hidden("a", True)
        self.assertEqual([g.title for g in lb.visible()], ["B"])
        self.assertEqual([g.title for g in lb.hidden_games()], ["A"])
        lb.record_problem("b", "crashed", "mgba", 1.0)
        self.assertEqual(lb.games["b"].problem, "crashed")
        lb.record_worked("b")
        self.assertEqual((lb.games["b"].problem, lb.games["b"].worked), ("", True))


if __name__ == "__main__":
    unittest.main()
