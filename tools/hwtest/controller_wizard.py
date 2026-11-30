import json
import os
import subprocess
import time
from pathlib import Path

import evdev
from evdev import AbsInfo, UInput
from evdev import ecodes as e

env = dict(os.environ, WAYLAND_DISPLAY="wayland-0", XDG_RUNTIME_DIR="/run/user/1000")
shot = lambda n: subprocess.run(["grim", "-s", "0.5", f"/tmp/wiz_{n}.png"], check=False, env=env)
caps = {e.EV_KEY: [0x120 + i for i in range(12)],
        e.EV_ABS: [(c, AbsInfo(128, 0, 255, 0, 15, 0)) for c in (e.ABS_X, e.ABS_Y, e.ABS_Z, e.ABS_RZ)]
                  + [(c, AbsInfo(0, -1, 1, 0, 0, 0)) for c in (e.ABS_HAT0X, e.ABS_HAT0Y)]}
pad = UInput(caps, name="BF Test Gamepad", vendor=0x0079, product=0x0011, version=0x110, phys="usb-bftest/input0")
kb = UInput({e.EV_KEY: [e.KEY_RIGHT, e.KEY_LEFT, e.KEY_UP, e.KEY_DOWN, e.KEY_ENTER, e.KEY_ESC]}, name="bf-test-keys")
def key(k, wait=0.45):
    kb.write(e.EV_KEY, k, 1); kb.syn(); time.sleep(0.05); kb.write(e.EV_KEY, k, 0); kb.syn(); time.sleep(wait)
def btn(c):
    pad.write(e.EV_KEY, c, 1); pad.syn(); time.sleep(0.12); pad.write(e.EV_KEY, c, 0); pad.syn(); time.sleep(0.6)
def ax(c, v, rest):
    pad.write(e.EV_ABS, c, v); pad.syn(); time.sleep(0.12); pad.write(e.EV_ABS, c, rest); pad.syn(); time.sleep(0.6)
path = os.path.expanduser("~/.config/bigforlinx/controllers/0079-0011-bf-test-gamepad.json")
try:
    time.sleep(3)                                     # the launcher sees the new controller
    for k in [e.KEY_ESC, e.KEY_ESC, e.KEY_ESC]:      # back to the home screen
        key(k, 0.6)
    for _ in range(5): key(e.KEY_RIGHT)
    key(e.KEY_ENTER, 1.2)
    for _ in range(5): key(e.KEY_DOWN)
    key(e.KEY_ENTER, 1.5)
    shot("list")
    key(e.KEY_DOWN); key(e.KEY_DOWN); key(e.KEY_ENTER, 2.5)   # Set up the buttons
    for c in (0x122, 0x121, 0x123, 0x120): btn(c)              # A B X Y
    ax(e.ABS_HAT0Y, -1, 0)                                     # up
    shot("step6")
    ax(e.ABS_HAT0Y, 1, 0); ax(e.ABS_HAT0X, -1, 0); ax(e.ABS_HAT0X, 1, 0)
    for c in (0x124, 0x125, 0x126, 0x127, 0x128, 0x129): btn(c)   # LB RB LT RT back start
    key(e.KEY_RIGHT, 0.6)                                      # no Home button: skip
    btn(0x12a); btn(0x12b)                                     # L3 R3
    ax(e.ABS_X, 255, 128); ax(e.ABS_Y, 255, 128); ax(e.ABS_Z, 255, 128); ax(e.ABS_RZ, 255, 128)
    time.sleep(0.5)
    shot("review")
    btn(0x122)                                                 # A (just mapped): save
    time.sleep(3.5)
    print("saved:", os.path.exists(path))
    if os.path.exists(path):
        m = json.loads(Path(path).read_text())["map"]
        print({t: (s["t"], hex(s["c"]), s.get("d")) for t, s in sorted(m.items())})
    virt = [evdev.InputDevice(p).name for p in evdev.list_devices()
            if (evdev.InputDevice(p).phys or "").startswith("bigforlinx-padmap/usb-bftest")]
    print("virtual:", virt)
    shot("after")
finally:
    if os.path.exists(path):
        os.unlink(path)
    time.sleep(2.5)
    pad.close(); kb.close()
