"""AI 2 — Grafik (Technical Intelligence).

`components_at()` is the single scoring function used both LIVE (i = last bar) and in BACKTESTS (i = each bar),
so what we backtest is exactly what we trade. It only reads indicator values at index i (all causal).
"""
from __future__ import annotations

import math

import numpy as np

from app.analysis import indicators as I
from app.analysis import price_action as PA
from app.core.types import EngineSignal, Frame, abstain, clip

WEIGHTS = {"trend": 0.30, "slope": 0.15, "macd": 0.15, "rsi": 0.15, "boll": 0.10, "breakout": 0.15, "price_action": 0.15}
LABELS = {"trend": "EMA 20/50/200 dizilimi", "slope": "EMA50 eğimi", "macd": "MACD momentumu",
          "rsi": "RSI", "boll": "Bollinger (yatay piyasa)", "breakout": "20 mum kırılımı", "price_action": "Fiyat hareketi (formasyonlar)"}


def _ok(*xs) -> bool:
    return all(x == x and x is not None for x in xs)


def components_at(ind: dict, c: np.ndarray, i: int) -> dict[str, tuple[float, float, str]]:
    """Return {name: (score[-1,1], weight, note)} for bar i."""
    out: dict[str, tuple[float, float, str]] = {}
    px, a, adx = c[i], ind["atr"][i], ind["adx"][i]
    if not _ok(px, a) or a <= 0:
        return out
    trending = _ok(adx) and adx >= 22
    ranging = _ok(adx) and adx < 20
    e20, e50, e200 = ind["ema20"][i], ind["ema50"][i], ind["ema200"][i]
    parts, wsum = 0.0, 0.0
    for w, (x, y) in ((0.3, (px, e20)), (0.3, (e20, e50)), (0.4, (e50, e200))):
        if _ok(x, y):
            parts += w * (1 if x > y else -1)
            wsum += w
    if wsum:
        out["trend"] = (parts / wsum, WEIGHTS["trend"],
                        f"Fiyat {'>' if px > (e20 if _ok(e20) else px) else '<'} EMA20; EMA20/50/200 dizilimi {parts / wsum:+.2f}")
    if i >= 10 and _ok(e50, ind["ema50"][i - 10]):
        sl = (e50 - ind["ema50"][i - 10]) / (1.5 * a)
        out["slope"] = (math.tanh(sl), WEIGHTS["slope"], f"EMA50 10 mumda {(e50 - ind['ema50'][i - 10]) / a:+.2f} ATR")
    h, hp = ind["macd_hist"][i], ind["macd_hist"][i - 1] if i > 0 else float("nan")
    if _ok(h, hp):
        s = 0.7 * math.tanh(h / a * 3) + 0.3 * (1 if h > hp else -1 if h < hp else 0)
        out["macd"] = (clip(s), WEIGHTS["macd"], f"MACD histogram {'artıyor' if h > hp else 'azalıyor'} ({h / a:+.2f} ATR)")
    r = ind["rsi"][i]
    if _ok(r):
        if trending:
            s = clip((r - 50) / 25)
            if r > 78:
                s = min(s, 0.1)
            if r < 22:
                s = max(s, -0.1)
            note = f"RSI {r:.0f} (trend rejiminde momentum)"
        else:
            s = -(r - 70) / 20 if r > 70 else (30 - r) / 20 if r < 30 else 0.0
            note = f"RSI {r:.0f} (yatay/zayıf trend: aşırı bölge ters sinyali)"
        out["rsi"] = (clip(s), WEIGHTS["rsi"], note)
    pb = ind["bb_pb"][i]
    if _ok(pb):
        s = clip(-(pb - 0.5) * 2.0) if ranging else 0.0
        out["boll"] = (s, WEIGHTS["boll"] if ranging else 0.0, f"Bollinger %B {pb:.2f}" + ("" if ranging else " (trendde devre dışı)"))
    dh, dl = ind["don_hi"][i], ind["don_lo"][i]
    if _ok(dh, dl):
        s = 1.0 if px > dh else -1.0 if px < dl else 0.0
        out["breakout"] = (s, WEIGHTS["breakout"], "20 mum zirvesi yukarı kırıldı" if s > 0 else
                           "20 mum dibi aşağı kırıldı" if s < 0 else "Kırılım yok")
    if "px_cache" in ind:
        pa, n = PA.score_at(ind, i)
        if n:
            names = [e["name"] for back in (0, 1, 2) for e in PA.events_at(ind, i - back) if e["dir"] != 0 and e["status"] != "state"][:3]
            out["price_action"] = (pa, WEIGHTS["price_action"], ("; ".join(names) if names else "Yapı eğilimi") + f" ({pa:+.2f})")
    return out


def score_components(comp: dict, adx: float) -> tuple[float, float]:
    ws = sum(w for _, w, _ in comp.values())
    if ws <= 0:
        return 0.0, 0.0
    score = sum(s * w for s, w, _ in comp.values()) / ws
    sign = 1 if score > 0 else -1 if score < 0 else 0
    agree = sum(w for s, w, _ in comp.values() if w > 0 and s * sign > 0) / ws if sign else 0.0
    conf = 0.2 + 0.45 * agree + 0.2 * min(1.0, abs(score) / 0.5)
    if _ok(adx):
        conf *= 0.7 + 0.3 * min(1.0, adx / 30)
    return clip(score), float(min(0.95, conf))


def daily_bias(daily: Frame | None) -> tuple[float, str]:
    if daily is None or len(daily) < 60:
        return 0.0, "Günlük trend verisi yok"
    ind = I.compute_all(daily)
    comp = components_at(ind, daily.c, len(daily) - 1)
    t = comp.get("trend")
    if not t:
        return 0.0, "Günlük trend hesaplanamadı"
    return t[0], f"Günlük trend {t[0]:+.2f}"


def analyze_chart(f: Frame, ind: dict, daily: Frame | None, regime_label: str = "") -> EngineSignal:
    if len(f) < 60:
        return abstain("chart", "AI 2 · Grafik", f"Yetersiz mum sayısı ({len(f)})", ["ohlcv"])
    i = len(f) - 1
    comp = components_at(ind, f.c, i)
    if not comp:
        return abstain("chart", "AI 2 · Grafik", "Göstergeler hesaplanamadı", ["ohlcv"])
    score, conf = score_components(comp, ind["adx"][i])
    mtf, mtf_note = daily_bias(daily if (daily is not None and daily.timeframe == "1d" and f.timeframe != "1d") else None)
    if mtf != 0:
        if score * mtf < 0:
            conf *= 0.85
        score = clip(0.85 * score + 0.15 * mtf)
    ev = [f"{LABELS[k]}: {n}" for k, (s, w, n) in comp.items() if w > 0]
    if mtf_note and f.timeframe != "1d":
        ev.append(mtf_note)
    if regime_label:
        ev.append(f"Rejim: {regime_label}")
    lean = "yükseliş" if score > 0.15 else "düşüş" if score < -0.15 else "yön belirsiz"
    return EngineSignal("chart", "AI 2 · Grafik", score, conf, f"Teknik görünüm: {lean} ({score:+.2f})", ev, ["ohlcv"],
                        metrics={"components": {k: round(float(s), 3) for k, (s, w, n) in comp.items()},
                                 "adx": float(ind["adx"][i]), "rsi": float(ind["rsi"][i]), "mtf": mtf})


def levels_summary(f: Frame, ind: dict) -> dict:
    a = float(ind["atr"][-1]) if ind["atr"][-1] == ind["atr"][-1] else 0.0
    sr = I.sr_levels(f.h, f.l, f.c, a)
    return {"atr": a, "sr": sr, "fib": I.fibonacci(f.h, f.l)}


def indicator_snapshot(ind: dict) -> dict:
    keys = ["ema20", "ema50", "ema200", "rsi", "atr", "adx", "macd", "macd_signal", "macd_hist", "stoch_k",
            "bb_up", "bb_lo", "bb_pb", "cmf", "vwap"]
    return {k: (None if ind[k][-1] != ind[k][-1] else float(ind[k][-1])) for k in keys}
