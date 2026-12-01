#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Art for the home screen's cards, in the wallpaper's language (original,
generated: no third-party images): big hexagons with brushed-metal bevelled
frames, a fine honeycomb mesh in the cells around, a glossy black centre
cell (where the card's icon sits, like the logo on the wallpaper) and neon
light leaking along its edges in the card's color.

    tools/make-card-art.py [OUT_DIR]   (default launcher/bigforlinx_home/qml/art)

Deterministic: re-running it gives the same files.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

W, H = 960, 680                     # wide enough for the expanded card
CARDS = {
    # id: (neon color, centre cell offset in hex units, neon segments)
    "games": ("#22d3ee", (0.0, 0.0), (0, 3)),
    "remote": ("#a78bfa", (0.25, -0.1), (1, 4)),
    "media": ("#fb7185", (-0.2, 0.05), (5, 2)),
    "desktop": ("#34d399", (0.15, 0.1), (0, 3)),
    "system": ("#fbbf24", (-0.1, -0.05), (1, 4)),
    "settings": ("#60a5fa", (0.2, 0.0), (5, 2)),
    "store": ("#fb923c", (-0.15, 0.1), (2, 5)),
    "browser": ("#38bdf8", (0.1, -0.1), (3, 0)),
}
BIG = 250.0                         # big hexagon apothem (px)
FRAME = 9.0                         # its metal frame (px)
SMALL = 11.0                        # mesh hexagon apothem (px)


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def hex_sdf(px, py, a):
    """Signed distance to a flat-top hexagon of apothem a (< 0 inside)."""
    kx, ky = -0.866025404, 0.5
    x, y = np.abs(px), np.abs(py)
    dot = np.minimum(kx * y + ky * x, 0.0)          # rotated: vertices left/right
    x, y = x - 2 * dot * ky, y - 2 * dot * kx
    t = 0.577350269 * a
    y_c = np.clip(y, -t, t)
    dx, dy = x - a, y - y_c
    return np.hypot(dx, dy) * np.sign(dx)


def nearest_center(x, y, a):
    """Local coordinates in the nearest cell of a flat-top hex tiling."""
    r = a / 0.866025404                             # circumradius
    sx, sy = 3 * r, 2 * a
    best = None
    for ox, oy in ((0.0, 0.0), (1.5 * r, a)):
        cx = np.round((x - ox) / sx) * sx + ox
        cy = np.round((y - oy) / sy) * sy + oy
        d = (x - cx) ** 2 + (y - cy) ** 2
        if best is None:
            best = [d, x - cx, y - cy, cx, cy]
        else:
            m = d < best[0]
            for i, v in enumerate((d, x - cx, y - cy, cx, cy)):
                best[i] = np.where(m, v, best[i])
    return best[1], best[2], best[3], best[4]


def blur(a, radius):
    im = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(radius)), float) / 255


def card(neon_hex, offset, segments):
    neon = rgb(neon_hex)
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    # big cells: the centre one sits in the middle of the card (+ a nudge)
    r_big = BIG / 0.866025404
    x0 = W / 2 + offset[0] * r_big
    y0 = H * 0.46 + offset[1] * BIG
    lx, ly, cx, cy = nearest_center(xx - x0, yy - y0, BIG)
    d_big = hex_sdf(ly, lx, BIG)                    # (y, x): vertices left/right
    centre = (np.abs(cx) < 1) & (np.abs(cy) < 1)

    # fine honeycomb mesh in the surrounding cells
    sx, sy, _, _ = nearest_center(xx, yy, SMALL)
    d_small = hex_sdf(sy, sx, SMALL)
    face = np.clip(-d_small / 2.2, 0, 1)            # 0 on the mesh lines
    # bevel: the cell faces lit from the top left
    shade = np.clip(0.5 - (sx * 0.6 + sy * 0.8) / (SMALL * 2.2), 0, 1)
    mesh = 0.04 + 0.09 * face * (0.55 + 0.45 * shade)
    mesh += 0.11 * (1 - face) * np.clip(1 - np.abs(d_small) / 1.6, 0, 1) * 0.6
    # the whole picture darker toward the edges
    vig = 1 - 0.55 * np.clip(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.7)) ** 2, 0, 1)
    base = mesh * vig

    # glossy black centre cell with a soft diagonal sheen
    sheen = np.exp(-(((xx - x0) * 0.55 + (yy - y0) * 0.85 + BIG * 0.5) / (BIG * 0.55)) ** 2) * 0.10
    gloss = 0.012 + sheen + 0.05 * np.clip(1 + d_big / BIG, 0, 1) ** 6
    val = np.where(centre & (d_big < 0), gloss, base)
    col = np.repeat(val[..., None], 3, axis=2)
    col *= np.array([0.94, 0.97, 1.0])              # a cold, steel black

    # brushed-metal frames on every big hexagon
    t = np.clip(1 - np.abs(d_big + FRAME * 0.15) / FRAME, 0, 1)
    light = 0.25 + 0.95 * np.clip(0.5 - (lx * 0.5 + ly * 0.85) / (r_big * 1.5), 0, 1)
    ridge = np.power(t, 0.6) * (0.35 + 0.65 * light)
    edge_hi = np.clip(1 - np.abs(d_big + FRAME * 0.55) / 1.4, 0, 1) * 0.6   # bright inner lip
    edge_lo = np.clip(1 - np.abs(d_big - FRAME * 0.75) / 1.6, 0, 1) * 0.5   # dark outer groove
    metal = np.clip(ridge * 0.85 + edge_hi, 0, 1)
    col = col * (1 - t[..., None]) + metal[..., None] * np.array([0.86, 0.89, 0.93])
    col *= (1 - edge_lo[..., None])

    # neon light leaking along two edges of the centre cell
    ang = np.arctan2(ly, lx)                        # which of the six edges
    seg = np.floor((ang + np.pi) / (np.pi / 3)) % 6
    along = ((ang + np.pi) % (np.pi / 3)) / (np.pi / 3)      # 0..1 along the edge
    line = np.clip(1 - np.abs(d_big + 1) / 4.5, 0, 1) * centre
    glow_mask = np.zeros_like(line)
    for s in segments:
        fade = np.clip(np.sin(along * np.pi) * 1.4 - 0.1, 0, 1) ** 1.5
        glow_mask += line * (seg == s) * fade
    glow_mask = np.clip(glow_mask, 0, 1)
    bloom = blur(glow_mask, 3) * 2.2 + blur(glow_mask, 10) * 2.6 + blur(glow_mask, 30) * 2.4 + blur(glow_mask, 70) * 1.6
    col += glow_mask[..., None] * (neon * 0.75 + 0.25) * 1.3 + bloom[..., None] * neon * 1.7
    # faint color reflection inside the glossy cell
    col += (blur(glow_mask, 90) * 0.6)[..., None] * neon * (centre & (d_big < 0))[..., None]

    col += (np.random.default_rng(7).random((H, W, 1)) - 0.5) * 0.012   # no banding
    col = np.clip(col, 0, 1)
    return Image.fromarray((col * 255).astype(np.uint8), "RGB")


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path(__file__).resolve().parents[1] / "launcher/bigforlinx_home/qml/art"
    out.mkdir(parents=True, exist_ok=True)
    for name, args in CARDS.items():
        card(*args).save(out / f"{name}.jpg", quality=88, optimize=True, progressive=True)
        print(out / f"{name}.jpg")


if __name__ == "__main__":
    main()
