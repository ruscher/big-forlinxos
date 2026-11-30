import time

from evdev import AbsInfo, UInput
from evdev import ecodes as e

axis = AbsInfo(0, -32768, 32767, 16, 128, 0); trig = AbsInfo(0, 0, 255, 0, 0, 0); hat = AbsInfo(0, -1, 1, 0, 0, 0)
cap = {e.EV_KEY: [e.BTN_SOUTH, e.BTN_EAST, e.BTN_NORTH, e.BTN_WEST, e.BTN_TL, e.BTN_TR, e.BTN_SELECT, e.BTN_START,
                  e.BTN_MODE, e.BTN_THUMBL, e.BTN_THUMBR],
       e.EV_ABS: [(e.ABS_X, axis), (e.ABS_Y, axis), (e.ABS_RX, axis), (e.ABS_RY, axis), (e.ABS_Z, trig),
                  (e.ABS_RZ, trig), (e.ABS_HAT0X, hat), (e.ABS_HAT0Y, hat)]}
ui = UInput(cap, name="Microsoft X-Box 360 pad", vendor=0x045E, product=0x028E, version=0x110, bustype=e.BUS_USB)
time.sleep(16)
def tap(c, n):
    for _ in range(n):
        ui.write(e.EV_KEY, c, 1); ui.syn(); time.sleep(0.2); ui.write(e.EV_KEY, c, 0); ui.syn(); time.sleep(0.3)
tap(e.BTN_NORTH, 3)      # xpad's X button (BTN_X)
tap(e.BTN_WEST, 1)       # xpad's Y button (BTN_Y)
tap(e.BTN_SELECT, 2); tap(e.BTN_START, 4); tap(e.BTN_TL, 5)
time.sleep(2); ui.close()
