# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings > Controllers: test a controller, map its buttons with an
assistant, save the mapping (applied to every emulator by padmapd) or go
back to the default.

While a controller is tested or mapped the launcher reads it raw: padmapd
is paused (padmap.pause, refreshed every few seconds) and the controller no
longer drives the menus (GamepadInput.suspended). The test ends by holding
B for 2 seconds; the assistant skips a step after a few seconds without
input, and its last screen saves with A or discards with B - the buttons
just mapped.
"""
from __future__ import annotations

import os
import queue
import threading
import time

from PySide6.QtCore import Property, QCoreApplication, QObject, QTimer, Signal, Slot

from . import padmap as pm

try:
    import evdev
    from evdev import ecodes
except ImportError:  # development hosts
    evdev = None

STEP_SECONDS = {"axis": 10.0}
# USB controllers seen in a mode that is no gamepad to Linux (vendor HID only):
# the controller is fine, its mode is wrong (vendor, product) -> family
WRONG_MODE = {(0x3537, 0x2106): "GameSir / Zikway"}


def wrong_mode_controllers(usb_root: str = "/sys/bus/usb/devices") -> list[str]:
    """Names of connected controllers in a mode Linux cannot use."""
    from pathlib import Path as _P
    found = []
    for dev in sorted(_P(usb_root).glob("*")):
        try:
            vid = int((dev / "idVendor").read_text(), 16)
            pid = int((dev / "idProduct").read_text(), 16)
        except (OSError, ValueError):
            continue
        family = WRONG_MODE.get((vid, pid))
        if family and family not in found:
            found.append(family)
    return found


def tr(text: str) -> str:
    return QCoreApplication.translate("Controllers", text)


MESSAGES = {
    "busy": lambda: tr("This controller cannot be read now"),
    "reset": lambda: tr("Controller back to its default buttons"),
    "saved": lambda: tr("Buttons saved: they work in every game and emulator"),
    "discarded": lambda: tr("Nothing changed"),
    "unplugged": lambda: tr("The controller was disconnected"),
}
STEP_DEFAULT = 8.0
EXIT_HOLD = 2.0


class ControllerSetup(QObject):
    devicesChanged = Signal()
    modeChanged = Signal()
    stateChanged = Signal()
    stepChanged = Signal()
    notice = Signal(str, str)                # level, text (the launcher's toast)

    def __init__(self, gamepads=None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._gamepads = gamepads
        self._devices: list[dict] = []
        self._wrong_mode: list[str] = []
        self._mode = ""                      # "" | test | wizard | review
        self._key = self._name = ""
        self._values: dict[str, float] = {}
        self._step = 0
        self._step_started = 0.0
        self._message = ""
        self._events: queue.Queue = queue.Queue()
        self._stop = threading.Event()
        self._dev = None
        self._absinfo: dict[int, tuple[int, int]] = {}
        self._abs_now: dict[int, int] = {}
        self._mapper: pm.Mapper | None = None
        self._capture: pm.Capture | None = None
        self._defaults: dict = {}
        self._new: dict = {}
        self._waiting_release = False
        self._b_down_at = 0.0
        self._pump = QTimer(self, interval=16)
        self._pump.timeout.connect(self._drain)
        self._keepalive = QTimer(self, interval=4000)
        self._keepalive.timeout.connect(self._touch_pause)
        if gamepads is not None:
            gamepads.devicesChanged.connect(self.refresh)
        self.refresh()
        self._preview(os.environ.get("BIGFORLINX_CONTROLLERS_PREVIEW", ""))

    def _preview(self, mode: str) -> None:
        """Screenshots: a pretend controller in the list, test or assistant."""
        if not mode:
            return
        self._devices = [{"key": "2dc8-6002-8bitdo-pro-2", "name": "8BitDo Pro 2", "path": "", "custom": True},
                         {"key": "0079-0011-generic", "name": "USB Gamepad", "path": "", "custom": False}]
        self._name = "8BitDo Pro 2"
        if mode == "test":
            self._mode = "test"
            self._values = {t: 0.0 for t, _ in pm.TARGETS} | {"a": 1.0, "dpleft": 1.0, "rt": 0.6, "lx": 0.7, "ly": -0.4}
        elif mode == "wizard":
            self._mode = "wizard"
            self._step = 5
            self._step_started = time.monotonic()
            self._new = {t: {"t": "key", "c": 0} for t in ("a", "b", "x", "y", "dpup")}
            self._values = {t: (1.0 if t in self._new else 0.0) for t, _ in pm.TARGETS}

    # ---- properties -------------------------------------------------------
    @Property("QVariantList", notify=devicesChanged)
    def devices(self):
        return self._devices

    @Property("QStringList", notify=devicesChanged)
    def wrongMode(self):
        return self._wrong_mode

    @Property(str, notify=modeChanged)
    def mode(self) -> str:
        return self._mode

    @Property(str, notify=modeChanged)
    def deviceName(self) -> str:
        return self._name

    @Property("QVariantMap", notify=stateChanged)
    def state(self):
        return dict(self._values)

    @Property(int, notify=stepChanged)
    def step(self) -> int:
        return self._step

    @Property(int, constant=True)
    def steps(self) -> int:
        return len(pm.TARGETS)

    @Property(str, notify=stepChanged)
    def target(self) -> str:
        return pm.TARGETS[self._step][0] if self._mode == "wizard" and self._step < len(pm.TARGETS) else ""

    @Property(str, notify=stepChanged)
    def message(self) -> str:
        return self._message

    @Property(float, notify=stateChanged)
    def remaining(self) -> float:
        """0..1 of the step's time left (the assistant's countdown bar)."""
        if self._mode != "wizard":
            return 0.0
        total = STEP_SECONDS.get(pm.KIND[pm.TARGETS[self._step][0]], STEP_DEFAULT)
        return max(0.0, 1.0 - (time.monotonic() - self._step_started) / total)

    @Property("QVariantList", notify=stepChanged)
    def mapped(self):
        """Targets the assistant has captured so far."""
        return sorted(self._new)

    # ---- devices --------------------------------------------------------------
    @Slot()
    def refresh(self) -> None:
        if os.environ.get("BIGFORLINX_CONTROLLERS_PREVIEW"):
            return
        out = []
        if evdev is not None:
            for path in evdev.list_devices():
                try:
                    dev = evdev.InputDevice(path)
                except OSError:
                    continue
                try:
                    keys = set(dev.capabilities().get(ecodes.EV_KEY, []))
                    if pm.is_virtual(dev.name, dev.phys or "") or (pm.BTN_SOUTH not in keys and 0x120 not in keys) \
                            or (ecodes.KEY_A in keys and ecodes.KEY_SPACE in keys):
                        continue
                    key = pm.device_key(dev.info.vendor, dev.info.product, dev.name)
                    if any(d["key"] == key for d in out):
                        continue
                    out.append({"key": key, "name": dev.name, "path": path,
                                "custom": pm.load_mapping(key) is not None})
                finally:
                    dev.close()
        out.sort(key=lambda d: d["name"].lower())
        wrong = wrong_mode_controllers()
        if out != self._devices or wrong != self._wrong_mode:
            self._devices, self._wrong_mode = out, wrong
            self.devicesChanged.emit()

    @Slot(str)
    def resetMapping(self, key: str) -> None:
        pm.delete_mapping(key)
        self.refresh()
        self.notice.emit("info", MESSAGES["reset"]())

    # ---- reading a controller raw ------------------------------------------------
    def _touch_pause(self) -> None:
        try:
            pm.PAUSE.parent.mkdir(parents=True, exist_ok=True)
            pm.PAUSE.touch()
        except OSError:
            pass

    def _open(self, key: str) -> bool:
        d = next((d for d in self._devices if d["key"] == key), None)
        if d is None or evdev is None:
            return False
        self._touch_pause()
        self._keepalive.start()
        dev = None
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:           # until padmapd lets it go
            try:
                dev = dev or evdev.InputDevice(d["path"])
                dev.grab()
                break
            except OSError:
                time.sleep(0.1)
        if dev is None:
            self._end_pause()
            return False
        caps = dev.capabilities()
        self._absinfo = {c: (i.min, i.max) for c, i in caps.get(ecodes.EV_ABS, [])}
        self._abs_now = {c: i.value for c, i in caps.get(ecodes.EV_ABS, [])}
        self._defaults = pm.default_mapping(set(caps.get(ecodes.EV_KEY, [])), self._absinfo)
        self._dev, self._key, self._name = dev, key, d["name"]
        self._stop.clear()
        self._events = queue.Queue()
        threading.Thread(target=self._reader, args=(dev, self._events, self._stop), daemon=True).start()
        if self._gamepads is not None:
            self._gamepads.suspended = True
        self._pump.start()
        return True

    @staticmethod
    def _reader(dev, events: queue.Queue, stop: threading.Event) -> None:
        import select
        while not stop.is_set():
            try:
                r, _, _ = select.select([dev], [], [], 0.2)
                if r:
                    for ev in dev.read():
                        if ev.type in (pm.EV_KEY, pm.EV_ABS):
                            events.put((ev.type, ev.code, ev.value))
            except BlockingIOError:
                continue
            except OSError:
                events.put(None)                     # unplugged
                return

    def _end_pause(self) -> None:
        self._keepalive.stop()
        try:
            pm.PAUSE.unlink()
        except OSError:
            pass

    def _close(self) -> None:
        self._stop.set()
        self._pump.stop()
        if self._dev is not None:
            for f in (self._dev.ungrab, self._dev.close):
                try:
                    f()
                except OSError:
                    pass
            self._dev = None
        self._end_pause()
        if self._gamepads is not None:
            # a button still held when the screen closes must not act in the menu
            QTimer.singleShot(400, lambda: setattr(self._gamepads, "suspended", False))
        self._set_mode("")
        self.refresh()

    def _set_mode(self, mode: str) -> None:
        if mode != self._mode:
            self._mode = mode
            self.modeChanged.emit()

    # ---- test -----------------------------------------------------------------------
    @Slot(str)
    def startTest(self, key: str) -> None:
        if self._mode or not self._open(key):
            self.notice.emit("warn", MESSAGES["busy"]())
            return
        self._mapper = pm.Mapper(pm.load_mapping(key) or self._defaults, self._absinfo)
        self._values = dict(self._mapper.values)
        self._b_down_at = 0.0
        self._set_mode("test")
        self.stateChanged.emit()

    # ---- assistant ------------------------------------------------------------------
    @Slot(str)
    def startWizard(self, key: str) -> None:
        if self._mode or not self._open(key):
            self.notice.emit("warn", MESSAGES["busy"]())
            return
        self._new = {}
        self._capture = pm.Capture(self._absinfo)
        self._values = {t: 0.0 for t, _ in pm.TARGETS}
        self._set_mode("wizard")
        self._begin_step(0)

    def _begin_step(self, i: int) -> None:
        self._step = i
        self._step_started = time.monotonic()
        self._waiting_release = False
        if self._capture:
            self._capture.start(self._abs_now)
        self.stepChanged.emit()

    def _advance(self) -> None:
        if self._step + 1 < len(pm.TARGETS):
            self._begin_step(self._step + 1)
            return
        # every step done: the new mapping, live, to try before saving
        mapping = {t: self._new.get(t) or self._defaults.get(t) for t, _ in pm.TARGETS}
        self._new_full = {t: s for t, s in mapping.items() if s}
        self._mapper = pm.Mapper(self._new_full, self._absinfo)
        self._values = dict(self._mapper.values)
        self._message = ""
        self._set_mode("review")
        self.stepChanged.emit()
        self.stateChanged.emit()

    @Slot()
    def skip(self) -> None:
        if self._mode == "wizard":
            self._message = "skipped"
            self._advance()

    @Slot()
    def previous(self) -> None:
        if self._mode == "wizard" and self._step > 0:
            self._new.pop(pm.TARGETS[self._step - 1][0], None)
            self._message = ""
            self._begin_step(self._step - 1)

    @Slot()
    def save(self) -> None:
        if self._mode != "review":
            return
        pm.save_mapping(self._key, self._name, self._new_full)
        self._close()
        self.notice.emit("info", MESSAGES["saved"]())

    @Slot()
    def stop(self) -> None:
        """Leave the test, the assistant or the review without saving."""
        if self._mode:
            self._close()

    # ---- events (GUI thread) ------------------------------------------------------------
    def _drain(self) -> None:
        changed = False
        while True:
            try:
                ev = self._events.get_nowait()
            except queue.Empty:
                break
            if ev is None:                             # unplugged
                self._close()
                self.notice.emit("warn", MESSAGES["unplugged"]())
                return
            etype, code, value = ev
            if etype == pm.EV_ABS:
                self._abs_now[code] = value
            if self._mode in ("test", "review") and self._mapper:
                if self._mapper.feed(etype, code, value):
                    changed = True
            elif self._mode == "wizard":
                changed |= self._wizard_event(etype, code, value)
        if self._mode in ("test", "review") and self._mapper:
            if changed:
                self._values = dict(self._mapper.values)
            self._buttons_act()
        elif self._mode == "wizard":
            if self._waiting_release and self._capture and self._capture.idle():
                self._advance()
                changed = True
            elif not self._waiting_release and self.remaining <= 0:
                self._message = "skipped"
                self._advance()
                changed = True
        if self._mode:
            self.stateChanged.emit()               # also moves the countdown

    def _wizard_event(self, etype: int, code: int, value: int) -> bool:
        if not self._capture:
            return False
        target, kind = pm.TARGETS[self._step]
        src = self._capture.feed(etype, code, value, kind)
        if src is None or self._waiting_release:
            return False
        for other, s in self._new.items():
            if other != target and pm.same_source(s, src):
                self._message = "used:" + other     # already that button: ignored
                self.stepChanged.emit()
                return False
        self._new[target] = src
        self._values = {t: (1.0 if t in self._new else 0.0) for t, _ in pm.TARGETS}
        self._message = ""
        self._waiting_release = True               # the next step starts on release
        self.stepChanged.emit()
        return True

    def _buttons_act(self) -> None:
        v = self._values
        now = time.monotonic()
        if self._mode == "test":
            if v.get("b"):
                self._b_down_at = self._b_down_at or now
                if now - self._b_down_at >= EXIT_HOLD:
                    self._close()
            else:
                self._b_down_at = 0.0
        elif self._mode == "review":
            if v.get("a"):
                self.save()
            elif v.get("b"):
                self._close()
                self.notice.emit("info", MESSAGES["discarded"]())

    @Property(float, notify=stateChanged)
    def exitHold(self) -> float:
        """0..1 while B is held to leave the test."""
        if self._mode != "test" or not self._b_down_at:
            return 0.0
        return min(1.0, (time.monotonic() - self._b_down_at) / EXIT_HOLD)

    def shutdown(self) -> None:
        if self._mode:
            self._close()
