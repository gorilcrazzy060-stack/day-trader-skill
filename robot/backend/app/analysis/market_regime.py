"""Market Regime Detector: trend_up / trend_down / range / high_vol / crisis."""
from __future__ import annotations

import numpy as np

from app.analysis import indicators as I
from app.core.types import Frame

LABELS = {"trend_up": "Yükseliş trendi", "trend_down": "Düşüş trendi", "range": "Yatay piyasa",
          "high_vol": "Yüksek volatilite", "crisis": "Kriz / stres"}


def vol_percentile(ret: np.ndarray, win: int = 20) -> float:
    if len(ret) < win * 3:
        return 0.5
    sd = I.rolling_std(ret[1:], win)
    sd = sd[~np.isnan(sd)]
    hist = sd[-250:]
    return float((hist <= hist[-1]).mean())


def detect(f: Frame, ind: dict) -> dict:
    c = f.c
    i = len(c) - 1
    adx = float(ind["adx"][i]) if ind["adx"][i] == ind["adx"][i] else 15.0
    vp = vol_percentile(ind["ret"])
    e20, e50 = ind["ema20"][i], ind["ema50"][i]
    ret20 = float(np.log(c[i] / c[i - 20])) if i >= 20 else 0.0
    sd20 = float(np.std(ind["ret"][-20:])) or 1e-9
    z20 = ret20 / (sd20 * np.sqrt(20))
    reasons = [f"ADX {adx:.0f}", f"Volatilite yüzdelik dilimi %{vp * 100:.0f}", f"20 mum getiri z={z20:+.1f}"]
    if vp >= 0.9 and z20 <= -2.0 and e20 == e20 and c[i] < e50:
        regime = "crisis"
    elif vp >= 0.92:
        regime = "high_vol"
    elif adx >= 23 and e20 == e20 and e50 == e50:
        regime = "trend_up" if (e20 > e50 and c[i] > e50) else "trend_down" if (e20 < e50 and c[i] < e50) else "range"
    else:
        regime = "range"
    return {"id": regime, "label": LABELS[regime], "adx": adx, "vol_percentile": vp, "z20": float(z20), "reasons": reasons}
