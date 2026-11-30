# SPDX-License-Identifier: GPL-3.0-or-later
"""Organise the games on a storage device into its own console folders.

    bigforlinx-game-library scan VOLUME            find, classify, propose a plan
    bigforlinx-game-library apply VOLUME PLAN      carry out exactly that plan
    bigforlinx-game-library undo VOLUME PLAN       put everything back
    bigforlinx-game-library resume VOLUME          finish an interrupted plan
    bigforlinx-game-library history VOLUME
    bigforlinx-game-library trash-list|trash-restore|trash-delete|trash-empty VOLUME [GROUP]

Identification is importer.plan (folder -> content -> unique extension; sets;
MAME; damage). This module adds what organising on the device itself needs:

- Confidence. Only "high" goes into the plan by default; "medium" is offered
  for the user to tick; unknown, incompatible and damaged files never move.
- A plan is a manifest on the device (.bigforlinx/operations/<id>.json). The
  user approves *that* plan: apply never searches again, and every entry keeps
  the size and time of its files at scan time - a file changed since is
  skipped, never moved blindly.
- Same filesystem only: a move is a rename (renameat2 RENAME_NOREPLACE when
  the filesystem supports it, so nothing is ever overwritten). Nothing is
  copied and nothing is deleted.
- The manifest is also the journal: an entry is marked "moving" before its
  first rename and each finished rename is counted, so a device pulled out or
  a power cut mid-way is finished (or undone) when the device comes back.
- Saves, save states, patches and covers named like the game move with it.
- The trash is the device's own FreeDesktop trash; a multi-file game is one
  group (X-BigForlinx-Group in each .trashinfo) restored as a whole.
"""
from __future__ import annotations

import argparse
import ctypes
import errno
import json
import os
import re
import shutil
import sys
import tempfile
import time
import uuid
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from urllib.parse import quote, unquote

from . import importer, mamedb, reasons, systems
from .library import GAMES_DIR

STATE_DIR = ".bigforlinx"                     # on the device
OPS_DIR = f"{STATE_DIR}/operations"
PLAN_VERSION = 1
GAME_ROOTS = ("jogos", "games", "roms")
DEFAULT_ROOT = "Jogos"
PLATFORMS = importer.PLATFORMS
# Files that belong to a game by name (Game.srm next to Game.sfc): its
# battery saves, save states, patches and the user's own cover.
SAVE_EXTS = {".srm", ".sav", ".sa1", ".sra", ".eep", ".fla", ".mpk", ".rtc", ".mcr", ".mcd", ".mc",
             ".state", ".ips", ".bps", ".ups", ".xdelta", ".png", ".jpg", ".jpeg", ".webp", ".nfo"}
STATE_RE = re.compile(r"\.state\d*$|\.state\.auto$", re.IGNORECASE)
# A folder holding a whole system (an eMMC/SD backup, an extracted image):
# nothing inside is ever moved - taking a file out would break the backup.
SYSTEM_DIRS = {"etc", "usr", "bin", "sbin", "lib", "var", "boot", "opt", "media", "home", "root", "srv", "proc", "sys"}
CHECKSUM_LISTS = {"sha256sums", "sha1sums", "sha512sums", "md5sums", "b2sums"}
DISK_IMAGE_RE = re.compile(r"^(gpt-(primary|backup)|mmcblk\d|emmc-full|sdcard-full)", re.IGNORECASE)
# A backup the user made: its games are offered, never moved by default
BACKUP_RE = re.compile(r"backup|\bbkp\b|\bbak\b|f[aá]brica|factory", re.IGNORECASE)
GENERIC_DIRS = {"files", "file", "download", "downloads", "roms", "rom", "game", "games", "jogo", "jogos"}
# How importer.plan identified a game -> how sure that is
HIGH = frozenset({"folder", "content", "bundle", "mame", "bios"})


# --- where games go -----------------------------------------------------------------

def game_root(volume: str | Path) -> str | None:
    """The device's games folder (Jogos/, Games/ or ROMs/ at its top), if any."""
    try:
        top = [e for e in os.scandir(volume) if e.is_dir(follow_symlinks=False)]
    except OSError:
        return None
    named = sorted(e.name for e in top if e.name.lower() in GAME_ROOTS)
    return named[0] if named else None


def platform_dir(volume: Path, root: str, pid: str) -> Path:
    """The console's folder under the games folder: one the user already has
    for it (SNES, "Super Nintendo", snes...) or the standard name."""
    base = volume / root
    try:
        for e in sorted(os.scandir(base), key=lambda e: e.name):
            if e.is_dir(follow_symlinks=False) and importer.FOLDER_TO_PLATFORM.get(importer._norm(e.name)) == pid:
                return Path(e.path)
    except OSError:
        pass
    return base / PLATFORMS[pid].device_folder


def organised(rel: Path, pid: str) -> bool:
    """Already in a games folder's folder for its own console."""
    parts = rel.parts
    return (len(parts) >= 3 and parts[0].lower() in GAME_ROOTS
            and importer.FOLDER_TO_PLATFORM.get(importer._norm(parts[1])) == pid)


def confidence(it: importer.Item, strict: bool = True) -> str:
    if it.how == "unsupported":
        return "damaged" if reasons.is_damaged(it.note) else "incompatible"
    if it.how == "mame-support":
        return "incompatible"
    if it.how in HIGH:
        # an uninspectable .7z with a set's name: probably the set, not proven
        return "medium" if it.how == "mame" and it.source.suffix.lower() == ".7z" else "high"
    if it.how == "extension":
        return "medium" if it.source.suffix.lower() in systems.WEAK_EXTENSIONS else "high"
    return "medium"


def system_tree(path: Path, volume: Path, cache: dict[Path, bool]) -> bool:
    """Inside a folder that holds a whole system or a disk backup?"""
    for d in path.parents:
        if d == volume or volume not in d.parents:
            return False
        if d not in cache:
            try:
                found = [(e.name.lower(), e.is_dir(follow_symlinks=False)) for e in os.scandir(d)]
            except OSError:
                found = []
            dirs = {n for n, is_dir in found if is_dir}
            files = {n for n, is_dir in found if not is_dir}
            # a disk backup: system folders, a checksum list (moving one file
            # out breaks it) or raw disk/partition images
            cache[d] = (len(dirs & SYSTEM_DIRS) >= 3 or bool(files & CHECKSUM_LISTS)
                        or any(DISK_IMAGE_RE.match(f) for f in files))
        if cache[d]:
            return True
    return False


def backup_named(rel: Path) -> bool:
    return any(BACKUP_RE.search(part) for part in rel.parts[:-1])


def display_name(src: Path, volume: Path) -> str:
    """The file's name, or its game folder's when the file is only a number
    (downloads named 48732.zip inside "Castle of Illusion - 48732/")."""
    if not src.stem.isdigit():
        return src.name
    for d in src.parents:
        if d == volume or volume not in d.parents:
            break
        name = re.sub(r"\s*-\s*\d+$", "", d.name).strip()
        if name and not name.isdigit() and name.lower() not in GENERIC_DIRS:
            return re.sub(r'[\\/:*?"<>|]', "_", name) + src.suffix
    return src.name


COVER_RE = re.compile(r"^(cover|front|box|boxart|box-art|capa|folder)\.(png|jpe?g|webp)$", re.IGNORECASE)


def package_cover(head: Path, volume: Path, taken: set[Path], heads: set[Path]) -> Path | None:
    """The cover in the game's own download package ("Game - 48732/images/
    cover.png"): the folder right below the volume that holds only this game."""
    rel = head.relative_to(volume)
    if len(rel.parts) < 2 or rel.parts[0].lower() in GAME_ROOTS:
        return None
    top = volume / rel.parts[0]
    if not _owns_folder(top, {head, *taken & set(top.rglob("*"))}, heads - {head}, volume):
        return None
    for p in sorted(top.rglob("*")):
        if p.is_file() and COVER_RE.match(p.name) and p not in taken:
            return p
    return None


def companions(head: Path, taken: set[Path]) -> list[Path]:
    """Saves, states, patches and covers named like the game, next to it."""
    out = []
    try:
        siblings = list(os.scandir(head.parent))
    except OSError:
        return out
    stem = head.stem.lower()
    for e in siblings:
        p = Path(e.path)
        if p == head or p in taken or not e.is_file(follow_symlinks=False):
            continue
        name = e.name.lower()
        base, ext = os.path.splitext(name)
        if (base == stem and ext in SAVE_EXTS) or (STATE_RE.search(name) and name.startswith(stem + ".")):
            out.append(p)
    return sorted(out)                        # the same plan whatever order the filesystem lists


# --- the plan (manifest) ----------------------------------------------------------------

@dataclass
class Move:
    src: str                                  # relative to the volume
    dst: str
    size: int = -1                            # -1: a folder
    mtime: float = 0.0
    done: bool = False


@dataclass
class Entry:
    id: str
    title: str
    platform: str
    confidence: str
    action: str                               # move | keep | duplicate
    moves: list[Move] = field(default_factory=list)
    selected: bool = True
    state: str = "planned"                    # planned | moving | done | skipped | failed | undone
    reason: str = ""
    size: int = 0


def _stamp(p: Path) -> tuple[int, float]:
    st = p.lstat()
    return (st.st_size, st.st_mtime) if not p.is_dir() else (-1, 0.0)


def _unique(dst: Path, reserved: set[Path], folder: bool = False) -> Path:
    """dst, or "Name (2).ext" when that name is used on disk or in the plan."""
    if not dst.exists() and not dst.is_symlink() and dst not in reserved:
        return dst
    stem, ext = (dst.name, "") if folder or dst.suffix == "" else (dst.stem, dst.suffix)
    for n in range(2, 1000):
        cand = dst.with_name(f"{stem} ({n}){ext}")
        if not cand.exists() and not cand.is_symlink() and cand not in reserved:
            return cand
    raise OSError(errno.EEXIST, "no free name", str(dst))


def _same_file(a: Path, b: Path) -> bool:
    try:
        if a.stat().st_size != b.stat().st_size or not a.is_file() or not b.is_file():
            return False
    except OSError:
        return False
    return importer.md5(a) == importer.md5(b)


def _owns_folder(folder: Path, files: set[Path], game_heads: set[Path], volume: Path) -> bool:
    """The folder holds this one game (and notes/covers): move it as a whole."""
    if folder == volume or folder.parent == volume and folder.name.lower() in GAME_ROOTS:
        return False
    if importer.FOLDER_TO_PLATFORM.get(importer._norm(folder.name)):
        return False                          # a console folder is not one game's
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for f in filenames:
            p = Path(dirpath, f)
            if p in files:
                continue
            if p in game_heads:               # another game lives here too
                return False
            if p.suffix.lower() not in importer.NOT_GAMES | SAVE_EXTS:
                return False
    return True


def unpacked_sets(volume: Path) -> list[tuple[Path, mamedb.MameSet]]:
    """Arcade sets copied out of their .zip (ddragon/ with its ROM chips): MAME
    only opens archives. A folder named after a set MAME can run (or a BIOS set
    the games need) whose own files all look like ROM chip dumps."""
    found = []
    for dirpath, dirnames, filenames in os.walk(volume):
        dirnames[:] = [d for d in dirnames if not d.startswith((".", "$"))
                       and d.lower() not in importer.SKIP_DIRS]
        d = Path(dirpath)
        if d == volume or not filenames:
            continue
        # MAME also knows consoles by name (snes, genesis...): a console folder
        # full of cartridges is never an arcade set
        if importer.FOLDER_TO_PLATFORM.get(importer._norm(d.name)):
            continue
        ms = mamedb.lookup(d.name)
        if ms is None or not (ms.playable or ms.support):
            continue
        exts = [Path(f).suffix.lower() for f in filenames if not f.startswith(".")]
        console_ext = any(e in importer.EXT_OWNERS and e not in (".bin", ".rom") for e in exts)
        if exts and not console_ext and importer.looks_like_rom_set(exts) \
                and not any(e in systems.ARCHIVE_EXTENSIONS for e in exts):
            found.append((d, ms))
    return found


def build_plan(volume: Path, items: list[importer.Item], unknown: list[Path],
               include_medium: bool = False, root: str | None = None) -> dict:
    volume = volume.resolve()
    root = root or game_root(volume) or DEFAULT_ROOT
    heads = {it.source for it in items if it.is_game}
    entries: list[Entry] = []
    reserved: set[Path] = set()
    taken: set[Path] = {f for it in items for f in importer.game_files(it)}
    counts = {"high": 0, "medium": 0, "organised": 0, "duplicate": 0, "incompatible": 0, "damaged": 0,
              "unknown": len(unknown)}
    problems = []
    systree: dict[Path, bool] = {}
    # MS-DOS games are folders (the game plus its setup and sound drivers): one
    # entry moves the whole top folder, offered for the user to confirm
    dos_folders: dict[Path, list[importer.Item]] = {}
    for it in items:
        if it.platform == "dos" and it.how in ("content", "extension") and volume in it.source.parents:
            rel = it.source.relative_to(volume)
            if len(rel.parts) > 1 and not organised(rel, "dos") and rel.parts[0].lower() not in GAME_ROOTS:
                dos_folders.setdefault(volume / rel.parts[0], []).append(it)
    in_dos_folder = {id(it) for group in dos_folders.values() for it in group}
    for n, (folder, group) in enumerate(sorted(dos_folders.items())):
        entry = Entry(f"d{n}", folder.name, "dos", "medium", "move", selected=include_medium,
                      size=sum(importer.game_size(i) for i in group))
        if system_tree(folder / "x", volume, systree) or any(
                it.is_game and it.platform != "dos" and folder in it.source.parents for it in items):
            entry.action, entry.selected, entry.reason = "keep", False, "mixed-folder"
        else:
            dst = _unique(platform_dir(volume, root, "dos") / folder.name, reserved, folder=True)
            entry.moves = [Move(folder.name, str(dst.relative_to(volume)))]
            reserved.add(dst)
        counts["medium"] += 1
        entries.append(entry)
    for n, it in enumerate(items):
        if id(it) in in_dos_folder:
            continue
        conf = confidence(it)
        if conf in ("incompatible", "damaged"):
            counts[conf] += 1
            problems.append({"title": it.title or it.source.name, "source": str(it.source.relative_to(volume))
                             if volume in it.source.parents else str(it.source),
                             "reason": it.note, "damaged": conf == "damaged", "platform": it.platform or ""})
            continue
        if it.how == "bios" or not it.platform:
            continue                          # BIOS stay where the user keeps them
        counts[conf] += 1
        try:
            rel = it.source.relative_to(volume)
        except ValueError:
            continue
        if conf == "high" and backup_named(rel):
            conf = "medium"                   # a backup's copy: the user decides
            counts["high"] -= 1
            counts["medium"] += 1
        title = it.title or importer._title(it.source)
        if it.source.stem.isdigit():
            title = importer._title(Path(display_name(it.source, volume)))
        entry = Entry(f"e{n}", title, it.platform, conf, "move", selected=(conf == "high" or include_medium),
                      size=importer.game_size(it))
        if system_tree(it.source, volume, systree):
            entry.action, entry.selected, entry.reason = "keep", False, "system-backup"
            entries.append(entry)
            continue
        if organised(rel, it.platform):
            entry.action, entry.selected, entry.state = "keep", False, "skipped"
            counts["organised"] += 1
            entries.append(entry)
            continue
        target = platform_dir(volume, root, it.platform)
        files = importer.game_files(it)
        try:
            if it.members:
                folder = it.source.parent
                if _owns_folder(folder, set(files), heads, volume):
                    dst = _unique(target / folder.name, reserved, folder=True)
                    entry.moves = [Move(str(folder.relative_to(volume)), str(dst.relative_to(volume)))]
                else:
                    if any(folder not in f.parents and f.parent != folder for f in files):
                        entry.action, entry.selected, entry.reason = "keep", False, "outside-folder"
                        entries.append(entry)
                        continue
                    dst_dir = _unique(target / it.source.stem, reserved, folder=True)
                    for f in [*files, *companions(it.source, taken)]:
                        size, mtime = _stamp(f)
                        entry.moves.append(Move(str(f.relative_to(volume)),
                                                str((dst_dir / f.relative_to(folder)).relative_to(volume)), size, mtime))
                    dst = dst_dir
            else:
                dst = target / display_name(it.source, volume)
                if dst.exists() and _same_file(it.source, dst):
                    entry.action, entry.selected, entry.reason = "duplicate", False, str(dst.relative_to(volume))
                    counts["duplicate"] += 1
                    entries.append(entry)
                    continue
                dst = _unique(dst, reserved)
                size, mtime = _stamp(it.source)
                entry.moves.append(Move(str(rel), str(dst.relative_to(volume)), size, mtime))
                extra = companions(it.source, taken)
                for c in extra:
                    size, mtime = _stamp(c)
                    cdst = _unique(dst.with_name(dst.stem + c.name[len(it.source.stem):]), reserved)
                    entry.moves.append(Move(str(c.relative_to(volume)), str(cdst.relative_to(volume)), size, mtime))
                cover = None if any(c.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") for c in extra) \
                    else package_cover(it.source, volume, taken, heads)
                if cover:                     # the library shows Game.png as Game's cover
                    size, mtime = _stamp(cover)
                    cdst = _unique(dst.with_name(dst.stem + cover.suffix.lower()), reserved)
                    entry.moves.append(Move(str(cover.relative_to(volume)), str(cdst.relative_to(volume)), size, mtime))
            reserved.add(dst)
            reserved.update(volume / m.dst for m in entry.moves)
        except OSError as e:
            entry.action, entry.selected, entry.reason = "keep", False, f"error:{e.strerror or e}"
        entries.append(entry)
    # unpacked arcade sets: offered packed into Jogos/MAME/<set>.zip (a new
    # file; the folder itself is left alone)
    mame_dir = platform_dir(volume, root, "arcade")
    for n, (folder, ms) in enumerate(unpacked_sets(volume)):
        zpath = mame_dir / f"{ms.name}.zip"
        if zpath.exists() or system_tree(folder / "x", volume, systree):
            continue
        files = sorted(f for f in folder.iterdir() if f.is_file() and not f.name.startswith("."))
        # the main set is ticked; its variants (clones) are offered, not ticked:
        # ten "Double Dragon"s in the library help nobody
        entry = Entry(f"p{n}", ms.title, "arcade", "high", "pack", selected=not ms.parent or include_medium,
                      size=sum(f.stat().st_size for f in files),
                      moves=[Move(str(folder.relative_to(volume)), str(zpath.relative_to(volume)))])
        reserved.add(zpath)
        counts["high"] += 1
        entries.append(entry)
    return {"version": PLAN_VERSION, "id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6],
            "created": time.time(), "volume": identity(volume), "root": root, "status": "proposed",
            "entries": [asdict(e) for e in entries], "counts": counts, "problems": problems,
            "unknown": [str(u.relative_to(volume)) if volume in u.parents else str(u) for u in unknown]}


# --- device identity ---------------------------------------------------------------------

def identity(volume: Path) -> dict:
    """What tells this device apart: filesystem UUID (when it has one), the
    device, its size. Clones can share a UUID: the manifest also lives on the
    device itself, so it travels with the files it describes."""
    out = {"path": str(volume), "uuid": "", "size": 0}
    try:
        st = os.statvfs(volume)
        out["size"] = st.f_blocks * st.f_frsize
    except OSError:
        pass
    dev = _mount_source(volume)
    out["device"] = dev
    try:
        for link in Path("/dev/disk/by-uuid").iterdir():
            if os.path.realpath(link) == os.path.realpath(dev):
                out["uuid"] = link.name
                break
    except OSError:
        pass
    return out


def _mount_source(volume: Path) -> str:
    try:
        for line in Path("/proc/self/mountinfo").read_text().splitlines():
            f = line.split()
            if f[4].encode().decode("unicode_escape") == str(volume):
                return f[f.index("-") + 2]
    except (OSError, ValueError, IndexError):
        pass
    return ""


# --- manifests on disk ---------------------------------------------------------------------

def ops_dir(volume: Path) -> Path:
    return volume / OPS_DIR


def save(path: Path, manifest: dict) -> None:
    """Atomic and durable: a power cut leaves the previous version or this one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".plan.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, ensure_ascii=False, indent=1)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    try:
        dfd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
    except OSError:
        pass                                  # vfat/exfat: no directory fsync


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def plan_path(volume: Path, manifest: dict) -> Path:
    return ops_dir(volume) / f"{manifest['id']}.json"


def history(volume: Path) -> list[dict]:
    out = []
    for p in sorted(ops_dir(volume).glob("*.json"), reverse=True):
        try:
            m = load(p)
        except (OSError, ValueError):
            continue
        done = sum(e["state"] == "done" for e in m.get("entries", []))
        out.append({"id": m.get("id", p.stem), "file": str(p), "status": m.get("status", ""),
                    "created": m.get("created", 0), "done": done})
    return out


# --- moving ------------------------------------------------------------------------------------

_libc = None
AT_FDCWD, RENAME_NOREPLACE = -100, 1


def _rename_noreplace(src: Path, dst: Path) -> None:
    """rename that never replaces dst (EEXIST instead)."""
    global _libc
    if _libc is None:
        try:
            _libc = ctypes.CDLL(None, use_errno=True)
            _libc.renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        except (OSError, AttributeError):
            _libc = False
    if _libc:
        if _libc.renameat2(AT_FDCWD, os.fsencode(src), AT_FDCWD, os.fsencode(dst), RENAME_NOREPLACE) == 0:
            return
        err = ctypes.get_errno()
        if err not in (errno.EINVAL, errno.ENOSYS):
            raise OSError(err, os.strerror(err), str(dst))
    # filesystem without RENAME_NOREPLACE: check, then rename (single user)
    if dst.exists() or dst.is_symlink():
        raise OSError(errno.EEXIST, os.strerror(errno.EEXIST), str(dst))
    os.rename(src, dst)


def _check(volume: Path, m: Move, dev: int) -> str:
    """Why this move may not run now ('' when it may)."""
    src, dst = volume / m.src, volume / m.dst
    for p in (src, dst):
        if volume not in p.resolve().parents and p.resolve() != volume:
            return "outside-volume"
    if not src.exists() and not src.is_symlink():
        return "missing"
    if src.is_symlink():
        return "symlink"
    if dst.exists() or dst.is_symlink():
        return "exists"
    if m.size >= 0:
        size, mtime = _stamp(src)
        if size != m.size or abs(mtime - m.mtime) > 2:   # FAT keeps times to 2 s
            return "changed"
    if src.lstat().st_dev != dev:
        return "other-filesystem"
    return ""


def apply(volume: Path, plan_file: Path, only: set[str] | None = None, progress=None) -> dict:
    """Carry out the approved plan. Returns counts. Resumes a plan already
    under way (entries left "moving" by an interruption)."""
    volume = volume.resolve()
    manifest = load(plan_file)
    ident = identity(volume)
    if manifest["volume"].get("uuid") and ident["uuid"] and manifest["volume"]["uuid"] != ident["uuid"]:
        raise SystemExit("this plan belongs to another device")
    entries = [Entry(**{**e, "moves": [Move(**m) for m in e["moves"]]}) for e in manifest["entries"]]
    if only is not None:
        for e in entries:
            if e.state == "planned":
                e.selected = e.id in only
    todo = [e for e in entries if e.action in ("move", "pack") and e.selected and e.state in ("planned", "moving")]
    dev = volume.stat().st_dev
    stats = {"done": 0, "skipped": 0, "failed": 0, "total": len(todo)}
    manifest["status"] = "running"

    def persist() -> None:
        manifest["entries"] = [asdict(e) for e in entries]
        save(plan_file, manifest)

    persist()
    for i, e in enumerate(todo):
        if progress:
            progress(i, len(todo), e)
        resumed = e.state == "moving"
        pending = [m for m in e.moves if not m.done]
        if resumed:
            # interrupted: a rename that happened is seen on disk
            for m in pending:
                if not (volume / m.src).exists() and (volume / m.dst).exists():
                    m.done = True
            pending = [m for m in e.moves if not m.done]
        problems = {_check(volume, m, dev) for m in pending} - {""}
        if problems:
            e.state, e.reason = ("failed" if resumed else "skipped"), ",".join(sorted(problems))
            stats["failed" if resumed else "skipped"] += 1
            persist()
            continue
        e.state = "moving"
        persist()                             # journal: before the first rename
        if e.action == "pack":
            try:
                m = e.moves[0]
                pack_set(volume / m.src, volume / m.dst)
                m.size, m.mtime = _stamp(volume / m.dst)   # what undo checks before deleting it
                m.done = True
                e.state, e.reason = "done", ""
                stats["done"] += 1
            except OSError as err:
                e.state, e.reason = "failed", f"error:{err.strerror or err}"
                stats["failed"] += 1
            persist()
            continue
        try:
            for m in pending:
                (volume / m.dst).parent.mkdir(parents=True, exist_ok=True)
                _rename_noreplace(volume / m.src, volume / m.dst)
                m.done = True
                if len(e.moves) > 1:
                    persist()                 # a multi-file game: each rename counts
            e.state, e.reason = "done", ""
            stats["done"] += 1
            _prune_empty((volume / e.moves[0].src).parent, volume)
        except OSError as err:
            e.state, e.reason = "failed", f"error:{err.strerror or err}"
            stats["failed"] += 1
        persist()
    manifest["status"] = "done" if stats["failed"] == 0 else "partial"
    manifest["finished"] = time.time()
    persist()
    if progress:
        progress(len(todo), len(todo), None)
    return stats


def pack_set(folder: Path, dst: Path) -> None:
    """The folder's own files into a new .zip (written aside, then renamed: never
    a half archive, never over an existing one)."""
    files = sorted(f for f in folder.iterdir() if f.is_file() and not f.name.startswith("."))
    if not files:
        raise OSError(errno.ENOENT, "no files", str(folder))
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.part")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for f in files:
                z.write(f, f.name)
        with tmp.open("rb") as fh:
            os.fsync(fh.fileno())
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise OSError(errno.EIO, "archive check failed", str(tmp))
        _rename_noreplace(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def _prune_empty(folder: Path, volume: Path) -> None:
    """Folders the move left empty (not the games folders themselves)."""
    while folder != volume and volume in folder.parents:
        if folder.parent == volume and folder.name.lower() in GAME_ROOTS:
            return
        try:
            folder.rmdir()
        except OSError:
            return
        folder = folder.parent


def undo(volume: Path, plan_file: Path, only: set[str] | None = None) -> dict:
    """Put moved games back where they were - only when nothing changed since:
    the file is still there with the same size, and its old place is free."""
    volume = volume.resolve()
    manifest = load(plan_file)
    entries = [Entry(**{**e, "moves": [Move(**m) for m in e["moves"]]}) for e in manifest["entries"]]
    stats = {"undone": 0, "kept": 0}
    for e in reversed(entries):
        if e.state not in ("done", "failed") or (only is not None and e.id not in only):
            continue
        if e.action == "pack":
            m = e.moves[0]
            z = volume / m.dst
            try:
                same = m.done and _stamp(z) == (m.size, m.mtime)
            except OSError:
                same = False
            if same:
                z.unlink()                    # only the archive this plan made, unchanged
                m.done, e.state, e.reason = False, "undone", ""
                stats["undone"] += 1
            else:
                e.reason = "undo:changed"
                stats["kept"] += 1
            continue
        back = [Move(m.dst, m.src, m.size, m.mtime, False) for m in e.moves if m.done]
        dev = volume.stat().st_dev
        problems = set()
        for m in back:
            if m.size >= 0:
                try:
                    if (volume / m.src).lstat().st_size != m.size:
                        problems.add("changed")
                except OSError:
                    problems.add("missing")
            problems.add(_check(volume, Move(m.src, m.dst, -1), dev))
        problems.discard("")
        if problems:
            e.reason = "undo:" + ",".join(sorted(problems))
            stats["kept"] += 1
            continue
        for m, orig in zip(back, [m for m in e.moves if m.done], strict=True):
            (volume / m.dst).parent.mkdir(parents=True, exist_ok=True)
            _rename_noreplace(volume / m.src, volume / m.dst)
            orig.done = False
            _prune_empty((volume / m.src).parent, volume)
        e.state, e.reason = "undone", ""
        stats["undone"] += 1
    manifest["entries"] = [asdict(e) for e in entries]
    manifest["status"] = "undone" if stats["kept"] == 0 else "partly-undone"
    save(plan_file, manifest)
    return stats


def interrupted(volume: Path) -> list[Path]:
    out = []
    for p in sorted(ops_dir(volume).glob("*.json")):
        try:
            if load(p).get("status") == "running":
                out.append(p)
        except (OSError, ValueError):
            continue
    return out


# --- the device's trash (FreeDesktop) -------------------------------------------------------

def trash_dir(volume: Path) -> Path:
    return volume / f".Trash-{os.getuid()}"


def trash_game(volume: Path, files: list[Path], meta: dict) -> str:
    """Move a game's files to the device's trash as one group. Each file is a
    standard trash entry (any file manager can restore it); the extra keys let
    Big ForlinxOS restore the whole game at once. Returns the group id."""
    volume = volume.resolve()
    tdir = trash_dir(volume)
    (tdir / "files").mkdir(parents=True, exist_ok=True, mode=0o700)
    (tdir / "info").mkdir(parents=True, exist_ok=True, mode=0o700)
    group = uuid.uuid4().hex[:12]
    when = time.strftime("%Y-%m-%dT%H:%M:%S")
    extra = "".join(f"X-BigForlinx-{k}={quote(str(v), safe='')}\n" for k, v in meta.items())
    for f in files:
        f = f.resolve()
        if volume not in f.parents:
            raise ValueError(f"{f} is not on {volume}")
        name, n = f.name, 1
        while (tdir / "files" / name).exists() or (tdir / "info" / f"{name}.trashinfo").exists():
            n += 1
            name = f"{f.stem}.{n}{f.suffix}"
        with (tdir / "info" / f"{name}.trashinfo").open("x", encoding="utf-8") as fh:
            fh.write(f"[Trash Info]\nPath={quote(str(f.relative_to(volume)))}\nDeletionDate={when}\n"
                     f"X-BigForlinx-Group={group}\n{extra}")
        os.rename(f, tdir / "files" / name)
    return group


def trash_home(files: list[Path], meta: dict) -> str:
    """The internal memory's trash ($XDG_DATA_HOME/Trash, absolute Path as the
    spec asks for the home trash), with the same per-game group keys."""
    tdir = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "Trash"
    (tdir / "files").mkdir(parents=True, exist_ok=True, mode=0o700)
    (tdir / "info").mkdir(parents=True, exist_ok=True, mode=0o700)
    group = uuid.uuid4().hex[:12]
    when = time.strftime("%Y-%m-%dT%H:%M:%S")
    extra = "".join(f"X-BigForlinx-{k}={quote(str(v), safe='')}\n" for k, v in meta.items())
    for f in files:
        f = f.resolve()
        name, n = f.name, 1
        while (tdir / "files" / name).exists() or (tdir / "info" / f"{name}.trashinfo").exists():
            n += 1
            name = f"{f.stem}.{n}{f.suffix}"
        with (tdir / "info" / f"{name}.trashinfo").open("x", encoding="utf-8") as fh:
            fh.write(f"[Trash Info]\nPath={quote(str(f))}\nDeletionDate={when}\nX-BigForlinx-Group={group}\n{extra}")
        shutil.move(str(f), str(tdir / "files" / name))
    return group


def _read_info(p: Path) -> dict:
    out = {}
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = unquote(v.strip())
    return out


def trash_list(volume: Path) -> list[dict]:
    """Trash entries grouped per game (files trashed elsewhere: one each)."""
    tdir = trash_dir(volume)
    groups: dict[str, dict] = {}
    for info in sorted((tdir / "info").glob("*.trashinfo")):
        try:
            d = _read_info(info)
        except OSError:
            continue
        name = info.name[:-len(".trashinfo")]
        f = tdir / "files" / name
        size = 0
        try:
            size = f.stat().st_size if f.is_file() else sum(x.stat().st_size for x in f.rglob("*") if x.is_file())
        except OSError:
            pass
        key = d.get("X-BigForlinx-Group") or f"file:{name}"
        g = groups.setdefault(key, {"group": key, "title": d.get("X-BigForlinx-Title") or Path(d.get("Path", name)).stem,
                                    "platform": d.get("X-BigForlinx-Platform", ""),
                                    "reason": d.get("X-BigForlinx-Reason", ""),
                                    "deleted": d.get("DeletionDate", ""), "size": 0, "files": []})
        g["size"] += size
        g["files"].append({"name": name, "path": d.get("Path", "")})
    return sorted(groups.values(), key=lambda g: g["deleted"], reverse=True)


def _group(volume: Path, group: str) -> dict:
    for g in trash_list(volume):
        if g["group"] == group:
            return g
    raise KeyError(group)


def trash_restore(volume: Path, group: str) -> dict:
    """Put a trashed game back where it was; a name taken since is left alone."""
    volume = volume.resolve()
    tdir = trash_dir(volume)
    g = _group(volume, group)
    restored, kept = 0, []
    for f in g["files"]:
        dst = (volume / f["path"]).resolve()
        if volume not in dst.parents:
            kept.append(f["path"])
            continue
        if dst.exists() or dst.is_symlink():
            kept.append(f["path"])
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        os.rename(tdir / "files" / f["name"], dst)
        (tdir / "info" / f"{f['name']}.trashinfo").unlink(missing_ok=True)
        restored += 1
    return {"restored": restored, "kept": kept}


def trash_delete(volume: Path, group: str) -> int:
    """Delete one trashed game for good (frees the space)."""
    tdir = trash_dir(volume.resolve())
    g = _group(volume, group)
    for f in g["files"]:
        p = tdir / "files" / f["name"]
        if tdir / "files" not in p.parents:
            continue
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p)
        else:
            p.unlink(missing_ok=True)
        (tdir / "info" / f"{f['name']}.trashinfo").unlink(missing_ok=True)
    return len(g["files"])


def trash_empty(volume: Path) -> int:
    return sum(trash_delete(volume, g["group"]) for g in trash_list(volume))


# --- command line ------------------------------------------------------------------------------

def scan(volume: Path, include_medium: bool = False) -> tuple[dict, Path | None]:
    items, unknown = importer.plan([volume], GAMES_DIR, strict=True)
    manifest = build_plan(volume, items, unknown, include_medium)
    path = None
    if os.access(volume, os.W_OK):
        path = plan_path(volume, manifest)
        save(path, manifest)
    return manifest, path


def _progress_line(i: int, total: int, e: Entry | None) -> None:
    name = f"{e.title}\t{e.platform}" if e else ""
    print(f"PROGRESS {i} {total}\t{name}", file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bigforlinx-game-library",
                                 description="Organise the games on a storage device into its console folders.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("scan", "resume", "history", "trash-list", "trash-empty"):
        sub.add_parser(name).add_argument("volume", type=Path)
    sub.choices["scan"].add_argument("--include-medium", action="store_true")
    for name in ("apply", "undo"):
        p = sub.add_parser(name)
        p.add_argument("volume", type=Path)
        p.add_argument("plan", type=Path)
        p.add_argument("--only", default=None, help="comma-separated entry ids (default: the plan's selection)")
    for name in ("trash-restore", "trash-delete"):
        p = sub.add_parser(name)
        p.add_argument("volume", type=Path)
        p.add_argument("group")
    p = sub.add_parser("trash-games")
    p.add_argument("volume", type=Path)
    p.add_argument("plan", type=Path)
    p.add_argument("--damaged", action="store_true", help="the plan's damaged games")
    ap.add_argument("--progress", action="store_true")
    a = ap.parse_args(argv)
    vol = a.volume.resolve()
    if not vol.is_dir():
        ap.error(f"not a folder: {vol}")
    out: object
    if a.cmd == "scan":
        manifest, path = scan(vol, a.include_medium)
        out = {**manifest, "plan": str(path) if path else ""}
    elif a.cmd in ("apply", "undo"):
        plan_file = a.plan.resolve()
        if ops_dir(vol) not in plan_file.parents:
            ap.error("the plan must be one of this device's (.bigforlinx/operations)")
        only = set(a.only.split(",")) if a.only else None
        out = apply(vol, plan_file, only, _progress_line if a.progress else None) if a.cmd == "apply" \
            else undo(vol, plan_file, only)
    elif a.cmd == "resume":
        out = [apply(vol, p, None, _progress_line if a.progress else None) for p in interrupted(vol)]
    elif a.cmd == "history":
        out = history(vol)
    elif a.cmd == "trash-list":
        out = trash_list(vol)
    elif a.cmd == "trash-restore":
        out = trash_restore(vol, a.group)
    elif a.cmd == "trash-delete":
        out = {"deleted": trash_delete(vol, a.group)}
    elif a.cmd == "trash-empty":
        out = {"deleted": trash_empty(vol)}
    else:                                     # trash-games --damaged
        manifest = load(a.plan.resolve())
        items, _ = importer.plan([vol], GAMES_DIR, strict=True)
        wanted = {p["source"] for p in manifest.get("problems", []) if p.get("damaged")}
        groups = []
        for it in items:
            rel = str(it.source.relative_to(vol)) if vol in it.source.parents else ""
            if it.how == "unsupported" and reasons.is_damaged(it.note) and rel in wanted:
                files = [f for f in importer.game_files(it) if f.exists()]
                groups.append(trash_game(vol, files, {"Title": it.title or it.source.name,
                                                      "Platform": it.platform or "", "Reason": it.note}))
        out = {"trashed": len(groups), "groups": groups}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
