"""AI 6 — Risk (non-directional): rates how dangerous the environment is, independent of direction."""
from __future__ import annotations

from app.core.types import EngineSignal


def analyze(regime: dict, liq: dict, manip: dict, vol_pct: float, atr_pct: float, account: dict | None) -> EngineSignal:
    lvl = 0.30 * vol_pct
    lvl += {"crisis": 0.30, "high_vol": 0.22, "range": 0.05, "trend_up": 0.0, "trend_down": 0.08}.get(regime["id"], 0.05)
    lvl += 0.20 * (1 - liq.get("score", 0.5))
    lvl += {"high": 0.25, "watch": 0.10}.get(manip.get("level"), 0.0)
    if account and account.get("drawdown_pct", 0) > 0:
        lvl += min(0.15, account["drawdown_pct"] / 100 * 1.5)
    lvl = float(min(1.0, lvl))
    label = "Düşük" if lvl < 0.3 else "Orta" if lvl < 0.55 else "Yüksek" if lvl < 0.75 else "Aşırı"
    ev = [f"Volatilite yüzdelik dilimi %{vol_pct * 100:.0f}", f"Rejim: {regime['label']}",
          f"Likidite skoru {liq.get('score', 0):.2f}, tahmini spread {liq.get('spread_bps', 0):.1f} bp",
          f"Manipülasyon seviyesi: {manip.get('level')}", f"Ortalama mum aralığı (ATR) fiyatın %{atr_pct * 100:.2f}'si"]
    return EngineSignal("risk", "AI 6 · Risk", None, 0.8, f"Ortam riski: {label} ({lvl:.2f})", ev, ["ohlcv"], directional=False,
                        metrics={"risk_level": lvl, "risk_label": label})
