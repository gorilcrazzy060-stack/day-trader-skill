"""Event-driven backtest of the live chart engine (same scoring function), WITHOUT look-ahead (rule 9):
signals use data up to the close of bar i; orders fill at the OPEN of bar i+1; stops/targets are checked intrabar
(same-bar double touch => stop). Costs: commission + half-spread + slippage on every fill (rule 5).

Scope note: only the technical engine can be backtested — historical news / analyst / fundamental snapshots
are not stored point-in-time, so using them would leak the future."""
from __future__ import annotations

import numpy as np

from app.analysis import indicators as I
from app.analysis.technical_analysis import components_at, score_components
from app.backtesting import performance_metrics as pm
from app.core.types import Frame
from app.intelligence.liquidity_intelligence import SPREAD_FLOOR_BPS
from app.markets.registry import MarketDef
from app.risk import costs as costmod

DEFAULTS = {"entry_th": 0.30, "stop_atr": 2.0, "target_r": 2.5, "risk_pct": 0.5, "max_pos_pct": 100.0, "initial": 100000.0, "warmup": 210}


def score_series(f: Frame, ind: dict | None = None) -> tuple[np.ndarray, dict]:
    ind = ind or I.compute_all(f)
    sc = np.full(len(f), np.nan)
    for i in range(210, len(f)):
        comp = components_at(ind, f.c, i)
        if comp:
            sc[i] = score_components(comp, ind["adx"][i])[0]
    return sc, ind


def run(f: Frame, mdef: MarketDef, params: dict | None = None, start: int | None = None,
        pre: tuple[np.ndarray, dict] | None = None) -> dict:
    p = {**DEFAULTS, **(params or {})}
    n = len(f)
    sc, ind = pre if pre is not None else score_series(f)
    sc, atr = sc[:n], ind["atr"][:n]
    start = max(int(start if start is not None else p["warmup"]), p["warmup"]) + 1
    equity = float(p["initial"])
    eq_curve, eq_t = [], []
    trades: list[dict] = []
    pos = None
    spread = SPREAD_FLOOR_BPS.get(mdef.asset_class, 3.0)
    allow_short = mdef.shortable

    def side_bps(i):
        a = atr[i - 1] / f.c[i - 1] if atr[i - 1] == atr[i - 1] else 0.005
        c = costmod.estimate(mdef.commission_bps, mdef.base_slippage_bps, spread, a, 0.0)
        return c["commission_bps"], c["half_spread_bps"] + c["slippage_bps"]

    def close(i, price, reason, comm, slip):
        nonlocal equity, pos
        long = pos["side"] == 1
        fill = price * (1 - slip / 1e4) if long else price * (1 + slip / 1e4)
        gross = (fill - pos["entry"]) * pos["qty"] * pos["side"]
        fee = fill * pos["qty"] * comm / 1e4
        net = gross - fee - pos["fee_open"]
        equity += gross - fee
        risk = pos["risk_amount"]
        trades.append({"entry_ts": float(f.t[pos["i"]]), "exit_ts": float(f.t[i]), "side": "long" if long else "short", "entry": pos["entry"],
                       "exit": fill, "qty": pos["qty"], "pnl": net, "fees": fee + pos["fee_open"], "reason": reason,
                       "r_multiple": net / risk if risk > 0 else None, "bars": i - pos["i"] + 1,
                       "equity_before": pos["equity_before"]})
        pos = None

    for j in range(start, n):
        s_prev = sc[j - 1]
        comm, slip = side_bps(j)
        # 1) signal exit (decided at close j-1, executed at open j)
        if pos is not None and s_prev == s_prev and ((pos["side"] == 1 and s_prev < 0) or (pos["side"] == -1 and s_prev > 0)):
            close(j, f.o[j], "sinyal tersine döndü", comm, slip)
        # 2) entry
        if pos is None and s_prev == s_prev and abs(s_prev) >= p["entry_th"] and atr[j - 1] == atr[j - 1] and atr[j - 1] > 0:
            side = 1 if s_prev > 0 else -1
            if side == 1 or allow_short:
                fill = f.o[j] * (1 + slip / 1e4) if side == 1 else f.o[j] * (1 - slip / 1e4)
                dist = p["stop_atr"] * atr[j - 1]
                qty = min(equity * p["risk_pct"] / 100 / dist, equity * p["max_pos_pct"] / 100 / fill)
                if qty > 0:
                    fee = fill * qty * comm / 1e4
                    equity -= fee
                    pos = {"i": j, "side": side, "entry": fill, "qty": qty, "stop": fill - side * dist, "target": fill + side * p["target_r"] * dist,
                           "fee_open": fee, "risk_amount": qty * dist, "equity_before": equity + fee}
        # 3) intrabar stop / target
        if pos is not None:
            hi, lo = f.h[j], f.l[j]
            if pos["side"] == 1:
                if lo <= pos["stop"]:
                    close(j, pos["stop"], "stop-loss", comm, slip)
                elif hi >= pos["target"]:
                    close(j, pos["target"], "hedef", comm, slip)
            else:
                if hi >= pos["stop"]:
                    close(j, pos["stop"], "stop-loss", comm, slip)
                elif lo <= pos["target"]:
                    close(j, pos["target"], "hedef", comm, slip)
        mtm = equity + ((f.c[j] - pos["entry"]) * pos["qty"] * pos["side"] if pos is not None else 0.0)
        eq_curve.append(mtm)
        eq_t.append(f.t[j])
    if pos is not None:
        comm, slip = side_bps(n - 1)
        close(n - 1, f.c[n - 1], "test sonu", comm, slip)
        eq_curve[-1] = equity
    eqa, ta = np.array(eq_curve), np.array(eq_t)
    bh = float(f.c[n - 1] / f.c[start - 1] - 1) * 100 if n > start else None
    m = pm.compute(eqa, ta, trades, p["initial"], bh)
    step = max(1, len(eqa) // 300)
    return {"params": p, "metrics": m, "trades_list": trades, "equity": [[float(x), float(y)] for x, y in zip(ta[::step], eqa[::step])],
            "start_index": start, "bars_tested": int(n - start)}
