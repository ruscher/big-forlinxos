#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate the fallback EDID Big ForlinxOS uses when a display's EDID cannot
be read over DDC (the OK3576-C fails this with some cables/monitors, on the
factory system too).

Without an EDID the kernel knows nothing about the sink: it falls back to
1024x768 and logs "HDMI Sink doesn't support RGB" on every atomic commit.
This EDID describes a plain HDMI sink: RGB 8 bit, basic 2-channel audio and
conservative modes that virtually every display accepts.

  mkedid.py OUT [--preferred 1024x768|1280x720|1920x1080]
"""
import argparse
import struct
import sys

# name: (pixel clock kHz, hactive, hfp, hsync, hbp, vactive, vfp, vsync, vbp, hsync+, vsync+)
TIMINGS = {
    "1920x1080": (148500, 1920, 88, 44, 148, 1080, 4, 5, 36, True, True),   # CEA VIC 16
    "1280x720": (74250, 1280, 110, 40, 220, 720, 5, 5, 20, True, True),     # CEA VIC 4
    "1024x768": (65000, 1024, 24, 136, 160, 768, 3, 6, 29, False, False),   # VESA DMT
}


def dtd(name, box):
    clk, ha, hfp, hs, hbp, va, vfp, vs, vbp, hpos, vpos = TIMINGS[name]
    # image size: the mode's aspect ratio, fitted inside the display size (mm)
    hmm, vmm = box[0], round(box[0] * va / ha)
    if vmm > box[1]:
        hmm, vmm = round(box[1] * ha / va), box[1]
    hb, vb = hfp + hs + hbp, vfp + vs + vbp
    flags = 0x18 | (0x02 if hpos else 0) | (0x04 if vpos else 0)  # digital separate sync
    return bytes([
        (clk // 10) & 0xFF, (clk // 10) >> 8,
        ha & 0xFF, hb & 0xFF, ((ha >> 8) << 4) | (hb >> 8),
        va & 0xFF, vb & 0xFF, ((va >> 8) << 4) | (vb >> 8),
        hfp & 0xFF, hs & 0xFF, ((vfp & 0xF) << 4) | (vs & 0xF),
        ((hfp >> 8) << 6) | ((hs >> 8) << 4) | ((vfp >> 4) << 2) | (vs >> 4),
        hmm & 0xFF, vmm & 0xFF, ((hmm >> 8) << 4) | (vmm >> 8),
        0, 0, flags,
    ])


def text_descriptor(tag, text):
    body = text.encode("ascii")[:13]
    if len(body) < 13:
        body += b"\n" + b" " * (12 - len(body))
    return bytes([0, 0, 0, tag, 0]) + body


def range_limits():
    # 50-75 Hz vertical, 30-80 kHz horizontal, 160 MHz max pixel clock, default GTF (EDID 1.3)
    return bytes([0, 0, 0, 0xFD, 0, 50, 75, 30, 80, 16, 0x00, 0x0A]) + b" " * 6


def checksum(block):
    return bytes(block) + bytes([(-sum(block)) & 0xFF])


# Only modes up to the preferred one are declared: with an unknown display,
# never offer something larger than what is known to work.
ORDER = ("1024x768", "1280x720", "1920x1080")
VIC = {"1280x720": 4, "1920x1080": 16}


def smaller(preferred):
    return [m for m in reversed(ORDER[:ORDER.index(preferred)])]


def base_block(preferred):
    others = smaller(preferred)
    b = bytearray()
    b += b"\x00\xff\xff\xff\xff\xff\xff\x00"
    b += struct.pack(">H", (2 << 10) | (6 << 5) | 6)      # manufacturer "BFF"
    b += struct.pack("<H", 0x3576)                         # product code
    b += struct.pack("<I", 0)                              # serial
    b += bytes([48, 36])                                   # week 48, 2026
    b += bytes([1, 3])                                     # EDID 1.3
    va, ha = TIMINGS[preferred][5], TIMINGS[preferred][1]
    box = (520, round(520 * va / ha))                      # display size follows the preferred mode
    b += bytes([0x80, box[0] // 10, box[1] // 10, 0x78, 0x0E])  # digital, gamma 2.2, RGB, sRGB, preferred timing
    b += bytes([0xEE, 0x91, 0xA3, 0x54, 0x4C, 0x99, 0x26, 0x0F, 0x50, 0x54])  # sRGB-like chromaticity
    b += bytes([0x21, 0x08, 0x00])                         # established: 640x480@60, 800x600@60, 1024x768@60
    b += b"\x01\x01" * 8                                   # no standard timings
    b += dtd(preferred, box)
    b += dtd(others[0], box) if others else bytes([0, 0, 0, 0x10]) + bytes(14)  # else dummy descriptor
    b += range_limits()
    b += text_descriptor(0xFC, "BigForlinx")
    b += bytes([1])                                        # one extension block
    assert len(b) == 127
    return checksum(b)


def cea_block(preferred):
    # CTA VICs only when the preferred mode is one (its VIC must come first)
    vics = [VIC[m] for m in (preferred, *smaller(preferred)) if m in VIC]
    vdb = bytes([(2 << 5) | (len(vics) + 1), *vics, 1]) if preferred in VIC else b""  # + 640x480
    vcdb = bytes([(7 << 5) | 2, 0x00, 0x4A])               # selectable RGB range, underscanned
    adb = bytes([(1 << 5) | 3, 0x09, 0x07, 0x07])          # LPCM 2ch 32/44.1/48 kHz, 16/20/24 bit
    sadb = bytes([(4 << 5) | 3, 0x01, 0x00, 0x00])         # speakers: FL/FR
    vsdb = bytes([(3 << 5) | 6, 0x03, 0x0C, 0x00, 0x10, 0x00, 0x00])  # HDMI 1.x, physical address 1.0.0.0
    data = vdb + adb + sadb + vsdb + vcdb
    b = bytearray([0x02, 0x03, 4 + len(data), 0x80 | 0x40 | 0x01])  # underscan, basic audio, 1 native DTD
    b += data
    b += b"\x00" * (127 - len(b))
    return checksum(b)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--preferred", default="1024x768", choices=sorted(TIMINGS))
    a = ap.parse_args()
    edid = base_block(a.preferred) + cea_block(a.preferred)
    assert len(edid) == 256 and sum(edid[:128]) % 256 == 0 and sum(edid[128:]) % 256 == 0
    with open(a.out, "wb") as f:
        f.write(edid)


if __name__ == "__main__":
    sys.exit(main())
