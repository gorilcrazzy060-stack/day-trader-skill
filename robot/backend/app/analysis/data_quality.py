"""Data quality checks on candles: staleness, gaps, inconsistent OHLC, price outliers (rules 1 & audit)."""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from app.core import runtime
from app.core.types import Frame
from app.markets.registry import venue_is_open


def freshness(f: Frame, venue: str, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    ts = now.timestamp()
    age_s = ts - f.last_close_time  # time since the last CLOSED candle finished
    open_now = venue_is_open(venue, now)
    limit = runtime.CFG.max_data_age_factor * f.tf_sec + 120
    if f.timeframe == "1d":
        limit = max(limit, 4 * 86400)
    fresh = (age_s <= limit) if open_now else True  # closed market: last session candle is the latest available
    if not open_now:
        fresh_note = "Piyasa kapalı: son seans mumu en güncel veri"
    elif fresh:
        fresh_note = f"Son kapanmış mum {age_s / 60:.0f} dk önce"
    else:
        fresh_note = f"VERİ ESKİ: son kapanmış mum {age_s / 60:.0f} dk önce (sınır {limit / 60:.0f} dk)"
    return {"fresh": bool(fresh), "age_seconds": float(age_s), "market_open": bool(open_now), "note": fresh_note}


def integrity(f: Frame, continuous: bool) -> list[dict]:
    issues: list[dict] = []
    n = len(f)
    if n == 0:
        return [{"id": "empty", "level": "block", "text": "Mum verisi boş"}]
    if (f.c <= 0).any() or (f.l <= 0).any():
        issues.append({"id": "nonpositive", "level": "block", "text": "Sıfır/negatif fiyat içeren mumlar var"})
    bad = (f.l > f.h + 1e-12) | (f.l > np.minimum(f.o, f.c) + 1e-9) | (f.h < np.maximum(f.o, f.c) - 1e-9)
    if bad[-200:].any():
        issues.append({"id": "ohlc", "level": "block", "text": f"{int(bad[-200:].sum())} mumda OHLC tutarsız"})
    if n > 3 and (np.diff(f.t) <= 0).any():
        issues.append({"id": "order", "level": "block", "text": "Mum zamanları sıralı değil / tekrar eden mum var"})
    if continuous and n > 30:
        d = np.diff(f.t[-200:])
        missing = int(np.maximum(0, np.round(d / f.tf_sec) - 1).sum())
        if missing > 0:
            issues.append({"id": "gaps", "level": "warn", "text": f"Son 200 mumda {missing} eksik mum (veri boşluğu)"})
    if n > 30:
        r = np.abs(np.diff(np.log(f.c[-200:])))
        med = float(np.median(r)) or 1e-9
        if r[-3:].max() > 40 * med and r[-3:].max() > 0.08:
            issues.append({"id": "outlier", "level": "warn",
                           "text": f"Son mumlarda olağan dışı fiyat sıçraması ({r[-3:].max() * 100:.1f}%) — bozuk veri olabilir, doğrulayın"})
    return issues
