"""Strateji Kütüphanesi: bilinen klasik stratejiler + dürüst backtest (long/flat, maliyetli, geleceği görmez).

Sinyal mum KAPANIŞINDA üretilir, işlem SONRAKİ mumun AÇILIŞINDA dolar. Parametreler yalnızca eğitim
diliminde seçilir; sıralama görülmemiş (test) dilimdeki sonuca göre yapılır.
"""
from __future__ import annotations

import itertools
import numpy as np

from app.analysis import indicators as I

NAN = np.nan


def _cross_up(a, b):
    p = np.zeros(len(a), bool)
    with np.errstate(invalid="ignore"):
        p[1:] = (a[1:] > b[1:]) & (a[:-1] <= b[:-1])
    return p


def _hold(enter, exit_, warm=0):
    pos = np.zeros(len(enter))
    cur = 0.0
    for i in range(len(enter)):
        if i < warm:
            pos[i] = 0
            continue
        if cur == 0 and enter[i]:
            cur = 1.0
        elif cur == 1 and exit_[i]:
            cur = 0.0
        pos[i] = cur
    return pos


def _gt(a, b):
    with np.errstate(invalid="ignore"):
        return a > b


def _lt(a, b):
    with np.errstate(invalid="ignore"):
        return a < b


def s_sma_cross(f, fast=20, slow=50):
    a, b = I.sma(f.c, fast), I.sma(f.c, slow)
    return _hold(_cross_up(a, b), _lt(a, b), slow)


def s_ema_cross(f, fast=12, slow=26):
    a, b = I.ema(f.c, fast), I.ema(f.c, slow)
    return _hold(_cross_up(a, b), _lt(a, b), slow)


def s_rsi_revert(f, n=14, lo=30, hi=55):
    r = I.rsi(f.c, n)
    return _hold(_lt(r, lo), _gt(r, hi), n + 1)


def s_rsi_trend(f, n=14, lo=50, hi=45):
    r = I.rsi(f.c, n)
    return _hold(_gt(r, 60), _lt(r, hi), n + 1)


def s_bollinger_revert(f, n=20, k=2.0):
    mid, up, lo, *_ = I.bollinger(f.c, n, k)
    return _hold(_lt(f.c, lo), _gt(f.c, mid), n)


def s_bollinger_break(f, n=20, k=2.0):
    mid, up, lo, *_ = I.bollinger(f.c, n, k)
    return _hold(_gt(f.c, up), _lt(f.c, mid), n)


def s_macd(f, fast=12, slow=26, sig=9):
    line, signal, _ = I.macd(f.c, fast, slow, sig)
    return _hold(_cross_up(line, signal), _lt(line, signal), slow + sig)


def s_donchian(f, n=20, m=10):
    up, _ = I.donchian_prev(f.h, f.l, n)
    _, dn = I.donchian_prev(f.h, f.l, m)
    return _hold(_gt(f.c, up), _lt(f.c, dn), n)


def s_turtle(f, n=55, m=20):
    return s_donchian(f, n, m)


def s_supertrend(f, n=10, mult=3.0):
    h, l, c = f.h, f.l, f.c
    atr = I.atr(h, l, c, n)
    hl2 = (h + l) / 2
    ub, lb = hl2 + mult * atr, hl2 - mult * atr
    fu, fl = ub.copy(), lb.copy()
    trend = np.zeros(len(c))
    for i in range(n + 1, len(c)):
        fu[i] = ub[i] if (ub[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = lb[i] if (lb[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        if c[i] > fu[i - 1]:
            trend[i] = 1
        elif c[i] < fl[i - 1]:
            trend[i] = -1
        else:
            trend[i] = trend[i - 1]
    return (trend == 1).astype(float)


def s_ichimoku(f, a=9, b=26, c2=52):
    h, l, c = f.h, f.l, f.c
    tenkan = (I.rolling_max(h, a) + I.rolling_min(l, a)) / 2
    kijun = (I.rolling_max(h, b) + I.rolling_min(l, b)) / 2
    sa = (tenkan + kijun) / 2
    sb = (I.rolling_max(h, c2) + I.rolling_min(l, c2)) / 2
    sa_s = np.concatenate([np.full(b, NAN), sa[:-b]])  # bulut 26 mum ileri kaydırılmış: bugünkü bulut = geçmişte hesaplanan
    sb_s = np.concatenate([np.full(b, NAN), sb[:-b]])
    top = np.fmax(sa_s, sb_s)
    return _hold(_gt(c, top) & _gt(tenkan, kijun), _lt(c, top) | _lt(tenkan, kijun), c2 + b)


def s_keltner_break(f, n=20, mult=1.5):
    mid = I.ema(f.c, n)
    atr = I.atr(f.h, f.l, f.c, n)
    return _hold(_gt(f.c, mid + mult * atr), _lt(f.c, mid), n)


def s_adx_trend(f, n=14, th=25):
    adx, pdi, mdi = I.adx(f.h, f.l, f.c, n)[:3]
    return _hold(_gt(adx, th) & _gt(pdi, mdi), _lt(pdi, mdi), n * 2)


def s_stoch(f, n=14, lo=20, hi=80):
    k, d = I.stoch(f.h, f.l, f.c, n)
    return _hold(_cross_up(k, d) & _lt(k, lo + 15), _gt(k, hi), n + 3)


def s_momentum(f, n=90, skip=5):
    c = f.c
    mom = np.full(len(c), NAN)
    mom[n:] = c[n - skip:-skip] / c[:-n] - 1 if skip else c[n:] / c[:-n] - 1
    return _hold(_gt(mom, 0), _lt(mom, 0), n)


def s_trend_filter(f, n=200):
    m = I.sma(f.c, n)
    return _hold(_gt(f.c, m), _lt(f.c, m), n)


# id: (ad, kategori, fonksiyon, parametre ızgarası, açıklama)
STRATEGIES = {
    "sma_cross": ("SMA Kesişim (Altın Çapraz)", "Trend", s_sma_cross, {"fast": [10, 20, 30], "slow": [50, 100, 200]}, "Hızlı ortalama yavaşı yukarı keserse al, aşağı keserse çık."),
    "ema_cross": ("EMA Kesişim", "Trend", s_ema_cross, {"fast": [8, 12, 21], "slow": [26, 50, 100]}, "Üstel ortalamalar; SMA'dan daha hızlı tepki verir."),
    "macd": ("MACD Sinyal Kesişimi", "Trend", s_macd, {"fast": [8, 12], "slow": [21, 26], "sig": [9]}, "MACD çizgisi sinyali yukarı keserse al."),
    "donchian": ("Donchian Kırılım", "Kırılım", s_donchian, {"n": [20, 40, 55], "m": [10, 20]}, "N mumun zirvesi aşılırsa al, M mumun dibi kırılırsa çık."),
    "turtle": ("Turtle (55/20)", "Kırılım", s_turtle, {"n": [55], "m": [20]}, "Ünlü Kaplumbağa tüccarları kuralı: 55 mum zirve kırılımı, 20 mum dip çıkışı."),
    "supertrend": ("SuperTrend", "Trend", s_supertrend, {"n": [7, 10, 14], "mult": [2.0, 3.0, 4.0]}, "ATR bandı tabanlı trend takibi."),
    "ichimoku": ("Ichimoku Bulut", "Trend", s_ichimoku, {"a": [9], "b": [26], "c2": [52]}, "Fiyat bulutun üstünde ve Tenkan>Kijun ise tut."),
    "adx_trend": ("ADX Trend Filtresi", "Trend", s_adx_trend, {"n": [14], "th": [20, 25, 30]}, "Güçlü trendde (ADX yüksek) +DI > −DI ise al."),
    "trend_filter": ("200'lük Ortalama Filtresi", "Trend", s_trend_filter, {"n": [100, 150, 200]}, "Fiyat uzun ortalamanın üstündeyken tut; en basit kıyas stratejisi."),
    "momentum": ("Zaman Serisi Momentumu", "Momentum", s_momentum, {"n": [60, 90, 120], "skip": [0, 5]}, "Son N mumluk getiri pozitifse tut."),
    "rsi_revert": ("RSI Aşırı Satım Dönüşü", "Ortalamaya dönüş", s_rsi_revert, {"n": [7, 14], "lo": [25, 30, 35], "hi": [50, 55, 65]}, "RSI düşükken al, toparlayınca çık."),
    "rsi_trend": ("RSI Momentum (60/45)", "Momentum", s_rsi_trend, {"n": [14], "lo": [50], "hi": [40, 45]}, "RSI 60'ı geçerse al, 45'in altına inerse çık."),
    "bollinger_revert": ("Bollinger Dönüş", "Ortalamaya dönüş", s_bollinger_revert, {"n": [20], "k": [1.5, 2.0, 2.5]}, "Alt banda dokununca al, ortaya dönünce çık."),
    "bollinger_break": ("Bollinger Kırılım", "Kırılım", s_bollinger_break, {"n": [20], "k": [1.5, 2.0]}, "Üst bandı yukarı kırınca al, orta banda dönünce çık."),
    "keltner": ("Keltner Kırılım", "Kırılım", s_keltner_break, {"n": [20], "mult": [1.0, 1.5, 2.0]}, "EMA + ATR kanalı üstü kırılım."),
    "stoch": ("Stokastik Dönüş", "Ortalamaya dönüş", s_stoch, {"n": [14], "lo": [20], "hi": [80]}, "Düşük bölgede %K, %D'yi yukarı keserse al."),
}


def _returns(f, pos, cost):
    o, c = f.o, f.c
    n = len(c)
    p1 = np.concatenate([[0.0], pos[:-1]])          # t-1 sinyali: t'de uygulanır
    p0 = np.concatenate([[0.0, 0.0], pos[:-2]]) if n > 2 else np.zeros(n)  # önceki tutulan
    r = np.zeros(n)
    with np.errstate(divide="ignore", invalid="ignore"):
        gap = o[1:] / c[:-1] - 1
        day = c[1:] / o[1:] - 1
    gap = np.nan_to_num(gap); day = np.nan_to_num(day)
    r[1:] = p0[1:] * gap + p1[1:] * day
    r -= cost * np.abs(p1 - p0)                      # her pozisyon değişiminde maliyet (komisyon+kayma)
    return r


def _metrics(r, ppy, pos=None):
    if len(r) < 5:
        return {"return_pct": 0.0, "sharpe": 0.0, "max_dd_pct": 0.0, "trades": 0}
    eq = np.cumprod(1 + r)
    dd = (eq / np.maximum.accumulate(eq) - 1).min()
    sd = r.std()
    sharpe = float(r.mean() / sd * np.sqrt(ppy)) if sd > 0 else 0.0
    out = {"return_pct": float((eq[-1] - 1) * 100), "sharpe": sharpe, "max_dd_pct": float(dd * 100)}
    if pos is not None:
        p = np.concatenate([[0.0], pos[:-1]])
        ent = np.flatnonzero((p[1:] == 1) & (p[:-1] == 0)) + 1
        ext = np.flatnonzero((p[1:] == 0) & (p[:-1] == 1)) + 1
        wins, gp, gl, n = 0, 0.0, 0.0, 0
        for e in ent:
            x = ext[ext > e]
            x = int(x[0]) if len(x) else len(r) - 1
            t = float(np.prod(1 + r[e:x + 1]) - 1)
            n += 1
            if t > 0:
                wins += 1; gp += t
            else:
                gl += -t
        out.update({"trades": n, "win_rate_pct": (wins / n * 100) if n else None, "profit_factor": (gp / gl) if gl > 0 else (None if not n else 99.0),
                    "exposure_pct": float(p.mean() * 100)})
    return out


def _grid(g):
    keys = list(g)
    for vals in itertools.product(*[g[k] for k in keys]):
        d = dict(zip(keys, vals))
        if "fast" in d and "slow" in d and d["fast"] >= d["slow"]:
            continue
        yield d


def evaluate(f, ppy: float, cost: float = 0.001, train_frac: float = 0.6, min_bars: int = 400):
    """Tüm stratejileri sıralar. Parametre = eğitimde en iyi Sharpe; skor = test diliminde (görülmemiş)."""
    n = len(f)
    if n < min_bars:
        raise ValueError(f"En az {min_bars} mum gerekir (mevcut {n})")
    cut = int(n * train_frac)
    bh = np.concatenate([[0.0], f.c[1:] / f.c[:-1] - 1])
    bh_test = _metrics(bh[cut:], ppy)
    rows = []
    for sid, (name, cat, fn, grid, desc) in STRATEGIES.items():
        best, best_s = None, -1e9
        for p in _grid(grid):
            try:
                pos = fn(f, **p)
            except Exception:
                continue
            tr = _metrics(_returns(f, pos, cost)[:cut], ppy)
            if tr["sharpe"] > best_s:
                best, best_s = (p, pos), tr["sharpe"]
        if best is None:
            continue
        p, pos = best
        r = _returns(f, pos, cost)
        te = _metrics(r[cut:], ppy, pos[cut:])
        trn = _metrics(r[:cut], ppy, pos[:cut])
        full = _metrics(r, ppy, pos)
        cur = "AL" if pos[-1] == 1 else "NAKİT"
        eq = np.cumprod(1 + r[cut:])
        step = max(1, len(eq) // 120)
        rows.append({"id": sid, "name": name, "category": cat, "desc": desc, "params": p, "now": cur,
                     "train": trn, "test": te, "full": full, "curve": [float(x) for x in eq[::step]],
                     "overfit": bool(trn["sharpe"] > 0.5 and te["sharpe"] < trn["sharpe"] * 0.3)})
    rows.sort(key=lambda x: (x["test"]["sharpe"], x["test"]["return_pct"]), reverse=True)
    for i, rrow in enumerate(rows):
        rrow["rank"] = i + 1
        rrow["beats_buy_hold"] = bool(rrow["test"]["return_pct"] > bh_test["return_pct"])
        rrow["reliable"] = bool(rrow["test"].get("trades", 0) >= 8)
    return {"bars": n, "train_bars": cut, "test_bars": n - cut, "cost_per_change_pct": cost * 100, "buy_hold_test": bh_test, "strategies": rows}
