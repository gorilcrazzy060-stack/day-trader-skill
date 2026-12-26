"""Çoklu ajan kurulu: motorlar + boğa/ayı + risk + denetçi ayrı birer ajan olarak oy verir; ortak karar ve muhalefet gösterilir.
Karar kuralı değişmez (füzyon + risk kapısı); bu katman kararın NEDENİNİ ve KİM karşı çıktığını açıklar (Explainable AI)."""
from __future__ import annotations

from app.ai.bull_bear_ai import debate


def council(rep: dict) -> dict:
    agents = []
    for e in rep.get("engines", []):
        if e.get("abstain") or e.get("score") is None:
            agents.append({"name": e["label"], "vote": "ABSTAIN", "strength": 0.0, "note": "veri yok / çekimser"})
            continue
        v = "BUY" if e["score"] > 0.08 else "SELL" if e["score"] < -0.08 else "HOLD"
        if not e.get("directional", True):
            v = "VETO" if e["score"] < -0.3 else "OK"
        agents.append({"name": e["label"], "vote": v, "strength": abs(e["score"]), "note": (e.get("summary") or "")[:110]})
    gate, audit, plan = rep.get("gate") or {}, rep.get("audit") or {}, rep.get("plan")
    agents.append({"name": "Risk Yöneticisi", "vote": "OK" if gate.get("passed") else "VETO", "strength": 1.0,
                   "note": "Risk kapısı geçti" if gate.get("passed") else "; ".join((gate.get("blockers") or [])[:2])[:110]})
    agents.append({"name": "Bağımsız Denetçi", "vote": {"block": "VETO", "caution": "CAUTION"}.get(audit.get("verdict"), "OK"), "strength": 1.0,
                   "note": f"{audit.get('independent_clusters', '?')} bağımsız kanıt"})
    try:
        from app.integrations import context_hub
        ctx = context_hub.cached()
        rg = (ctx or {}).get("regime") or {"regime": "unknown", "reasons": []}
        agents.append({"name": "Küresel Bağlam (makro)", "vote": {"risk_off": "CAUTION", "caution": "CAUTION", "risk_on": "OK"}.get(rg["regime"], "ABSTAIN"), "strength": 1.0,
                       "note": ", ".join(rg["reasons"])[:110] or "makro veri yok (FRED anahtarı ayarlı değil)"})
    except Exception:
        pass
    dirs = [a for a in agents if a["vote"] in ("BUY", "SELL", "HOLD")]
    buy = sum(a["strength"] for a in dirs if a["vote"] == "BUY"); sell = sum(a["strength"] for a in dirs if a["vote"] == "SELL")
    n_buy = sum(a["vote"] == "BUY" for a in dirs); n_sell = sum(a["vote"] == "SELL" for a in dirs)
    bias = rep.get("bias", "HOLD")
    dissent = [a["name"] for a in agents if (bias == "BUY" and a["vote"] == "SELL") or (bias == "SELL" and a["vote"] == "BUY") or a["vote"] == "VETO"]
    return {"agents": agents, "buy_votes": n_buy, "sell_votes": n_sell, "buy_power": buy, "sell_power": sell, "dissent": dissent,
            "decision": rep.get("action_label"), "debate": debate(rep),
            "summary": (f"Kurul: {n_buy} alış, {n_sell} satış oyu. Karar: {rep.get('action_label')}. " + (f"Muhalif/veto: {', '.join(dissent)}." if dissent else "Muhalefet yok."))}
