#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Send a Rockchip U-Boot hotkey through the debug UART during power-on.

The Forlinx/Rockchip U-Boot reads one console character early in board
init: Ctrl+B (0x02) reboots into BootROM download mode (MaskROM).
usage: send-hotkey.py [char-hex=02] [seconds=600] [/dev/ttyUSB0]
"""
import subprocess
import sys
import time

import serial

key = bytes([int(sys.argv[1], 16) if len(sys.argv) > 1 else 0x02])
secs = float(sys.argv[2]) if len(sys.argv) > 2 else 600
dev = sys.argv[3] if len(sys.argv) > 3 else "/dev/ttyUSB0"
s = serial.Serial(dev, 115200, timeout=0.02)
t0 = time.monotonic()
next_usb = 0.0
while time.monotonic() - t0 < secs:
    s.write(key)
    try:
        d = s.read(512)
    except serial.SerialException:
        time.sleep(0.2)
        continue
    txt = d.decode("utf-8", "replace").strip("\x00\r\n ") if d else ""
    if txt:
        print(f"[{time.strftime('%H:%M:%S')}] {txt}", flush=True)
    if time.monotonic() >= next_usb:
        next_usb = time.monotonic() + 1.0
        usb = subprocess.run(["lsusb", "-d", "2207:"], check=False, capture_output=True, text=True).stdout.strip()
        if usb:
            print(f"[{time.strftime('%H:%M:%S')}] USB Rockchip detectado: {usb}", flush=True)
            sys.exit(0)
print("tempo esgotado sem MaskROM", flush=True)
sys.exit(1)
