"""Herkese açık "Robot ne dedi, ne oldu?" listesi: robotların son saatlerde KAPANMIŞ sanal işlemleri (kâr da zarar da).
Açık ya da bekleyen işlem, miktar, bakiye, para tutarı, kullanıcının kendi işlemi ve simüle veriyle açılan işlem burada hiç yer almaz."""
from __future__ import annotations

import time

NOTE = "Sanal hesap. Bilgi amaçlıdır."
HOURS, MAX_ROWS = 24, 50


def _row(p: dict, long: bool, opened: float, closed: float) -> dict | None:
    cost = p["entry"] * p["qty"]
    if cost <= 0:
        return None
    pct = p["pnl"] / cost * 100                              # masraflar düşülmüş net sonuç
    return {"market": p["market"], "symbol": p["symbol"], "name": p.get("name") or p["symbol"], "side": "AL" if long else "SAT",
            "entry": p["entry"], "target": p["target"], "stop": p["stop"], "exit": p["exit"], "result_pct": round(pct, 2), "win": p["pnl"] > 0,
            "opened_ts": round(opened), "closed_ts": round(closed)}


def _by_robot(p: dict) -> bool:
    """Yalnız robotun kendi açtığı işlem; elle açılan ya da kullanıcının onayladığı işlem değil."""
    return bool(p.get("robot") or p.get("auto") is True)


def view(store, agent_closed: list[dict], now: float | None = None) -> dict:
    from app.execution import paper_trading
    from app.services import candle_desk
    now = now or time.time()
    since, rows = now - HOURS * 3600, []
    for p in paper_trading.positions(store, "closed"):
        if _by_robot(p) and p.get("data_source") != "simulated" and since <= p["closed_ts"] <= now:
            rows.append(_row(p, p["side"] == "long", p["opened_ts"], p["closed_ts"]))
    for p in candle_desk.rows(store):
        if p["status"] == "closed" and p.get("sim") is False and since <= p["ended"] <= now:
            rows.append(_row(p, p["side"] > 0, p["opened"], p["ended"]))
    for p in agent_closed:
        if p.get("sim") is False and since <= p["closed"] <= now:
            rows.append(_row(p, p["side"] > 0, p["opened"], p["closed"]))
    rows = sorted((r for r in rows if r), key=lambda r: -r["closed_ts"])
    wins = sum(r["win"] for r in rows)
    return {"note": NOTE, "hours": HOURS, "now": round(now), "total": len(rows), "wins": wins, "losses": len(rows) - wins, "rows": rows[:MAX_ROWS]}
