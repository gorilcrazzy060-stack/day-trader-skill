"""AI 1 — Haber. Only trust-weighted, time-decayed, VERIFIED news carries weight (rule 3).

Unverified headlines are shown but get ~zero influence; stale (>72h) headlines are ignored.
Sentiment itself is keyword based (news_intelligence.score_sentiment) — a known limitation of v0.3.
"""
from __future__ import annotations

import math
import time

from app.core.types import EngineSignal, Frame, abstain, clip

VERIF_FACTOR = {"corroborated": 1.0, "unverified": 0.08, "stale": 0.0}
HALF_LIFE_H = 12.0


def analyze(articles: list[dict], f: Frame | None, atr: float | None, now: float | None = None) -> EngineSignal:
    now = now or time.time()
    if not articles:
        return abstain("news", "AI 1 · Haber", "Bu varlık için son 72 saatte haber kaydı yok", ["news"])
    num = den = 0.0
    n_ver = n_unv = n_stale = 0
    earliest_ver = None
    ev = []
    for a in articles:
        age_h = max(0.0, (now - a["published_ts"]) / 3600)
        status = a.get("verification_status", "unverified")
        if age_h > 72:
            status = "stale"
        wv = VERIF_FACTOR.get(status, 0.0)
        w = a.get("trust", 0.25) * wv * math.exp(-math.log(2) * age_h / HALF_LIFE_H)
        num += w * a.get("sentiment_score", 0.0)
        den += w
        if status == "corroborated":
            n_ver += 1
            earliest_ver = a["published_ts"] if earliest_ver is None else min(earliest_ver, a["published_ts"])
        elif status == "unverified":
            n_unv += 1
        else:
            n_stale += 1
        if len(ev) < 5:
            tag = {"corroborated": "✔ doğrulandı", "unverified": "✖ doğrulanmadı", "stale": "eski"}.get(status, status)
            ev.append(f"[{tag}] {a.get('domain', '?')}: {a.get('title', '')[:90]} (ton {a.get('sentiment_score', 0):+.2f}, {age_h:.0f} sa önce)")
    if den <= 1e-9:
        return EngineSignal("news", "AI 1 · Haber", 0.0, 0.1,
                            f"{n_unv} haber var ancak hiçbiri bağımsız kaynakla doğrulanmadı — karara etkisi yok",
                            ev + ["Kural 3: doğrulanmamış habere dayanarak işlem yapılmaz."], ["news"],
                            metrics={"verified": n_ver, "unverified": n_unv, "stale": n_stale, "dominant_unverified": n_unv > 0})
    score = num / den
    priced_in = False
    if f is not None and atr and earliest_ver and len(f) > 10:
        mask = f.t >= earliest_ver
        if mask.any():
            first = int(mask.argmax())
            move = (f.c[-1] - f.o[first]) / atr
            if abs(move) > 3 and move * score > 0:
                score *= 0.5
                priced_in = True
                ev.append(f"Fiyat haberden bu yana {move:+.1f} ATR hareket etti: haber büyük ölçüde fiyatlanmış olabilir (etki %50 azaltıldı)")
    conf = min(0.85, 0.2 + 0.2 * min(n_ver, 3) + 0.2 * min(1.0, den / 0.5))
    lean = "olumlu" if score > 0.15 else "olumsuz" if score < -0.15 else "nötr"
    return EngineSignal("news", "AI 1 · Haber", clip(score), conf, f"Doğrulanmış haber akışı {lean} ({score:+.2f}); {n_ver} doğrulanmış, {n_unv} doğrulanmamış",
                        ev, ["news"], metrics={"verified": n_ver, "unverified": n_unv, "stale": n_stale, "priced_in": priced_in,
                                               "dominant_unverified": False})
