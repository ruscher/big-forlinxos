#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Write a FIT image to the OK3576-C "boot" partition from MaskROM, unattended.
# Sends Ctrl+B on the debug UART until the board shows up in MaskROM (the
# user only power-cycles it), writes the image, verifies what the USB loader
# can read back (it cannot read above LBA 65535; U-Boot checks the rest by
# sha256), reboots and records the serial boot log.
#
# usage: tools/flash-boot-maskrom.sh boot.itb [serial-log]
set -Eeuo pipefail
TOP=$(cd "$(dirname "$0")/.." && pwd)
IMG=$1
LOG=${2:-/tmp/bigforlinx-serial.log}
LOADER=${LOADER:?set LOADER=/path/to/rk3576_loader_*.bin}
BOOT_LBA=$((0x8000))
python3 "$TOP/tools/checkfit.py" "$IMG"

echo "== waiting for MaskROM (power-cycle the board) =="
python3 "$TOP/tools/send-hotkey.py" 02 1800
sleep 1
rkdeveloptool db "$LOADER" >/dev/null
sleep 3
for _ in 1 2 3 4 5 6 7 8 9 10; do   # the USB loader needs a few seconds to init
	rkdeveloptool ppt 2>/dev/null | grep -q "00008000  boot" && break
	sleep 2
done
rkdeveloptool ppt | grep -q "00008000  boot" || { echo "unexpected partition table"; exit 1; }
echo "== writing $(stat -c %s "$IMG") bytes at LBA $BOOT_LBA =="
rkdeveloptool wl $BOOT_LBA "$IMG" >/dev/null
chk=$(( (65536 - BOOT_LBA) ))
tmp=$(mktemp)
rkdeveloptool rl $BOOT_LBA $chk "$tmp" >/dev/null
cmp -n $((chk * 512)) "$tmp" "$IMG" && echo "== first $((chk / 2048)) MiB verified =="
rm -f "$tmp"
nohup python3 - "$LOG" >/dev/null 2>&1 <<'PY' &
import serial, sys, time
s = serial.Serial("/dev/ttyUSB0", 115200, timeout=0.1)
out = open(sys.argv[1], "w")
t0 = time.monotonic()
while time.monotonic() - t0 < 300:
    d = s.read(8192)
    if d:
        out.write(d.decode("utf-8", "replace").replace("\0", "")); out.flush()
PY
sleep 1
rkdeveloptool rd
echo "== rebooted; serial log: $LOG =="
