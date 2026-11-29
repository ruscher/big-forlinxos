#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the compact MAME set database used by bigforlinx-import-games.

    mame -listxml | gzip > listxml.xml.gz
    tools/mkmamedb.py listxml.xml.gz launcher/bigforlinx_home/data/mame.json.gz

For every machine MAME knows (by ROM set name, e.g. "robocop") it keeps the
title, year, maker, parent set and what decides whether it can be played
here: emulation status, mechanical (pinball, slot machines), BIOS sets.
Device sets that carry ROMs (sound chips, protection) are kept by name only.
"""
import gzip
import json
import sys
import xml.etree.ElementTree as ET

# flag bits
BIOS, MECHANICAL, NOT_RUNNABLE, DEVICE = 1, 2, 4, 8


class _Prefixed:
    """A file object that yields `prefix`, then the rest of `rest`."""

    def __init__(self, prefix: bytes, rest):
        self.prefix, self.rest = prefix, rest

    def read(self, n: int = -1) -> bytes:
        if self.prefix:
            out, self.prefix = (self.prefix, b"") if n < 0 or n >= len(self.prefix) \
                else (self.prefix[:n], self.prefix[n:])
            return out
        return self.rest.read(n)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    src, out = sys.argv[1], sys.argv[2]
    opener = gzip.open if src.endswith(".gz") else open
    machines, version = {}, ""
    with opener(src, "rb") as raw:
        # the mame wrapper may print a first-run notice before the XML
        head = raw.read(64 * 1024)
        start = head.find(b"<?xml")
        if start < 0:
            sys.exit("no XML found (expected the output of mame -listxml)")
        fh = _Prefixed(head[start:], raw)
        for event, el in ET.iterparse(fh, events=("start", "end")):
            if event == "start" and el.tag == "mame":
                version = el.get("build", "").split(" ")[0]
            if event != "end" or el.tag != "machine":
                continue
            a = el.attrib
            if a.get("isdevice") == "yes":
                # device ROM sets (sound chips, protection) must sit next to the
                # games that need them: only the name matters
                if el.find("rom") is not None:
                    machines[a["name"]] = ["", "", "", "", "", DEVICE]
                el.clear()
                continue
            flags = (BIOS if a.get("isbios") == "yes" else 0) \
                | (MECHANICAL if a.get("ismechanical") == "yes" else 0) \
                | (NOT_RUNNABLE if a.get("runnable") == "no" else 0)
            drv = el.find("driver")
            status = drv.get("status", "") if drv is not None else ""
            machines[a["name"]] = [
                (el.findtext("description") or a["name"]).strip(),
                (el.findtext("year") or "").strip(),
                (el.findtext("manufacturer") or "").strip(),
                a.get("cloneof", ""),
                status,                       # good | imperfect | preliminary
                flags,
            ]
            el.clear()
    data = {"mame": version, "fields": ["title", "year", "maker", "parent", "status", "flags"],
            "machines": machines}
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(machines)} machines from MAME {version} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
