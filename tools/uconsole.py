#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Talk to the board's debug UART (U-Boot / Linux console).

usage:
  uconsole.py [--dev /dev/ttyUSB0] read [seconds]          dump output
  uconsole.py [--dev ...] cmd "<command>" [seconds]        send a line, print reply
  uconsole.py [--dev ...] stop-autoboot [seconds]          spam Ctrl-C/space at boot
The OK3576-C debug port is a CP2102N at 1 500 000 baud.
"""
import argparse
import sys
import time

import serial


def drain(s: serial.Serial, seconds: float, until: bytes | None = None) -> bytes:
    out = b""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        chunk = s.read(4096)
        if chunk:
            out += chunk
            sys.stdout.write(chunk.decode("utf-8", "replace"))
            sys.stdout.flush()
            if until and out.rstrip().endswith(until):
                break
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", default="/dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=1500000)
    ap.add_argument("action", choices=["read", "cmd", "stop-autoboot"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    s = serial.Serial(a.dev, a.baud, timeout=0.1)
    if a.action == "read":
        drain(s, float(a.args[0]) if a.args else 3)
    elif a.action == "cmd":
        line, secs = a.args[0], float(a.args[1]) if len(a.args) > 1 else 5
        s.reset_input_buffer()
        s.write(line.encode() + b"\r")
        drain(s, secs, until=b"=>")
    else:
        secs = float(a.args[0]) if a.args else 60
        end = time.monotonic() + secs
        buf = b""
        while time.monotonic() < end:
            s.write(b"\x03 ")
            chunk = s.read(4096)
            if chunk:
                buf += chunk
                sys.stdout.write(chunk.decode("utf-8", "replace"))
                sys.stdout.flush()
                if buf.rstrip().endswith(b"=>"):
                    print("\n[uconsole] U-Boot prompt reached")
                    return 0
        print("\n[uconsole] no prompt", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
