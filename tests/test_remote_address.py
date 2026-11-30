# SPDX-License-Identifier: GPL-3.0-or-later
"""Which address of a paired PC the stream uses (home network, Tailscale, public)."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import remote

HOST = {"name": "ruscher-wmaker", "address": "192.168.0.235",
        "addresses": ["192.168.0.235", "177.235.186.139"]}
STATUS = {"Peer": {"k1": {"HostName": "ruscher-wmaker", "DNSName": "ruscher-wmaker.tail1.ts.net.",
                          "TailscaleIPs": ["100.109.119.104", "fd7a::1"], "Online": True}}}


def run_status(*_a, **_k):
    return subprocess.CompletedProcess([], 0, json.dumps(STATUS), "")


class ReachableAddress(unittest.TestCase):
    def pick(self, alive):
        with mock.patch.object(remote.subprocess, "run", run_status), \
             mock.patch.object(remote, "_answers", lambda a: a in alive):
            return remote.reachable_address("192.168.0.235", [HOST])

    def test_home_network_first(self):
        self.assertEqual(self.pick({"192.168.0.235", "100.109.119.104"}), "192.168.0.235")

    def test_tailscale_away_from_home(self):
        self.assertEqual(self.pick({"100.109.119.104", "177.235.186.139"}), "100.109.119.104")

    def test_public_last(self):
        self.assertEqual(self.pick({"177.235.186.139"}), "177.235.186.139")

    def test_nothing_answers_keeps_address(self):
        self.assertEqual(self.pick(set()), "192.168.0.235")

    def test_home_network_before_saved_tailscale(self):
        saved = dict(HOST, addresses=["100.109.119.104", "192.168.0.235", "177.235.186.139"])
        with mock.patch.object(remote.subprocess, "run", run_status), \
             mock.patch.object(remote, "_answers", lambda a: True):
            self.assertEqual(remote.reachable_address("100.109.119.104", [saved]), "192.168.0.235")

    def test_unknown_address_untouched(self):
        self.assertEqual(remote.reachable_address("10.0.0.9", [HOST]), "10.0.0.9")

    def test_offline_peer_ignored(self):
        off = {"Peer": {"k": dict(STATUS["Peer"]["k1"], Online=False)}}
        with mock.patch.object(remote.subprocess, "run",
                               lambda *a, **k: subprocess.CompletedProcess([], 0, json.dumps(off), "")):
            self.assertEqual(remote.tailscale_address("ruscher-wmaker"), "")

    def test_no_tailscale_binary(self):
        with mock.patch.object(remote.subprocess, "run", side_effect=FileNotFoundError):
            self.assertEqual(remote.tailscale_address("ruscher-wmaker"), "")


if __name__ == "__main__":
    unittest.main()
