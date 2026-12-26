"""Technical indicators (numpy). Every indicator is CAUSAL: value at index i only uses data up to i."""
from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as _swv

NAN = np.nan


def sma(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), NAN)
    if len(x) >= n:
        cs = np.cumsum(np.insert(x, 0, 0.0))
        out[n - 1:] = (cs[n:] - cs[:-n]) / n
    return out


def ema(x: np.ndarray, n: int) -> np.ndarray:
    out = np.full(len(x), NAN)
    valid = np.flatnonzero(~np.isnan(x))
    if len(valid) < n:
        return out
    s = valid[0]
    a = 2.0 / (n + 1)
    out[s + n - 1] = x[s:s + n].mean()
    for i in range(s + n, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def _wilder(x: np.ndarray, n: int, start: int) -> np.ndarray:
    out = np.full(len(x), NAN)
    if len(x) < start + n:
        return out
    out[start + n - 1] = x[start:start + n].mean()
    for i in range(start + n, len(x)):
        out[i] = (out[i - 1] * (n - 1) + x[i]) / n
    return out


def rsi(c: np.ndarray, n: int = 14) -> np.ndarray:
    d = np.diff(c, prepend=c[0])
    gain, loss = np.where(d > 0, d, 0.0), np.where(d < 0, -d, 0.0)
    ag, al = _wilder(gain, n, 1), _wilder(loss, n, 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = ag / al
        out = 100 - 100 / (1 + rs)
    out = np.where(al == 0, 100.0, out)
    out[np.isnan(ag)] = NAN
    return out


def true_range(h, l, c) -> np.ndarray:
    pc = np.roll(c, 1)
    pc[0] = c[0]
    return np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))


def atr(h, l, c, n: int = 14) -> np.ndarray:
    return _wilder(true_range(h, l, c), n, 1)


def adx(h, l, c, n: int = 14):
    up = np.diff(h, prepend=h[0])
    dn = -np.diff(l, prepend=l[0])
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = true_range(h, l, c)
    atr_w = _wilder(tr, n, 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * _wilder(pdm, n, 1) / atr_w
        mdi = 100 * _wilder(mdm, n, 1) / atr_w
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    dx0 = np.where(np.isnan(dx), 0.0, dx)
    first = int(np.argmax(~np.isnan(dx))) if (~np.isnan(dx)).any() else len(dx)
    a = np.full(len(c), NAN)
    if len(c) >= first + n:
        a[first + n - 1] = dx0[first:first + n].mean()
        for i in range(first + n, len(c)):
            a[i] = (a[i - 1] * (n - 1) + dx0[i]) / n
    return a, pdi, mdi


def macd(c, fast=12, slow=26, sig=9):
    line = ema(c, fast) - ema(c, slow)
    signal = ema(line, sig)
    return line, signal, line - signal


def rolling_max(x, n):
    out = np.full(len(x), NAN)
    if len(x) >= n:
        out[n - 1:] = _swv(x, n).max(axis=1)
    return out


def rolling_min(x, n):
    out = np.full(len(x), NAN)
    if len(x) >= n:
        out[n - 1:] = _swv(x, n).min(axis=1)
    return out


def rolling_std(x, n):
    out = np.full(len(x), NAN)
    if len(x) >= n:
        out[n - 1:] = _swv(x, n).std(axis=1)
    return out


def stoch(h, l, c, n=14, d=3):
    hh, ll = rolling_max(h, n), rolling_min(l, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        k = 100 * (c - ll) / (hh - ll)
    return k, sma(np.where(np.isnan(k), 0.0, k), d)


def bollinger(c, n=20, k=2.0):
    mid = sma(c, n)
    sd = rolling_std(c, n)
    up, lo = mid + k * sd, mid - k * sd
    with np.errstate(divide="ignore", invalid="ignore"):
        pb = (c - lo) / (up - lo)
        bw = (up - lo) / mid
    return mid, up, lo, pb, bw


def obv(c, v):
    return np.cumsum(np.sign(np.diff(c, prepend=c[0])) * v)


def cmf(h, l, c, v, n=20):
    with np.errstate(divide="ignore", invalid="ignore"):
        mfm = np.where(h > l, ((c - l) - (h - c)) / (h - l), 0.0)
    mfv = mfm * v
    out = np.full(len(c), NAN)
    if len(c) >= n:
        num = np.convolve(mfv, np.ones(n), "valid")
        den = np.convolve(v, np.ones(n), "valid")
        with np.errstate(divide="ignore", invalid="ignore"):
            out[n - 1:] = np.where(den > 0, num / den, 0.0)
    return out


def vwap_rolling(h, l, c, v, n=20):
    tp = (h + l + c) / 3
    out = np.full(len(c), NAN)
    if len(c) >= n:
        num = np.convolve(tp * v, np.ones(n), "valid")
        den = np.convolve(v, np.ones(n), "valid")
        with np.errstate(divide="ignore", invalid="ignore"):
            out[n - 1:] = np.where(den > 0, num / den, np.nan)
    return out


def donchian_prev(h, l, n=20):
    """Highest high / lowest low of the PREVIOUS n bars (excludes the current bar)."""
    hh, ll = rolling_max(h, n), rolling_min(l, n)
    return np.concatenate([[NAN], hh[:-1]]), np.concatenate([[NAN], ll[:-1]])


def log_returns(c):
    r = np.zeros(len(c))
    r[1:] = np.log(c[1:] / c[:-1])
    return r


def pivots(h, l, k=3):
    """Confirmed swing highs / lows (k bars on each side). Only confirmed pivots (index <= n-1-k) are returned."""
    ph, pl = [], []
    for i in range(k, len(h) - k):
        if h[i] == h[i - k:i + k + 1].max() and h[i] > h[i - 1]:
            ph.append(i)
        if l[i] == l[i - k:i + k + 1].min() and l[i] < l[i - 1]:
            pl.append(i)
    return ph, pl


def sr_levels(h, l, c, atr_last: float, lookback=300, k=3, max_levels=6):
    """Cluster swing pivots into support / resistance levels. Returns dict with levels sorted by price."""
    a = max(0, len(c) - lookback)
    ph, pl = pivots(h[a:], l[a:], k)
    pts = [h[a + i] for i in ph] + [l[a + i] for i in pl]
    if not pts or not atr_last or atr_last != atr_last:
        return {"levels": [], "support": None, "resistance": None}
    pts.sort()
    tol = 0.6 * atr_last
    clusters: list[list[float]] = []
    for p in pts:
        if clusters and p - np.mean(clusters[-1]) <= tol:
            clusters[-1].append(p)
        else:
            clusters.append([p])
    levels = [{"price": float(np.mean(cl)), "touches": len(cl)} for cl in clusters if len(cl) >= 2]
    levels.sort(key=lambda x: -x["touches"])
    levels = sorted(levels[:max_levels], key=lambda x: x["price"])
    last = c[-1]
    below = [x for x in levels if x["price"] < last]
    above = [x for x in levels if x["price"] > last]
    return {"levels": levels, "support": below[-1] if below else None, "resistance": above[0] if above else None}


def fibonacci(h, l, lookback=120):
    a = max(0, len(h) - lookback)
    hi_i, lo_i = a + int(np.argmax(h[a:])), a + int(np.argmin(l[a:]))
    hi, lo = float(h[hi_i]), float(l[lo_i])
    up = lo_i < hi_i  # last big swing was upward
    span = hi - lo
    ratios = [0.236, 0.382, 0.5, 0.618, 0.786]
    lv = {str(r): (hi - span * r if up else lo + span * r) for r in ratios}
    return {"direction": "up" if up else "down", "swing_high": hi, "swing_low": lo, "levels": lv}


def compute_all(f) -> dict[str, np.ndarray]:
    o, h, l, c, v = f.o, f.h, f.l, f.c, f.v
    ind: dict[str, np.ndarray] = {}
    ind["ema20"], ind["ema50"], ind["ema200"] = ema(c, 20), ema(c, 50), ema(c, 200)
    ind["rsi"] = rsi(c)
    ind["atr"] = atr(h, l, c)
    ind["adx"], ind["pdi"], ind["mdi"] = adx(h, l, c)
    ind["macd"], ind["macd_signal"], ind["macd_hist"] = macd(c)
    ind["stoch_k"], ind["stoch_d"] = stoch(h, l, c)
    ind["bb_mid"], ind["bb_up"], ind["bb_lo"], ind["bb_pb"], ind["bb_bw"] = bollinger(c)
    ind["don_hi"], ind["don_lo"] = donchian_prev(h, l, 20)
    ind["obv"] = obv(c, v)
    ind["cmf"] = cmf(h, l, c, v)
    ind["vwap"] = vwap_rolling(h, l, c, v)
    ind["ret"] = log_returns(c)
    from app.analysis import price_action
    price_action.prepare(ind, f)
    return ind
