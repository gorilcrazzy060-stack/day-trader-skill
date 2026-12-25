"""Liquidity Intelligence — OHLCV-derived (no order-book data). Spread via the Corwin–Schultz high-low estimator."""
from __future__ import annotations

import numpy as np

from app.core.types import Frame

SPREAD_FLOOR_BPS = {"crypto": 1.0, "equity": 2.0, "fx": 1.0, "commodity": 3.0, "index": 1.0}
PARTICIPATION = 0.03  # max share of one bar's traded value we are willing to take


def corwin_schultz_bps(h: np.ndarray, l: np.ndarray, n: int = 50) -> float:
    h, l = h[-n - 1:], l[-n - 1:]
    if len(h) < 10:
        return float("nan")
    hl = np.log(h / l) ** 2
    beta = hl[:-1] + hl[1:]
    gamma = np.log(np.maximum(h[:-1], h[1:]) / np.minimum(l[:-1], l[1:])) ** 2
    k = 3 - 2 * np.sqrt(2)
    alpha = (np.sqrt(2 * beta) - np.sqrt(beta)) / k - np.sqrt(gamma / k)
    s = 2 * (np.exp(alpha) - 1) / (1 + np.exp(alpha))
    s = s[s > 0]
    return float(np.median(s) * 1e4) if len(s) else 0.0


def assess(f: Frame, asset_class: str) -> dict:
    floor = SPREAD_FLOOR_BPS.get(asset_class, 3.0)
    cs = corwin_schultz_bps(f.h, f.l)
    spread = max(floor, min(150.0, cs if cs == cs else floor))
    if not f.has_volume or float(f.v[-50:].sum()) <= 0:
        return {"volume_available": False, "adv_bar": None, "spread_bps": spread, "max_notional": 1e12,
                "score": 0.7, "ok": True,
                "note": "Hacim verisi yok (FX/endeks): likidite büyük/likit varlık varsayımıyla değerlendirildi, doğrulanamadı."}
    dv = f.c[-50:] * f.v[-50:]
    adv = float(np.median(dv))
    zero_frac = float((f.v[-50:] <= 0).mean())
    score = float(np.clip(np.log10(max(adv, 1.0)) / 8.0, 0, 1)) * (1 - zero_frac) * (1 - min(0.5, spread / 200))
    return {"volume_available": True, "adv_bar": adv, "spread_bps": spread, "max_notional": adv * PARTICIPATION,
            "score": score, "ok": zero_frac < 0.15 and adv > 0, "zero_volume_fraction": zero_frac,
            "note": f"Medyan mum işlem değeri {adv:,.0f}; tek mumda en fazla %{PARTICIPATION * 100:.0f} katılım"}
