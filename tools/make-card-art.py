#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Abstract art for the home screen's glass cards (original, generated: no
third-party images). Flowing silk made of domain-warped noise, glowing
contour ribbons and soft light orbs, in each card's two colors.

    tools/make-card-art.py [OUT_DIR]   (default launcher/bigforlinx_home/qml/art)

Deterministic: the same seed gives the same image, so re-running it does
not change the files.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

W, H = 600, 720
CARDS = {
    # id: (tint, tint2, seed, ribbon frequency, flow angle)
    "games": ("#22d3ee", "#2563eb", 11, 2.6, 0.6),
    "remote": ("#a78bfa", "#7c3aed", 23, 2.2, -0.4),
    "media": ("#fb7185", "#be123c", 37, 2.8, 1.1),
    "desktop": ("#34d399", "#047857", 41, 2.4, -0.9),
    "system": ("#fbbf24", "#c2410c", 53, 2.7, 0.2),
    "settings": ("#94a3b8", "#334155", 67, 2.0, -1.3),
}


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], float) / 255


def value_noise(rng, shape, cells):
    """Smooth value noise: a random grid upsampled with a smoothstep."""
    gy, gx = cells
    grid = rng.random((gy + 2, gx + 2))
    y = np.linspace(0, gy, shape[0], endpoint=False)
    x = np.linspace(0, gx, shape[1], endpoint=False)
    yi, xi = y.astype(int), x.astype(int)
    fy, fx = y - yi, x - xi
    fy, fx = fy * fy * (3 - 2 * fy), fx * fx * (3 - 2 * fx)
    a = grid[yi][:, xi]
    b = grid[yi][:, xi + 1]
    c = grid[yi + 1][:, xi]
    d = grid[yi + 1][:, xi + 1]
    top = a + (b - a) * fx[None, :]
    bot = c + (d - c) * fx[None, :]
    return top + (bot - top) * fy[:, None]


def fbm(rng, shape, base=3, octaves=5):
    out = np.zeros(shape)
    amp, total = 1.0, 0.0
    for o in range(octaves):
        n = base * 2 ** o
        out += amp * value_noise(rng, shape, (n, max(1, int(n * shape[1] / shape[0]))))
        total += amp
        amp *= 0.5
    return out / total


def sample(field, yy, xx):
    """Bilinear lookup of field at float coordinates (clamped)."""
    h, w = field.shape
    yy = np.clip(yy, 0, h - 1.001)
    xx = np.clip(xx, 0, w - 1.001)
    y0, x0 = yy.astype(int), xx.astype(int)
    fy, fx = yy - y0, xx - x0
    a = field[y0, x0]
    b = field[y0, x0 + 1]
    c = field[y0 + 1, x0]
    d = field[y0 + 1, x0 + 1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def card(tint, tint2, seed, freq, angle):
    rng = np.random.default_rng(seed)
    c1, c2 = rgb(tint), rgb(tint2)
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    # domain warp: the noise pushed around by more noise -> flowing silk
    n = fbm(rng, (H, W), base=1, octaves=3)
    wx = (fbm(rng, (H, W), base=1, octaves=2) - 0.5) * W * 0.9
    wy = (fbm(rng, (H, W), base=1, octaves=2) - 0.5) * H * 0.9
    v = sample(n, yy + wy, xx + wx)
    v = (v - v.min()) / (v.max() - v.min())
    # flow direction: a gentle slope so the ribbons sweep across the card
    u = (xx / W) * np.cos(angle) + (yy / H) * np.sin(angle)
    phase = v * freq + u * 1.4
    ribbons = 0.5 + 0.5 * np.sin(phase * np.pi * 2)
    fine = np.power(0.5 + 0.5 * np.cos(phase * np.pi * 2 * 2.0), 60)   # thin bright threads
    # palette: deep shade -> tint2 -> tint -> light
    deep = c2 * 0.12
    t = np.clip(v * 0.55 + ribbons * 0.5, 0, 1)[..., None]
    col = np.where(t < 0.5, deep + (c2 - deep) * (t / 0.5), c2 + (c1 - c2) * ((t - 0.5) / 0.5))
    # light falls on the crests of the silk, the folds stay in shadow
    col = col * (0.35 + 0.75 * np.power(ribbons, 1.6)[..., None])
    col += (c1 * 0.5 + 0.5) * fine[..., None] * 0.45
    # soft light orbs (bokeh)
    for _ in range(5):
        cx, cy = rng.random() * W, rng.random() * H * 0.8
        r = rng.uniform(40, 150)
        k = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))
        col += (c1 * 0.7 + 0.3) * k[..., None] * rng.uniform(0.08, 0.22)
    # one big glow at the top right, where the light comes from
    k = np.exp(-((xx - W * 0.85) ** 2 + (yy + H * 0.05) ** 2) / (2 * (W * 0.45) ** 2))
    col += (c1 * 0.5 + 0.5) * k[..., None] * 0.35
    # film grain: no banding on the TV
    col += (rng.random((H, W, 1)) - 0.5) * 0.03
    col = np.clip(col, 0, 1) ** 0.95
    return Image.fromarray((col * 255).astype(np.uint8), "RGB")


def main():
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else \
        Path(__file__).resolve().parents[1] / "launcher/bigforlinx_home/qml/art"
    out.mkdir(parents=True, exist_ok=True)
    for name, args in CARDS.items():
        card(*args).save(out / f"{name}.jpg", quality=86, optimize=True, progressive=True)
        print(out / f"{name}.jpg")


if __name__ == "__main__":
    main()
