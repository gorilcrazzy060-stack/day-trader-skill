"""Scenario engine: block-bootstrap Monte Carlo of price paths (demeaned = no assumed drift) + transparent model tilt.
Scenarios are illustrative probabilities, NOT forecasts."""
from __future__ import annotations

import zlib

import numpy as np

HORIZON = {"15m": 32, "1h": 24, "4h": 18, "1d": 10}
HORIZON_TXT = {"15m": "8 saat", "1h": "24 saat", "4h": "3 gün", "1d": "10 gün"}


def simulate(returns: np.ndarray, h: int, n_paths: int = 2000, block: int = 5, seed: int = 1) -> np.ndarray:
    r = returns[np.isfinite(returns)]
    r = r - r.mean()
    rng = np.random.default_rng(seed)
    n_blocks = -(-h // block)
    starts = rng.integers(0, max(1, len(r) - block), size=(n_paths, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_paths, -1)[:, :h]
    return np.cumsum(r[idx], axis=1)


def analyze(c: np.ndarray, ret: np.ndarray, timeframe: str, score: float, conf: float, plan: dict | None,
            symbol: str, last_ts: float) -> dict:
    h = HORIZON.get(timeframe, 24)
    seed = zlib.crc32(f"{symbol}{int(last_ts)}".encode()) & 0xFFFFFFFF
    paths = simulate(ret[-300:], h, seed=seed)
    final = paths[:, -1]
    sd = float(final.std()) or 1e-9
    p_bull0 = float((final > 0.5 * sd).mean())
    p_bear0 = float((final < -0.5 * sd).mean())
    tilt = float(np.clip(score * conf * 0.12, -0.12, 0.12))
    p_bull, p_bear = max(0.02, p_bull0 + tilt), max(0.02, p_bear0 - tilt)
    p_base = max(0.02, 1 - p_bull - p_bear)
    s = p_bull + p_bear + p_base
    px = float(c[-1])
    out = {
        "horizon_bars": h, "horizon_text": HORIZON_TXT.get(timeframe, f"{h} mum"),
        "sigma_pct": sd * 100,
        "scenarios": [
            {"id": "bull", "label": "Yükseliş", "probability": p_bull / s, "price": px * float(np.exp(sd)), "move_pct": (float(np.exp(sd)) - 1) * 100},
            {"id": "base", "label": "Yatay / baz", "probability": p_base / s, "price": px, "move_pct": 0.0},
            {"id": "bear", "label": "Düşüş", "probability": p_bear / s, "price": px * float(np.exp(-sd)), "move_pct": (float(np.exp(-sd)) - 1) * 100},
        ],
        "tilt": tilt,
        "method": "Blok-bootstrap Monte Carlo (2000 yol, sürüklenmesiz) + model eğilimi kaydırması; öngörü değil, olasılık göstergesidir.",
    }
    if plan:
        lg = np.log(plan["target"] / px)
        ls = np.log(plan["stop"] / px)
        if plan["side"] == "long":
            hit_t, hit_s = paths >= lg, paths <= ls
        else:
            hit_t, hit_s = paths <= lg, paths >= ls
        ft = np.where(hit_t.any(axis=1), hit_t.argmax(axis=1), h + 1)
        fs = np.where(hit_s.any(axis=1), hit_s.argmax(axis=1), h + 1)
        out["plan_odds"] = {"p_target_first": float(((ft < fs) & (ft <= h)).mean()), "p_stop_first": float(((fs < ft) & (fs <= h)).mean()),
                            "p_neither": float(((ft > h) & (fs > h)).mean()),
                            "note": "Tarafsız rastgele yürüyüş taban olasılığı: sinyalin gerçek bir avantajı olup olmadığı backtest ile ölçülmeli."}
    return out
