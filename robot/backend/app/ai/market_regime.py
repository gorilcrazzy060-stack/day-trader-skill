"""Piyasa rejimi: tek ürünün rejimi (analiz raporundan) + tüm taranan ürünlerin rejim dağılımı (genişlik)."""
from __future__ import annotations

from collections import Counter

from app.markets.registry import MARKETS


def breadth(store) -> dict:
    by_market, total = {}, Counter()
    for mid, m in MARKETS.items():
        c = Counter()
        for ins in m.instruments:
            s = store.get("latest", f"{mid}:{ins.symbol}")
            if s and s.get("regime"):
                c[s["regime"]] += 1
        if c:
            by_market[mid] = {"dominant": c.most_common(1)[0][0], "counts": dict(c), "n": sum(c.values())}
            total.update(c)
    return {"overall": total.most_common(1)[0][0] if total else None, "counts": dict(total), "by_market": by_market}
