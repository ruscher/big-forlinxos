# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings > Network and Wi-Fi, through NetworkManager (nmcli).

- Wi-Fi: on/off, the networks around (signal, security, band, channel),
  connect (open, WPA/WPA2/WPA3 personal, WPA2 enterprise PEAP/TTLS, hidden
  networks), disconnect, saved networks, forget, the Wi-Fi country.
- Every connection, Wi-Fi or cable: connect automatically, DHCP or a fixed
  IPv4 (address, mask, gateway), DNS servers (with or without those of the
  DHCP), IPv6 on/off, MTU and, for Wi-Fi, a private (random) MAC address.

Passwords never go on a command line (any process can read another's
arguments in /proc): nmcli reads them from a private file (passwd-file)
that is deleted right after. A network whose password was wrong is not
kept. Changing settings is allowed to the console user by
/etc/polkit-1/rules.d/50-bigforlinx-network.rules (the game mode has no
authentication agent); the Wi-Fi country goes through a small root helper.
"""
from __future__ import annotations

import ipaddress
import os
import queue
import re
import subprocess
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import Property, QCoreApplication, QObject, Qt, QTimer, Signal, Slot

COUNTRY_HELPER = "/usr/lib/bigforlinx/wifi-country"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
# Wi-Fi countries offered first (any ISO 3166 code is accepted)
COUNTRIES = ("BR", "PT", "US", "AR", "CL", "CO", "MX", "PE", "PY", "UY", "BO", "VE", "EC",
             "ES", "FR", "DE", "IT", "GB", "CA", "JP", "AO", "MZ", "00")


def tr(text: str) -> str:
    return QCoreApplication.translate("Network", text)


# ---- parsing (no NetworkManager needed: tested on any machine) -----------------
def split_terse(line: str) -> list[str]:
    """One line of `nmcli -t`: fields split on ':', with '\\:' and '\\\\' escaped."""
    out, cur, i = [], [], 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur.append(line[i + 1])
            i += 2
            continue
        if c == ":":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(c)
        i += 1
    out.append("".join(cur))
    return out


def band(freq: str) -> str:
    m = re.match(r"\s*(\d+)", freq or "")
    mhz = int(m.group(1)) if m else 0
    if mhz >= 5925:
        return "6 GHz"
    if mhz >= 4900:
        return "5 GHz"
    return "2,4 GHz" if mhz else ""


def key_mgmt(security: str) -> str:
    """What a network asks for: '' open, wpa-psk, sae (WPA3 only), wpa-eap
    (enterprise) or wep (not supported: broken since 2004)."""
    s = (security or "").upper()
    if "802.1X" in s:
        return "wpa-eap"
    if "WPA3" in s and "WPA2" not in s and "WPA1" not in s:
        return "sae"
    if "WPA" in s:
        return "wpa-psk"
    if "WEP" in s:
        return "wep"
    return ""


def parse_networks(text: str, saved: dict[str, str]) -> list[dict]:
    """`nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY,FREQ,CHAN dev wifi list`: one
    entry per network name (its strongest access point), the one in use
    first, then by signal. saved: SSID -> connection UUID."""
    best: dict[str, dict] = {}
    bands: dict[str, set[str]] = {}
    for line in text.splitlines():
        f = split_terse(line)
        if len(f) < 6 or not f[1]:
            continue                                   # hidden networks have no name
        try:
            signal = int(f[2])
        except ValueError:
            signal = 0
        net = {"ssid": f[1], "signal": signal, "security": f[3].strip(), "kind": key_mgmt(f[3]),
               "band": band(f[4]), "channel": f[5], "inUse": f[0].strip() == "*",
               "saved": f[1] in saved, "uuid": saved.get(f[1], "")}
        bands.setdefault(f[1], set()).add(net["band"])
        old = best.get(f[1])
        if old is None or net["inUse"] or (not old["inUse"] and signal > old["signal"]):
            best[f[1]] = net
    for ssid, net in best.items():                    # a dual-band router: both bands
        net["band"] = " + ".join(sorted(bands[ssid] - {""}))
    return sorted(best.values(), key=lambda n: (not n["inUse"], -n["signal"], n["ssid"].lower()))


def bars(signal: int) -> int:
    """0-4 bars, as phones show."""
    return 4 if signal >= 75 else 3 if signal >= 55 else 2 if signal >= 35 else 1 if signal >= 15 else 0


def prefix_of(mask: str) -> int:
    """'24', '/24' or '255.255.255.0' -> 24 (ValueError otherwise)."""
    m = mask.strip().lstrip("/")
    if m.isdigit():
        p = int(m)
        if 0 <= p <= 32:
            return p
        raise ValueError(mask)
    return ipaddress.IPv4Network(f"0.0.0.0/{m}").prefixlen


def mask_of(prefix: int) -> str:
    return str(ipaddress.IPv4Network(f"0.0.0.0/{prefix}").netmask)


def parse_dns(text: str) -> list[str]:
    """'1.1.1.1, 8.8.8.8' or '1.1.1.1 2606:4700::1111' -> addresses (ValueError on junk)."""
    out = []
    for part in re.split(r"[,\s;]+", text.strip()):
        if part:
            out.append(str(ipaddress.ip_address(part)))
    return out


def validate(s: dict) -> str:
    """'' when these settings can be applied, otherwise what is wrong (the
    message key; the page translates it)."""
    if s.get("ipv4") == "manual":
        try:
            addr = ipaddress.IPv4Address(s.get("address", "").strip())
        except ValueError:
            return "address"
        try:
            prefix = prefix_of(str(s.get("prefix", "")))
        except ValueError:
            return "mask"
        net = ipaddress.IPv4Network(f"{addr}/{prefix}", strict=False)
        if prefix < 31 and addr in (net.network_address, net.broadcast_address):
            return "address"
        gw = s.get("gateway", "").strip()
        if gw:
            try:
                g = ipaddress.IPv4Address(gw)
            except ValueError:
                return "gateway"
            if g not in net or g == addr:
                return "gateway"
    try:
        parse_dns(s.get("dns", ""))
    except ValueError:
        return "dns"
    if s.get("ipv4") == "manual" and not s.get("dns", "").strip():
        return "dns-needed"
    mtu = str(s.get("mtu", "")).strip()
    if mtu and mtu != "0" and (not mtu.isdigit() or not 576 <= int(mtu) <= 9000):
        return "mtu"
    return ""


def modify_args(s: dict, wifi: bool) -> list[str]:
    """nmcli connection modify arguments for these settings."""
    a = ["connection.autoconnect", "yes" if s.get("autoconnect", True) else "no"]
    if s.get("ipv4") == "manual":
        a += ["ipv4.method", "manual",
              "ipv4.addresses", f"{s['address'].strip()}/{prefix_of(str(s['prefix']))}",
              "ipv4.gateway", s.get("gateway", "").strip()]
    else:
        a += ["ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", ""]
    dns = parse_dns(s.get("dns", ""))
    v4 = [d for d in dns if ":" not in d]
    v6 = [d for d in dns if ":" in d]
    a += ["ipv4.dns", " ".join(v4), "ipv6.dns", " ".join(v6),
          # own DNS servers replace those of the DHCP (or only add to them)
          "ipv4.ignore-auto-dns", "yes" if dns and s.get("onlyMyDns", True) else "no",
          "ipv6.ignore-auto-dns", "yes" if dns and s.get("onlyMyDns", True) else "no",
          "ipv6.method", "auto" if s.get("ipv6", True) else "disabled"]
    mtu = str(s.get("mtu", "")).strip() or "0"
    a += ["802-11-wireless.mtu" if wifi else "802-3-ethernet.mtu", mtu]
    if wifi:
        a += ["802-11-wireless.cloned-mac-address", "stable" if s.get("privateMac") else "permanent"]
    return a


def settings_from(fields: dict[str, str], wifi: bool) -> dict:
    """`nmcli -t -f ... connection show <uuid>` fields -> the page's settings."""
    addr = fields.get("ipv4.addresses", "").split(",")[0].strip()
    ip, _, prefix = addr.partition("/")
    dns = " ".join(x for x in (fields.get("ipv4.dns", "").replace(",", " ") + " "
                               + fields.get("ipv6.dns", "").replace(",", " ")).split())
    mtu = fields.get("802-11-wireless.mtu" if wifi else "802-3-ethernet.mtu", "") or "auto"
    return {"autoconnect": fields.get("connection.autoconnect", "yes") == "yes",
            "ipv4": "manual" if fields.get("ipv4.method") == "manual" else "auto",
            "address": ip, "prefix": prefix or "24", "gateway": fields.get("ipv4.gateway", "").replace("--", ""),
            "dns": dns, "onlyMyDns": fields.get("ipv4.ignore-auto-dns", "no") == "yes",
            "ipv6": fields.get("ipv6.method", "auto") not in ("disabled", "ignore"),
            "mtu": "" if mtu in ("auto", "0") else mtu,
            "privateMac": fields.get("802-11-wireless.cloned-mac-address", "") in ("stable", "random")}


def secrets_file(kind: str, password: str) -> str:
    """passwd-file content for nmcli (one 'setting.property:value' line)."""
    if "\n" in password:
        raise ValueError("newline in password")
    key = "802-1x.password" if kind == "wpa-eap" else "802-11-wireless-security.psk"
    return f"{key}:{password}\n"


def changes(args) -> bool:
    """Does this nmcli call change something (logged), or only read?"""
    words = [a for a in args if not a.startswith("-") and not a.isdigit()]
    return words[:2] in (["connection", "add"], ["connection", "up"], ["connection", "down"],
                         ["connection", "delete"], ["connection", "modify"], ["device", "disconnect"]) \
        or (words[:2] == ["radio", "wifi"] and len(words) > 2)


def wrong_secret(err: str) -> bool:
    """nmcli's error after a failed activation means a refused password."""
    e = err.lower()
    return any(k in e for k in ("secrets were required", "no secrets", "802.1x supplicant",
                                "4-way handshake", "wrong password", "sae", "psk"))


# ---- the Settings page backend ----------------------------------------------------
class NetworkSettings(QObject):
    changed = Signal()
    busyChanged = Signal()
    notice = Signal(str, str)                   # level, text (the launcher's toast)
    connectDone = Signal(bool, str)             # ok, message (the page closes its form on ok)
    _result = Signal(object)

    def __init__(self, parent: QObject | None = None, run=subprocess.run) -> None:
        super().__init__(parent)
        self._run = run
        self._lock = threading.Lock()
        self._pending = 0                       # jobs queued or running
        self._refresh_queued = False
        self._jobs: queue.Queue = queue.Queue()
        self._state: dict = {"wifiDevices": [], "wifiEnabled": False, "networks": [], "devices": [],
                             "saved": [], "country": ""}
        self._result.connect(self._apply, Qt.ConnectionType.QueuedConnection)
        self._timer = QTimer(self, interval=12000)      # rescan while the page is open
        self._timer.timeout.connect(self.scan)
        self._available = self._nmcli_ok()
        threading.Thread(target=self._worker, name="network", daemon=True).start()

    # ---- nmcli -----------------------------------------------------------------
    def _nmcli(self, *args: str, timeout: float = 30) -> subprocess.CompletedProcess:
        env = dict(os.environ, LC_ALL="C")
        if changes(args):
            print(f"[network] nmcli {' '.join(a for a in args[:8])}", flush=True)
        try:
            return self._run(["nmcli", *args], capture_output=True, text=True, timeout=timeout, env=env)
        except (OSError, subprocess.TimeoutExpired) as e:
            return subprocess.CompletedProcess(["nmcli", *args], 1, "", str(e))

    def _nmcli_ok(self) -> bool:
        return self._nmcli("-t", "-f", "RUNNING", "general").stdout.strip() == "running"

    def _job(self, fn, *args, refresh: bool = False) -> None:
        """Run fn on the network thread, in order. User actions are never
        dropped; a refresh already waiting in the queue is not added again."""
        with self._lock:
            if refresh and self._refresh_queued:
                return
            self._refresh_queued |= refresh
            self._pending += 1
        self.busyChanged.emit()
        self._jobs.put((fn, args, refresh))

    def _worker(self) -> None:
        while True:
            fn, args, refresh = self._jobs.get()
            if refresh:
                with self._lock:
                    self._refresh_queued = False
            try:
                res = fn(*args)
            except Exception as e:  # noqa: BLE001 - a failed step must never stop the page
                res = {"error": str(e)}
            self._result.emit(res)

    def _apply(self, res: dict) -> None:
        with self._lock:
            self._pending = max(0, self._pending - 1)
        self.busyChanged.emit()
        if "state" in res:
            self._state = res["state"]
            self.changed.emit()
        if "toast" in res:
            self.notice.emit(*res["toast"])
        if "connected" in res:
            self.connectDone.emit(res["connected"], res.get("message", ""))
        if res.get("error"):
            print(f"[network] {res['error']}", flush=True)

    def _read_state(self, rescan: bool = False) -> dict:
        devs = []
        wifi_devs = []
        for line in self._nmcli("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device").stdout.splitlines():
            f = split_terse(line)
            if len(f) < 4 or f[1] not in ("wifi", "ethernet"):
                continue
            info = {"device": f[0], "type": f[1], "state": f[2].split(" ")[0], "connection": f[3],
                    "ip": "", "gateway": "", "dns": "", "mac": "", "uuid": ""}
            show = self._nmcli("-t", "-f", "GENERAL.HWADDR,GENERAL.CON-UUID,IP4.ADDRESS,IP4.GATEWAY,IP4.DNS",
                               "device", "show", f[0]).stdout
            dns = []
            for row in show.splitlines():
                k, _, v = row.partition(":")
                v = v.replace("\\:", ":")
                if k == "GENERAL.HWADDR":
                    info["mac"] = v
                elif k == "GENERAL.CON-UUID":
                    info["uuid"] = v
                elif k.startswith("IP4.ADDRESS") and not info["ip"]:
                    info["ip"] = v
                elif k == "IP4.GATEWAY":
                    info["gateway"] = v
                elif k.startswith("IP4.DNS"):
                    dns.append(v)
            info["dns"] = ", ".join(dns)
            devs.append(info)
            if f[1] == "wifi":
                wifi_devs.append(f[0])
        saved, by_ssid = [], {}
        for line in self._nmcli("-t", "-f", "NAME,UUID,TYPE,DEVICE,AUTOCONNECT", "connection", "show").stdout.splitlines():
            f = split_terse(line)
            if len(f) < 5 or f[2] != "802-11-wireless":
                continue
            ssid = self._nmcli("-t", "-g", "802-11-wireless.ssid", "connection", "show", f[1]).stdout.strip() or f[0]
            saved.append({"name": f[0], "uuid": f[1], "ssid": ssid, "active": bool(f[3]),
                          "autoconnect": f[4] == "yes"})
            by_ssid[ssid] = f[1]
        enabled = self._nmcli("radio", "wifi").stdout.strip() == "enabled"
        networks = []
        if wifi_devs and enabled:
            listing = self._nmcli("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY,FREQ,CHAN", "device", "wifi", "list",
                                  "--rescan", "yes" if rescan else "auto", timeout=40).stdout
            networks = parse_networks(listing, by_ssid)
            for n in networks:
                n["bars"] = bars(n["signal"])
        return {"wifiDevices": wifi_devs, "wifiEnabled": enabled, "networks": networks, "devices": devs,
                "saved": sorted(saved, key=lambda s: s["ssid"].lower()), "country": self._country()}

    def _country(self) -> str:
        try:
            out = subprocess.run(["iw", "reg", "get"], check=False, capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.TimeoutExpired):
            return ""
        m = re.search(r"country (\w\w):", out)
        return m.group(1) if m else ""

    # ---- properties ---------------------------------------------------------------
    @Property(bool, constant=True)
    def available(self) -> bool:
        return self._available

    @Property(bool, notify=busyChanged)
    def busy(self) -> bool:
        return self._pending > 0

    @Property(bool, notify=changed)
    def wifiAvailable(self) -> bool:
        return bool(self._state["wifiDevices"])

    @Property(bool, notify=changed)
    def wifiEnabled(self) -> bool:
        return self._state["wifiEnabled"]

    @Property("QVariantList", notify=changed)
    def networks(self):
        return self._state["networks"]

    @Property("QVariantList", notify=changed)
    def devices(self):
        return self._state["devices"]

    @Property("QVariantList", notify=changed)
    def saved(self):
        return self._state["saved"]

    @Property(str, notify=changed)
    def country(self) -> str:
        return self._state["country"]

    @Property("QStringList", constant=True)
    def countries(self):
        return list(COUNTRIES)

    # ---- actions -------------------------------------------------------------------
    @Slot(bool)
    def setActive(self, on: bool) -> None:
        """The page is open: keep the list fresh."""
        if on:
            self.refresh()
            self._timer.start()
        else:
            self._timer.stop()

    @Slot()
    def refresh(self) -> None:
        if self._available:
            self._job(lambda: {"state": self._read_state()}, refresh=True)

    @Slot()
    def scan(self) -> None:
        if self._available:
            self._job(lambda: {"state": self._read_state(rescan=True)}, refresh=True)

    @Slot(bool)
    def setWifiEnabled(self, on: bool) -> None:
        def job():
            r = self._nmcli("radio", "wifi", "on" if on else "off")
            res = {"state": self._read_state()}
            if r.returncode:
                res["toast"] = ("error", tr("Could not change the Wi-Fi: %1").replace("%1", r.stderr.strip()[:120]))
            return res
        self._job(job)

    @Slot(str, str, str, bool, str, str)
    def connectTo(self, ssid: str, password: str, kind: str, hidden: bool, identity: str, eap: str) -> None:
        """Connect to a network: saved ones with their stored password, new
        ones created, activated and dropped again if they fail. identity and
        eap (peap | ttls) only for enterprise networks."""
        self._job(self._connect, ssid, password, kind, hidden, identity, eap)

    def _connect(self, ssid: str, password: str, kind: str, hidden: bool, identity: str, eap: str = "peap") -> dict:
        ssid = ssid.strip()
        if not ssid:
            return {"connected": False, "message": tr("Type the network name")}
        if kind == "wep":
            return {"connected": False, "message": tr("WEP networks are not supported (insecure since 2004): switch the router to WPA2 or WPA3")}
        st = self._read_state()
        dev = st["wifiDevices"][0] if st["wifiDevices"] else ""
        if not dev:
            return {"connected": False, "message": tr("No Wi-Fi adapter")}
        saved = next((s for s in st["saved"] if s["ssid"] == ssid), None)
        if saved and not password:                     # known network: its stored password
            r = self._nmcli("--wait", "45", "connection", "up", saved["uuid"], "ifname", dev, timeout=60)
            if r.returncode == 0:
                return {"connected": True, "state": self._read_state(),
                        "toast": ("ok", tr("Connected to %1").replace("%1", ssid))}
            return {"connected": False, "state": self._read_state(),
                    "message": tr("Could not connect: the password may have changed. Forget the network and connect again.")}
        if saved:                                      # a new password: start over
            self._nmcli("connection", "delete", saved["uuid"])
        tries = [kind] if kind or not password else ["wpa-psk"]
        if hidden and password and not kind:
            tries = ["wpa-psk", "sae"]                 # a hidden network does not say which
        last = ""
        for km in tries:
            ok, last = self._create_and_up(dev, ssid, password, km, hidden, identity, eap)
            if ok:
                return {"connected": True, "state": self._read_state(),
                        "toast": ("ok", tr("Connected to %1").replace("%1", ssid))}
        low = last.lower()
        msg = (tr("Network not found: is it in range?") if "no network with ssid" in low or "not found" in low
               else tr("Wrong password, or the network refused this console") if password and wrong_secret(last)
               # WPA3 keeps retrying a wrong password instead of refusing it
               else tr("Wrong password, or the network did not answer") if password and "timeout" in low
               else tr("Could not connect: %1").replace("%1", last.strip()[:160]))
        return {"connected": False, "state": self._read_state(), "message": msg}

    def _create_and_up(self, dev: str, ssid: str, password: str, km: str, hidden: bool, identity: str,
                       eap: str = "peap"):
        name = ssid
        args = ["connection", "add", "type", "wifi", "con-name", name, "ifname", dev, "ssid", ssid,
                "connection.autoconnect", "yes"]
        if hidden:
            args += ["802-11-wireless.hidden", "yes"]
        if km in ("wpa-psk", "sae"):
            args += ["wifi-sec.key-mgmt", km, "wifi-sec.psk-flags", "0"]
            if km == "sae":
                args += ["wifi-sec.pmf", "required"]
        elif km == "wpa-eap":
            # PEAP or TTLS with MSCHAPv2: what campus and office networks use;
            # the server certificate is checked against the system CAs
            args += ["wifi-sec.key-mgmt", "wpa-eap", "802-1x.eap", "ttls" if eap == "ttls" else "peap",
                     "802-1x.phase2-auth", "mschapv2", "802-1x.identity", identity.strip(),
                     "802-1x.system-ca-certs", "yes", "802-1x.password-flags", "0"]
        r = self._nmcli(*args)
        if r.returncode:
            return False, r.stderr
        uuid = re.search(r"\(([0-9a-f-]{36})\)", r.stdout)
        uuid = uuid.group(1) if uuid else name
        up = ["--wait", "45", "connection", "up", uuid, "ifname", dev]
        secret = None
        try:
            if km and password:
                fd, secret = tempfile.mkstemp(dir=RUNTIME, prefix=".bf-wifi-")
                with os.fdopen(fd, "w") as fh:         # mkstemp: mode 0600, only us
                    fh.write(secrets_file(km, password))
                up += ["passwd-file", secret]
            r = self._nmcli(*up, timeout=60)
        finally:
            if secret:
                os.unlink(secret)
        if r.returncode:
            self._nmcli("connection", "delete", uuid)  # a wrong password is not kept
            return False, r.stderr + r.stdout
        return True, ""

    @Slot(str)
    def disconnect(self, device: str) -> None:
        def job():
            r = self._nmcli("device", "disconnect", device)
            res = {"state": self._read_state()}
            if r.returncode:
                res["toast"] = ("error", r.stderr.strip()[:160])
            return res
        self._job(job)

    @Slot(str)
    def forget(self, uuid: str) -> None:
        def job():
            r = self._nmcli("connection", "delete", uuid)
            return {"state": self._read_state(),
                    "toast": ("info", tr("Network forgotten")) if r.returncode == 0 else ("error", r.stderr.strip()[:160])}
        self._job(job)

    @Slot(str, result="QVariantMap")
    def details(self, uuid: str) -> dict:
        """A connection's settings for the page (a quick nmcli call)."""
        keys = ("connection.id,connection.type,connection.autoconnect,ipv4.method,ipv4.addresses,ipv4.gateway,"
                "ipv4.dns,ipv4.ignore-auto-dns,ipv6.method,ipv6.dns,802-11-wireless.mtu,802-3-ethernet.mtu,"
                "802-11-wireless.cloned-mac-address,802-11-wireless.ssid")
        r = self._nmcli("-t", "-f", keys, "connection", "show", uuid)
        fields = {}
        for row in r.stdout.splitlines():
            k, _, v = row.partition(":")
            fields[k] = v.replace("\\:", ":")
        wifi = fields.get("connection.type") == "802-11-wireless"
        s = settings_from(fields, wifi)
        s.update({"uuid": uuid, "name": fields.get("connection.id", ""), "wifi": wifi,
                  "ssid": fields.get("802-11-wireless.ssid", "")})
        return s

    @Slot(str, result=str)
    def ensureWired(self, device: str) -> str:
        """The connection of a cable port, created when it has none."""
        dev = next((d for d in self._state["devices"] if d["device"] == device), None)
        if dev and dev["uuid"]:
            return dev["uuid"]
        for line in self._nmcli("-t", "-f", "UUID,TYPE,DEVICE", "connection", "show").stdout.splitlines():
            f = split_terse(line)
            if len(f) < 3 or f[1] != "802-3-ethernet":
                continue
            # active on this port, or saved for it (interface-name) but idle
            if f[2] == device or self._nmcli("-t", "-g", "connection.interface-name", "connection",
                                             "show", f[0]).stdout.strip() == device:
                return f[0]
        r = self._nmcli("connection", "add", "type", "ethernet", "ifname", device,
                        "con-name", tr("Cable %1").replace("%1", device))
        m = re.search(r"\(([0-9a-f-]{36})\)", r.stdout)
        return m.group(1) if m else ""

    @Slot(str, "QVariantMap", result=str)
    def check(self, uuid: str, settings: dict) -> str:
        return validate(dict(settings))

    @Slot(str, "QVariantMap")
    def save(self, uuid: str, settings: dict) -> None:
        s = dict(settings)
        problem = validate(s)
        if problem:
            self.notice.emit("warn", tr("Check the settings: %1").replace("%1", problem))
            return

        def job():
            wifi = bool(s.get("wifi"))
            r = self._nmcli("connection", "modify", uuid, *modify_args(s, wifi))
            if r.returncode:
                return {"state": self._read_state(), "toast": ("error", tr("Not saved: %1").replace("%1", r.stderr.strip()[:160]))}
            # apply now when it is in use (the cable keeps its link: a brief drop)
            active = any(d["uuid"] == uuid for d in self._read_state()["devices"])
            if active:
                up = self._nmcli("--wait", "30", "connection", "up", uuid, timeout=45)
                if up.returncode:
                    return {"state": self._read_state(),
                            "toast": ("error", tr("Saved, but it did not come up: %1").replace("%1", up.stderr.strip()[:160]))}
            return {"state": self._read_state(), "toast": ("ok", tr("Network settings saved"))}
        self._job(job)

    @Slot(str)
    def setCountry(self, code: str) -> None:
        code = code.strip().upper()
        if not re.fullmatch(r"[A-Z]{2}|00", code):
            return

        def job():
            try:
                r = subprocess.run(["pkexec", COUNTRY_HELPER, code], check=False, capture_output=True, text=True, timeout=30)
                ok = r.returncode == 0
                err = r.stderr.strip()
            except (OSError, subprocess.TimeoutExpired) as e:
                ok, err = False, str(e)
            return {"state": self._read_state(),
                    "toast": ("ok", tr("Wi-Fi country: %1").replace("%1", code)) if ok
                    else ("error", tr("Could not change the Wi-Fi country: %1").replace("%1", err[:120]))}
        self._job(job)
