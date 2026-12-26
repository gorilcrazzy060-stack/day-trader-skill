"""Akıllı para izleyici (mum tabanlı vekil göstergeler). Gerçek emir akışı/dark pool verisi bu veriyle YOK;
hacim-menzil davranışından kurumsal iz sürülür: hacim patlaması, emilim (yüksek hacim + dar menzil), CMF ve OBV eğimi."""
from __future__ import annotations

import numpy as np


def analyze(f, lookback: int = 20) -> dict:
    n = len(f.c)
    if n < 40:
        return {"score": 0.0, "events": [], "cmf": None, "obv_slope": None, "available": False}
    v, h, l, c, o = f.v[-120:], f.h[-120:], f.l[-120:], f.c[-120:], f.o[-120:]
    if not np.any(v > 0):
        return {"score": 0.0, "events": [], "cmf": None, "obv_slope": None, "available": False}
    rng = np.maximum(h - l, 1e-12)
    vz = (v - v[:-lookback].mean()) / (v[:-lookback].std() + 1e-12) if len(v) > lookback + 5 else np.zeros_like(v)
    atr = float(np.mean(rng[-14:]))
    mfm = ((c - l) - (h - c)) / rng
    cmf = float(np.sum(mfm[-lookback:] * v[-lookback:]) / (np.sum(v[-lookback:]) + 1e-12))
    obv = np.cumsum(np.sign(np.diff(c, prepend=c[0])) * v)
    obv_slope = float(np.polyfit(np.arange(lookback), obv[-lookback:], 1)[0] / (np.mean(v[-lookback:]) + 1e-12))
    events = []
    for k in range(1, 9):  # son 8 mum
        i = len(c) - k
        body = c[i] - o[i]
        if vz[i] >= 2.5:
            side = "alış" if body > 0 else "satış"
            events.append({"bars_ago": k - 1, "kind": "volume_spike", "dir": 1 if body > 0 else -1, "z": round(float(vz[i]), 1),
                           "text": f"Hacim patlaması (z {vz[i]:.1f}) — {side} yönlü; kurumsal giriş/çıkış izi olabilir"})
        if vz[i] >= 1.8 and rng[i] < 0.6 * atr:
            events.append({"bars_ago": k - 1, "kind": "absorption", "dir": 1 if cmf > 0 else -1, "z": round(float(vz[i]), 1),
                           "text": f"Emilim: yüksek hacim (z {vz[i]:.1f}) ama dar menzil — büyük emirler karşı tarafı emiyor"})
    score = float(np.clip(cmf * 1.5 + np.tanh(obv_slope) * 0.5 + sum(e["dir"] * 0.15 for e in events), -1, 1))
    return {"score": round(score, 3), "events": events[:6], "cmf": round(cmf, 3), "obv_slope": round(obv_slope, 3), "available": True,
            "label": "Alıcı birikimi" if score > 0.25 else "Satıcı dağıtımı" if score < -0.25 else "Nötr",
            "note": "Mum/hacim tabanlı vekil analizdir; gerçek emir defteri veya karanlık havuz verisi değildir."}
