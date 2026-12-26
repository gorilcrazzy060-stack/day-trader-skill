"""Order Flow: kriptoda Binance emir defteri; diğer piyasalarda mum tabanlı alış/satış baskısı (vekil)."""
from __future__ import annotations


def run(market: str, symbol: str, sm: dict | None) -> dict:
    if market == "crypto":
        try:
            from app.services import orderflow
            return {"source": "binance_depth", **orderflow.analyze(symbol)}
        except Exception as e:
            err = str(e)[:100]
    else:
        err = None
    return {"source": "candle_proxy", "buy_sell_pressure": (sm or {}).get("buy_sell_pressure"), "pressure_label": (sm or {}).get("pressure_label"),
            "note": "Gerçek emir defteri yok; mum konumu×hacim vekili." + (f" (Emir defteri alınamadı: {err})" if err else "")}
