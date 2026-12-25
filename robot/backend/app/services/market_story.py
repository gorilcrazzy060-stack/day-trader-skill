"""Piyasaya özel 'grafik anlatan' video senaryosu: gerçek (yoksa örnek) fiyat serisinden başlangıç, düşüş, bekleme ve yükseliş bölümlerini bulur,
her bölümü konuşma diliyle anlatır ve grafikte o bölümü vurgulatır. Rakamlar serinin kendisinden hesaplanır; vaat/tavsiye yoktur."""
from __future__ import annotations

import random

import numpy as np

MARKETS = {  # anahtar: (ad, piyasa, sembol)
    "kripto": ("Bitcoin", "crypto", "BTC/USDT"), "forex": ("Euro dolar", "forex", "EURUSD"), "hisse": ("Nvidia", "us_equities", "NVDA"),
    "endeks": ("S&P 500", "indices", "^GSPC"), "emtia": ("Altın", "commodities", "GC=F"), "vadeli": ("Ham petrol", "commodities", "CL=F"),
}
# Veri alınamazsa her piyasa kendine özgü ŞEKİLDE örnek seri çizer: (bar sayısı, eğilim %/bar)
PROFILE = {"kripto": [(20, .25), (18, -.35), (22, .30)], "forex": [(25, 0.0), (15, -.06), (20, .04)], "hisse": [(15, .45), (25, .0), (20, -.30)],
           "endeks": [(30, .12), (12, -.40), (18, .22)], "emtia": [(18, -.20), (22, .0), (20, .35)], "vadeli": [(22, .30), (14, -.55), (24, .05)]}
N = 60
TOTAL = 220


def _pct(x: float) -> str:
    return f"{abs(x):.1f}".replace(".", ",")


def _dur(bars: int, tf_h: float) -> str:
    h = max(1, round(bars * tf_h))
    return f"{h} saat" if h < 48 else f"{round(h / 24)} gün"


def fmt(x: float) -> str:
    """Konuşmada rahat okunan fiyat: 67.250 / 78,4 / 1,0842 / 0,0734"""
    x = float(x)
    if x >= 1000:
        return f"{x:,.0f}".replace(",", ".")
    if x >= 100:
        return f"{x:.1f}".replace(".", ",")
    return (f"{x:.2f}" if x >= 10 else f"{x:.4f}").replace(".", ",")


def display_name(sym: str) -> str:
    for n, _m, s_ in MARKETS.values():
        if s_ == sym:
            return n
    return sym.replace("/USDT", "").replace("=F", "")


def get_ohlc(key: str | None, mk: str, sym: str, tf: str = "1h"):
    """(kapanış, yüksek, düşük, örnek_mi). Gerçek veri yoksa ve piyasa tanınıyorsa piyasaya özgü örnek seri."""
    try:
        from app.services import market_feed as feed
        f = feed.get_frame(mk, sym, tf, 300)
        c = np.asarray(f.c, float)
        if len(c) >= 120:
            return c[-TOTAL:], np.asarray(f.h, float)[-TOTAL:], np.asarray(f.l, float)[-TOTAL:], bool(getattr(f, "is_simulated", False))
    except Exception:  # noqa: BLE001
        pass
    key = key or next((k for k, v in MARKETS.items() if v[2] == sym), None)
    if key not in PROFILE:
        raise ValueError("veri yok")
    rnd = random.Random(key); v = 100.0; out = []
    for bars, drift in [(TOTAL - N, sum(d for _b, d in PROFILE[key]) / 3 * 0.8)] + PROFILE[key]:
        for _ in range(bars):
            v *= 1 + (drift + rnd.uniform(-.12, .12)) / 100; out.append(v)
    c = np.asarray(out[-TOTAL:]); return c, c * 1.002, c * 0.998, True


def _ema(a, n):
    k = 2 / (n + 1); o = np.empty(len(a)); o[0] = a[0]
    for i in range(1, len(a)):
        o[i] = a[i] * k + o[i - 1] * (1 - k)
    return o


def views(c) -> tuple[str, str]:
    """Kısa (son ~gün) ve uzun (EMA50/EMA200) vadeli yön: AL / SAT / BEKLE. Kural tabanlı; tavsiye değildir."""
    e20, e50, e200 = _ema(c, 20), _ema(c, 50), _ema(c, 200)
    sh = (1 if c[-1] > e20[-1] else -1) + (1 if e20[-1] > e50[-1] else -1) + (1 if c[-1] / c[-13] - 1 > .003 else -1 if c[-1] / c[-13] - 1 < -.003 else 0)
    lg = (1 if e50[-1] > e200[-1] else -1) + (1 if c[-1] > e200[-1] else -1) + (1 if c[-1] / c[-100] - 1 > .01 else -1 if c[-1] / c[-100] - 1 < -.01 else 0)
    f = lambda x: "AL" if x >= 2 else "SAT" if x <= -2 else "BEKLE"  # noqa: E731
    return f(sh), f(lg)


def segments(s: list[float]) -> list[tuple[int, int]]:
    """Grafiği 3 bölüme ayırır: zirve ve dip noktalarına göre."""
    n = len(s); a = np.asarray(s)
    pts = sorted({0, int(a.argmax()), int(a.argmin()), n - 1})
    while len(pts) > 4 or (len(pts) > 2 and min(b - x for x, b in zip(pts, pts[1:])) < 6):
        gaps = [b - x for x, b in zip(pts, pts[1:])]; i = int(np.argmin(gaps)); pts.pop(i + 1 if 0 < i + 1 < len(pts) - 1 else i if i > 0 else 1)
    if len(pts) != 4:
        pts = [0, n // 3, 2 * n // 3, n - 1]
    return list(zip(pts, pts[1:]))


BLUE = "#38bdf8"
VCOL = {"AL": "#22c55e", "SAT": "#ef4444", "BEKLE": "#f59e0b"}
VTXT = {"AL": "AL yönlü", "SAT": "SAT yönlü", "BEKLE": "kararsız"}


def build_story(name: str, mk: str, sym: str, key: str | None = None, closed: dict | None = None, tf_h: float = 1.0) -> dict:
    """Tek anlatıcılı video: grafik anlatımı → seviyeler → işlem planı → kısa/uzun vade görünümü. Rakamlar veriden hesaplanır."""
    c, h, l, sim = get_ohlc(key, mk, sym); n = N; s = [float(x) for x in c[-n:]]; px = float(c[-1])
    atr = float(np.mean(np.maximum(h[-14:] - l[-14:], 1e-12))); sup, res = float(l[-60:].min()), float(h[-60:].max())
    sh, lg = views(c); seg = segments(s); lines, phases = [], []
    pre = ["Başlangıç burada. ", "Sonra ", "Şimdi "]
    for j, (a, b) in enumerate(seg):
        chg = (s[b] / s[a] - 1) * 100; d = _dur(b - a, tf_h)
        if abs(chg) < 0.5:
            lab, col, txt = "BEKLEME", "#f59e0b", f"{d} yatay, yüzde {_pct(chg)} oynadı."
        elif chg > 0:
            lab, col, txt = "YÜKSELİŞ", "#22c55e", f"yüzde {_pct(chg)} yükseliş."
        else:
            lab, col, txt = "DÜŞÜŞ", "#ef4444", f"yüzde {_pct(chg)} düşüş."
        txt = pre[j] + (txt[0].upper() + txt[1:] if j == 0 else txt)
        lines.append(("narrator", "", txt)); phases.append({"i0": a, "i1": b, "label": lab, "color": col, "pct": f"%{_pct(chg)}"})
    end = {"i0": n - 1, "i1": n - 1, "pct": ""}
    lines.append(("narrator", "", f"Şu an {fmt(px)}. Destek {fmt(sup)}, direnç {fmt(res)}.")); phases.append({**end, "label": "SEVİYELER", "color": BLUE})
    side = 1 if sh == "AL" else -1 if sh == "SAT" else 0; levels = {}
    if side:
        stop = px - side * 1.5 * atr; tgt = px + side * 3 * atr; rp, tp = abs(px - stop) / px * 100, abs(tgt - px) / px * 100
        levels = {"entry": px, "stop": stop, "target": tgt}
        lines.append(("narrator", "", f"Giriş {fmt(px)}. Stop {fmt(stop)}, risk yüzde {_pct(rp)}.")); phases.append({**end, "label": "İŞLEM PLANI", "color": BLUE, "lv": True})
        lines.append(("narrator", "", f"Hedef {fmt(tgt)}, yüzde {_pct(tp)}. Orada kapanır, o zamana kadar bekliyoruz.")); phases.append({**end, "label": "HEDEF", "color": "#22c55e", "lv": True})
    else:
        lines.append(("narrator", "", f"Net plan yok. {fmt(res)} üstü yükselişi, {fmt(sup)} altı düşüşü güçlendirir. Beklemek mantıklı.")); phases.append({**end, "label": "NET PLAN YOK", "color": "#f59e0b"})
    if closed and "pnl" in closed:
        lines.append(("narrator", "", f"Bu işlem {closed.get('reason', 'planına göre')} ile kapandı: {abs(closed['pnl']):.0f} dolar {'artı' if closed['pnl'] >= 0 else 'eksi'}.")); phases.append({**end, "label": "SONUÇ", "color": "#22c55e" if closed["pnl"] >= 0 else "#ef4444"})
    note = " Ters yönde, dikkat." if {sh, lg} == {"AL", "SAT"} else ""
    lines.append(("narrator", "", f"Kısa vade {VTXT[sh]}. Uzun vade {VTXT[lg]}.{note}")); phases.append({**end, "label": f"KISA: {sh} · UZUN: {lg}", "color": VCOL[sh]})
    lines.append(("narrator", "", "Yatırım tavsiyesi değildir.")); phases.append({**end, "label": "TAVSİYE DEĞİL", "color": "#94a3b8"})
    ch24 = (c[-1] / c[-25] - 1) * 100
    hook = f"{'Örnek grafik: ' if sim else ''}{name} şu an {fmt(px)}. Son gün yüzde {_pct(ch24)} {'yükseldi' if ch24 >= 0 else 'düştü'}."
    tot = (s[-1] / s[0] - 1) * 100
    return {"sym": sym, "name": name, "hook": hook, "series": s, "side": 1 if tot > 0.5 else -1 if tot < -0.5 else 0, "lines": lines, "phases": phases, "levels": levels,
            "chips": [(f"KISA VADE: {sh}", VCOL[sh]), (f"UZUN VADE: {lg}", VCOL[lg])], "short": sh, "long": lg,
            "end_title": f"KISA: {sh} · UZUN: {lg}", "end_sub": f"Fiyat {fmt(px)} · destek {fmt(sup)} · direnç {fmt(res)}. Yatırım tavsiyesi değildir." + (" Örnek veri." if sim else ""), "sim": sim}


HORIZONS = {"plan": "Plan", "short": "Kısa vade", "long": "Uzun vade", "day": "Günlük özet"}


def build_horizon(name: str, mk: str, sym: str, key: str | None, horizon: str) -> dict:
    """Kısa vade (son 24 saat, saatlik mum), uzun vade (günlük mum, EMA50/EMA200) ve günlük özet videosu. Her satır veriden hesaplanır; ipuçları eğitici genel bilgidir, tavsiye değildir."""
    tf, tf_h = ("1d", 24.0) if horizon == "long" else ("1h", 1.0)
    c, h, l, sim = get_ohlc(key, mk, sym, tf); n = min(N, len(c)); s = [float(x) for x in c[-n:]]; px = float(c[-1])
    sh, lg = views(c); end = {"i0": n - 1, "i1": n - 1, "pct": ""}; lines, ph = [], []
    atr = float(np.mean(np.maximum(h[-14:] - l[-14:], 1e-12)))

    def add(text, label, color, **kw):
        lines.append(("narrator", "", text)); ph.append({**end, "label": label, "color": color, **kw})
    w = min(24, n - 1); a = n - 1 - w; chg = (c[-1] / c[-1 - w] - 1) * 100; hi, lo = float(h[-w:].max()), float(l[-w:].min())
    col = "#22c55e" if chg > 0.3 else "#ef4444" if chg < -0.3 else "#f59e0b"
    if horizon == "long":
        e50, e200 = float(_ema(c, 50)[-1]), float(_ema(c, 200)[-1]); d200 = (px / e200 - 1) * 100; chg_l = (c[-1] / c[-n] - 1) * 100
        add(f"Uzun vade bakışı. Son {n} günde yüzde {_pct(chg_l)} {'yükseliş' if chg_l >= 0 else 'düşüş'}.", "UZUN VADE", col, i0=0, i1=n - 1, pct=f"%{_pct(chg_l)}")
        add(f"Elli günlük ortalama {fmt(e50)}, iki yüz günlük {fmt(e200)}. Elli, iki yüzün {'üstünde: yön yukarı.' if e50 > e200 else 'altında: yön aşağı.'}", "EMA50 / EMA200", "#38bdf8")
        add(f"Fiyat iki yüz günlük ortalamanın yüzde {_pct(d200)} {'üstünde' if d200 >= 0 else 'altında'}. Uzun vade görünümü: {VTXT[lg]}.", "UZUN: " + lg, VCOL[lg])
        add("İpucu: uzun vadede tek günlük harekete değil, haftalık kapanışlara bakmak gürültüyü azaltır.", "İPUCU", "#a78bfa")
        add(f"Destek {fmt(float(l[-60:].min()))}, direnç {fmt(float(h[-60:].max()))}. Bu aralığın dışında kapanış görüşü değiştirir.", "SEVİYELER", "#38bdf8")
        hook = f"{'Örnek grafik: ' if sim else ''}{name} uzun vadede nerede? Son {n} günde yüzde {_pct(chg_l)} {'yükseldi' if chg_l >= 0 else 'düştü'}."; side = 1 if chg_l > 0.5 else -1 if chg_l < -0.5 else 0
        chips = [(f"UZUN VADE: {lg}", VCOL[lg])]; end_t = f"UZUN VADE: {lg}"
    elif horizon == "short":
        add(f"Kısa vade bakışı. Son yirmi dört saatte yüzde {_pct(chg)} {'yükseliş' if chg >= 0 else 'düşüş'}.", "SON 24 SAAT", col, i0=a, i1=n - 1, pct=f"%{_pct(chg)}")
        add(f"Gün içi en yüksek {fmt(hi)}, en düşük {fmt(lo)}. Şu an {fmt(px)}.", "GÜN İÇİ ARALIK", "#38bdf8")
        add(f"Kısa vade görünümü: {VTXT[sh]}.", "KISA: " + sh, VCOL[sh])
        add(f"İpucu: stop mesafesini ortalama dalgalanmaya göre koymak, ani iğne hareketinde erken çıkışı azaltır. Şu anki ortalama dalgalanma yaklaşık yüzde {_pct(atr / px * 100)}.", "İPUCU", "#a78bfa")
        add(f"Gün içi dip {fmt(lo)} altında kapanış gelirse bu kısa vade görüşü zayıflar.", "İPTAL SEVİYESİ", "#ef4444")
        hook = f"{'Örnek grafik: ' if sim else ''}{name} kısa vade: son gün yüzde {_pct(chg)} {'yükseldi' if chg >= 0 else 'düştü'}."; side = 1 if chg > 0.3 else -1 if chg < -0.3 else 0
        chips = [(f"KISA VADE: {sh}", VCOL[sh])]; end_t = f"KISA VADE: {sh}"
    else:   # day
        rng = (hi - lo) / px * 100
        add(f"Günlük özet. {name} şu an {fmt(px)}, son yirmi dört saatte yüzde {_pct(chg)} {'yükseliş' if chg >= 0 else 'düşüş'}.", "GÜNLÜK", col, i0=a, i1=n - 1, pct=f"%{_pct(chg)}")
        add(f"Gün içi aralık {fmt(lo)} ile {fmt(hi)} arası, genişlik yüzde {_pct(rng)}.", "ARALIK", "#38bdf8")
        add(f"Kısa vade {VTXT[sh]}. Uzun vade {VTXT[lg]}.{' Ters yönde, dikkat.' if {sh, lg} == {'AL', 'SAT'} else ''}", f"KISA: {sh} · UZUN: {lg}", VCOL[sh])
        add("Günün ipucu: kısa ve uzun vade ters yöndeyken işlem boyutunu küçük tutmak, yanlış okuma maliyetini azaltır.", "GÜNÜN İPUCU", "#a78bfa")
        hook = f"{'Örnek grafik: ' if sim else ''}{name} günlük özet: {fmt(px)}, yüzde {_pct(chg)} {'yukarı' if chg >= 0 else 'aşağı'}."; side = 1 if chg > 0.3 else -1 if chg < -0.3 else 0
        chips = [(f"KISA VADE: {sh}", VCOL[sh]), (f"UZUN VADE: {lg}", VCOL[lg])]; end_t = f"KISA: {sh} · UZUN: {lg}"
    add("Yatırım tavsiyesi değildir.", "TAVSİYE DEĞİL", "#94a3b8")
    return {"sym": sym, "name": name, "hook": hook, "series": s, "side": side, "lines": lines, "phases": ph, "levels": {}, "chips": chips, "short": sh, "long": lg,
            "end_title": end_t, "end_sub": f"Fiyat {fmt(px)}. Yatırım tavsiyesi değildir." + (" Örnek veri." if sim else ""), "sim": sim}


def build(key: str, tf_h: float = 1.0, horizon: str = "plan") -> dict:
    name, mk, sym = MARKETS[key]
    if horizon in ("short", "long", "day"):
        return build_horizon(name, mk, sym, key, horizon)
    return build_story(name, mk, sym, key=key, tf_h=tf_h)
