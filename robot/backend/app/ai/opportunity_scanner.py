"""Fırsat tarayıcı: tüm piyasalardaki en son kararları tek bir sıralamada toplar (0-100 fırsat puanı + gerekçeler)."""
from __future__ import annotations

import time

from app.markets.registry import MARKETS


def score_one(s: dict, tick_px: float | None = None) -> dict | None:
    act, bias = s.get("action"), s.get("bias")
    plan = s.get("plan")
    if act not in ("BUY", "SELL") and not (act == "NO_TRADE" and bias in ("BUY", "SELL") and (s.get("confidence") or 0) >= 0.5):
        return None
    conf = s.get("confidence") or 0.0
    pts, why = conf * 60, [f"güven %{conf * 100:.0f}"]
    if act in ("BUY", "SELL"):
        pts += 12; why.append("kurallardan geçti")
    else:
        why.append("izlemede: risk kapısı engelledi")
    rr = (plan or {}).get("net_rr")
    if rr:
        pts += min(10, max(0, (rr - 1) * 6)); why.append(f"net ödül/risk {rr:.1f}")
    if s.get("audit") == "pass" or s.get("audit") == "clean":
        pts += 8; why.append("denetçi temiz")
    elif s.get("audit") == "caution":
        pts -= 4; why.append("denetçi dikkat")
    elif s.get("audit") == "block":
        pts -= 25
    if s.get("manipulation") in ("high", "medium"):
        pts -= 10; why.append("manipülasyon uyarısı")
    if s.get("market_open") is False:
        pts -= 12; why.append("seans kapalı")
    if s.get("simulated"):
        pts -= 30; why.append("SİMÜLASYON verisi")
    if plan and tick_px:
        z = 0.25 * (plan.get("atr") or 0)
        if abs(tick_px - plan["entry"]) <= z:
            pts += 8; why.append("fiyat giriş bölgesinde")
    return {"market": s["market"], "symbol": s["symbol"], "name": s.get("name"), "action": act, "bias": bias, "confidence": conf,
            "score": round(max(0.0, min(100.0, pts)), 1), "why": why, "plan": plan, "price": tick_px or s.get("price"), "simulated": s.get("simulated"),
            "created_ts": s.get("created_ts")}


def scan(store, ticks: dict | None = None, limit: int = 25) -> list[dict]:
    ticks, out = ticks or {}, []
    for mid, m in MARKETS.items():
        for ins in m.instruments:
            s = store.get("latest", f"{mid}:{ins.symbol}")
            if not s:
                continue
            t = ticks.get(f"{mid}:{ins.symbol}")
            r = score_one(s, t[0] if t and time.time() - t[2] < 15 else None)
            if r:
                out.append(r)
    out.sort(key=lambda r: -r["score"])
    return out[:limit]
