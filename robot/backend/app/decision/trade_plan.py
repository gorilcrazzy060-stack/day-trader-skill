"""Trade plan: ATR stop, structure-aware target, net (after-cost) reward:risk."""
from __future__ import annotations

from app.risk import costs as costmod


def build(bias: str, entry: float, atr: float, regime_id: str, sr: dict, cost_params: dict, spread_bps: float,
          participation: float = 0.0, target_r: float = 2.5) -> dict | None:
    if bias not in ("BUY", "SELL") or not atr or atr <= 0:
        return None
    k = 2.5 if regime_id in ("high_vol", "crisis") else 2.0
    long = bias == "BUY"
    dist = k * atr
    stop = entry - dist if long else entry + dist
    target = entry + target_r * dist if long else entry - target_r * dist
    note = ""
    sup, res = (sr or {}).get("support"), (sr or {}).get("resistance")
    if long and res and res["price"] < target and res["price"] > entry:
        target = res["price"] - 0.1 * atr
        note = f"Hedef, yakın direnç ({res['price']:.4g}) altına çekildi"
    if (not long) and sup and sup["price"] > target and sup["price"] < entry:
        target = sup["price"] + 0.1 * atr
        note = f"Hedef, yakın destek ({sup['price']:.4g}) üstüne çekildi"
    c = costmod.estimate(cost_params["commission_bps"], cost_params["base_slippage_bps"], spread_bps, atr / entry, participation)
    cost_dist = c["round_trip_bps"] / 1e4 * entry
    risk_d = abs(entry - stop)
    reward_d = abs(target - entry)
    gross_rr = reward_d / risk_d if risk_d else 0.0
    net_rr = (reward_d - cost_dist) / (risk_d + cost_dist) if (risk_d + cost_dist) else 0.0
    return {"side": "long" if long else "short", "entry": entry, "stop": stop, "target": target, "atr": atr,
            "stop_atr_mult": k, "gross_rr": gross_rr, "net_rr": net_rr, "costs": c, "note": note,
            "risk_per_unit": risk_d}
