"""Bir piyasanın Telegram'a giden resmi: fiyat, saatlik mum grafiği, ajan kararı ve 5 ajanın oyu.
Resimdeki her değer Ajan Masası çıktısından (agent_desk) gelir; ekrandaki listeyle aynı hesaptır."""
from __future__ import annotations

import io
import threading
import time
from datetime import datetime
from pathlib import Path

from app.markets.registry import get_instrument, venue_is_open
from app.services.trade_messages import FOOT, price

_DIR = Path(__file__).resolve().parents[1] / "static"
_LOCK = threading.Lock()                # 512 MB sunucuda aynı anda tek resim
W, H = 1080, 1350
BG, PANEL, LINE, TEXT, MUTED, UP, DOWN, AMBER = "#12120d", "#1c1c15", "#3a392b", "#f1ece0", "#aca692", "#0ecb81", "#f6465d", "#e8953a"
ACCENT = {"Kripto": "#f59e0b", "Forex": "#3b82f6", "Hisse": "#22c55e", "Endeksler": "#a78bfa", "Emtia": "#eab308", "Vadeli": "#ef4444"}
VOTE = {"LONG": ("AL", UP), "SHORT": ("SAT", DOWN), "FLAT": ("NÖTR", MUTED), "PASS": ("GEÇ", MUTED)}
ROLE = {"spotter": "Yön ve güç", "prior": "Geçmiş başarı", "edge": "Avantaj", "kelly": "Pozisyon boyutu", "closer": "Çıkış planı"}


def rows() -> dict[str, tuple[str, str]]:
    from app.services.agent_playbook import ARMY
    return {n: (m, s) for n, m, s in ARMY}


def verdict(r: dict) -> tuple[str, str]:
    n = next(a for a in r["agents"] if a["id"] == "taker")["metrics"]["agree"]
    return ("AL" if r["side"] == "LONG" else "SAT", UP if r["side"] == "LONG" else DOWN) if r["go"] else (f"İŞLEM YOK, {n}/5 AJAN", TEXT)


def _state(r: dict) -> str:
    if r["simulated"]:
        return "SİMÜLASYON: fiyatlar gerçek değil"
    if not venue_is_open(get_instrument(r["market"], r["symbol"]).venue):
        return "Piyasa kapalı, son fiyat"
    return "Canlı fiyat" if r.get("live") else "Fiyat gecikmeli olabilir"


def _now() -> str:
    import os
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(os.environ.get("REPORT_TZ", "").strip() or "Europe/Istanbul")).strftime("%d.%m.%Y %H:%M")


def _head(size: int):
    """Uygulamanın başlık yazısı iki dosyadadır (Latin + Türkçe ek harfler); okunamazsa DejaVu kullanılır."""
    from PIL import ImageFont
    out = []
    for f in ("big-shoulders-latin.woff2", "big-shoulders-latin-ext.woff2"):
        try:
            x = ImageFont.truetype(str(_DIR / "fonts" / f), size)
            x.set_variation_by_axes([900])
            out.append(x)
        except (OSError, NotImplementedError):
            return None
    return out


def _title(d, x: float, y: float, s: str, size: int, fill: str) -> float:
    """Taban çizgisi y'de; yazının bittiği x'i döndürür."""
    from app.services.video_render import _font
    h = _head(size)
    if not h:
        f = _font(int(size * .72))
        d.text((x, y), s, font=f, fill=fill, anchor="ls")
        return x + d.textlength(s, font=f)
    for ch in s:
        f = h[1] if ch in "ğĞşŞİ" else h[0]
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += d.textlength(ch, font=f)
    return x


def _body(size: int):
    from PIL import ImageFont

    from app.services.video_render import _font
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)
    except OSError:
        return _font(size)


def render(name: str, r: dict) -> bytes:
    from PIL import Image, ImageDraw

    from app.services.video_render import _font
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    M, f_s, f_m, f_b = 56, _body(26), _body(30), _font(30)
    face = Image.open(_DIR / "goril-mini.jpg").convert("RGB").resize((76, 76))
    mask = Image.new("L", (304, 304))
    ImageDraw.Draw(mask).ellipse((0, 0, 303, 303), fill=255)
    im.paste(face, (M, 44), mask.resize((76, 76)))
    _title(d, M + 94, 100, "CRAZZYGORİLLA", 52, TEXT)
    d.text((W - M, 98), _now(), font=f_s, fill=MUTED, anchor="rs")
    ins = get_instrument(r["market"], r["symbol"])
    d.rounded_rectangle((M, 160, M + 12, 298), 6, fill=ACCENT.get(name, AMBER))
    d.text((M + 36, 188), f"{name}, {ins.name}", font=f_m, fill=MUTED, anchor="ls")
    _title(d, M + 34, 296, price(r["price"]), 106, TEXT)
    c = r["series"]["c"][-60:]
    ch = (c[-1] / c[0] - 1) * 100
    d.text((W - M, 256), f"{'+' if ch > 0 else '-' if ch < 0 else ''}%{abs(ch):.2f}".replace(".", ","), font=_font(42), fill=UP if ch > 0 else DOWN if ch < 0 else MUTED, anchor="rs")
    d.text((W - M, 296), f"son {len(c)} saatlik mum", font=f_s, fill=MUTED, anchor="rs")
    # --- grafik (saatlik mumlar)
    x0, y0, x1, y1 = M, 336, W - M, 836
    d.rounded_rectangle((x0, y0, x1, y1), 20, fill=PANEL)
    o, h, lo = (r["series"][k][-60:] for k in "ohl")
    closer = next(a for a in r["agents"] if a["id"] == "closer")["metrics"]
    marks = [(closer["target"], "TP", UP), (closer["stop"], "SL", DOWN)] if r["go"] and closer["stop"] else []
    vals = [*h, *lo, *(m[0] for m in marks)]
    mx, mn = max(vals), min(vals)
    pad = (mx - mn or mx * .01 or 1) * .06
    mx, mn = mx + pad, mn - pad
    gx1 = x1 - 176
    Y = lambda v: y0 + 26 + (mx - v) / (mx - mn) * (y1 - y0 - 52)
    for i in range(5):
        v = mn + (mx - mn) * (i + .5) / 5
        d.line((x0 + 24, Y(v), gx1, Y(v)), fill="#2b2a20", width=2)
        if abs(Y(v) - Y(c[-1])) > 34:
            d.text((gx1 + 14, Y(v)), price(v), font=_body(24), fill=MUTED, anchor="lm")
    step = (gx1 - x0 - 34) / len(c)
    for i in range(len(c)):
        x, col = x0 + 28 + step * (i + .5), UP if c[i] >= o[i] else DOWN
        d.line((x, Y(h[i]), x, Y(lo[i])), fill=col, width=2)
        a, b = sorted((Y(o[i]), Y(c[i])))
        d.rectangle((x - step * .33, a, x + step * .33, max(b, a + 2)), fill=col)
    for v, t, col in marks:
        d.line((x0 + 24, Y(v), gx1, Y(v)), fill=col, width=3)
        d.text((x0 + 32, Y(v) - 6), f"{t} {price(v)}", font=_font(24), fill=col, anchor="ls")
    yl = Y(c[-1])
    d.line((x0 + 24, yl, gx1, yl), fill=AMBER, width=2)
    d.rounded_rectangle((gx1 + 4, yl - 21, x1 - 8, yl + 21), 8, fill=AMBER)
    d.text(((gx1 + x1 - 4) / 2, yl), price(c[-1]), font=_font(24), fill="#14140d", anchor="mm")
    # --- karar ve oylar
    v, col = verdict(r)
    _title(d, M, 922, v, 76, col)
    d.text((W - M, 188), _state(r), font=f_s, fill=UP if _state(r) == "Canlı fiyat" else MUTED, anchor="rs")
    y = 952
    for a in (next(z for z in r["agents"] if z["id"] == k) for k in ROLE):
        t, vc = VOTE.get(a["vote"], VOTE["PASS"])
        d.line((M, y, W - M, y), fill=LINE, width=2)
        d.text((M, y + 42), ROLE[a["id"]], font=f_m, fill=TEXT, anchor="ls")
        d.text((W - M, y + 42), t, font=f_b, fill=vc, anchor="rs")
        y += 62
    d.line((M, y, W - M, y), fill=LINE, width=2)
    d.text((M, H - 40), FOOT, font=f_s, fill=MUTED, anchor="ls")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def caption(name: str, r: dict) -> str:
    ins, (v, _) = get_instrument(r["market"], r["symbol"]), verdict(r)
    closer = next(a for a in r["agents"] if a["id"] == "closer")["metrics"]
    out = [f"{'🟢' if v == 'AL' else '🔴' if v == 'SAT' else '⚪'} {name}: {ins.name} ({r['symbol'].strip('^')})", "", f"Fiyat: {price(r['price'])}", f"Ajanların kararı: {v if r['go'] else v.replace('İŞLEM YOK', 'işlem yok').replace('AJAN', 'ajan hemfikir')}"]
    if r["go"] and closer["stop"]:
        out += [f"TP: {price(closer['target'])}", f"SL: {price(closer['stop'])}"]
    return "\n".join([*out, f"Aroon durumu: {r['state']}", _state(r), "", FOOT])


def send(name: str) -> dict:
    from app.services import agent_desk, telegram_link
    if name not in rows():
        raise ValueError("Bu listede öyle bir piyasa yok")
    if not all(telegram_link.creds()):
        raise telegram_link.TgError("Önce Ayarlar → Bildirimler'den Telegram'ı bağla")
    if not _LOCK.acquire(timeout=20):
        raise telegram_link.TgError("Başka bir resim hazırlanıyor, birazdan tekrar dene")
    try:
        if time.time() - _sent.get(name, 0) < 5:
            return {"ok": True, "again": True}          # üst üste dokunuş: aynı resim iki kez gitmez
        market, symbol = rows()[name]
        r = agent_desk.run(market, symbol, "1h")
        telegram_link.call("sendPhoto", timeout=40, file=("photo", "piyasa.png", "image/png", render(name, r)), chat_id=telegram_link.creds()[1], caption=caption(name, r))
        _sent[name] = time.time()
        return {"ok": True}
    finally:
        _LOCK.release()


_sent: dict[str, float] = {}
