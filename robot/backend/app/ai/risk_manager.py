"""AI Risk Manager: pozisyon büyüklüğü, korelasyon/yön yığılması, günlük zarar freni, dinamik (ATR izleyen) stop."""
from __future__ import annotations

import numpy as np

from app.core import runtime


def size(equity: float, entry: float, stop: float, risk_pct: float | None = None, max_pos_pct: float = 20.0) -> dict:
    rp = risk_pct if risk_pct is not None else runtime.CFG.risk_per_trade_pct
    dist = abs(entry - stop)
    if entry <= 0 or dist <= 0:
        return {"ok": False, "error": "Geçersiz giriş/stop"}
    risk_amt = equity * rp / 100
    qty = risk_amt / dist
    notional = qty * entry
    cap = equity * max_pos_pct / 100
    capped = notional > cap
    if capped:
        qty, notional = cap / entry, cap
    return {"ok": True, "qty": qty, "notional": notional, "risk_amount": qty * dist, "risk_pct": rp, "capped_by_max_position": capped, "stop_distance_pct": dist / entry * 100}


def exposure(account: dict) -> dict:
    pos = account.get("open_positions", [])
    gross = sum(abs(p.get("notional", p.get("qty", 0) * p.get("last", p.get("entry", 0)))) for p in pos) or 0.0
    groups: dict = {}
    for p in pos:
        k = (p.get("asset_class") or p.get("market"), p.get("side"))
        groups[k] = groups.get(k, 0.0) + abs(p.get("notional", p.get("qty", 0) * p.get("entry", 0)))
    warn = [f"{k[0]} içinde aynı yönde ({k[1]}) yoğunlaşma: portföyün %{v / gross * 100:.0f}'i" for k, v in groups.items() if gross and v / gross > 0.5 and len(pos) > 1]
    return {"open": len(pos), "limit": runtime.CFG.max_open_positions, "gross": gross, "warnings": warn}


def emergency(account: dict) -> dict:
    lim = runtime.CFG.max_daily_loss_pct
    day = account.get("day_pnl_pct", 0.0)
    return {"halt": day <= -lim, "day_pnl_pct": day, "limit_pct": lim, "text": "GÜNLÜK ZARAR SINIRI AŞILDI — yeni işlem durduruldu" if day <= -lim else "Günlük zarar sınırı içinde"}


def dynamic_stop(f, side: str, atr_mult: float = 3.0, lookback: int = 22) -> dict:
    h, l, c = f.h, f.l, f.c
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    atr = float(tr[-14:].mean())
    stop = float(h[-lookback:].max() - atr_mult * atr) if side == "long" else float(l[-lookback:].min() + atr_mult * atr)
    return {"stop": stop, "atr": atr, "method": f"Chandelier: {lookback} mum {'tepe' if side == 'long' else 'dip'} ∓ {atr_mult}×ATR", "note": "Stop yalnızca lehine hareket eder; asla geri gevşetilmez."}
