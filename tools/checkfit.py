#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify a FIT boot image the way the vendor U-Boot will read it:
every external blob 512-byte aligned and matching its sha256."""
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

img = Path(sys.argv[1]).read_bytes()
with tempfile.NamedTemporaryFile(suffix=".dtb") as t:
    t.write(img[:0x800]); t.flush()
    def get(node, prop, fmt="u"):
        return subprocess.check_output(["fdtget", "-t", fmt, t.name, node, prop], text=True).split()
    ok = True
    for name in ("fdt", "kernel", "resource"):
        n = f"/images/{name}"
        pos, size = int(get(n, "data-position")[0]), int(get(n, "data-size")[0])
        want = b"".join(int(x).to_bytes(4, "big") for x in get(n + "/hash", "value"))
        got = hashlib.sha256(img[pos:pos + size]).digest()
        good = got == want and pos % 512 == 0 and pos + size <= len(img)
        ok &= good
        print(f"{name:9s} pos=0x{pos:08x} size={size:9d} aligned={pos % 512 == 0} sha256={'OK' if got == want else 'MISMATCH'}")
    print("default conf:", get("/configurations", "default", "s")[0])
    # The vendor U-Boot also verifies the SHA-1 of each RSCE entry ("HASH(ce)")
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import rkresource
    n = "/images/resource"
    pos, size = int(get(n, "data-position")[0]), int(get(n, "data-size")[0])
    try:
        for name, blob, _ in rkresource.parse(img[pos:pos + size])[3]:
            print(f"  RSCE {name:16s} {len(blob):7d} bytes hash OK")
    except SystemExit as e:
        print("  RSCE:", e); ok = False
sys.exit(0 if ok else 1)
