# SPDX-License-Identifier: GPL-3.0-or-later
"""Controller mapping logic: defaults, translation to the virtual Xbox 360
controller, the assistant's capture, the files and the pause."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import padmap as pm

XPAD_KEYS = {pm.BTN_SOUTH, pm.BTN_EAST, pm.BTN_NORTH, pm.BTN_WEST, pm.BTN_TL, pm.BTN_TR,
             pm.BTN_SELECT, pm.BTN_START, pm.BTN_MODE, pm.BTN_THUMBL, pm.BTN_THUMBR}
XPAD_ABS = {pm.ABS_X: (-32768, 32767), pm.ABS_Y: (-32768, 32767), pm.ABS_Z: (0, 255),
            pm.ABS_RX: (-32768, 32767), pm.ABS_RY: (-32768, 32767), pm.ABS_RZ: (0, 255),
            pm.ABS_HAT0X: (-1, 1), pm.ABS_HAT0Y: (-1, 1)}
# a cheap USB pad: buttons from BTN_TRIGGER, sticks 0..255, Z/RZ = right stick
GENERIC_ABS = {pm.ABS_X: (0, 255), pm.ABS_Y: (0, 255), pm.ABS_Z: (0, 255), pm.ABS_RZ: (0, 255),
               pm.ABS_HAT0X: (-1, 1), pm.ABS_HAT0Y: (-1, 1)}


class Defaults(unittest.TestCase):
    def test_xpad_is_identity(self):
        m = pm.default_mapping(XPAD_KEYS, XPAD_ABS)
        self.assertEqual(m["a"], {"t": "key", "c": pm.BTN_SOUTH})
        self.assertEqual(m["x"], {"t": "key", "c": pm.BTN_NORTH})       # xpad's BTN_X
        self.assertEqual(m["lt"], {"t": "abs", "c": pm.ABS_Z, "d": 1, "r": 0})
        self.assertEqual(m["dpup"], {"t": "abs", "c": pm.ABS_HAT0Y, "d": -1, "r": 0})
        self.assertEqual(m["rx"]["c"], pm.ABS_RX)

    def test_generic_pad_right_stick_on_z(self):
        m = pm.default_mapping({0x120, 0x121}, GENERIC_ABS)
        self.assertEqual((m["rx"]["c"], m["ry"]["c"]), (pm.ABS_Z, pm.ABS_RZ))
        self.assertNotIn("lt", m)
        self.assertNotIn("a", m)                  # unknown buttons: the assistant asks


class Translation(unittest.TestCase):
    def test_xpad_identity_round_trip(self):
        mp = pm.Mapper(pm.default_mapping(XPAD_KEYS, XPAD_ABS), XPAD_ABS)
        self.assertEqual(mp.feed(pm.EV_KEY, pm.BTN_SOUTH, 1), [(pm.EV_KEY, pm.BTN_SOUTH, 1)])
        self.assertEqual(mp.feed(pm.EV_KEY, pm.BTN_SOUTH, 2), [])           # repeat
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_HAT0Y, -1), [(pm.EV_ABS, pm.ABS_HAT0Y, -1)])
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_HAT0Y, 0), [(pm.EV_ABS, pm.ABS_HAT0Y, 0)])
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_Z, 255), [(pm.EV_ABS, pm.ABS_Z, 255)])
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_X, 32767), [(pm.EV_ABS, pm.ABS_X, 32767)])
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_X, -32768), [(pm.EV_ABS, pm.ABS_X, -32768)])

    def test_swapped_buttons_dpad_buttons_and_inverted_stick(self):
        m = {"a": {"t": "key", "c": 0x121}, "b": {"t": "key", "c": 0x120},
             "dpup": {"t": "key", "c": 0x12c}, "dpdown": {"t": "key", "c": 0x12e},
             "ly": {"t": "abs", "c": pm.ABS_Y, "d": -1}, "rt": {"t": "key", "c": 0x127}}
        mp = pm.Mapper(m, GENERIC_ABS)
        self.assertEqual(mp.feed(pm.EV_KEY, 0x120, 1), [(pm.EV_KEY, pm.BTN_EAST, 1)])
        self.assertEqual(mp.feed(pm.EV_KEY, 0x12c, 1), [(pm.EV_ABS, pm.ABS_HAT0Y, -1)])
        self.assertEqual(mp.feed(pm.EV_KEY, 0x12e, 1), [(pm.EV_ABS, pm.ABS_HAT0Y, 0)])   # both: neutral
        self.assertEqual(mp.feed(pm.EV_KEY, 0x12c, 0), [(pm.EV_ABS, pm.ABS_HAT0Y, 1)])
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_Y, 0), [(pm.EV_ABS, pm.ABS_Y, 32767)])  # up -> down
        self.assertEqual(mp.feed(pm.EV_KEY, 0x127, 1), [(pm.EV_ABS, pm.ABS_RZ, 255)])
        self.assertEqual(mp.values["rt"], 1.0)

    def test_axis_as_button_has_hysteresis(self):
        mp = pm.Mapper({"lb": {"t": "abs", "c": pm.ABS_Z, "d": 1, "r": 0}}, {pm.ABS_Z: (0, 255)})
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_Z, 100), [(pm.EV_KEY, pm.BTN_TL, 0)])
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_Z, 140), [(pm.EV_KEY, pm.BTN_TL, 1)])
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_Z, 110), [])               # still held
        self.assertEqual(mp.feed(pm.EV_ABS, pm.ABS_Z, 60), [(pm.EV_KEY, pm.BTN_TL, 0)])


class Assistant(unittest.TestCase):
    def test_button_axis_direction_and_release(self):
        cap = pm.Capture(GENERIC_ABS)
        cap.start({pm.ABS_X: 128, pm.ABS_Y: 128, pm.ABS_HAT0X: 0})
        self.assertEqual(cap.feed(pm.EV_KEY, 0x122, 1, "button"), {"t": "key", "c": 0x122})
        self.assertFalse(cap.idle())
        cap.feed(pm.EV_KEY, 0x122, 0, "button")
        self.assertTrue(cap.idle())
        cap.start({pm.ABS_X: 128})
        self.assertIsNone(cap.feed(pm.EV_ABS, pm.ABS_X, 160, "axis"))         # small: noise
        self.assertEqual(cap.feed(pm.EV_ABS, pm.ABS_X, 10, "axis"), {"t": "abs", "c": pm.ABS_X, "d": -1})
        self.assertIsNone(cap.feed(pm.EV_ABS, pm.ABS_X, 0, "axis"))           # once per push
        cap.feed(pm.EV_ABS, pm.ABS_X, 127, "axis")
        self.assertTrue(cap.idle())
        cap.start({pm.ABS_HAT0X: 0})
        self.assertEqual(cap.feed(pm.EV_ABS, pm.ABS_HAT0X, 1, "dpad"),
                         {"t": "abs", "c": pm.ABS_HAT0X, "d": 1, "r": 0})
        self.assertIsNone(pm.Capture(GENERIC_ABS).feed(pm.EV_KEY, 0x122, 1, "axis"))   # a stick needs an axis

    def test_same_source(self):
        self.assertTrue(pm.same_source({"t": "key", "c": 1}, {"t": "key", "c": 1}))
        self.assertFalse(pm.same_source({"t": "abs", "c": 0, "d": 1}, {"t": "abs", "c": 0, "d": -1}))


class Files(unittest.TestCase):
    def test_save_load_delete_and_stamp(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d)
            key = pm.device_key(0x0079, 0x0011, "DragonRise Inc. Generic USB Joystick")
            self.assertEqual(key, "0079-0011-dragonrise-inc-generic-usb-joystick")
            s0 = pm.config_stamp(cfg)
            pm.save_mapping(key, "pad", {"a": {"t": "key", "c": 0x122}, "bogus": {"t": "key", "c": 1}}, cfg)
            self.assertEqual(pm.load_mapping(key, cfg), {"a": {"t": "key", "c": 0x122}})
            self.assertNotEqual(pm.config_stamp(cfg), s0)
            pm.delete_mapping(key, cfg)
            self.assertIsNone(pm.load_mapping(key, cfg))

    def test_pause_goes_stale(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "padmap.pause"
            self.assertFalse(pm.paused(pause=f))
            f.touch()
            self.assertTrue(pm.paused(pause=f))
            old = time.time() - pm.PAUSE_STALE - 1
            os.utime(f, (old, old))
            self.assertFalse(pm.paused(pause=f))

    def test_virtual_devices_are_never_mapped(self):
        self.assertTrue(pm.is_virtual(pm.VIRTUAL_NAME, "bigforlinx-padmap/usb-1"))
        self.assertTrue(pm.is_virtual("Sunshine (libvirtualhid) X-Box 360 Controller", ""))
        self.assertFalse(pm.is_virtual(pm.VIRTUAL_NAME, "usb-xhci-hcd.0.auto-1/input0"))

    def test_mapped_controller_is_hidden_from_games(self):
        """The grabbed controller took a RetroArch port of its own: the real
        player ended up as player 3 in a two-player game."""
        with tempfile.TemporaryDirectory() as d:
            other, mine = Path(d) / "ana", Path(d) / "big"
            key = pm.device_key(0x3537, 0x1041, "Zikway HID gamepad")
            pm.save_mapping(key, "Zikway HID gamepad", {"a": {"t": "key", "c": 0x122}}, mine)
            phys = "usb-xhci-hcd.6.auto-1.3/input0"
            self.assertTrue(pm.hidden_from_games("Zikway HID gamepad", phys, 0x3537, 0x1041, mine))
            # its virtual Xbox 360 controller, other controllers, remote players: games keep them
            self.assertFalse(pm.hidden_from_games(pm.VIRTUAL_NAME, f"{pm.VIRTUAL_PHYS}/{phys}",
                                                  pm.VIRTUAL_VENDOR, pm.VIRTUAL_PRODUCT, mine))
            self.assertFalse(pm.hidden_from_games("8BitDo Pro 2", phys, 0x2DC8, 0x6006, mine))
            self.assertFalse(pm.hidden_from_games("Sunshine (libvirtualhid) X-Box 360 Controller", "",
                                                  0x045E, 0x028E, mine))
            # only the seat's user counts: their padmapd is the one that grabs
            self.assertFalse(pm.hidden_from_games("Zikway HID gamepad", phys, 0x3537, 0x1041, other))
            self.assertFalse(pm.hidden_from_games("Zikway HID gamepad", phys, 0x3537, 0x1041, None))
            pm.delete_mapping(key, mine)
            self.assertFalse(pm.hidden_from_games("Zikway HID gamepad", phys, 0x3537, 0x1041, mine))

    def test_mapping_changes_ask_udev_to_look_again(self):
        """Saved or deleted with the controller plugged in: no replug needed."""
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            self.assertTrue(pm.request_udev_refresh(folder))
            self.assertTrue((folder / f"user-{os.getuid()}").is_file())
            self.assertFalse(pm.request_udev_refresh(folder / "missing"))
        from bigforlinx_home import padmapd
        daemon = padmapd.Daemon()
        calls = []
        with mock.patch.object(pm, "request_udev_refresh", lambda: calls.append(1)), \
             mock.patch.object(pm, "paused", return_value=True):
            for stamp in (("a",), ("a",), ("b",)):
                with mock.patch.object(pm, "config_stamp", return_value=stamp):
                    daemon.scan()
        self.assertEqual(len(calls), 2)      # started, then one mapping change

    def test_udev_rule_hides_mapped_controllers_after_uaccess(self):
        tree = Path(__file__).resolve().parents[1]
        system = tree / "launcher/system"
        rule = (system / "75-bigforlinx-padmap.rules").read_text()
        self.assertIn('IMPORT{program}="/usr/lib/bigforlinx/padmap-hidden %k"', rule)
        self.assertIn('ENV{BIGFORLINX_PADMAP}=="1", ENV{ID_INPUT_JOYSTICK}=""', rule)
        helper = system / "padmap-hidden"
        self.assertTrue(os.access(helper, os.X_OK))
        text = helper.read_text()
        self.assertIn("hidden_from_games", text)
        self.assertIn("sd_seat_get_active", text)
        path_unit = (system / "bigforlinx-padmap-udev.path").read_text()
        self.assertIn(f"PathChanged={pm.UDEV_REFRESH}", path_unit)
        self.assertIn("padmap-hidden --refresh", (system / "bigforlinx-padmap-udev.service").read_text())
        pkgbuild = (tree / "packages/bigforlinx-home/PKGBUILD").read_text()
        for installed in ("/usr/lib/bigforlinx/padmap-hidden", "/usr/lib/udev/rules.d/75-bigforlinx-padmap.rules",
                          "bigforlinx-padmap-udev.path", "bigforlinx-padmap-udev.service",
                          "multi-user.target.wants"):
            self.assertIn(installed, pkgbuild)



class Names(unittest.TestCase):
    def test_mapped_controller_listed_once_with_its_real_name(self):
        from types import SimpleNamespace as D

        from bigforlinx_home.gamepad import display_names
        real = D(name="8BitDo Pro 2", phys="usb-xhci-hcd.1.auto-1/input0")
        twin = D(name=pm.VIRTUAL_NAME, phys="bigforlinx-padmap/usb-xhci-hcd.1.auto-1/input0")
        other = D(name="Sunshine (libvirtualhid) X-Box 360 Controller", phys="")
        self.assertEqual(sorted(display_names([real, twin, other])),
                         ["8BitDo Pro 2", "Sunshine (libvirtualhid) X-Box 360 Controller"])
        self.assertEqual(display_names([real]), ["8BitDo Pro 2"])



class WrongMode(unittest.TestCase):
    def test_controller_in_a_vendor_mode_is_named(self):
        import tempfile as _t

        from bigforlinx_home.controllers import wrong_mode_controllers
        with _t.TemporaryDirectory() as d:
            for name, vid, pid in (("3-1.1", "3537", "2106"), ("3-1.3", "046d", "c534")):
                dev = Path(d) / name
                dev.mkdir()
                (dev / "idVendor").write_text(vid + "\n")
                (dev / "idProduct").write_text(pid + "\n")
            self.assertEqual(wrong_mode_controllers(d), ["GameSir / Zikway"])


if __name__ == "__main__":
    unittest.main()
