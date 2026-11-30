import collections
import glob
import select
import time

from evdev import InputDevice
from evdev import ecodes as e

cnt, devs, end = collections.Counter(), {}, time.time() + 40
while time.time() < end:
    for p in glob.glob("/dev/input/event*"):
        if p not in devs:
            try:
                d = InputDevice(p)
                if "Sunshine" in d.name and "X-Box" in d.name: devs[p] = d
            except OSError: pass
    r = select.select(list(devs.values()), [], [], 0.3)[0] if devs else []
    for d in r:
        try:
            for ev in d.read():
                if ev.type == e.EV_KEY and ev.value == 1: cnt[ev.code] += 1
        except OSError:
            devs.pop(d.path, None)
print({c: (n, e.KEY.get(c, e.BTN.get(c))) for c, n in sorted(cnt.items())})
