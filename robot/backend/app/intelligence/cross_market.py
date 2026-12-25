"""Cross-Market Intelligence: rolling correlations vs reference series and correlation-regime change detection."""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from app.core.types import Frame
from app.markets.registry import MACRO_REFS


def _by_day(f: Frame) -> dict[int, float]:
    return {datetime.fromtimestamp(t, timezone.utc).toordinal(): c for t, c in zip(f.t, f.c)}


def correlations(daily: Frame | None, refs: dict[str, Frame]) -> list[dict]:
    out = []
    if daily is None or len(daily) < 120:
        return out
    a = _by_day(daily)
    for key in ("spx", "dxy", "gold", "vix", "us10y"):
        r = refs.get(key)
        if r is None or key not in MACRO_REFS:
            continue
        b = _by_day(r)
        days = sorted(set(a) & set(b))
        if len(days) < 100:
            continue
        pa = np.array([a[d] for d in days])
        pb = np.array([b[d] for d in days])
        ra, rb = np.diff(np.log(pa)), np.diff(np.log(pb))

        def corr(n):
            x, y = ra[-n:], rb[-n:]
            if len(x) < 20 or x.std() == 0 or y.std() == 0:
                return None
            return float(np.corrcoef(x, y)[0, 1])

        c60, c250 = corr(60), corr(min(250, len(ra)))
        if c60 is None or c250 is None:
            continue
        out.append({"ref": key, "label": MACRO_REFS[key][2], "corr60": c60, "corr_long": c250, "shift": c60 - c250,
                    "regime_change": abs(c60 - c250) > 0.4})
    return out
