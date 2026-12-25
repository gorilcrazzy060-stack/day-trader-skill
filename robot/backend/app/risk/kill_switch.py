"""Kill Switch (rule 7): halts NEW entries when tripped. Trips automatically on daily-loss / drawdown limits,
or manually by the user. Only a human can reset it."""
from __future__ import annotations

import time

from app.core import runtime
from app.storage.docstore import DocStore


def status(store: DocStore) -> dict:
    return store.get("kill", "main") or {"active": False, "reason": "", "tripped_ts": None, "by": None}


def trip(store: DocStore, reason: str, by: str = "system") -> dict:
    with store.lock:
        cur = status(store)
        if cur["active"]:
            return cur
        doc = {"active": True, "reason": reason, "tripped_ts": time.time(), "by": by}
        store.put("kill", "main", doc)
        return doc


def reset(store: DocStore, account_view: dict, by: str) -> dict:
    cfg = runtime.CFG
    if account_view["day_pnl_pct"] <= -cfg.max_daily_loss_pct or account_view["drawdown_pct"] >= cfg.max_drawdown_pct:
        raise ValueError("Zarar/düşüş limiti hâlâ aşılmış durumda; sıfırlamak sistemi hemen yeniden durdurur. "
                         "Limitler normale dönünce (ertesi gün veya hesap sıfırlama ile) tekrar deneyin.")
    with store.lock:
        doc = {"active": False, "reason": "", "tripped_ts": None, "by": by, "reset_ts": time.time()}
        store.put("kill", "main", doc)
        return doc


def evaluate(store: DocStore, account_view: dict) -> dict | None:
    """Auto-trip on limit breach. Returns the new state if it tripped now."""
    cfg = runtime.CFG
    if status(store)["active"]:
        return None
    if account_view["day_pnl_pct"] <= -cfg.max_daily_loss_pct:
        return trip(store, f"Günlük zarar limiti aşıldı (%{account_view['day_pnl_pct']:.2f} ≤ -%{cfg.max_daily_loss_pct})")
    if account_view["drawdown_pct"] >= cfg.max_drawdown_pct:
        return trip(store, f"Toplam düşüş limiti aşıldı (%{account_view['drawdown_pct']:.2f} ≥ %{cfg.max_drawdown_pct})")
    return None
