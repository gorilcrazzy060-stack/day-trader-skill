from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

from app.core.types import TF_SECONDS, Frame
from app.markets.registry import VENUES, venue_is_open


def _bucket_keys(t: np.ndarray, tf: str, venue_id: str) -> np.ndarray:
    if tf == "1d":
        v = VENUES[venue_id]
        if v.kind in ("always", "fx"):
            return (t // 86400).astype(np.int64)
        tz = ZoneInfo(v.tz)
        return np.array([datetime.fromtimestamp(x, tz).toordinal() for x in t], dtype=np.int64)
    return (t // TF_SECONDS[tf]).astype(np.int64)


def resample(f: Frame, tf: str, venue_id: str) -> Frame:
    """Aggregate a finer frame into `tf` (4h / 1d). Does not drop forming buckets (see drop_forming)."""
    keys = _bucket_keys(f.t, tf, venue_id)
    if len(keys) == 0:
        return f
    idx = np.flatnonzero(np.diff(keys, prepend=keys[0] - 1) != 0)
    ends = np.append(idx[1:], len(keys))
    o = f.o[idx]
    c = f.c[ends - 1]
    h = np.array([f.h[a:b].max() for a, b in zip(idx, ends)])
    l = np.array([f.l[a:b].min() for a, b in zip(idx, ends)])
    v = np.array([f.v[a:b].sum() for a, b in zip(idx, ends)])
    t = f.t[idx].copy()
    if tf == "1d":
        t = np.array([float(int(ti // 86400) * 86400) if VENUES[venue_id].kind in ("always", "fx") else
                      float(datetime.fromordinal(int(k)).replace(tzinfo=timezone.utc).timestamp())
                      for ti, k in zip(t, keys[idx])])
    else:
        t = (t // TF_SECONDS[tf] * TF_SECONDS[tf]).astype(float)
    return Frame(f.market, f.symbol, tf, f.source, t, o, h, l, c, v, f.is_simulated, f.delayed, f.has_volume,
                 f.fetched_at, f.note)


def drop_forming(f: Frame, venue_id: str, now: datetime | None = None) -> Frame:
    """Remove the still-forming last candle so that engines only see CLOSED candles."""
    if len(f) == 0:
        return f
    now = now or datetime.now(timezone.utc)
    ts = now.timestamp()
    last = float(f.t[-1])
    forming = False
    if f.timeframe == "1d":
        v = VENUES[venue_id]
        if v.kind in ("always", "fx"):
            forming = last + 86400 > ts
        else:
            today = now.astimezone(ZoneInfo(v.tz)).date()
            bar_day = datetime.fromtimestamp(last, timezone.utc).date()
            forming = (bar_day == today) and venue_is_open(venue_id, now)
    else:
        forming = last + f.tf_sec > ts
    return f.upto(len(f) - 1) if forming else f
