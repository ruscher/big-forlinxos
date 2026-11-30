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
        addrs = [_strip_port(h.get(k, "")) for k in ("manualaddress", "localaddress", "remoteaddress")]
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


def _strip_port(address: str) -> str:
    address = address.strip()
    return address.split(":")[0] if address.count(":") == 1 else address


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
        with socket.create_connection((address, HTTP_PORT), timeout=PROBE_TIMEOUT):
            return True
    except OSError:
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
        ip = ipaddress.ip_address(address)
    except ValueError:
        return 0
    if ip in ipaddress.ip_network("100.64.0.0/10"):
        return 1
    return 0 if ip.is_private else 2
