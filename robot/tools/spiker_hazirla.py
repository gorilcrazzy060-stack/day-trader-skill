"""Goril spikerin kare parçalarını gorseller/1-restoran.jpg'den üretir (bir kez, elle çalıştırılır):
taban.jpg (720x692), agiz-1..6.jpg (ağız açıklığı), goz-1..2.jpg (göz kırpma). Sunucu yalnız bunları yapıştırır."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

R = Path(__file__).resolve().parents[1]
OUT = R / "backend/app/static/spiker"
BOX = (110, 10, 1150, 1010)          # fotoğraftan alınan alan (bardaklar dışarıda)
SIZE = (720, 692)
K = SIZE[0] / (BOX[2] - BOX[0])
MX = [578, 600, 620, 640, 660, 680, 700, 720, 740, 752, 762]
MY = [517, 520, 519, 512, 504, 497, 488, 478, 465, 450, 436]
MOUTH, EYES = (520, 380, 830, 720), (520, 240, 760, 340)     # parçaların fotoğraftaki yeri


def sample(a, xs, ys):
    h, w = a.shape[:2]
    xs, ys = np.clip(xs, 0, w - 1.001), np.clip(ys, 0, h - 1.001)
    x0, y0 = xs.astype(int), ys.astype(int)
    fx, fy = (xs - x0)[..., None], (ys - y0)[..., None]
    return (a[y0, x0] * (1 - fx) + a[y0, x0 + 1] * fx) * (1 - fy) + (a[y0 + 1, x0] * (1 - fx) + a[y0 + 1, x0 + 1] * fx) * fy


def smooth(v):
    v = np.clip(v, 0, 1)
    return v * v * (3 - 2 * v)


def mouth(a, D):
    h, w = a.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype("float32")
    line = np.interp(xs[0], MX, MY)
    t = np.clip((xs[0] - 578) / (762 - 578), 0, 1)
    prof = np.clip(np.sin(np.pi * t ** 0.92), 0, 1) ** 0.62                    # köşelerde 0, ortada 1
    up, dn = 0.16 * D * prof, D * prof
    top, bot = line - up, line + dn                            # açılan aralık
    depth = np.clip((ys - bot) / 90, 0, 1)
    wide = np.exp(-(((xs - 668) / 118) ** 4))                  # çene gövdesi dudaktan geniş hareket eder
    p = prof[None] * (1 - depth) + wide * depth
    fall = 1 - smooth((ys - 590) / 105)                        # çenenin altı kapüşonda biter
    low = sample(a, xs, ys - D * p * fall)
    uw = np.exp(-np.clip(line - ys, 0, None) / 38)             # üst dudak hafif kalkar
    high = sample(a, xs, ys + up * uw)
    out = np.where((ys <= top)[..., None], high, low)
    # ağız içi: koyu boşluk, üst dişler, dil
    v = np.clip((ys - top) / np.maximum(bot - top, 1), 0, 1)
    ins = np.stack([44 - 26 * v, 14 - 6 * v, 14 - 5 * v], -1)
    im = Image.new("L", (w, h)); d = ImageDraw.Draw(im)
    if D > 9:                                                  # tek tek üst dişler, dudağın altından başlar
        for i, x in enumerate(np.arange(612, 744, 14.5)):
            y = np.interp(x + 6, np.arange(w), top)
            d.rounded_rectangle((x, y - 8, x + 12.5, y + min(12, D * .42) * (1 - abs(i - 4) * .05)), 4, fill=235)
    teeth = np.asarray(im.filter(ImageFilter.GaussianBlur(1.1)), "float32")[..., None] / 255
    ins = ins * (1 - teeth) + np.array([206, 188, 160.]) * teeth * (0.62 + .38 * v[..., None])
    im = Image.new("L", (w, h)); d = ImageDraw.Draw(im)
    if D > 13:
        by = float(np.interp(668, np.arange(w), bot)); d.ellipse((614, by - D * .42, 726, by + D * .5), fill=255)
    tong = np.asarray(im.rotate(14, center=(668, 500)).filter(ImageFilter.GaussianBlur(4)), "float32")[..., None] / 255
    ins = ins * (1 - .85 * tong) + np.array([132, 58, 56.]) * .85 * tong
    m = ((ys > top) & (ys < bot) & (xs > 578) & (xs < 762)).astype("float32")
    m = np.asarray(Image.fromarray((m * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.3)), "float32")[..., None] / 255
    return out * (1 - m) + ins * m


def blink(a, k):
    h, w = a.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w].astype("float32")
    for cx, cy, rx, ry, tilt in ((560, 309, 29, 17, .03), (713, 282, 30, 18, -.12)):
        c = cy + (xs - cx) * tilt
        e = np.sqrt(np.clip(1 - ((xs - cx) / rx) ** 2, 0, 1))
        top, bot = c - ry * e, c + ry * .92 * e
        lid = top + (bot - top) * k                              # kapağın indiği yer
        src = top - 11 * np.clip((lid - ys) / np.maximum(lid - top + 1, 1), 0, 1) - 1
        s = sample(a, xs, src) * 1.12
        crease = np.exp(-((ys - lid) / 1.8) ** 2)[..., None] * .55
        m = ((ys > top - 1) & (ys < lid + 1) & (e > 0)).astype("float32")
        m = np.asarray(Image.fromarray((m * 255).astype("uint8")).filter(ImageFilter.GaussianBlur(1.2)), "float32")[..., None] / 255
        a = a * (1 - m) + s * (1 - crease) * m
    return a


def cut(a, box=None):
    im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")).crop(BOX).resize(SIZE, Image.LANCZOS)
    return im.crop(patch(box)) if box else im


def patch(b):
    return tuple(int(v) for v in ((b[0] - BOX[0]) * K, (b[1] - BOX[1]) * K, (b[2] - BOX[0]) * K, (b[3] - BOX[1]) * K))


if __name__ == "__main__":
    a = np.asarray(Image.open(R / "gorseller/1-restoran.jpg").convert("RGB"), "float32")
    OUT.mkdir(exist_ok=True)
    cut(a).save(OUT / "taban.jpg", quality=93)
    for i, D in enumerate((5, 11, 18, 25, 32, 39), 1):
        cut(mouth(a, D), MOUTH).save(OUT / f"agiz-{i}.jpg", quality=93)
    for i, k in enumerate((.55, 1), 1):
        cut(blink(a, k), EYES).save(OUT / f"goz-{i}.jpg", quality=93)
    print("ağız", patch(MOUTH)[:2], "göz", patch(EYES)[:2])
