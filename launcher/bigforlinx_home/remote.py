# SPDX-License-Identifier: GPL-3.0-or-later
"""Remote Play hosts known to Moonlight (paired computers).

Moonlight-qt stores its paired hosts in a QSettings INI file. We only read
it: pairing, certificates and app lists stay owned by Moonlight / Big Remote
Play. The 'moonlight' binary (Arch Linux ARM package moonlight-qt) does the
streaming with hardware decoding.
"""
from __future__ import annotations

import configparser
import re
from pathlib import Path

CONF_CANDIDATES = (
    Path.home() / ".config/Moonlight Game Streaming Project/Moonlight.conf",
    Path.home() / ".var/app/com.moonlight_stream.Moonlight/config/Moonlight Game Streaming Project/Moonlight.conf",
)


def moonlight_conf() -> Path | None:
    return next((p for p in CONF_CANDIDATES if p.is_file()), None)


def paired_hosts() -> list[dict]:
    """[{'name', 'address', 'paired', 'mac'}] from Moonlight's settings."""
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
    for key, value in sec.items():
        m = re.match(r"(\d+)\\(.+)", key)
        if not m:
            continue
        idx, field = m.groups()
        hosts.setdefault(idx, {})[field] = value.strip('"')
    out = []
    for idx in sorted(hosts, key=int):
        h = hosts[idx]
        address = h.get("manualaddress") or h.get("localaddress") or h.get("remoteaddress") or ""
        address = address.split(":")[0] if address.count(":") == 1 else address
        if not address:
            continue
        out.append({
            "name": h.get("hostname") or address,
            "address": address,
            "paired": bool(h.get("srvcert")),
            "mac": h.get("mac", ""),
        })
    return out
