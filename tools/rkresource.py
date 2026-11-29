#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit a Rockchip "RSCE" resource image (the FIT "resource" item).

The Forlinx U-Boot takes the kernel command line from /chosen/bootargs of
the rk-kernel.dtb stored here (not from the FIT fdt). This tool rewrites only
that property and keeps every other byte of the DTB and the logos.

usage:
  rkresource.py list resource.bin
  rkresource.py set-bootargs resource.bin out.bin "<bootargs>"
"""
import hashlib
import os
import struct
import subprocess
import sys
import tempfile

BLK = 512


def parse(data: bytes):
    if data[:4] != b"RSCE":
        raise SystemExit("not a RSCE resource image")
    hdr_blocks, tbl_off, ent_blocks = data[8], data[9], data[10]
    count = struct.unpack_from("<I", data, 12)[0]
    entries = []
    for i in range(count):
        e = data[(tbl_off + i * ent_blocks) * BLK:(tbl_off + (i + 1) * ent_blocks) * BLK]
        if e[:4] != b"ENTR":
            raise SystemExit(f"bad entry {i}")
        name = e[4:HASH_OFF].split(b"\0")[0].decode()
        off, size = struct.unpack_from("<II", e, 260)
        blob = data[off * BLK:off * BLK + size]
        hsize = struct.unpack_from("<I", e, HASH_SIZE_OFF)[0]
        if hsize and e[HASH_OFF:HASH_OFF + hsize] != entry_hash(blob, hsize):
            raise SystemExit(f"entry {name}: stored hash does not match content")
        entries.append((name, blob, e))
    return data[:tbl_off * BLK], tbl_off, ent_blocks, entries


# ENTR layout (Rockchip resource v1 with hash):
#   0 "ENTR" | 4 name[220] | 224 hash[32] | 256 hash_size | 260 blk_offset | 264 size
HASH_OFF, HASH_SIZE_OFF = 224, 256


def entry_hash(blob: bytes, size: int) -> bytes:
    if size == 20:
        return hashlib.sha1(blob).digest()
    if size == 32:
        return hashlib.sha256(blob).digest()
    return b""


def build(head: bytes, tbl_off: int, ent_blocks: int, entries) -> bytes:
    pos = tbl_off + len(entries) * ent_blocks          # first data block
    table, blobs = b"", b""
    for name, blob, raw in entries:
        e = bytearray(raw)
        struct.pack_into("<II", e, 260, pos, len(blob))
        hsize = struct.unpack_from("<I", e, HASH_SIZE_OFF)[0]
        if hsize:
            # U-Boot verifies this hash ("HASH(ce)") before using the DTB
            e[HASH_OFF:HASH_OFF + hsize] = entry_hash(blob, hsize)
        table += bytes(e)
        padded = blob + b"\0" * (-len(blob) % BLK)
        blobs += padded
        pos += len(padded) // BLK
    return head + table + blobs


def set_bootargs(data: bytes, bootargs: str) -> bytes:
    head, tbl_off, ent_blocks, entries = parse(data)
    out = []
    for name, blob, raw in entries:
        if name == "rk-kernel.dtb":
            with tempfile.TemporaryDirectory() as t:
                p = os.path.join(t, "k.dtb")
                open(p, "wb").write(blob)
                subprocess.run(["fdtput", "-t", "s", p, "/chosen", "bootargs", bootargs], check=True)
                new = open(p, "rb").read()
                got = subprocess.check_output(["fdtget", "-t", "s", p, "/chosen", "bootargs"], text=True).strip()
                assert got == bootargs, "bootargs not applied"
                # everything except /chosen must be unchanged
                for f, b in (("a.dtb", blob), ("b.dtb", new)):
                    open(os.path.join(t, f), "wb").write(b)
                da = subprocess.check_output(["dtc", "-q", "-I", "dtb", "-O", "dts", os.path.join(t, "a.dtb")], text=True)
                db = subprocess.check_output(["dtc", "-q", "-I", "dtb", "-O", "dts", os.path.join(t, "b.dtb")], text=True)
                diff = [x for x in set(da.splitlines()) ^ set(db.splitlines())]
                assert all("bootargs" in x for x in diff), f"unexpected DTB change: {diff[:3]}"
            blob = new
        out.append((name, blob, raw))
    return build(head, tbl_off, ent_blocks, out)


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "list":
        _, _, _, entries = parse(open(sys.argv[2], "rb").read())
        for name, blob, _ in entries:
            print(f"{name:20s} {len(blob):8d} bytes")
        return 0
    if len(sys.argv) == 5 and sys.argv[1] == "set-bootargs":
        new = set_bootargs(open(sys.argv[2], "rb").read(), sys.argv[4])
        open(sys.argv[3], "wb").write(new)
        print(f"rkresource: {sys.argv[3]} ({len(new)} bytes)")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
