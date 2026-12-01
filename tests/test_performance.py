# SPDX-License-Identifier: GPL-3.0-or-later
"""Games run fluid: the emulators' performance settings for this hardware
applied once (the user's later changes kept), PCSX-ReARMed's dynarec asked
for."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import emuconfig, systems


class TuneOnce(unittest.TestCase):
    def test_once_then_the_users_choice_stays(self):
        with tempfile.TemporaryDirectory() as t:
            ini, state = Path(t) / "ppsspp.ini", Path(t) / "tuning.json"
            ini.write_text("[Graphics]\nInternalResolution = 2\nAnisotropyLevel = 4\n[General]\nLanguage = pt_BR\n")
            table = {"ppsspp": (ini, emuconfig.TUNING["ppsspp"][1])}
            with mock.patch.object(emuconfig, "TUNING", table):
                self.assertTrue(emuconfig.tune_once("ppsspp", state))
                text = ini.read_text()
                self.assertIn("InternalResolution = 1", text)
                self.assertIn("AnisotropyLevel = 0", text)
                self.assertIn("TextureBackoffCache = True", text)
                self.assertIn("Language = pt_BR", text)
                # the user raises the resolution again in PPSSPP: kept
                ini.write_text(text.replace("InternalResolution = 1", "InternalResolution = 3"))
                self.assertFalse(emuconfig.tune_once("ppsspp", state))
                self.assertIn("InternalResolution = 3", ini.read_text())
                # a new tuning version applies again
                self.assertTrue(emuconfig.tune_once("ppsspp", state, version=emuconfig.TUNING_VERSION + 1))
                self.assertEqual(json.loads(state.read_text())["ppsspp"], emuconfig.TUNING_VERSION + 1)
            self.assertFalse(emuconfig.tune_once("retroarch-something", state))


class PlayStationCore(unittest.TestCase):
    def test_dynarec_asked_for_and_package_named(self):
        name, opts = systems.CORE_OPTION_DEFAULTS["pcsx_rearmed_libretro.so"]
        self.assertEqual(name, "PCSX-ReARMed")
        self.assertEqual(opts["pcsx_rearmed_drc"], "enabled")
        psx = systems.BY_ID["psx"].emulators[0]
        self.assertEqual(psx.package, "bigforlinx-libretro-pcsx")

    def test_existing_choices_kept(self):
        with tempfile.TemporaryDirectory() as t:
            opt = Path(t) / "config" / "PCSX-ReARMed" / "PCSX-ReARMed.opt"
            opt.parent.mkdir(parents=True)
            opt.write_text('pcsx_rearmed_drc = "disabled"\n')
            systems.seed_core_options("pcsx_rearmed_libretro.so", Path(t))
            text = opt.read_text()
            self.assertIn('pcsx_rearmed_drc = "disabled"', text)
            self.assertIn('pcsx_rearmed_gpu_thread_rendering = "auto"', text)


if __name__ == "__main__":
    unittest.main()
