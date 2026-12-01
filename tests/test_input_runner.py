# SPDX-License-Identifier: GPL-3.0-or-later
"""Where the user feels it: controller input (gamepad.py) and starting/ending
games (runner.py). No real device or emulator is used: evdev events are
synthetic and the "emulators" are small scripts on a private PATH."""
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))

from bigforlinx_home import gamepad, runner
from PySide6.QtCore import QCoreApplication, QObject, Qt

APP = QCoreApplication.instance() or QCoreApplication([])
E = gamepad.E


def pad():
    """A GamepadInput without its device scan and reader thread."""
    p = gamepad.GamepadInput.__new__(gamepad.GamepadInput)
    QObject.__init__(p)
    p.game_running = False
    p.suspended = False
    p.last_name = ""
    p.last_path = ""
    p.last_input = {}
    p._held, p._dir_state, p._next_repeat = {}, {}, {}
    p.keys, p.exits = [], []
    p.key.connect(p.keys.append)
    p.exitCombo.connect(lambda: p.exits.append(True))
    return p


def ev(type_, code, value):
    return SimpleNamespace(type=type_, code=code, value=value)


DEV = SimpleNamespace(absinfo=lambda code: SimpleNamespace(min=-32768, max=32767))


@unittest.skipIf(E is None, "python-evdev is needed (pip install evdev)")
class GamepadTests(unittest.TestCase):
    def test_buttons_are_keys_once_per_press(self):
        p = pad()
        p._handle(DEV, ev(E.EV_KEY, E.BTN_SOUTH, 1))
        p._handle(DEV, ev(E.EV_KEY, E.BTN_SOUTH, 0))
        p._handle(DEV, ev(E.EV_KEY, E.BTN_EAST, 1))
        self.assertEqual(p.keys, [Qt.Key.Key_Return, Qt.Key.Key_Escape])

    def test_last_controller_pressed_is_remembered(self):
        p = pad()
        p._handle(SimpleNamespace(name="Sunshine (libvirtualhid) X-Box 360 Controller",
                                  path="/dev/input/event12", absinfo=DEV.absinfo),
                  ev(E.EV_KEY, E.BTN_SOUTH, 1))
        self.assertEqual(p.last_name, "Sunshine (libvirtualhid) X-Box 360 Controller")
        self.assertEqual(p.last_path, "/dev/input/event12")

    def test_generic_usb_pad_navigates(self):
        self.assertTrue(gamepad.is_gamepad({E.BTN_TRIGGER, E.BTN_THUMB, E.BTN_THUMB2}))
        self.assertFalse(gamepad.is_gamepad({E.BTN_TRIGGER, E.KEY_A, E.KEY_SPACE}))     # a keyboard
        p = pad()
        for code in (E.BTN_THUMB2, E.BTN_THUMB, E.BTN_BASE4):
            p._handle(DEV, ev(E.EV_KEY, code, 1))
        self.assertEqual(p.keys, [Qt.Key.Key_Return, Qt.Key.Key_Escape, Qt.Key.Key_Menu])

    def test_settings_reading_the_pad_mutes_the_menus(self):
        p = pad()
        p.suspended = True
        p._handle(DEV, ev(E.EV_KEY, E.BTN_SOUTH, 1))
        self.assertEqual(p.keys, [])

    def test_analog_stick_moves_once_until_it_returns(self):
        p = pad()
        for v in (30000, 31000, 32000):                     # held right: one step
            p._handle(DEV, ev(E.EV_ABS, E.ABS_X, v))
        p._handle(DEV, ev(E.EV_ABS, E.ABS_X, 0))             # back to the centre
        p._handle(DEV, ev(E.EV_ABS, E.ABS_X, 30000))         # right again: a new step
        p._handle(DEV, ev(E.EV_ABS, E.ABS_X, 10000))         # inside the dead zone: nothing
        self.assertEqual(p.keys, [Qt.Key.Key_Right, Qt.Key.Key_Right])

    def test_held_direction_repeats_after_the_delay(self):
        p = pad()
        p._handle(DEV, ev(E.EV_KEY, E.BTN_DPAD_DOWN, 1))
        p._repeat()                                           # before the delay: no repeat
        self.assertEqual(p.keys, [Qt.Key.Key_Down])
        p._next_repeat[Qt.Key.Key_Down] = time.monotonic() - 0.01
        p._repeat()
        self.assertEqual(p.keys, [Qt.Key.Key_Down, Qt.Key.Key_Down])
        p._handle(DEV, ev(E.EV_KEY, E.BTN_DPAD_DOWN, 0))      # released: repeating stops
        self.assertEqual(p._next_repeat, {})

    def test_during_a_game_only_the_exit_combo_counts(self):
        p = pad()
        p.game_running = True
        p._handle(DEV, ev(E.EV_KEY, E.BTN_SOUTH, 1))
        p._handle(DEV, ev(E.EV_KEY, E.BTN_SELECT, 1))
        p._handle(DEV, ev(E.EV_KEY, E.BTN_START, 1))
        self.assertEqual(p.keys, [])                          # the game owns the pad
        p._check_combo()
        self.assertEqual(p.exits, [])                         # not held 1 s yet
        old = time.monotonic() - 1.5
        p._held[E.BTN_SELECT] = p._held[E.BTN_START] = old
        p._check_combo()
        self.assertEqual(p.exits, [True])
        self.assertEqual(p._held, {})                         # one exit per combo

    def test_guide_held_one_second_also_exits(self):
        p = pad()
        p.game_running = True
        p._held[E.BTN_MODE] = time.monotonic() - 1.2
        p._check_combo()
        self.assertEqual(p.exits, [True])

    def test_start_alone_held_three_seconds_exits(self):
        # an Xbox streaming the board: the guide button is the console's and
        # SELECT opens Moonlight's menu; START is the button left to it
        p = pad()
        p.game_running = True
        p._held[E.BTN_START] = time.monotonic() - 1.5        # a pause, not an exit
        p._check_combo()
        self.assertEqual(p.exits, [])
        p._held[E.BTN_START] = time.monotonic() - 3.2
        p._check_combo()
        self.assertEqual(p.exits, [True])
        self.assertEqual(p._held, {})

    def test_generic_pad_start_held_also_exits(self):
        p = pad()
        p.game_running = True
        p._held[E.BTN_BASE4] = time.monotonic() - 3.2
        p._check_combo()
        self.assertEqual(p.exits, [True])

    def test_exit_combo_is_ignored_in_the_launcher(self):
        p = pad()
        p._held[E.BTN_SELECT] = p._held[E.BTN_START] = time.monotonic() - 5
        p._check_combo()
        self.assertEqual(p.exits, [])


def script(directory: Path, name: str, body: str) -> None:
    f = directory / name
    f.write_text("#!/bin/sh\n" + body)
    f.chmod(f.stat().st_mode | stat.S_IXUSR)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.bin = Path(self.tmp.name)
        self.old_path = os.environ["PATH"]
        os.environ["PATH"] = f"{self.bin}:{self.old_path}"
        self.r = runner.Runner()
        self.finished = []
        self.r.finished.connect(lambda label, code, secs: self.finished.append((label, code)))

    def tearDown(self):
        os.environ["PATH"] = self.old_path
        self.tmp.cleanup()

    def wait(self, seconds):
        end = time.time() + seconds
        while time.time() < end and self.r.running:
            APP.processEvents()
            time.sleep(0.02)
        APP.processEvents()

    def test_retroarch_quits_on_the_quit_command(self):
        # stands in for RetroArch: exits cleanly when QUIT arrives on stdin
        script(self.bin, "retroarch", 'while read -r line; do [ "$line" = QUIT ] && exit 0; done\n')
        self.assertTrue(self.r.run(["retroarch", "-L", "core.so", "game"], "Game"))
        self.r.stop()
        t0 = time.time()
        self.wait(3)
        self.assertFalse(self.r.running)
        self.assertLess(time.time() - t0, 2.5)                # well before the SIGTERM fallback
        self.assertEqual(self.finished, [("Game", 0)])

    def test_an_emulator_that_ignores_everything_is_killed(self):
        # like Play! (PS2) ignoring QUIT, and a program ignoring SIGTERM
        script(self.bin, "retroarch", "trap '' TERM\nwhile :; do sleep 0.1; done\n")
        self.r.run(["retroarch", "game"], "Stubborn")
        self.r.stop()
        self.wait(12)
        self.assertFalse(self.r.running)                      # QUIT -> 3 s SIGTERM -> 5 s SIGKILL
        self.assertEqual(self.finished[0][0], "Stubborn")

    def test_other_programs_get_sigterm(self):
        script(self.bin, "PPSSPPSDL", "while :; do sleep 0.1; done\n")
        self.r.run(["PPSSPPSDL", "game.iso"], "PSP")
        self.r.stop()
        self.wait(4)
        self.assertFalse(self.r.running)

    def test_one_app_at_a_time_and_missing_programs(self):
        failed = []
        self.r.failed.connect(lambda label, why: failed.append(why))
        self.assertFalse(self.r.run(["no-such-emulator-xyz"], "X"))
        script(self.bin, "slow", "sleep 5\n")
        self.assertTrue(self.r.run(["slow"], "A"))
        self.assertFalse(self.r.run(["slow"], "B"))
        self.assertEqual(failed, ["missing", "busy"])
        self.r.stop()
        self.wait(7)

    def test_launcher_only_environment_is_not_inherited(self):
        out = self.bin / "env.txt"
        script(self.bin, "envdump", f'env > "{out}"\n')
        os.environ["MALLOC_ARENA_MAX"] = "2"
        try:
            self.r.run(["envdump"], "env", env={"SDL_VIDEODRIVER": "wayland"})
            self.wait(3)
        finally:
            os.environ.pop("MALLOC_ARENA_MAX", None)
        text = out.read_text()
        self.assertNotIn("MALLOC_ARENA_MAX", text)            # launcher memory tuning stays out
        self.assertIn("SDL_VIDEODRIVER=wayland", text)


if __name__ == "__main__":
    unittest.main()
