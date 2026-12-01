# SPDX-License-Identifier: GPL-3.0-or-later
"""Remote Play hosts known to Moonlight (paired computers).

Moonlight-qt stores its paired hosts in a QSettings INI file. We only read
it: pairing, certificates and app lists stay owned by Moonlight / Big Remote
Play. The 'moonlight' binary (Arch Linux ARM package moonlight-qt) does the
streaming with hardware decoding.
"""
from __future__ import annotations

import configparser
import ipaddress
import json
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HTTP_PORT = 47989          # Sunshine/GameStream serverinfo port (Moonlight's default)
PROBE_TIMEOUT = 0.8        # seconds per address; all addresses are probed at once

CONF_CANDIDATES = (
    Path.home() / ".config/Moonlight Game Streaming Project/Moonlight.conf",
    Path.home() / ".var/app/com.moonlight_stream.Moonlight/config/Moonlight Game Streaming Project/Moonlight.conf",
)


def moonlight_conf() -> Path | None:
    return next((p for p in CONF_CANDIDATES if p.is_file()), None)


def paired_hosts() -> list[dict]:
    """[{'name', 'address', 'paired', 'mac', 'apps'}] from Moonlight's settings."""
    path = moonlight_conf()
    if not path:
        return []
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        cp.read(path, encoding="utf-8")
    except (configparser.Error, OSError, UnicodeDecodeError):
        return []
    if "hosts" not in cp:
        return []
    sec = cp["hosts"]
    hosts: dict[str, dict] = {}
    apps: dict[str, dict[str, dict]] = {}
    for key, value in sec.items():
        m = re.match(r"(\d+)\\apps\\(\d+)\\(\w+)$", key)    # 1\apps\2\name: the PC's game list
        if m:
            idx, app, field = m.groups()
            apps.setdefault(idx, {}).setdefault(app, {})[field] = value.strip('"')
            continue
        m = re.match(r"(\d+)\\(.+)", key)
        if not m:
            continue
        idx, field = m.groups()
        hosts.setdefault(idx, {})[field] = value.strip('"')
    out = []
    for idx in sorted(hosts, key=int):
        h = hosts[idx]
        # Moonlight keeps each address with its own port (manualport...);
        # a port that is not GameStream's default travels with the address
        addrs = [_with_port(h.get(f"{k}address", ""), h.get(f"{k}port", ""))
                 for k in ("manual", "local", "ipv6", "remote")]
        addrs = [a for i, a in enumerate(addrs) if a and a not in addrs[:i]]
        if not addrs:
            continue
        out.append({
            "name": h.get("hostname") or addrs[0],
            "address": addrs[0],
            "addresses": addrs,
            "paired": bool(h.get("srvcert")),
            "mac": h.get("mac", ""),
            # games the PC shares, as Moonlight last saw them (no network needed)
            "apps": [a["name"] for _, a in sorted(apps.get(idx, {}).items(), key=lambda kv: int(kv[0]))
                     if a.get("name") and a.get("hidden", "false").lower() != "true"],
        })
    return out


def _with_port(address: str, port: str | int = "") -> str:
    """An address from Moonlight's settings as Moonlight's command line takes
    it: "host", "host:port", "[ipv6]" or "[ipv6]:port" (the default port is
    left out). Older settings kept "host:port" in the address itself."""
    address = address.strip()
    if not address:
        return ""
    try:
        host, inline = split_address(address)
    except ValueError:
        return ""
    try:
        p = int(port or 0) or inline
    except ValueError:
        p = inline
    return format_address(host, p)


def split_address(text: str) -> tuple[str, int]:
    """(host, port) from "host", "host:port", "ipv6", "[ipv6]" or
    "[ipv6]:port" (port 0 when none is given). ValueError when malformed."""
    text = text.strip()
    if not text:
        raise ValueError("empty")
    if text.startswith("["):
        host, sep, rest = text[1:].partition("]")
        if not sep or (rest and not rest.startswith(":")):
            raise ValueError(text)
        return host, _port(rest[1:]) if rest else 0
    if text.count(":") == 1:
        host, _, port = text.partition(":")
        return host, _port(port)
    return text, 0


def _port(text: str) -> int:
    if not text.isdigit() or not 0 < int(text) < 65536:
        raise ValueError(text)
    return int(text)


def format_address(host: str, port: int = 0) -> str:
    """The address for Moonlight: IPv6 in brackets, the port only when it is
    not GameStream's default (47989)."""
    shown = f"[{host}]" if ":" in host else host
    return f"{shown}:{port}" if port and port != HTTP_PORT else shown


HOSTNAME = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?$")


def parse_host(address: str, port: str = "") -> tuple[str, str]:
    """A computer typed by hand: (address for Moonlight, "") or ("", error).

    The address is an IPv4 ("192.168.0.10"), an IPv6 ("fd7a::1", brackets
    optional, a zone such as "%eth0" for link-local ones) or a name
    ("gaming-pc.local"); the port, optional, may also come in the address
    ("192.168.0.10:47989", "[fd7a::1]:47989"). Errors: "address", "port"."""
    address, port = address.strip(), port.strip()
    try:
        host, inline = split_address(address)
    except ValueError:
        # a bare IPv6 has many colons: split_address takes it whole
        return "", "port" if address.count(":") == 1 else "address"
    if port:
        try:
            p = _port(port)
        except ValueError:
            return "", "port"
        if inline and inline != p:
            return "", "port"
    else:
        p = inline
    try:
        ip = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        if ":" in host or not HOSTNAME.match(host) or host.replace(".", "").isdigit():
            return "", "address"
        return format_address(host, p), ""
    if ip.is_unspecified or ip.is_multicast:
        return "", "address"
    return format_address(host, p), ""


def tailscale_address(hostname: str) -> str:
    """The Tailscale IPv4 of an online peer called `hostname`, or ''."""
    if not hostname:
        return ""
    try:
        r = subprocess.run(["tailscale", "status", "--json"], capture_output=True,
                           text=True, timeout=3, check=False)
        peers = (json.loads(r.stdout or "{}").get("Peer") or {}).values()
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError):
        return ""
    want = hostname.lower()
    for p in peers:
        names = {str(p.get("HostName", "")).lower(), str(p.get("DNSName", "")).split(".")[0].lower()}
        if want in names and p.get("Online"):
            return next((ip for ip in p.get("TailscaleIPs") or [] if "." in ip), "")
    return ""


def _answers(address: str) -> bool:
    try:
        host, port = split_address(address)
        with socket.create_connection((host, port or HTTP_PORT), timeout=PROBE_TIMEOUT):
            return True
    except (OSError, ValueError):
        return False


def reachable_address(address: str, hosts: list[dict] | None = None) -> str:
    """Pick the address of the PC behind `address` that answers right now.

    Moonlight's settings only know the home-network and public addresses;
    away from home (or with no port forwarding) the PC is reachable through
    Tailscale instead. Order of preference: home network, then Tailscale
    (Moonlight may have saved it as the manual address), then public. Falls back to
    `address` unchanged when nothing answers, so Moonlight shows its own error.
    """
    host = next((h for h in (paired_hosts() if hosts is None else hosts)
                 if address in h.get("addresses", [h.get("address")])), None)
    if host is None:
        return address
    order = list(host.get("addresses") or [address])
    ts = tailscale_address(host.get("name", ""))
    if ts and ts not in order:
        order.append(ts)
    order.sort(key=_rank)           # stable: Moonlight's own order within a kind
    with ThreadPoolExecutor(max_workers=len(order)) as pool:
        ok = list(pool.map(_answers, order))
    return next((a for a, good in zip(order, ok, strict=True) if good), address)


def _rank(address: str) -> int:
    """0 home network (or a name), 1 Tailscale/CGNAT (encrypted: costs CPU here), 2 public."""
    try:
        ip = ipaddress.ip_address(split_address(address)[0].split("%", 1)[0])
    except ValueError:
        return 0
    if ip in ipaddress.ip_network("100.64.0.0/10"):
        return 1
    return 0 if ip.is_private else 2
