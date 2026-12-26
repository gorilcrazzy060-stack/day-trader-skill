"""AI 3 — Temel Analiz. Needs fundamentals data (manual / vendor import). Abstains when there is none — never guesses.
Thresholds are generic and sector-agnostic (a deliberate simplification: banks, utilities, tech differ a lot)."""
from __future__ import annotations

import time

from app.core.types import EngineSignal, abstain, clip


def _bands(x, cuts, vals):
    for cut, v in zip(cuts, vals):
        if x < cut:
            return v
    return vals[-1]


RULES = {
    "pe": ("F/K", lambda x: -0.8 if x <= 0 else _bands(x, (10, 18, 28, 40), (0.8, 0.3, -0.1, -0.5, -0.8))),
    "pb": ("PD/DD", lambda x: _bands(x, (1.2, 3, 8), (0.5, 0.1, -0.2, -0.5))),
    "ev_ebitda": ("FD/FAVÖK", lambda x: -0.6 if x <= 0 else _bands(x, (8, 14, 22), (0.5, 0.1, -0.2, -0.5))),
    "debt_equity": ("Borç/Özsermaye", lambda x: _bands(x, (0.5, 1.5, 3), (0.4, 0.0, -0.4, -0.7))),
    "roe": ("ROE %", lambda x: _bands(x, (0, 10, 20), (-0.7, -0.1, 0.3, 0.6))),
    "rev_growth": ("Gelir büyümesi %", lambda x: _bands(x, (0, 8, 20), (-0.5, 0.0, 0.3, 0.6))),
    "net_margin": ("Net marj %", lambda x: _bands(x, (0, 8, 20), (-0.6, -0.1, 0.2, 0.5))),
    "fcf_yield": ("Serbest nakit akışı verimi %", lambda x: _bands(x, (0, 3, 6), (-0.5, 0.0, 0.3, 0.6))),
}


def analyze(asset_class: str, data: dict | None, now: float | None = None) -> EngineSignal:
    if asset_class != "equity":
        return abstain("fundamental", "AI 3 · Temel Analiz", "Bu varlık sınıfı için bilanço bazlı temel analiz uygulanmaz", ["fundamentals"])
    if not data:
        return abstain("fundamental", "AI 3 · Temel Analiz",
                       "Temel veri girilmemiş (PUT /v1/terminal/fundamentals ile veya lisanslı sağlayıcıdan içe aktarın)", ["fundamentals"])
    scores, ev = [], []
    for k, (label, fn) in RULES.items():
        x = data.get(k)
        if x is None:
            continue
        s = fn(float(x))
        scores.append(s)
        ev.append(f"{label}: {float(x):.2f} → {s:+.1f}")
    if not scores:
        return abstain("fundamental", "AI 3 · Temel Analiz", "Temel veri alanları boş", ["fundamentals"])
    score = sum(scores) / len(scores)
    conf = 0.25 + 0.4 * len(scores) / len(RULES)
    age_days = ((now or time.time()) - float(data.get("as_of_ts", 0))) / 86400 if data.get("as_of_ts") else None
    if age_days is not None and age_days > 120:
        conf *= 0.6
        ev.append(f"Veri {age_days:.0f} günlük (bilanço dönemi eskimiş) → güven düşürüldü")
    ev.append(f"Kaynak: {data.get('source', 'bilinmiyor')}")
    lean = "ucuz/sağlam" if score > 0.2 else "pahalı/zayıf" if score < -0.2 else "makul"
    return EngineSignal("fundamental", "AI 3 · Temel Analiz", clip(score), min(0.8, conf),
                        f"Değerleme ve kalite {lean} ({score:+.2f}), {len(scores)}/{len(RULES)} metrik", ev, ["fundamentals"],
                        metrics={"metrics_used": len(scores), "age_days": age_days})
