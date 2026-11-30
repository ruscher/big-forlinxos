# SPDX-License-Identifier: GPL-3.0-or-later
"""Top bar stream figures: read from Sunshine's stats file, zero when absent,
malformed or stale (Sunshine stopped)."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import stream_stats


class Stats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Path(self.tmp.name) / "sunshine-stats.json"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, age_s=0.0, **kw):
        data = {"sessions": 1, "fps": 60, "rtt_ms": 14, "fec": 20, "time_ms": int((time.time() - age_s) * 1000), **kw}
        self.f.write_text(json.dumps(data))

    def test_fresh_figures(self):
        self.write()
        self.assertEqual(stream_stats.read_stats(self.f), {"sessions": 1, "fps": 60, "rtt_ms": 14, "fec": 20})

    def test_stale_missing_or_broken_means_nobody_watching(self):
        zero = {"sessions": 0, "fps": 0, "rtt_ms": 0, "fec": 0}
        self.assertEqual(stream_stats.read_stats(self.f), zero)                 # no file
        self.write(age_s=10)
        self.assertEqual(stream_stats.read_stats(self.f), zero)                 # Sunshine stopped
        self.f.write_text('{"sessions": 1, "fps": 59,8}')                         # a locale comma
        self.assertEqual(stream_stats.read_stats(self.f), zero)


class Jitter(unittest.TestCase):
    def test_swinging_round_trip_is_unstable(self):
        from bigforlinx_home.stream_stats import unstable
        self.assertFalse(unstable([5, 7, 6]))                 # too few samples
        self.assertFalse(unstable([5, 7, 6, 9, 30]))
        self.assertTrue(unstable([2, 260, 4, 3]))             # the LG TV on Wi-Fi


if __name__ == "__main__":
    unittest.main()
