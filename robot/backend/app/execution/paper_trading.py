"""Paper trading (simulated execution with costs). NO real orders exist in this code base (rule 10).

Account simplification (v0.3): single account currency; positions in other currencies are not FX-converted.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from app.core import runtime
from app.markets.registry import get_market
from app.storage.docstore import DocStore


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def get_account(store: DocStore) -> dict:
    with store.lock:
        acc = store.get("paper", "account")
        if acc is None:
            eq = runtime.CFG.paper_initial_equity
            acc = {"initial": eq, "realized_pnl": 0.0, "fees_paid": 0.0, "peak_equity": eq, "day_key": _today(),
                   "day_start_equity": eq, "created_ts": time.time()}
            store.put("paper", "account", acc)
        return acc


def reset_account(store: DocStore) -> None:
    with store.lock:
        for p in store.list("position"):
            store.delete("position", str(p["id"]))
        store.delete("paper", "account")
        get_account(store)


def positions(store: DocStore, status: str | None = None) -> list[dict]:
    rows = store.list("position")
    return [p for p in rows if status is None or p["status"] == status]


def _unreal(p: dict, price: float) -> float:
    return (price - p["entry"]) * p["qty"] * (1 if p["side"] == "long" else -1)


def view(store: DocStore, price_fn) -> dict:
    """Account snapshot with mark-to-market. price_fn(market, symbol) -> float | None."""
    with store.lock:
        acc = get_account(store)
        open_pos = positions(store, "open")
        unreal, exposure, rows = 0.0, {}, []
        for p in open_pos:
            px = price_fn(p["market"], p["symbol"]) or p.get("mark") or p["entry"]
            p["mark"] = px
            u = _unreal(p, px)
            unreal += u
            exposure[p["market"]] = exposure.get(p["market"], 0.0) + abs(px * p["qty"])
            rows.append({**p, "unrealized": u, "unrealized_pct": u / (p["entry"] * p["qty"]) * 100 if p["entry"] * p["qty"] else 0.0})
        equity = acc["initial"] + acc["realized_pnl"] + unreal
        if acc["day_key"] != _today():
            acc["day_key"], acc["day_start_equity"] = _today(), equity
        acc["peak_equity"] = max(acc["peak_equity"], equity)
        store.put("paper", "account", acc)
        closed = positions(store, "closed")
        wins = [p for p in closed if p["pnl"] > 0]
        return {"initial": acc["initial"], "equity": equity, "realized_pnl": acc["realized_pnl"], "unrealized_pnl": unreal,
                "fees_paid": acc["fees_paid"], "day_pnl": equity - acc["day_start_equity"],
                "day_pnl_pct": (equity / acc["day_start_equity"] - 1) * 100 if acc["day_start_equity"] else 0.0,
                "total_return_pct": (equity / acc["initial"] - 1) * 100,
                "drawdown_pct": (acc["peak_equity"] - equity) / acc["peak_equity"] * 100 if acc["peak_equity"] else 0.0,
                "peak_equity": acc["peak_equity"], "open_count": len(open_pos), "open_positions": rows,
                "exposure_by_market": exposure, "gross_exposure": sum(exposure.values()),
                "closed_count": len(closed), "win_rate": (len(wins) / len(closed) * 100) if closed else None}


def _fill(price: float, side_buy: bool, bps: float) -> float:
    return price * (1 + bps / 1e4) if side_buy else price * (1 - bps / 1e4)


def open_position(store: DocStore, decision: dict) -> dict:
    plan, sizing = decision.get("plan"), decision.get("sizing")
    if not plan or not sizing or sizing["qty"] <= 0:
        raise ValueError("Karar bir işlem planı/pozisyon büyüklüğü içermiyor")
    mdef = get_market(decision["market"])
    c = plan["costs"]
    long = plan["side"] == "long"
    fill = _fill(plan["entry"], long, c["half_spread_bps"] + c["slippage_bps"])
    qty = sizing["qty"]
    fee = fill * qty * c["commission_bps"] / 1e4
    with store.lock:
        acc = get_account(store)
        acc["realized_pnl"] -= fee
        acc["fees_paid"] += fee
        store.put("paper", "account", acc)
        pid = store.next_id("position")
        pos = {"id": pid, "market": decision["market"], "symbol": decision["symbol"], "name": decision.get("name", ""),
               "currency": mdef.currency, "side": plan["side"], "qty": qty, "entry": fill, "stop": plan["stop"],
               "target": plan["target"], "opened_ts": time.time(), "decision_id": decision.get("id"), "status": "open",
               "fees": fee, "mark": fill, "commission_bps": c["commission_bps"], "exit_bps": c["half_spread_bps"] + c["slippage_bps"],
               "confidence": decision.get("confidence"), "data_source": decision["data"]["source"]}
        store.put("position", str(pid), pos)
        _tell("open", pid, pos["opened_ts"])
        return pos


def _tell(what: str, pid: int, ts: float) -> None:
    from app.services import events
    events.publish("fill", {"what": what, "id": pid, "ts": ts})


def close_position(store: DocStore, pid: int, price: float, reason: str) -> dict:
    with store.lock:
        pos = store.get("position", str(pid))
        if not pos or pos["status"] != "open":
            raise ValueError("Açık pozisyon bulunamadı")
        long = pos["side"] == "long"
        fill = _fill(price, not long, pos["exit_bps"])
        pnl_gross = (fill - pos["entry"]) * pos["qty"] * (1 if long else -1)
        fee = fill * pos["qty"] * pos["commission_bps"] / 1e4
        pos.update({"status": "closed", "exit": fill, "closed_ts": time.time(), "pnl": pnl_gross - fee - pos["fees"],
                    "pnl_gross": pnl_gross, "fees": pos["fees"] + fee, "reason": reason})
        acc = get_account(store)
        acc["realized_pnl"] += pnl_gross - fee
        acc["fees_paid"] += fee
        store.put("paper", "account", acc)
        store.put("position", str(pid), pos)
        _tell("close", pid, pos["closed_ts"])
        return pos


def check_exits(store: DocStore, frame_fn) -> list[dict]:
    """Close positions whose stop/target was touched by candles after the open. Same-candle double touch => stop (conservative).
    The candle in which the position was opened also holds prices from BEFORE the open, so only its close counts;
    otherwise a trade is stopped out by a move it never lived through.
    frame_fn(market, symbol) -> Frame | None"""
    closed = []
    for p in positions(store, "open"):
        f = frame_fn(p["market"], p["symbol"])
        if f is None or len(f) == 0:
            continue
        mask = f.t + f.tf_sec > p["opened_ts"]
        idx = [i for i in range(len(f)) if mask[i] and f.t[i] >= p["opened_ts"] - f.tf_sec]
        for i in idx:
            hi, lo = (f.h[i], f.l[i]) if f.t[i] >= p["opened_ts"] else (f.c[i], f.c[i])
            long = p["side"] == "long"
            stop_hit = lo <= p["stop"] if long else hi >= p["stop"]
            tgt_hit = hi >= p["target"] if long else lo <= p["target"]
            if stop_hit:
                closed.append(close_position(store, p["id"], p["stop"], "stop-loss"))
                break
            if tgt_hit:
                closed.append(close_position(store, p["id"], p["target"], "hedef"))
                break
    return closed
