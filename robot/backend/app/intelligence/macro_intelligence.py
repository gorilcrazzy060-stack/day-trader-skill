"""AI 4 — Makroekonomi (cross-asset macro factors from daily reference series; no economic-calendar feed yet)."""
from __future__ import annotations

import math

import numpy as np

from app.analysis import indicators as I
from app.core.types import EngineSignal, Frame, abstain, clip
from app.markets.registry import MACRO_REFS


def _z_ret(f: Frame, n: int = 20) -> float:
    c = f.c
    if len(c) < n + 30:
        return 0.0
    r = np.log(c[1:] / c[:-1])
    sd = float(np.std(r[-120:])) or 1e-9
    return float(np.log(c[-1] / c[-n - 1]) / (sd * math.sqrt(n)))


def snapshot(frames: dict[str, Frame]) -> dict:
    """frames: key in MACRO_REFS -> daily Frame (may be missing)."""
    fac: dict = {}
    notes: list[str] = []
    spx, vix, dxy, y10, gold, oil = (frames.get(k) for k in ("spx", "vix", "dxy", "us10y", "gold", "oil"))
    risk = 0.0
    w = 0.0
    if spx is not None and len(spx) > 60:
        e50 = I.ema(spx.c, 50)
        trend = 1.0 if spx.c[-1] > e50[-1] else -1.0
        r = 0.6 * math.tanh(_z_ret(spx) / 1.5) + 0.4 * trend
        risk += 0.5 * r
        w += 0.5
        notes.append(f"S&P 500 {'EMA50 üstünde' if trend > 0 else 'EMA50 altında'}, 20g getiri z={_z_ret(spx):+.1f}")
        fac["spx"] = {"label": MACRO_REFS["spx"][2], "value": float(spx.c[-1]), "z20": _z_ret(spx)}
    if vix is not None and len(vix) > 30:
        lvl = float(vix.c[-1])
        lv = clip((20 - lvl) / 8)
        ch = math.tanh(float(np.log(vix.c[-1] / vix.c[-6])) * 4)
        risk += 0.5 * (0.7 * lv - 0.3 * ch)
        w += 0.5
        notes.append(f"VIX {lvl:.1f} ({'düşük' if lvl < 16 else 'yüksek' if lvl > 25 else 'normal'}), 5g değişim {ch:+.2f}")
        fac["vix"] = {"label": MACRO_REFS["vix"][2], "value": lvl, "z20": _z_ret(vix)}
    risk = clip(risk / w) if w else 0.0
    fac["risk"] = risk
    for key, f in (("dxy", dxy), ("us10y", y10), ("gold", gold), ("oil", oil)):
        if f is not None and len(f) > 60:
            fac[key] = {"label": MACRO_REFS[key][2], "value": float(f.c[-1]), "z20": _z_ret(f)}
    fac["dollar"] = math.tanh(fac["dxy"]["z20"] / 1.5) if "dxy" in fac else 0.0
    fac["rates"] = math.tanh(fac["us10y"]["z20"] / 1.5) if "us10y" in fac else 0.0
    fac["gold_mom"] = math.tanh(fac["gold"]["z20"] / 1.5) if "gold" in fac else 0.0
    fac["oil_mom"] = math.tanh(fac["oil"]["z20"] / 1.5) if "oil" in fac else 0.0
    regime = "risk_on" if risk > 0.25 else "risk_off" if risk < -0.25 else "neutral"
    return {"regime": regime, "regime_label": {"risk_on": "Risk iştahı yüksek", "risk_off": "Riskten kaçış", "neutral": "Nötr"}[regime],
            "risk": risk, "factors": fac, "notes": notes, "available": sorted(k for k in ("spx", "vix", "dxy", "us10y", "gold", "oil") if k in fac)}


SENS = {  # (risk, dollar, rates, own-commodity momentum)
    "crypto": (0.55, -0.30, -0.15, 0.0), "equity": (0.60, -0.20, -0.20, 0.0), "index": (0.70, -0.15, -0.15, 0.0),
    "gold": (-0.15, -0.35, -0.35, 0.15), "oil": (0.45, -0.25, 0.0, 0.2),
    "eurusd": (0.30, -0.60, -0.10, 0.0), "usdjpy": (0.25, 0.35, 0.40, 0.0), "usdtry": (-0.20, 0.30, 0.0, 0.0),
}


def analyze(market: str, symbol: str, asset_class: str, snap: dict) -> EngineSignal:
    key = None
    if asset_class == "commodity":
        key = "gold" if symbol in ("GC=F", "SI=F") else "oil"
    elif asset_class == "fx":
        key = "gold" if symbol in ("XAUUSD", "XAGUSD") else "usdjpy" if symbol == "USDJPY" else "usdtry" if symbol == "USDTRY" else "eurusd"
    else:
        key = asset_class
    if not snap or "risk" not in snap or not snap.get("available"):
        return abstain("macro", "AI 4 · Makro", "Makro referans verisi alınamadı", ["macro"])
    r, d, y, own = SENS.get(key, SENS["equity"])
    fac = snap["factors"]
    own_m = fac["gold_mom"] if key == "gold" else fac["oil_mom"] if key == "oil" else 0.0
    s = clip(r * fac["risk"] + d * fac["dollar"] + y * fac["rates"] + own * own_m)
    if market == "bist":
        s *= 0.8  # local factors (TCMB, enflasyon, kur) are not modelled; shrink global-factor influence
    cov = len(snap["available"]) / 6
    conf = 0.2 + 0.3 * cov + 0.15 * min(1.0, abs(s) / 0.3)
    ev = list(snap["notes"])
    ev.append(f"Dolar (DXY) momentum {fac['dollar']:+.2f}, ABD 10Y faiz momentum {fac['rates']:+.2f}")
    ev.append("Bu varlık için faktör duyarlılıkları: " + f"risk {r:+.2f}, dolar {d:+.2f}, faiz {y:+.2f}")
    if market == "bist":
        ev.append("BIST için TCMB kararları, enflasyon ve kur modellenmedi → küresel faktör etkisi %20 kısıldı.")
    ev.append("Ekonomik takvim / merkez bankası toplantı verisi henüz bağlı değil.")
    lean = "destekleyici" if s > 0.1 else "baskılayıcı" if s < -0.1 else "nötr"
    return EngineSignal("macro", "AI 4 · Makro", s, min(0.65, conf), f"Makro ortam {lean} ({snap['regime_label']})", ev, ["macro"],
                        metrics={"regime": snap["regime"], "risk": fac["risk"]})
