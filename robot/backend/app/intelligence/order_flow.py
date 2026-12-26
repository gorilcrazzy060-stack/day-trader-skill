"""AI 5 — Piyasa Akışı. Order-book data is not wired in v0.3: flow is inferred from OHLCV (CMF, up/down volume, OBV, VWAP)."""
from __future__ import annotations

import numpy as np

from app.core.types import EngineSignal, Frame, abstain, clip


def analyze(f: Frame, ind: dict) -> EngineSignal:
    if not f.has_volume or len(f) < 60 or float(f.v[-40:].sum()) <= 0:
        return abstain("flow", "AI 5 · Piyasa Akışı", "Hacim verisi yok — akış analizi yapılamadı", ["ohlcv"])
    c, o, v = f.c, f.o, f.v
    cmf = ind["cmf"][-1]
    up = float(v[-20:][c[-20:] > o[-20:]].sum())
    dn = float(v[-20:][c[-20:] < o[-20:]].sum())
    pressure = (up - dn) / (up + dn) if (up + dn) > 0 else 0.0
    obv = ind["obv"]
    obv_slope = (obv[-1] - obv[-21]) / max(float(v[-20:].sum()), 1e-9)
    a = ind["atr"][-1]
    vw = ind["vwap"][-1]
    vwap_s = clip((c[-1] - vw) / a) if (vw == vw and a == a and a > 0) else 0.0
    s = 0.35 * clip(cmf * 3) + 0.30 * clip(pressure * 1.5) + 0.20 * clip(obv_slope * 2) + 0.15 * vwap_s
    parts = [np.sign(x) for x in (cmf, pressure, obv_slope, vwap_s) if abs(x) > 0.02]
    agree = abs(sum(parts)) / len(parts) if parts else 0.0
    vz = (v[-5:].mean() - v[-45:-5].mean()) / (v[-45:-5].std() + 1e-12)
    conf = 0.2 + 0.4 * agree + 0.2 * min(1.0, abs(s) / 0.4) + 0.1 * float(np.clip(vz / 2, 0, 1))
    ev = [f"Chaikin para akışı (CMF20): {cmf:+.2f}",
          f"Yükseliş mumları hacim payı: %{(up / (up + dn) * 100) if (up + dn) else 50:.0f} (son 20 mum)",
          f"OBV eğimi: {obv_slope:+.2f}", f"Fiyat/VWAP: {'üstünde' if vwap_s > 0 else 'altında'} ({vwap_s:+.2f} ATR)",
          f"Son 5 mum hacmi normale göre z={vz:+.1f}",
          "Not: gerçek emir defteri/derinlik verisi yok; akış OHLCV'den türetilmiş vekildir."]
    lean = "alıcı baskısı" if s > 0.15 else "satıcı baskısı" if s < -0.15 else "dengeli akış"
    return EngineSignal("flow", "AI 5 · Piyasa Akışı", clip(s), min(0.85, conf), f"{lean} ({s:+.2f})", ev, ["ohlcv"],
                        metrics={"cmf": float(cmf), "pressure": pressure, "obv_slope": float(obv_slope), "vol_z": float(vz)})
