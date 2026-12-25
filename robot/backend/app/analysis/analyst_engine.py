"""Analyst Intelligence / Reputation Engine: weights open analyst targets by each analyst's resolved track record.
Analysts with few resolved forecasts get a small fixed weight (they are not treated as reliable)."""
from __future__ import annotations

import math
import time

from app.core.types import EngineSignal, abstain, clip


def reputation(n_resolved: int, n_correct: int) -> tuple[float, float]:
    """(shrunk accuracy, trust weight). Beta(2.5, 2.5) prior; weight grows only with sample size and edge over 50%."""
    rep = (n_correct + 2.5) / (n_resolved + 5.0)
    w = 0.15 + 0.85 * min(1.0, n_resolved / 20) * max(0.0, (rep - 0.5) * 2)
    return rep, w


def analyze(forecasts: list[dict], stats: dict, price: float, now: float | None = None) -> EngineSignal:
    now = now or time.time()
    live = [x for x in forecasts if x.get("status") == "pending"
            and now - x["published_ts"] < x["horizon_days"] * 86400 and now - x["published_ts"] < 90 * 86400]
    if not live:
        return abstain("analyst", "AI · Analist", "Bu varlık için güncel analist hedefi yok", ["analysts"])
    num = den = 0.0
    ev = []
    for x in live:
        st = stats.get(x["analyst_id"], {"n": 0, "correct": 0, "name": f"Analist #{x['analyst_id']}"})
        rep, w = reputation(st["n"], st["correct"])
        tp = x.get("target_price") or price * (1.0 + x["target_rel"])
        upside = tp / price - 1.0
        s = math.tanh(upside / 0.10)
        num += w * s
        den += w
        ev.append(f"{st['name']}: hedef {tp:.2f} ({upside * 100:+.1f}% güncel fiyata göre), geçmiş doğruluk %{rep * 100:.0f} "
                  f"({st['n']} sonuçlanmış tahmin) → ağırlık {w:.2f}")
    score = num / den
    conf = min(0.75, 0.15 + 0.6 * den / (den + 1.5))
    lean = "yukarı" if score > 0.15 else "aşağı" if score < -0.15 else "nötr"
    return EngineSignal("analyst", "AI · Analist", clip(score), conf,
                        f"{len(live)} güncel analist hedefi: itibar ağırlıklı yön {lean} ({score:+.2f})", ev, ["analysts"],
                        metrics={"n_forecasts": len(live), "total_weight": den})
