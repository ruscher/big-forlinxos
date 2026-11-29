#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Report pins claimed by more than one enabled device in a Rockchip DTB.

A pin claimed twice makes the second driver fail to probe (e.g. the eMMC
losing its pins to an I2C bus), which can leave the kernel without a root
device. usage: check-pinconflicts.py board.dtb
"""
import subprocess
import sys

DTB = sys.argv[1]


def dts_nodes():
    """Parse `dtc -O dts` output into {path: {prop: raw}} with phandles."""
    txt = subprocess.check_output(["dtc", "-q", "-I", "dtb", "-O", "dts", DTB], text=True)
    nodes, stack = {}, []
    for raw in txt.splitlines():
        line = raw.strip()
        if line.endswith("{"):
            name = line[:-1].strip().split(":")[-1].strip()
            stack.append(name if name != "/" else "")
            nodes["/".join(stack) or "/"] = {}
        elif line.startswith("};"):
            stack.pop()
        elif "=" in line and stack is not None:
            k, v = line.rstrip(";").split("=", 1)
            nodes["/".join(stack) or "/"][k.strip()] = v.strip()
    return nodes


def cells(v):
    return [int(x, 16) for x in v.strip("<>").replace("><", " ").split() if x.startswith("0x")]


def main() -> int:
    nodes = dts_nodes()
    by_phandle = {cells(p["phandle"])[0]: path for path, p in nodes.items() if "phandle" in p}
    owners = {}
    for path, props in nodes.items():
        if props.get("status", '"okay"') not in ('"okay"', '"ok"'):
            continue
        # skip disabled parents
        parts = path.split("/")
        if any(nodes.get("/".join(parts[:i]), {}).get("status") == '"disabled"' for i in range(2, len(parts))):
            continue
        if "pinctrl-0" not in props:
            continue
        for ph in cells(props["pinctrl-0"]):
            grp = by_phandle.get(ph)
            pins = cells(nodes.get(grp, {}).get("rockchip,pins", "<>"))
            for i in range(0, len(pins), 4):
                pin = f"gpio{pins[i]}-{pins[i + 1]}"
                owners.setdefault(pin, []).append(f"{path} ({grp.split('/')[-1]})")
    bad = {p: o for p, o in owners.items() if len(o) > 1}
    for pin, who in sorted(bad.items()):
        print(f"CONFLICT {pin}:", *who, sep="\n    ")
    print(f"{len(owners)} pins checked, {len(bad)} conflicts")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
