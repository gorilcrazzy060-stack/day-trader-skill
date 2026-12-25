"""Anahtarlı (lisanslı/serbest katman) veri sağlayıcıları: Alpaca, Polygon, Twelve Data.

Anahtarlar yalnızca ortam değişkeninden (.env) okunur. Ayrıştırma ağdan ayrıdır (test edilebilir).
Bir sağlayıcı hata verirse market_feed bir sonrakine, en sonda Yahoo'ya düşer; hata durum sayfasında görünür.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

import numpy as np

from app.core.resample import drop_forming
from app.core.types import Frame
from app.providers.live import LiveFeedError, UA


def _env(k: str) -> str:
    return os.getenv(k, "").strip()


def _get(url: str, headers: dict | None = None, timeout: float = 12.0):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - sabit https sunucular
            return json.loads(r.read())
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise LiveFeedError(f"{type(e).__name__}: {str(e)[:120]}") from e


def _frame(rows: list, market: str, symbol: str, tf: str, source: str, venue: str, delayed: bool, note: str, now: datetime) -> Frame:
    if not rows:
        raise LiveFeedError(f"{source}: veri yok")
    a = np.array(rows, dtype=float)
    ok = ~np.isnan(a).any(axis=1)
    a = a[ok][np.argsort(a[ok][:, 0])]
    if len(a) == 0:
        raise LiveFeedError(f"{source}: kullanılabilir mum yok")
    f = Frame(market, symbol, tf, source, a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5], delayed=delayed, has_volume=bool(a[:, 5].sum() > 0), note=note)
    return drop_forming(f, venue, now)


# ---------------------------------------------------------------- Alpaca (yalnız ABD hisseleri)
ALPACA_TF = {"1m": "1Min", "5m": "5Min", "15m": "15Min", "30m": "30Min", "1h": "1Hour", "4h": "4Hour", "1d": "1Day"}


def parse_alpaca(payload: dict, market: str, symbol: str, tf: str, venue: str, now: datetime) -> Frame:
    rows = []
    for b in payload.get("bars") or []:
        t = datetime.fromisoformat(b["t"].replace("Z", "+00:00")).timestamp()
        rows.append([t, b["o"], b["h"], b["l"], b["c"], b.get("v", 0)])
    return _frame(rows, market, symbol, tf, "alpaca", venue, False, "Alpaca (IEX beslemesi: fiyat gerçek zamanlı, hacim yalnız IEX payı)", now)


def fetch_alpaca(market: str, symbol: str, provider_symbol: str, tf: str, venue: str) -> Frame:
    key, sec = _env("ALPACA_API_KEY"), _env("ALPACA_API_SECRET")
    if not key or not sec or tf not in ALPACA_TF:
        raise LiveFeedError("Alpaca ayarlı değil / zaman dilimi desteklenmiyor")
    days = {"1m": 5, "5m": 10, "15m": 20, "30m": 40, "1h": 120, "4h": 365, "1d": 900}[tf]
    start = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = urllib.parse.urlencode({"timeframe": ALPACA_TF[tf], "start": start, "limit": 10000, "adjustment": "split", "feed": _env("ALPACA_FEED") or "iex", "sort": "asc"})
    p = _get(f"https://data.alpaca.markets/v2/stocks/{urllib.parse.quote(provider_symbol)}/bars?{q}", {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec})
    return parse_alpaca(p, market, symbol, tf, venue, datetime.now(timezone.utc))


# ---------------------------------------------------------------- Polygon (yalnız ABD hisseleri)
POLY_TF = {"1m": (1, "minute"), "5m": (5, "minute"), "15m": (15, "minute"), "30m": (30, "minute"), "1h": (1, "hour"), "4h": (4, "hour"), "1d": (1, "day")}


def parse_polygon(payload: dict, market: str, symbol: str, tf: str, venue: str, now: datetime) -> Frame:
    rows = [[r["t"] / 1000.0, r["o"], r["h"], r["l"], r["c"], r.get("v", 0)] for r in payload.get("results") or []]
    return _frame(rows, market, symbol, tf, "polygon", venue, True, "Polygon (ücretsiz katmanda veri gecikmeli olabilir)", now)


def fetch_polygon(market: str, symbol: str, provider_symbol: str, tf: str, venue: str) -> Frame:
    key = _env("POLYGON_API_KEY")
    if not key or tf not in POLY_TF:
        raise LiveFeedError("Polygon ayarlı değil / zaman dilimi desteklenmiyor")
    m, span = POLY_TF[tf]
    now = datetime.now(timezone.utc)
    days = {"1m": 5, "5m": 10, "15m": 20, "30m": 40, "1h": 120, "4h": 365, "1d": 900}[tf]
    url = f"https://api.polygon.io/v2/aggs/ticker/{urllib.parse.quote(provider_symbol)}/range/{m}/{span}/{(now - timedelta(days=days)).strftime('%Y-%m-%d')}/{now.strftime('%Y-%m-%d')}?adjusted=true&sort=asc&limit=50000&apiKey={key}"
    return parse_polygon(_get(url), market, symbol, tf, venue, now)


# ---------------------------------------------------------------- Twelve Data (ABD + Borsa İstanbul)
TD_TF = {"1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min", "1h": "1h", "4h": "4h", "1d": "1day"}
TD_EXCHANGE = {"bist": "XIST"}
TD_PRIORITY = {"AMD", "NVDA", "INTC", "XAUUSD", "XAGUSD"}   # şirket robotları + altın/gümüş kotadan öncelikli pay alır
_TD_CALLS: list[float] = []
_TD_LOCK = __import__("threading").Lock()


def _td_budget(symbol: str) -> None:
    """Ücretsiz plan ≈ 8 istek/dk: 6'sı genel, son 2'si öncelikli semboller için ayrılır; aşılırsa zincir sıradaki sağlayıcıya geçer."""
    import time as _t
    now = _t.time()
    with _TD_LOCK:
        _TD_CALLS[:] = [t for t in _TD_CALLS if now - t < 62]
        cap = 8 if symbol in TD_PRIORITY else 6
        if len(_TD_CALLS) >= cap:
            raise LiveFeedError("Twelve Data dakika kotası dolu (ücretsiz plan 8/dk); sıradaki kaynağa geçiliyor")
        _TD_CALLS.append(now)


def td_symbol(market: str, symbol: str, yahoo: str | None) -> str | None:
    y = yahoo or ""
    if market == "bist":
        return symbol
    if market == "us_equities":
        return y or symbol
    if y.endswith("=X") and len(y) == 8:
        return f"{y[:3]}/{y[3:6]}"
    return {"GC=F": "XAU/USD", "SI=F": "XAG/USD", "XAUUSD=X": "XAU/USD", "XAGUSD=X": "XAG/USD"}.get(y)


def parse_twelvedata(payload: dict, market: str, symbol: str, tf: str, venue: str, now: datetime) -> Frame:
    if payload.get("status") == "error" or "values" not in payload:
        raise LiveFeedError(f"Twelve Data: {str(payload.get('message', 'veri yok'))[:120]}")
    rows = []
    for v in payload["values"]:
        d = v["datetime"]
        dt = datetime.strptime(d, "%Y-%m-%d %H:%M:%S" if " " in d else "%Y-%m-%d").replace(tzinfo=timezone.utc)
        rows.append([dt.timestamp(), v["open"], v["high"], v["low"], v["close"], v.get("volume") or 0])
    return _frame(rows, market, symbol, tf, "twelvedata", venue, False, "Twelve Data (plan/borsa kapsamına göre gecikme olabilir)", now)


def fetch_twelvedata(market: str, symbol: str, provider_symbol: str, tf: str, venue: str) -> Frame:
    key = _env("TWELVE_DATA_API_KEY")
    if not key or tf not in TD_TF:
        raise LiveFeedError("Twelve Data ayarlı değil / zaman dilimi desteklenmiyor")
    tds = td_symbol(market, symbol, provider_symbol)
    if not tds:
        raise LiveFeedError("Twelve Data kapsam dışı")
    _td_budget(symbol)
    q = {"symbol": tds, "interval": TD_TF[tf], "outputsize": 500, "order": "ASC", "timezone": "UTC", "apikey": key}
    if market in TD_EXCHANGE:
        q["exchange"] = TD_EXCHANGE[market]
    return parse_twelvedata(_get("https://api.twelvedata.com/time_series?" + urllib.parse.urlencode(q)), market, symbol, tf, venue, datetime.now(timezone.utc))


# ---------------------------------------------------------------- Stooq (anahtarsız, yalnız günlük ABD hisseleri; gün sonu verisi)
def parse_stooq(text: str, market: str, symbol: str, tf: str, venue: str, now: datetime) -> Frame:
    rows = []
    for ln in text.strip().splitlines()[1:]:
        p = ln.split(",")
        if len(p) < 5:
            continue
        try:
            dt = datetime.strptime(p[0], "%Y-%m-%d").replace(hour=21, tzinfo=timezone.utc)
            rows.append([dt.timestamp(), p[1], p[2], p[3], p[4], p[5] if len(p) > 5 else 0])
        except ValueError:
            continue
    return _frame(rows[-600:], market, symbol, tf, "stooq", venue, True, "Stooq (gün sonu verisi; gün içi gecikmeli)", now)


def fetch_stooq(market: str, symbol: str, provider_symbol: str, tf: str, venue: str) -> Frame:
    if market != "us_equities" or tf != "1d":
        raise LiveFeedError("Stooq yalnız ABD günlük")
    req = urllib.request.Request(f"https://stooq.com/q/d/l/?s={urllib.parse.quote(symbol.lower())}.us&i=d", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:  # noqa: S310 - sabit https
            txt = r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LiveFeedError(f"{type(e).__name__}: {str(e)[:100]}") from e
    return parse_stooq(txt, market, symbol, tf, venue, datetime.now(timezone.utc))


# Makro göstergeler için Stooq eşlemesi (anahtarsız, günlük) — Yahoo düşünce yedek
STOOQ_MACRO = {"^GSPC": "^spx", "^VIX": "^vix", "DX-Y.NYB": "dx.f", "^TNX": "10usy.b",
               "GC=F": "gc.f", "CL=F": "cl.f", "XU100.IS": "^xu100", "TRY=X": "usdtry"}


def fetch_stooq_macro(market: str, symbol: str, provider_symbol: str, tf: str, venue: str) -> Frame:
    if market != "macro" or tf != "1d":
        raise LiveFeedError("kapsam dışı")
    code = STOOQ_MACRO.get(provider_symbol)
    if not code:
        raise LiveFeedError("kapsam dışı")
    req = urllib.request.Request(f"https://stooq.com/q/d/l/?s={urllib.parse.quote(code)}&i=d", headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:  # noqa: S310 - sabit https
            txt = r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LiveFeedError(f"{type(e).__name__}: {str(e)[:100]}") from e
    if "Date" not in txt[:40]:
        raise LiveFeedError("Stooq veri döndürmedi")
    return parse_stooq(txt, market, symbol, tf, venue, datetime.now(timezone.utc))


CHAINS = {"us_equities": [("alpaca", fetch_alpaca), ("polygon", fetch_polygon), ("twelvedata", fetch_twelvedata)],
          "bist": [("twelvedata", fetch_twelvedata)],
          "forex": [("twelvedata", fetch_twelvedata)],
          "commodities": [("twelvedata", fetch_twelvedata)]}
LAST_RESORT = {"us_equities": [("stooq", fetch_stooq)], "macro": [("stooq", fetch_stooq_macro)]}   # Yahoo da başarısız olursa
