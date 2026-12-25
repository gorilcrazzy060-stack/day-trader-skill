"""Küresel yarı iletken izleme listesi (AMD, NVDA, TSM, ASML, AVGO, MU, ARM, INTC).

AMD/NVIDIA robotlarından AYRIDIR: yalnız genel görünüm sağlar, hiçbir robotun kararına/hafızasına girmez.
Veri: mevcut sağlayıcı zinciri (fiyat) + Finnhub (anahtar varsa: hedef fiyat, uzlaşı, çarpanlar, haber). Anahtar yoksa alan 'bağlı değil'.
Kırılgan yfinance `.info` kazıması kullanılmaz.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from app.services import company_ai as ca

WATCHLIST = {"AMD": ("us_equities", "Advanced Micro Devices"), "NVDA": ("us_equities", "NVIDIA"), "TSM": ("us_equities", "Taiwan Semiconductor"),
             "ASML": ("europe", "ASML Holding"), "AVGO": ("us_equities", "Broadcom"), "MU": ("us_equities", "Micron Technology"), "ARM": ("us_equities", "Arm Holdings"), "INTC": ("us_equities", "Intel")}
_CACHE: dict = {}
_LOCK = threading.Lock()


def _cached(key: str, ttl: float, fn):
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1]
    val = fn()
    with _LOCK:
        _CACHE[key] = (time.time(), val)
    return val


def _fh(path: str, **q):
    key = os.getenv("FINNHUB_API_KEY", "").strip()
    req = urllib.request.Request(f"https://finnhub.io/api/v1/{path}?" + urllib.parse.urlencode({**q, "token": key}), headers={"User-Agent": ca.UA})
    with urllib.request.urlopen(req, timeout=10) as r:  # noqa: S310
        return json.loads(r.read())


def quote(terminal, symbol: str) -> dict:
    from app.services import market_feed as feed, ticker
    market, name = WATCHLIST[symbol][0], WATCHLIST[symbol][1]
    out = {"symbol": symbol, "name": name, "market": market, "price": None, "change_pct": None, "status": "veri yok", "source": None}
    try:
        f = feed.get_frame(market, symbol, "1d", 60)
    except Exception as e:
        out["error"] = str(e)[:100]
        return out
    tk = ticker.get_ticker().ticks.get(f"{market}:{symbol}")
    now = time.time()
    px = float(tk[0]) if tk and now - tk[2] < 600 else float(f.c[-1])
    ts = float(tk[2]) if tk and now - tk[2] < 600 else float(f.t[-1])
    prev = float(f.c[-2]) if len(f.c) > 1 else None
    out.update({"price": px, "price_ts": ts, "age_s": round(now - ts, 1), "source": f.source, "previous_close": prev,
                "change_pct": (tk[1] if tk and tk[1] is not None else ((px / prev - 1) * 100 if prev else None)),
                "status": "SİMÜLASYON" if f.is_simulated else "GECİKMELİ OLABİLİR" if f.source != "alpaca" else "CANLI (IEX)"})
    return out


def fundamentals(symbol: str) -> dict:
    if not os.getenv("FINNHUB_API_KEY", "").strip():
        return {"available": False, "note": "FINNHUB_API_KEY girilmedi"}
    def go():
        try:
            rec = ca.parse_finnhub_reco_all(_fh("stock/recommendation", symbol=symbol))
            return {"available": True, "metrics": ca.parse_finnhub_metric(_fh("stock/metric", symbol=symbol, metric="all")), "price_target": ca.parse_finnhub_targets(_fh("stock/price-target", symbol=symbol)),
                    "consensus": ca.consensus(rec[0] if rec else None)}
        except Exception as e:
            return {"available": False, "note": f"Finnhub: {str(e)[:90]}"}
    return _cached("fund:" + symbol, 3600, go)


def market(terminal) -> dict:
    rows = []
    for s in WATCHLIST:
        q = quote(terminal, s)
        rows.append({**q, **{k: v for k, v in fundamentals(s).items() if k != "available"}, "fundamentals_available": fundamentals(s)["available"]})
    return {"updated_at": datetime.now(timezone.utc).isoformat(), "stocks": rows,
            "note": "Yalnız genel görünüm; AMD/NVIDIA robotlarının kararlarına karışmaz. Gerçek zamanlı kurumsal fon işlemi ve banka araştırma raporlarının tamamı bu sürümde yoktur (lisanslı veri gerekir)."}


def news(symbol: str | None = None, limit: int = 40) -> dict:
    if not os.getenv("FINNHUB_API_KEY", "").strip():
        return {"news": [], "available": False, "note": "FINNHUB_API_KEY girilmedi: küresel şirket haberi alınamıyor."}
    syms = [symbol] if symbol else ["AMD", "NVDA", "TSM", "ASML", "AVGO"]
    items, err = [], None
    end = datetime.now(timezone.utc).date()
    for s in syms:
        def go(s=s):
            return ca.parse_finnhub_company_news(_fh("company-news", symbol=s, **{"from": str(end - timedelta(days=7)), "to": str(end)}), 15)
        try:
            for it in _cached("news:" + s, 300, go):
                items.append({**it, **ca.classify(it["title"], it["summary"], it["source"], it["link"]), "symbol": s})
        except Exception as e:
            err = str(e)[:90]
    seen, out = set(), []
    for it in sorted(items, key=lambda x: -x["ts"]):
        k = frozenset(ca._tokens(it["title"]))
        if any(ca.jaccard(k, o) >= 0.6 for o in seen):
            continue
        seen.add(k)
        out.append(it)
    return {"news": out[:limit], "available": True, "error": err}
