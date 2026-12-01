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


class TypedAddress(unittest.TestCase):
    """Settings > Remote Play > Add a computer by address."""

    def ok(self, address, port=""):
        target, err = remote.parse_host(address, port)
        self.assertEqual(err, "", (address, port))
        return target

    def bad(self, address, port=""):
        target, err = remote.parse_host(address, port)
        self.assertEqual(target, "", (address, port))
        return err

    def test_ipv4_default_port_left_out(self):
        self.assertEqual(self.ok("192.168.0.10"), "192.168.0.10")
        self.assertEqual(self.ok("192.168.0.10", "47989"), "192.168.0.10")

    def test_ipv4_other_port(self):
        self.assertEqual(self.ok("192.168.0.10", "48010"), "192.168.0.10:48010")
        self.assertEqual(self.ok(" 192.168.0.10:48010 "), "192.168.0.10:48010")

    def test_ipv6_gets_brackets(self):
        self.assertEqual(self.ok("fd7a:115c:a1e0::1"), "[fd7a:115c:a1e0::1]")
        self.assertEqual(self.ok("[fd7a::1]"), "[fd7a::1]")
        self.assertEqual(self.ok("fd7a::1", "48010"), "[fd7a::1]:48010")
        self.assertEqual(self.ok("[fd7a::1]:48010"), "[fd7a::1]:48010")
        self.assertEqual(self.ok("fe80::1%eth0"), "[fe80::1%eth0]")

    def test_names(self):
        self.assertEqual(self.ok("gaming-pc.local"), "gaming-pc.local")
        self.assertEqual(self.ok("ruscher-wmaker", "50000"), "ruscher-wmaker:50000")

    def test_bad_addresses(self):
        for a in ("", "192.168.0", "999.1.1.1", "pc name", "-pc", "0.0.0.0", "::", "ff02::1", "[fd7a::1"):
            self.assertEqual(self.bad(a), "address", a)

    def test_bad_ports(self):
        for a, p in (("192.168.0.10", "0"), ("192.168.0.10", "65536"), ("192.168.0.10", "abc"),
                     ("192.168.0.10:99999", ""), ("192.168.0.10:48010", "47989"), ("[fd7a::1]:x", "")):
            self.assertIn(self.bad(a, p), ("port", "address"), (a, p))
        self.assertEqual(self.bad("192.168.0.10", "70000"), "port")


class MoonlightPorts(unittest.TestCase):
    def test_ports_and_ipv6_from_moonlight_settings(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            conf = Path(t) / "Moonlight.conf"
            conf.write_text(
                "[hosts]\n1\\hostname=PC\n1\\manualaddress=100.109.119.104\n1\\manualport=47989\n"
                "1\\localaddress=192.168.0.235\n1\\localport=48010\n"
                "1\\ipv6address=2804:14c::1\n1\\ipv6port=47989\n1\\remoteaddress=\n1\\remoteport=0\n"
                "2\\hostname=OLD\n2\\localaddress=10.0.0.5:48010\n")
            with mock.patch.object(remote, "CONF_CANDIDATES", (conf,)):
                hosts = remote.paired_hosts()
        self.assertEqual(hosts[0]["addresses"], ["100.109.119.104", "192.168.0.235:48010", "[2804:14c::1]"])
        self.assertEqual(hosts[1]["address"], "10.0.0.5:48010")

    def test_probe_uses_the_port(self):
        seen = []

        class Conn:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def connect(addr, timeout):
            seen.append(addr)
            return Conn()

        with mock.patch.object(remote.socket, "create_connection", connect):
            self.assertTrue(remote._answers("[fd7a::1]:48010"))
            self.assertTrue(remote._answers("192.168.0.10"))
        self.assertEqual(seen, [("fd7a::1", 48010), ("192.168.0.10", 47989)])


if __name__ == "__main__":
    unittest.main()
