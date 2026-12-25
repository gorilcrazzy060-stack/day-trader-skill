"""Backtest + Walk-Forward + Monte Carlo (mevcut motorlar): tek çağrıda sarmalayıcı."""
from __future__ import annotations

from app.backtesting import backtest_engine, monte_carlo, walk_forward
from app.markets.registry import get_market
from app.services import market_feed as feed


def run(market: str, symbol: str, tf: str = "1h", params: dict | None = None) -> dict:
    f = feed.get_frame(market, symbol, tf, 1500)
    if len(f) < 450:
        raise ValueError(f"En az 450 mum gerekir (mevcut {len(f)})")
    mdef, params = get_market(market), params or {}
    res = backtest_engine.run(f, mdef, params, pre=backtest_engine.score_series(f))
    return {"result": {k: v for k, v in res.items() if k != "trades_list"}, "walk_forward": walk_forward.run(f, mdef, params), "monte_carlo": monte_carlo.trade_bootstrap(res["trades_list"]),
            "simulated": f.is_simulated, "note": "Gerçek zamanlı sanal (paper) işlemle de doğrula; geçmiş performans garanti değildir."}
