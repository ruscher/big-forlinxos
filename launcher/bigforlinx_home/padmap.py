# SPDX-License-Identifier: GPL-3.0-or-later
"""Controller mapping: one layout for every emulator.

A controller with a saved mapping is taken over by padmapd (grabbed, so no
one else reads it) and replaced by a virtual Xbox 360 controller that sends
the mapped buttons. Every emulator already knows the Xbox 360 controller
(RetroArch's autoconfig, SDL's database, PPSSPP, Moonlight), so one mapping
made in Settings > Controllers works in all of them. Controllers without a
mapping are left alone.

This module is the logic shared by the daemon and the Settings page, with
no evdev import (testable anywhere): the targets, the mapping files, the
translation of a controller's events (Mapper) and the detection of what the
user pressed in the setup assistant (Capture).

A source is what the physical controller sends:
  {"t": "key", "c": code}                       a button
  {"t": "abs", "c": code, "d": +1|-1, "r": rest} an axis pushed one way from
                                                 rest (d-pad hats, triggers,
                                                 buttons on axes)
  {"t": "abs", "c": code, "d": +1|-1}            a whole stick axis (d = -1:
                                                 inverted), for lx/ly/rx/ry
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path

# linux/input-event-codes.h (stable kernel ABI)
EV_SYN, EV_KEY, EV_ABS, EV_FF = 0x00, 0x01, 0x03, 0x15
SYN_REPORT = 0
BTN_SOUTH, BTN_EAST, BTN_C, BTN_NORTH, BTN_WEST, BTN_Z = 0x130, 0x131, 0x132, 0x133, 0x134, 0x135
BTN_TL, BTN_TR, BTN_TL2, BTN_TR2 = 0x136, 0x137, 0x138, 0x139
BTN_SELECT, BTN_START, BTN_MODE, BTN_THUMBL, BTN_THUMBR = 0x13A, 0x13B, 0x13C, 0x13D, 0x13E
BTN_DPAD_UP, BTN_DPAD_DOWN, BTN_DPAD_LEFT, BTN_DPAD_RIGHT = 0x220, 0x221, 0x222, 0x223
ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ = 0x00, 0x01, 0x02, 0x03, 0x04, 0x05
ABS_GAS, ABS_BRAKE, ABS_HAT0X, ABS_HAT0Y = 0x09, 0x0A, 0x10, 0x11

# The virtual controller: exactly what the kernel's xpad driver reports for
# an Xbox 360 pad (same codes, same order, same ranges), so every profile
# made for it applies. xpad sends the X button as BTN_X (= BTN_NORTH) and Y
# as BTN_Y (= BTN_WEST); the launcher's navigation follows the same codes.
VIRTUAL_NAME = "Microsoft X-Box 360 pad"
VIRTUAL_VENDOR, VIRTUAL_PRODUCT, VIRTUAL_VERSION = 0x045E, 0x028E, 0x0114
VIRTUAL_PHYS = "bigforlinx-padmap"
VIRTUAL_KEYS = (BTN_SOUTH, BTN_EAST, BTN_NORTH, BTN_WEST, BTN_TL, BTN_TR,
                BTN_SELECT, BTN_START, BTN_MODE, BTN_THUMBL, BTN_THUMBR)
STICK_MIN, STICK_MAX, TRIGGER_MAX = -32768, 32767, 255
# (code, min, max, fuzz, flat) - as xpad
VIRTUAL_ABS = ((ABS_X, STICK_MIN, STICK_MAX, 16, 128), (ABS_Y, STICK_MIN, STICK_MAX, 16, 128),
               (ABS_Z, 0, TRIGGER_MAX, 0, 0), (ABS_RX, STICK_MIN, STICK_MAX, 16, 128),
               (ABS_RY, STICK_MIN, STICK_MAX, 16, 128), (ABS_RZ, 0, TRIGGER_MAX, 0, 0),
               (ABS_HAT0X, -1, 1, 0, 0), (ABS_HAT0Y, -1, 1, 0, 0))

# The setup assistant's order. kind: button | dpad | trigger | axis
TARGETS: tuple[tuple[str, str], ...] = (
    ("a", "button"), ("b", "button"), ("x", "button"), ("y", "button"),
    ("dpup", "dpad"), ("dpdown", "dpad"), ("dpleft", "dpad"), ("dpright", "dpad"),
    ("lb", "button"), ("rb", "button"), ("lt", "trigger"), ("rt", "trigger"),
    ("back", "button"), ("start", "button"), ("guide", "button"),
    ("ls", "button"), ("rs", "button"),
    ("lx", "axis"), ("ly", "axis"), ("rx", "axis"), ("ry", "axis"),
)
KIND = dict(TARGETS)
BUTTON_OUT = {"a": BTN_SOUTH, "b": BTN_EAST, "x": BTN_NORTH, "y": BTN_WEST, "lb": BTN_TL, "rb": BTN_TR,
              "back": BTN_SELECT, "start": BTN_START, "guide": BTN_MODE, "ls": BTN_THUMBL, "rs": BTN_THUMBR}
DPAD_OUT = {"dpup": (ABS_HAT0Y, -1), "dpdown": (ABS_HAT0Y, 1), "dpleft": (ABS_HAT0X, -1), "dpright": (ABS_HAT0X, 1)}
TRIGGER_OUT = {"lt": ABS_Z, "rt": ABS_RZ}
AXIS_OUT = {"lx": ABS_X, "ly": ABS_Y, "rx": ABS_RX, "ry": ABS_RY}

PRESS, RELEASE = 0.5, 0.35          # an axis used as a button: hysteresis
CAPTURE = 0.6                       # the assistant: how far counts as "pushed"

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "bigforlinx" / "controllers"
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "bigforlinx"
PAUSE = RUNTIME / "padmap.pause"    # the Settings page reads controllers raw
PAUSE_STALE = 15                    # seconds: a pause not refreshed is over


# ---- identity and files -------------------------------------------------------
def device_key(vendor: int, product: int, name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48] or "controller"
    return f"{vendor:04x}-{product:04x}-{slug}"


def is_virtual(name: str, phys: str) -> bool:
    """Ours, or a remote player's (Sunshine): never mapped again."""
    return phys.startswith(VIRTUAL_PHYS) or "Sunshine" in name or "libvirtualhid" in name


UDEV_REFRESH = Path("/run/bigforlinx-padmap")   # bigforlinx-padmap-udev.path watches it


def hidden_from_games(name: str, phys: str, vendor: int, product: int,
                      config: Path | None) -> bool:
    """A controller bigforlinx-padmap takes over (a mapping is saved for it in
    the config folder of the user on the seat, whose padmapd grabs it): games
    must not count it as a joystick.

    padmapd grabs it and games get the virtual Xbox 360 controller instead,
    but RetroArch and SDL list joysticks from udev and kept the grabbed one:
    a dead pad on a port of its own (player 2), the real one on the next
    (player 3: no one in a two-player game). 75-bigforlinx-padmap.rules asks
    this through /usr/lib/bigforlinx/padmap-hidden. No user on the seat
    (config None): nothing is grabbed, nothing is hidden."""
    if config is None or is_virtual(name, phys):
        return False
    return load_mapping(device_key(vendor, product, name), config) is not None


def request_udev_refresh(folder: Path = UDEV_REFRESH) -> bool:
    """Ask udev to look at the controllers again (padmapd started, a mapping
    was saved or deleted): a controller already plugged in is hidden from
    games, or shown again, without a replug. The system unit
    bigforlinx-padmap-udev watches this folder; only root can trigger udev."""
    try:
        (folder / f"user-{os.getuid()}").write_text(f"{time.time():.3f}\n")
        return True
    except OSError:
        return False                     # not installed (development host)


def load_mapping(key: str, config: Path = CONFIG) -> dict | None:
    try:
        data = json.loads((config / f"{key}.json").read_text())
        m = data.get("map")
        return {t: s for t, s in m.items() if t in KIND and isinstance(s, dict)} if isinstance(m, dict) else None
    except (OSError, ValueError, AttributeError):
        return None


def save_mapping(key: str, name: str, mapping: dict, config: Path = CONFIG) -> Path:
    config.mkdir(parents=True, exist_ok=True)
    path = config / f"{key}.json"
    fd, tmp = tempfile.mkstemp(dir=config, prefix=".map.")
    with os.fdopen(fd, "w") as fh:
        json.dump({"name": name, "saved": int(time.time()), "map": mapping}, fh, indent=1, sort_keys=True)
    os.replace(tmp, path)
    return path


def delete_mapping(key: str, config: Path = CONFIG) -> None:
    try:
        (config / f"{key}.json").unlink()
    except FileNotFoundError:
        pass


def saved_mappings(config: Path = CONFIG) -> list[tuple[str, str, int]]:
    """(key, controller name, saved at) of every saved mapping, newest first."""
    out = []
    try:
        files = list(config.glob("*.json"))
    except OSError:
        return []
    for f in files:
        try:
            data = json.loads(f.read_text())
            out.append((f.stem, str(data.get("name") or f.stem), int(data.get("saved") or f.stat().st_mtime)))
        except (OSError, ValueError, TypeError, AttributeError):
            continue
    return sorted(out, key=lambda t: -t[2])


def config_stamp(config: Path = CONFIG) -> tuple:
    """Changes whenever a mapping is saved or deleted."""
    try:
        return tuple(sorted((p.name, p.stat().st_mtime_ns) for p in config.glob("*.json")))
    except OSError:
        return ()


def paused(now: float | None = None, pause: Path = PAUSE) -> bool:
    try:
        return (now if now is not None else time.time()) - pause.stat().st_mtime < PAUSE_STALE
    except OSError:
        return False


# ---- defaults -------------------------------------------------------------------
def default_mapping(keys: set[int], absinfo: dict[int, tuple[int, int]]) -> dict:
    """What a controller means without a saved mapping: the Linux gamepad
    codes (xpad, hid-playstation, hid-nintendo...). Shown by the test screen
    and used as the assistant's starting point."""
    m: dict[str, dict] = {}
    for target, code in (("a", BTN_SOUTH), ("b", BTN_EAST), ("x", BTN_NORTH), ("y", BTN_WEST),
                         ("lb", BTN_TL), ("rb", BTN_TR), ("back", BTN_SELECT), ("start", BTN_START),
                         ("guide", BTN_MODE), ("ls", BTN_THUMBL), ("rs", BTN_THUMBR),
                         ("dpup", BTN_DPAD_UP), ("dpdown", BTN_DPAD_DOWN),
                         ("dpleft", BTN_DPAD_LEFT), ("dpright", BTN_DPAD_RIGHT)):
        if code in keys:
            m[target] = {"t": "key", "c": code}
    if ABS_HAT0X in absinfo and ABS_HAT0Y in absinfo:
        for target, (code, d) in DPAD_OUT.items():
            m.setdefault(target, {"t": "abs", "c": code, "d": d, "r": 0})
    m["lx"] = {"t": "abs", "c": ABS_X, "d": 1} if ABS_X in absinfo else None
    m["ly"] = {"t": "abs", "c": ABS_Y, "d": 1} if ABS_Y in absinfo else None
    if ABS_RX in absinfo and ABS_RY in absinfo:
        m["rx"], m["ry"] = {"t": "abs", "c": ABS_RX, "d": 1}, {"t": "abs", "c": ABS_RY, "d": 1}
        triggers = ((ABS_Z, ABS_RZ), (ABS_BRAKE, ABS_GAS))
    else:                                      # generic HID pads: Z/RZ is the right stick
        if ABS_Z in absinfo and ABS_RZ in absinfo:
            m["rx"], m["ry"] = {"t": "abs", "c": ABS_Z, "d": 1}, {"t": "abs", "c": ABS_RZ, "d": 1}
        triggers = ((ABS_BRAKE, ABS_GAS),)
    for lt, rt in triggers:
        if lt in absinfo and rt in absinfo:
            m["lt"] = {"t": "abs", "c": lt, "d": 1, "r": absinfo[lt][0]}
            m["rt"] = {"t": "abs", "c": rt, "d": 1, "r": absinfo[rt][0]}
            break
    else:
        if BTN_TL2 in keys and BTN_TR2 in keys:
            m["lt"], m["rt"] = {"t": "key", "c": BTN_TL2}, {"t": "key", "c": BTN_TR2}
    return {t: s for t, s in m.items() if s}


# ---- translation ------------------------------------------------------------------
def _half(src: dict, value: int, absinfo: dict) -> float:
    """0..1: how far an axis is pushed in the source's direction from rest."""
    lo, hi = absinfo.get(src["c"], (-1, 1))
    rest = src.get("r", (lo + hi) / 2)
    span = (hi - rest) if src["d"] > 0 else (rest - lo)
    if span <= 0:
        return 0.0
    return max(0.0, min(1.0, (value - rest) * src["d"] / span))


def _full(src: dict, value: int, absinfo: dict) -> float:
    """-1..1: a whole stick axis, centered, with its direction."""
    lo, hi = absinfo.get(src["c"], (-1, 1))
    half = (hi - lo) / 2 or 1
    return max(-1.0, min(1.0, (value - (lo + hi) / 2) / half * src.get("d", 1)))


class Mapper:
    """A physical controller's events -> the virtual controller's events.
    Also keeps every target's value (the test screen draws them)."""

    def __init__(self, mapping: dict, absinfo: dict[int, tuple[int, int]]):
        self.absinfo = absinfo
        self.routes: dict[tuple[int, int], list[tuple[str, dict]]] = {}
        for target, src in mapping.items():
            if target not in KIND or not src:
                continue
            etype = EV_KEY if src.get("t") == "key" else EV_ABS
            self.routes.setdefault((etype, int(src["c"])), []).append((target, src))
        # target -> value: buttons/dpad 0|1, triggers 0..1, axes -1..1
        self.values: dict[str, float] = {t: 0.0 for t, _ in TARGETS}
        self._out: dict[tuple[int, int], int] = {}      # last value written per output

    def feed(self, etype: int, code: int, value: int) -> list[tuple[int, int, int]]:
        """The virtual events to write for one physical event (no SYN)."""
        routes = self.routes.get((etype, code))
        if not routes or (etype == EV_KEY and value == 2):        # key repeat: nothing new
            return []
        out: list[tuple[int, int, int]] = []
        for target, src in routes:
            kind = KIND[target]
            old = self.values[target]
            if kind == "axis":
                new = _full(src, value, self.absinfo) if etype == EV_ABS else old
            elif etype == EV_KEY:
                new = 1.0 if value else 0.0
            elif kind == "trigger":
                new = _half(src, value, self.absinfo)
            else:                              # an axis as a button: with hysteresis
                f = _half(src, value, self.absinfo)
                new = 1.0 if (f > PRESS or (old and f > RELEASE)) else 0.0
            self.values[target] = new
            out += self._emit(target)
        return out

    def _emit(self, target: str) -> list[tuple[int, int, int]]:
        kind, v = KIND[target], self.values[target]
        if kind == "button":
            ev = (EV_KEY, BUTTON_OUT[target], int(v))
        elif kind == "dpad":
            code = DPAD_OUT[target][0]
            neg, pos = ("dpup", "dpdown") if code == ABS_HAT0Y else ("dpleft", "dpright")
            ev = (EV_ABS, code, int(self.values[pos]) - int(self.values[neg]))
        elif kind == "trigger":
            ev = (EV_ABS, TRIGGER_OUT[target], round(v * TRIGGER_MAX))
        else:
            ev = (EV_ABS, AXIS_OUT[target], round(v * STICK_MAX) if v >= 0 else round(v * -STICK_MIN))
        if self._out.get(ev[:2]) == ev[2]:
            return []
        self._out[ev[:2]] = ev[2]
        return [ev]


# ---- the setup assistant ------------------------------------------------------------
class Capture:
    """Finds the button or axis the user pushes for one target."""

    def __init__(self, absinfo: dict[int, tuple[int, int]]):
        self.absinfo = absinfo
        self.rest: dict[int, int] = {}
        self.keys_down: set[int] = set()
        self.pushed: set[int] = set()

    def start(self, abs_values: dict[int, int]) -> None:
        """A new step: the axes' current values are their rest."""
        self.rest = dict(abs_values)
        self.pushed.clear()

    def _frac(self, code: int, value: int) -> tuple[float, int]:
        lo, hi = self.absinfo.get(code, (-1, 1))
        rest = self.rest.get(code, (lo + hi) // 2)
        if value >= rest:
            span = hi - rest
            return ((value - rest) / span if span > 0 else 0.0), 1
        span = rest - lo
        return ((rest - value) / span if span > 0 else 0.0), -1

    def feed(self, etype: int, code: int, value: int, kind: str) -> dict | None:
        """The source for this event, when it is a clear press/push."""
        if etype == EV_KEY:
            if value == 1:
                self.keys_down.add(code)
                if kind != "axis":
                    return {"t": "key", "c": code}
            elif value == 0:
                self.keys_down.discard(code)
            return None
        if etype != EV_ABS:
            return None
        f, d = self._frac(code, value)
        if f < CAPTURE:
            if f < 0.25:
                self.pushed.discard(code)
            return None
        if code in self.pushed:
            return None
        self.pushed.add(code)
        if kind == "axis":
            return {"t": "abs", "c": code, "d": d}
        return {"t": "abs", "c": code, "d": d, "r": self.rest.get(code, sum(self.absinfo.get(code, (0, 0))) // 2)}

    def idle(self) -> bool:
        """Everything released: the next step may start."""
        return not self.keys_down and not self.pushed


def same_source(a: dict | None, b: dict | None) -> bool:
    return bool(a and b) and a.get("t") == b.get("t") and a.get("c") == b.get("c") and \
        (a.get("t") == "key" or a.get("d") == b.get("d"))
