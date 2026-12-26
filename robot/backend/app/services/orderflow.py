"""Kripto emir defteri + işlem akışı → signal_engine. Binance halka açık uçları (anahtarsız).
Not: REST derinlik görüntüsünde borsa zaman damgası yoktur; 'data_age_ms' istek gecikmesini ölçer. Gerçek tick/L2 için Databento/dxFeed gerekir."""
from __future__ import annotations

import time
import urllib.parse

from app.engines.signal_engine import calculate_signal
from app.markets.registry import get_market
from app.services.ticker import get_ticker


def analyze(symbol: str) -> dict:
    ins = next((i for i in get_market("crypto").instruments if i.symbol == symbol), None)
    if not ins or not ins.binance:
        raise LookupError("Yalnızca kripto ürünler için emir defteri analizi var")
    tk = get_ticker()
    q = urllib.parse.quote(ins.binance)
    t0 = time.time()
    depth = tk._binance_get(f"/api/v3/depth?symbol={q}&limit=100")
    ts_ms = int(time.time() * 1000)
    kl = tk._binance_get(f"/api/v3/klines?symbol={q}&interval=1m&limit=61")
    bids = [(float(p), float(v)) for p, v in depth["bids"]]
    asks = [(float(p), float(v)) for p, v in depth["asks"]]
    mid = (bids[0][0] + asks[0][0]) / 2
    band = mid * 0.01  # orta fiyatın ±%1'i içindeki likidite
    bid_v = sum(v for p, v in bids if p >= mid - band)
    ask_v = sum(v for p, v in asks if p <= mid + band)
    vols = [float(k[5]) for k in kl[:-1]]
    closes = [float(k[4]) for k in kl]
    whales = {"buy_n": 0, "sell_n": 0, "buy_usd": 0.0, "sell_usd": 0.0, "threshold_usd": 0}
    try:  # balina avı: son 1000 işlemde büyük emirler (eşik: işlem tutarı dağılımının üst %2'si ve en az 100 bin $)
        tr = tk._binance_get(f"/api/v3/trades?symbol={q}&limit=1000")
        notional = sorted(float(t["price"]) * float(t["qty"]) for t in tr)
        thr = max(100_000.0, notional[int(len(notional) * 0.98)] if notional else 0)
        whales["threshold_usd"] = thr
        for t in tr:
            usd = float(t["price"]) * float(t["qty"])
            if usd >= thr:
                k = "sell" if t.get("isBuyerMaker") else "buy"  # alıcı maker ise saldırgan taraf satıcıdır
                whales[k + "_n"] += 1; whales[k + "_usd"] += usd
    except Exception:
        whales = None
    res = calculate_signal(symbol, mid, closes[0], float(kl[-1][5]), sum(vols) / max(1, len(vols)), bid_v, ask_v, ts_ms)
    res.update({"whales": whales, "request_ms": int((time.time() - t0) * 1000), "spread_bps": round((asks[0][0] - bids[0][0]) / mid * 1e4, 2),
                "bid_wall": max(bids, key=lambda x: x[1]), "ask_wall": max(asks, key=lambda x: x[1]),
                "note": "Emir defteri ±%1 bandı + 1 dk hacim + 60 dk momentum. Bilgi amaçlıdır; emir yetkisi yoktur."})
    return res
