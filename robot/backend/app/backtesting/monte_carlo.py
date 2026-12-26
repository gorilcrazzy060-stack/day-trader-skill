from __future__ import annotations

import numpy as np


def trade_bootstrap(trades: list[dict], n_sims: int = 2000, seed: int = 7, dd_limit: float = 20.0) -> dict:
    rets = np.array([t["pnl"] / t["equity_before"] for t in trades if t.get("equity_before")])
    if len(rets) < 10:
        return {"ok": False, "note": f"Monte Carlo için en az 10 işlem gerekir (mevcut {len(rets)})."}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(rets), size=(n_sims, len(rets)))
    paths = np.cumprod(1 + rets[idx], axis=1)
    final = paths[:, -1] - 1
    peak = np.maximum.accumulate(np.concatenate([np.ones((n_sims, 1)), paths], axis=1), axis=1)
    dd = ((peak[:, 1:] - paths) / peak[:, 1:]).max(axis=1) * 100
    q = lambda a, p: float(np.percentile(a, p))
    return {"ok": True, "n_trades": int(len(rets)), "n_sims": n_sims, "final_return_pct": {"p5": q(final, 5) * 100, "p50": q(final, 50) * 100, "p95": q(final, 95) * 100},
            "max_drawdown_pct": {"p50": q(dd, 50), "p95": q(dd, 95)}, "prob_loss_pct": float((final < 0).mean() * 100),
            "prob_drawdown_over_limit_pct": float((dd > dd_limit).mean() * 100), "dd_limit": dd_limit,
            "note": "İşlem sırası rastgele karıştırılarak (bootstrap) elde edilen dağılım; gerçek gelecek performansı garanti etmez."}
