"""Sentiment Intelligence — price-psychology proxies + (verified) news tone. No social-media data in v0.3."""
from __future__ import annotations

import math

import numpy as np

from app.core.types import EngineSignal, Frame, abstain, clip


def analyze(f: Frame, ind: dict, vol_pct: float, news: EngineSignal | None) -> EngineSignal:
    if len(f) < 60:
        return abstain("sentiment", "AI · Duyarlılık", "Yetersiz veri", ["ohlcv"])
    c = f.c
    i = len(c) - 1
    sd = float(np.std(ind["ret"][-60:])) or 1e-9
    z = float(np.log(c[i] / c[i - 20])) / (sd * math.sqrt(20))
    s = 0.7 * math.tanh(z / 2)
    ev = [f"20 mum momentum z={z:+.1f}"]
    r = ind["rsi"][i]
    if r == r and r > 80:
        s -= 0.4
        ev.append(f"RSI {r:.0f}: aşırı coşku (ters sinyal ağırlığı)")
    elif r == r and r < 20:
        s += 0.4
        ev.append(f"RSI {r:.0f}: aşırı korku (ters sinyal ağırlığı)")
    a, e50 = ind["atr"][i], ind["ema50"][i]
    if a == a and e50 == e50 and a > 0:
        d = (c[i] - e50) / a
        if abs(d) > 4:
            s -= 0.3 * np.sign(d)
            ev.append(f"Fiyat EMA50'den {d:+.1f} ATR uzakta: aşırı genişleme")
    if vol_pct > 0.8 and z < 0:
        s -= 0.2
        ev.append(f"Yüksek volatilite + düşüş = korku rejimi (vol %{vol_pct * 100:.0f})")
    s = clip(s)
    lineage = ["ohlcv"]
    conf = 0.35 + 0.2 * min(1.0, abs(s))
    if news and not news.abstain and news.score is not None and news.confidence >= 0.25:
        s = clip(0.6 * s + 0.4 * news.score)
        conf = min(0.8, conf + 0.1)
        lineage.append("news")
        ev.append(f"Doğrulanmış haber tonu dahil edildi ({news.score:+.2f})")
    lean = "iyimser" if s > 0.15 else "kötümser" if s < -0.15 else "nötr"
    return EngineSignal("sentiment", "AI · Duyarlılık", s, conf, f"Piyasa psikolojisi {lean} ({s:+.2f})", ev, lineage,
                        metrics={"momentum_z": z})
