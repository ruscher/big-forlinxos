# SPDX-License-Identifier: GPL-3.0-or-later
"""bigforlinx-padmouse: the controller as mouse and keyboard.

    python -m bigforlinx_home.padmouse --profile desktop|browser

Every game controller moves a virtual mouse (uinput: works on Xorg and in
the Wayland game mode alike), clicks, scrolls and presses the keys a
desktop or a web browser needs, and opens an on-screen keyboard in the
style of the Steam Deck's:

desktop (Window Maker)       browser (Firefox in the game mode)
  left stick   pointer         left stick   pointer
  right stick  scroll          right stick  scroll
  A / RT       left click      A / RT       click
  B / LT       right click     LT           right click   B  page back
  X            keyboard        X            keyboard      SELECT  address bar
  Y            Enter           Y            Enter
  START        Esc             LB / RB      previous / next tab
  SELECT       applications menu (F12)
  LB / RB      previous / next window      R3  middle click
  HOME (or SELECT + START)  controller as mouse on/off (for games)

Signals (menus): SIGUSR1 turns the controller as mouse on/off, SIGUSR2 opens
the keyboard.

The keyboard types straight into the program on Xorg (its window never
takes the focus). The game mode's compositor (cage) gives every new window
the focus, so there the text is composed on the keyboard's screen first and
typed into the browser when it closes. Text goes through xdotool (Xorg) or
wtype (Wayland), which type any character in any keyboard layout; without
them, plain letters and digits through the virtual keyboard device.
"""
from __future__ import annotations

import argparse
import math
import os
import select
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

try:
    import evdev
    from evdev import UInput
    from evdev import ecodes as E
except ImportError:  # development hosts without python-evdev
    evdev = None
    E = None

MOUSE_NAME = "Big ForlinxOS Pad Mouse"
KEYBOARD_NAME = "Big ForlinxOS Pad Keyboard"
DEADZONE = 0.18
POINTER_SPEED = 1500.0          # px/s with the stick all the way (1080p)
POINTER_CURVE = 2.2             # small deflections move slowly: precise aiming
SCROLL_SPEED = 18.0             # wheel notches/s with the stick all the way
TICK = 0.008                    # s between pointer updates while a stick is moved
TRIGGER_ON, TRIGGER_OFF = 0.55, 0.35
TAP_MAX = 0.8                   # s: SELECT/START act on release when tapped (held = the exit combo)
NAV_DELAY, NAV_RATE = 0.40, 0.11

# evdev code -> button name (the launcher's names: gamepad.py BUTTONS)
if E is not None:
    BUTTONS = {
        E.BTN_SOUTH: "a", E.BTN_EAST: "b", E.BTN_NORTH: "x", E.BTN_WEST: "y",
        E.BTN_TL: "lb", E.BTN_TR: "rb", E.BTN_TL2: "lt", E.BTN_TR2: "rt",
        E.BTN_SELECT: "select", E.BTN_START: "start", E.BTN_MODE: "guide",
        E.BTN_THUMBL: "l3", E.BTN_THUMBR: "r3",
        E.BTN_DPAD_UP: "up", E.BTN_DPAD_DOWN: "down", E.BTN_DPAD_LEFT: "left", E.BTN_DPAD_RIGHT: "right",
        # generic USB pads (DragonRise family layout, as gamepad.py)
        E.BTN_THUMB2: "a", E.BTN_THUMB: "b", E.BTN_TOP: "x", E.BTN_TRIGGER: "y",
        E.BTN_TOP2: "lb", E.BTN_PINKIE: "rb", E.BTN_BASE: "lt", E.BTN_BASE2: "rt",
        E.BTN_BASE3: "select", E.BTN_BASE4: "start",
    }
    ARROWS = {"up": E.KEY_UP, "down": E.KEY_DOWN, "left": E.KEY_LEFT, "right": E.KEY_RIGHT}
else:
    BUTTONS, ARROWS = {}, {}

# what each button does: ("click", BTN) held like a mouse button; ("key", [keys])
# held like a key; ("tap", [keys]) pressed and released at once; ("keyboard",)
# opens/closes the on-screen keyboard; ("address",) the address bar + keyboard;
# ("toggle",) controller as mouse on/off
def profiles() -> dict[str, dict[str, tuple]]:
    if E is None:
        return {}
    common = {"a": ("click", E.BTN_LEFT), "rt": ("click", E.BTN_LEFT), "r3": ("click", E.BTN_MIDDLE),
              "x": ("keyboard",), "y": ("key", [E.KEY_ENTER]),
              **{d: ("key", [k]) for d, k in ARROWS.items()}}
    return {
        "desktop": {**common, "b": ("click", E.BTN_RIGHT), "lt": ("click", E.BTN_RIGHT),
                    "start": ("tap", [E.KEY_ESC]), "select": ("tap", [E.KEY_F12]),
                    "lb": ("tap", [E.KEY_LEFTALT, E.KEY_LEFTSHIFT, E.KEY_TAB]), "rb": ("tap", [E.KEY_LEFTALT, E.KEY_TAB]),
                    "guide": ("toggle",)},
        "browser": {**common, "lt": ("click", E.BTN_RIGHT), "b": ("tap", [E.KEY_LEFTALT, E.KEY_LEFT]),
                    "select": ("address",),
                    "lb": ("tap", [E.KEY_LEFTCTRL, E.KEY_PAGEUP]), "rb": ("tap", [E.KEY_LEFTCTRL, E.KEY_PAGEDOWN])},
    }


# Typing without xdotool/wtype: keys whose place is the same on US and
# Brazilian ABNT2 keyboards (the console's default layout)
def fallback_keys() -> dict[str, tuple[int, bool]]:
    if E is None:
        return {}
    out: dict[str, tuple[int, bool]] = {}
    for c in "abcdefghijklmnopqrstuvwxyz":
        k = getattr(E, f"KEY_{c.upper()}")
        out[c], out[c.upper()] = (k, False), (k, True)
    for i, c in enumerate("1234567890"):
        out[c] = (getattr(E, f"KEY_{c}"), False)
    out.update({" ": (E.KEY_SPACE, False), ".": (E.KEY_DOT, False), ",": (E.KEY_COMMA, False),
                "-": (E.KEY_MINUS, False), "_": (E.KEY_MINUS, True), "=": (E.KEY_EQUAL, False),
                "+": (E.KEY_EQUAL, True), "@": (E.KEY_2, True), "!": (E.KEY_1, True), "#": (E.KEY_3, True),
                "$": (E.KEY_4, True), "%": (E.KEY_5, True), "*": (E.KEY_8, True), "(": (E.KEY_9, True),
                ")": (E.KEY_0, True), "\n": (E.KEY_ENTER, False), "\t": (E.KEY_TAB, False)})
    return out


def on_wayland() -> bool:
    """The display this process really uses (not what the environment hints)."""
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.platformName().startswith("wayland")


def is_gamepad(keys) -> bool:
    """As gamepad.is_gamepad: pad buttons and no letter keys."""
    keys = set(keys)
    if E.BTN_SOUTH not in keys and E.BTN_GAMEPAD not in keys and E.BTN_TRIGGER not in keys:
        return False
    return not (E.KEY_A in keys and E.KEY_SPACE in keys)


def curve(x: float, y: float) -> tuple[float, float]:
    """A stick position (-1..1 each) through the dead zone and the speed curve:
    the direction kept, the length 0..1."""
    mag = math.hypot(x, y)
    if mag < DEADZONE:
        return 0.0, 0.0
    scaled = min(1.0, (mag - DEADZONE) / (1 - DEADZONE)) ** POINTER_CURVE
    return x / mag * scaled, y / mag * scaled


class Stick:
    """Axis state of one controller, normalised."""

    def __init__(self, dev) -> None:
        caps = dict(dev.capabilities().get(E.EV_ABS, []))
        self.info = {code: (i.min, i.max) for code, i in caps.items()}
        # generic pads have no RX/RY: their Z/RZ are the right stick, not triggers
        self.z_is_stick = E.ABS_RX not in self.info and E.ABS_Z in self.info
        self.v: dict[str, float] = {}

    def feed(self, code: int, value: int) -> tuple[str, float] | None:
        lo, hi = self.info.get(code, (0, 0))
        if hi == lo:
            return None
        names = {E.ABS_X: "lx", E.ABS_Y: "ly", E.ABS_RX: "rx", E.ABS_RY: "ry",
                 E.ABS_HAT0X: "hx", E.ABS_HAT0Y: "hy"}
        if code in (E.ABS_Z, E.ABS_RZ):
            if self.z_is_stick:
                name = "rx" if code == E.ABS_Z else "ry"
            else:
                return ("lt" if code == E.ABS_Z else "rt", (value - lo) / (hi - lo))
        else:
            name = names.get(code)
            if name is None:
                return None
        if name in ("hx", "hy"):
            return name, float(max(-1, min(1, value)))
        return name, (value - (lo + hi) / 2) / ((hi - lo) / 2)


class Reader(threading.Thread):
    """Reads every controller; buttons go to the main thread, stick
    positions are kept for the pointer timer."""

    def __init__(self, on_button, on_axis, on_drop=None) -> None:
        super().__init__(name="padmouse-reader", daemon=True)
        self.on_button, self.on_axis, self.on_drop = on_button, on_axis, on_drop
        self.devs: dict[str, tuple] = {}
        self.stop = threading.Event()

    def scan(self) -> None:
        present = set(evdev.list_devices())
        for path in [p for p in self.devs if p not in present]:
            self._drop(path)
        for path in present - set(self.devs):
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            if dev.name in (MOUSE_NAME, KEYBOARD_NAME) or not is_gamepad(dev.capabilities().get(E.EV_KEY, [])):
                dev.close()
                continue
            self.devs[path] = (dev, Stick(dev))

    def _drop(self, path: str) -> None:
        dev, _ = self.devs.pop(path, (None, None))
        if dev is not None:
            try:
                dev.close()
            except OSError:
                pass
            if self.on_drop:
                self.on_drop(path)           # its last stick position must not stay

    def run(self) -> None:
        last_scan = 0.0
        while not self.stop.is_set():
            if time.monotonic() - last_scan > 2.0:
                self.scan()
                last_scan = time.monotonic()
            devs = dict(self.devs)
            if not devs:
                time.sleep(0.5)
                continue
            try:
                ready, _, _ = select.select([d for d, _ in devs.values()], [], [], 0.5)
            except (OSError, ValueError):
                time.sleep(0.2)
                continue
            for dev in ready:
                path = dev.path
                stick = devs[path][1]
                try:
                    for ev in dev.read():
                        if ev.type == E.EV_KEY and ev.value in (0, 1) and ev.code in BUTTONS:
                            self.on_button(BUTTONS[ev.code], ev.value == 1)
                        elif ev.type == E.EV_ABS:
                            r = stick.feed(ev.code, ev.value)
                            if r:
                                self.on_axis(path, *r)
                except BlockingIOError:
                    continue
                except OSError:
                    self._drop(path)


class Typist:
    """Text and keys into whatever program has the focus."""

    def __init__(self, keyboard) -> None:
        self.kbd = keyboard
        wayland = on_wayland()
        self.tool = ("wtype" if wayland and shutil.which("wtype") else
                     "xdotool" if not wayland and shutil.which("xdotool") else "")
        self.fallback = fallback_keys()

    def tap(self, keys: list[int]) -> None:
        for k in keys:
            self.kbd.write(E.EV_KEY, k, 1)
        self.kbd.syn()
        for k in reversed(keys):
            self.kbd.write(E.EV_KEY, k, 0)
        self.kbd.syn()

    def text(self, text: str) -> None:
        if not text:
            return
        cmd = (["wtype", "--", text] if self.tool == "wtype" else
               ["xdotool", "type", "--clearmodifiers", "--delay", "6", "--", text] if self.tool == "xdotool" else None)
        if cmd:
            try:
                subprocess.run(cmd, timeout=10, check=False, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except (OSError, subprocess.SubprocessError):
                pass
        for c in text:
            k = self.fallback.get(c)
            if k is None:
                continue                          # not on every layout: needs xdotool/wtype
            self.tap([E.KEY_LEFTSHIFT, k[0]] if k[1] else [k[0]])
            time.sleep(0.004)


class PadMouse:
    def __init__(self, profile: str) -> None:
        from PySide6.QtCore import QObject, QTimer, Signal

        class Bridge(QObject):
            button = Signal(str, bool)
            wake = Signal()

        self.profile = profile
        self.map = profiles()[profile]
        self.mouse = UInput({E.EV_KEY: [E.BTN_LEFT, E.BTN_RIGHT, E.BTN_MIDDLE],
                             E.EV_REL: [E.REL_X, E.REL_Y, E.REL_WHEEL, E.REL_HWHEEL,
                                        E.REL_WHEEL_HI_RES, E.REL_HWHEEL_HI_RES]},
                            name=MOUSE_NAME, bustype=E.BUS_VIRTUAL)
        keys = sorted({k for spec in self.map.values() if spec[0] in ("key", "tap") for k in spec[1]}
                      | {k for k, _ in fallback_keys().values()}
                      | {E.KEY_LEFTSHIFT, E.KEY_LEFTCTRL, E.KEY_L, E.KEY_ENTER, E.KEY_BACKSPACE,
                         E.KEY_LEFT, E.KEY_RIGHT, E.KEY_ESC})
        self.kbd = UInput({E.EV_KEY: keys}, name=KEYBOARD_NAME, bustype=E.BUS_VIRTUAL)
        self.typist = Typist(self.kbd)
        self.enabled = True
        self.axes: dict[str, dict[str, float]] = {}          # device -> axis -> value
        self.held: dict[str, float] = {}                     # button -> pressed at
        self.trig: dict[str, bool] = {"lt": False, "rt": False}
        self.rem = [0.0, 0.0, 0.0, 0.0]                      # sub-pixel / sub-notch remainders
        self.osk = None
        self.nav_next: dict[str, float] = {}
        self.suppress: set[str] = set()                     # releases that must do nothing (a combo's)
        self._notches = [0, 0, 0, 0]
        self.bridge = Bridge()
        self.bridge.button.connect(self.button)
        self.bridge.wake.connect(self._wake)
        self.timer = QTimer()
        self.timer.setInterval(int(TICK * 1000))
        self.timer.timeout.connect(self.tick)
        self.reader = Reader(lambda b, down: self.bridge.button.emit(b, down), self._axis, self._dropped)
        self.reader.start()

    # -- input from the reader thread ---------------------------------------------------
    def _axis(self, path: str, name: str, value: float) -> None:
        if name in ("lt", "rt"):
            on = self.trig[name]
            if not on and value > TRIGGER_ON:
                self.trig[name] = True
                self.bridge.button.emit(name, True)
            elif on and value < TRIGGER_OFF:
                self.trig[name] = False
                self.bridge.button.emit(name, False)
            return
        if name in ("hx", "hy"):                        # d-pad as a hat: buttons
            old = self.axes.setdefault(path, {}).get(name, 0.0)
            self.axes[path][name] = value
            neg, pos = ("left", "right") if name == "hx" else ("up", "down")
            if old != value:
                if old:
                    self.bridge.button.emit(neg if old < 0 else pos, False)
                if value:
                    self.bridge.button.emit(neg if value < 0 else pos, True)
            return
        self.axes.setdefault(path, {})[name] = value
        if abs(value) > DEADZONE:
            self.bridge.wake.emit()

    def _dropped(self, path: str) -> None:
        """A controller went away: forget its sticks (one unplugged with the
        stick pushed kept moving the pointer forever) and let go of its d-pad
        and triggers."""
        axes = self.axes.pop(path, {})
        for name, (neg, pos) in (("hx", ("left", "right")), ("hy", ("up", "down"))):
            v = axes.get(name, 0.0)
            if v:
                self.bridge.button.emit(neg if v < 0 else pos, False)
        if not self.axes:
            for name, on in self.trig.items():
                if on:
                    self.trig[name] = False
                    self.bridge.button.emit(name, False)

    def _wake(self) -> None:
        if not self.timer.isActive():
            self.timer.start()

    def _stick(self, a: str, b: str) -> tuple[float, float]:
        """The most deflected controller's stick (several pads, one pointer)."""
        best = (0.0, 0.0)
        for axes in list(self.axes.values()):
            x, y = axes.get(a, 0.0), axes.get(b, 0.0)
            if math.hypot(x, y) > math.hypot(*best):
                best = (x, y)
        return best

    # -- pointer, scroll, keyboard navigation (main thread) ----------------------------------
    def tick(self) -> None:
        lx, ly = curve(*self._stick("lx", "ly"))
        rx, ry = curve(*self._stick("rx", "ry"))
        if self.osk is not None and self.osk.shown:
            self._nav(lx, ly)
            if not (lx or ly) and not any(d in self.held for d in ARROWS):
                self.timer.stop()
                self.nav_next.clear()
            return
        if not self.enabled or not (lx or ly or rx or ry):
            self.timer.stop()
            self.rem = [0.0, 0.0, 0.0, 0.0]
            return
        dx = lx * POINTER_SPEED * TICK + self.rem[0]
        dy = ly * POINTER_SPEED * TICK + self.rem[1]
        # scroll: 120 hi-res units per notch; up on the stick scrolls up
        sv = -ry * SCROLL_SPEED * 120 * TICK + self.rem[2]
        sh = rx * SCROLL_SPEED * 120 * TICK + self.rem[3]
        ix, iy, iv, ih = int(dx), int(dy), int(sv), int(sh)
        self.rem = [dx - ix, dy - iy, sv - iv, sh - ih]
        w = self.mouse.write
        if ix:
            w(E.EV_REL, E.REL_X, ix)
        if iy:
            w(E.EV_REL, E.REL_Y, iy)
        if iv:
            w(E.EV_REL, E.REL_WHEEL_HI_RES, iv)
            self._notch(2, iv, E.REL_WHEEL)
        if ih:
            w(E.EV_REL, E.REL_HWHEEL_HI_RES, ih)
            self._notch(3, ih, E.REL_HWHEEL)
        if ix or iy or iv or ih:
            self.mouse.syn()

    def _notch(self, i: int, hires: int, code: int) -> None:
        """Whole notches for programs that only read the classic wheel."""
        self._notches[i] += hires
        while abs(self._notches[i]) >= 120:
            step = 1 if self._notches[i] > 0 else -1
            self.mouse.write(E.EV_REL, code, step)
            self._notches[i] -= 120 * step

    def _nav(self, x: float, y: float) -> None:
        """The left stick and the d-pad move on the keyboard, with repeat."""
        now = time.monotonic()
        for name, on in (("left", x < -0.3), ("right", x > 0.3), ("up", y < -0.3), ("down", y > 0.3)):
            on = on or name in self.held
            if not on:
                self.nav_next.pop(name, None)
            elif now >= self.nav_next.get(name, 0.0):
                first = name not in self.nav_next
                self.osk.command(name)
                self.nav_next[name] = now + (NAV_DELAY if first else NAV_RATE)

    # -- buttons ----------------------------------------------------------------------------------
    def button(self, name: str, down: bool) -> None:
        now = time.monotonic()
        if down:
            self.held[name] = now
            pressed_at = now
        else:
            pressed_at = self.held.pop(name, now)
            if name in self.suppress:
                self.suppress.discard(name)
                return
        # SELECT + START: controller as mouse on/off (pads without a HOME button)
        if down and self.profile == "desktop" and {"select", "start"} <= set(self.held):
            self.suppress |= {"select", "start"}
            self.toggle()
            return
        if self.osk is not None and self.osk.shown:
            if name in ARROWS:
                if down:
                    self._wake()              # the timer moves (and repeats) on the keyboard
            elif down:
                self.osk.button(name)
                self.suppress.add(name)       # its release belongs to the keyboard too
            return
        spec = self.map.get(name)
        if spec is None:
            return
        if not self.enabled and spec[0] != "toggle":
            return
        kind = spec[0]
        if kind == "click":
            self.mouse.write(E.EV_KEY, spec[1], 1 if down else 0)
            self.mouse.syn()
        elif kind == "key":
            for k in spec[1]:
                self.kbd.write(E.EV_KEY, k, 1 if down else 0)
            self.kbd.syn()
        elif kind == "tap":
            # SELECT/START act when let go quickly: held, they are the launcher's exit
            if name in ("select", "start"):
                if not down and now - pressed_at < TAP_MAX:
                    self.typist.tap(spec[1])
            elif down:
                self.typist.tap(spec[1])
        elif kind == "keyboard" and down:
            self.suppress.add(name)
            self.keyboard().open(address=False)
        elif kind == "address" and not down and now - pressed_at < TAP_MAX:
            self.typist.tap([E.KEY_LEFTCTRL, E.KEY_L])
            self.keyboard().open(address=True)
        elif kind == "toggle" and down:
            self.toggle()

    def toggle(self) -> None:
        self.enabled = not self.enabled
        for b in (E.BTN_LEFT, E.BTN_RIGHT, E.BTN_MIDDLE):    # nothing stays pressed
            self.mouse.write(E.EV_KEY, b, 0)
        self.mouse.syn()
        notify(tr("Controller as mouse: on") if self.enabled else
               tr("Controller as mouse: off (HOME or SELECT + START turns it on)"))

    def keyboard(self):
        if self.osk is None:
            self.osk = Keyboard(self)
        return self.osk

    def close(self) -> None:
        self.reader.stop.set()
        for dev in (self.mouse, self.kbd):
            try:
                dev.close()
            except OSError:
                pass


class Keyboard:
    """The on-screen keyboard window (qml/osk/Keyboard.qml), made on first use."""

    def __init__(self, owner: PadMouse) -> None:
        from PySide6.QtCore import QObject, QTimer, QUrl, Signal, Slot
        from PySide6.QtQml import QQmlApplicationEngine

        outer = self

        class Api(QObject):
            closed = Signal()

            @Slot(str)
            def type(self, text: str) -> None:            # live: each key at once
                owner.typist.text(text)

            @Slot(str)
            def key(self, name: str) -> None:
                keys = {"Return": [E.KEY_ENTER], "BackSpace": [E.KEY_BACKSPACE],
                        "Left": [E.KEY_LEFT], "Right": [E.KEY_RIGHT]}.get(name)
                if keys:
                    owner.typist.tap(keys)

            @Slot(str, bool)
            def submit(self, text: str, enter: bool) -> None:   # compose: once the window is gone
                outer.shown = False
                QTimer.singleShot(250, lambda: (owner.typist.text(text),
                                                owner.typist.tap([E.KEY_ENTER]) if enter else None))

            @Slot()
            def hide(self) -> None:
                outer.shown = False

        class Sounds(QObject):
            @Slot()
            def move(self) -> None: ...

            @Slot()
            def select(self) -> None: ...

            @Slot()
            def back(self) -> None: ...

        self.owner = owner
        self.shown = False
        self.live = not on_wayland()                            # Xorg: types as you go
        self.api, self.sounds = Api(), Sounds()
        self.engine = QQmlApplicationEngine()
        ctx = self.engine.rootContext()
        ctx.setContextProperty("osk", self.api)
        ctx.setContextProperty("sounds", self.sounds)
        ctx.setContextProperty("liveMode", self.live)
        self.engine.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parent / "qml" / "osk" / "Keyboard.qml")))
        roots = self.engine.rootObjects()
        self.win = roots[0] if roots else None

    def _call(self, fn: str, *args) -> None:
        from PySide6.QtCore import Q_ARG, QMetaObject, Qt
        if self.win is None:
            return
        QMetaObject.invokeMethod(self.win, fn, Qt.ConnectionType.DirectConnection,
                                 *[Q_ARG("QVariant", a) for a in args])

    def open(self, address: bool) -> None:
        if self.win is None:
            return
        if self.shown:
            self._call("closeKeyboard")
            self.shown = False
            return
        self.shown = True
        self._call("openKeyboard", address)

    def command(self, name: str) -> None:
        self._call("command", name)

    def button(self, name: str) -> None:
        if name in ("x", "select"):
            self.shown = False
            self._call("closeKeyboard")
            return
        self._call("command", name)


_translator = None             # kept alive while the app runs


def tr(text: str) -> str:
    from PySide6.QtCore import QCoreApplication
    return QCoreApplication.translate("PadMouse", text)


def notify(text: str) -> None:
    """A desktop notification (dunst on the desktop); silent without one."""
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", "-t", "2500", "-a", "Big ForlinxOS", text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
    print(f"[padmouse] {text}", flush=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bigforlinx-padmouse")
    ap.add_argument("--profile", choices=("desktop", "browser"), default="desktop")
    args = ap.parse_args(argv)
    if evdev is None:
        print("[padmouse] python-evdev missing", file=sys.stderr)
        return 1
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    from PySide6.QtCore import QLocale, QTranslator
    from PySide6.QtGui import QGuiApplication
    app = QGuiApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    global _translator
    _translator = QTranslator()
    if _translator.load(f"bigforlinx_home_{QLocale.system().name()}", str(Path(__file__).resolve().parent / "i18n")):
        app.installTranslator(_translator)
    try:
        pm = PadMouse(args.profile)
    except OSError as e:
        print(f"[padmouse] cannot create the virtual mouse: {e} (is the user in the input group?)", file=sys.stderr)
        return 1
    signal.signal(signal.SIGTERM, lambda *_: app.quit())
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    # from menus (Window Maker's): SIGUSR1 mouse on/off, SIGUSR2 the keyboard
    signal.signal(signal.SIGUSR1, lambda *_: pm.toggle())
    signal.signal(signal.SIGUSR2, lambda *_: pm.keyboard().open(address=False))
    from PySide6.QtCore import QTimer
    keep = QTimer()                     # Python runs its signal handlers between Qt events
    keep.start(300)
    keep.timeout.connect(lambda: None)
    print(f"[padmouse] {args.profile}: ready ({pm.typist.tool or 'virtual keyboard'} types)", flush=True)
    code = app.exec()
    pm.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
