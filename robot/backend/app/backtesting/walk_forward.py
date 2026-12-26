"""Walk-forward validation: parameters are chosen ONLY on past data (expanding train window) and judged on the next unseen block."""
from __future__ import annotations

import itertools

from app.backtesting import backtest_engine as be
from app.core.types import Frame
from app.markets.registry import MarketDef

GRID = {"entry_th": [0.2, 0.3, 0.4], "stop_atr": [1.5, 2.0, 3.0]}


def _objective(m: dict) -> float:
    if m.get("trades", 0) < 5:
        return float("-inf")
    pf = m.get("profit_factor") or 0.0
    return min(pf, 5.0) + 0.1 * (m.get("sharpe") or 0.0)


def run(f: Frame, mdef: MarketDef, base: dict | None = None, folds: int = 4) -> dict:
    sc_ind = be.score_series(f)  # causal: safe to reuse across slices
    n = len(f)
    warm = (base or {}).get("warmup", be.DEFAULTS["warmup"])
    span = n - warm - 1
    if span < folds * 120:
        return {"ok": False, "note": f"Walk-forward için yeterli veri yok ({n} mum)."}
    block = span // (folds + 1)
    rows = []
    combos = [dict(zip(GRID, v)) for v in itertools.product(*GRID.values())]
    for k in range(1, folds + 1):
        test_start = warm + 1 + k * block
        test_end = n if k == folds else test_start + block
        train_f = f.upto(test_start)
        best, best_obj, best_m = None, float("-inf"), None
        for c in combos:
            r = be.run(train_f, mdef, {**(base or {}), **c}, pre=sc_ind)
            o = _objective(r["metrics"])
            if o > best_obj:
                best, best_obj, best_m = c, o, r["metrics"]
        if best is None:
            best, best_m = combos[0], be.run(train_f, mdef, {**(base or {}), **combos[0]}, pre=sc_ind)["metrics"]
        test = be.run(f.upto(test_end), mdef, {**(base or {}), **best}, start=test_start, pre=sc_ind)
        rows.append({"fold": k, "params": best, "train_trades": best_m.get("trades"), "train_sharpe": best_m.get("sharpe"),
                     "train_return_pct": best_m.get("total_return_pct"), "test_trades": test["metrics"].get("trades"),
                     "test_return_pct": test["metrics"].get("total_return_pct"), "test_sharpe": test["metrics"].get("sharpe"),
                     "test_max_dd_pct": test["metrics"].get("max_drawdown_pct"), "test_buy_hold_pct": test["metrics"].get("buy_hold_return_pct")})
    oos = [r["test_return_pct"] for r in rows if r["test_return_pct"] is not None]
    is_sh = [r["train_sharpe"] for r in rows if r["train_sharpe"] is not None]
    oos_sh = [r["test_sharpe"] for r in rows if r["test_sharpe"] is not None]
    summary = {"folds_profitable": sum(1 for x in oos if x > 0), "folds": len(rows), "mean_oos_return_pct": sum(oos) / len(oos) if oos else None,
               "mean_train_sharpe": sum(is_sh) / len(is_sh) if is_sh else None, "mean_test_sharpe": sum(oos_sh) / len(oos_sh) if oos_sh else None}
    warn = None
    if summary["mean_train_sharpe"] and summary["mean_train_sharpe"] > 0 and (summary["mean_test_sharpe"] or 0) < 0.5 * summary["mean_train_sharpe"]:
        warn = "Örneklem içi performans, görülmemiş (test) dönemlerde belirgin şekilde düşüyor: aşırı uyum (overfitting) riski."
    return {"ok": True, "folds": rows, "summary": summary, "overfit_warning": warn,
            "note": "Parametreler her katmanda yalnızca geçmiş veriyle seçildi; test blokları görülmemiş veridir."}
