#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a FIT image the Rockchip/Forlinx vendor U-Boot accepts.

Same layout as the factory boot image of the OK3576-C:
  images/fdt, images/kernel, images/resource with external data,
  configuration "conf", Rockchip placeholder load addresses, sha256 hashes,
  and every data blob at a 512-byte aligned position (the vendor U-Boot
  reads "resource" by block number; an unaligned blob fails its hash and
  the board stops at the Forlinx anti-clone check).

usage: mkfit.py --fdt board.dtb --kernel Image --resource resource.bin -o boot.itb
"""
import argparse
import hashlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HEADER_SPACE = 0x800   # first data blob position, as in the factory image
ALIGN = 0x200


def align(v: int, a: int = ALIGN) -> int:
    return (v + a - 1) // a * a


def cells(data: bytes) -> str:
    return " ".join(f"0x{int.from_bytes(data[i:i + 4], 'big'):08x}" for i in range(0, len(data), 4))


def build(fdt: bytes, kernel: bytes, resource: bytes, timestamp: int) -> bytes:
    blobs = [("fdt", fdt), ("kernel", kernel), ("resource", resource)]
    pos, layout = HEADER_SPACE, []
    for name, data in blobs:
        layout.append((name, pos, data))
        pos = align(pos + len(data))
    total = pos

    def node(name, p, data):
        extra = {
            "fdt": 'type = "flat_dt";\n\t\t\tarch = "arm64";\n\t\t\tcompression = "none";\n\t\t\tload = <0xffffff00>;',
            "kernel": 'type = "kernel";\n\t\t\tarch = "arm64";\n\t\t\tos = "linux";\n\t\t\tcompression = "none";\n'
                      '\t\t\tentry = <0xffffff01>;\n\t\t\tload = <0xffffff01>;',
            "resource": 'type = "multi";\n\t\t\tarch = "arm64";\n\t\t\tcompression = "none";',
        }[name]
        digest = hashlib.sha256(data).digest()
        return (f"\t\t{name} {{\n\t\t\tdata-size = <0x{len(data):x}>;\n\t\t\tdata-position = <0x{p:x}>;\n"
                f"\t\t\t{extra}\n\t\t\thash {{\n\t\t\t\tvalue = <{cells(digest)}>;\n"
                f"\t\t\t\talgo = \"sha256\";\n\t\t\t}};\n\t\t}};\n")

    dts = ("/dts-v1/;\n/ {\n"
           f"\ttimestamp = <0x{timestamp:x}>;\n\tdescription = \"Big ForlinxOS\";\n"
           f"\ttotalsize = <0x{total:x}>;\n\t#address-cells = <0x01>;\n\timages {{\n"
           + "".join(node(*x) for x in layout) +
           "\t};\n\tconfigurations {\n\t\tdefault = \"conf\";\n\t\tconf {\n"
           "\t\t\tfdt = \"fdt\";\n\t\t\tkernel = \"kernel\";\n\t\t\tmulti = \"resource\";\n"
           "\t\t};\n\t};\n};\n")
    with tempfile.TemporaryDirectory() as tmp:
        src, out = os.path.join(tmp, "h.dts"), os.path.join(tmp, "h.dtb")
        Path(src).write_text(dts)
        subprocess.run(["dtc", "-q", "-I", "dts", "-O", "dtb", "-o", out, src], check=True)
        header = Path(out).read_bytes()
    if len(header) > HEADER_SPACE:
        sys.exit(f"FIT header too large ({len(header)} bytes)")
    img = bytearray(total)
    img[:len(header)] = header
    for _, p, data in layout:
        img[p:p + len(data)] = data
    return bytes(img)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fdt", required=True)
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--resource", required=True)
    ap.add_argument("-o", "--output", required=True)
    a = ap.parse_args()
    ts = int(os.environ.get("SOURCE_DATE_EPOCH", time.time()))
    rd = lambda p: Path(p).read_bytes()
    resource = rd(a.resource)
    if resource[:4] != b"RSCE":
        sys.exit("resource image must start with RSCE")
    img = build(rd(a.fdt), rd(a.kernel), resource, ts)
    tmp = a.output + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(img)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, a.output)
    print(f"mkfit: {a.output} ({len(img)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
