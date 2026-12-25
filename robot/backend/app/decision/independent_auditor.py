"""AI 7 — Bağımsız Denetçi. Does not produce a market view; audits data quality, conflicts, independence and rule compliance."""
from __future__ import annotations

from app.core.types import EngineSignal
from app.decision.decision_engine import independent_clusters


def audit(signals: list[EngineSignal], fusion: dict, data: dict, integrity: list[dict], manip: dict,
          cross: list[dict], demo_lineages: list[str]) -> dict:
    findings: list[dict] = []

    def add(level, code, text):
        findings.append({"level": level, "code": code, "text": text})

    # --- data ---
    if data.get("is_simulated"):
        add("info", "SIMULATED_DATA", "Veri SİMÜLASYON: karar mantığı denenebilir ancak gerçek piyasayı yansıtmaz; gerçek işlem için uygun değil.")
    elif data.get("delayed"):
        add("warn", "DELAYED_DATA", "Veri gecikmeli/resmî olmayan kaynaktan (Yahoo). Hızlı stratejiler için kullanılamaz.")
    if not data.get("fresh", True):
        add("block", "STALE_DATA", data.get("freshness_note", "Veri eski"))
    if data.get("bars", 0) < 200:
        add("block", "INSUFFICIENT_HISTORY", f"Yetersiz geçmiş: {data.get('bars')} mum (en az 200 gerekir)")
    if not data.get("market_open", True):
        add("info", "MARKET_CLOSED", "Piyasa kapalı: analiz üretilir ancak yeni işlem sinyali verilmez.")
    for it in integrity:
        add("block" if it["level"] == "block" else "warn", "DATA_" + it["id"].upper(), it["text"])
    if manip.get("alarm"):
        add("block", "MANIPULATION_ALARM", "Manipülasyon alarmı: " + "; ".join(f["text"] for f in manip["findings"] if f["level"] == "high"))
    elif manip.get("level") == "watch":
        add("warn", "MANIPULATION_WATCH", "Anomali izleme: " + "; ".join(f["text"] for f in manip["findings"][:2]))

    # --- conflicts (rule 2) ---
    dirs = [s for s in signals if s.directional and not s.abstain and s.score is not None and s.confidence >= 0.35]
    pos = [s for s in dirs if s.score > 0.3]
    neg = [s for s in dirs if s.score < -0.3]
    conflict = bool(pos and neg)
    if conflict:
        add("warn", "ENGINE_CONFLICT", "Motorlar çelişiyor: " + ", ".join(s.label for s in pos) + " ↑  ↔  " + ", ".join(s.label for s in neg) + " ↓ → belirsizlik yüksek")

    # --- independence ---
    n_clusters, lins = independent_clusters(signals, fusion.get("bias", "HOLD"))
    aligned = [s for s in dirs if s.score * (1 if fusion.get("bias") == "BUY" else -1) > 0.1] if fusion.get("bias") in ("BUY", "SELL") else []
    cap = 1.0
    if fusion.get("bias") in ("BUY", "SELL"):
        if n_clusters <= 1:
            cap = 0.55
            add("warn", "SINGLE_EVIDENCE", f"{len(aligned)} motor aynı yönde ama hepsi tek veri kaynağına ({', '.join(lins) or '—'}) dayanıyor: bağımsız kanıt sayısı = {n_clusters}. Güven üst sınırı %55.")
        elif n_clusters == 2:
            cap = 0.75
            add("info", "TWO_EVIDENCE", f"Bağımsız kanıt sayısı = 2 ({', '.join(lins)}). Güven üst sınırı %75.")
        if len(aligned) >= 4 and all(abs(s.score) > 0.85 for s in aligned):
            add("warn", "OVER_AGREEMENT", "Motorların neredeyse tamamı aşırı uç skorlarda — ortak veri hatası ya da aşırı uyum olasılığı denetlenmeli.")
            cap = min(cap, 0.6)

    # --- news rule (rule 3) ---
    news = next((s for s in signals if s.engine == "news"), None)
    if news and news.metrics.get("dominant_unverified"):
        add("warn", "UNVERIFIED_NEWS", "Haberler bağımsız kaynakla doğrulanmadı; karara etkisi sıfırlandı (Kural 3).")
    contrib = {c["engine"]: c["contribution"] for c in fusion.get("contributions", [])}
    raw = fusion.get("raw", 0.0)
    if raw and "news" in contrib and abs(contrib["news"]) > 0.5 * abs(raw) and news and news.metrics.get("verified", 0) == 0:
        add("block", "NEWS_ONLY_DECISION", "Karar ağırlıklı olarak doğrulanmamış habere dayanıyor.")

    # --- cross-market ---
    shifts = [c for c in cross if c.get("regime_change")]
    if shifts:
        add("warn", "CORRELATION_SHIFT", "Korelasyon rejimi değişti: " + ", ".join(f"{c['label']} ({c['corr_long']:+.2f}→{c['corr60']:+.2f})" for c in shifts[:3]))

    if demo_lineages:
        add("info", "DEMO_INPUTS", "Bu analizde DEMO verisi kullanılan motorlar var: " + ", ".join(demo_lineages))

    abstained = [s.label for s in signals if s.directional and s.abstain]
    if abstained:
        add("info", "ABSTAIN", "Veri yetersizliği nedeniyle devre dışı: " + ", ".join(abstained) + " (Kural: verisi yetersiz varlıkta o motor sinyal üretmez)")

    verdict = "block" if any(f["level"] == "block" for f in findings) else "caution" if any(f["level"] == "warn" for f in findings) else "pass"
    return {"verdict": verdict, "findings": findings, "independent_clusters": n_clusters, "evidence_lineages": lins,
            "confidence_cap": cap, "conflict": conflict}
