#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""The "bigforlinx-hidden" cursor theme: one transparent 1x1 Xcursor.

The game mode's compositor (cage) draws its default cursor in the middle of
the TV until a program takes the pointer - for ever, on a TV nobody moves a
mouse on. bigforlinx-session gives cage this theme; the launcher draws its
own pointer (it fades out after 10 s still), and games and the browser get
the normal theme back (app.py _game_env).

    tools/mkcursor-hidden.py [DIR]   (default rootfs/overlay/usr/share/icons/bigforlinx-hidden)
"""
import os
import struct
import sys
from pathlib import Path

IMAGE = 0xFFFD0002
NAMES = ("left_ptr", "arrow", "top_left_arrow", "pointer", "hand2", "text", "xterm", "watch", "wait")


def xcursor(size: int = 24) -> bytes:
    header = struct.pack("<4sIII", b"Xcur", 16, 0x10000, 1)
    toc = struct.pack("<III", IMAGE, size, 16 + 12)
    image = struct.pack("<IIIIIIIII", 36, IMAGE, size, 1, 1, 1, 0, 0, 0) + struct.pack("<I", 0)
    return header + toc + image


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path(__file__).resolve().parents[1] / "rootfs/overlay/usr/share/icons/bigforlinx-hidden"
    cursors = out / "cursors"
    cursors.mkdir(parents=True, exist_ok=True)
    (out / "index.theme").write_text("[Icon Theme]\nName=Big ForlinxOS hidden\n"
                                     "Comment=An invisible pointer for the game mode's compositor\n")
    (cursors / "default").write_bytes(xcursor())
    for name in NAMES:
        link = cursors / name
        if link.is_symlink() or link.exists():
            link.unlink()
        os.symlink("default", link)
    print(out)


if __name__ == "__main__":
    main()
