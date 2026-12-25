"""Transaction cost model (rule 5): commission + half-spread + slippage, per side and round trip (basis points)."""
from __future__ import annotations


def estimate(commission_bps: float, base_slippage_bps: float, spread_bps: float, atr_pct: float,
             participation: float = 0.0) -> dict:
    vol_mult = 0.6 + 0.4 * min(3.0, atr_pct / 0.005 if atr_pct else 1.0)
    slippage = base_slippage_bps * vol_mult + 25.0 * min(1.0, participation)
    half_spread = spread_bps / 2.0
    per_side = commission_bps + half_spread + slippage
    return {"commission_bps": commission_bps, "half_spread_bps": half_spread, "slippage_bps": slippage,
            "per_side_bps": per_side, "round_trip_bps": 2 * per_side}
