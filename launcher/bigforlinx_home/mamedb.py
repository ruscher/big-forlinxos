# SPDX-License-Identifier: GPL-3.0-or-later
"""MAME's own knowledge of arcade ROM sets (data/mame.json.gz, generated from
`mame -listxml` by tools/mkmamedb.py): which sets exist, their real titles,
and whether MAME can actually run them on this system."""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

DB_FILE = Path(__file__).resolve().parent / "data" / "mame.json.gz"
BIOS, MECHANICAL, NOT_RUNNABLE, DEVICE = 1, 2, 4, 8


@dataclass(frozen=True)
class MameSet:
    name: str
    title: str
    year: str
    maker: str
    parent: str
    status: str            # good | imperfect | preliminary
    flags: int

    @property
    def support(self) -> bool:
        """BIOS or device ROMs: needed next to the games, not a game."""
        return bool(self.flags & (BIOS | DEVICE))

    @property
    def playable(self) -> bool:
        return not self.flags & (BIOS | DEVICE | MECHANICAL | NOT_RUNNABLE) \
            and self.status in ("good", "imperfect")

    def why_not(self) -> str:
        """Reason code (translated by the interface: reason_text)."""
        if self.flags & MECHANICAL:
            return "mechanical"
        if self.flags & NOT_RUNNABLE:
            return "not-runnable"
        if self.status == "preliminary":
            return "preliminary"
        return ""


def reason_text(code: str) -> str:
    """Translated reason for a code from MameSet.why_not."""
    from .reasons import reason_text as text
    return text(code)


@cache
def _db() -> tuple[str, dict]:
    try:
        with gzip.open(DB_FILE, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return "", {}
    return data.get("mame", ""), data.get("machines", {})


def version() -> str:
    return _db()[0]


def lookup(name: str) -> MameSet | None:
    rec = _db()[1].get(name.lower())
    return MameSet(name.lower(), *rec) if rec else None
