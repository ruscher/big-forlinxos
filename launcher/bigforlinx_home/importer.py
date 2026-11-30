# SPDX-License-Identifier: GPL-3.0-or-later
"""Find games anywhere (SD card, USB drive, a network share) and file them in
the launcher library, ~/Games/<platform>/, one folder per emulator family.

    bigforlinx-import-games SOURCE... [--mode link|copy|move] [--dry-run]

Identification, most reliable first:
  1. a folder on the way names the platform ("SNES", "Mega Drive", "PS1", ...)
  2. the file content (cartridge/disc headers) - required for extensions that
     several systems share: .iso .bin .cue .ccd .pbp .exe .cso .zip
  3. an extension that only one platform uses
Multi-file games stay together: .cue/.gdi/.ccd/.m3u with the files they list.
BIOS files are recognised by MD5 and go to ~/Games/bios.

The default mode is "link": symbolic links, nothing is copied (the games keep
living on the card) and the source is never modified. "copy" duplicates into
~/Games; "move" moves them (same filesystem only). Nothing is ever deleted
or overwritten.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from . import mamedb, reasons, systems
from .library import GAMES_DIR, clean_title

PLATFORMS = {p.id: p for p in systems.PLATFORMS}

# Folder names people use, beyond the canonical ones in systems.py
ALIASES = {
    "nes": ["nintendo", "nintendo entertainment system", "famicom"],
    "snes": ["super nintendo", "super nes", "super famicom", "snes9x"],
    "gb": ["game boy", "gameboy"],
    "gbc": ["game boy color", "gameboy color"],
    "gba": ["game boy advance", "gameboy advance"],
    "n64": ["nintendo 64"],
    "nds": ["nintendo ds", "ds"],
    "gc": ["game cube", "nintendo gamecube", "wii", "dolphin"],
    "megadrive": ["mega drive", "sega genesis", "sega mega drive"],
    "mastersystem": ["master system", "sega master system"],
    "gamegear": ["game gear", "sega game gear"],
    "segacd": ["sega cd", "mega cd", "sega 32x"],
    "saturn": ["sega saturn"],
    "dreamcast": ["sega dreamcast"],
    "psx": ["playstation 1", "playstation one", "ps one", "psone", "sony playstation"],
    "ps2": ["playstation 2"],
    "psp": ["playstation portable"],
    "pce": ["pc engine", "turbografx", "turbografx-16", "turbografx 16", "pc engine cd"],
    "arcade": ["fba", "fbalpha", "neo geo", "neo-geo", "cps1", "cps2", "cps3"],
    "dos": ["msdos", "ms-dos", "dosbox"],
    "atari2600": ["atari 2600", "atari"],
    "atarist": ["atari st"],
    "c64": ["commodore 64", "commodore"],
    "amiga": ["commodore amiga"],
    "pokemini": ["pokemon mini", "pokémon mini"],
    "virtualboy": ["virtual boy", "nintendo virtual boy"],
    "ngp": ["neo geo pocket", "neo geo pocket color", "neogeo pocket", "neogeo pocket color"],
    "wonderswan": ["wonderswan color", "wonder swan", "bandai wonderswan"],
    "atari5200": ["atari 5200"],
    "atari7800": ["atari 7800"],
    "lynx": ["atari lynx"],
    "jaguar": ["atari jaguar"],
    "odyssey2": ["odyssey 2", "magnavox odyssey 2", "philips videopac"],
    "zxspectrum": ["zx spectrum", "sinclair zx spectrum"],
    "amstradcpc": ["amstrad cpc"],
}


def _norm(name: str) -> str:
    return re.sub(r"[\s_.\-]+", " ", name.lower()).strip()


FOLDER_TO_PLATFORM: dict[str, str] = {}
for _p in systems.PLATFORMS:
    for _f in (*_p.folders, _p.name, _p.device_folder, *ALIASES.get(_p.id, [])):
        if not _f:
            continue
        FOLDER_TO_PLATFORM.setdefault(_norm(_f), _p.id)

EXT_OWNERS: dict[str, list[str]] = {}
for _p in systems.PLATFORMS:
    for _e in _p.extensions:
        EXT_OWNERS.setdefault(_e, []).append(_p.id)

BIOS_MD5 = {md5: (name, p.id) for p in systems.PLATFORMS for name, md5 in p.bios if md5}

# files that belong to a game set but are never a game on their own
COMPANIONS = {".bin", ".img", ".sub", ".raw", ".wav", ".iso", ".ecm", ".ape", ".flac", ".mp3", ".ogg"}
SET_HEADS = {".cue", ".gdi", ".ccd", ".m3u", ".mds"}
SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}
# Windows/Linux system folders found on drives (lower case)
SKIP_DIRS = {"system volume information", "lost+found", "found.000", "recycler", "windows",
             "program files", "program files (x86)", "programdata", "$recycle.bin"}
MAX_SNIFF = 64 * 1024 * 1024    # never read more than this from one file
# Games for systems no emulator here can run: reported, never added
OTHER_SYSTEMS = {".nsp": "Nintendo Switch", ".xci": "Nintendo Switch", ".nsz": "Nintendo Switch",
                 ".xcz": "Nintendo Switch", ".3ds": "Nintendo 3DS", ".cia": "Nintendo 3DS",
                 ".cci": "Nintendo 3DS", ".cxi": "Nintendo 3DS", ".wud": "Wii U", ".wux": "Wii U",
                 ".wua": "Wii U", ".rpx": "Wii U", ".vpk": "PlayStation Vita", ".xex": "Xbox 360",
                 ".xbe": "Xbox"}
# Never a game, wherever they are (covers, manuals, notes, emulator settings)
NOT_GAMES = {".txt", ".nfo", ".diz", ".md", ".pdf", ".doc", ".docx", ".odt", ".rtf", ".htm", ".html", ".url",
             ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".svg", ".ico", ".ini", ".cfg", ".xml", ".json",
             ".sav", ".srm", ".state", ".mcr", ".log", ".db", ".dat", ".sfv", ".md5", ".sha1"}


# --- content identification -------------------------------------------------

def _read(path: Path, offset: int, size: int) -> bytes:
    try:
        with path.open("rb") as fh:
            fh.seek(offset)
            return fh.read(size)
    except OSError:
        return b""


def _iso9660_pvd(path: Path, sector: int = 2048, header: int = 0) -> bytes:
    """Primary volume descriptor (LBA 16) of a cooked (2048) or raw (2352) image."""
    return _read(path, header + 16 * sector, 2048)


def _iso_sectors(path: Path, lba: int, size: int, sector: int = 2048, user: int = 0) -> bytes:
    """`size` bytes of user data from LBA on, cooked (2048) or raw (2352) image."""
    if sector == 2048:
        return _read(path, lba * 2048, size)
    out = b""
    while len(out) < size:
        chunk = _read(path, lba * sector + user, 2048)
        if not chunk:
            break
        out += chunk
        lba += 1
    return out[:size]


def _iso_root(path: Path, sector: int = 2048, user: int = 0) -> dict[str, tuple[int, int]]:
    """Root directory of an ISO9660 image (cooked 2048, or raw 2352 with the
    user data at `user`): upper-case name -> (extent LBA, size)."""
    pvd = _iso_sectors(path, 16, 2048, sector, user)
    if pvd[1:6] != b"CD001":
        return {}
    lba, size = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
    data = _iso_sectors(path, lba, min(size, 64 * 1024), sector, user)
    entries, i = {}, 0
    while i + 33 <= len(data):
        ln = data[i]
        if ln == 0:                            # records never cross a sector
            i = (i // 2048 + 1) * 2048
            continue
        nl = data[i + 32]
        name = data[i + 33:i + 33 + nl].decode("ascii", "replace").split(";")[0].upper()
        entries[name] = (struct.unpack_from("<I", data, i + 2)[0], struct.unpack_from("<I", data, i + 10)[0])
        i += ln
    return entries


def iso_declared_size(path: Path) -> int:
    """Size an ISO9660 image says it has (volume space size); 0 if not one."""
    pvd = _iso9660_pvd(path)
    if pvd[1:6] != b"CD001":
        return 0
    blocks, block = struct.unpack_from("<I", pvd, 80)[0], struct.unpack_from("<H", pvd, 128)[0]
    return blocks * (block if block in (512, 1024, 2048) else 2048)


def _system_cnf(path: Path, sector: int = 2048, user: int = 0) -> bytes:
    cnf = _iso_root(path, sector, user).get("SYSTEM.CNF")
    return _iso_sectors(path, cnf[0], min(cnf[1], 4096), sector, user) if cnf else b""


def sniff_disc_track(path: Path) -> str | None:
    """Identify a CD/DVD data track (.bin/.img/.iso, raw 2352 or cooked 2048)."""
    raw = _read(path, 0, 12) == b"\x00" + b"\xff" * 10 + b"\x00"
    user = 16 if raw else 0                    # MODE1 user data offset in a raw sector
    first = _read(path, user, 0x100)
    if first.startswith(b"SEGADISCSYSTEM"):
        return "segacd"
    if first.startswith(b"SEGA SEGASATURN"):
        return "saturn"
    if b"SEGA SEGAKATANA" in first:
        return "dreamcast"
    sector = 2352 if raw else 2048
    # MODE2/XA (PlayStation) has 8 more header bytes than MODE1
    for off in ((24, 16) if raw else (0,)):
        pvd = _read(path, 16 * sector + off, 2048)
        if pvd[1:6] != b"CD001":
            continue
        system_id = pvd[8:40].decode("ascii", "replace").strip()
        if system_id.startswith("PSP GAME"):
            return "psp"
        if system_id.startswith("PLAYSTATION"):
            # PS2 discs say BOOT2 in SYSTEM.CNF; most are DVDs, but some (and
            # cheat discs like Action Replay) are CDs in raw images too
            return "ps2" if b"BOOT2" in _system_cnf(path, sector, off) else "psx"
    if not raw and {"PSP_GAME", "UMD_DATA.BIN"} & set(_iso_root(path)):
        return "psp"
    if b"PC Engine CD-ROM SYSTEM" in _read(path, 0, 0x10000):
        return "pce"
    return None


# --- games for systems no emulator here runs (reported once, never added) ------

XBOX_MEDIA = b"MICROSOFT*XBOX*MEDIA"
# where the XDVDFS volume starts: extracted image, Xbox (XGD1), Xbox 360 XGD2, XGD3
XBOX_PARTITIONS = (0, 0x18300000, 0xFD90000, 0x2080000)


def foreign_disc(path: Path) -> str | None:
    """System name of a PlayStation 3 or Xbox / Xbox 360 disc image."""
    pvd = _iso9660_pvd(path)
    if pvd[1:6] == b"CD001" and (pvd[8:40].strip().startswith(b"PS3VOLUME")
                                 or {"PS3_GAME", "PS3_DISC.SFB"} & set(_iso_root(path))):
        return "PlayStation 3"
    if any(_read(path, off + 0x10000, len(XBOX_MEDIA)) == XBOX_MEDIA for off in XBOX_PARTITIONS):
        return "Xbox / Xbox 360"
    return None


def xbe_title(path: Path) -> str:
    """Title in the certificate of an Xbox executable (default.xbe)."""
    head = _read(path, 0, 0x120)
    if head[:4] != b"XBEH" or len(head) < 0x11C:
        return ""
    base, cert = struct.unpack_from("<I", head, 0x104)[0], struct.unpack_from("<I", head, 0x118)[0]
    if not base <= cert < base + 0x100000:
        return ""
    raw = _read(path, cert - base + 0x0C, 80)
    return raw.decode("utf-16-le", "replace").split("\0")[0].strip()


def sfo_title(path: Path) -> str:
    """TITLE of a PlayStation PARAM.SFO."""
    data = _read(path, 0, 64 * 1024)
    if data[:4] != b"\x00PSF" or len(data) < 20:
        return ""
    keys, values, count = struct.unpack_from("<III", data, 8)
    for i in range(min(count, 256)):
        if 20 + i * 16 + 16 > len(data):
            break
        k, _fmt, ln, _max, v = struct.unpack_from("<HHIII", data, 20 + i * 16)
        if data[keys + k:keys + k + 6] == b"TITLE\0":
            return data[values + v:values + v + ln].split(b"\0")[0].decode("utf-8", "replace").strip()
    return ""


def foreign_folders(files: list[Path]) -> dict[Path, tuple[str, str]]:
    """Extracted games of other systems: game folder -> (system, title).
    Every file inside belongs to that one game."""
    out: dict[Path, tuple[str, str]] = {}
    for p in files:
        name = p.name.lower()
        if name == "default.xbe":
            # repacks put a language menu ("XMenu") in default.xbe that starts
            # eng.xbe/rus.xbe...: the title most executables share is the game's
            titles = [t for t in (xbe_title(x) for x in sorted(p.parent.glob("*.[xX][bB][eE]"))) if t]
            d, system = p.parent, "Xbox"
            title = max(titles, key=lambda t: (titles.count(t), t == xbe_title(p))) if titles else ""
        elif name == "default.xex":
            d, system, title = p.parent, "Xbox 360", ""
        elif name == "param.sfo" and p.parent.name.upper() == "PS3_GAME":
            d, system, title = p.parent.parent, "PlayStation 3", sfo_title(p)
        else:
            continue
        # a folder name has no extension: clean_title would cut it at a dot
        out.setdefault(d, (system, title or clean_title(d.name + ".")))
    return out


# Archives of documents, photos, music or programs are not arcade ROM sets
NOT_ROM = {".pdf", ".doc", ".docx", ".odt", ".xls", ".xlsx", ".ppt", ".pptx", ".jpg", ".jpeg",
           ".png", ".gif", ".bmp", ".webp", ".mp3", ".mp4", ".mkv", ".avi", ".mov", ".flac", ".wav",
           ".html", ".htm", ".css", ".js", ".py", ".java", ".c", ".h", ".cpp", ".dll", ".exe", ".msi",
           ".apk", ".deb", ".rpm", ".jar", ".so", ".xml", ".json", ".csv", ".svg", ".ttf", ".otf"}


def looks_like_rom_set(inner_exts: list[str]) -> bool:
    """MAME/FBNeo sets are ROM chip dumps (.bin/.rom/.u12/.ic5/no extension)."""
    real = [e for e in inner_exts if e not in (".txt", ".nfo", ".dat")]
    return bool(real) and not any(e in NOT_ROM for e in real)


def exe_kind(path: Path) -> str | None:
    """psx, dos or windows (PE/NE executables) for a .exe."""
    head = _read(path, 0, 0x40)
    if head[:8] == b"PS-X EXE":
        return "psx"
    if head[:2] != b"MZ":
        return None
    if len(head) == 0x40:
        off = struct.unpack_from("<I", head, 0x3C)[0]
        if 0x40 <= off < 16 * 1024 * 1024 and _read(path, off, 2) in (b"PE", b"NE"):
            return "windows"
    return "dos"


def elf_kind(path: Path) -> str | None:
    """linux-arm / linux-x86 for a Linux program (not a shared library)."""
    head = _read(path, 0, 20)
    if head[:4] != b"\x7fELF" or len(head) < 20 or ".so" in path.name:
        return None
    little = head[5] == 1
    e_type, machine = struct.unpack_from("<HH" if little else ">HH", head, 16)
    if e_type not in (2, 3):                   # executable / position independent
        return None
    return {0xB7: "linux-arm", 0x3E: "linux-x86", 0x03: "linux-x86"}.get(machine)


def snes_header(path: Path) -> bool:
    """A Super Nintendo ROM: internal header with a consistent checksum."""
    try:
        size = path.stat().st_size
    except OSError:
        return False
    if not 128 * 1024 <= size <= 8 * 1024 * 1024 + 512:
        return False
    copier = 512 if size % 1024 == 512 else 0  # old copier header
    for base in (0x7FC0, 0xFFC0, 0x40FFC0):
        h = _read(path, copier + base, 0x20)
        if len(h) < 0x20:
            continue
        comp, chk = struct.unpack_from("<HH", h, 0x1C)
        title = h[:21]
        if comp ^ chk == 0xFFFF and (h[0x15] & 0xE0) == 0x20 and title.strip(b" \0") \
                and all(32 <= c < 127 or c == 0 for c in title):
            return True
    return False


# Re-releases of SNES games that ship a Windows emulator next to the ROM
# (e.g. Blizzard's Rock N' Roll Racing: ZSNES + ROCK.BIN, header blanked):
# the emulator's settings file marks the folder; the ROM is the big image.
SNES_BUNDLE_MARK = re.compile(r"^(zsnes|snes9x)[\w-]*\.(cfg|conf|ini)$", re.IGNORECASE)
ROM_IMAGE_EXTS = (".bin", ".rom", ".smc", ".sfc", ".swc", ".fig")


def snes_bundles(files: list[Path]) -> dict[Path, str]:
    """ROM -> title (the folder name) for SNES emulator bundles."""
    by_dir: dict[Path, list[Path]] = {}
    for f in files:
        by_dir.setdefault(f.parent, []).append(f)
    out: dict[Path, str] = {}
    for d, names in by_dir.items():
        if not any(SNES_BUNDLE_MARK.match(f.name) for f in names):
            continue
        sizes = {}
        for f in names:
            if f.suffix.lower() in ROM_IMAGE_EXTS:
                try:
                    sizes[f] = f.stat().st_size
                except OSError:
                    continue
        cands = [f for f, n in sizes.items() if 128 * 1024 <= n <= 8 * 1024 * 1024 + 512]
        if cands:
            out[max(cands, key=sizes.__getitem__)] = d.name
    return out


def sniff(path: Path, strict: bool = False) -> str | None:
    """Platform from file content, for the shared extensions. strict: only
    signatures, no size heuristics (whole-volume searches)."""
    ext = path.suffix.lower()
    if ext in (".iso", ".gcm"):
        h = _read(path, 0, 0x20)
        if len(h) == 0x20 and (struct.unpack_from(">I", h, 0x1C)[0] == 0xC2339F3D
                               or struct.unpack_from(">I", h, 0x18)[0] == 0x5D1C9EA3):
            return "gc"                       # GameCube / Wii magic
        return sniff_disc_track(path)
    if ext in (".rvz", ".wbfs", ".gcz", ".ciso"):
        return "gc"
    if ext == ".cso":
        return "psp"                           # compressed ISO: in practice PSP
    if ext == ".bin":
        if _read(path, 0x100, 4) in (b"SEGA", b" SEG"):
            return "megadrive"
        if snes_header(path):
            return "snes"
        size = path.stat().st_size if path.exists() else 0
        if not strict and 0 < size <= 32 * 1024 and size % 2048 == 0:
            return "atari2600"                # Atari carts have no header: size only
        return sniff_disc_track(path)
    if ext == ".pbp":
        data = _read(path, 0, 0x40)
        if data[:4] == b"\x00PBP":
            psar = struct.unpack_from("<I", data, 0x24)[0]
            return "psx" if _read(path, psar, 8) in (b"PSISOIMG", b"PSTITLEI") else "psp"
        return None
    if ext == ".exe":
        kind = exe_kind(path)
        return kind if kind in ("psx", "dos") else None
    if ext in (".cue", ".ccd", ".mds", ".m3u"):
        for track in set_members(path):
            if track.suffix.lower() in (".bin", ".img", ".iso"):
                pid = sniff_disc_track(track)
                if pid:
                    return pid
        return None
    if ext == ".gdi":
        return "dreamcast"
    if ext == ".zip":
        try:
            with zipfile.ZipFile(path) as z:
                inner = [Path(n).suffix.lower() for n in z.namelist() if not n.endswith("/")]
        except (zipfile.BadZipFile, OSError):
            return None
        owners = {o for e in inner for o in EXT_OWNERS.get(e, []) if len(EXT_OWNERS[e]) == 1}
        if len(inner) == 1 and len(owners) == 1:
            pid = owners.pop()                # a single zipped cartridge...
            return pid if pid in systems.ARCHIVE_PLATFORMS else None   # ...its core can open
        return "arcade" if looks_like_rom_set(inner) else None         # MAME/FBNeo set
    return None


# --- game sets ----------------------------------------------------------------

def _listed(head: Path) -> list[tuple[str, int]]:
    """(file name, sector size; 0 = not a disc track) a .cue/.gdi/.ccd/.m3u/.mds lists."""
    ext = head.suffix.lower()
    try:
        text = head.read_text(errors="replace") if head.stat().st_size < 1024 * 1024 else ""
    except OSError:
        return []
    if ext == ".cue":
        out: list[tuple[str, int]] = []
        for block in re.split(r'^\s*FILE\s+', text, flags=re.MULTILINE | re.IGNORECASE)[1:]:
            m = re.match(r'"?(.+?)"?\s+\w+\s*$', block.splitlines()[0])
            if not m:
                continue
            mode = re.search(r'TRACK\s+\d+\s+(\S+)', block, re.IGNORECASE)
            sector = 2352
            if mode and "/" in mode.group(1):
                sector = int(mode.group(1).split("/")[1]) if mode.group(1).split("/")[1].isdigit() else 2352
            out.append((m.group(1), sector))
        return out
    if ext == ".gdi":
        rows = [ln.split() for ln in text.splitlines()[1:]]
        return [(r[4].strip('"'), int(r[3]) if r[3].isdigit() else 0) for r in rows if len(r) >= 5]
    if ext == ".m3u":
        return [(ln.strip(), 0) for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    # .ccd/.mds: same stem, image + subchannel (whichever exist)
    return [(head.with_suffix(x).name, 0) for x in (".img", ".sub", ".mdf", ".bin")
            if head.with_suffix(x).is_file()]


def set_members(head: Path) -> list[Path]:
    """Files a .cue/.gdi/.ccd/.m3u/.mds needs (that exist), head excluded."""
    found: list[Path] = []
    for n, _ in _listed(head):
        p = head.parent / n
        if p.is_file():
            found.append(p)
            if p.suffix.lower() == ".cue":    # m3u -> cue -> bin
                found.extend(set_members(p))
    return found


def missing_members(head: Path) -> list[str]:
    out = []
    for n, _ in _listed(head):
        p = head.parent / n
        if not p.is_file():
            out.append(n)
        elif p.suffix.lower() == ".cue":
            out.extend(missing_members(p))
    return out


# --- planning -------------------------------------------------------------------

@dataclass
class Item:
    source: Path
    platform: str | None
    how: str        # folder | content | extension | bios | bundle | mame | mame-support | unsupported
    members: list[Path] = field(default_factory=list)
    dest: Path | None = None
    bios_name: str = ""
    title: str = ""                            # real title (MAME sets, bundles, problems)
    note: str = ""                             # why it is not playable / what it needs (reasons.py)
    cue: str = ""                              # a lone raw disc track: the .cue to write next to it

    @property
    def is_game(self) -> bool:
        return self.how not in ("mame-support", "unsupported")


def classify_mame(p: Path, ext: str) -> Item | None:
    """Arcade sets are identified by MAME itself (its set name = file name)."""
    if ext not in systems.ARCHIVE_EXTENSIONS:
        return None
    pid = sniff(p, strict=True) if ext == ".zip" else None
    if pid and pid != "arcade":
        return None                           # a zipped console cartridge
    ms = mamedb.lookup(p.stem)
    if ms is None:
        return None
    if ext == ".zip":
        try:
            with zipfile.ZipFile(p) as z:
                z.infolist()
        except (zipfile.BadZipFile, OSError):
            # e.g. a copy interrupted before the end (no central directory)
            return Item(p, "arcade", "unsupported", title=ms.title or ms.name, note="corrupt")
        if pid is None:
            # a readable archive of photos or documents that only shares a
            # set's name (pacman.zip): ROM chip dumps are what make a set
            return None
    if ms.support:
        return Item(p, "arcade", "mame-support", title=ms.name)
    if ms.playable:
        return Item(p, "arcade", "mame", title=ms.title,
                    note=ms.parent)            # parent set, checked after planning
    return Item(p, "arcade", "unsupported", title=ms.title, note=ms.why_not())


def platform_from_folders(path: Path, root: Path) -> str | None:
    rel = path.relative_to(root).parts[:-1]
    for part in reversed(rel):                # nearest folder wins
        pid = FOLDER_TO_PLATFORM.get(_norm(part))
        if pid:
            return pid
    return None


def md5(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _title(p: Path) -> str:
    return clean_title(p.name)


def damage(it: Item) -> str:
    """Reason code when the game's files are broken (reasons.DAMAGED), or ''."""
    head = it.source
    if head.suffix.lower() in SET_HEADS:
        missing = missing_members(head)
        if missing:
            return "missing-files:" + ", ".join(missing[:3]) + (" …" if len(missing) > 3 else "")
    sectors = {n: sec for n, sec in _listed(head)} if head.suffix.lower() in (".cue", ".gdi") else {}
    for f in game_files(it):
        try:
            size = f.stat().st_size
        except OSError:
            return "unreadable"
        if size == 0:
            return "empty"
        sector = sectors.get(f.name) or (2048 if f.suffix.lower() == ".iso" else 0)
        if sector and size % sector:
            return "truncated"
        if f.suffix.lower() == ".iso" and iso_declared_size(f) > size:
            return "truncated"                 # whole sectors, but the copy stopped early
        try:                                   # bad sectors show up as read errors
            with f.open("rb") as fh:
                fh.seek(max(0, size - 4096))
                fh.read(4096)
        except OSError:
            return "unreadable"
    if head.suffix.lower() == ".zip" and it.platform != "arcade":
        try:
            with zipfile.ZipFile(head) as z:
                if head.stat().st_size <= MAX_SNIFF and z.testzip() is not None:
                    return "corrupt"
        except (zipfile.BadZipFile, OSError, EOFError):
            return "corrupt"
    return ""


def _lone_track_cue(p: Path, pid: str) -> str:
    """A .cue for a disc image found without one (PlayStation .bin, ...)."""
    raw = _read(p, 0, 12) == b"\x00" + b"\xff" * 10 + b"\x00"
    if not raw or pid not in ("psx", "segacd", "saturn"):
        return ""
    mode = "MODE2/2352" if pid == "psx" else "MODE1/2352"
    return f'{GENERATED_CUE}\nFILE "{p.name}" BINARY\n  TRACK 01 {mode}\n    INDEX 01 00:00:00\n'


GENERATED_CUE = "REM written by bigforlinx-import-games for a disc image found without its .cue"
PROGRAM_RANK = {"linux-arm": 3, "linux-x86": 2, "windows": 1}


def _same_dev(path: Path, dev: int) -> bool:
    try:
        return path.lstat().st_dev == dev
    except OSError:
        return False


def plan(sources: list[Path], dest: Path, strict: bool = False) -> tuple[list[Item], list[Path]]:
    files: list[tuple[Path, Path]] = []
    for root in sources:
        root = root.resolve()
        if root.is_file():
            files.append((root, root.parent))
            continue
        try:
            root_dev = root.stat().st_dev
        except OSError:
            continue
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            # never into another filesystem mounted inside this one (a second
            # drive, a bind mount): it is not part of what the user chose
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and not d.startswith("$")
                           and d.lower() not in SKIP_DIRS
                           and _same_dev(Path(dirpath, d), root_dev)
                           and Path(dirpath, d).resolve() != dest.resolve()]
            files += [(Path(dirpath, f), root) for f in filenames
                      if not f.startswith(".") and f.lower() not in SKIP_NAMES]
    files.sort()
    claimed: set[Path] = set()
    for p, _ in files:                         # members of sets are not games
        if p.suffix.lower() in SET_HEADS:
            claimed.update(m.resolve() for m in set_members(p))
    bundles = snes_bundles([p for p, _ in files])
    bundle_dirs = {r.parent for r in bundles}
    items: list[Item] = []
    programs: dict[str, Item] = {}             # one report per program folder
    unknown: list[Path] = []
    foreign = foreign_folders([p for p, _ in files])
    for d, (system, title) in foreign.items():
        items.append(Item(d, None, "unsupported", title=title, note=f"system:{system}"))
    reported: set[tuple[str, str]] = set()     # one line per game (base + update + DLC)
    for p, root in files:
        if p.resolve() in claimed or (foreign and any(d in p.parents for d in foreign)):
            continue
        ext = p.suffix.lower()
        if p in bundles:
            items.append(Item(p, "snes", "bundle", title=bundles[p]))
            continue
        if p.parent in bundle_dirs and ext in (".exe", ".dll"):
            continue                          # the emulator shipped with the ROM
        try:
            size = p.stat().st_size
        except OSError:
            items.append(Item(p, None, "unsupported", title=p.name, note="unreadable"))
            continue
        folder = platform_from_folders(p, root)
        other = OTHER_SYSTEMS.get(ext) or (foreign_disc(p) if ext == ".iso" else None)
        if other:
            key = (_title(p), other)
            if key not in reported:
                reported.add(key)
                items.append(Item(p, None, "unsupported", title=key[0], note=f"system:{other}"))
            continue
        if ext in NOT_GAMES and not (folder and ext in PLATFORMS[folder].extensions) \
                and not (ext == ".md" and _read(p, 0x100, 4) in (b"SEGA", b" SEG")):
            continue                           # .md: a Mega Drive ROM, or a Markdown note
        if ext in (".bin", ".rom") and size <= 4 * 1024 * 1024:
            digest = md5(p)
            if digest in BIOS_MD5:
                name, pid = BIOS_MD5[digest]
                items.append(Item(p, pid, "bios", bios_name=name))
                continue
        program = exe_kind(p) if ext == ".exe" else elf_kind(p) if not ext or ext in (".x86_64", ".x86", ".arm64", ".aarch64") else None
        if program in PROGRAM_RANK:
            rel = p.relative_to(root).parts
            title = rel[0] if len(rel) > 1 else p.stem
            old = programs.get(title)
            if old is None or PROGRAM_RANK[program] > PROGRAM_RANK[old.note]:
                programs[title] = Item(p, None, "unsupported", title=title, note=program)
            continue
        mame = classify_mame(p, ext)
        if mame:
            items.append(mame)
            continue
        native_archive = folder is not None and folder != "arcade" and ext in PLATFORMS[folder].extensions
        if ext in systems.ARCHIVE_EXTENSIONS and not native_archive:
            # a zipped console cartridge goes on; an arcade-looking archive MAME
            # does not know would not run anywhere here
            console = sniff(p, True) if ext == ".zip" else (folder if folder != "arcade" else None)
            if folder and folder != "arcade" and folder not in systems.ARCHIVE_PLATFORMS \
                    and console in (None, "arcade", folder):
                # a compressed disc game (Dreamcast .7z with cue/bin...): its
                # emulator needs the tracks unpacked, never an arcade set
                key = (_title(p), f"packed:{folder}")
                if key not in reported:              # one line for all its discs
                    reported.add(key)
                    items.append(Item(p, folder, "unsupported", title=key[0], note=key[1]))
                continue
            if console in (None, "arcade"):
                if folder == "arcade":                # in the MAME folder, but not a set MAME knows
                    items.append(Item(p, "arcade", "unsupported", title=p.name, note="unknown-set"))
                else:
                    unknown.append(p)
                continue
        owners = EXT_OWNERS.get(ext, [])
        if not owners:
            if ext in COMPANIONS:
                continue
            if folder and ext:
                # inside a console's folder: tell what it is not
                items.append(Item(p, folder, "unsupported", title=p.name, note=f"wrong-format:{folder}:{ext}"))
            else:
                unknown.append(p)
            continue
        pid, how = folder, "folder"
        if pid and not systems.accepts(PLATFORMS[pid], ext):
            pid = None                        # e.g. a .iso inside "SNES": sniff it
        if not pid:
            pid, how = sniff(p, strict), "content"
        # an extension alone never decides for archives whose content was
        # inspected (.zip), nor on a whole drive for extensions that ordinary
        # files share (.vb, .crt, .bat, .conf...) or uninspectable .7z
        if not pid and len(owners) == 1 and ext != ".zip" \
                and not (strict and (ext in systems.WEAK_EXTENSIONS or ext == ".7z")):
            pid, how = owners[0], "extension"
        if not pid:
            if folder and (ext not in COMPANIONS or ext == ".iso"):
                items.append(Item(p, folder, "unsupported", title=p.name, note=f"wrong-format:{folder}:{ext}"))
            else:
                unknown.append(p)
            continue
        it = Item(p, pid, how, set_members(p) if ext in SET_HEADS else [])
        if not systems.accepts(PLATFORMS[pid], ext) and pid != "snes":
            it.cue = _lone_track_cue(p, pid)
            if not it.cue:                     # a format this system's emulators do not open
                if ext not in COMPANIONS:
                    items.append(Item(p, pid, "unsupported", title=p.name, note=f"wrong-format:{pid}:{ext}"))
                continue
        problem = damage(it)
        if problem:
            it.how, it.note, it.title = "unsupported", problem, _title(p)
        items.append(it)
    if strict:
        items = _one_dos_game_per_folder(items, set(programs), sources)
    items.extend(programs.values())
    for it in items:
        if it.how == "bios":
            it.dest = dest / "bios" / it.bios_name
        elif it.how != "unsupported":
            plat = PLATFORMS[it.platform]
            name = it.source.name
            if it.how == "bundle":
                name = re.sub(r'[\\/:*?"<>|]', "_", it.title).strip() + plat.extensions[0]
            elif it.cue:
                name = it.source.stem + ".cue"
            elif not systems.accepts(plat, it.source.suffix.lower()):
                name = it.source.stem + plat.extensions[0]      # SNES ROM as .bin -> .sfc
            it.dest = dest / plat.folders[0] / name
    # a clone set (e.g. robocopu) needs its parent set (robocop) next to it
    names = {i.source.stem.lower() for i in items}
    for it in items:
        if it.how == "mame":
            parent, it.note = it.note, ""
            if parent and parent not in names and not any(
                    (dest / PLATFORMS["arcade"].folders[0] / f"{parent}{e}").exists() for e in (".zip", ".7z")):
                it.note = f"needs-parent:{parent}"
    return items, unknown


DOS_HELPERS = re.compile(r"^(install|setup|config|diagnose|uninst\w*|mixerset|sbconfig|dosshell|setsound|_\w+)$",
                         re.IGNORECASE)


def _one_dos_game_per_folder(items: list[Item], program_dirs: set[str], sources: list[Path]) -> list[Item]:
    """A whole-drive search finds every MS-DOS executable: a game's installer,
    its sound setup, a driver disk. One folder is one game - keep its main
    program; and inside a Windows/Linux program's folder they are that
    program's helpers, not games."""
    roots = [r.resolve() for r in sources]

    def top(p: Path) -> str:
        for r in roots:
            if r in p.parents:
                rel = p.relative_to(r).parts
                return rel[0] if len(rel) > 1 else ""
        return ""
    best: dict[str, Item] = {}
    out = []
    for it in items:
        if it.platform != "dos" or it.how != "content" or not top(it.source):
            out.append(it)
            continue
        folder = top(it.source)
        if folder in program_dirs:
            continue                           # part of a Windows/Linux program
        old = best.get(folder)
        rank = (bool(DOS_HELPERS.match(it.source.stem)), len(it.source.parts), it.source.name.lower())
        if old is None or rank < (bool(DOS_HELPERS.match(old.source.stem)), len(old.source.parts),
                                  old.source.name.lower()):
            best[folder] = it
    return out + list(best.values())


# --- applying ---------------------------------------------------------------------

def game_files(it: Item) -> list[Path]:
    return list(dict.fromkeys([it.source, *it.members]))


def game_size(it: Item) -> int:
    total = 0
    for f in game_files(it):
        try:
            total += f.stat().st_size
        except OSError:
            pass
    return total


class Progress:
    """Copy progress as 'PROGRESS <done> <total>' lines on stderr (for the UI)."""

    def __init__(self, total: int, enabled: bool) -> None:
        self.total, self.done, self.enabled, self._last = total, 0, enabled, -1

    def add(self, n: int) -> None:
        self.done += n
        step = self.done * 200 // max(1, self.total)          # every 0.5 %
        if self.enabled and step != self._last:
            self._last = step
            print(f"PROGRESS {self.done} {self.total}", file=sys.stderr, flush=True)


def _copy(src: Path, dst: Path, progress: Progress | None) -> None:
    """Copy into a hidden .part file and rename it at the end: a device pulled
    out mid-copy never leaves a half game in the library."""
    tmp = dst.with_name(f".{dst.name}.part")
    try:
        with src.open("rb") as fi, tmp.open("wb") as fo:
            while chunk := fi.read(4 * 1024 * 1024):
                fo.write(chunk)
                if progress:
                    progress.add(len(chunk))
            fo.flush()
            os.fsync(fo.fileno())
        shutil.copystat(src, tmp)
        os.replace(tmp, dst)                  # also replaces a link to the same game
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _place(src: Path, dst: Path, mode: str, progress: Progress | None = None) -> str:
    if dst.is_symlink() and not dst.exists():
        # a library link whose game moved (folders reorganised on the device):
        # it is not a name in use, it is this game's old place
        dst.unlink()
    if dst.exists() or dst.is_symlink():
        if dst.is_symlink() and dst.resolve() == src.resolve():
            if mode != "copy":
                return "already"
            _copy(src, dst, progress)          # it was linked before: now a real copy
            return "done"
        return "exists"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if mode == "link":
        dst.symlink_to(src.resolve())
    elif mode == "copy":
        _copy(src, dst, progress)
    else:
        os.rename(src, dst)                   # same filesystem only: never copy+delete
    return "done"


def apply(items: list[Item], mode: str, show_progress: bool = False) -> dict[str, int]:
    stats = {"done": 0, "already": 0, "exists": 0, "error": 0}
    todo = [it for it in items if it.how != "unsupported"]
    progress = Progress(sum(game_size(it) for it in todo), show_progress) if mode == "copy" else None
    for it in todo:
        assert it.dest is not None
        try:
            if it.members or it.cue:
                # a multi-file game (cue+bin, gdi+tracks, m3u+discs) gets a
                # folder of its own with exactly its files: the .cue finds its
                # .bin by name, and games sharing a source folder stay apart
                folder = it.dest.parent / it.source.stem
                for m in game_files(it):
                    stats[_place(m, folder / m.name, mode, progress)] += 1
                if it.cue:
                    cue = folder / it.dest.name
                    if not cue.exists():
                        cue.write_text(it.cue)
            else:
                stats[_place(it.source, it.dest, mode, progress)] += 1
        except OSError as e:
            print(f"  ! {it.source}: {e}", file=sys.stderr)
            stats["error"] += 1
    return stats


def _generated_cue_orphaned(p: Path) -> bool:
    try:
        text = p.read_text(errors="replace") if p.stat().st_size < 4096 else ""
    except OSError:
        return False
    if not text.startswith(GENERATED_CUE):
        return False
    return not all((p.parent / n).exists() for n, _ in _listed(p))


def clean_library(games: Path, drop) -> int:
    """Delete the library links for which drop(link, target) is true, the
    .cue files this tool wrote for discs that are gone, and the game folders
    left empty. Real files (copies) are never touched. Returns links removed."""
    removed = 0
    if not games.is_dir():
        return 0
    for dirpath, dirnames, filenames in os.walk(games, topdown=False):
        for name in filenames + dirnames:
            p = Path(dirpath, name)
            if p.is_symlink() and drop(p, os.readlink(p)):
                p.unlink()
                removed += 1
        for name in filenames:
            p = Path(dirpath, name)
            if name.lower().endswith(".cue") and not p.is_symlink() and _generated_cue_orphaned(p):
                p.unlink()
        d = Path(dirpath)
        if d.parent != games and d != games:   # a multi-file game's own folder
            try:
                d.rmdir()
            except OSError:
                pass
    return removed


def sync_links(games: Path, volume: Path, keep: set[str]) -> int:
    """Links into this volume that the new import did not place (a game
    moved, deleted or now identified differently) leave the library."""
    prefix = str(volume.resolve()) + "/"
    return clean_library(games, lambda _p, t: t.startswith(prefix) and t not in keep)


def trash(path: Path, top: Path) -> Path:
    """Move into the device's own trash (FreeDesktop spec: TOP/.Trash-UID):
    restorable on any computer; nothing is deleted."""
    import time
    from urllib.parse import quote
    tdir = top / f".Trash-{os.getuid()}"
    (tdir / "files").mkdir(parents=True, exist_ok=True, mode=0o700)
    (tdir / "info").mkdir(parents=True, exist_ok=True, mode=0o700)
    name, n = path.name, 1
    while (tdir / "files" / name).exists() or (tdir / "info" / f"{name}.trashinfo").exists():
        n += 1
        name = f"{path.stem}.{n}{path.suffix}"
    rel = path.resolve().relative_to(top.resolve())
    with (tdir / "info" / f"{name}.trashinfo").open("x") as fh:
        fh.write(f"[Trash Info]\nPath={quote(str(rel))}\nDeletionDate={time.strftime('%Y-%m-%dT%H:%M:%S')}\n")
    os.rename(path, tdir / "files" / name)
    return tdir / "files" / name


def trash_damaged(items: list[Item], top: Path) -> tuple[int, list[str]]:
    moved, errors = 0, []
    for it in items:
        if it.how != "unsupported" or not reasons.is_damaged(it.note):
            continue
        for f in [f for f in game_files(it) if f.exists()]:
            try:
                trash(f, top)
                moved += 1
            except (OSError, ValueError) as e:
                errors.append(f"{f.name}: {e}")
    return moved, errors


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bigforlinx-import-games",
                                 description="File games from SD cards, USB drives or folders into the Big ForlinxOS library.")
    ap.add_argument("sources", nargs="+", type=Path, help="folders or files to search")
    ap.add_argument("--dest", type=Path, default=GAMES_DIR, help=f"library (default {GAMES_DIR})")
    ap.add_argument("--mode", choices=("link", "copy", "move"), default="link",
                    help="link (default, nothing copied), copy or move")
    ap.add_argument("--dry-run", action="store_true", help="only show what would be done")
    ap.add_argument("--progress", action="store_true",
                    help="report copy progress as 'PROGRESS done total' lines on stderr")
    ap.add_argument("--strict", action="store_true",
                    help="signatures only, no size heuristics (searching a whole drive)")
    ap.add_argument("--volume", type=Path,
                    help="the storage device the sources are on (its mount point): library links into it "
                         "that this import does not place are removed, and --trash-damaged uses its trash")
    ap.add_argument("--trash-damaged", action="store_true",
                    help="move damaged games (incomplete copies, missing tracks, unreadable files) to the "
                         "device's trash (VOLUME/.Trash-UID, restorable) instead of importing; needs --volume")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    a = ap.parse_args(argv)
    for s in a.sources:
        if not s.exists():
            ap.error(f"not found: {s}")
    if a.volume is not None:
        a.volume = a.volume.resolve()
        if not a.volume.is_dir() or any(a.volume not in [x.resolve(), *x.resolve().parents] for x in a.sources):
            ap.error("--volume must be a folder that contains every source")
    elif a.trash_damaged:
        ap.error("--trash-damaged needs --volume")
    items, unknown = plan(a.sources, a.dest, a.strict)
    games = [i for i in items if i.is_game]
    support = [i for i in items if i.how == "mame-support"]
    unsupported = [i for i in items if i.how == "unsupported"]
    if a.trash_damaged:
        moved, errors = trash_damaged(items, a.volume)
        if a.json:
            print(json.dumps({"trashed": moved, "errors": errors}, ensure_ascii=False))
        else:
            print(f"{moved} arquivo(s) movidos para a lixeira do dispositivo ({a.volume}/.Trash-{os.getuid()}).")
            for e in errors:
                print(f"   ! {e}")
        return 0 if not errors else 2
    if a.json:
        print(json.dumps({
            "games": [{"source": str(i.source), "platform": i.platform, "how": i.how, "dest": str(i.dest),
                       "title": i.title, "note": i.note, "size": game_size(i)} for i in games],
            "bytes": sum(game_size(i) for i in [*games, *support]),
            "support": [str(i.source) for i in support],
            "unsupported": [{"source": str(i.source), "title": i.title, "reason": i.note, "platform": i.platform,
                             "damaged": reasons.is_damaged(i.note)} for i in unsupported],
            "unknown": [str(u) for u in unknown], "mame": mamedb.version()}, ensure_ascii=False, indent=1))
    else:
        tags = {"folder": "pasta", "content": "conteúdo", "extension": "extensão", "bios": "BIOS",
                "bundle": "pacote com emulador", "mame": f"MAME {mamedb.version()}"}
        for pid in sorted({i.platform for i in games}, key=lambda k: PLATFORMS[k].name):
            group = [i for i in games if i.platform == pid]
            print(f"{PLATFORMS[pid].name} ({len(group)})")
            for it in group:
                extra = f" - {it.title}" if it.title else ""
                need = f"  (precisa também de {it.note.split(':')[1]}.zip)" if it.note.startswith("needs-parent:") else ""
                print(f"   {it.source.name}{extra}  [{tags[it.how]}]{need}")
        if support:
            print(f"Arquivos de BIOS/dispositivo do MAME ({len(support)}): " + ", ".join(i.source.name for i in support))
        if unsupported:
            print(f"Encontrados, mas não podem ser jogados aqui ({len(unsupported)}):")
            names = {p.id: p.name for p in systems.PLATFORMS}
            for it in unsupported:
                flag = "  [arquivo danificado]" if reasons.is_damaged(it.note) else ""
                print(f"   {it.source} - {it.title}: {reasons.reason_text(it.note, names)}{flag}")
        if unknown:
            print(f"Não identificados ({len(unknown)}):")
            for u in unknown:
                print(f"   {u}")
    if a.dry_run:
        return 0
    if not games:
        if a.volume is not None:              # nothing left on it: its old links go too
            sync_links(a.dest, a.volume, set())
        print("Nenhum jogo encontrado.")
        return 1
    stats = apply(items, a.mode, a.progress)
    if a.volume is not None:
        keep = {str(f.resolve()) for it in items if it.how != "unsupported" for f in game_files(it)}
        stats["unlinked"] = sync_links(a.dest, a.volume, keep)
    if not a.json:
        print(f"\n{stats['done']} {'ligados' if a.mode == 'link' else 'copiados' if a.mode == 'copy' else 'movidos'}, "
              f"{stats['already']} já estavam na biblioteca, {stats['exists']} com nome já usado (mantidos), "
              f"{stats['error']} erros. Biblioteca: {a.dest}")
    return 0 if stats["error"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
