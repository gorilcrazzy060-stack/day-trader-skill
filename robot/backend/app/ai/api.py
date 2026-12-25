"""AI katmanı iş mantığı (terminal rotaları ve FastAPI router'ları ortak kullanır)."""
from __future__ import annotations

from app.ai import (backtesting, bull_bear_ai, market_regime, multi_agent, opportunity_scanner, order_flow, portfolio_optimizer,
                    prediction_tracker, risk_manager, self_learning, smart_money)
from app.services import market_feed as feed
from app.services.terminal import get_terminal


def learned() -> dict:
    t = get_terminal()
    return prediction_tracker.stats(t.store)


def insight(market: str, symbol: str) -> dict:
    t = get_terminal()
    rep = t.analyze(market, symbol, persist=False)
    if not rep.get("ok"):
        return {"ok": False, "error": rep.get("error", "Analiz yapılamadı")}
    cons = rep.get('council') or multi_agent.council(rep)
    f = feed.get_frame(market, symbol, rep["timeframe"], 300)
    sm = rep.get('smart_money') or smart_money.analyze(f)
    acct = t.account_view()
    plan = rep.get("plan") or {}
    sz = risk_manager.size(acct["equity"], plan["entry"], plan["stop"]) if plan.get("entry") and plan.get("stop") else None
    dyn = risk_manager.dynamic_stop(f, plan["side"]) if plan.get("side") else None
    return {"ok": True, "market": market, "symbol": symbol, "name": rep["name"], "price": rep["price"], "action": rep["action"], "action_label": rep["action_label"],
            "confidence": rep["confidence"], "regime": rep.get("regime"), "simulated": (rep.get("data") or {}).get("is_simulated"), "consensus": cons,
            "bull_bear": bull_bear_ai.debate(rep), "smart_money": sm, "order_flow": order_flow.run(market, symbol, sm), "risk": {"sizing": sz, "dynamic_stop": dyn, "plan": plan or None,
            "exposure": risk_manager.exposure(acct), "emergency": risk_manager.emergency(acct)}}


def regime() -> dict:
    return market_regime.breadth(get_terminal().store)


def risk_overview() -> dict:
    acct = get_terminal().account_view()
    return {"equity": acct["equity"], "day_pnl_pct": acct["day_pnl_pct"], "drawdown_pct": acct["drawdown_pct"], "exposure": risk_manager.exposure(acct), "emergency": risk_manager.emergency(acct)}


def backtest(market: str, symbol: str, tf: str = "1h", params: dict | None = None) -> dict:
    return backtesting.run(market, symbol, tf, params)


def opportunities(limit: int = 15, include_sim: bool = False) -> list[dict]:
    from app.services import ticker
    return opportunity_scanner.scan(get_terminal().store, ticker.get_ticker().ticks, limit)


def portfolio(keys: list[str] | None = None) -> dict:
    import numpy as np
    from app.ai import correlation
    t = get_terminal()
    pairs = [k.split(":", 1) for k in (keys or [])] or [[p["market"], p["symbol"]] for p in t.account_view()["open_positions"]] \
        or [[o["market"], o["symbol"]] for o in opportunities(8)]
    series = {}
    for m, s in pairs:
        try:
            f = feed.get_frame(m, s, "1d", 150)
            series[s] = (f.t, f.c)
        except Exception:
            continue
    if len(series) < 2:
        return {"ok": False, "error": "Yeterli ortak veri yok (en az 2 varlık)"}
    names, rets = correlation.aligned_returns(series)
    return portfolio_optimizer.optimize(names, rets)


def predictions() -> dict:
    t = get_terminal()
    prediction_tracker.resolve(t.store, t.price_of)
    st = prediction_tracker.stats(t.store)
    st["suggestions"] = self_learning.suggest(st.get("leaderboard", []), __import__("app.decision.decision_engine", fromlist=["x"]).BASE_WEIGHTS)
    return st
