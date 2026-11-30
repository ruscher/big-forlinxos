# SPDX-License-Identifier: GPL-3.0-or-later
"""Why something found on a storage device is not added to the library.

The importer reports reason codes ("code" or "code:argument"); the interface
turns them into sentences here (literal tr() strings, so the translation
tools find them)."""
from __future__ import annotations

from PySide6.QtCore import QCoreApplication

# The file itself is broken: it can never run, whatever the emulator. Only
# these are offered for removal (to the device's own trash).
DAMAGED = frozenset({"corrupt", "missing-files", "empty", "truncated", "unreadable"})


def tr(text: str) -> str:
    # pyside6-lupdate files module-level tr("...") calls under the empty context
    return QCoreApplication.translate("", text)


def code_of(reason: str) -> str:
    return reason.split(":", 1)[0]


def is_damaged(reason: str) -> bool:
    return code_of(reason) in DAMAGED


def reason_text(reason: str, platform_names: dict[str, str] | None = None) -> str:
    code, _, arg = reason.partition(":")
    if code == "mechanical":
        return tr("pinball or mechanical machine: MAME does not emulate it as a game")
    if code == "not-runnable":
        return tr("not a runnable machine in MAME")
    if code == "preliminary":
        return tr("MAME's emulation of this system is preliminary (not playable)")
    if code == "corrupt":
        return tr("damaged file or incomplete copy: copy it again")
    if code == "missing-files":
        return tr("files of this game are missing: %1").replace("%1", arg)
    if code == "empty":
        return tr("empty file (0 bytes): the copy failed")
    if code == "truncated":
        return tr("incomplete file: the copy was interrupted before the end")
    if code == "unreadable":
        return tr("the device could not read this file (damaged storage?)")
    if code == "windows":
        return tr("Windows program: it does not run on this system")
    if code == "linux-x86":
        return tr("program for PC processors (x86-64): it does not run on this board's ARM processor")
    if code == "linux-arm":
        return tr("Linux program, not a console game: install it from the Desktop mode")
    if code == "system":
        return tr("%1: no emulator for this system runs on this board").replace("%1", arg)
    if code == "packed":
        name = (platform_names or {}).get(arg, arg)
        return tr("compressed %1 disc: extract it (or convert it to .chd) and copy it again").replace("%1", name)
    if code == "unknown-set":
        return tr("not a set this MAME version knows (a set for another MAME version or for FBNeo?)")
    if code == "wrong-format":
        pid, _, ext = arg.partition(":")
        name = (platform_names or {}).get(pid, pid)
        return tr("not a %1 game format (%2)").replace("%1", name).replace("%2", ext or "?")
    return reason


def repair_text(reason: str) -> str:
    """Why a game did not start (repair.diagnose), in words for the player."""
    code, _, arg = reason.partition(":")
    if code == "device-gone":
        return tr("the storage device with this game is not connected")
    if code == "core-files":
        return tr("the emulator's own data files are missing (not the game's)")
    if code == "gl-desktop":
        return tr("this emulator needs desktop OpenGL, which this board does not have: try another emulator")
    if code == "core-missing":
        return tr("the emulator's files are missing or broken: reinstall it")
    if code == "bios":
        return tr("this console's BIOS is missing: copy it to Jogos/bios")
    if code == "memory":
        return tr("not enough memory for this game")
    if code == "io":
        return tr("the storage device could not be read (loose cable or damaged drive?)")
    if code == "video":
        return tr("the emulator could not start its video output")
    if code == "load-failed":
        return tr("the emulator could not open this file: try another emulator")
    if code == "crashed":
        return tr("the emulator closed unexpectedly")
    if code == "failed":
        return tr("the game closed right after starting")
    if code == "damaged":
        return reason_text(arg)
    return reason
