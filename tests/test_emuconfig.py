# SPDX-License-Identifier: GPL-3.0-or-later
"""The launcher's keys in the emulators' INI files: set, kept, never duplicated."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import emuconfig

_isolation = []


def setUpModule():
    # prepare() also applies the one-time performance tuning (tune_once): it
    # must never reach the real ~/.config of whoever runs the tests
    tmp = tempfile.TemporaryDirectory()
    patch = mock.patch.multiple(emuconfig, TUNING={}, TUNING_FILE=Path(tmp.name) / "tuning.json")
    patch.start()
    _isolation.extend([patch, tmp])


def tearDownModule():
    patch, tmp = _isolation
    patch.stop()
    tmp.cleanup()


INI = """[General]
FirstRun = False
PauseMenuExitsEmulator = False

; comment
[Graphics]
FrameSkip = 0
"""


class Ini(unittest.TestCase):
    def test_existing_key_replaced_others_kept(self):
        out = emuconfig.set_ini(INI, {"General": {"PauseMenuExitsEmulator": "True"}})
        self.assertIn("PauseMenuExitsEmulator = True", out)
        self.assertEqual(out.count("PauseMenuExitsEmulator"), 1)
        self.assertIn("FirstRun = False", out)
        self.assertIn("; comment", out)
        self.assertIn("FrameSkip = 0", out)

    def test_missing_key_and_section_added(self):
        out = emuconfig.set_ini("[Graphics]\nFrameSkip = 0\n", {"General": {"A": "1"}, "Graphics": {"B": "2"}})
        self.assertIn("[General]\nA = 1", out)
        self.assertIn("FrameSkip = 0\nB = 2", out)
        self.assertEqual(emuconfig.set_ini(out, {"General": {"A": "1"}}), out)   # idempotent

    def test_prepare_writes_ppsspp_ini(self):
        with tempfile.TemporaryDirectory() as d:
            ini = Path(d) / "PSP" / "SYSTEM" / "ppsspp.ini"
            with mock.patch.dict(emuconfig.SETTINGS, {"ppsspp": (ini, emuconfig.SETTINGS["ppsspp"][1])}):
                emuconfig.prepare("ppsspp")
                self.assertIn("PauseMenuExitsEmulator = True", ini.read_text())
                emuconfig.prepare("retroarch-core")          # nothing to do, no error


class Ps2Bios(unittest.TestCase):
    def test_only_a_4_mib_image_counts_scph_first(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d)
            self.assertEqual(emuconfig.ps2_bios(folder), "")
            (folder / "readme.bin").write_bytes(b"x" * 100)                   # too small
            (folder / "zzz.bin").write_bytes(b"\0" * emuconfig.PS2_BIOS_SIZE)
            (folder / "SCPH-70012.BIN").write_bytes(b"\0" * emuconfig.PS2_BIOS_SIZE)
            self.assertEqual(emuconfig.ps2_bios(folder), "SCPH-70012.BIN")

    def test_armsx2_needs_the_bios(self):
        from bigforlinx_home import systems
        armsx2 = next(e for e in systems.BY_ID["ps2"].emulators if e.id == "armsx2")
        self.assertEqual(dict(armsx2.env)["PAN_I_WANT_A_BROKEN_VULKAN_DRIVER"], "1")
        with mock.patch.object(emuconfig, "ps2_bios", return_value=""):
            self.assertFalse(armsx2.available())
        self.assertEqual(systems.BY_ID["ps2"].emulators[0].id, "play")     # default until measured

    def test_armsx2_ini_gets_the_bios_and_vulkan(self):
        with tempfile.TemporaryDirectory() as d:
            ini = Path(d) / "PCSX2.ini"
            with mock.patch.dict(emuconfig.SETTINGS, {"armsx2": (ini, emuconfig.SETTINGS["armsx2"][1])}), \
                    mock.patch.object(emuconfig, "ps2_bios", return_value="SCPH-70012.BIN"):
                emuconfig.prepare("armsx2")
            text = ini.read_text()
            self.assertIn("[Filenames]\nBIOS = SCPH-70012.BIN", text)
            self.assertIn("Renderer = 14", text)
            self.assertIn("vuThread = true", text)
            self.assertIn("Cross = SDL-0/FaceSouth", text)
            self.assertIn("L2 = SDL-0/+LeftTrigger", text)
            self.assertIn("Start = SDL-1/Start", text)                       # player 2


if __name__ == "__main__":
    unittest.main()


SUN = "Sunshine (libvirtualhid) X-Box 360 Controller"


class RetroArchPlayer1(unittest.TestCase):
    def cfg(self, name, path, pads):
        with tempfile.TemporaryDirectory() as d:
            out = emuconfig.retroarch_player1(name, path, Path(d), pads)
            return dict(line.replace('"', "").split(" = ") for line in out.read_text().splitlines())

    def test_unique_name_is_preferred_by_name(self):
        c = self.cfg("Xbox Wireless Controller", "/dev/input/event9",
                     [("/dev/input/event9", "Xbox Wireless Controller"), ("/dev/input/event4", SUN)])
        self.assertEqual(c["input_player1_reserved_device"], "Xbox Wireless Controller")
        self.assertEqual(c["input_player1_device_reservation_type"], "1")
        self.assertEqual([c[f"input_player{i}_joypad_index"] for i in (1, 2, 3, 4)], ["0", "1", "2", "3"])

    def test_live_pad_behind_an_idle_twin_gets_player_1_by_port(self):
        # Sunshine keeps a gone client's pad (event4, sorted first) beside the
        # live one: by name RetroArch would give player 1 to the idle pad
        c = self.cfg(SUN, "/dev/input/event12", [("/dev/input/event4", SUN), ("/dev/input/event12", SUN)])
        self.assertEqual(c["input_player1_device_reservation_type"], "0")
        self.assertEqual(c["input_player1_reserved_device"], "")
        self.assertEqual([c[f"input_player{i}_joypad_index"] for i in (1, 2, 3, 4)], ["1", "0", "2", "3"])
        self.assertTrue(all(c[f"input_player{i}_device_reservation_type"] == "0" for i in (2, 3, 4)))

    def test_far_port_still_leaves_four_distinct_players(self):
        pads = [(f"/dev/input/event{i}", SUN) for i in range(6)]
        c = self.cfg(SUN, "/dev/input/event5", pads)
        ports = [c[f"input_player{i}_joypad_index"] for i in (1, 2, 3, 4)]
        self.assertEqual(ports, ["5", "0", "1", "2"])

    def test_unknown_controller_clears_an_old_reservation(self):
        c = self.cfg("", "", [])
        self.assertEqual(c["input_player1_device_reservation_type"], "0")
        self.assertEqual(c["input_player1_reserved_device"], "")


class PpssppAnyPad(unittest.TestCase):
    def test_pad0_entries_reach_every_pad_and_user_choices_stay(self):
        text = "﻿[ControlMapping]\nCross = 1-54,10-189\nCircle = 1-52,10-96\nPause = 1-111,10-109:10-104\n"
        out = emuconfig.ppsspp_any_pad(text)
        self.assertTrue(out.startswith("﻿[ControlMapping]\n"))
        lines = dict(l.split(" = ") for l in out.splitlines()[1:])
        self.assertEqual(lines["Cross"].split(","), ["1-54"] + [f"{p}-189" for p in range(10, 16)])
        self.assertIn("13-96", lines["Circle"].split(","))                # remapped by the user: kept
        self.assertIn("15-109:15-104", lines["Pause"].split(","))         # a combo, copied whole
        self.assertEqual(emuconfig.ppsspp_any_pad(out), out)              # idempotent

    def test_only_the_mapping_section_and_pad0_are_touched(self):
        text = "[ControlMapping]\nTilt = 20-5\nUp = 1-19\n[Other]\nX = 10-1\n"
        self.assertEqual(emuconfig.ppsspp_any_pad(text), text)

    def test_first_run_gets_ppsspp_defaults_for_every_pad(self):
        out = emuconfig.ppsspp_any_pad("")
        self.assertIn("Start = 1-62,10-197,11-197,12-197,13-197,14-197,15-197\n", out)

    def test_prepare_writes_controls_ini(self):
        with tempfile.TemporaryDirectory() as d:
            ini = Path(d) / "ppsspp.ini"
            controls = Path(d) / "controls.ini"
            controls.write_text("[ControlMapping]\nCross = 1-54,10-189\n")
            with mock.patch.object(emuconfig, "PPSSPP_CONTROLS", controls), \
                 mock.patch.dict(emuconfig.SETTINGS, {"ppsspp": (ini, {"General": {"PauseMenuExitsEmulator": "True"}})}):
                emuconfig.prepare("ppsspp")
            self.assertIn("11-189", controls.read_text())
            self.assertIn("PauseMenuExitsEmulator = True", ini.read_text())
