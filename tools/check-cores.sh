#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# check-cores.sh - run on the board (graphical session) after every update:
# does each installed 3D libretro core get a graphics context from this
# RetroArch? Arch Linux ARM's RetroArch is OpenGL ES only, and a core built
# for desktop OpenGL fails to load any game ("Requesting OpenGL context, but
# RetroArch is compiled against OpenGLES") - that is how Dreamcast, PS2 and
# N64 broke without anyone noticing (docs/25-COMPATIBILITY-MATRIX.md).
#
# Content is synthetic (a valid header, no game data); a core only has to get
# as far as asking for its context. Exit status 1 when any core is refused.
#
#   tools/check-cores.sh            DISPLAY=:0 by default
set -uo pipefail
export DISPLAY=${DISPLAY:-:0} XAUTHORITY=${XAUTHORITY:-$HOME/.Xauthority}
CORES=/usr/lib/libretro
CFG=/usr/share/bigforlinx/retroarch/bigforlinx.cfg
T=$(mktemp -d)
trap 'pkill -x retroarch 2>/dev/null; rm -rf "$T"' EXIT

python3 - "$T" <<'PY'
import struct, sys
t = sys.argv[1]
def pvd(sysid):
    d = bytearray(2048); d[0:7] = b"\x01CD001\x01"; d[8:40] = sysid.encode().ljust(32); return d
rom = bytearray(4 << 20); rom[0:4] = bytes.fromhex("80371240"); rom[0x20:0x34] = b"BFTEST N64          "
open(f"{t}/test.z64", "wb").write(rom)
iso = bytearray(8 << 20); iso[0:6] = b"GBFT01"; struct.pack_into(">I", iso, 0x1C, 0xC2339F3D)
open(f"{t}/test.iso", "wb").write(iso)
for name, mode, head in (("psx", "MODE2/2352", None), ("dc", "MODE1/2352", b"SEGA SEGAKATANA"),
                         ("sat", "MODE1/2352", b"SEGA SEGASATURN")):
    img = bytearray(2352 * 40); img[0:12] = b"\x00" + b"\xff" * 10 + b"\x00"
    if head:
        img[16:16 + len(head)] = head
    else:
        img[16 * 2352 + 24:16 * 2352 + 24 + 2048] = pvd("PLAYSTATION")
    open(f"{t}/{name}.bin", "wb").write(img)
    open(f"{t}/{name}.cue", "w").write(f'FILE "{name}.bin" BINARY\n  TRACK 01 {mode}\n    INDEX 01 00:00:00\n')
PY

refused=0
check() { # core content
	[[ -f $CORES/$1_libretro.so ]] || { printf '%-20s not installed\n' "$1"; return; }
	local log=$T/$1.log
	timeout -s KILL 15 retroarch --fullscreen -L "$CORES/$1_libretro.so" --appendconfig "$CFG" --verbose "$2" \
		>"$log" 2>&1
	local ctx verdict
	ctx=$(grep -oE 'Requesting [A-Za-z0-9]+ context' "$log" | awk '{print $2}' | sort -u | paste -sd, -)
	if grep -q 'compiled against OpenGLES' "$log" && ! grep -qE 'using OpenGL ES|Requesting OpenGLES[23] context' "$log"; then
		verdict="REFUSED (desktop OpenGL only)"; refused=1
	elif grep -qiE 'bios[^ ]* (not found|missing)|no bios' "$log" && [[ -z $ctx ]]; then
		verdict="not checked (needs a BIOS before asking for a context)"
	elif [[ -z $ctx ]]; then
		verdict="no hardware context (software renderer)"
	else
		verdict="ok"
	fi
	printf '%-20s %-28s %s\n' "$1" "${ctx:--}" "$verdict"
}
check mupen64plus_next "$T/test.z64"
check parallel_n64 "$T/test.z64"
check flycast "$T/dc.cue"
check play "$T/psx.cue"
check dolphin "$T/test.iso"
check mednafen_psx_hw "$T/psx.cue"
check duckstation "$T/psx.cue"
check kronos "$T/sat.cue"
exit $refused
