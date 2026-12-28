"""Ajan Masası'ndaki işlem görselinin Telegram'a giden hâli: mum grafiği, giriş, stop ve hedef bölgeleri, plan ve ajan oyları.
Resimdeki her değer Ajan Masası çıktısından (agent_desk) gelir; ekrandaki grafikle aynı hesaptır. Goril spikerin videosu da bu çizimi kullanır."""
from __future__ import annotations

import io
import os
import threading
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from app.markets.registry import get_instrument, venue_is_open
from app.services.trade_messages import FOOT, price

DIR = Path(__file__).resolve().parents[1] / "static"
LOCK = threading.Lock()                 # 512 MB sunucuda aynı anda tek çizim (resim ya da video)
W = 1080
PAPER, CARD, LINE, INK, MUTED, UP, DOWN, BLUE, WAIT = "#f9f8f6", "#ffffff", "#e6e3dc", "#2a2a20", "#77736a", "#16a34a", "#dc2626", "#2563eb", "#b45309"
VOTE = {"LONG": ("AL", UP), "SHORT": ("SAT", DOWN), "FLAT": ("NÖTR", MUTED), "PASS": ("GEÇ", MUTED)}
ROLE = {"spotter": "Yön", "prior": "Olasılık", "edge": "Avantaj", "kelly": "Boyut", "closer": "Çıkış"}


def rows() -> dict[str, tuple[str, str]]:
    from app.services.agent_playbook import ARMY
    return {n: (m, s) for n, m, s in ARMY}


def agent(r: dict, k: str) -> dict:
    return next(a for a in r["agents"] if a["id"] == k)


def levels(r: dict, pos: dict | None = None) -> dict | None:
    """Giriş, stop, hedef. Emir Masası kendi planını r["plan"] ile verir. pos verilirse açılmış sanal işlemin kendi seviyeleri; yoksa masanın planı. Yön yoksa None."""
    if pos:
        return {"side": pos["side"].upper(), "entry": pos["entry"], "stop": pos["stop"], "target": pos["target"]}
    if r["side"] == "FLAT":
        return None
    c = r.get("plan") or agent(r, "closer")["metrics"]
    return None if c.get("stop") is None else {"side": r["side"], "entry": r["price"], "stop": c["stop"], "target": c["target"]}


def verdict(r: dict, pos: dict | None = None) -> tuple[str, str]:
    """Resimdeki karar: BUY, SELL ya da HOLD (yazı, renk)."""
    if pos:
        return ("BUY · İŞLEM AÇIK", UP) if pos["side"] == "long" else ("SELL · İŞLEM AÇIK", DOWN)
    if r["side"] == "FLAT":
        return "HOLD · YÖN YOK", MUTED
    if r.get("tag"):                                          # Mum Talebi: "15 DK SONRA"
        return ("BUY · " if r["side"] == "LONG" else "SELL · ") + r["tag"], UP if r["side"] == "LONG" else DOWN
    w = "AL" if r["side"] == "LONG" else "SAT"
    return (("BUY · AL", UP) if w == "AL" else ("SELL · SAT", DOWN)) if r["go"] else (f"HOLD · {w} YÖNÜ", WAIT)


def state(r: dict) -> str:
    if r["simulated"]:
        return "SİMÜLASYON: fiyatlar gerçek değil"
    if not venue_is_open(get_instrument(r["market"], r["symbol"]).venue):
        return "Piyasa kapalı, son fiyat"
    return "Canlı fiyat" if r.get("live") else "Fiyat gecikmeli olabilir"


def now() -> datetime:
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(os.environ.get("REPORT_TZ", "").strip() or "Europe/Istanbul"))


@lru_cache(maxsize=64)
def font(size: int, weight: int = 400):
    from PIL import ImageFont
    f = ImageFont.truetype(str(DIR / "fonts" / "inter.ttf"), size)
    f.set_variation_by_axes([weight])
    return f


def title(d, x: float, y: float, s: str, size: int, fill: str) -> float:
    """Uygulamanın başlık yazısı (Latin + Türkçe ek harfler iki dosyada). Taban çizgisi y'de; bittiği x'i döndürür."""
    from PIL import ImageFont
    fs = []
    for f in ("big-shoulders-latin.woff2", "big-shoulders-latin-ext.woff2"):
        try:
            v = ImageFont.truetype(str(DIR / "fonts" / f), size)
            v.set_variation_by_axes([900])
            fs.append(v)
        except (OSError, NotImplementedError):          # woff2 okunamayan kurulumda düz kalın yazı
            fs = [font(int(size * .8), 900)] * 2
            break
    for ch in s:
        f = fs[1] if ch in "ğĞşŞİ" else fs[0]
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += d.textlength(ch, font=f)
    return x


def spaced(d, x: float, y: float, s: str, f, fill: str, gap: float) -> float:
    for ch in s:
        d.text((x, y), ch, font=f, fill=fill, anchor="ls")
        x += d.textlength(ch, font=f) + gap
    return x


def face(size: int):
    from PIL import Image, ImageDraw
    im = Image.open(DIR / "goril-dusun.jpg").convert("RGB").resize((size, size), Image.LANCZOS)
    m = Image.new("L", (size * 4, size * 4))
    ImageDraw.Draw(m).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    im.putalpha(m.resize((size, size), Image.LANCZOS))
    return im


def _mix(a: str, b: str, k: float) -> tuple[int, ...]:
    A, B = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return tuple(round(x * k + y * (1 - k)) for x, y in zip(A, B))


def chart(r: dict, w: int, h: int, u: float = 1.0, pos: dict | None = None, candles: bool = True, plan: bool = True):
    """Masadaki «FİYAT · İŞLEM NOKTASI» grafiği. Etiketler sağdaki boşlukta durur, mumların üstünü kapatmaz.
    candles / plan kapatılınca aynı ölçekte yarım çizim döner (videoda sırayla belirir)."""
    from PIL import Image, ImageDraw
    S = 2                                                    # iki kat çizilip küçültülür: kenarlar pürüzsüz
    W2, H2, bg = w * S, h * S, "#fefdfc"
    im = Image.new("RGB", (W2, H2), bg)
    d = ImageDraw.Draw(im)
    s, L, px = r["series"], levels(r, pos), r["price"]
    o, hi, lo, c = (s[k][-96:] for k in "ohlc")
    n = len(c)
    f1, f2 = font(round(25 * u * S), 800), font(round(25 * u * S), 500)
    tags = [("HEDEF", L["target"], UP), ("STOP", L["stop"], DOWN), ('BUY' if L['side'] == 'LONG' else 'SELL', L["entry"], BLUE)] if L else [("FİYAT", px, BLUE)]
    size = lambda t, v: d.textlength(t + " ", font=f1) + d.textlength(price(v), font=f2) + 34 * u * S
    gut = max(size(("↑ " if r.get("pin") else "") + t, v) for t, v, _ in tags) + 18 * u * S
    vals = [*hi, *lo, *(v for _, v, _ in tags)]
    mx, mn = max(vals), min(vals)
    far = {}                                                  # uzak seviye mumları ezmesin: etiketi kenarda okla durur
    if r.get("pin"):
        a, b = max(hi), min(lo)
        k = (a - b or a * .01) * .45
        far = {v: "↑" if v > a + k else "↓" for _, v, _ in tags if v > a + k or v < b - k}
        mx, mn = (f(q, *(v for _, v, _ in tags if v not in far)) for f, q in ((max, a), (min, b)))
    pad = (mx - mn or mx * .01 or 1) * .07
    Y = lambda v: min(H2, max(0, (mx + pad - v) / (mx - mn + 2 * pad) * H2))
    x1 = W2 - gut
    if L and plan:
        e = Y(L["entry"])
        for v, col in ((L["target"], UP), (L["stop"], DOWN)):
            d.rectangle((0, min(e, Y(v)), W2, max(e, Y(v))), fill=_mix(col, bg, .10))
    step = x1 / (n + 1)
    if r.get("band"):                                         # açılış aralığı: günün ilk yarım saatinin tavanı ve tabanı
        d.rectangle((0, Y(r["band"][0]), x1, Y(r["band"][1])), fill=_mix(BLUE, bg, .09))
    if r.get("vwap"):
        d.line([(step * (i + .8), Y(v)) for i, v in enumerate(r["vwap"][-96:])], fill=WAIT, width=round(3 * u * S), joint="curve")
    if candles:
        for i in range(n):
            x, col = step * (i + .8), UP if c[i] >= o[i] else DOWN
            d.line((x, Y(hi[i]), x, Y(lo[i])), fill=col, width=max(2, round(1.2 * S * u)))
            a, b = sorted((Y(o[i]), Y(c[i])))
            d.rectangle((x - step * .33, a, x + step * .33, max(b, a + S)), fill=col)
    if plan:
        for t, v, col in tags:
            if v in far:
                continue
            y, dash = Y(v), t in ("HEDEF", "STOP")
            for x in range(0, W2, round(13 * u * S)) if dash and L else (0,):
                d.line((x, y, x + (8 * u * S if dash and L else W2), y), fill=col, width=round(2.4 * u * S))
        ph, at = 42 * u * S, sorted(([Y(v), f"{far[v]} {t}" if v in far else t, v, col] for t, v, col in tags), key=lambda q: (q[0], -q[2]))
        for i in range(1, len(at)):                             # etiketler üst üste binmez; çizgiler gerçek yerinde kalır
            at[i][0] = max(at[i][0], at[i - 1][0] + ph + 5 * S)
        over = max(0, at[-1][0] + ph / 2 + 4 * S - H2)
        for i in range(len(at) - 1, -1, -1):
            at[i][0] = max(ph / 2 + 4 * S, min(at[i][0], at[-1][0] - over if i == len(at) - 1 else at[i + 1][0] - ph - 5 * S))
        for y, t, v, col in at:
            tw = size(t, v)
            d.rounded_rectangle((W2 - tw - 8 * u * S, y - ph / 2, W2 - 8 * u * S, y + ph / 2), 11 * u * S, fill=col)
            x = W2 - tw - 8 * u * S + 17 * u * S
            d.text((x, y), t + " ", font=f1, fill="#fff", anchor="lm")
            d.text((x + d.textlength(t + " ", font=f1), y), price(v), font=f2, fill="#fff", anchor="lm")
    return im.resize((w, h), Image.LANCZOS)


def intraday_png_data(row: dict, d: dict) -> dict:
    """Emir Masası'ndaki karar (row) ve 15 dakikalık grafik (d) → render'ın beklediği biçim."""
    act, pl, b = row["a"], row.get("plan") or {}, d["bars"]
    return {"market": row["m"], "symbol": row["s"], "price": row["px"], "side": {"BUY": "LONG", "SELL": "SHORT"}.get(act, "FLAT"), "go": act != "HOLD", "agents": [], "simulated": row["sim"] or d["simulated"], "live": row["lv"],
            "plan": {"stop": pl.get("st"), "target": pl.get("tg")}, "chg": row["chg"], "series": {k: b[k] for k in "ohlc"}, "vwap": b["vwap"], "band": (d["opening_range"]["high"], d["opening_range"]["low"]), "pin": True,
            "facts": [("Güven", pct0(row["c"]) if act != "HOLD" else "yön yok"), ("RSI", f"{row['rsi']:.0f}"), ("Açılış aralığı", {"up": "üstünde", "down": "altında", "inside": "içinde"}.get(d["opening_range"]["state"], "oluşuyor"))]}


def pct0(v: float) -> str:
    return f"%{round(v * 100)}"


def label(r: dict) -> str:
    return r["symbol"].strip("^").split("=")[0]


def change(r: dict) -> float:
    """Son 24 saatlik mumdaki değişim, yüzde."""
    c = r["series"]["c"]
    if "chg" in r:
        return r["chg"]
    return (r["price"] / c[-25] - 1) * 100 if len(c) > 25 and c[-25] else 0.0


def pc(v: float) -> str:
    return ("+" if v > 0 else "-" if v < 0 else "") + "%" + f"{abs(v):.2f}".replace(".", ",")


def pill(d, x1: float, y: float, s: str, col: str, size: int) -> float:
    f = font(size, 800)
    w = d.textlength(s, font=f) + size * 1.3
    d.rounded_rectangle((x1 - w, y - size * .95, x1, y + size * .95), size, fill=col)
    d.text((x1 - w / 2, y), s, font=f, fill="#fff", anchor="mm")
    return w


def render(name: str, r: dict, pos: dict | None = None) -> bytes:
    from PIL import Image, ImageDraw
    L, M, P = levels(r, pos), 40, 76
    H = 1444 if L else 1266
    im = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(im)
    im.paste(f := face(92), (M, 34), f)
    title(d, M + 112, 100, "CRAZZYGORİLLA", 60, INK)
    d.text((W - M, 70), now().strftime("%d.%m.%Y"), font=font(26), fill=MUTED, anchor="rs")
    d.text((W - M, 104), now().strftime("%H:%M"), font=font(26, 700), fill=INK, anchor="rs")

    def card(y0, y1):
        d.rounded_rectangle((M, y0, W - M, y1), 28, fill=CARD, outline=LINE, width=2)
    ins, st = get_instrument(r["market"], r["symbol"]), state(r)
    card(156, 330)
    d.text((P, 212), f"{name}: {ins.name}", font=font(32, 600), fill=MUTED, anchor="ls")
    d.text((P, 294), price(r["price"]), font=font(74, 800), fill=INK, anchor="ls")
    ch = change(r)
    d.text((W - P, 212), st, font=font(26, 600), fill=UP if st == "Canlı fiyat" else MUTED, anchor="rs")
    d.text((W - P, 290), pc(ch), font=font(46, 800), fill=UP if ch > 0 else DOWN if ch < 0 else MUTED, anchor="rs")
    d.text((W - P - d.textlength(pc(ch), font=font(46, 800)) - 14, 290), "bugün" if "chg" in r else "24 mum", font=font(24), fill=MUTED, anchor="rs")
    card(350, 950)
    spaced(d, P, 402, f"FİYAT · İŞLEM NOKTASI {label(r)}", font(26, 800), MUTED, 3)
    im.paste(chart(r, W - 2 * P, 500, pos=pos), (P, 428))
    y = 970
    v, col = verdict(r, pos)
    card(y, y + (290 if L else 56 + 2 * 28))
    spaced(d, P, y + 62, "İŞLEM NOKTASI", font(26, 800), MUTED, 3)
    pill(d, W - P, y + 53, v, col, 32)
    if L:
        e = L["entry"]
        for i, (t, val, c) in enumerate((("Giriş", e, BLUE), ("Stop", L["stop"], DOWN), ("Hedef", L["target"], UP))):
            x = P + i * 316
            d.text((x, y + 140), t, font=font(28, 500), fill=MUTED, anchor="ls")
            d.text((x, y + 190), price(val), font=font(44, 800), fill=c, anchor="ls")
            s = ("işlemin fiyatı" if pos else "şu anki fiyat") if i == 0 else ("kâr" if i == 2 else "zarar") + f" %{abs(val / e - 1) * 100:.2f}".replace(".", ",")
            d.text((x, y + 236), s, font=font(27, 500), fill=MUTED, anchor="ls")
        y += 290
    else:
        y += 112
    y += 62
    if r.get("facts"):
        for i, (t, s) in enumerate(r["facts"]):
            x = P + i * 316
            d.text((x, y), t + ":", font=font(28), fill=MUTED, anchor="ls")
            d.text((x + d.textlength(t + ": ", font=font(28)), y), s, font=font(28, 700), fill=INK, anchor="ls")
    else:
        n = agent(r, "taker")["metrics"]["agree"]
        d.text((P, y), f"Ajanların oyu: {n}/5", font=font(28, 700), fill=INK, anchor="ls")
    for i, k in enumerate(() if r.get("facts") else ROLE):
        t, c = VOTE.get(agent(r, k)["vote"], VOTE["PASS"])
        x = 392 + i * 128
        d.text((x + 50, y - 12), ROLE[k], font=font(22, 500), fill=MUTED, anchor="ms")
        d.text((x + 50, y + 22), t, font=font(28, 800), fill=c, anchor="ms")
    d.text((M, H - 34), FOOT, font=font(27, 600), fill=MUTED, anchor="ls")
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def caption(name: str, r: dict, pos: dict | None = None) -> str:
    L, (v, _) = levels(r, pos), verdict(r, pos)
    icon = ("🟢" if L["side"] == "LONG" else "🔴") if r["go"] or pos else "🟡" if L else "⚪"
    out = [f"{icon} {name}: {get_instrument(r['market'], r['symbol']).name}", v, "", f"{'Giriş' if L else 'Fiyat'}: {price(r['price'])}"]
    if L:
        out += [f"Stop: {price(L['stop'])}", f"Hedef: {price(L['target'])}"]
    if r.get("facts"):
        why = [", ".join(f"{t}: {s}" for t, s in r["facts"])]
    else:
        n = agent(r, "taker")["metrics"]["agree"]
        why = [] if r["go"] or pos else [f"Ajanların {n}/5'i hemfikir, bu yüzden işlem açılmadı."]
    return "\n".join([*out, "", *why, state(r), FOOT])


def ready() -> None:
    from app.services import telegram_link
    if not all(telegram_link.creds()):
        raise telegram_link.TgError("Önce Ayarlar → Bildirimler'den Telegram'ı bağla")


def _draw(*a) -> bytes:
    from app.services import telegram_link
    if not LOCK.acquire(timeout=20):
        raise telegram_link.TgError("Başka bir resim hazırlanıyor, birazdan tekrar dene")
    try:
        return render(*a)
    finally:
        LOCK.release()


def _send(key: str, make) -> dict:
    """make() → (başlık, r, pos). Üst üste dokunuşta aynı resim iki kez gitmez; hata olursa hemen yeniden denenebilir."""
    from app.services import sade_kanal, telegram_link
    ready()
    if time.time() - _sent.get(key, 0) < 5:
        return {"ok": True, "again": True}
    _sent[key] = time.time()
    try:
        a = make()
        telegram_link.call("sendPhoto", timeout=40, file=("photo", "piyasa.png", "image/png", _draw(*a)), chat_id=telegram_link.creds()[1], caption=caption(*a))
        sade_kanal.post_card(a[1], a[2])
        return {"ok": True}
    except BaseException:
        _sent.pop(key, None)
        raise


def send(name: str) -> dict:
    from app.services import agent_desk
    if name not in rows():
        raise ValueError("Bu listede öyle bir piyasa yok")
    return _send(name, lambda: (name, agent_desk.run(*rows()[name], "1h"), None))


def _pos(p: dict) -> dict:
    return {**p, "side": "long" if p["side"] > 0 else "short"}


def _known(market: str, symbol: str) -> None:
    try:
        get_instrument(market, symbol)
    except Exception:  # noqa: BLE001
        raise ValueError("Böyle bir piyasa yok") from None


def send_agent(market: str, symbol: str, tf: str = "1h", pid: str = "") -> dict:
    """Ajan Masası'nda seçili piyasanın kararı; pid verilirse masanın açık işlemi."""
    from app.services import agent_desk, agent_trader
    _known(market, symbol)
    if tf not in ("15m", "1h", "4h", "1d"):
        raise ValueError("Bilinmeyen zaman dilimi")
    p = agent_trader.get_trader().open.get(f"{market}:{symbol}") if pid else None
    if pid and (not p or p["id"] != pid):
        raise ValueError("Bu işlem kapanmış")
    return _send(f"ajan:{market}:{symbol}:{tf}:{pid}", lambda: ("Ajan Masası", agent_desk.run(market, symbol, tf), _pos(p) if p else None))


def send_desk(market: str, symbol: str) -> dict:
    """Emir Masası'nda açık olan grafik ve karar."""
    from app.services import desk_engine, intraday, telegram_link
    _known(market, symbol)
    row = desk_engine.get_engine().rows.get(f"{market}:{symbol}")
    if not row:
        raise telegram_link.TgError("Bu piyasanın analizi hazırlanıyor, birazdan tekrar dene")
    return _send(f"masa:{market}:{symbol}", lambda: ("Emir Masası", intraday_png_data(row, intraday.timing(market, symbol, "15m")), None))


def trade_png(p: dict) -> bytes:
    """Ajan Masası'nın az önce açtığı işlemin resmi (otomatik mesaj)."""
    from app.services import agent_desk
    return _draw("Ajan Masası", agent_desk.run(p["market"], p["symbol"], "1h"), _pos(p))


_sent: dict[str, float] = {}
