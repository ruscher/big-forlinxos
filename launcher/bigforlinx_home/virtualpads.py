# SPDX-License-Identifier: GPL-3.0-or-later
"""Virtual controllers: game controllers made by software, not plugged in.

Two programs make them on Big ForlinxOS:
- padmapd: a controller with buttons set up in Settings > Controllers is read
  through a virtual Xbox 360 twin (phys "bigforlinx-padmap/...");
- Sunshine (Share this console): one per remote player, and it keeps the
  pad of a client that left, idle, with the same name as the live one.
Idle twins are what made a second or third controller "not work": games
gave a player to a pad nobody holds. Settings > Controllers lists them from
sysfs (no device is opened), says which ones are in use, and can remove them.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

SYS_INPUT = Path("/sys/class/input")
DEV_INPUT = Path("/dev/input")
BITS = 64                       # sysfs capability words are unsigned longs (aarch64, x86_64)
BTN_TRIGGER, BTN_SOUTH, KEY_A, KEY_SPACE = 0x120, 0x130, 30, 57
ACTIVE_SECONDS = 120            # a pad used this recently is "in use"
PADMAP_UNIT = "bigforlinx-padmap.service"
SHARE_UNIT = "bigforlinx-share.service"


def _read(p: Path) -> str:
    try:
        return p.read_text(errors="replace").strip()
    except OSError:
        return ""


def key_bits(text: str) -> set[int]:
    """Key codes set in a sysfs capabilities/key bitmap ("1f0000 0 0 ...",
    most significant word first)."""
    out: set[int] = set()
    for i, word in enumerate(reversed(text.split())):
        try:
            v = int(word, 16)
        except ValueError:
            continue
        b = 0
        while v:
            if v & 1:
                out.add(i * BITS + b)
            v >>= 1
            b += 1
    return out


def kind_of(name: str, phys: str) -> str:
    if phys.startswith("bigforlinx-padmap"):
        return "padmap"
    if "Sunshine" in name or "libvirtualhid" in name:
        return "sunshine"
    return "other"


def scan(sys_input: Path = SYS_INPUT, dev_input: Path = DEV_INPUT) -> list[dict]:
    """[{path, name, phys, kind, created}] for every virtual game controller,
    oldest first. `created`: when its device node appeared (0 if unknown)."""
    out = []
    for ev in sorted(sys_input.glob("event*"), key=lambda p: int(p.name[5:]) if p.name[5:].isdigit() else 0):
        dev = ev / "device"
        if "/devices/virtual/" not in os.path.realpath(dev):
            continue                          # a real controller (USB, Bluetooth...)
        keys = key_bits(_read(dev / "capabilities" / "key"))
        if BTN_SOUTH not in keys and BTN_TRIGGER not in keys:
            continue
        if KEY_A in keys and KEY_SPACE in keys:
            continue                          # a virtual keyboard announcing every key
        name, phys = _read(dev / "name"), _read(dev / "phys")
        node = dev_input / ev.name
        try:
            created = node.stat().st_ctime
        except OSError:
            created = 0.0
        out.append({"path": str(node), "name": name or "?", "phys": phys,
                    "kind": kind_of(name, phys), "created": created})
    out.sort(key=lambda d: d["created"])
    return out


def describe(pads: list[dict], last_input: dict[str, float], now: float) -> list[dict]:
    """The pads with what the page shows: in use or idle, and the date of the
    last sign of life (a button pressed, else when it was made)."""
    out = []
    for p in pads:
        used = last_input.get(p["path"], 0.0)
        out.append({**p, "active": bool(used) and now - used < ACTIVE_SECONDS,
                    "lastInput": used, "last": used or p["created"]})
    return out


def restart(units: list[str], run=subprocess.run) -> list[str]:
    """Restart these user services (the virtual pads they made are removed
    and made again only for the controllers really there). Returns the ones
    that failed."""
    failed = []
    for unit in units:
        try:
            r = run(["systemctl", "--user", "restart", unit], capture_output=True, text=True, timeout=20, check=False)
            if r.returncode != 0:
                failed.append(unit)
        except (OSError, subprocess.SubprocessError):
            failed.append(unit)
    return failed


def unit_active(unit: str, run=subprocess.run) -> bool:
    try:
        return run(["systemctl", "--user", "is-active", "--quiet", unit], timeout=5, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
