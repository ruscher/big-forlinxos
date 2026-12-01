# SPDX-License-Identifier: GPL-3.0-or-later
"""Game controller navigation for the launcher (Linux evdev).

xpad, hid-playstation, hid-nintendo and generic HID gamepads all report the
standard Linux gamepad codes (BTN_SOUTH, ABS_HAT0X, ...), so no per-model
mapping is needed for navigation. Events become key presses delivered to the
focused QML item, so keyboard, remote and controller share one code path.

While a game runs the launcher ignores the pad, except for the exit combo:
START alone held for 3 s, SELECT + START held for 1 s, or the HOME/guide
button held for 1 s. START alone is the one every client has: an Xbox
streaming the board keeps the guide button for itself and opens Moonlight's
menu on SELECT.
"""
from __future__ import annotations

import threading
import time

from PySide6.QtCore import Property, QObject, Qt, QTimer, Signal, Slot

try:
    import evdev
    from evdev import ecodes as E
except ImportError:  # development hosts without python-evdev
    evdev = None
    E = None

AXIS_THRESHOLD = 0.6
REPEAT_DELAY, REPEAT_RATE = 0.40, 0.11
COMBO_HOLD, START_HOLD = 1.0, 3.0      # seconds


def is_gamepad(keys) -> bool:
    """Gamepad buttons and no letter keys: virtual keyboards (Sunshine's
    libvirtualhid, uinput tools) announce every key code, BTN_SOUTH included.
    Generic USB pads (DragonRise and the like) report BTN_TRIGGER.. instead
    of BTN_SOUTH..: they count too."""
    keys = set(keys)
    if E.BTN_SOUTH not in keys and E.BTN_GAMEPAD not in keys and E.BTN_TRIGGER not in keys:
        return False
    return not (E.KEY_A in keys and E.KEY_SPACE in keys)


def display_names(devices) -> list[str]:
    """Controller names for the user. A controller with a mapping is read
    through its virtual Xbox 360 twin (padmapd, phys "bigforlinx-padmap/<the
    real one's phys>"): the twin is shown with the real name, once."""
    devices = list(devices)
    by_phys = {d.phys: d for d in devices if d.phys and not d.phys.startswith("bigforlinx-padmap/")}
    names, hidden = [], set()
    for d in devices:
        if (d.phys or "").startswith("bigforlinx-padmap/"):
            real = next((r for p, r in by_phys.items() if p.startswith(d.phys.split("/", 1)[1])), None)
            if real is not None:
                hidden.add(id(real))
                names.append(real.name)
                continue
        names.append(d.name)
    return [n for d, n in zip(devices, names) if id(d) not in hidden] if hidden else names


class GamepadInput(QObject):
    key = Signal(int)                # Qt.Key code
    exitCombo = Signal()             # request to close the running game
    devicesChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.game_running = False
        # Settings > Controllers reads the buttons itself (test, assistant)
        self.suspended = False
        # the controller that pressed a button last (the one that started a
        # game becomes player 1 in it: a phone streaming the console, a pad
        # plugged in later...)
        self.last_name = ""
        self.last_path = ""     # its event node: two streamed pads can share a name
        # event node -> when it was last used (Settings > Controllers tells
        # the virtual pads in use from the idle ones)
        self.last_input: dict[str, float] = {}
        self._devices: dict[str, evdev.InputDevice] = {}
        self._names: list[str] = []
        self._held: dict[int, float] = {}
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._dir_state: dict[str, int] = {}
        self._next_repeat: dict[int, float] = {}
        if evdev is None:
            print("[gamepad] python-evdev not available: controller navigation disabled", flush=True)
            return
        self._scan_timer = QTimer(self)
        self._scan_timer.setInterval(2000)
        self._scan_timer.timeout.connect(self.rescan)
        self._scan_timer.start()
        self.rescan()
        threading.Thread(target=self._loop, name="gamepad", daemon=True).start()

    def _get_names(self) -> list[str]:
        return list(self._names)

    names = Property("QStringList", _get_names, notify=devicesChanged)

    @Slot()
    def rescan(self) -> None:
        if evdev is None:
            return
        present = set()
        for path in evdev.list_devices():
            present.add(path)
            if path in self._devices:
                continue
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            caps = dev.capabilities()
            keys = set(caps.get(E.EV_KEY, []))
            if not is_gamepad(keys):
                dev.close()
                continue
            with self._lock:
                self._devices[path] = dev
            print(f"[gamepad] connected: {dev.name} ({path})", flush=True)
        gone = [p for p in self._devices if p not in present]
        with self._lock:
            for p in gone:
                try:
                    self._devices.pop(p).close()
                except OSError:
                    pass
        names = sorted(display_names(self._devices.values()))
        if names != self._names:
            self._names = names
            self.devicesChanged.emit()

    # -- event loop (background thread) ----------------------------------
    def _loop(self) -> None:
        import select
        while not self._stop.is_set():
            with self._lock:
                devs = dict(self._devices)
            if not devs:
                time.sleep(0.5)
                continue
            try:
                r, _, _ = select.select(list(devs.values()), [], [], REPEAT_RATE)
            except (OSError, ValueError):
                time.sleep(0.2)
                continue
            for dev in r:
                try:
                    for ev in dev.read():
                        self._handle(dev, ev)
                except BlockingIOError:
                    continue
                except OSError:
                    # unplugged (ENODEV): a dead fd stays "readable" forever and
                    # would spin this loop at 100% CPU; drop it, rescan re-adds
                    self._drop(dev)
            self._repeat()
            self._check_combo()

    def _drop(self, dev) -> None:
        with self._lock:
            for path, d in list(self._devices.items()):
                if d is dev:
                    del self._devices[path]
        try:
            dev.close()
        except OSError:
            pass
        print(f"[gamepad] lost: {getattr(dev, 'name', '?')}", flush=True)

    def _emit_key(self, qt_key: int) -> None:
        if not self.game_running and not self.suspended:
            self.key.emit(qt_key)

    def _handle(self, dev, ev) -> None:
        if ev.type == E.EV_KEY:
            if ev.value == 1:
                self.last_name = getattr(dev, "name", "")
                self.last_path = getattr(dev, "path", "")
                self.last_input[self.last_path] = time.time()
                self._held[ev.code] = time.monotonic()
                k = BUTTONS.get(ev.code)
                if k:
                    self._emit_key(k)
                    if ev.code in DPAD_BUTTONS:
                        self._next_repeat[k] = time.monotonic() + REPEAT_DELAY
            elif ev.value == 0:
                self._held.pop(ev.code, None)
                k = BUTTONS.get(ev.code)
                if k:
                    self._next_repeat.pop(k, None)
        elif ev.type == E.EV_ABS and ev.code in AXES:
            info = dev.absinfo(ev.code)
            span = (info.max - info.min) / 2 or 1
            center = (info.max + info.min) / 2
            norm = (ev.value - center) / span
            name, neg, pos = AXES[ev.code]
            state = -1 if norm < -AXIS_THRESHOLD else (1 if norm > AXIS_THRESHOLD else 0)
            if ev.code in (E.ABS_HAT0X, E.ABS_HAT0Y):
                state = max(-1, min(1, ev.value))
            if state != self._dir_state.get(name, 0):
                old = self._dir_state.get(name, 0)
                if old:
                    self._next_repeat.pop(neg if old < 0 else pos, None)
                self._dir_state[name] = state
                if state:
                    self.last_input[getattr(dev, "path", "")] = time.time()
                    k = neg if state < 0 else pos
                    self._emit_key(k)
                    self._next_repeat[k] = time.monotonic() + REPEAT_DELAY

    def _repeat(self) -> None:
        now = time.monotonic()
        for k, t in list(self._next_repeat.items()):
            if now >= t:
                self._emit_key(k)
                self._next_repeat[k] = now + REPEAT_RATE

    def _check_combo(self) -> None:
        if not self.game_running:
            return
        now = time.monotonic()
        held = self._held
        combo = any(a in held and b in held and now - max(held[a], held[b]) > COMBO_HOLD
                    for a, b in ((E.BTN_SELECT, E.BTN_START), (E.BTN_BASE3, E.BTN_BASE4)))  # generic pads
        home = E.BTN_MODE in held and now - held[E.BTN_MODE] > COMBO_HOLD
        start = any(b in held and now - held[b] > START_HOLD
                    for b in (E.BTN_START, E.BTN_BASE4))              # BASE4: a generic pad's START
        if combo or home or start:
            self._held.clear()
            self.exitCombo.emit()

    def shutdown(self) -> None:
        self._stop.set()


if E is not None:
    BUTTONS = {
        E.BTN_SOUTH: Qt.Key.Key_Return,      # A / Cross: select
        E.BTN_EAST: Qt.Key.Key_Escape,       # B / Circle: back
        E.BTN_NORTH: Qt.Key.Key_F3,          # X/Y (north): search
        E.BTN_WEST: Qt.Key.Key_F2,           # Y/X (west): favourite / options
        E.BTN_TL: Qt.Key.Key_PageUp,         # LB: previous section
        E.BTN_TR: Qt.Key.Key_PageDown,       # RB: next section
        E.BTN_START: Qt.Key.Key_Menu,        # Start: quick menu
        E.BTN_SELECT: Qt.Key.Key_F1,         # Select: help
        E.BTN_MODE: Qt.Key.Key_Home,         # Guide/PS/Home: home
        E.BTN_DPAD_UP: Qt.Key.Key_Up,
        E.BTN_DPAD_DOWN: Qt.Key.Key_Down,
        E.BTN_DPAD_LEFT: Qt.Key.Key_Left,
        E.BTN_DPAD_RIGHT: Qt.Key.Key_Right,
    }
    # Generic USB pads: the layout most of them share (SDL's database for the
    # DragonRise family): button 3 A, 2 B, 4 X, 1 Y, 9 Select, 10 Start.
    # Settings > Controllers maps any other layout exactly.
    BUTTONS.update({
        E.BTN_THUMB2: Qt.Key.Key_Return,     # 0x122
        E.BTN_THUMB: Qt.Key.Key_Escape,      # 0x121
        E.BTN_TOP: Qt.Key.Key_F3,            # 0x123
        E.BTN_TRIGGER: Qt.Key.Key_F2,        # 0x120
        E.BTN_TOP2: Qt.Key.Key_PageUp,       # 0x124
        E.BTN_PINKIE: Qt.Key.Key_PageDown,   # 0x125
        E.BTN_BASE3: Qt.Key.Key_F1,          # 0x128
        E.BTN_BASE4: Qt.Key.Key_Menu,        # 0x129
    })
    DPAD_BUTTONS = {E.BTN_DPAD_UP, E.BTN_DPAD_DOWN, E.BTN_DPAD_LEFT, E.BTN_DPAD_RIGHT}
    AXES = {
        E.ABS_X: ("lx", Qt.Key.Key_Left, Qt.Key.Key_Right),
        E.ABS_Y: ("ly", Qt.Key.Key_Up, Qt.Key.Key_Down),
        E.ABS_HAT0X: ("hx", Qt.Key.Key_Left, Qt.Key.Key_Right),
        E.ABS_HAT0Y: ("hy", Qt.Key.Key_Up, Qt.Key.Key_Down),
    }
else:
    BUTTONS, DPAD_BUTTONS, AXES = {}, set(), {}
