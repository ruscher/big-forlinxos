# SPDX-License-Identifier: GPL-3.0-or-later
"""Controller navigation: which devices count as pads, and an unplugged pad
must not spin the reader thread (a deleted evdev fd stays readable)."""
import errno
import os
import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "launcher"))
from bigforlinx_home import gamepad
from PySide6.QtCore import QCoreApplication

APP = QCoreApplication.instance() or QCoreApplication([])
E = gamepad.E


@unittest.skipIf(gamepad.evdev is None, "python-evdev not installed")
class IsGamepad(unittest.TestCase):
    def test_pad(self):
        self.assertTrue(gamepad.is_gamepad([E.BTN_SOUTH, E.BTN_EAST, E.BTN_START]))

    def test_plain_keyboard(self):
        self.assertFalse(gamepad.is_gamepad([E.KEY_A, E.KEY_SPACE, E.KEY_ENTER]))

    def test_virtual_keyboard_with_every_key(self):
        # Sunshine's "libvirtualhid Keyboard" announces BTN_SOUTH too
        self.assertFalse(gamepad.is_gamepad(range(0x2ff)))


class DeadDevice:
    """select() says readable, read() fails with ENODEV - an unplugged pad."""
    name = "gone pad"

    def __init__(self):
        self.r, self.w = os.pipe()
        os.write(self.w, b"x")
        self.reads = 0
        self.closed = False

    def fileno(self):
        return self.r

    def read(self):
        self.reads += 1
        raise OSError(errno.ENODEV, "No such device")

    def close(self):
        self.closed = True
        os.close(self.r)
        os.close(self.w)


@unittest.skipIf(gamepad.evdev is None, "python-evdev not installed")
class UnpluggedDevice(unittest.TestCase):
    def test_dead_fd_is_dropped_not_spun(self):
        pad = gamepad.GamepadInput.__new__(gamepad.GamepadInput)
        gamepad.QObject.__init__(pad)
        pad.game_running = False
        pad._held, pad._dir_state, pad._next_repeat = {}, {}, {}
        pad._stop, pad._lock = threading.Event(), threading.Lock()
        dev = DeadDevice()
        pad._devices = {"/dev/input/event99": dev}
        t = threading.Thread(target=pad._loop, daemon=True)
        t.start()
        time.sleep(0.6)
        pad._stop.set()
        t.join(2)
        self.assertTrue(dev.closed)
        self.assertEqual(pad._devices, {})
        self.assertEqual(dev.reads, 1)


if __name__ == "__main__":
    unittest.main()
