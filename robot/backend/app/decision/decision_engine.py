"""Central Decision Engine: regime-aware, confidence-weighted fusion of the directional engines."""
from __future__ import annotations

from app.core.types import EngineSignal, clip

BASE_WEIGHTS = {"chart": 0.24, "news": 0.14, "fundamental": 0.12, "macro": 0.14, "flow": 0.12, "sentiment": 0.08, "analyst": 0.10}
REGIME_MULT = {
    "trend_up": {"chart": 1.25, "flow": 1.15, "sentiment": 0.9},
    "trend_down": {"chart": 1.25, "flow": 1.15, "sentiment": 0.9},
    "range": {"chart": 0.8, "fundamental": 1.1},
    "high_vol": {"macro": 1.2, "news": 1.2, "chart": 0.8},
    "crisis": {"macro": 1.4, "news": 1.3, "chart": 0.7, "sentiment": 0.7},
}
BIAS_THRESHOLD = 0.18


def fuse(signals: list[EngineSignal], regime_id: str) -> dict:
    mult = REGIME_MULT.get(regime_id, {})
    rows = []
    for s in signals:
        if not s.directional or s.abstain or s.score is None or s.engine not in BASE_WEIGHTS:
            continue
        w = BASE_WEIGHTS[s.engine] * mult.get(s.engine, 1.0)
        rows.append({"engine": s.engine, "label": s.label, "score": s.score, "confidence": s.confidence, "weight": w,
                     "wc": w * s.confidence})
    total_base = sum(BASE_WEIGHTS.values())
    if not rows:
        return {"raw": 0.0, "bias": "HOLD", "confidence": 0.0, "agreement": 0.0, "coverage": 0.0, "contributions": [],
                "active": 0}
    den = sum(r["wc"] for r in rows) or 1e-9
    raw = sum(r["wc"] * r["score"] for r in rows) / den
    sign = 1 if raw > 0 else -1 if raw < 0 else 0
    agreement = sum(r["wc"] for r in rows if r["score"] * sign > 0) / den if sign else 0.0
    coverage = sum(BASE_WEIGHTS[r["engine"]] for r in rows) / total_base
    strength = min(1.0, abs(raw) / 0.5)
    mean_conf = sum(r["wc"] for r in rows) / (sum(r["weight"] for r in rows) or 1e-9)
    conf = (0.1 + 0.9 * (0.40 * strength + 0.35 * agreement + 0.25 * coverage)) * (0.6 + 0.4 * mean_conf)
    bias = "BUY" if raw >= BIAS_THRESHOLD else "SELL" if raw <= -BIAS_THRESHOLD else "HOLD"
    for r in rows:
        r["contribution"] = r["wc"] * r["score"] / den
    rows.sort(key=lambda r: -abs(r["contribution"]))
    return {"raw": clip(raw), "bias": bias, "confidence": float(min(0.97, conf)), "agreement": float(agreement),
            "coverage": float(coverage), "contributions": rows, "active": len(rows)}


def independent_clusters(signals: list[EngineSignal], bias: str) -> tuple[int, list[str]]:
    """How many independent DATA lineages support the bias? (7 engines on the same OHLCV = 1 piece of evidence.)"""
    if bias == "HOLD":
        return 0, []
    sign = 1 if bias == "BUY" else -1
    lineages = set()
    for s in signals:
        if s.directional and not s.abstain and s.score is not None and s.score * sign > 0.1 and s.lineage:
            lineages.add(s.lineage[0])
    return len(lineages), sorted(lineages)
