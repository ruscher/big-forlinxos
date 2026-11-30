# SPDX-License-Identifier: GPL-3.0-or-later
"""Network settings: nmcli parsing, IP/DNS validation, the arguments sent to
NetworkManager, and joining a network with a fake nmcli (password through a
private file, never on the command line; a wrong password is not kept)."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import network as nw
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])

LISTING = (
    "*:Casa\\:5G:72:WPA2:5180 MHz:36\n"
    " :Casa\\:5G:40:WPA2:2437 MHz:6\n"
    " :Cafe:90::2412 MHz:1\n"
    " ::30:WPA2:2462 MHz:11\n"                         # hidden: no name
    " :Escritorio:55:WPA2 802.1X:5500 MHz:100\n"
    " :Novo:20:WPA3:2462 MHz:11\n"
    " :Velho:10:WEP:2412 MHz:1"
)


class Parsing(unittest.TestCase):
    def test_terse_escapes(self):
        self.assertEqual(nw.split_terse("a\\:b:c\\\\d:"), ["a:b", "c\\d", ""])

    def test_networks_one_per_name_in_use_first(self):
        nets = nw.parse_networks(LISTING, {"Cafe": "uuid-cafe"})
        self.assertEqual([n["ssid"] for n in nets], ["Casa:5G", "Cafe", "Escritorio", "Novo", "Velho"])
        casa = nets[0]
        self.assertTrue(casa["inUse"])
        self.assertEqual(casa["band"], "2,4 GHz + 5 GHz")       # dual band router
        self.assertEqual({n["ssid"]: n["kind"] for n in nets},
                         {"Casa:5G": "wpa-psk", "Cafe": "", "Escritorio": "wpa-eap", "Novo": "sae", "Velho": "wep"})
        self.assertTrue(nets[1]["saved"])
        self.assertEqual(nets[1]["uuid"], "uuid-cafe")

    def test_bars_and_bands(self):
        self.assertEqual([nw.bars(s) for s in (90, 60, 40, 20, 5)], [4, 3, 2, 1, 0])
        self.assertEqual(nw.band("5955 MHz"), "6 GHz")


class Settings(unittest.TestCase):
    def test_masks_and_dns(self):
        self.assertEqual(nw.prefix_of("255.255.255.0"), 24)
        self.assertEqual(nw.prefix_of("/16"), 16)
        self.assertEqual(nw.mask_of(24), "255.255.255.0")
        self.assertEqual(nw.parse_dns("1.1.1.1, 8.8.8.8 2606:4700::1111"), ["1.1.1.1", "8.8.8.8", "2606:4700::1111"])
        with self.assertRaises(ValueError):
            nw.parse_dns("1.1.1")

    def test_validation(self):
        ok = {"ipv4": "manual", "address": "192.168.0.50", "prefix": "24", "gateway": "192.168.0.1", "dns": "1.1.1.1"}
        self.assertEqual(nw.validate(ok), "")
        self.assertEqual(nw.validate({**ok, "address": "192.168.0.300"}), "address")
        self.assertEqual(nw.validate({**ok, "address": "192.168.0.255"}), "address")       # broadcast
        self.assertEqual(nw.validate({**ok, "prefix": "255.0.255.0"}), "mask")
        self.assertEqual(nw.validate({**ok, "gateway": "10.0.0.1"}), "gateway")             # other network
        self.assertEqual(nw.validate({**ok, "dns": ""}), "dns-needed")
        self.assertEqual(nw.validate({**ok, "mtu": "100"}), "mtu")
        self.assertEqual(nw.validate({"ipv4": "auto", "dns": ""}), "")

    def test_modify_arguments(self):
        a = nw.modify_args({"ipv4": "manual", "address": "10.0.0.5", "prefix": "255.255.255.0",
                            "gateway": "10.0.0.1", "dns": "9.9.9.9 2620:fe::fe", "ipv6": False,
                            "privateMac": True, "autoconnect": False}, wifi=True)
        pairs = dict(zip(a[::2], a[1::2]))
        self.assertEqual(pairs["ipv4.addresses"], "10.0.0.5/24")
        self.assertEqual(pairs["ipv4.dns"], "9.9.9.9")
        self.assertEqual(pairs["ipv6.dns"], "2620:fe::fe")
        self.assertEqual(pairs["ipv4.ignore-auto-dns"], "yes")
        self.assertEqual(pairs["ipv6.method"], "disabled")
        self.assertEqual(pairs["802-11-wireless.cloned-mac-address"], "stable")
        self.assertEqual(pairs["connection.autoconnect"], "no")
        auto = dict(zip(*[iter(nw.modify_args({"ipv4": "auto", "dns": ""}, wifi=False))] * 2))
        self.assertEqual((auto["ipv4.method"], auto["ipv4.addresses"], auto["802-3-ethernet.mtu"]), ("auto", "", "0"))

    def test_read_back(self):
        s = nw.settings_from({"ipv4.method": "manual", "ipv4.addresses": "10.0.0.5/24", "ipv4.gateway": "10.0.0.1",
                              "ipv4.dns": "9.9.9.9", "ipv4.ignore-auto-dns": "yes", "ipv6.method": "disabled",
                              "802-11-wireless.mtu": "auto", "connection.autoconnect": "yes"}, wifi=True)
        self.assertEqual((s["address"], s["prefix"], s["gateway"], s["dns"], s["ipv6"], s["mtu"]),
                         ("10.0.0.5", "24", "10.0.0.1", "9.9.9.9", False, ""))

    def test_only_changes_are_logged(self):
        self.assertTrue(nw.changes(["--wait", "45", "connection", "up", "uuid"]))
        self.assertTrue(nw.changes(["connection", "delete", "uuid"]))
        self.assertTrue(nw.changes(["radio", "wifi", "off"]))
        self.assertFalse(nw.changes(["radio", "wifi"]))
        self.assertFalse(nw.changes(["-t", "-f", "NAME", "connection", "show"]))

    def test_secret_file(self):
        self.assertEqual(nw.secrets_file("wpa-psk", "abc"), "802-11-wireless-security.psk:abc\n")
        self.assertEqual(nw.secrets_file("wpa-eap", "x"), "802-1x.password:x\n")
        with self.assertRaises(ValueError):
            nw.secrets_file("wpa-psk", "a\nb")


class FakeNM:
    """Just enough nmcli for joining networks."""

    def __init__(self, password="certa"):
        self.password = password
        self.calls, self.conns, self.secrets = [], {}, []

    def __call__(self, argv, **kw):
        a = argv[1:]
        self.calls.append(a)
        out, rc, err = "", 0, ""
        if a[:3] == ["-t", "-f", "RUNNING"]:
            out = "running\n"
        elif a[:3] == ["-t", "-f", "DEVICE,TYPE,STATE,CONNECTION"]:
            out = "wlan0:wifi:disconnected:\nend1:ethernet:connected:Cabo\n"
        elif "device" in a and "show" in a:
            out = "GENERAL.HWADDR:AA\\:BB\nGENERAL.CON-UUID:\n"
        elif a[:3] == ["-t", "-f", "NAME,UUID,TYPE,DEVICE,AUTOCONNECT"]:
            out = "".join(f"{n}:{u}:802-11-wireless::yes\n" for u, n in self.conns.items())
        elif a[:3] == ["-t", "-g", "802-11-wireless.ssid"]:
            out = self.conns.get(a[-1], "") + "\n"
        elif a == ["radio", "wifi"]:
            out = "enabled\n"
        elif a[:2] == ["-t", "-f"] and "wifi" in a:
            out = LISTING + "\n"
        elif a[:3] == ["connection", "add", "type"]:
            uuid = f"00000000-0000-0000-0000-00000000000{len(self.conns)}"
            self.conns[uuid] = a[a.index("ssid") + 1]
            out = f"Connection '{a[a.index('con-name') + 1]}' ({uuid}) successfully added.\n"
        elif "up" in a:
            if "passwd-file" in a:
                secret = Path(a[a.index("passwd-file") + 1]).read_text()
                self.secrets.append(secret)
                if not secret.endswith(f":{self.password}\n"):
                    rc, err = 4, "Error: Connection activation failed: Secrets were required, but not provided."
        elif a[:2] == ["connection", "delete"]:
            self.conns.pop(a[2], None)
        return subprocess.CompletedProcess(argv, rc, out, err)


class Joining(unittest.TestCase):
    def test_password_by_file_and_kept_only_when_right(self):
        nm = FakeNM()
        n = nw.NetworkSettings(run=nm)
        bad = n._connect("Casa:5G", "errada", "wpa-psk", False, "", "peap")
        self.assertFalse(bad["connected"])
        self.assertIn("Wrong password", bad["message"])
        self.assertEqual(nm.conns, {})                                  # not kept
        good = n._connect("Casa:5G", "certa", "wpa-psk", False, "", "peap")
        self.assertTrue(good["connected"])
        self.assertEqual(list(nm.conns.values()), ["Casa:5G"])
        self.assertEqual(nm.secrets[-1], "802-11-wireless-security.psk:certa\n")
        for call in nm.calls:                                           # never on a command line
            self.assertNotIn("certa", call)
            self.assertNotIn("errada", call)
        files = [c[c.index("passwd-file") + 1] for c in nm.calls if "passwd-file" in c]
        self.assertTrue(files and not any(Path(f).exists() for f in files))     # deleted

    def test_saved_network_uses_its_stored_password(self):
        nm = FakeNM()
        n = nw.NetworkSettings(run=nm)
        n._connect("Cafe", "", "", False, "", "peap")                   # open network
        nm.calls.clear()
        res = n._connect("Cafe", "", "", False, "", "peap")
        self.assertTrue(res["connected"])
        self.assertFalse(any(c[:2] == ["connection", "add"] for c in nm.calls))

    def test_hidden_network_tries_wpa2_then_wpa3_and_wep_is_refused(self):
        nm = FakeNM(password="x")
        n = nw.NetworkSettings(run=nm)
        res = n._connect("Oculta", "y", "", True, "", "peap")
        adds = [c for c in nm.calls if c[:2] == ["connection", "add"]]
        self.assertEqual([c[c.index("wifi-sec.key-mgmt") + 1] for c in adds], ["wpa-psk", "sae"])
        self.assertTrue(all("802-11-wireless.hidden" in c for c in adds))
        self.assertFalse(res["connected"])
        self.assertIn("WEP", n._connect("Velho", "x", "wep", False, "", "peap")["message"])


if __name__ == "__main__":
    unittest.main()
