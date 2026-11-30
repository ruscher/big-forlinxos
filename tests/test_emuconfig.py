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


if __name__ == "__main__":
    unittest.main()
