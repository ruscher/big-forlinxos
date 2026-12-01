# SPDX-License-Identifier: GPL-3.0-or-later
"""Game library: scans the user's ROM folders and keeps play statistics.

Layout (created on first run):
    ~/Jogos/<platform folder>/<game files>     e.g. ~/Jogos/snes/Game.sfc
    ~/Jogos/bios/                              BIOS files provided by the user
State is stored in ~/.local/share/bigforlinx/library.json (atomic writes).
Big ForlinxOS never ships ROMs or BIOS files.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from . import mamedb, systems

GAMES_DIR = Path(os.environ.get("BIGFORLINX_GAMES", Path.home() / "Jogos"))
STATE_FILE = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "bigforlinx/library.json"
_TAGS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
NATIVE = "linux"            # Games > Linux: installed Linux games (.desktop of category Game)


@dataclass
class Game:
    path: str
    platform: str
    title: str
    size: int
    favorite: bool = False
    last_played: float = 0.0
    play_seconds: float = 0.0
    play_count: int = 0
    emulator: str = ""          # user override (emulator id); empty = default
    sha1: str = ""              # filled lazily for duplicate detection
    problem: str = ""           # Smart Game Repair: why it did not start last time ("" = fine/untested)
    problem_emulator: str = ""  # the emulator that failed...
    problem_stamp: float = 0.0  # ...and its file's time: an updated emulator gets a new chance
    hidden: bool = False        # the player hid it from the library (still on disk)
    worked: bool = False        # it has run properly at least once

    @property
    def key(self) -> str:
        return self.path


def clean_title(name: str) -> str:
    """'Super Game (USA) [!].sfc' -> 'Super Game'"""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    title = _TAGS.sub("", stem).replace("_", " ").strip()
    return title or stem


def ensure_layout(base: Path = GAMES_DIR) -> None:
    base.mkdir(parents=True, exist_ok=True)
    (base / "bios").mkdir(exist_ok=True)
    for plat in systems.PLATFORMS:
        (base / plat.folders[0]).mkdir(exist_ok=True)


class Library:
    def __init__(self, base: Path = GAMES_DIR, state_file: Path = STATE_FILE, native=None):
        self.base = base
        self.state_file = state_file
        # Games > Linux: a callable giving [(.desktop path, title)] (store.native_games)
        self.native = native
        self.games: dict[str, Game] = {}
        self.history: dict[str, Game] = {}     # unreachable games' favourites/stats
        self._load()

    # -- persistence -----------------------------------------------------
    def _load(self) -> None:
        try:
            data = json.loads(self.state_file.read_text())
        except (OSError, ValueError):
            return
        for bucket, items in ((self.games, data.get("games", [])), (self.history, data.get("history", []))):
            for item in items:
                try:
                    g = Game(**item)
                except TypeError:
                    continue
                bucket[g.path] = g

    def save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "games": [asdict(g) for g in self.games.values()],
                   "history": [asdict(g) for g in self.history.values()]}
        fd, tmp = tempfile.mkstemp(dir=self.state_file.parent, prefix=".library.")
        with os.fdopen(fd, "w") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, self.state_file)

    # -- scanning --------------------------------------------------------
    def scan(self) -> int:
        """Rescan the games folder. Returns the number of games found."""
        found: dict[str, Game] = {}
        if self.base.is_dir():
            for plat in systems.PLATFORMS:
                for folder in plat.folders:
                    d = self.base / folder
                    if not d.is_dir():
                        continue
                    for entry in sorted(d.rglob("*")):
                        if not entry.is_file() or entry.name.startswith("."):
                            continue
                        if not systems.accepts(plat, entry.suffix.lower()):
                            continue
                        # multi-disc: a .m3u hides the .cue/.chd files it lists
                        if entry.suffix.lower() in (".cue", ".chd") and any(
                                p.suffix.lower() == ".m3u" for p in entry.parent.iterdir()):
                            continue
                        title = clean_title(entry.name)
                        if plat.id == "arcade":
                            ms = mamedb.lookup(entry.stem)
                            if ms and (ms.support or not ms.playable):
                                continue          # BIOS/device ROMs and unplayable sets are not games
                            if ms:
                                title = ms.title
                        key = str(entry)
                        old = self.games.get(key)
                        g = old or Game(path=key, platform=plat.id, title=title, size=entry.stat().st_size)
                        g.title = title
                        g.size = entry.stat().st_size
                        found[key] = g
        # Linux games: their .desktop file is the "path"; installed, so no size
        for key, title in (self.native() if self.native else []):
            g = self.games.get(key) or Game(path=key, platform=NATIVE, title=title, size=0)
            g.title, g.platform = title, NATIVE
            found[key] = g
        # games that vanished (their device was removed): keep favourites and
        # play time aside, so they come back when the device is imported again
        for key, g in self.games.items():
            if key not in found and (g.favorite or g.play_count or g.emulator or g.hidden or g.problem):
                self.history[key] = g
        for key, g in found.items():
            old_g = self.history.pop(key, None)
            if old_g is not None and g is not old_g:
                g.favorite, g.last_played = old_g.favorite, old_g.last_played
                g.play_seconds, g.play_count, g.emulator = old_g.play_seconds, old_g.play_count, old_g.emulator
                g.hidden, g.problem, g.worked = old_g.hidden, old_g.problem, old_g.worked
                g.problem_emulator, g.problem_stamp = old_g.problem_emulator, old_g.problem_stamp
        self.games = found
        self.save()
        return len(found)

    # -- queries ---------------------------------------------------------
    def visible(self) -> list[Game]:
        return [g for g in self.games.values() if not g.hidden]

    def by_platform(self) -> dict[str, list[Game]]:
        out: dict[str, list[Game]] = {}
        for g in self.visible():
            out.setdefault(g.platform, []).append(g)
        for lst in out.values():
            lst.sort(key=lambda g: g.title.lower())
        return out

    def recent(self, limit: int = 12) -> list[Game]:
        played = [g for g in self.visible() if g.last_played > 0]
        return sorted(played, key=lambda g: g.last_played, reverse=True)[:limit]

    def favorites(self) -> list[Game]:
        return sorted((g for g in self.visible() if g.favorite), key=lambda g: g.title.lower())

    def search(self, text: str) -> list[Game]:
        t = text.lower().strip()
        return sorted((g for g in self.visible() if t in g.title.lower()), key=lambda g: g.title.lower())

    def duplicates(self) -> list[list[Game]]:
        """Groups of identical files (same size, then same SHA-1)."""
        by_size: dict[int, list[Game]] = {}
        for g in self.games.values():
            if g.platform != NATIVE:              # a .desktop file is no game file
                by_size.setdefault(g.size, []).append(g)
        groups: list[list[Game]] = []
        for same in by_size.values():
            if len(same) < 2:
                continue
            by_hash: dict[str, list[Game]] = {}
            for g in same:
                if not g.sha1:
                    g.sha1 = file_hash(Path(g.path), "sha1")
                by_hash.setdefault(g.sha1, []).append(g)
            groups.extend(v for v in by_hash.values() if len(v) > 1)
        return groups

    # -- updates ---------------------------------------------------------
    def toggle_favorite(self, path: str) -> bool:
        g = self.games[path]
        g.favorite = not g.favorite
        self.save()
        return g.favorite

    def record_problem(self, path: str, reason: str, emulator: str = "", stamp: float = 0.0) -> None:
        g = self.games.get(path)
        if g:
            g.problem, g.problem_emulator, g.problem_stamp = reason, emulator, stamp
            self.save()

    def record_worked(self, path: str) -> None:
        g = self.games.get(path)
        if g and (g.problem or not g.worked):
            g.problem, g.problem_emulator, g.problem_stamp, g.worked = "", "", 0.0, True
            self.save()

    def set_hidden(self, path: str, hidden: bool) -> None:
        g = self.games.get(path)
        if g:
            g.hidden = hidden
            self.save()

    def hidden_games(self) -> list[Game]:
        return sorted((g for g in self.games.values() if g.hidden), key=lambda g: g.title.lower())

    def record_session(self, path: str, started: float, ended: float | None = None) -> None:
        g = self.games.get(path)
        if not g:
            return
        ended = ended or time.time()
        g.last_played = ended
        g.play_count += 1
        g.play_seconds += max(0.0, ended - started)
        self.save()


ART_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def cover_art(rom: Path, platform: str = "") -> str:
    """The user's own cover for a game, as a file URL ("" when there is none):
    an image named like the game next to it (Game.png beside Game.sfc), or in
    a covers/ folder there. Nothing is downloaded; no art is shipped."""
    stems = [rom.stem]
    if rom.parent.name == rom.stem:            # multi-file game folder: Game/Game.m3u
        stems.append(rom.parent.name)
    for folder in (rom.parent, rom.parent / "covers"):
        for stem in stems:
            for ext in ART_EXTS:
                p = folder / (stem + ext)
                if p.is_file():
                    return p.resolve().as_uri()
    if platform:                               # downloaded box art (covers.py)
        from .covers import cached_cover
        for stem in stems:
            c = cached_cover(platform, stem)
            if c:
                return c.as_uri()
    return ""


def file_hash(path: Path, algo: str = "md5") -> str:
    h = hashlib.new(algo)
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class BiosStatus:
    platform: str
    file: str
    expected_md5: str
    state: str          # "ok", "missing", "mismatch"
    found_md5: str = ""


def check_bios(base: Path = GAMES_DIR) -> list[BiosStatus]:
    out: list[BiosStatus] = []
    bios_dir = base / "bios"
    for plat in systems.PLATFORMS:
        for name, md5 in plat.bios:
            p = bios_dir / name
            if not p.is_file():
                out.append(BiosStatus(plat.id, name, md5, "missing"))
                continue
            got = file_hash(p)
            # md5 "": several valid versions exist (e.g. Atari ST TOS)
            out.append(BiosStatus(plat.id, name, md5, "ok" if got == md5 or not md5 else "mismatch", got))
    return out
