#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Update the .ts catalogs from the sources and compile .qm files.

usage: python3 tools/i18n.py [--check]
--check fails when a source string has no translation (used in CI).
"""
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent / "bigforlinx_home"
sys.path.insert(0, str(HERE))
from translations_pt_BR import PT_BR  # noqa: E402

KEEP_SOURCE = {"Small hardware. Big possibilities."}


def qt_tool(name: str) -> str:
    for cand in (f"/usr/lib/qt6/bin/{name}", f"{name}6", name, f"pyside6-{name}"):
        if shutil.which(cand) or Path(cand).is_file():
            return cand
    sys.exit(f"{name} not found (install qt6-tools)")


def main() -> int:
    check = "--check" in sys.argv
    ts = PKG / "i18n" / "bigforlinx_home_pt_BR.ts"
    sources = sorted(str(p.relative_to(PKG)) for p in [*PKG.glob("qml/**/*.qml"), *PKG.glob("*.py")])
    subprocess.run([qt_tool("lupdate"), "-silent", "-no-obsolete", "-target-language", "pt_BR",
                    *sources, "-ts", str(ts.relative_to(PKG))], cwd=PKG, check=True)
    tree = ET.parse(ts)
    missing = []
    for msg in tree.getroot().iter("message"):
        src = msg.find("source").text
        tr = msg.find("translation")
        if src in PT_BR:
            tr.text = PT_BR[src]
            tr.attrib.pop("type", None)
        elif src in KEEP_SOURCE:
            tr.text = src
            tr.attrib.pop("type", None)
        else:
            missing.append(src)
    tree.write(ts, encoding="utf-8", xml_declaration=True)
    subprocess.run([qt_tool("lrelease"), "-silent", str(ts)], check=True)
    if missing:
        print("untranslated:", *missing, sep="\n  ")
        return 1 if check else 0
    print(f"pt_BR: {ts.with_suffix('.qm').name} up to date")
    return 0


if __name__ == "__main__":
    sys.exit(main())
