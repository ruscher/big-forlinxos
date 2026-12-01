# SPDX-License-Identifier: GPL-3.0-or-later
"""bigforlinx-padmap: applies the controller mappings made in Settings >
Controllers (padmap.py) to every game and emulator.

Each connected controller with a saved mapping is grabbed (games no longer
see it) and replaced by a virtual Xbox 360 controller sending the mapped
buttons; rumble asked of the virtual controller is played on the real one.
Controllers without a mapping are not touched.

A user service (bigforlinx-padmap.service), so it works in the game mode
and on the desktop and survives the launcher restarting. While the Settings
page reads controllers raw (test, assistant) it writes padmap.pause: every
controller is released until the pause ends or goes stale.
"""
from __future__ import annotations

import os
import select
import signal
import sys
import time

from . import padmap as pm

try:
    import evdev
    from evdev import AbsInfo, UInput, ecodes
except ImportError:  # pragma: no cover - the board has python-evdev
    evdev = None

SCAN_EVERY = 2.0


def log(msg: str) -> None:
    print(f"[padmap] {msg}", flush=True)


class Bridge:
    """One grabbed controller and the virtual Xbox 360 controller for it."""

    def __init__(self, dev, mapping: dict):
        self.dev = dev
        caps = dev.capabilities()
        absinfo = {code: (info.min, info.max) for code, info in caps.get(ecodes.EV_ABS, [])}
        self.mapper = pm.Mapper(mapping, absinfo)
        self.rumble = ecodes.EV_FF in caps
        events = {ecodes.EV_KEY: list(pm.VIRTUAL_KEYS),
                  ecodes.EV_ABS: [(c, AbsInfo(0, lo, hi, fuzz, flat, 0)) for c, lo, hi, fuzz, flat in pm.VIRTUAL_ABS]}
        if self.rumble:
            events[ecodes.EV_FF] = [ecodes.FF_RUMBLE, ecodes.FF_PERIODIC, ecodes.FF_SQUARE, ecodes.FF_TRIANGLE,
                                    ecodes.FF_SINE, ecodes.FF_GAIN]
        self.ui = UInput(events, name=pm.VIRTUAL_NAME, vendor=pm.VIRTUAL_VENDOR, product=pm.VIRTUAL_PRODUCT,
                         version=pm.VIRTUAL_VERSION, bustype=ecodes.BUS_USB,
                         phys=f"{pm.VIRTUAL_PHYS}/{dev.phys or dev.path}"[:63], max_effects=16)
        self.effects: dict[int, int] = {}        # virtual effect id -> physical id
        self.pending = False
        dev.grab()
        log(f"{dev.name}: mapped -> virtual Xbox 360 ({self.ui.device.path if self.ui.device else '?'})")

    def from_controller(self) -> None:
        for ev in self.dev.read():
            if ev.type == ecodes.EV_SYN:
                if ev.code == ecodes.SYN_REPORT and self.pending:
                    self.ui.syn()
                    self.pending = False
                continue
            for etype, code, value in self.mapper.feed(ev.type, ev.code, ev.value):
                self.ui.write(etype, code, value)
                self.pending = True

    def from_games(self) -> None:
        """Rumble: effects uploaded to the virtual controller go to the real one."""
        for ev in self.ui.read():
            try:
                if ev.type == ecodes.EV_UINPUT and ev.code == ecodes.UI_FF_UPLOAD:
                    up = self.ui.begin_upload(ev.value)
                    effect = type(up.effect).from_buffer_copy(up.effect)
                    effect.id = self.effects.get(up.effect.id, -1)
                    try:
                        self.effects[up.effect.id] = self.dev.upload_effect(effect)
                        up.retval = 0
                    except OSError as e:
                        up.retval = -e.errno
                    self.ui.end_upload(up)
                elif ev.type == ecodes.EV_UINPUT and ev.code == ecodes.UI_FF_ERASE:
                    er = self.ui.begin_erase(ev.value)
                    phys = self.effects.pop(er.effect_id, None)
                    er.retval = 0
                    if phys is not None:
                        try:
                            self.dev.erase_effect(phys)
                        except OSError:
                            pass
                    self.ui.end_erase(er)
                elif ev.type == ecodes.EV_FF:
                    if ev.code == ecodes.FF_GAIN:
                        self.dev.write(ecodes.EV_FF, ecodes.FF_GAIN, ev.value)
                    elif ev.code in self.effects:
                        self.dev.write(ecodes.EV_FF, self.effects[ev.code], ev.value)
            except OSError as e:
                log(f"rumble: {e}")

    def close(self) -> None:
        for phys in self.effects.values():
            try:
                self.dev.erase_effect(phys)
            except OSError:
                pass
        for f in (self.dev.ungrab, self.ui.close, self.dev.close):
            try:
                f()
            except OSError:
                pass


class Daemon:
    def __init__(self) -> None:
        self.bridges: dict[str, Bridge] = {}     # device path -> bridge
        self.skip: set[str] = set()              # paths seen without a mapping
        self.stamp: tuple = ()
        self.was_paused = False

    def release_all(self) -> None:
        for b in self.bridges.values():
            b.close()
        self.bridges.clear()
        self.skip.clear()

    def scan(self) -> None:
        stamp, now_paused = pm.config_stamp(), pm.paused()
        if stamp != self.stamp or now_paused != self.was_paused:
            if now_paused and not self.was_paused:
                log("paused (Settings reads the controllers)")
            self.release_all()                   # mappings changed: start over
            if stamp != self.stamp:
                # this daemon started or a mapping was saved/deleted: games
                # must see the controllers it grabs from now on, and only those
                pm.request_udev_refresh()
            self.stamp, self.was_paused = stamp, now_paused
        if now_paused:
            return
        present = set(evdev.list_devices())
        for path in [p for p in self.bridges if p not in present]:
            self.bridges.pop(path).close()
        self.skip &= present
        for path in present - set(self.bridges) - self.skip:
            self.skip.add(path)
            try:
                dev = evdev.InputDevice(path)
            except OSError:
                continue
            keys = set(dev.capabilities().get(ecodes.EV_KEY, []))
            if pm.is_virtual(dev.name, dev.phys or "") or pm.BTN_SOUTH not in keys and 0x120 not in keys:
                dev.close()
                continue
            info = dev.info
            mapping = pm.load_mapping(pm.device_key(info.vendor, info.product, dev.name))
            if not mapping:
                dev.close()
                continue
            try:
                self.bridges[path] = Bridge(dev, mapping)
                self.skip.discard(path)
            except OSError as e:
                log(f"{dev.name}: cannot take over ({e})")
                dev.close()

    def run(self) -> int:
        last = 0.0
        while True:
            now = time.monotonic()
            # a pause starts/ends at once (the Settings page waits for it)
            if now - last >= SCAN_EVERY or pm.paused() != self.was_paused:
                self.scan()
                last = now
            fds = {}
            for path, b in self.bridges.items():
                fds[b.dev.fd] = (path, b.from_controller)
                fds[b.ui.fd] = (path, b.from_games)
            try:
                ready, _, _ = select.select(list(fds), [], [], 0.5)
            except (OSError, ValueError):
                ready = []
            for fd in ready:
                path, handler = fds[fd]
                try:
                    handler()
                except BlockingIOError:
                    pass
                except OSError:                  # unplugged
                    b = self.bridges.pop(path, None)
                    if b:
                        log(f"{b.dev.name}: disconnected")
                        b.close()


def main() -> int:
    if evdev is None:
        log("python-evdev missing")
        return 1
    # input is latency-critical: ahead of the launcher, behind nothing heavy
    try:
        os.nice(-5)
    except OSError:
        pass
    d = Daemon()

    def stop(*_):
        d.release_all()                          # give the controllers back
        sys.exit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    return d.run()


if __name__ == "__main__":
    sys.exit(main())
