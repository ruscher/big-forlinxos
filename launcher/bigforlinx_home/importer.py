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

from . import mamedb, systems
from .library import GAMES_DIR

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
}


def _norm(name: str) -> str:
    return re.sub(r"[\s_.\-]+", " ", name.lower()).strip()


FOLDER_TO_PLATFORM: dict[str, str] = {}
for _p in systems.PLATFORMS:
    for _f in (*_p.folders, _p.name, *ALIASES.get(_p.id, [])):
        FOLDER_TO_PLATFORM.setdefault(_norm(_f), _p.id)

EXT_OWNERS: dict[str, list[str]] = {}
for _p in systems.PLATFORMS:
    for _e in _p.extensions:
        EXT_OWNERS.setdefault(_e, []).append(_p.id)

BIOS_MD5 = {md5: (name, pid) for p in systems.PLATFORMS for name, md5 in p.bios for pid in [p.id]}

# files that belong to a game set but are never a game on their own
COMPANIONS = {".bin", ".img", ".sub", ".raw", ".wav", ".iso", ".ecm", ".ape", ".flac", ".mp3", ".ogg"}
SET_HEADS = {".cue", ".gdi", ".ccd", ".m3u", ".mds"}
SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}
# Windows/Linux system folders found on drives (lower case)
SKIP_DIRS = {"system volume information", "lost+found", "found.000", "recycler", "windows",
             "program files", "program files (x86)", "programdata", "$recycle.bin"}
MAX_SNIFF = 64 * 1024 * 1024    # never read more than this from one file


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


def _iso_root(path: Path) -> dict[str, tuple[int, int]]:
    """Root directory of a cooked (2048-byte sector) ISO9660 image:
    upper-case name -> (extent LBA, size)."""
    pvd = _iso9660_pvd(path)
    if pvd[1:6] != b"CD001":
        return {}
    lba, size = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
    data = _read(path, lba * 2048, min(size, 64 * 1024))
    entries, i = {}, 0
    while i < len(data):
        ln = data[i]
        if ln == 0:                            # records never cross a sector
            i = (i // 2048 + 1) * 2048
            continue
        nl = data[i + 32]
        name = data[i + 33:i + 33 + nl].decode("ascii", "replace").split(";")[0].upper()
        entries[name] = (struct.unpack_from("<I", data, i + 2)[0], struct.unpack_from("<I", data, i + 10)[0])
        i += ln
    return entries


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
            if raw:
                return "psx"                   # PS2 games are DVDs (cooked images)
            cnf = _iso_root(path).get("SYSTEM.CNF")
            boot = _read(path, cnf[0] * 2048, min(cnf[1], 4096)) if cnf else b""
            return "ps2" if b"BOOT2" in boot else "psx"
    if not raw and {"PSP_GAME", "UMD_DATA.BIN"} & set(_iso_root(path)):
        return "psp"
    if b"PC Engine CD-ROM SYSTEM" in _read(path, 0, 0x10000):
        return "pce"
    return None


# Archives of documents, photos, music or programs are not arcade ROM sets
NOT_ROM = {".pdf", ".doc", ".docx", ".odt", ".xls", ".xlsx", ".ppt", ".pptx", ".jpg", ".jpeg",
           ".png", ".gif", ".bmp", ".webp", ".mp3", ".mp4", ".mkv", ".avi", ".mov", ".flac", ".wav",
           ".html", ".htm", ".css", ".js", ".py", ".java", ".c", ".h", ".cpp", ".dll", ".exe", ".msi",
           ".apk", ".deb", ".rpm", ".jar", ".so", ".xml", ".json", ".csv", ".svg", ".ttf", ".otf"}


def looks_like_rom_set(inner_exts: list[str]) -> bool:
    """MAME/FBNeo sets are ROM chip dumps (.bin/.rom/.u12/.ic5/no extension)."""
    real = [e for e in inner_exts if e not in (".txt", ".nfo", ".dat")]
    return bool(real) and not any(e in NOT_ROM for e in real)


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
        head = _read(path, 0, 8)
        return "psx" if head == b"PS-X EXE" else ("dos" if head[:2] == b"MZ" else None)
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

def set_members(head: Path) -> list[Path]:
    """Files a .cue/.gdi/.ccd/.m3u/.mds needs (that exist), head excluded."""
    ext = head.suffix.lower()
    found: list[Path] = []
    try:
        text = head.read_text(errors="replace") if head.stat().st_size < 1024 * 1024 else ""
    except OSError:
        return found
    if ext == ".cue":
        names = re.findall(r'^\s*FILE\s+"?(.+?)"?\s+\w+\s*$', text, re.MULTILINE | re.IGNORECASE)
    elif ext == ".gdi":
        names = [ln.split()[4].strip('"') for ln in text.splitlines()[1:] if len(ln.split()) >= 5]
    elif ext == ".m3u":
        names = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")]
    else:  # .ccd/.mds: same stem, image + subchannel
        names = [head.with_suffix(s).name for s in (".img", ".sub", ".mdf", ".bin")]
    for n in names:
        p = head.parent / n
        if p.is_file():
            found.append(p)
            if p.suffix.lower() == ".cue":    # m3u -> cue -> bin
                found.extend(set_members(p))
    return found


# --- planning -------------------------------------------------------------------

@dataclass
class Item:
    source: Path
    platform: str | None
    how: str        # folder | content | extension | bios | mame | mame-support | unsupported
    members: list[Path] = field(default_factory=list)
    dest: Path | None = None
    bios_name: str = ""
    title: str = ""                            # real title (MAME sets)
    note: str = ""                             # why it is not playable / what it needs

    @property
    def is_game(self) -> bool:
        return self.how not in ("mame-support", "unsupported")


def classify_mame(p: Path, ext: str) -> Item | None:
    """Arcade sets are identified by MAME itself (its set name = file name)."""
    if ext not in systems.ARCHIVE_EXTENSIONS:
        return None
    if ext == ".zip":
        pid = sniff(p, strict=True)
        if pid and pid != "arcade":
            return None                       # a zipped console cartridge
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


def plan(sources: list[Path], dest: Path, strict: bool = False) -> tuple[list[Item], list[Path]]:
    files: list[tuple[Path, Path]] = []
    for root in sources:
        root = root.resolve()
        if root.is_file():
            files.append((root, root.parent))
            continue
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = [d for d in dirnames if not d.startswith(".") and not d.startswith("$")
                           and d.lower() not in SKIP_DIRS
                           and Path(dirpath, d).resolve() != dest.resolve()]
            files += [(Path(dirpath, f), root) for f in filenames
                      if not f.startswith(".") and f.lower() not in SKIP_NAMES]
    files.sort()
    claimed: set[Path] = set()
    for p, _ in files:                         # members of sets are not games
        if p.suffix.lower() in SET_HEADS:
            claimed.update(m.resolve() for m in set_members(p))
    items: list[Item] = []
    unknown: list[Path] = []
    for p, root in files:
        if p.resolve() in claimed:
            continue
        ext = p.suffix.lower()
        if ext in (".bin", ".rom") and p.stat().st_size <= 4 * 1024 * 1024:
            digest = md5(p)
            if digest in BIOS_MD5:
                name, pid = BIOS_MD5[digest]
                items.append(Item(p, pid, "bios", bios_name=name))
                continue
        mame = classify_mame(p, ext)
        if mame:
            items.append(mame)
            continue
        if ext in systems.ARCHIVE_EXTENSIONS:
            # a zipped console cartridge goes on; an arcade-looking archive MAME
            # does not know would not run anywhere here
            folder = platform_from_folders(p, root)
            console = sniff(p, True) if ext == ".zip" else (folder if folder != "arcade" else None)
            if console in (None, "arcade"):
                unknown.append(p)
                continue
        owners = EXT_OWNERS.get(ext, [])
        if not owners:
            if ext not in COMPANIONS:
                unknown.append(p)
            continue
        pid, how = platform_from_folders(p, root), "folder"
        if pid and not systems.accepts(PLATFORMS[pid], ext):
            pid = None                        # e.g. a .iso inside "SNES": sniff it
        if not pid:
            pid, how = sniff(p, strict), "content"
        # an extension alone never decides for archives whose content was
        # inspected (.zip) or that cannot be inspected on a whole drive (.7z)
        if not pid and len(owners) == 1 and ext != ".zip" and not (strict and ext == ".7z"):
            pid, how = owners[0], "extension"
        if pid:
            members = set_members(p) if ext in SET_HEADS else []
            items.append(Item(p, pid, how, members))
        else:
            unknown.append(p)
    for it in items:
        if it.how == "bios":
            it.dest = dest / "bios" / it.bios_name
        elif it.how != "unsupported":
            it.dest = dest / PLATFORMS[it.platform].folders[0] / it.source.name
    # a clone set (e.g. robocopu) needs its parent set (robocop) next to it
    names = {i.source.stem.lower() for i in items}
    for it in items:
        if it.how == "mame":
            parent, it.note = it.note, ""
            if parent and parent not in names and not any(
                    (dest / PLATFORMS["arcade"].folders[0] / f"{parent}{e}").exists() for e in (".zip", ".7z")):
                it.note = f"needs-parent:{parent}"
    return items, unknown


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
        os.replace(tmp, dst)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def _place(src: Path, dst: Path, mode: str, progress: Progress | None = None) -> str:
    if dst.exists() or dst.is_symlink():
        if dst.is_symlink() and dst.resolve() == src.resolve():
            return "already"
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
            if it.members:
                # a multi-file game (cue+bin, gdi+tracks, m3u+discs) gets a
                # folder of its own with exactly its files: the .cue finds its
                # .bin by name, and games sharing a source folder stay apart
                folder = it.dest.parent / it.source.stem
                for m in game_files(it):
                    stats[_place(m, folder / m.name, mode, progress)] += 1
            else:
                stats[_place(it.source, it.dest, mode, progress)] += 1
        except OSError as e:
            print(f"  ! {it.source}: {e}", file=sys.stderr)
            stats["error"] += 1
    return stats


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
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    a = ap.parse_args(argv)
    for s in a.sources:
        if not s.exists():
            ap.error(f"not found: {s}")
    items, unknown = plan(a.sources, a.dest, a.strict)
    by_plat: dict[str, list[Item]] = {}
    for it in items:
        by_plat.setdefault(it.platform or "?", []).append(it)
    games = [i for i in items if i.is_game]
    support = [i for i in items if i.how == "mame-support"]
    unsupported = [i for i in items if i.how == "unsupported"]
    if a.json:
        print(json.dumps({
            "games": [{"source": str(i.source), "platform": i.platform, "how": i.how, "dest": str(i.dest),
                       "title": i.title, "note": i.note, "size": game_size(i)} for i in games],
            "bytes": sum(game_size(i) for i in [*games, *support]),
            "support": [str(i.source) for i in support],
            "unsupported": [{"source": str(i.source), "title": i.title, "reason": i.note} for i in unsupported],
            "unknown": [str(u) for u in unknown], "mame": mamedb.version()}, ensure_ascii=False, indent=1))
    else:
        tags = {"folder": "pasta", "content": "conteúdo", "extension": "extensão", "bios": "BIOS",
                "mame": f"MAME {mamedb.version()}"}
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
            print(f"Reconhecidos, mas o MAME {mamedb.version()} não roda ({len(unsupported)}):")
            motivos = {"mechanical": "pinball/máquina mecânica", "not-runnable": "não executável no MAME",
                       "preliminary": "emulação preliminar (não jogável)",
                       "corrupt": "arquivo corrompido ou cópia incompleta"}
            for it in unsupported:
                print(f"   {it.source.name} - {it.title}: {motivos.get(it.note, it.note)}")
        if unknown:
            print(f"Não identificados ({len(unknown)}):")
            for u in unknown:
                print(f"   {u}")
    if a.dry_run:
        return 0
    if not games:
        print("Nenhum jogo encontrado.")
        return 1
    stats = apply(items, a.mode, a.progress)
    print(f"\n{stats['done']} {'ligados' if a.mode == 'link' else 'copiados' if a.mode == 'copy' else 'movidos'}, "
          f"{stats['already']} já estavam na biblioteca, {stats['exists']} com nome já usado (mantidos), "
          f"{stats['error']} erros. Biblioteca: {a.dest}")
    return 0 if stats["error"] == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
