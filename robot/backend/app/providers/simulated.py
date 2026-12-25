"""Deterministic SIMULATED market data (regime-switching, fat tails, volatility clustering, volume spikes).

Only for demo / offline development / tests. Every Frame it returns has is_simulated=True and the whole system
labels it as such. It is NEVER real market data and must never be used for real trading decisions.
"""
from __future__ import annotations

import zlib
from datetime import datetime, timezone

import numpy as np

from app.core.resample import drop_forming, resample
from app.core.types import Frame
from app.markets.registry import MARKETS, get_instrument, get_market, venue_is_open

ANCHORS = {
    "BTC/USDT": 68000, "ETH/USDT": 3400, "SOL/USDT": 160, "BNB/USDT": 610, "XRP/USDT": 0.62,
    "ASELS": 185, "THYAO": 310, "GARAN": 125, "AKBNK": 66, "EREGL": 26, "KCHOL": 195, "BIMAS": 520, "TUPRS": 190,
    "AAPL": 232, "MSFT": 455, "NVDA": 138, "TSLA": 255, "AMZN": 198, "GOOGL": 182, "META": 590,
    "ASML": 690, "TSM": 190, "MU": 105, "ARM": 150, "INTC": 24, "AVGO": 170, "SAP": 235, "SIE": 190, "MC": 560, "SHEL": 27.5,
    "7203": 2750, "6758": 3300, "0700": 410, "005930": 62000,
    "EURUSD": 1.085, "GBPUSD": 1.29, "USDJPY": 151.5, "USDTRY": 34.4,
    "XAUUSD": 2720, "XAGUSD": 32.5, "GC=F": 2720, "SI=F": 32.5, "CL=F": 71.5, "NG=F": 2.8,
    "^GSPC": 5800, "^IXIC": 18400, "^GDAXI": 19200, "^N225": 38500, "XU100": 9700,
    "^VIX": 17.5, "DX-Y.NYB": 104.0, "^TNX": 4.25,
}
DOLLAR_VOL = {"crypto": 2.5e7, "equity": 8e7, "fx": 0, "commodity": 1.5e8, "index": 0}
ANNUAL_VOL = {"crypto": 0.65, "equity": 0.30, "fx": 0.09, "commodity": 0.28, "index": 0.17}
# regime: (drift in units of annual vol, vol multiplier)
REGIMES = [(1.3, 0.8), (-1.2, 0.95), (0.0, 0.7), (-0.2, 2.1)]
TRANS = np.array([[0.965, 0.010, 0.020, 0.005],
                  [0.012, 0.960, 0.023, 0.005],
                  [0.022, 0.022, 0.950, 0.006],
                  [0.050, 0.060, 0.070, 0.820]])
TRANS = TRANS / TRANS.sum(axis=1, keepdims=True)

_CACHE: dict = {}


def _seed(symbol: str) -> int:
    return zlib.crc32(symbol.encode()) & 0xFFFFFFFF


def _anchor(symbol: str) -> float:
    if symbol in ANCHORS:
        return float(ANCHORS[symbol])
    return 20 + (_seed(symbol) % 28000) / 100.0


def _generate_base(symbol: str, asset_class: str, venue: str, base_sec: int, end_ts: float) -> dict:
    origin = datetime(2025, 9, 1, tzinfo=timezone.utc).timestamp() if base_sec >= 3600 else \
        datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp()
    k_end = int((end_ts - origin) // base_sec)
    grid = origin + np.arange(0, k_end + 1) * base_sec
    grid = grid[grid + base_sec <= end_ts]
    keep = np.array([venue_is_open(venue, datetime.fromtimestamp(x, timezone.utc)) for x in grid])
    t = grid[keep]
    n = len(t)
    rng = np.random.default_rng(_seed(symbol))
    span_years = max(1e-6, (t[-1] - t[0]) / (365.25 * 86400))
    bars_per_year = n / span_years
    ann_vol = ANNUAL_VOL[asset_class] * (0.8 + (_seed(symbol + "v") % 60) / 100.0)
    if symbol in ("USDTRY",):
        ann_vol = 0.14
    sig_bar = ann_vol / np.sqrt(bars_per_year)
    # regime path
    states = np.zeros(n, dtype=int)
    s = int(rng.integers(0, 3))
    u = rng.random(n)
    cum = np.cumsum(TRANS, axis=1)
    for i in range(n):
        s = int(np.searchsorted(cum[s], u[i]))
        s = min(s, 3)
        states[i] = s
    mu = np.array([REGIMES[x][0] for x in states]) * ann_vol / bars_per_year
    vm = np.array([REGIMES[x][1] for x in states])
    z = rng.standard_t(5, n) / np.sqrt(5 / 3)
    # volatility clustering: smooth multiplier from past absolute shocks
    vol = np.empty(n)
    cur = 1.0
    for i in range(n):
        vol[i] = cur
        cur = 0.94 * cur + 0.06 * (0.6 + 0.8 * min(abs(z[i]), 4))
    r = mu + sig_bar * vm * vol * z
    jumps = rng.random(n) < (1.5 / 1000)
    r = r + jumps * rng.choice([-1, 1], n) * sig_bar * rng.uniform(3, 6, n)
    logp = np.cumsum(r)
    # fixed origin => history never changes when new bars are appended (deterministic, no repainting)
    close = _anchor(symbol) * np.exp(logp)
    open_ = np.empty(n)
    open_[0] = close[0]
    open_[1:] = close[:-1]
    # overnight/session gaps for exchange-traded instruments
    gap_mask = np.diff(t, prepend=t[0]) > base_sec * 1.5
    open_ = np.where(gap_mask, open_ * (1 + rng.normal(0, sig_bar * 1.2, n)), open_)
    wick = np.abs(rng.normal(0, sig_bar * 0.45, (2, n))) * close
    high = np.maximum(open_, close) + wick[0] * (0.6 + vm * 0.4)
    low = np.minimum(open_, close) - wick[1] * (0.6 + vm * 0.4)
    low = np.maximum(low, 1e-9)
    # volume
    base_dv = DOLLAR_VOL[asset_class]
    sym_mult = 0.3 + (_seed(symbol + "d") % 200) / 100.0
    if asset_class == "crypto" and symbol == "BTC/USDT":
        sym_mult = 3.0
    if base_dv > 0:
        local_hours = np.array([datetime.fromtimestamp(x, timezone.utc).hour for x in t])
        seas = 1.0 + 0.35 * np.cos((local_hours - 14) / 24 * 2 * np.pi)
        spike = 1 + (rng.random(n) < 0.012) * rng.uniform(3, 8, n)
        dv = base_dv * sym_mult * seas * np.exp(rng.normal(0, 0.45, n)) * (1 + 1.2 * np.abs(z) * vm / 2) * spike
        volume = dv / close
    else:
        volume = np.zeros(n)
    return {"t": t, "o": open_, "h": high, "l": low, "c": close, "v": volume}


def get_frame(market: str, symbol: str, timeframe: str, limit: int, now: datetime | None = None) -> Frame:
    now = now or datetime.now(timezone.utc)
    mdef = MARKETS.get(market) if market in MARKETS else None
    if mdef is not None:
        ins = get_instrument(market, symbol)
        venue, asset_class = ins.venue, mdef.asset_class
    else:  # macro reference symbols
        venue = "FX" if symbol in ("DX-Y.NYB", "GC=F", "CL=F") else "NYSE"
        asset_class = "index"
    base_sec = 900 if timeframe == "15m" else 3600
    bucket = int(now.timestamp() // base_sec)
    key = (symbol, base_sec, bucket)
    if key not in _CACHE:
        for k in [k for k in _CACHE if k[0] == symbol and k[1] == base_sec]:
            _CACHE.pop(k, None)
        _CACHE[key] = _generate_base(symbol, asset_class, venue, base_sec, bucket * base_sec)
    d = _CACHE[key]
    has_vol = bool(d["v"].any())
    base_tf = "15m" if base_sec == 900 else "1h"
    f = Frame(market, symbol, base_tf, "simulated", d["t"], d["o"], d["h"], d["l"], d["c"], d["v"],
              is_simulated=True, delayed=False, has_volume=has_vol, note="SİMÜLASYON verisi — gerçek piyasa verisi değil")
    if timeframe in ("4h", "1d"):
        f = resample(f, timeframe, venue)
        f = drop_forming(f, venue, now)
    return f.tail(limit)
