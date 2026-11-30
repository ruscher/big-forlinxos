# SPDX-License-Identifier: GPL-3.0-or-later
"""The launcher's keys in the emulators' INI files: set, kept, never duplicated."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import emuconfig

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
