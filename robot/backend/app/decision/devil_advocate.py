"""AI Devil's Advocate: builds the strongest case AGAINST the current bias and states what would invalidate it."""
from __future__ import annotations

from app.core.types import EngineSignal


def build(bias: str, raw: float, signals: list[EngineSignal], regime: dict, ind_snap: dict, levels: dict,
          plan: dict | None, flow_vol_z: float | None, macro_regime: str, news_sig: EngineSignal | None,
          price: float, atr: float, mtf: float) -> dict:
    side = 1 if raw > 0 else -1 if raw < 0 else 0
    if side == 0:
        return {"applies": False, "counter_score": 0.0, "verdict": "none", "arguments": [], "invalidation": None, "watch": [],
                "thesis": "Net bir yön olmadığı için karşı tez üretilmedi; sistem zaten BEKLE eğiliminde."}
    thesis_side = "yükseliş" if side > 0 else "düşüş"
    args: list[tuple[float, str]] = []
    for s in signals:
        if s.directional and not s.abstain and s.score is not None and s.score * side < -0.15 and s.confidence >= 0.3:
            args.append((min(0.9, abs(s.score) * (0.4 + s.confidence)), f"{s.label} karşı yönde: {s.summary}"))
    rsi = ind_snap.get("rsi")
    if rsi is not None and ((side > 0 and rsi > 72) or (side < 0 and rsi < 28)):
        args.append((0.5, f"RSI {rsi:.0f}: hareket aşırı uzamış, geri çekilme riski yüksek"))
    sr = levels.get("sr", {})
    if side > 0 and sr.get("resistance") and atr and (sr["resistance"]["price"] - price) / atr < 1.0:
        args.append((0.5, f"En yakın direnç {sr['resistance']['price']:.4g} yalnızca {(sr['resistance']['price'] - price) / atr:.1f} ATR uzakta"))
    if side < 0 and sr.get("support") and atr and (price - sr["support"]["price"]) / atr < 1.0:
        args.append((0.5, f"En yakın destek {sr['support']['price']:.4g} yalnızca {(price - sr['support']['price']) / atr:.1f} ATR uzakta"))
    if mtf * side < -0.2:
        args.append((0.5, "Günlük (üst zaman dilimi) trend bu yönün tersine"))
    if flow_vol_z is not None and flow_vol_z < 0 and any(s.engine == "chart" and s.score and s.score * side > 0.3 for s in signals):
        args.append((0.35, "Fiyat hareketi hacimle desteklenmiyor (hacim ortalamanın altında)"))
    if (side > 0 and macro_regime == "risk_off") or (side < 0 and macro_regime == "risk_on"):
        args.append((0.4, f"Makro rejim ({'riskten kaçış' if macro_regime == 'risk_off' else 'risk iştahı'}) bu yöne karşı"))
    if news_sig and news_sig.metrics.get("dominant_unverified"):
        args.append((0.45, "Haber akışı doğrulanmamış; tez haber sıçramasına dayanıyorsa dayanaksız kalabilir"))
    if regime.get("id") in ("high_vol", "crisis"):
        args.append((0.4, f"Rejim '{regime['label']}': stop seviyelerinin tetiklenme olasılığı yüksek"))
    if side > 0 and regime.get("id") == "trend_down" or side < 0 and regime.get("id") == "trend_up":
        args.append((0.45, f"Ana rejim ({regime['label']}) bu yöne karşı: trend tersi işlem"))
    args.sort(key=lambda x: -x[0])
    prod = 1.0
    for st, _ in args:
        prod *= 1 - 0.6 * st
    counter = 1 - prod
    verdict = "strong" if counter >= 0.6 else "moderate" if counter >= 0.35 else "weak"
    inval = None
    if plan:
        inval = {"price": plan["stop"], "text": f"Fiyat {plan['stop']:.5g} seviyesini {'aşağı' if side > 0 else 'yukarı'} kırarsa {thesis_side} tezi geçersizdir"}
    watch = ["Doğrulanmamış haberlerin bağımsız kaynakla teyidi", "Hacim artışıyla yön teyidi",
             "VIX ve dolar endeksinde ani yön değişimi"]
    if plan:
        watch.insert(0, f"{plan['stop']:.5g} stop/geçersizlik seviyesi")
    return {"applies": True, "counter_score": float(counter), "verdict": verdict,
            "arguments": [{"strength": float(s), "text": t} for s, t in args[:6]], "invalidation": inval, "watch": watch,
            "thesis": f"{thesis_side.capitalize()} tezine karşı en güçlü {len(args)} argüman bulundu (karşı tez gücü {counter:.0%})."}
