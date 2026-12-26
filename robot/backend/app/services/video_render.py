"""Sunucu tarafı video üretimi: ekran kaydı YOK. Ajan konuşmasını ve fiyat verisini Pillow ile çizip ffmpeg ile dikey (9:16) MP4 yapar.
Seslendirme isteğe bağlıdır (edge-tts + internet); yoksa sessiz ses kanallı video çıkar. Pillow ve ffmpeg yoksa açık hata verir."""
from __future__ import annotations

import asyncio
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading

from app.core import runtime

W, H, FPS = 720, 1280, 15
ONE = threading.Lock()                      # sunucuda aynı anda tek video yapılır: ikisi birden belleği doldurup sunucuyu düşürüyordu
AG_COLOR = {"spotter": "#38bdf8", "prior": "#a78bfa", "edge": "#f59e0b", "kelly": "#22c55e", "closer": "#f97316", "taker": "#ef4444", "kurucu": "#eab308"}
AG_LET = {"spotter": "S", "prior": "P", "edge": "E", "kelly": "K", "closer": "C", "taker": "T"}
ORDER = ["spotter", "prior", "edge", "kelly", "closer", "taker"]
_FONTS = [os.environ.get("STUDIO_FONT", ""), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/Library/Fonts/Arial Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"]


def ffmpeg_exe() -> str | None:
    """Sistemdeki ffmpeg; yoksa `pip install imageio-ffmpeg` ile gelen paketli ffmpeg (ayrı kurulum gerekmez)."""
    w = shutil.which("ffmpeg")
    if w:
        return w
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


def tools_status() -> dict:
    try:
        import PIL  # noqa: F401
        pil = True
    except ImportError:
        pil = False
    try:
        import edge_tts  # noqa: F401
        tts = True
    except ImportError:
        tts = False
    return {"pillow": pil, "ffmpeg": bool(ffmpeg_exe()), "tts": tts}


def _font(size: int):
    from PIL import ImageFont
    for p in _FONTS:
        if p and os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    raise RuntimeError("Türkçe karakterli yazı tipi bulunamadı (STUDIO_FONT ortam değişkenine .ttf yolu verin).")


def _wrap(draw, text, font, maxw):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


def _bg():
    from PIL import Image
    im = Image.new("RGB", (W, H)); px = im.load()
    for y in range(H):
        k = y / H; c = (int(8 + 10 * k), int(10 + 8 * k), int(24 + 26 * (1 - abs(k - .4))))
        for x in range(W):
            px[x, y] = c
    return im


def _holo(im, t, col):
    """Hareketli perspektif zemin ızgarası + paralaks parçacıklar + tarama çizgisi (hologram/4D hissi)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(im, "RGBA"); hz = 700
    for k in range(-8, 9):
        x_top = W / 2 + k * 40; x_bot = W / 2 + k * 260
        d.line([(x_top, hz), (x_bot, H)], fill=(56, 189, 248, 38), width=1)
    ph = (t * 0.6) % 1.0
    for j in range(12):
        z = ((j + ph) / 12) ** 2.2; y = hz + (H - hz) * z
        d.line([(0, y), (W, y)], fill=(56, 189, 248, int(20 + 60 * z)), width=1)
    for q in range(26):
        sp = 0.15 + (q % 5) * 0.08; px = (q * 97 + math.sin(t * sp + q) * 40) % W; py = (q * 191 - t * 40 * sp * 4) % H; r = 1 + q % 3
        d.ellipse([px - r, py - r, px + r, py + r], fill=(125, 211, 252, 90))
    sy = (t * 220) % H
    d.rectangle([0, sy, W, sy + 3], fill=(125, 211, 252, 30))
    return im


def _chart_xy(series, box, ext=()):
    x0, y0, x1, y1 = box; lo, hi = min(list(series) + list(ext)), max(list(series) + list(ext)); rng = (hi - lo) or 1.0
    return lambda i: (x0 + (x1 - x0) * i / max(1, len(series) - 1), y1 - (y1 - y0) * (series[i] - lo) / rng), (lambda v: y1 - (y1 - y0) * (v - lo) / rng)


def render_thumb(path: str, text: str, sym: str, side: int) -> None:
    from PIL import Image, ImageDraw
    im = _bg(); d = ImageDraw.Draw(im); f1, f2 = _font(86), _font(44)
    col = "#22c55e" if side > 0 else "#ef4444" if side < 0 else "#a78bfa"
    d.rectangle([0, 0, W, 16], fill=col); y = 300
    for ln in _wrap(d, text.upper(), f1, W - 90)[:5]:
        d.text((45, y), ln, font=f1, fill="#ffffff"); y += 104
    d.text((45, 1060), sym, font=f2, fill=col); d.text((45, 1130), "CANLI ANALİZ", font=f2, fill="#94a3b8"); im.save(path)


def _envelope(path: str | None, n_frames: int) -> list[float]:
    """Ses dosyasından kare başına ses şiddeti (0..1): avatarın ağzı bununla oynar (dudak senkronu)."""
    if not path:
        return []
    try:
        import numpy as np
        r = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", path, "-f", "s16le", "-ac", "1", "-ar", "8000", "-"], capture_output=True)
        a = np.frombuffer(r.stdout, dtype=np.int16).astype("float32") / 32768.0
        w = max(1, int(8000 / FPS)); m = len(a) // w
        if m == 0:
            return []
        e = np.sqrt((a[: m * w].reshape(m, w) ** 2).mean(axis=1)); ref = float(np.percentile(e, 92)) or 1.0
        e = np.clip(e / ref, 0, 1.0) ** 0.8
        sm = np.convolve(e, [0.25, 0.5, 0.25], mode="same")
        return [float(x) for x in sm[:n_frames + 5]]
    except Exception:  # noqa: BLE001
        return []


def _avatar(p: dict, mouth: float, t: float, R: int = 88, ring: str = "#38bdf8", joy: float = 0.4):
    """Canlı sunucu portresi: göz kırpar, kafa hafif sallanır, ağız sese göre açılır. Kurgusal karakter (gerçek kişi değil)."""
    from PIL import Image, ImageDraw
    SS = 3; S = 2 * R * SS; im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im); c = S // 2; U = R * SS
    skin = tuple(p["skin"]); dark = tuple(int(v * 0.82) for v in skin); hair = tuple(p["hair"]); fem = p["gender"] == "K"
    bob = math.sin(t * 2.1) * 0.025 * U + (mouth * 0.015 * U); sway = math.sin(t * 1.3) * 0.02 * U; cx = c + sway; cy = c + bob
    d.ellipse([0, 0, S - 1, S - 1], fill=(15, 23, 42, 255))
    # holografik arka ışık
    for k in range(5):
        r2 = U * (0.95 - k * 0.13); d.ellipse([c - r2, c - r2 * 0.9, c + r2, c + r2 * 0.9], outline=(56, 189, 248, 28 + k * 6), width=SS)
    shirt = [(37, 99, 235), (190, 24, 93), (21, 128, 61), (126, 34, 206), (51, 65, 85), (180, 83, 9)][sum(map(ord, p["key"])) % 6]
    d.ellipse([cx - 0.85 * U, cy + 0.62 * U, cx + 0.85 * U, cy + 1.55 * U], fill=shirt + (255,))
    d.rectangle([cx - 0.14 * U, cy + 0.35 * U, cx + 0.14 * U, cy + 0.72 * U], fill=dark + (255,))
    if p["style"] == "uzun":
        d.ellipse([cx - 0.62 * U, cy - 0.78 * U, cx + 0.62 * U, cy + 0.82 * U], fill=hair + (255,)); d.rectangle([cx - 0.62 * U, cy + 0.1 * U, cx + 0.62 * U, cy + 0.82 * U], fill=hair + (255,))
    elif p["style"] == "topuz":
        d.ellipse([cx - 0.24 * U, cy - 0.98 * U, cx + 0.24 * U, cy - 0.58 * U], fill=hair + (255,))
    d.ellipse([cx - 0.46 * U, cy - 0.66 * U, cx + 0.46 * U, cy + 0.52 * U], fill=skin + (255,))
    d.pieslice([cx - 0.46 * U, cy - 0.6 * U, cx + 0.46 * U, cy + 0.52 * U], 20, 160, fill=tuple(int(v * 0.93) for v in skin) + (255,))      # çene gölgesi
    for sx in (-1, 1):
        d.ellipse([cx + sx * 0.27 * U - 0.09 * U, cy + 0.08 * U, cx + sx * 0.27 * U + 0.09 * U, cy + 0.2 * U], fill=(min(255, skin[0] + 8), max(0, skin[1] - 28), max(0, skin[2] - 24), 255))         # yanak
    d.ellipse([cx - 0.52 * U, cy - 0.1 * U, cx - 0.44 * U, cy + 0.14 * U], fill=skin + (255,)); d.ellipse([cx + 0.44 * U, cy - 0.1 * U, cx + 0.52 * U, cy + 0.14 * U], fill=skin + (255,))
    if p["extra"] == "sakal":
        d.pieslice([cx - 0.47 * U, cy - 0.66 * U, cx + 0.47 * U, cy + 0.53 * U], 50, 130, fill=hair + (255,))
        d.ellipse([cx - 0.24 * U, cy + 0.17 * U, cx + 0.24 * U, cy + 0.4 * U], fill=skin + (255,))
    # saç üst kısmı
    if fem:
        d.pieslice([cx - 0.5 * U, cy - 0.74 * U, cx + 0.5 * U, cy + 0.2 * U], 180, 360, fill=hair + (255,)); d.polygon([(cx - 0.5 * U, cy - 0.2 * U), (cx - 0.1 * U, cy - 0.62 * U), (cx + 0.42 * U, cy - 0.3 * U), (cx + 0.1 * U, cy - 0.5 * U)], fill=skin + (255,))
    else:
        d.pieslice([cx - 0.5 * U, cy - 0.76 * U, cx + 0.5 * U, cy + 0.02 * U], 185, 355, fill=hair + (255,))
    # gözler
    blink = (t % 3.4) < 0.14; ey = cy - 0.12 * U; lift = 0.02 * U * mouth
    for sx in (-1, 1):
        ex = cx + sx * 0.19 * U
        if blink:
            d.line([ex - 0.07 * U, ey, ex + 0.07 * U, ey], fill=(30, 20, 20, 255), width=2 * SS)
        else:
            d.ellipse([ex - 0.075 * U, ey - 0.05 * U, ex + 0.075 * U, ey + 0.05 * U], fill=(250, 250, 250, 255)); gx = ex + math.sin(t * 0.9) * 0.012 * U
            d.ellipse([gx - 0.035 * U, ey - 0.035 * U, gx + 0.035 * U, ey + 0.035 * U], fill=(40, 28, 22, 255))
        d.line([ex - 0.09 * U, ey - 0.11 * U - lift, ex + 0.09 * U, ey - 0.13 * U - lift], fill=hair + (255,), width=3 * SS)
        if fem and not blink:
            d.line([ex - 0.08 * U, ey - 0.05 * U, ex - 0.1 * U, ey - 0.08 * U], fill=(20, 15, 15, 255), width=2 * SS); d.line([ex + 0.08 * U, ey - 0.05 * U, ex + 0.1 * U, ey - 0.08 * U], fill=(20, 15, 15, 255), width=2 * SS)
    if p["extra"] == "gozluk":
        for sx in (-1, 1):
            ex = cx + sx * 0.19 * U; d.ellipse([ex - 0.12 * U, ey - 0.09 * U, ex + 0.12 * U, ey + 0.09 * U], outline=(15, 23, 42, 255), width=3 * SS)
        d.line([cx - 0.07 * U, ey, cx + 0.07 * U, ey], fill=(15, 23, 42, 255), width=3 * SS)
    d.line([cx, ey + 0.05 * U, cx - 0.03 * U, cy + 0.14 * U], fill=dark + (255,), width=2 * SS); d.line([cx - 0.03 * U, cy + 0.14 * U, cx + 0.04 * U, cy + 0.15 * U], fill=dark + (255,), width=2 * SS)
    # ağız
    my = cy + 0.29 * U; mw = (0.15 + 0.04 * mouth) * U; mh = (0.012 + 0.11 * mouth) * U
    lip = (190, 70, 90, 255) if fem else (160, 70, 70, 255)
    if mouth < 0.06:
        d.arc([cx - mw * (1 + 0.3 * joy), my - 0.05 * U - 0.03 * U * joy, cx + mw * (1 + 0.3 * joy), my + 0.05 * U + 0.05 * U * joy], 15, 165, fill=lip, width=3 * SS)
    else:
        d.ellipse([cx - mw, my - mh * 0.4, cx + mw, my + mh], fill=(110, 28, 40, 255)); d.rectangle([cx - mw * 0.7, my - mh * 0.3, cx + mw * 0.7, my + mh * 0.05], fill=(245, 245, 245, 255)) if mouth > 0.35 else None
        d.arc([cx - mw, my - mh * 0.4 - 0.03 * U, cx + mw, my + mh], 0, 180, fill=(150, 50, 60, 255), width=2 * SS)
    if mouth > 0.25:      # konuşurken el hareketi
        hx = cx + 0.62 * U + math.sin(t * 6) * 0.05 * U; hy = cy + 0.92 * U - mouth * 0.3 * U - abs(math.sin(t * 4)) * 0.12 * U
        d.ellipse([hx - 0.15 * U, hy - 0.12 * U, hx + 0.15 * U, hy + 0.14 * U], fill=skin + (255,)); [d.ellipse([hx - 0.13 * U + k * 0.065 * U, hy - 0.26 * U, hx - 0.07 * U + k * 0.065 * U, hy - 0.06 * U], fill=skin + (255,)) for k in range(4)]
    im = im.rotate(math.sin(t * 1.1) * 2.5 + (mouth - 0.3) * 1.8, resample=Image.BICUBIC, center=(c, c))       # kafa eğimi
    out = im.resize((2 * R, 2 * R), Image.LANCZOS); mask = Image.new("L", (2 * R, 2 * R), 0); ImageDraw.Draw(mask).ellipse([0, 0, 2 * R - 1, 2 * R - 1], fill=255)
    out.putalpha(Image.composite(out.getchannel("A"), Image.new("L", out.size, 0), mask))
    rd = ImageDraw.Draw(out); w = 4 + int(3 * mouth); rd.ellipse([w // 2, w // 2, 2 * R - 1 - w // 2, 2 * R - 1 - w // 2], outline=ring, width=w)
    return out


def _fmt_px(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".") if x >= 1000 else (f"{x:.2f}" if x >= 10 else f"{x:.4f}").replace(".", ",")


def _holo_chart(im, box, pts, t, col, last_val=None):
    """Hologram grafik: parlayan çizgi (bulanık ışık), altında yarı saydam dolgu, parallax gölge çizgi, akan parçacıklar, tarama ışını ve nabız atan son nokta."""
    from PIL import Image, ImageDraw, ImageFilter
    x0, y0, x1, y1 = box; w, h = x1 - x0, y1 - y0
    if len(pts) < 2:
        return
    loc = [(x - x0, y - y0) for x, y in pts]
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0)); gd = ImageDraw.Draw(glow); rgb = tuple(int(col.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    fill = Image.new("RGBA", (w, h), (0, 0, 0, 0)); fd = ImageDraw.Draw(fill)
    for x, y in loc:      # dikey gradyan dolgu çubukları
        for yy in range(int(y), h, 3):
            a = max(0, int(70 * (1 - (yy - y) / max(1, h - y + 1)))); fd.line([(x, yy), (x, yy + 2)], fill=rgb + (a // 3,))
    fd.polygon(loc + [(loc[-1][0], h), (loc[0][0], h)], fill=rgb + (22,))
    gd.line(loc, fill=rgb + (200,), width=11, joint="curve"); glow = glow.filter(ImageFilter.GaussianBlur(7))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0)); ld = ImageDraw.Draw(layer)
    ld.line([(x - 7, y + 9) for x, y in loc], fill=rgb + (70,), width=3)        # derinlik gölgesi (4D parallax)
    ld.line([(x - 14, y + 18) for x, y in loc], fill=rgb + (35,), width=2)
    ld.line(loc, fill=rgb + (255,), width=5, joint="curve"); ld.line(loc, fill=(255, 255, 255, 235), width=2)
    n = len(loc)
    for q in range(7):    # çizgi boyunca akan parçacıklar
        u = ((t * 0.45 + q / 7) % 1.0) * (n - 1); i = int(u); fr = u - i; j = min(n - 1, i + 1)
        px = loc[i][0] + (loc[j][0] - loc[i][0]) * fr; py = loc[i][1] + (loc[j][1] - loc[i][1]) * fr
        ld.ellipse([px - 5, py - 5, px + 5, py + 5], fill=(255, 255, 255, 60)); ld.ellipse([px - 2, py - 2, px + 2, py + 2], fill=(255, 255, 255, 255))
    ex, ey = loc[-1]; ld.line([(ex, 0), (ex, h)], fill=rgb + (60,), width=1)   # tarama ışını
    for k, a in ((26, 40), (18, 70), (10, 120)):
        r2 = k + 3 * math.sin(t * 7); ld.ellipse([ex - r2, ey - r2, ex + r2, ey + r2], outline=rgb + (a,), width=2)
    ld.ellipse([ex - 6, ey - 6, ex + 6, ey + 6], fill=(255, 255, 255, 255))
    base = im.crop(box).convert("RGBA"); base = Image.alpha_composite(base, fill); base = Image.alpha_composite(base, glow); base = Image.alpha_composite(base, layer)
    im.paste(base.convert("RGB"), (x0, y0))
    if last_val is not None:
        d = ImageDraw.Draw(im); f = _font(22); tag = _fmt_px(last_val); tw = d.textlength(tag, font=f) + 22; tx = min(x1 - tw - 4, x0 + ex + 14); ty = max(y0 + 4, y0 + ey - 36)
        d.rounded_rectangle((tx, ty, tx + tw, ty + 32), 10, fill="#0b1224", outline=col, width=2); d.text((tx + 11, ty + 4), tag, font=f, fill="#ffffff")



def _holo_fx(im, t, col):
    """Hologram arka plan: dönen tel kafes küre, eğik halkalar, tarama çizgisi ve yükselen ışık parçacıkları."""
    from PIL import Image, ImageDraw
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov); rgb = tuple(int(col.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)); cx, cy, R = W // 2, 470, 270
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=rgb + (40,), width=2)
    for k in range(-3, 4):
        yy = cy + k * R / 4; rr = (R * R - (k * R / 4) ** 2) ** 0.5; d.ellipse([cx - rr, yy - rr * 0.12, cx + rr, yy + rr * 0.12], outline=rgb + (28,), width=1)
    for k in range(6):
        a = t * 0.7 + k * math.pi / 6; w = abs(math.cos(a)) * R; d.ellipse([cx - w, cy - R, cx + w, cy + R], outline=rgb + (34,), width=1)
    for q, (rr, sp) in enumerate(((R + 36, 0.5), (R + 70, -0.35))):
        a0 = (t * sp * 57) % 360; d.arc([cx - rr, cy - rr * 0.32, cx + rr, cy + rr * 0.32], a0, a0 + 110, fill=rgb + (130,), width=3); d.arc([cx - rr, cy - rr * 0.32, cx + rr, cy + rr * 0.32], a0 + 180, a0 + 250, fill=rgb + (90,), width=2)
    sy = int((t * 260) % (H + 80)) - 40
    for k in range(18):
        d.line([(0, sy + k), (W, sy + k)], fill=rgb + (int(34 * (1 - k / 18)),))
    for q in range(26):
        x = (q * 97 + 31) % W; y = H - ((t * (40 + q * 7) + q * 131) % H); d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=rgb + (140,))
    return Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")




def plan_timeline(lines, durs, hook_sec=2.5, end_sec=3.0):
    """[(tür, başlangıç, süre, indeks)] — bölüm zamanlarını da verir (YouTube bölümleri için)."""
    tl, t = [("hook", 0.0, hook_sec, -1)], hook_sec
    for i, d in enumerate(durs):
        tl.append(("line", t, d, i)); t += d
    tl.append(("end", t, end_sec, -1)); return tl


def _voice_of(aid: str, host: dict | None):
    """(ses, hız, ton): her kişinin kendi sesi; Türkçe sinir sesi yalnızca kadın Emel / erkek Ahmet olduğundan hız ve ton farkı verilir."""
    from app.services import personas
    p = host if (aid == "narrator" and host) else personas.get(aid)
    return p["voice"], p["rate"], p["pitch"]


def _natural(text):
    """Düz okumayı kırar: virgül/nokta sonrası kısa nefes payı, rakam-sembol okunuşu."""
    return text.replace(" R ", " ar ").replace("$", " dolar").replace("%", " yüzde ")


def synth_audio(lines, workdir, voice="tr-TR-EmelNeural", host=None):
    """Her satır için mp3 üretir; edge-tts yok/başarısız ise None döner."""
    try:
        import edge_tts
    except ImportError:
        return None
    out = []
    try:
        for i, (_a, _n, text) in enumerate(lines):
            v, rate, pitch = _voice_of(_a, host)
            p = os.path.join(workdir, f"v{i}.mp3"); asyncio.run(edge_tts.Communicate(_natural(text), v, rate=rate, pitch=pitch).save(p)); out.append(p)
    except Exception:  # noqa: BLE001
        return None
    return out


def _dur(path):
    """Süre: ffprobe gerekmez, `ffmpeg -i` çıktısından okunur."""
    r = subprocess.run([ffmpeg_exe(), "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", r.stderr)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def render_clip(out_path: str, **kw) -> dict:
    with ONE:
        return _render_clip(out_path, **kw)


def _render_clip(out_path: str, *, hook: str, sym: str, side: int, series: list[float], levels: dict, lines: list[tuple[str, str, str]], end_title: str, end_sub: str, footer: str, voice: bool = True, phases: list | None = None, speak_hook: bool = False, chips: list | None = None, host: dict | None = None, progress=None) -> dict:
    """lines: [(ajan_id, ajan_adı, metin)]. Dönen: {sec, timeline, audio}."""
    st = tools_status()
    if not (st["pillow"] and st["ffmpeg"]):
        raise RuntimeError("Video için Pillow ve ffmpeg gerekir: pip install Pillow imageio-ffmpeg")
    from PIL import Image, ImageDraw
    work = tempfile.mkdtemp(prefix="gatclip_")
    try:
        mp3 = synth_audio(lines, work, host=host) if voice else None
        hmp3 = None
        if voice and speak_hook and mp3:
            hw = os.path.join(work, "h"); os.makedirs(hw, exist_ok=True); hh = synth_audio([("narrator", "", hook)], hw, host=host); hmp3 = hh[0] if hh else None
        hsec = max(2.5, _dur(hmp3) + 0.4) if hmp3 else 2.5
        durs = [max(2.0, (_dur(mp3[i]) + 0.2) if mp3 else len(t) / 13.0 + 0.8) for i, (_a, _n, t) in enumerate(lines)]
        tl = plan_timeline(lines, durs, hook_sec=hsec); total = tl[-1][1] + tl[-1][2]; n = int(total * FPS)
        from app.services import personas as _pe
        env_l = [_envelope(mp3[i], 10 ** 6) if mp3 else [] for i in range(len(lines))]; env_h = _envelope(hmp3, 10 ** 6)
        host = host or _pe.get("narrator"); chart_hi = [v for v in levels.values() if v is not None]
        bg = _bg(); fB, fM, fS, fT, fH = _font(34), _font(26), _font(20), _font(40), _font(58)
        box = (40, 250, 680, 640); col = "#22c55e" if side > 0 else "#ef4444" if side < 0 else "#a78bfa"
        s = [float(x) for x in series][-60:] or [0.0, 0.0]
        pt, yv = _chart_xy(s, box, [v for v in levels.values() if v is not None]); chart_end = tl[-1][1]
        cmd = [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
        silent = os.path.join(work, "a.m4a")
        # ses: her bölüm için ses ya da sessizlik
        ac = [ffmpeg_exe(), "-y", "-loglevel", "error"]; flt = ""
        for j, (kind, _t0, dur, idx) in enumerate(tl):
            if kind == "line" and mp3:
                ac += ["-i", mp3[idx]]
            elif kind == "hook" and hmp3:
                ac += ["-i", hmp3]
            else:
                ac += ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=24000:cl=mono"]
            flt += f"[{j}:a]aformat=sample_rates=24000:channel_layouts=mono,apad=pad_dur={dur:.2f},atrim=0:{dur:.2f}[a{j}];"
        flt += "".join(f"[a{j}]" for j in range(len(tl))) + f"concat=n={len(tl)}:v=0:a=1[aout]"
        r = subprocess.run(ac + ["-filter_complex", flt, "-map", "[aout]", "-c:a", "aac", silent], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("ses hatası: " + r.stderr[-300:])
        cmd += ["-i", silent, *([] if runtime.light() else ["-vf", "scale=1080:1920:flags=lanczos"]), "-c:v", "libx264", "-preset", "veryfast",
                *(["-tune", "zerolatency", "-threads", "1", "-x264-params", "ref=1"] if runtime.light() else []), "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", out_path]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        for fi in range(n):
            if progress and fi % max(1, n // 20) == 0:
                try:
                    progress(fi / max(1, n))
                except Exception:  # noqa: BLE001
                    pass
            t = fi / FPS; seg = next((x for x in tl if x[1] <= t < x[1] + x[2]), tl[-1]); kind, t0, dur, idx = seg
            im = _holo_fx(_holo(bg.copy(), t, col), t, col); d = ImageDraw.Draw(im)
            pass
            if kind == "hook":
                y = 380
                for ln in _wrap(d, hook, fH, W - 90)[:6]:
                    d.text((45, y), ln, font=fH, fill="#ffffff"); y += 76
                d.text((45, y + 20), sym, font=fT, fill=col)
            elif kind == "end":
                y = 360
                for ln in _wrap(d, end_title, fH, W - 90)[:3]:
                    d.text((45, y), ln, font=fH, fill=col); y += 76
                for ln in _wrap(d, end_sub, fB, W - 90)[:6]:
                    d.text((45, y + 24), ln, font=fB, fill="#e2e8f0"); y += 46
            else:
                d.text((270, 66), sym, font=fT, fill="#ffffff"); d.text((270, 130), (f"{phases[idx]['label']} {phases[idx]['pct']}" if phases else {1: "YÖN: YUKARI", -1: "YÖN: AŞAĞI", 0: "YÖN: BELİRSİZ"}[side]), font=fM, fill=(phases[idx]["color"] if phases else col))
                d.rounded_rectangle(box, 14, outline="#334155", width=2)
                if phases:
                    ph = phases[idx]; prog = min(1.0, (t - t0) / max(0.6, dur * 0.8)); k = max(2, int(ph["i0"] + (ph["i1"] - ph["i0"]) * prog) + 1)
                else:
                    k = max(2, int(len(s) * min(1.0, t / max(1.0, chart_end * 0.85))))
                pts = [pt(i) for i in range(k)]
                if phases:
                    sx, sy_ = pt(0); d.ellipse([sx - 7, sy_ - 7, sx + 7, sy_ + 7], outline="#e2e8f0", width=3); d.text((sx + 12, sy_ - 30), "BAŞLANGIÇ", font=fS, fill="#e2e8f0")
                if phases:
                    col = phases[idx]["color"]
                if len(pts) > 1:
                    _holo_chart(im, box, pts, t, col, s[min(len(s) - 1, k - 1)]); d = ImageDraw.Draw(im)
                    if phases:
                        hp = pts[phases[idx]["i0"]:]
                        if len(hp) > 1:
                            d.line(hp, fill=phases[idx]["color"], width=8)
                for nm, c in (("entry", "#e2e8f0"), ("stop", "#ef4444"), ("target", "#22c55e")):
                    v = levels.get(nm)
                    if v is not None and (not phases or phases[idx].get("lv")) and (phases or min(s) * 0.98 <= v <= max(s) * 1.02):
                        y = min(max(yv(v), box[1] + 2), box[3] - 2)
                        for xx in range(box[0], box[2], 16):
                            d.line([(xx, y), (xx + 8, y)], fill=c, width=2)
                        d.text((box[0] + 6, y - 22), {"entry": "GİRİŞ", "stop": "STOP", "target": "HEDEF"}[nm], font=fS, fill=c)
                aid, nm_, text = lines[idx]; cx0 = 60
                for a in ([] if phases else ORDER):
                    on = a == aid; rad = 30 + (6 * (0.5 + 0.5 * math.sin(t * 9)) if on else 0); cx = cx0 + ORDER.index(a) * 120
                    d.ellipse([cx - rad, 700 - rad, cx + rad, 700 + rad], fill="#0f172a", outline=AG_COLOR[a], width=5 if on else 2); pass
                if phases and chips:
                    cx = 40
                    for ct, cc in chips:
                        tw = d.textlength(ct, font=fS) + 28; d.rounded_rectangle((cx, 676, cx + tw, 718), 20, fill="#0f172a", outline=cc, width=3); d.text((cx + 14, 686), ct, font=fS, fill=cc); cx += tw + 12
                d.rounded_rectangle((40, 790, 680, 1130), 22, fill="#111a2e", outline=(phases[idx]["color"] if phases else AG_COLOR.get(aid, "#64748b")), width=3)
                y = 830
                shown = text[: int(len(text) * min(1.0, (t - t0) / max(0.8, dur * 0.7)) + 1)]
                for ln in _wrap(d, shown, fB, 590)[:7]:
                    d.text((64, y), ln, font=fB, fill="#f1f5f9"); y += 44
            if kind == "line":
                aid_, _n_, _t_ = lines[idx]; sp = host if aid_ == "narrator" else _pe.get(aid_); e = env_l[idx]; fr = int((t - t0) * FPS)
                mo = e[fr] if fr < len(e) else (0.0 if mp3 else (0.35 + 0.35 * math.sin(t * 13) if (t - t0) < dur * 0.8 else 0.0))
            elif kind == "hook":
                sp = host; e = env_h; fr = int(t * FPS); mo = e[fr] if fr < len(e) else (0.0 if hmp3 else 0.0)
            else:
                sp = host; mo = 0.0
            av = _avatar(sp, mo, t, R=100, joy=sp.get("joy", 0.4), ring=(phases[idx]["color"] if (phases and kind == "line") else AG_COLOR.get(lines[idx][0], "#38bdf8") if kind == "line" else "#38bdf8"))
            im.paste(av, (34, 20), av); d = ImageDraw.Draw(im)
            d.text((270, 184), sp["name"], font=fM, fill="#e2e8f0"); d.text((270, 218), sp["title"], font=_font(16), fill="#94a3b8")
            fy = 1190
            for ln in _wrap(d, footer, fS, W - 80)[:3]:
                d.text((40, fy), ln, font=fS, fill="#94a3b8"); fy += 26
            p.stdin.write(im.tobytes())
        p.stdin.close(); err = p.stderr.read().decode()[-300:]; p.wait()
        if p.returncode:
            raise RuntimeError("ffmpeg hatası: " + err)
        return {"sec": round(total, 1), "timeline": [(k, round(a, 1), round(b, 1), i) for k, a, b, i in tl], "audio": bool(mp3)}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def concat_clips(paths: list[str], out_path: str) -> None:
    work = tempfile.mkdtemp(prefix="gatcat_")
    try:
        lst = os.path.join(work, "l.txt")
        with open(lst, "w", encoding="utf-8") as f:
            for p in paths:
                f.write("file '" + p.replace("'", "'\\''") + "'\n")
        r = subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", out_path], capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError("birleştirme hatası: " + r.stderr[-300:])
    finally:
        shutil.rmtree(work, ignore_errors=True)
