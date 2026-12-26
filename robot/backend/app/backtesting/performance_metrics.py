from __future__ import annotations

import math

import numpy as np


def bars_per_year(t: np.ndarray) -> float:
    if len(t) < 3:
        return 252.0
    years = (t[-1] - t[0]) / (365.25 * 86400)
    return len(t) / years if years > 0 else 252.0


def max_drawdown(equity: np.ndarray) -> float:
    if len(equity) == 0:
        return 0.0
    peak = np.maximum.accumulate(equity)
    return float(((peak - equity) / peak).max() * 100)


def compute(equity: np.ndarray, t: np.ndarray, trades: list[dict], initial: float, buy_hold_pct: float | None = None) -> dict:
    n = len(equity)
    if n < 3:
        return {"trades": len(trades), "note": "Yetersiz veri"}
    rets = np.diff(equity) / equity[:-1]
    bpy = bars_per_year(t)
    total = equity[-1] / initial - 1
    years = (t[-1] - t[0]) / (365.25 * 86400) if n > 1 else 0
    cagr = (equity[-1] / initial) ** (1 / years) - 1 if years > 0.05 and equity[-1] > 0 else None
    sd = rets.std()
    sharpe = float(rets.mean() / sd * math.sqrt(bpy)) if sd > 0 else 0.0
    dn = rets[rets < 0]
    sortino = float(rets.mean() / dn.std() * math.sqrt(bpy)) if len(dn) > 1 and dn.std() > 0 else None
    pnl = np.array([x["pnl"] for x in trades]) if trades else np.array([])
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]
    pf = float(wins.sum() / -losses.sum()) if len(losses) and losses.sum() < 0 else (None if not len(wins) else float("inf"))
    rs = [x["r_multiple"] for x in trades if x.get("r_multiple") is not None]
    in_mkt = sum(x["bars"] for x in trades) / n if trades else 0.0
    return {"total_return_pct": total * 100, "cagr_pct": None if cagr is None else cagr * 100, "sharpe": sharpe, "sortino": sortino,
            "max_drawdown_pct": max_drawdown(equity), "trades": len(trades), "win_rate_pct": float(len(wins) / len(pnl) * 100) if len(pnl) else None,
            "profit_factor": None if pf is None else (999.0 if pf == float("inf") else float(pf)),
            "expectancy_r": float(np.mean(rs)) if rs else None, "avg_win": float(wins.mean()) if len(wins) else None,
            "avg_loss": float(losses.mean()) if len(losses) else None, "exposure_pct": in_mkt * 100,
            "fees_paid": float(sum(x.get("fees", 0) for x in trades)), "buy_hold_return_pct": buy_hold_pct}
