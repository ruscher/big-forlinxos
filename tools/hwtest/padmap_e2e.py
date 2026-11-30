import errno
import json
import os
import select
import time
from pathlib import Path

import evdev
from evdev import AbsInfo, UInput
from evdev import ecodes as e

caps = {e.EV_KEY: [0x120 + i for i in range(12)],
        e.EV_ABS: [(c, AbsInfo(128, 0, 255, 0, 15, 0)) for c in (e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RZ)]
                  + [(c, AbsInfo(0, -1, 1, 0, 0, 0)) for c in (e.ABS_HAT0X, e.ABS_HAT0Y)]}
fake = UInput(caps, name="BF Test Gamepad", vendor=0x0079, product=0x0011, version=0x110, phys="usb-bftest/input0")
key = "0079-0011-bf-test-gamepad"
K = lambda c: {"t": "key", "c": c}
mapping = {"a": K(0x122), "b": K(0x121), "x": K(0x123), "y": K(0x120), "lb": K(0x124), "rb": K(0x125),
           "lt": K(0x126), "rt": K(0x127), "back": K(0x128), "start": K(0x129),
           "dpup": {"t": "abs", "c": 17, "d": -1, "r": 0}, "dpdown": {"t": "abs", "c": 17, "d": 1, "r": 0},
           "dpleft": {"t": "abs", "c": 16, "d": -1, "r": 0}, "dpright": {"t": "abs", "c": 16, "d": 1, "r": 0},
           "lx": {"t": "abs", "c": 0, "d": 1}, "ly": {"t": "abs", "c": 1, "d": 1},
           "rx": {"t": "abs", "c": 2, "d": 1}, "ry": {"t": "abs", "c": 5, "d": 1}}
cfg = os.path.expanduser("~/.config/bigforlinx/controllers")
os.makedirs(cfg, exist_ok=True)
path = os.path.join(cfg, key + ".json")
Path(path).write_text(json.dumps({"name": "BF Test Gamepad", "map": mapping}))
virt = None
try:
    for _ in range(40):
        time.sleep(0.25)
        for p in evdev.list_devices():
            d = evdev.InputDevice(p)
            if (d.phys or "").startswith("bigforlinx-padmap/usb-bftest"):
                virt = d
                break
            d.close()
        if virt:
            break
    print("virtual:", virt and (virt.name, hex(virt.info.vendor), hex(virt.info.product), virt.phys))
    phys = evdev.InputDevice(fake.device.path)
    try:
        phys.grab(); print("physical grabbed by daemon: NO"); phys.ungrab()
    except OSError as ex:
        print("physical grabbed by daemon:", "YES" if ex.errno == errno.EBUSY else ex)
    def send(t, c, v):
        fake.write(t, c, v); fake.syn(); time.sleep(0.05)
    t0 = time.monotonic()
    send(e.EV_KEY, 0x122, 1); send(e.EV_KEY, 0x122, 0)          # -> A
    send(e.EV_KEY, 0x126, 1)                                   # -> LT 255
    send(e.EV_ABS, e.ABS_HAT0Y, -1)                            # -> HAT0Y -1
    send(e.EV_ABS, e.ABS_X, 255)                               # -> ABS_X 32767
    send(e.EV_ABS, e.ABS_Z, 0)                                 # -> ABS_RX -32768
    time.sleep(0.2)
    got = []
    while select.select([virt], [], [], 0.1)[0]:
        got += [(e.bytype[ev.type].get(ev.code, ev.code), ev.value) for ev in virt.read() if ev.type != e.EV_SYN]
    print("events:", got)
finally:
    os.unlink(path)
    time.sleep(2.5)
    print("after delete, virtual still present:",
          any((evdev.InputDevice(p).phys or "").startswith("bigforlinx-padmap/usb-bftest") for p in evdev.list_devices()))
    fake.close()
