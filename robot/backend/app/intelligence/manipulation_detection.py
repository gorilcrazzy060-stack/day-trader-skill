"""Manipulation / anomaly detection. Alarms are only raised from measurable market data and always carry the numbers."""
from __future__ import annotations

import numpy as np

from app.core.types import Frame


def _z(x: float, ref: np.ndarray) -> float:
    sd = float(np.std(ref))
    return (x - float(np.mean(ref))) / sd if sd > 1e-12 else 0.0


def detect(f: Frame, ind: dict) -> dict:
    n = len(f)
    findings: list[dict] = []
    if n < 80:
        return {"level": "unknown", "alarm": False, "findings": [], "note": "Yetersiz veri"}
    c, o, h, l, v = f.c, f.o, f.h, f.l, f.v
    atr = ind["atr"]
    ret = ind["ret"]
    sd_r = float(np.std(ret[-80:-3])) or 1e-9

    vz = None
    if f.has_volume:
        vz = [_z(v[-k], v[-k - 21:-k - 1]) for k in (1, 2, 3)]
        if max(vz) >= 5:
            findings.append({"id": "volume_spike", "level": "high", "text": f"Hacim patlaması: son 3 mumda z={max(vz):.1f} (≥5)"})
        elif max(vz) >= 3:
            findings.append({"id": "volume_spike", "level": "watch", "text": f"Yüksek hacim: z={max(vz):.1f}"})
        zero = float((v[-50:] <= 0).mean())
        if zero > 0.15:
            findings.append({"id": "illiquid", "level": "watch", "text": f"Son 50 mumun %{zero * 100:.0f}'inde hacim sıfır (düşük likidite)"})

    # pump & dump: large spike candle within the last 12 bars that has been retraced
    for k in range(2, 13):
        j = n - k
        z = ret[j] / sd_r
        if abs(z) >= 4 and (vz is None or _z(v[j], v[j - 21:j - 1]) >= 3 or not f.has_volume):
            move = c[j] - o[j]
            retr = (c[j] - c[-1]) / move if move != 0 else 0.0
            if retr >= 0.6:
                findings.append({"id": "pump_dump", "level": "high",
                                 "text": f"Pump-dump şüphesi: {k} mum önce {z:+.1f}σ sıçrama, hareketin %{retr * 100:.0f}'i geri alındı"})
            else:
                findings.append({"id": "spike", "level": "watch", "text": f"{k} mum önce {z:+.1f}σ olağan dışı fiyat sıçraması"})
            break

    for k in (1, 2, 3):
        a = atr[-k]
        if a != a or a <= 0:
            continue
        body = abs(c[-k] - o[-k])
        up_w, dn_w = h[-k] - max(o[-k], c[-k]), min(o[-k], c[-k]) - l[-k]
        w = max(up_w, dn_w)
        if w > max(3 * body, 2.5 * a):
            findings.append({"id": "wick", "level": "watch",
                             "text": f"Aşırı uzun fitil ({w / a:.1f} ATR) — olası stop avı / ani likidite boşluğu"})
            break

    gap = abs(o[-1] - c[-2]) / atr[-2] if atr[-2] == atr[-2] and atr[-2] > 0 else 0
    if gap > 5:
        findings.append({"id": "gap", "level": "watch", "text": f"Son mumda {gap:.1f} ATR'lik açılış boşluğu"})

    level = "high" if any(x["level"] == "high" for x in findings) else "watch" if findings else "none"
    return {"level": level, "alarm": level == "high", "findings": findings,
            "note": "OHLCV tabanlı anomali tespiti; emir defteri / sahte emir (spoofing) verisi olmadan kesin hüküm vermez."}
