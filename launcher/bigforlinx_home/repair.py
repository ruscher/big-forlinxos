# SPDX-License-Identifier: GPL-3.0-or-later
"""Smart Game Repair: why a game did not start, and what can fix it.

Three things are never confused:
- the player leaving (exit combo, quitting from the emulator's menu after a
  while) is not a failure;
- a setup problem (BIOS, the emulator's own data files, a desktop-OpenGL core
  on this OpenGL ES system, an emulator not installed) leaves the game file
  untouched and usually has a fix;
- a damaged file is only reported when the file itself proves it (empty,
  truncated, unreadable, broken archive, missing tracks: importer.damage).

Evidence comes from the emulator's own log (RetroArch runs with --verbose),
the exit code, the run time and the game's files.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from . import importer, systems

# Files a core needs besides the game, shipped by a Big ForlinxOS package and
# linked into RetroArch's system folder before the core starts:
# core -> [(path inside the system folder, packaged source, package)]
CORE_FILES: dict[str, list[tuple[str, str, str]]] = {
    "dolphin_libretro.so": [("dolphin-emu/Sys", "/usr/share/libretro/dolphin-emu/Sys", "bigforlinx-dolphin-sys")],
}

# (pattern in the emulator's output, reason code); the first match wins
RULES: tuple[tuple[re.Pattern, str], ...] = tuple((re.compile(p, re.IGNORECASE), code) for p, code in (
    (r"codehandler\.bin missing|dolphin-emu[/\\]Sys", "core-files"),
    (r"Requesting OpenGL context, but RetroArch is compiled against OpenGLES", "gl-desktop"),
    (r"(failed to (open|load)|couldn'?t load|could not load) libretro core", "core-missing"),
    ((r"\b(bios|firmware|bootrom|kickstart|system rom)\b[^\n]{0,60}\b(not found|missing|could not|couldn'?t|"
     r"not present|required|unable)\b|\b(missing|no)\b[^\n]{0,20}\b(bios|firmware)\b"), "bios"),
    (r"out of memory|cannot allocate memory|std::bad_alloc", "memory"),
    (r"input/output error|\bI/O error\b", "io"),
    (r"failed to (init|initialize|create)[^\n]{0,30}(video|vulkan|gl context|egl)", "video"),
    ((r"failed to load content|could not read content|failed to load game|unsupported (rom|format|file)|"
     r"invalid (rom|header)|bad rom"), "load-failed"),
))

# Reasons that point at the setup, never at the game file
SETUP = frozenset({"core-files", "gl-desktop", "core-missing", "bios", "memory", "video", "emulator-missing"})


@dataclass
class Diagnosis:
    reason: str                               # a code reasons.repair_text turns into a sentence
    detail: str = ""                          # the log line that showed it
    actions: list[str] = field(default_factory=list)

    @property
    def setup(self) -> bool:
        return self.reason in SETUP


def system_dir() -> Path:
    from .library import GAMES_DIR
    return GAMES_DIR / "bios"                 # RetroArch's system_directory (bigforlinx.cfg)


def prepare_core_files(core: str, sysdir: Path | None = None) -> list[str]:
    """Link the packaged data files a core needs into the system folder.
    Returns what is still missing (the package that provides it)."""
    missing = []
    base = sysdir or system_dir()
    for rel, source, package in CORE_FILES.get(core, []):
        target = base / rel
        if target.exists():
            continue
        if not Path(source).exists():
            missing.append(package)
            continue
        try:
            if target.is_symlink():               # a link to a source that moved
                target.unlink()
            target.parent.mkdir(parents=True, exist_ok=True)
            target.symlink_to(source)
        except OSError:
            missing.append(package)
    return missing


def scan_log(lines: list[str]) -> tuple[str, str]:
    """(reason code, the line that showed it) or ("", "")."""
    for line in lines:
        for pattern, code in RULES:
            if pattern.search(line):
                return code, line.strip()[:300]
    return "", ""


def game_files(path: Path) -> list[Path]:
    """The game's files: a .cue/.gdi/.m3u with its tracks."""
    real = Path(os.path.realpath(path))
    files = [real]
    if real.suffix.lower() in importer.SET_HEADS:
        files += importer.set_members(real)
    return files


def damage(path: Path, platform: str) -> str:
    real = Path(os.path.realpath(path))
    it = importer.Item(real, platform, "folder",
                       importer.set_members(real) if real.suffix.lower() in importer.SET_HEADS else [])
    return importer.damage(it)


def diagnose(path: str, platform: str, code: int, seconds: float, user_quit: bool,
             log: list[str], emulators_available: int = 1) -> Diagnosis | None:
    """None when the game ran (or the player closed it); otherwise why not."""
    if user_quit:
        return None                           # the exit combo / the launcher asked it to close
    p = Path(path)
    if not os.path.exists(path):
        return _with_actions(Diagnosis("device-gone"), p, platform, emulators_available)
    reason, line = scan_log(log)
    if reason and seconds >= 60:
        return None                           # a warning, but it played (a core with its own BIOS replacement)
    if not reason:
        if seconds >= 20:
            return None                       # it ran; the player left from the emulator's menu
        if code == -1:
            reason = "crashed"
        elif code != 0:
            reason = "failed"
        elif seconds < 5:
            reason = "failed"                 # gone in seconds without a word: it never started
        else:
            return None
    if reason in ("load-failed", "failed", "crashed", "io"):
        broken = damage(p, platform)
        if broken:
            reason, line = "damaged:" + broken, line or broken
    return _with_actions(Diagnosis(reason, line), p, platform, emulators_available)


def _with_actions(d: Diagnosis, path: Path, platform: str, emulators_available: int) -> Diagnosis:
    """Only the answers that apply, the likely fix first; destructive ones last."""
    code = d.reason.split(":", 1)[0]
    actions: list[str] = []
    if code == "core-files":
        actions.append("fix")
    if code != "device-gone":
        actions.append("retry")
    if emulators_available > 1 and code in ("gl-desktop", "load-failed", "crashed", "failed", "video", "core-files"):
        actions.append("other")
    actions += ["details", "keep"]
    if code != "device-gone":
        actions.append("hide")
        if code not in SETUP:                 # never offer to bin a good file for a setup problem
            actions += ["trash", "delete"]
    d.actions = actions
    return d


def other_emulator(platform: str, current: str) -> systems.Emulator | None:
    emus = systems.BY_ID[platform].available_emulators()
    ids = [e.id for e in emus]
    if current in ids and len(ids) > 1:
        return emus[(ids.index(current) + 1) % len(emus)]
    return next((e for e in emus if e.id != current), None)
