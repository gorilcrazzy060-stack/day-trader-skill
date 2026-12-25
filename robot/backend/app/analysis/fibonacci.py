"""Fibonacci geri çekilme / uzatma seviyeleri.

Yöntem: görünen aralıkta ana salınım (swing) bulunur — en yüksek ve en düşük tepe/dip; hangisi daha SONRA olduysa son bacak odur.
Yükseliş bacağı (önce dip, sonra tepe): geri çekilme seviyeleri tepeden aşağı ölçülür; düşüş bacağında tersi.
'Altın bölge' 0.618–0.65. Bu seviyeler beklenen destek/direnç ADAYIDIR, kesin değil; karar puanına girmez, bilgi amaçlıdır.
"""
from __future__ import annotations

RETR = [0.0, 0.236, 0.382, 0.5, 0.618, 0.65, 0.786, 1.0]
EXT = [1.272, 1.618, 2.0, 2.618]


def compute(candles: list, price: float | None = None, min_leg_pct: float = 1.0) -> dict | None:
    """candles: [[ts, o, h, l, c, v], ...]"""
    n = len(candles)
    if n < 20:
        return None
    hi_i = max(range(n), key=lambda i: candles[i][2])
    lo_i = min(range(n), key=lambda i: candles[i][3])
    hi, lo = candles[hi_i][2], candles[lo_i][3]
    if hi <= lo or (hi - lo) / lo * 100 < min_leg_pct:
        return None
    up = lo_i < hi_i  # son bacak yukarı mı
    rng = hi - lo
    last = price if price is not None else candles[-1][4]
    levels = []
    for r in RETR:
        p = hi - rng * r if up else lo + rng * r  # yukarı bacak: tepeden geri çekilme
        levels.append({"ratio": r, "price": p, "kind": "retr"})
    for r in EXT:
        p = lo + rng * r if up else hi - rng * r  # bacağın devamı yönünde uzatma
        levels.append({"ratio": r, "price": p, "kind": "ext"})
    nearest = min(levels, key=lambda l: abs(l["price"] - last))
    g1, g2 = sorted([hi - rng * 0.618, hi - rng * 0.65] if up else [lo + rng * 0.618, lo + rng * 0.65])
    retr_now = (hi - last) / rng if up else (last - lo) / rng
    return {"direction": "up" if up else "down", "high": hi, "high_i": hi_i, "low": lo, "low_i": lo_i, "levels": levels,
            "golden": [g1, g2], "in_golden": g1 <= last <= g2, "retrace_now": retr_now,
            "nearest": {"ratio": nearest["ratio"], "price": nearest["price"], "kind": nearest["kind"],
                        "dist_pct": abs(nearest["price"] - last) / last * 100},
            "note": "Seviyeler olası destek/direnç bölgeleridir; garanti değildir. Karar puanına dahil edilmez."}
