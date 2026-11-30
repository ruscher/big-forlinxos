# SPDX-License-Identifier: GPL-3.0-or-later
"""Game covers from the internet: the libretro-thumbnails collection (the
same box art RetroArch's online updater uses), one GitHub repository per
system, files named like No-Intro/Redump ("Streets of Rage 2 (USA).png").

- A game named like No-Intro/Redump is fetched straight by its name (no API
  call). Otherwise the system's list of covers (the Named_Boxarts folder,
  GitHub tree API: two small requests) is fetched once and kept for 14 days,
  and the game is matched by its title with the preferred region (USA, World,
  Brazil, Europe, Japan).
- Covers are cached in ~/.cache/bigforlinx/covers/<platform>/; a game with
  no cover upstream is remembered for 7 days instead of asked again (only
  when every list was read: a network failure is tried again later).
- The user's own cover (Game.png next to Game.sfc) always wins: this only
  fills the gaps. Downloads run on a background thread, never during a game,
  and can be turned off (Settings > Game covers from the internet).
"""
from __future__ import annotations

import difflib
import json
import os
import queue
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "bigforlinx" / "covers"
INDEX_DAYS, MISS_DAYS = 14, 7
MAX_BYTES = 4 * 1024 * 1024                 # one cover
MAX_INDEX_BYTES = 16 * 1024 * 1024          # one folder listing (MAME: ~2 MB)
USER_AGENT = "bigforlinx-launcher (covers)"
API = "https://api.github.com/repos/libretro-thumbnails/{repo}/git/trees/{tree}"
RAW = "https://raw.githubusercontent.com/libretro-thumbnails/{repo}/master/Named_Boxarts/{name}.png"
REGIONS = ("usa", "world", "brazil", "europe", "japan")
# libretro replaces these in file names (thumbnail naming rules)
FORBIDDEN = re.compile(r'[&*/:`<>?\\|"]')
TAGS = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")

REPOS: dict[str, tuple[str, ...]] = {
    "nes": ("Nintendo_-_Nintendo_Entertainment_System",),
    "snes": ("Nintendo_-_Super_Nintendo_Entertainment_System",),
    "gb": ("Nintendo_-_Game_Boy",),
    "gbc": ("Nintendo_-_Game_Boy_Color",),
    "gba": ("Nintendo_-_Game_Boy_Advance",),
    "n64": ("Nintendo_-_Nintendo_64",),
    "nds": ("Nintendo_-_Nintendo_DS",),
    "gc": ("Nintendo_-_GameCube", "Nintendo_-_Wii"),
    "pokemini": ("Nintendo_-_Pokemon_Mini",),
    "virtualboy": ("Nintendo_-_Virtual_Boy",),
    "megadrive": ("Sega_-_Mega_Drive_-_Genesis",),
    "mastersystem": ("Sega_-_Master_System_-_Mark_III",),
    "gamegear": ("Sega_-_Game_Gear",),
    "segacd": ("Sega_-_Mega-CD_-_Sega_CD", "Sega_-_32X"),
    "saturn": ("Sega_-_Saturn",),
    "dreamcast": ("Sega_-_Dreamcast",),
    "psx": ("Sony_-_PlayStation",),
    "ps2": ("Sony_-_PlayStation_2",),
    "psp": ("Sony_-_PlayStation_Portable",),
    "pce": ("NEC_-_PC_Engine_-_TurboGrafx_16", "NEC_-_PC_Engine_CD_-_TurboGrafx-CD"),
    "ngp": ("SNK_-_Neo_Geo_Pocket_Color", "SNK_-_Neo_Geo_Pocket"),
    "wonderswan": ("Bandai_-_WonderSwan_Color", "Bandai_-_WonderSwan"),
    "arcade": ("MAME",),
    "atari2600": ("Atari_-_2600",),
    "atari5200": ("Atari_-_5200",),
    "atari7800": ("Atari_-_7800",),
    "lynx": ("Atari_-_Lynx",),
    "jaguar": ("Atari_-_Jaguar",),
    "atarist": ("Atari_-_ST",),
    "colecovision": ("Coleco_-_ColecoVision",),
    "intellivision": ("Mattel_-_Intellivision",),
    "odyssey2": ("Magnavox_-_Odyssey2",),
    "c64": ("Commodore_-_64",),
    "amiga": ("Commodore_-_Amiga",),
    "zxspectrum": ("Sinclair_-_ZX_Spectrum",),
    "amstradcpc": ("Amstrad_-_CPC",),
    "dos": ("DOS",),
    "scummvm": ("ScummVM",),
}


def safe_name(stem: str) -> str:
    return FORBIDDEN.sub("_", stem)


def norm(title: str) -> str:
    """'The Revenge of Shinobi (USA, Europe) (Rev B)' -> 'revenge of shinobi'"""
    t = TAGS.sub("", title).lower()
    t = re.sub(r"^the\s+|,\s*the$", "", t.strip())
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def region_rank(name: str) -> tuple[int, int, int]:
    """Preferred region first; then without Beta/Proto/Demo/Rev; then shorter."""
    tags = " ".join(re.findall(r"\(([^)]*)\)", name)).lower()
    reg = next((i for i, r in enumerate(REGIONS) if r in tags), len(REGIONS))
    odd = int(bool(re.search(r"\b(beta|proto|demo|sample|kiosk|pirate|hack|unl)\b", tags)))
    return (reg, odd, len(name))


def best_match(names: list[str], stem: str, title: str = "") -> str | None:
    """The cover for this game among a system's cover names (stems)."""
    exact = safe_name(stem)
    have = set(names)
    if exact in have:
        return exact
    keys = [norm(stem)] + ([norm(title)] if title else [])
    by_norm: dict[str, list[str]] = {}
    for n in names:
        by_norm.setdefault(norm(n), []).append(n)
    for key in keys:
        if key and key in by_norm:
            return min(by_norm[key], key=region_rank)
    # MAME titles and slightly different spellings: the closest base title
    for key in keys:
        close = difflib.get_close_matches(key, list(by_norm), n=1, cutoff=0.88) if key else []
        if close:
            return min(by_norm[close[0]], key=region_rank)
    return None


def _get(url: str, timeout: float = 25, limit: int = MAX_BYTES) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise OSError("too large")
    return data


class Missing(Exception):
    """The server answered: there is no such file (HTTP 404)."""


def _cover_bytes(fetch, repo: str, name: str) -> bytes:
    try:
        data = fetch(RAW.format(repo=repo, name=urllib.parse.quote(name)))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Missing(name) from None
        raise
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise Missing(name)
    return data


def _write_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".cover.")
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def _tree(fetch, repo: str, tree: str) -> list[dict]:
    data = json.loads(fetch(API.format(repo=repo, tree=tree), limit=MAX_INDEX_BYTES).decode())
    return data.get("tree", [])


def index(repo: str, cache: Path = CACHE, fetch=_get) -> list[str] | None:
    """Cover names (stems) of one system; cached for INDEX_DAYS; a stale copy
    beats nothing when the network fails. None: no list (network, API limit)."""
    f = cache / ".index" / f"{repo}.json"
    try:
        data = json.loads(f.read_text())
        if time.time() - data["time"] < INDEX_DAYS * 86400:
            return data["names"]
    except (OSError, ValueError, KeyError):
        data = None
    try:
        # only the box art folder: the whole repository is too big to list
        sha = next(e["sha"] for e in _tree(fetch, repo, "master")
                   if e.get("path") == "Named_Boxarts" and e.get("type") == "tree")
        names = sorted(e["path"][:-4] for e in _tree(fetch, repo, sha)
                       if e.get("type") == "blob" and e.get("path", "").endswith(".png"))
        _write_atomic(f, json.dumps({"time": time.time(), "names": names}).encode())
        return names
    except (OSError, ValueError, KeyError, StopIteration) as e:
        print(f"[covers] {repo}: no list ({e})", flush=True)
        return data["names"] if data else None


def cached_cover(platform: str, stem: str, cache: Path = CACHE) -> Path | None:
    p = cache / platform / (safe_name(stem) + ".png")
    return p if p.is_file() else None


def fetch_cover(platform: str, stem: str, title: str = "", cache: Path = CACHE, fetch=_get) -> Path | None:
    """Download this game's cover into the cache (None when there is none)."""
    if cached_cover(platform, stem, cache):
        return cached_cover(platform, stem, cache)
    misses_f = cache / platform / ".misses.json"
    try:
        misses = json.loads(misses_f.read_text())
    except (OSError, ValueError):
        misses = {}
    if time.time() - misses.get(stem, 0) < MISS_DAYS * 86400:
        return None
    target = cache / platform / (safe_name(stem) + ".png")
    repos = REPOS.get(platform, ())
    try:
        # named like No-Intro/Redump: straight from its name, no API request
        for repo in repos:
            try:
                _write_atomic(target, _cover_bytes(fetch, repo, safe_name(stem)))
                return target
            except Missing:
                pass
        for repo in repos:
            names = index(repo, cache, fetch)
            if names is None:
                return None                    # no list now: try again next time
            name = best_match(names, stem, title)
            if not name or name == safe_name(stem):
                continue
            try:
                _write_atomic(target, _cover_bytes(fetch, repo, name))
                return target
            except Missing:
                continue
    except OSError:
        return None                            # the network: try again next time
    misses[stem] = time.time()
    try:
        _write_atomic(misses_f, json.dumps(misses).encode())
    except OSError:
        pass
    return None


class CoverFetcher(QObject):
    """Fills missing covers in the background, one at a time."""
    coverReady = Signal(str)                  # game path

    def __init__(self, parent: QObject | None = None, cache: Path = CACHE) -> None:
        super().__init__(parent)
        self._cache = cache
        self._queue: queue.Queue = queue.Queue()
        self._queued: set[str] = set()
        self._paused = threading.Event()
        self._enabled = True
        threading.Thread(target=self._loop, name="covers", daemon=True).start()

    def set_enabled(self, on: bool) -> None:
        self._enabled = on

    def set_paused(self, paused: bool) -> None:
        """A game is running: no downloads competing with it."""
        if paused:
            self._paused.set()
        else:
            self._paused.clear()

    def want(self, path: str, platform: str, stem: str, title: str) -> None:
        if not self._enabled or path in self._queued or platform not in REPOS:
            return
        self._queued.add(path)
        self._queue.put((path, platform, stem, title))

    def _loop(self) -> None:
        try:
            os.nice(10)
        except OSError:
            pass
        while True:
            path, platform, stem, title = self._queue.get()
            while self._paused.is_set():
                time.sleep(2)
            if not self._enabled:
                continue
            try:
                if fetch_cover(platform, stem, title, self._cache):
                    self.coverReady.emit(path)
            except Exception as e:  # noqa: BLE001 - a cover is never worth a crash
                print(f"[covers] {platform}/{stem}: {e}", flush=True)
