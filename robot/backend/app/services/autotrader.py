"""Otomatik paper işlem: yalnızca SİMÜLE hesapta çalışır, gerçek emir göndermez.

Kural: sinyal canlı (taze, simüle olmayan) fiyatla giriş bölgesine girince mevcut onay yolunu (risk kapısı, kill switch,
15 dk tazelik, yeniden analiz) kullanarak paper pozisyon açar. Açık pozisyonlar canlı fiyat stop/hedefe değince kapanır.
"""
from __future__ import annotations

import os
import time

from app.execution import paper_trading
from app.markets.registry import MARKETS

MAX_NEW_PER_CHECK = 2


def enabled(store) -> bool:
    cfg = store.get("auto", "cfg")
    if cfg is None:
        return os.getenv("AUTO_TRADE", "1") not in ("0", "false", "off")
    return bool(cfg.get("enabled"))


def set_enabled(store, on: bool) -> None:
    store.put("auto", "cfg", {"enabled": bool(on), "ts": time.time()})
    log(store, "info", "Otomatik paper işlem " + ("AÇILDI" if on else "KAPATILDI"))


def log(store, kind: str, msg: str) -> None:
    with store.lock:
        d = store.get("auto", "log") or {"items": []}
        d["items"] = ([{"ts": time.time(), "kind": kind, "msg": msg}] + d["items"])[:60]
        store.put("auto", "log", d)
    try:
        from app.services import events
        events.publish("trade", {"kind": kind, "msg": msg, "ts": time.time()})
    except Exception:
        pass


def status(store) -> dict:
    return {"enabled": enabled(store), "mode": "paper", "log": (store.get("auto", "log") or {"items": []})["items"],
            "note": "Gerçek emir gönderilmez; yalnızca simüle hesapta işlem açar/kapatır."}


def _fresh_price(ticks: dict, market: str, symbol: str, max_age: float = 15.0):
    t = ticks.get(f"{market}:{symbol}")
    return t[0] if t and time.time() - t[2] <= max_age else None


def _close_on_live(terminal, ticks: dict) -> int:
    n = 0
    for p in paper_trading.positions(terminal.store, "open"):
        px = _fresh_price(ticks, p["market"], p["symbol"])
        if px is None:
            continue
        long = p["side"] == "long"
        why = "stop-loss (canlı)" if (px <= p["stop"] if long else px >= p["stop"]) else "hedef (canlı)" if (px >= p["target"] if long else px <= p["target"]) else None
        if not why:
            continue
        try:
            c = paper_trading.close_position(terminal.store, p["id"], px, why)
            log(terminal.store, "close", f"{p['symbol']} kapandı: {why}, K/Z {c['pnl']:+.2f}")
            terminal.add_alert("signal", "auto_close", f"{p['symbol']} otomatik kapandı ({why}) K/Z {c['pnl']:+.2f}", p["market"], p["symbol"])
            n += 1
        except ValueError:
            pass
    return n


def check(terminal, ticks: dict, changed: dict) -> int:
    from app.services import robots
    store = terminal.store
    if not enabled(store):
        return 0
    n = _close_on_live(terminal, ticks) + robots.reversal_exits(terminal, ticks)
    return n + robots.entries(terminal, ticks, changed)
