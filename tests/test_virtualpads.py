# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings > Controllers > Virtual controllers: found in sysfs, told apart,
in use or idle, removed by restarting the services that made them."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import padmap, virtualpads

GAMEPAD_KEYS = "7fdb000000000000 0 0 0 0"        # BTN_SOUTH.. (0x130..) in word 4
KEYBOARD_ALL = "ffffffffffffffff " * 4 + "fffffffffffffffe"


class Sysfs:
    """A fake /sys/class/input + /dev/input tree."""

    def __init__(self, root: Path):
        self.sys, self.dev, self.devices = root / "sys", root / "dev", root / "devices"
        for d in (self.sys, self.dev):
            d.mkdir(parents=True)

    def add(self, n: int, name: str, phys: str, keys: str, virtual: bool = True) -> None:
        where = self.devices / ("virtual/input" if virtual else "platform/usb") / f"input{n}"
        (where / "capabilities").mkdir(parents=True)
        (where / "name").write_text(name + "\n")
        (where / "phys").write_text(phys + "\n")
        (where / "capabilities" / "key").write_text(keys + "\n")
        ev = self.sys / f"event{n}"
        ev.mkdir()
        os.symlink(where, ev / "device")
        (self.dev / f"event{n}").write_text("")


class KeyBits(unittest.TestCase):
    def test_words_most_significant_first(self):
        bits = virtualpads.key_bits(GAMEPAD_KEYS)
        self.assertIn(virtualpads.BTN_SOUTH, bits)
        self.assertNotIn(virtualpads.KEY_A, bits)
        self.assertIn(virtualpads.KEY_A, virtualpads.key_bits(KEYBOARD_ALL))

    def test_garbage(self):
        self.assertEqual(virtualpads.key_bits(""), set())
        self.assertEqual(virtualpads.key_bits("zz 1"), {0})


class Scan(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fs = Sysfs(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_virtual_gamepads(self):
        fs = self.fs
        fs.add(3, "Xbox Wireless Controller", "usb-1/input0", GAMEPAD_KEYS, virtual=False)
        fs.add(7, padmap.VIRTUAL_NAME, "bigforlinx-padmap/usb-1/input0", GAMEPAD_KEYS)
        fs.add(9, "Sunshine (libvirtualhid) X-Box 360 Controller", "", GAMEPAD_KEYS)
        fs.add(10, "Sunshine Keyboard", "", KEYBOARD_ALL)          # announces every key: not a pad
        fs.add(11, "Big ForlinxOS Pad Mouse", "", "70000 0 0 0 0")  # mouse buttons only
        pads = virtualpads.scan(fs.sys, fs.dev)
        self.assertEqual(sorted(p["kind"] for p in pads), ["padmap", "sunshine"])
        self.assertTrue(all(p["path"].startswith(str(fs.dev)) for p in pads))

    def test_in_use_or_idle(self):
        pads = [{"path": "/dev/input/event9", "created": 100.0}, {"path": "/dev/input/event12", "created": 200.0}]
        out = virtualpads.describe(pads, {"/dev/input/event12": 1000.0}, now=1050.0)
        self.assertEqual([p["active"] for p in out], [False, True])
        self.assertEqual([p["last"] for p in out], [100.0, 1000.0])
        later = virtualpads.describe(pads, {"/dev/input/event12": 1000.0}, now=1000.0 + virtualpads.ACTIVE_SECONDS + 1)
        self.assertFalse(later[1]["active"])


class Restart(unittest.TestCase):
    def test_reports_failed_units(self):
        calls = []

        def run(cmd, **_):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 1 if cmd[-1] == "bad.service" else 0, "", "")
        self.assertEqual(virtualpads.restart(["good.service", "bad.service"], run=run), ["bad.service"])
        self.assertEqual(calls[0], ["systemctl", "--user", "restart", "good.service"])


class SavedMappings(unittest.TestCase):
    def test_newest_first_and_broken_files_skipped(self):
        with tempfile.TemporaryDirectory() as t:
            cfg = Path(t)
            (cfg / "a.json").write_text(json.dumps({"name": "8BitDo", "saved": 10, "map": {}}))
            (cfg / "b.json").write_text(json.dumps({"name": "USB Gamepad", "saved": 20, "map": {}}))
            (cfg / "c.json").write_text("{broken")
            self.assertEqual(padmap.saved_mappings(cfg), [("b", "USB Gamepad", 20), ("a", "8BitDo", 10)])


if __name__ == "__main__":
    unittest.main()
