"""Piyasa korelasyon yapay zekâsı: BIST, ABD, dolar/TL, faiz (TLT), altın, gümüş, petrol ve Bitcoin günlük getirileri arasındaki ilişki."""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

BENCH = [("crypto", "BTC/USDT", "Bitcoin"), ("indices", "^GSPC", "S&P 500"), ("indices", "XU100", "BIST 100"), ("forex", "USDTRY", "USD/TRY"),
         ("commodities", "GC=F", "Altın"), ("commodities", "SI=F", "Gümüş"), ("commodities", "CL=F", "Petrol"), ("etf", "TLT", "ABD uzun tahvil (faiz tersi)"),
         ("forex", "EURUSD", "EUR/USD")]


def aligned_returns(series: dict[str, tuple]) -> tuple[list[str], np.ndarray]:
    """series: ad -> (t[], c[]); ortak UTC günlerinde log getiri matrisi (gün × varlık)."""
    days = {}
    for k, (t, c) in series.items():
        days[k] = {datetime.fromtimestamp(float(x), timezone.utc).strftime("%Y-%m-%d"): float(y) for x, y in zip(t, c)}
    common = sorted(set.intersection(*[set(d) for d in days.values()])) if days else []
    names = list(series)
    if len(common) < 25:
        return names, np.zeros((0, len(names)))
    px = np.array([[days[k][d] for k in names] for d in common])
    return names, np.diff(np.log(px), axis=0)


def corr_matrix(rets: np.ndarray) -> np.ndarray:
    return np.corrcoef(rets, rowvar=False) if len(rets) > 5 else np.eye(rets.shape[1])


def report(series: dict[str, tuple], recent: int = 20) -> dict:
    names, r = aligned_returns(series)
    if not len(r):
        return {"names": names, "matrix": [], "pairs": [], "days": 0, "note": "Ortak gün sayısı yetersiz"}
    full, rec = corr_matrix(r), corr_matrix(r[-recent:])
    pairs = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            pairs.append({"a": names[i], "b": names[j], "corr": round(float(full[i, j]), 2), "recent": round(float(rec[i, j]), 2), "shift": round(float(rec[i, j] - full[i, j]), 2)})
    pairs.sort(key=lambda p: -abs(p["corr"]))
    return {"names": names, "matrix": np.round(full, 2).tolist(), "pairs": pairs[:12], "shifts": sorted(pairs, key=lambda p: -abs(p["shift"]))[:5], "days": len(r),
            "note": "Günlük log getiriler; korelasyon nedensellik değildir ve zamanla değişir."}


def fetch_series(get_frame) -> dict[str, tuple]:
    out = {}
    for m, s, label in BENCH:
        try:
            f = get_frame(m, s, "1d", 150)
            out[label] = (f.t, f.c)
        except Exception:
            continue
    return out
