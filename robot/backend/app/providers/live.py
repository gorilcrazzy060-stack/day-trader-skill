"""Live public-data adapters (standard library HTTP only).

* Binance public REST klines (crypto). Public market-data endpoint, no API key.
* Yahoo Finance chart endpoint — UNOFFICIAL, usually delayed, research use only. For BIST / US / Europe /
  Asia / FX / commodities / indices. Use a licensed vendor (Matriks, Foreks, Polygon, IEX, LSEG ...) for
  anything that matters; implement the same `fetch(...)` signature and register it in market_feed.py.

Parsing is separated from networking so it can be unit-tested without network access.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import numpy as np

from app.core.resample import drop_forming
from app.core.types import Frame

UA = "Mozilla/5.0 (compatible; GlobalAITrading/0.3; research)"
BINANCE_HOSTS = ("https://data-api.binance.vision", "https://api.binance.com")


class LiveFeedError(RuntimeError):
    """Canlı veri hatası. status: HTTP durum kodu (varsa) — 404 gibi SEMBOLE özgü hatalar tüm sağlayıcıyı kapatmamalı."""

    def __init__(self, msg: str = "", status: int | None = None) -> None:
        super().__init__(msg)
        self.status = status


def _http_get(url: str, timeout: float = 12.0) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https hosts only
            return resp.read()
    except urllib.error.HTTPError as exc:
        raise LiveFeedError(f"HTTP {exc.code} ({exc.reason})", status=exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LiveFeedError(f"{type(exc).__name__}: {exc}") from exc


# ---------------------------------------------------------------- Kraken (Binance'in yedeği, anahtarsız)
KRAKEN = "https://api.kraken.com/0/public/"
KRAKEN_MIN = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440}
_KR = {"BTCUSDT": "XBTUSDT", "DOGEUSDT": "XDGUSDT"}


def _kraken(path: str) -> dict:
    d = json.loads(_http_get(KRAKEN + path, timeout=8))
    if d.get("error"):
        raise LiveFeedError(f"Kraken: {d['error'][0]}")
    return d["result"]


def kraken_prices(symbols: list[str]) -> dict[str, float]:
    """{'BTCUSDT': son_fiyat}"""
    back = {_KR.get(s, s): s for s in symbols}
    return {back[k]: float(v["c"][0]) for k, v in _kraken("Ticker?pair=" + ",".join(back)).items() if k in back}


def fetch_kraken(market: str, symbol: str, provider_symbol: str, timeframe: str) -> Frame:
    r = _kraken(f"OHLC?pair={_KR.get(provider_symbol, provider_symbol)}&interval={KRAKEN_MIN[timeframe]}")
    rows = next(v for k, v in r.items() if k != "last")
    if not rows:
        raise LiveFeedError("Kraken boş veri döndürdü")
    a = np.array([[float(x) for x in (*b[:5], b[6])] for b in rows], dtype=float)
    f = Frame(market, symbol, timeframe, "kraken", a[:, 0], a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5])
    return drop_forming(f, "CRYPTO", datetime.now(timezone.utc))


# ---------------------------------------------------------------- Binance
BINANCE_INTERVAL = {"1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m", "1h": "1h", "4h": "4h", "1d": "1d"}


def parse_binance_klines(raw: list, market: str, symbol: str, timeframe: str, now: datetime) -> Frame:
    if not raw:
        raise LiveFeedError("Binance boş veri döndürdü")
    arr = np.array([[float(r[0]) / 1000.0, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])]
                    for r in raw], dtype=float)
    f = Frame(market, symbol, timeframe, "binance", arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3], arr[:, 4], arr[:, 5])
    return drop_forming(f, "CRYPTO", now)


def fetch_binance(market: str, symbol: str, provider_symbol: str, timeframe: str, limit: int) -> Frame:
    if timeframe not in BINANCE_INTERVAL:
        raise LiveFeedError(f"Desteklenmeyen zaman dilimi: {timeframe}")
    qs = urllib.parse.urlencode({"symbol": provider_symbol, "interval": BINANCE_INTERVAL[timeframe],
                                 "limit": min(1000, limit + 1)})
    last_exc: Exception | None = None
    for host in BINANCE_HOSTS:
        try:
            raw = json.loads(_http_get(f"{host}/api/v3/klines?{qs}"))
            return parse_binance_klines(raw, market, symbol, timeframe, datetime.now(timezone.utc))
        except Exception as exc:  # try the next host
            last_exc = exc
    raise LiveFeedError(f"Binance erişilemedi: {last_exc}")


# ---------------------------------------------------------------- Yahoo
YAHOO_PARAMS = {"15m": ("15m", "30d"), "1h": ("60m", "6mo"), "1d": ("1d", "2y")}


def parse_yahoo_chart(payload: dict, market: str, symbol: str, timeframe: str, venue: str, now: datetime) -> Frame:
    chart = payload.get("chart") or {}
    if chart.get("error"):
        raise LiveFeedError(f"Yahoo hata: {chart['error']}", status=404 if "not found" in str(chart["error"]).lower() or "no data" in str(chart["error"]).lower() else None)
    res = (chart.get("result") or [None])[0]
    if not res or not res.get("timestamp"):
        raise LiveFeedError("Yahoo veri döndürmedi", status=404)
    q = res["indicators"]["quote"][0]
    ts = np.array(res["timestamp"], dtype=float)

    def col(name):
        return np.array([np.nan if x is None else x for x in q.get(name, [])], dtype=float)

    o, h, l, c, v = col("open"), col("high"), col("low"), col("close"), col("volume")
    ok = ~(np.isnan(o) | np.isnan(h) | np.isnan(l) | np.isnan(c))
    v = np.where(np.isnan(v), 0.0, v)
    f = Frame(market, symbol, timeframe, "yahoo", ts[ok], o[ok], h[ok], l[ok], c[ok], v[ok], delayed=True,
              has_volume=bool(v[ok].sum() > 0),
              note="Yahoo Finance (resmî olmayan, gecikmeli olabilir) — lisanslı sağlayıcı önerilir")
    if len(f) == 0:
        raise LiveFeedError("Yahoo: kullanılabilir mum yok")
    return drop_forming(f, venue, now)


def fetch_yahoo(market: str, symbol: str, provider_symbol: str, timeframe: str, venue: str) -> Frame:
    if timeframe not in YAHOO_PARAMS:
        raise LiveFeedError(f"Yahoo için desteklenmeyen zaman dilimi: {timeframe}")
    interval, rng = YAHOO_PARAMS[timeframe]
    sym = urllib.parse.quote(provider_symbol, safe="")
    last: Exception | None = None
    payload = None
    for host in ("query1", "query2"):
        try:
            payload = json.loads(_http_get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}?interval={interval}&range={rng}&includePrePost=false"))
            break
        except (LiveFeedError, ValueError) as exc:
            last = exc
            if getattr(exc, "status", None) == 404:   # sembol Yahoo'da yok: ikinci sunucuyu denemeye gerek yok
                break
    if payload is None:
        raise LiveFeedError(f"Yahoo: {provider_symbol} için {last}", status=getattr(last, "status", None))
    return parse_yahoo_chart(payload, market, symbol, timeframe, venue, datetime.now(timezone.utc))
