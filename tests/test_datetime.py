# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings > Date and time: reads timedatectl, changes only through it, and
refuses what systemd would refuse (manual time with internet time on, bad
input, unknown zones)."""
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import datetime_settings as dts
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])
SHOW = "Timezone=America/Sao_Paulo\nLocalRTC=no\nCanNTP=yes\nNTP={ntp}\nNTPSynchronized={sync}\n"
SYNC = "ServerName=a.st1.ntp.br\nServerAddress=200.160.0.8\nPollIntervalUSec=34min\n"
ZONES = "America/Sao_Paulo\nAmerica/Manaus\nEurope/Lisbon\nUTC\n"


class FakeTimedate:
    def __init__(self, ntp=True):
        self.ntp, self.calls = ntp, []

    def __call__(self, argv, **_k):
        self.calls.append(argv)
        out = ""
        if argv[:2] == ["timedatectl", "show"]:
            out = SHOW.format(ntp="yes" if self.ntp else "no", sync="yes" if self.ntp else "no")
        elif argv[:2] == ["timedatectl", "show-timesync"]:
            out = SYNC
        elif argv[:2] == ["timedatectl", "list-timezones"]:
            out = ZONES
        elif argv[:2] == ["timedatectl", "set-ntp"]:
            self.ntp = argv[2] == "true"
        return subprocess.CompletedProcess(argv, 0, out, "")


def wait(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        APP.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    return False


class DateTime(unittest.TestCase):
    def make(self, ntp=True):
        fake = FakeTimedate(ntp)
        d = dts.DateTimeSettings(run=fake)
        msgs = []
        d.message.connect(lambda k, t: msgs.append(k))
        self.assertTrue(wait(lambda: d.timezone == "America/Sao_Paulo"))
        return d, fake, msgs

    def test_reads_the_state(self):
        d, _, _ = self.make()
        self.assertTrue(d.ntp and d.synchronized)
        self.assertEqual(d.server, "a.st1.ntp.br (200.160.0.8)")
        self.assertEqual(d.regions(), ["America", "Europe"])
        self.assertEqual(d.zonesIn("America"), ["America/Sao_Paulo", "America/Manaus"])

    def test_internet_time_and_zone_go_through_timedatectl(self):
        d, fake, msgs = self.make()
        d.setNtp(False)
        self.assertTrue(wait(lambda: not d.busy and not d.ntp))
        d.setTimezone("Europe/Lisbon")
        self.assertTrue(wait(lambda: not d.busy and ["timedatectl", "set-timezone", "Europe/Lisbon"] in fake.calls))
        d.setTimezone("Mars/Olympus")                 # not in the list: never sent
        self.assertNotIn(["timedatectl", "set-timezone", "Mars/Olympus"], fake.calls)
        self.assertEqual(msgs[-1], "error")

    def test_manual_time_only_with_internet_time_off(self):
        d, fake, msgs = self.make(ntp=True)
        d.setDateTime("2026-11-30 10:00")
        self.assertFalse([c for c in fake.calls if c[:2] == ["timedatectl", "set-time"]])
        self.assertEqual(msgs[-1], "warn")
        d2, fake2, msgs2 = self.make(ntp=False)
        d2.setDateTime("2026-11-30 10:5")              # malformed
        self.assertEqual(msgs2[-1], "error")
        d2.setDateTime("2026-11-30 10:05")
        self.assertTrue(wait(lambda: ["timedatectl", "set-time", "2026-11-30 10:05"] in fake2.calls))


if __name__ == "__main__":
    unittest.main()
