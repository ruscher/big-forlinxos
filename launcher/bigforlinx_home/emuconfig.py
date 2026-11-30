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
ARMSX2_INI = CONFIG / "ARMSX2" / "inis" / "PCSX2.ini"   # its own folder, PCSX2's file
BIOS_DIR = Path.home() / "Jogos" / "bios"
PS2_BIOS_SIZE = 4 * 1024 * 1024
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "bigforlinx"

# emulator id -> (file, {section: {key: value}})
SETTINGS: dict[str, tuple[Path, dict[str, dict[str, str]]]] = {
    # "Exit to menu" in the pause menu quits PPSSPP: back to the launcher
    "ppsspp": (PPSSPP_INI, {"General": {"PauseMenuExitsEmulator": "True"}}),
    # ARMSX2 on the Mali-G52: Vulkan (PanVK; its OpenGL needs desktop GL 3.3),
    # native resolution, the VU1 on its own thread (MTVU, 4 big cores), no
    # BIOS animation, and the user's BIOS folder. The BIOS file is chosen at
    # launch (prepare), with both pads (pad_bindings); EmuCore/GS Renderer 14 = Vulkan.
    "armsx2": (ARMSX2_INI, {
        "Folders": {"Bios": str(BIOS_DIR)},
        "EmuCore": {"EnableFastBoot": "true"},
        "EmuCore/Speedhacks": {"vuThread": "true"},
        "EmuCore/GS": {"Renderer": "14", "upscale_multiplier": "1", "VsyncEnable": "0"},
        "UI": {"ConfirmShutdown": "false"},
    }),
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


def pad_bindings(sdl_index: int) -> dict[str, str]:
    """A DualShock 2 on SDL controller N, by SDL's standard layout: every
    controller the launcher hands over (the virtual Xbox 360 of a mapping,
    Sunshine's remote pads, xpad/hid-playstation pads) is one. ARMSX2's
    default binds the keyboard only - a controller did nothing in games."""
    d = f"SDL-{sdl_index}/"
    return {"Type": "DualShock2",
            "Up": d + "DPadUp", "Down": d + "DPadDown", "Left": d + "DPadLeft", "Right": d + "DPadRight",
            "Cross": d + "FaceSouth", "Circle": d + "FaceEast", "Square": d + "FaceWest", "Triangle": d + "FaceNorth",
            "Select": d + "Back", "Start": d + "Start", "Analog": d + "Guide",
            "L1": d + "LeftShoulder", "R1": d + "RightShoulder",
            "L2": d + "+LeftTrigger", "R2": d + "+RightTrigger",
            "L3": d + "LeftStick", "R3": d + "RightStick",
            "LUp": d + "-LeftY", "LDown": d + "+LeftY", "LLeft": d + "-LeftX", "LRight": d + "+LeftX",
            "RUp": d + "-RightY", "RDown": d + "+RightY", "RLeft": d + "-RightX", "RRight": d + "+RightX",
            "LargeMotor": d + "LargeMotor", "SmallMotor": d + "SmallMotor"}


def ps2_bios(folder: Path | None = None) -> str:
    """The user's PS2 BIOS file name in the BIOS folder ("" when none): a
    4 MiB image, SCPH-named ones first (the project ships no BIOS)."""
    folder = folder or BIOS_DIR
    try:
        found = [f for f in folder.iterdir() if f.is_file() and f.stat().st_size == PS2_BIOS_SIZE
                 and f.suffix.lower() in (".bin", ".rom", "")]
    except OSError:
        return ""
    found.sort(key=lambda f: (not f.name.lower().startswith("scph"), f.name.lower()))
    return found[0].name if found else ""


def prepare(emulator_id: str) -> None:
    """Apply the launcher's settings for this emulator (no error is fatal:
    the game starts anyway)."""
    entry = SETTINGS.get(emulator_id)
    if not entry:
        return
    path, values = entry
    if emulator_id == "armsx2":
        values = {**values, "Filenames": {"BIOS": ps2_bios()}, "Pad1": pad_bindings(0), "Pad2": pad_bindings(1)}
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


RETROARCH_PLAYERS = 4      # input_max_users in bigforlinx.cfg


def _sysfs_ev_key(node: str) -> bool:
    """The device reports EV_KEY (RetroArch's udev driver skips it otherwise)."""
    try:
        caps = (Path("/sys/class/input") / Path(node).name / "device/capabilities/ev").read_text()
        return bool(int(caps.split()[-1], 16) & (1 << 1))
    except (OSError, ValueError, IndexError):
        return False


def _sysfs_name(node: str) -> str:
    try:
        return (Path("/sys/class/input") / Path(node).name / "device/name").read_text().strip()
    except OSError:
        return ""


def retroarch_pads() -> list[tuple[str, str]]:
    """The controllers RetroArch's udev driver takes at startup, in its port
    order: [(event node, name)]. It walks libudev's ID_INPUT_JOYSTICK list as
    libudev returns it (sorted by sysfs path, e.g. input63/event4 before
    input66/event12) and skips the nodes it cannot open or without buttons
    (input/drivers_joypad/udev_joypad.c, udev_joypad_init)."""
    import ctypes
    try:
        lib = ctypes.CDLL("libudev.so.1")
    except OSError:
        return []
    vp, cp = ctypes.c_void_p, ctypes.c_char_p
    for fn, args, res in (("udev_new", [], vp), ("udev_unref", [vp], vp),
                          ("udev_enumerate_new", [vp], vp), ("udev_enumerate_unref", [vp], vp),
                          ("udev_enumerate_add_match_property", [vp, cp, cp], ctypes.c_int),
                          ("udev_enumerate_add_match_subsystem", [vp, cp], ctypes.c_int),
                          ("udev_enumerate_scan_devices", [vp], ctypes.c_int),
                          ("udev_enumerate_get_list_entry", [vp], vp),
                          ("udev_list_entry_get_next", [vp], vp),
                          ("udev_list_entry_get_name", [vp], cp)):
        getattr(lib, fn).argtypes, getattr(lib, fn).restype = args, res
    udev = lib.udev_new()
    if not udev:
        return []
    pads = []
    en = lib.udev_enumerate_new(udev)
    try:
        lib.udev_enumerate_add_match_property(en, b"ID_INPUT_JOYSTICK", b"1")
        lib.udev_enumerate_add_match_subsystem(en, b"input")
        lib.udev_enumerate_scan_devices(en)
        entry = lib.udev_enumerate_get_list_entry(en)
        while entry:
            syspath = (lib.udev_list_entry_get_name(entry) or b"").decode(errors="replace")
            entry = lib.udev_list_entry_get_next(entry)
            leaf = syspath.rsplit("/", 1)[-1]
            if not leaf.startswith("event"):
                continue                      # inputNN parents, jsN: not pads to RetroArch
            node = "/dev/input/" + leaf
            if os.access(node, os.R_OK | os.W_OK) and _sysfs_ev_key(node):
                pads.append((node, _sysfs_name(node)))
    finally:
        lib.udev_enumerate_unref(en)
        lib.udev_unref(udev)
    return pads


def retroarch_player1(device_name: str, device_path: str = "",
                      runtime: Path | None = None,
                      pads: list[tuple[str, str]] | None = None) -> Path | None:
    """A RetroArch config fragment giving player 1 to this controller, for
    --appendconfig. Always written, so a choice RetroArch saved on an earlier
    exit never lingers.

    - Its name is unique: player 1 "preferred" for that name (not "reserved":
      with that controller gone, player 1 falls back to the next one), which
      also follows a controller plugged in after the game started.
    - Another pad has the same name (Sunshine keeps the virtual pad of a
      client that left, to resume it, beside the live client's): a name
      cannot tell them apart, and RetroArch gives it to the first one, the
      idle one. Player 1 is then pinned to the port of this very device,
      with no reservation (RetroArch keeps input_joypad_index as given).
    - Unknown controller: no reservation, ports in order."""
    if pads is None:
        pads = retroarch_pads() if device_path else []
    nodes = [n for n, _ in pads]
    twins = sum(1 for _, name in pads if name == device_name)
    ports = list(range(RETROARCH_PLAYERS))
    reserved = ""
    if device_path in nodes and twins > 1:
        k = nodes.index(device_path)
        ports = [k] + [i for i in range(max(RETROARCH_PLAYERS, k + 1)) if i != k][:RETROARCH_PLAYERS - 1]
    elif device_name and '"' not in device_name:
        reserved = device_name
    lines = [f'input_player1_reserved_device = "{reserved}"',
             f'input_player1_device_reservation_type = "{1 if reserved else 0}"']
    for player, port in enumerate(ports, 1):
        if player > 1:
            lines.append(f'input_player{player}_device_reservation_type = "0"')
        lines.append(f'input_player{player}_joypad_index = "{port}"')
    path = (runtime or RUNTIME) / "retroarch-player1.cfg"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n")
    except OSError as e:
        print(f"[emuconfig] player 1: {e}", flush=True)
        return None
    print(f"[emuconfig] player 1: {device_name or '-'} {device_path or ''} "
          f"{'reserved by name' if reserved else 'ports ' + str(ports)}", flush=True)
    return path
