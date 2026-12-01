# SPDX-License-Identifier: GPL-3.0-or-later
"""Home > Browser (downloads only on a storage device) and the controller as
mouse and keyboard (padmouse.py)."""
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

TOP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOP / "launcher"))
from bigforlinx_home import browser, padmouse


def user_js(profile: Path) -> dict:
    out = {}
    for line in (profile / "user.js").read_text().splitlines():
        if line.startswith("user_pref("):
            key, _, value = line[len("user_pref("):-2].partition(", ")
            out[key.strip('"')] = value
    return out


class Browser(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        for d in self.root.rglob("*"):
            if d.is_dir():
                d.chmod(0o700)
        self.tmp.cleanup()

    def test_downloads_go_to_the_device(self):
        dev = self.root / "media" / "PEN"
        dev.mkdir(parents=True)
        target = browser.prepare(str(dev), 1080, profile=self.root / "profile")
        self.assertEqual(target, dev / "Downloads")
        self.assertTrue(target.is_dir())
        prefs = user_js(self.root / "profile")
        self.assertEqual(prefs["browser.download.dir"], f'"{dev / "Downloads"}"')
        self.assertEqual(prefs["browser.download.folderList"], "2")
        self.assertEqual(prefs["browser.download.useDownloadDir"], "true")
        self.assertEqual(prefs["layout.css.devPixelsPerPx"], '"1.50"')

    def test_no_device_no_download(self):
        old = browser.NO_STORAGE
        browser.NO_STORAGE = self.root / "no-storage"
        try:
            target = browser.prepare(None, 720, profile=self.root / "profile")
        finally:
            browser.NO_STORAGE = old
        self.assertEqual(target, self.root / "no-storage")
        self.assertFalse(stat.S_IMODE(target.stat().st_mode) & 0o222, "the folder must be read-only")
        if os.geteuid() != 0:
            with self.assertRaises(OSError):
                (target / "file.zip").write_bytes(b"x")
        self.assertEqual(user_js(self.root / "profile")["layout.css.devPixelsPerPx"], '"1.00"')

    def test_quotes_in_a_device_name(self):
        self.assertEqual(browser._js('a "b" \\c'), '"a \\"b\\" \\\\c"')

    def test_zoom(self):
        self.assertEqual(browser.zoom_for(2160), 3.0)
        self.assertEqual(browser.zoom_for(480), 1.0)
        self.assertEqual(browser.zoom_for(0), 1.5)


@unittest.skipIf(padmouse.E is None, "python-evdev not installed")
class PadMouse(unittest.TestCase):
    def test_dead_zone_and_curve(self):
        self.assertEqual(padmouse.curve(0.1, -0.1), (0.0, 0.0))
        x, y = padmouse.curve(1.0, 0.0)
        self.assertAlmostEqual(x, 1.0)
        self.assertEqual(y, 0.0)
        half, _ = padmouse.curve(0.5, 0.0)
        self.assertLess(half, 0.5 ** 1.5, "small deflections are slow (precise)")

    def test_profiles_click_and_keys(self):
        E = padmouse.E
        p = padmouse.profiles()
        self.assertEqual(p["desktop"]["a"], ("click", E.BTN_LEFT))
        self.assertEqual(p["desktop"]["b"], ("click", E.BTN_RIGHT))
        self.assertEqual(p["browser"]["b"], ("tap", [E.KEY_LEFTALT, E.KEY_LEFT]))
        self.assertEqual(p["desktop"]["x"], ("keyboard",))
        self.assertNotIn("start", p["browser"], "START held closes the browser (the launcher)")

    def test_fallback_typing_is_layout_safe(self):
        keys = padmouse.fallback_keys()
        self.assertEqual(keys["a"], (padmouse.E.KEY_A, False))
        self.assertEqual(keys["A"], (padmouse.E.KEY_A, True))
        for c in "/;:?'\"ç":
            self.assertNotIn(c, keys, f"{c!r} moves between US and ABNT2")

    def test_stick_normalised_and_generic_pads(self):
        E = padmouse.E

        class Info:
            def __init__(self, lo, hi):
                self.min, self.max = lo, hi

        class Dev:
            def __init__(self, abs_codes):
                self.abs_codes = abs_codes

            def capabilities(self):
                return {E.EV_ABS: [(c, Info(*r)) for c, r in self.abs_codes.items()]}

        xbox = padmouse.Stick(Dev({E.ABS_X: (-32768, 32767), E.ABS_RX: (-32768, 32767), E.ABS_Z: (0, 1023)}))
        self.assertAlmostEqual(xbox.feed(E.ABS_X, 32767)[1], 1.0, places=3)
        self.assertEqual(xbox.feed(E.ABS_Z, 1023), ("lt", 1.0))
        generic = padmouse.Stick(Dev({E.ABS_X: (0, 255), E.ABS_Z: (0, 255), E.ABS_RZ: (0, 255)}))
        name, value = generic.feed(E.ABS_RZ, 0)
        self.assertEqual(name, "ry")
        self.assertAlmostEqual(value, -1.0)


class FakeUInput:
    def __init__(self, *_a, **_k):
        self.events = []

    def write(self, etype, code, value):
        self.events.append((etype, code, value))

    def syn(self):
        self.events.append("syn")

    def close(self):
        pass


@unittest.skipIf(padmouse.E is None, "python-evdev not installed")
class PadMouseEvents(unittest.TestCase):
    """What the virtual mouse and keyboard send for each button."""

    def make(self, profile):
        from unittest import mock

        from PySide6.QtCore import QCoreApplication
        self.app = QCoreApplication.instance() or QCoreApplication([])
        with mock.patch.object(padmouse, "UInput", FakeUInput), \
             mock.patch.object(padmouse.Reader, "start", lambda self: None), \
             mock.patch.object(padmouse, "on_wayland", lambda: True), \
             mock.patch.object(padmouse.shutil, "which", lambda _x: None):
            pm = padmouse.PadMouse(profile)
        return pm

    def keys(self, dev):
        return [(c, v) for e in dev.events if e != "syn" for t, c, v in [e] if t == padmouse.E.EV_KEY]

    def test_desktop_clicks_left_and_right(self):
        E = padmouse.E
        pm = self.make("desktop")
        pm.button("a", True)
        pm.button("a", False)
        pm.button("b", True)
        pm.button("b", False)
        self.assertEqual(self.keys(pm.mouse), [(E.BTN_LEFT, 1), (E.BTN_LEFT, 0), (E.BTN_RIGHT, 1), (E.BTN_RIGHT, 0)])

    def test_browser_back_and_start_left_to_the_launcher(self):
        E = padmouse.E
        pm = self.make("browser")
        pm.button("b", True)
        pm.button("b", False)
        pm.button("start", True)
        pm.button("start", False)
        self.assertEqual(self.keys(pm.kbd), [(E.KEY_LEFTALT, 1), (E.KEY_LEFT, 1), (E.KEY_LEFT, 0), (E.KEY_LEFTALT, 0)])

    def test_select_start_toggle_does_not_also_press_them(self):
        pm = self.make("desktop")
        from unittest import mock
        with mock.patch.object(padmouse, "notify", lambda _t: None):
            pm.button("select", True)
            pm.button("start", True)
            pm.button("start", False)
            pm.button("select", False)
        self.assertFalse(pm.enabled)
        self.assertEqual(self.keys(pm.kbd), [], "no Esc / F12 after the combo")
        pm.button("a", True)
        self.assertNotIn((padmouse.E.BTN_LEFT, 1), self.keys(pm.mouse), "off: A does not click")

    def test_stick_moves_the_pointer_and_scrolls(self):
        E = padmouse.E
        pm = self.make("desktop")
        pm._axis("/dev/input/event9", "lx", 1.0)
        pm._axis("/dev/input/event9", "ry", -1.0)
        for _ in range(10):
            pm.tick()
        rel = [(c, v) for e in pm.mouse.events if e != "syn" for t, c, v in [e] if t == E.EV_REL]
        dx = sum(v for c, v in rel if c == E.REL_X)
        self.assertAlmostEqual(dx, padmouse.POINTER_SPEED * padmouse.TICK * 10, delta=2)
        self.assertTrue(any(c == E.REL_WHEEL and v == 1 for c, v in rel), "stick up scrolls up")
        pm._axis("/dev/input/event9", "lx", 0.0)
        pm._axis("/dev/input/event9", "ry", 0.0)
        pm.tick()
        self.assertFalse(pm.timer.isActive(), "idle sticks stop the timer")

    def test_unplugged_with_the_stick_pushed_stops_the_pointer(self):
        E = padmouse.E
        pm = self.make("desktop")
        pm._axis("/dev/input/event9", "lx", 1.0)
        pm._axis("/dev/input/event9", "hx", -1.0)          # d-pad left held too
        pm.reader.on_drop("/dev/input/event9")              # what Reader._drop calls
        self.app.processEvents()
        pm.mouse.events.clear()
        for _ in range(5):
            pm.tick()
        rel = [e for e in pm.mouse.events if e != "syn" and e[0] == E.EV_REL]
        self.assertEqual(rel, [], "no movement from a controller that is gone")
        self.assertEqual(pm._stick("lx", "ly"), (0.0, 0.0))


if __name__ == "__main__":
    unittest.main()
