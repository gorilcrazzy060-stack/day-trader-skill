"""Replay: bir stratejinin GEÇMİŞ sinyallerini mum mum oynatır; her işlem için stop/hedef/zaman aşımı sonucunu ve R çarpanını verir.
Kurallar (muhafazakâr): giriş sinyal mumunun KAPANIŞINDAN SONRAKİ mumun açılışı; stop = 1.5 ATR, hedef = 3 ATR; aynı mumda ikisi de görülürse STOP sayılır;
strateji çıkış verirse o mumun kapanışında çıkılır; en çok 60 mum; round-trip maliyet (varsayılan %0.1) R cinsinden düşülür. Yalnız uzun (long) yön.
Bu bir geçmiş simülasyonudur; geleceği garanti etmez."""
from __future__ import annotations

import numpy as np

from app.analysis import indicators as I
from app.analysis import strategies as S

MAX_BARS, STOP_ATR, TGT_ATR = 60, 1.5, 3.0


def _params(grid: dict) -> dict:
    return {k: v[len(v) // 2] for k, v in grid.items()}


def simulate(f, sid: str, cost: float = 0.001, params: dict | None = None) -> dict:
    if sid not in S.STRATEGIES:
        raise ValueError("Bilinmeyen strateji")
    name, cat, fn, grid, desc = S.STRATEGIES[sid]
    p = params or _params(grid)
    pos = np.asarray(fn(f, **p), float)
    atr = np.asarray(I.compute_all(f)["atr"], float)
    o, h, l, c = (np.asarray(x, float) for x in (f.o, f.h, f.l, f.c))
    n, trades, i = len(c), [], 1
    while i < n - 2:
        if pos[i] > 0 and pos[i - 1] <= 0 and atr[i] == atr[i] and atr[i] > 0:
            e = i + 1
            entry, risk = o[e], STOP_ATR * atr[i]
            stop, tgt = entry - risk, entry + TGT_ATR * atr[i]
            out, ex, px = "ZAMAN", min(e + MAX_BARS, n - 1), None
            for j in range(e, min(e + MAX_BARS, n - 1) + 1):
                if l[j] <= stop:
                    out, ex, px = "STOP", j, stop
                    break
                if h[j] >= tgt:
                    out, ex, px = "HEDEF", j, tgt
                    break
                if j > e and pos[j] <= 0:
                    out, ex, px = "STRATEJİ ÇIKIŞ", j, c[j]
                    break
            if px is None:
                px = c[ex]
            r = (px - entry) / risk - (cost * entry) / risk
            trades.append({"signal_i": i, "entry_i": e, "exit_i": ex, "t": float(f.t[e]), "entry": float(entry), "stop": float(stop), "target": float(tgt),
                           "exit": float(px), "outcome": out, "r": round(float(r), 3), "bars": ex - e})
            i = ex + 1
        else:
            i += 1
    rs = [t["r"] for t in trades]
    wins = [x for x in rs if x > 0]
    losses = [x for x in rs if x <= 0]
    eq, cur, worst, streak, peak, dd = [], 0.0, 0, 0, 0.0, 0.0
    for x in rs:
        cur += x
        eq.append(round(cur, 3))
        peak, dd = max(peak, cur), max(dd, peak - cur)
        streak = streak + 1 if x <= 0 else 0
        worst = max(worst, streak)
    gl = -sum(losses)
    summ = {"n": len(rs), "win_rate": round(len(wins) / len(rs) * 100, 1) if rs else None, "expectancy_r": round(sum(rs) / len(rs), 3) if rs else None,
            "profit_factor": round(sum(wins) / gl, 2) if gl > 0 else None, "total_r": round(sum(rs), 2), "max_dd_r": round(dd, 2), "loss_streak": worst,
            "by_outcome": {k: sum(1 for t in trades if t["outcome"] == k) for k in ("HEDEF", "STOP", "STRATEJİ ÇIKIŞ", "ZAMAN")}}
    warn = []
    if len(rs) < 30:
        warn.append(f"Yalnız {len(rs)} işlem var; istatistik güvenilir değil (en az 30-100 gerekir).")
    if rs and sum(rs) / len(rs) <= 0:
        warn.append("Beklenen değer ≤ 0: bu strateji bu veride maliyetleri çıkarınca kazandırmıyor.")
    return {"strategy": {"id": sid, "name": name, "category": cat, "desc": desc, "params": p}, "summary": summ, "equity_r": eq, "trades": trades, "warnings": warn,
            "assumptions": f"Giriş: sonraki mum açılışı · stop {STOP_ATR} ATR · hedef {TGT_ATR} ATR · en çok {MAX_BARS} mum · maliyet %{cost * 100:.2f} · yalnız long · aynı mumda stop+hedef = STOP"}


def window(f, trade: dict, before: int = 25, after: int = 8) -> dict:
    a, b = max(0, trade["entry_i"] - before), min(len(f.c), trade["exit_i"] + after + 1)
    cut = lambda x: [round(float(v), 6) for v in x[a:b]]  # noqa: E731
    return {"t": [float(v) for v in f.t[a:b]], "o": cut(f.o), "h": cut(f.h), "l": cut(f.l), "c": cut(f.c), "entry_k": trade["entry_i"] - a, "exit_k": trade["exit_i"] - a,
            "entry": trade["entry"], "stop": trade["stop"], "target": trade["target"], "exit": trade["exit"], "outcome": trade["outcome"], "r": trade["r"]}
