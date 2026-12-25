"""Kapsamlı gösterge kataloğu (tüm piyasalar için, yalnız numpy).

Her gösterge: değer + sinyal (+1 AL, -1 SAT, 0 NÖTR) + kısa açıklama. Gruplar: Hareketli ortalamalar, Osilatörler,
Trend, Volatilite, Hacim. Sonuna TradingView benzeri özet (AL/SAT/NÖTR sayıları ve genel karar) eklenir.
Bu bir yatırım tavsiyesi değildir; sinyaller geçmiş fiyattan türetilen matematiksel kurallardır.
"""
from __future__ import annotations

import numpy as np

from app.analysis import indicators as I

NAN = np.nan


# ---------------------------------------------------------------- yardımcılar
def _wma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), NAN)
    if len(x) < n:
        return out
    w = np.arange(1, n + 1, dtype=float)
    for i in range(n - 1, len(x)):
        seg = x[i - n + 1:i + 1]
        if np.isnan(seg).any():
            continue
        out[i] = (seg * w).sum() / w.sum()
    return out


def hma(x: np.ndarray, n: int = 21) -> np.ndarray:
    half, sq = max(n // 2, 1), max(int(np.sqrt(n)), 1)
    return _wma(2 * _wma(x, half) - _wma(x, n), sq)


def vwma(c: np.ndarray, v: np.ndarray, n: int = 20) -> np.ndarray:
    out = np.full(len(c), NAN)
    for i in range(n - 1, len(c)):
        vv = v[i - n + 1:i + 1]
        s = vv.sum()
        out[i] = (c[i - n + 1:i + 1] * vv).sum() / s if s > 0 else c[i]
    return out


def cci(h, l, c, n: int = 20) -> np.ndarray:
    tp = (h + l + c) / 3.0
    ma = I.sma(tp, n)
    out = np.full(len(c), NAN)
    for i in range(n - 1, len(c)):
        seg = tp[i - n + 1:i + 1]
        md = np.abs(seg - ma[i]).mean()
        out[i] = (tp[i] - ma[i]) / (0.015 * md) if md > 0 else 0.0
    return out


def williams_r(h, l, c, n: int = 14) -> np.ndarray:
    hh, ll = I.rolling_max(h, n), I.rolling_min(l, n)
    rng = hh - ll
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(rng > 0, -100.0 * (hh - c) / rng, NAN)


def roc(c, n: int = 12) -> np.ndarray:
    out = np.full(len(c), NAN)
    if len(c) > n:
        out[n:] = (c[n:] / c[:-n] - 1.0) * 100.0
    return out


def mfi(h, l, c, v, n: int = 14) -> np.ndarray:
    tp = (h + l + c) / 3.0
    mf = tp * v
    out = np.full(len(c), NAN)
    for i in range(n, len(c)):
        pos = neg = 0.0
        for j in range(i - n + 1, i + 1):
            if tp[j] > tp[j - 1]:
                pos += mf[j]
            elif tp[j] < tp[j - 1]:
                neg += mf[j]
        out[i] = 100.0 if neg == 0 and pos > 0 else (50.0 if neg == 0 else 100.0 - 100.0 / (1.0 + pos / neg))
    return out


def stoch_rsi(c, n: int = 14, k: int = 3, d: int = 3):
    r = I.rsi(c, n)
    lo, hi = I.rolling_min(r, n), I.rolling_max(r, n)
    rng = hi - lo
    with np.errstate(invalid="ignore", divide="ignore"):
        raw = np.where(rng > 0, 100.0 * (r - lo) / rng, NAN)
    kk = I.sma(np.nan_to_num(raw, nan=50.0), k)
    return kk, I.sma(np.nan_to_num(kk, nan=50.0), d)


def ultimate(h, l, c, a=7, b=14, d=28) -> np.ndarray:
    pc = np.concatenate([[c[0]], c[:-1]])
    bp = c - np.minimum(l, pc)
    tr = np.maximum(h, pc) - np.minimum(l, pc)

    def avg(n):
        sb, st = I.sma(bp, n) * n, I.sma(tr, n) * n
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(st > 0, sb / st, NAN)
    return 100.0 * (4 * avg(a) + 2 * avg(b) + avg(d)) / 7.0


def aroon(h, l, n: int = 25):
    up = np.full(len(h), NAN)
    dn = np.full(len(h), NAN)
    for i in range(n, len(h)):
        wh, wl = h[i - n:i + 1], l[i - n:i + 1]
        up[i] = 100.0 * (n - (n - int(np.argmax(wh)))) / n
        dn[i] = 100.0 * (n - (n - int(np.argmin(wl)))) / n
    return up, dn


def trix(c, n: int = 15) -> np.ndarray:
    e = I.ema(I.ema(I.ema(c, n), n), n)
    out = np.full(len(c), NAN)
    out[1:] = (e[1:] / e[:-1] - 1.0) * 100.0
    return out


def awesome(h, l) -> np.ndarray:
    m = (h + l) / 2.0
    return I.sma(m, 5) - I.sma(m, 34)


def keltner(h, l, c, n: int = 20, mult: float = 1.5):
    mid = I.ema(c, n)
    a = I.atr(h, l, c, 10)
    return mid, mid + mult * a, mid - mult * a


def supertrend(h, l, c, n: int = 10, mult: float = 3.0):
    a = I.atr(h, l, c, n)
    hl2 = (h + l) / 2.0
    ub, lb = hl2 + mult * a, hl2 - mult * a
    st = np.full(len(c), NAN)
    dr = np.zeros(len(c))
    start = next((i for i in range(len(c)) if not np.isnan(a[i])), None)
    if start is None:
        return st, dr
    fub, flb, dr[start] = ub[start], lb[start], 1
    st[start] = flb
    for i in range(start + 1, len(c)):
        fub = ub[i] if (ub[i] < fub or c[i - 1] > fub) else fub
        flb = lb[i] if (lb[i] > flb or c[i - 1] < flb) else flb
        if dr[i - 1] == 1:
            dr[i] = -1 if c[i] < flb else 1
        else:
            dr[i] = 1 if c[i] > fub else -1
        st[i] = flb if dr[i] == 1 else fub
    return st, dr


def psar(h, l, step: float = 0.02, mx: float = 0.2) -> np.ndarray:
    n = len(h)
    out = np.full(n, NAN)
    if n < 3:
        return out
    up = h[1] > h[0]
    ep, sar, af = (h[1], l[0], step) if up else (l[1], h[0], step)
    out[1] = sar
    for i in range(2, n):
        sar = sar + af * (ep - sar)
        if up:
            sar = min(sar, l[i - 1], l[i - 2])
            if l[i] < sar:
                up, sar, ep, af = False, ep, l[i], step
            elif h[i] > ep:
                ep, af = h[i], min(af + step, mx)
        else:
            sar = max(sar, h[i - 1], h[i - 2])
            if h[i] > sar:
                up, sar, ep, af = True, ep, h[i], step
            elif l[i] < ep:
                ep, af = l[i], min(af + step, mx)
        out[i] = sar
    return out


def ichimoku(h, l, c):
    def mid(n):
        return (I.rolling_max(h, n) + I.rolling_min(l, n)) / 2.0
    tenkan, kijun = mid(9), mid(26)
    sa = (tenkan + kijun) / 2.0
    sb = mid(52)
    # bugünkü bulut = 26 bar önce hesaplanan senkou değerleri
    sa_now = np.concatenate([np.full(26, NAN), sa[:-26]]) if len(sa) > 26 else np.full(len(sa), NAN)
    sb_now = np.concatenate([np.full(26, NAN), sb[:-26]]) if len(sb) > 26 else np.full(len(sb), NAN)
    return tenkan, kijun, sa_now, sb_now


def ad_line(h, l, c, v) -> np.ndarray:
    rng = h - l
    with np.errstate(invalid="ignore", divide="ignore"):
        mfm = np.where(rng > 0, ((c - l) - (h - c)) / rng, 0.0)
    return np.cumsum(mfm * v)


def force_index(c, v, n: int = 13) -> np.ndarray:
    d = np.concatenate([[0.0], np.diff(c)]) * v
    return I.ema(d, n)


def pivots_classic(h, l, c) -> dict:
    if len(c) < 2:
        return {}
    H, L, C = float(h[-2]), float(l[-2]), float(c[-2])
    p = (H + L + C) / 3.0
    return {"P": p, "R1": 2 * p - L, "S1": 2 * p - H, "R2": p + (H - L), "S2": p - (H - L), "R3": H + 2 * (p - L), "S3": L - 2 * (H - p)}


# ---------------------------------------------------------------- ana katalog
def _sig(v: float, buy_lt=None, sell_gt=None, buy_gt=None, sell_lt=None) -> int:
    if buy_lt is not None and v < buy_lt:
        return 1
    if sell_gt is not None and v > sell_gt:
        return -1
    if buy_gt is not None and v > buy_gt:
        return 1
    if sell_lt is not None and v < sell_lt:
        return -1
    return 0


LABEL = {1: "AL", -1: "SAT", 0: "NÖTR"}


def compute_catalog(f) -> dict:
    """f: Frame (kapanmış mumlar). En az ~60 mum gerekir; yetmezse boş katalog + not döner."""
    n = len(f.c)
    if n < 60:
        return {"ok": False, "reason": f"yetersiz mum ({n}); en az 60 gerekir", "items": [], "summary": None}
    o, h, l, c, v = f.o, f.h, f.l, f.c, f.v
    px = float(c[-1])
    items: list[dict] = []

    def add(gid, group, name, value, sig, note="", extra=None):
        if value is None or (isinstance(value, float) and (np.isnan(value) or np.isinf(value))):
            return
        d = {"id": gid, "group": group, "name": name, "value": round(float(value), 6), "signal": int(sig), "label": LABEL[int(sig)], "note": note}
        if extra:
            d["extra"] = extra
        items.append(d)

    def last(x, k=1):
        i = -k
        return float(x[i]) if len(x) >= k and not np.isnan(x[i]) else NAN

    # --- hareketli ortalamalar
    for k in (10, 20, 50, 100, 200):
        m = I.sma(c, k)
        if not np.isnan(m[-1]):
            add(f"sma{k}", "ma", f"SMA {k}", m[-1], 1 if px > m[-1] else -1, f"Fiyat {'üstünde' if px > m[-1] else 'altında'}")
    for k in (9, 21, 50, 100, 200):
        m = I.ema(c, k)
        if not np.isnan(m[-1]):
            add(f"ema{k}", "ma", f"EMA {k}", m[-1], 1 if px > m[-1] else -1, f"Fiyat {'üstünde' if px > m[-1] else 'altında'}")
    hm = hma(c, 21)
    if not np.isnan(hm[-1]):
        add("hma21", "ma", "Hull MA 21", hm[-1], 1 if px > hm[-1] else -1)
    vm = vwma(c, v, 20)
    if not np.isnan(vm[-1]) and v.sum() > 0:
        add("vwma20", "ma", "VWMA 20", vm[-1], 1 if px > vm[-1] else -1)
    e50, e200 = I.ema(c, 50), I.ema(c, 200)
    if not np.isnan(e200[-1]):
        add("cross", "ma", "EMA50 / EMA200 (altın/ölüm çaprazı)", e50[-1] - e200[-1], 1 if e50[-1] > e200[-1] else -1, "EMA50 EMA200'ün " + ("üstünde (yükseliş yapısı)" if e50[-1] > e200[-1] else "altında (düşüş yapısı)"))

    # --- osilatörler
    r = I.rsi(c, 14)
    add("rsi", "osc", "RSI (14)", last(r), _sig(last(r), buy_lt=30, sell_gt=70), "<30 aşırı satım, >70 aşırı alım")
    k_, d_ = I.stoch(h, l, c, 14, 3)
    if not np.isnan(k_[-1]) and not np.isnan(d_[-1]):
        s = 1 if (k_[-1] < 20 and k_[-1] > d_[-1]) else -1 if (k_[-1] > 80 and k_[-1] < d_[-1]) else 0
        add("stoch", "osc", "Stokastik %K (14,3)", k_[-1], s, f"%D {d_[-1]:.1f}")
    sk, sd = stoch_rsi(c)
    if not np.isnan(sk[-1]):
        add("stochrsi", "osc", "Stokastik RSI", sk[-1], _sig(sk[-1], buy_lt=20, sell_gt=80))
    cc = cci(h, l, c, 20)
    add("cci", "osc", "CCI (20)", last(cc), _sig(last(cc), buy_lt=-100, sell_gt=100))
    wr = williams_r(h, l, c, 14)
    add("willr", "osc", "Williams %R (14)", last(wr), _sig(last(wr), buy_lt=-80, sell_gt=-20))
    ml, ms, mh = I.macd(c)
    if not np.isnan(ml[-1]) and not np.isnan(ms[-1]):
        add("macd", "osc", "MACD (12,26,9)", ml[-1], 1 if ml[-1] > ms[-1] else -1, f"sinyal {ms[-1]:.4g} · histogram {mh[-1]:.4g}")
    ao = awesome(h, l)
    if not np.isnan(ao[-1]) and not np.isnan(ao[-2]):
        add("ao", "osc", "Awesome Osc.", ao[-1], 1 if (ao[-1] > 0 and ao[-1] > ao[-2]) else -1 if (ao[-1] < 0 and ao[-1] < ao[-2]) else 0)
    mom = c[-1] - c[-11] if n > 11 else NAN
    add("mom", "osc", "Momentum (10)", mom, 1 if mom > 0 else -1 if mom < 0 else 0)
    rc = roc(c, 12)
    add("roc", "osc", "ROC (12) %", last(rc), 1 if last(rc) > 0 else -1 if last(rc) < 0 else 0)
    uo = ultimate(h, l, c)
    add("uo", "osc", "Ultimate Osc.", last(uo), _sig(last(uo), buy_lt=30, sell_gt=70))
    au, ad = aroon(h, l, 25)
    if not np.isnan(au[-1]):
        add("aroon", "osc", "Aroon Osc. (25)", au[-1] - ad[-1], 1 if (au[-1] > 70 and ad[-1] < 30) else -1 if (ad[-1] > 70 and au[-1] < 30) else 0, f"Yukarı {au[-1]:.0f} · Aşağı {ad[-1]:.0f}")
    tx = trix(c, 15)
    if not np.isnan(tx[-1]) and not np.isnan(tx[-2]):
        add("trix", "osc", "TRIX (15)", tx[-1], 1 if (tx[-1] > 0 and tx[-1] > tx[-2]) else -1 if (tx[-1] < 0 and tx[-1] < tx[-2]) else 0)

    # --- trend
    adx_, pdi, mdi = I.adx(h, l, c)
    if not np.isnan(adx_[-1]):
        s = 1 if (adx_[-1] > 25 and pdi[-1] > mdi[-1]) else -1 if (adx_[-1] > 25 and mdi[-1] > pdi[-1]) else 0
        add("adx", "trend", "ADX (14)", adx_[-1], s, f"+DI {pdi[-1]:.1f} · −DI {mdi[-1]:.1f} · " + ("güçlü trend" if adx_[-1] > 25 else "zayıf/yatay"))
    st, dr = supertrend(h, l, c)
    if not np.isnan(st[-1]):
        add("supertrend", "trend", "SuperTrend (10,3)", st[-1], int(dr[-1]), "Yön " + ("yukarı" if dr[-1] > 0 else "aşağı"))
    ps = psar(h, l)
    if not np.isnan(ps[-1]):
        add("psar", "trend", "Parabolik SAR", ps[-1], 1 if px > ps[-1] else -1)
    tk, kj, sa, sb = ichimoku(h, l, c)
    if not np.isnan(sa[-1]) and not np.isnan(sb[-1]) and not np.isnan(kj[-1]):
        top, bot = max(sa[-1], sb[-1]), min(sa[-1], sb[-1])
        s = 1 if (px > top and tk[-1] > kj[-1]) else -1 if (px < bot and tk[-1] < kj[-1]) else 0
        add("ichimoku", "trend", "Ichimoku (9,26,52)", kj[-1], s, f"Tenkan {tk[-1]:.6g} · Kijun {kj[-1]:.6g} · bulut {bot:.6g}–{top:.6g}", {"tenkan": float(tk[-1]), "kijun": float(kj[-1]), "cloud_top": float(top), "cloud_bottom": float(bot)})

    # --- volatilite
    mid, up, lo, pb, bw = I.bollinger(c)
    if not np.isnan(pb[-1]):
        s = 1 if px < lo[-1] else -1 if px > up[-1] else 0
        add("bb", "vol", "Bollinger %B (20,2)", pb[-1], s, f"Üst {up[-1]:.6g} · Alt {lo[-1]:.6g} · bant genişliği %{bw[-1] * 100:.1f}" if not np.isnan(bw[-1]) else "")
    km, ku, kl = keltner(h, l, c)
    if not np.isnan(ku[-1]):
        add("keltner", "vol", "Keltner Kanalı", km[-1], 1 if px < kl[-1] else -1 if px > ku[-1] else 0, f"Üst {ku[-1]:.6g} · Alt {kl[-1]:.6g}")
    at = I.atr(h, l, c, 14)
    if not np.isnan(at[-1]):
        add("atr", "vol", "ATR (14)", at[-1], 0, f"fiyatın %{at[-1] / px * 100:.2f}'i (günlük oynaklık ölçüsü)")
    dh, dl = I.donchian_prev(h, l, 20)
    if not np.isnan(dh[-1]):
        add("donchian", "vol", "Donchian (20)", px, 1 if px > dh[-1] else -1 if px < dl[-1] else 0, f"Önceki 20 mum: tepe {dh[-1]:.6g} · dip {dl[-1]:.6g} (kırılım sinyali)")
    rets = np.diff(np.log(c[-31:])) if n > 31 else np.array([])
    if len(rets) > 5:
        add("hv", "vol", "Tarihsel oynaklık (30 mum)", float(rets.std(ddof=1)) * 100, 0, "mum başına %")

    # --- hacim
    if v.sum() > 0:
        ob = I.obv(c, v)
        sl = ob[-1] - ob[-21] if n > 21 else 0.0
        add("obv", "volume", "OBV (20 mum eğimi)", ob[-1], 1 if sl > 0 else -1 if sl < 0 else 0, "Fiyatla birlikte yükselen OBV alımı doğrular")
        cm = I.cmf(h, l, c, v)
        add("cmf", "volume", "Chaikin Para Akışı (20)", last(cm), 1 if last(cm) > 0.05 else -1 if last(cm) < -0.05 else 0)
        mf = mfi(h, l, c, v)
        add("mfi", "volume", "Para Akışı Endeksi (14)", last(mf), _sig(last(mf), buy_lt=20, sell_gt=80))
        adl = ad_line(h, l, c, v)
        add("adl", "volume", "Birikim/Dağılım (20 mum eğimi)", adl[-1], 1 if (n > 21 and adl[-1] > adl[-21]) else -1 if (n > 21 and adl[-1] < adl[-21]) else 0)
        fi = force_index(c, v)
        add("force", "volume", "Force Index (13)", last(fi), 1 if last(fi) > 0 else -1 if last(fi) < 0 else 0)
        vw = I.vwap_rolling(h, l, c, v, 20)
        add("vwap", "volume", "VWAP (20)", last(vw), 1 if px > last(vw) else -1)
        vr = v[-1] / v[-21:-1].mean() if n > 21 and v[-21:-1].mean() > 0 else NAN
        add("volratio", "volume", "Hacim / 20 mum ortalaması", vr, 0, "3× üstü beklenmedik hacim")

    try:
        from app.analysis.indicators_more import more_items
        for gid, grp, name, val, sg, note in more_items(o, h, l, c, v):
            add(gid, grp, name, val, sg, note)
    except Exception:  # noqa: BLE001 - ek göstergeler başarısız olsa da temel katalog döner
        pass

    def vote(groups):
        sel = [i for i in items if i["group"] in groups and i["id"] not in ("atr", "hv", "volratio", "donchian", "bbbw", "atrp", "adr", "ulcer", "mass", "hv365", "chop", "perf", "pvo", "envelope")]
        b = sum(1 for i in sel if i["signal"] > 0)
        s = sum(1 for i in sel if i["signal"] < 0)
        nz = len(sel) - b - s
        score = (b - s) / len(sel) if sel else 0.0
        return {"buy": b, "sell": s, "neutral": nz, "total": len(sel), "score": round(score, 3), "verdict": _verdict(score)}

    summary = {"ma": vote(("ma",)), "osc": vote(("osc",)), "trend": vote(("trend",)), "volume": vote(("volume",)), "all": vote(("ma", "osc", "trend", "volume", "vol"))}
    levels = {"pivot": pivots_classic(h, l, c)}
    try:
        levels["fib"] = I.fibonacci(h, l, 120)
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "price": px, "bars": n, "items": items, "summary": summary, "levels": levels}


def _verdict(score: float) -> str:
    return "GÜÇLÜ AL" if score >= 0.5 else "AL" if score >= 0.15 else "GÜÇLÜ SAT" if score <= -0.5 else "SAT" if score <= -0.15 else "NÖTR"
