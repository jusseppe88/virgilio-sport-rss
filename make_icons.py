"""Draws the PWA icons (TV set with a ball) into ./icons with Pillow."""
from pathlib import Path

from PIL import Image, ImageDraw

BG = (13, 17, 23)
SCREEN = (11, 18, 32)
ACCENT = (96, 165, 250)
WHITE = (249, 250, 251)
S = 1024  # drawing canvas; downsampled for smooth edges


def draw(maskable: bool) -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if maskable:
        d.rectangle([0, 0, S, S], fill=BG)
        scale = 0.72  # keep artwork inside the maskable safe zone
    else:
        d.rounded_rectangle([0, 0, S - 1, S - 1], radius=int(S * 0.22), fill=BG)
        scale = 0.86

    def p(v):  # map 0..1 design units into the centred artwork box
        off = (1 - scale) / 2
        return int((off + v * scale) * S)

    lw = max(4, int(S * scale * 0.045))
    # antenna
    d.line([p(0.36), p(0.10), p(0.50), p(0.24)], fill=ACCENT, width=lw)
    d.line([p(0.64), p(0.10), p(0.50), p(0.24)], fill=ACCENT, width=lw)
    # body
    d.rounded_rectangle([p(0.08), p(0.24), p(0.92), p(0.84)],
                        radius=int(S * scale * 0.08), fill=SCREEN, outline=ACCENT, width=lw)
    # feet
    d.line([p(0.26), p(0.84), p(0.22), p(0.92)], fill=ACCENT, width=lw)
    d.line([p(0.74), p(0.84), p(0.78), p(0.92)], fill=ACCENT, width=lw)
    # ball
    cx, cy, r = p(0.50), p(0.54), int(S * scale * 0.20)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=WHITE)
    pr = r * 0.36
    import math
    pent = [(cx + pr * math.sin(2 * math.pi * k / 5), cy - pr * math.cos(2 * math.pi * k / 5)) for k in range(5)]
    d.polygon(pent, fill=BG)
    for k in range(5):
        a = 2 * math.pi * k / 5
        x1, y1 = cx + pr * math.sin(a), cy - pr * math.cos(a)
        x2, y2 = cx + r * 0.98 * math.sin(a), cy - r * 0.98 * math.cos(a)
        d.line([x1, y1, x2, y2], fill=BG, width=max(3, int(r * 0.08)))
    return img


def main():
    out = Path(__file__).with_name("icons")
    out.mkdir(exist_ok=True)
    plain, mask = draw(False), draw(True)
    for size in (192, 512):
        plain.resize((size, size), Image.LANCZOS).save(out / f"icon-{size}.png")
    mask.resize((512, 512), Image.LANCZOS).save(out / "icon-maskable-512.png")
    mask.convert("RGB").resize((180, 180), Image.LANCZOS).save(out / "apple-touch-icon.png")


if __name__ == "__main__":
    main()
