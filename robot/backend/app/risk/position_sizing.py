"""Fixed-fractional position sizing with volatility (ATR) stop, capped by position-% and liquidity (rule 6)."""
from __future__ import annotations

import math


def size(equity: float, risk_pct: float, entry: float, stop: float, max_position_pct: float,
         liquidity_max_notional: float, fractional: bool) -> dict:
    dist = abs(entry - stop)
    if equity <= 0 or entry <= 0 or dist <= 0:
        return {"qty": 0.0, "notional": 0.0, "risk_amount": 0.0, "binding": "invalid_inputs"}
    risk_amount = equity * risk_pct / 100.0
    qty_risk = risk_amount / dist
    qty_pos = equity * max_position_pct / 100.0 / entry
    qty_liq = liquidity_max_notional / entry
    qty = min(qty_risk, qty_pos, qty_liq)
    binding = "risk" if qty == qty_risk else "max_position" if qty == qty_pos else "liquidity"
    if not fractional:
        qty = math.floor(qty)
    else:
        qty = math.floor(qty * 1e6) / 1e6
    return {"qty": float(qty), "notional": float(qty * entry), "risk_amount": float(qty * dist),
            "risk_pct_of_equity": float(qty * dist / equity * 100), "binding": binding}
