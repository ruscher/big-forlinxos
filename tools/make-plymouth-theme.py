#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Images of the Big ForlinxOS boot splash (Plymouth theme "bigforlinx"):
the logo (branding/logo.png), a spinning arc in the logo's cyan-to-blue and
the progress bar's track and fill. Sized for 1080p; the theme's script
scales them to the screen.

    tools/make-plymouth-theme.py [OUT_DIR]
        (default rootfs/overlay/usr/share/plymouth/themes/bigforlinx)

Deterministic: re-running it gives the same files.
"""
import math
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

TOP = Path(__file__).resolve().parents[1]
LOGO = TOP / "branding" / "logo.png"
CYAN, BLUE = (0x22, 0xd3, 0xee), (0x00, 0x62, 0xff)   # the logo's gradient
LOGO_PX = 300           # logo height at 1080p (the hexagon; the glow adds a margin)
GLOW = 36               # glow radius around the hexagon, at 1080p
SPIN_PX = 44            # spinner diameter at 1080p
SPIN_FRAMES = 30
BAR_W, BAR_H = 440, 6
SS = 4                  # supersampling for smooth edges


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def logo(out: Path) -> None:
    """The logo on a soft cyan glow: its hexagon is black, like the screen,
    and would otherwise show only its shine and the letter."""
    im = Image.open(LOGO).convert("RGBA")
    im.thumbnail((LOGO_PX, LOGO_PX), Image.LANCZOS)
    size = (im.width + 2 * GLOW, im.height + 2 * GLOW)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    canvas.paste(im, (GLOW, GLOW))
    alpha = canvas.getchannel("A")
    halo = alpha.filter(ImageFilter.GaussianBlur(GLOW / 2.2))
    halo = halo.point(lambda v: round(v * 0.55))
    glow = Image.new("RGBA", size, CYAN + (0,))
    glow.putalpha(ImageChops.subtract(halo, alpha.point(lambda v: v // 2)))
    glow.alpha_composite(canvas)
    glow.save(out / "logo.png", optimize=True)


def spinner(out: Path) -> None:
    """An arc of 270 degrees whose tail fades out, turned 12 degrees a frame."""
    n = SPIN_PX * SS
    width = 4.5 * SS
    for f in range(SPIN_FRAMES):
        im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        start = f * 360 / SPIN_FRAMES
        steps = 90
        for i in range(steps):
            t = i / steps                      # 0 = tail, 1 = head
            a0 = start + 270 * t
            a1 = start + 270 * (i + 1.6) / steps
            c = mix(BLUE, CYAN, t) + (round(255 * t ** 1.4),)
            box = (width / 2, width / 2, n - width / 2, n - width / 2)
            d.arc(box, a0, a1, fill=c, width=round(width))
        # round head
        a = math.radians(start + 270)
        r = (n - width) / 2
        cx, cy = n / 2 + r * math.cos(a), n / 2 + r * math.sin(a)
        d.ellipse((cx - width / 2, cy - width / 2, cx + width / 2, cy + width / 2), fill=CYAN + (255,))
        im = im.resize((SPIN_PX, SPIN_PX), Image.LANCZOS)
        im.save(out / f"spinner-{f:02d}.png", optimize=True)


def bar(out: Path) -> None:
    w, h = BAR_W * SS, BAR_H * SS
    track = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(track).rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=(255, 255, 255, 38))
    track.resize((BAR_W, BAR_H), Image.LANCZOS).save(out / "bar-track.png", optimize=True)
    fill = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grad = Image.new("RGBA", (w, h))
    for x in range(w):
        c = mix(CYAN, BLUE, x / (w - 1)) + (255,)
        for y in range(h):
            grad.putpixel((x, y), c)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=h // 2, fill=255)
    fill.paste(grad, (0, 0), mask)
    fill.resize((BAR_W, BAR_H), Image.LANCZOS).save(out / "bar-fill.png", optimize=True)


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else TOP / "rootfs/overlay/usr/share/plymouth/themes/bigforlinx"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("spinner-*.png"):
        old.unlink()
    logo(out)
    spinner(out)
    bar(out)
    print(f"plymouth theme images written to {out}")


if __name__ == "__main__":
    main()
