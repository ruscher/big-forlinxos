#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Wrap a U-Boot hush script into a legacy uImage (IH_TYPE_SCRIPT).

Equivalent to `mkimage -A arm64 -O linux -T script -C none -d in out`, so the
image can be built on any host without uboot-tools.
"""
import struct
import sys
import time
import zlib
from pathlib import Path

IH_MAGIC = 0x27051956
IH_OS_LINUX, IH_ARCH_ARM64, IH_TYPE_SCRIPT, IH_COMP_NONE = 5, 22, 6, 0


def build(script: bytes, name: bytes = b"Big ForlinxOS boot selector",
          timestamp: int | None = None) -> bytes:
    # Script payload: table of sizes (one entry + 0 terminator), then data.
    payload = struct.pack(">II", len(script), 0) + script
    ts = int(time.time()) if timestamp is None else timestamp
    hdr = struct.pack(">IIIIIIIBBBB32s", IH_MAGIC, 0, ts, len(payload), 0, 0,
                      zlib.crc32(payload) & 0xFFFFFFFF, IH_OS_LINUX,
                      IH_ARCH_ARM64, IH_TYPE_SCRIPT, IH_COMP_NONE, name[:31])
    hcrc = zlib.crc32(hdr) & 0xFFFFFFFF
    hdr = hdr[:4] + struct.pack(">I", hcrc) + hdr[8:]
    return hdr + payload


def main() -> int:
    if len(sys.argv) != 3:
        print(f"usage: {sys.argv[0]} boot.cmd boot.scr", file=sys.stderr)
        return 2
    src = Path(sys.argv[1]).read_bytes()
    # SOURCE_DATE_EPOCH keeps the output reproducible.
    import os
    ts = int(os.environ.get("SOURCE_DATE_EPOCH", "0")) or None
    Path(sys.argv[2]).write_bytes(build(src, timestamp=ts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
