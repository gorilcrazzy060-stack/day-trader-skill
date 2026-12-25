"""Boğa vs Ayı: aynı veriden iki taraf kendi tezini savunur. Motor skorlarının işaretine göre ayrışır; uydurma yok."""
from __future__ import annotations


def debate(rep: dict) -> dict:
    bull, bear = [], []
    for e in rep.get("engines", []):
        if e.get("abstain") or not e.get("directional", True) or e.get("score") is None:
            continue
        item = {"engine": e["engine"], "label": e["label"], "score": e["score"], "text": e.get("summary", "")}
        if e["score"] > 0.08:
            bull.append(item)
        elif e["score"] < -0.08:
            bear.append(item)
    bull.sort(key=lambda x: -x["score"]); bear.sort(key=lambda x: x["score"])
    devil = rep.get("devil") or {}
    sb = sum(x["score"] for x in bull); sr = -sum(x["score"] for x in bear)
    tot = sb + sr
    return {"bull": bull[:4], "bear": bear[:4], "bull_power": sb / tot if tot else 0.5,
            "devil_args": [a["text"] for a in (devil.get("arguments") or [])[:3]],
            "winner": "bull" if sb > sr * 1.15 else "bear" if sr > sb * 1.15 else "draw"}
