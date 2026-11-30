# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings the launcher keeps in the standalone emulators' own files, set
right before a game starts (only the keys below: everything else the user
changed in the emulator stays as it is).

- Leaving a game goes back to Big ForlinxOS, never to the emulator's own
  menu. RetroArch does it through /usr/share/bigforlinx/retroarch/
  bigforlinx.cfg (quit_on_close_content); PPSSPP through its ppsspp.ini.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
PPSSPP_INI = CONFIG / "ppsspp" / "PSP" / "SYSTEM" / "ppsspp.ini"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "bigforlinx"

# emulator id -> (file, {section: {key: value}})
SETTINGS: dict[str, tuple[Path, dict[str, dict[str, str]]]] = {
    # "Exit to menu" in the pause menu quits PPSSPP: back to the launcher
    "ppsspp": (PPSSPP_INI, {"General": {"PauseMenuExitsEmulator": "True"}}),
}


def set_ini(text: str, values: dict[str, dict[str, str]]) -> str:
    """The INI text with these keys set; other lines, comments and order kept."""
    lines = text.splitlines()
    for section, keys in values.items():
        pending = dict(keys)
        start = next((i for i, ln in enumerate(lines) if ln.strip() == f"[{section}]"), None)
        if start is None:
            if lines and lines[-1].strip():
                lines.append("")
            lines.append(f"[{section}]")
            lines += [f"{k} = {v}" for k, v in pending.items()]
            continue
        end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
        for i in range(start + 1, end):
            m = re.match(r"\s*([^=;#\s][^=]*?)\s*=", lines[i])
            if m and m.group(1) in pending:
                lines[i] = f"{m.group(1)} = {pending.pop(m.group(1))}"
        # new keys right after the section's last setting
        last = end
        while last > start + 1 and not lines[last - 1].strip():
            last -= 1
        lines[last:last] = [f"{k} = {v}" for k, v in pending.items()]
    return "\n".join(lines) + "\n"


def prepare(emulator_id: str) -> None:
    """Apply the launcher's settings for this emulator (no error is fatal:
    the game starts anyway)."""
    entry = SETTINGS.get(emulator_id)
    if not entry:
        return
    path, values = entry
    try:
        old = path.read_text(errors="replace") if path.is_file() else ""
        new = set_ini(old, values)
        if new == old:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".bf.")
        with os.fdopen(fd, "w") as fh:
            fh.write(new)
        os.replace(tmp, path)
    except OSError as e:
        print(f"[emuconfig] {emulator_id}: {e}", flush=True)


def retroarch_player1(device_name: str, runtime: Path | None = None) -> Path | None:
    """A RetroArch config fragment giving player 1 to this controller (its
    evdev name), for --appendconfig. "Preferred", not "reserved": with that
    controller gone, player 1 falls back to the next one."""
    if not device_name or '"' in device_name:
        return None
    path = (runtime or RUNTIME) / "retroarch-player1.cfg"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'input_player1_reserved_device = "{device_name}"\n'
                        'input_player1_device_reservation_type = "1"\n')
    except OSError as e:
        print(f"[emuconfig] player 1: {e}", flush=True)
        return None
    return path
