"""Sürekli çok-vadeli tarama: tüm piyasalar × (kısa 15d, orta 1s, uzun 1g). Hiç durmadan döner.

Analiz bellekte tutulur (veritabanına yazılmaz); canlı fiyat ticker'dan eklenir. Yalnız kapanmış mumlarla analiz edilir.
Seansı kapalı piyasalarda kısa/orta vade taranmaz (bayat veri), yalnız uzun vade seyrek taranır.
"""
from __future__ import annotations

import threading
import time

from app.core import runtime
from app.markets.registry import MARKETS, venue_is_open
from app.services import signal_watch as sw

HORIZONS = (("15m", "Kısa"), ("1h", "Orta"), ("1d", "Uzun"))
_MAX_CHANGES = 60


def _tier(rep: dict) -> str:
    if rep.get("action") in ("BUY", "SELL"):
        return "confirmed"
    if rep.get("bias") in ("BUY", "SELL") and (rep.get("confidence") or 0) >= 0.35 and rep.get("plan"):
        return "candidate"
    return "wait"


def summarize(rep: dict) -> dict:
    p = rep.get("plan") or None
    why = (rep.get("blockers") or [""])[0] if _tier(rep) != "confirmed" else "Tüm kapılar geçti"
    return {"bias": rep.get("bias", "HOLD"), "tier": _tier(rep), "conf": round(float(rep.get("confidence") or 0), 3), "score": round(float(rep.get("score") or 0), 3),
            "price": rep.get("price"), "why": str(why)[:120], "ts": time.time(),
            "plan": {k: p[k] for k in ("side", "entry", "stop", "target", "atr", "net_rr") if k in p} if p else None}


class HorizonScanner:
    def __init__(self, terminal, ticker=None) -> None:
        self.t, self.ticker = terminal, ticker
        self.rows: dict[str, dict] = {}
        self.changes: list[dict] = []
        self.status = {"running": False, "cycles": 0, "last_cycle_s": None, "analyzed": 0, "errors": 0}
        self._stop = threading.Event()
        self._th: threading.Thread | None = None

    def start(self) -> None:
        if self._th and self._th.is_alive():
            return
        self._stop.clear()
        self._th = threading.Thread(target=self._loop, name="horizon", daemon=True)
        self._th.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        self.status["running"] = True
        while not self._stop.is_set():
            t0 = time.time()
            try:
                self.cycle(full=(self.status["cycles"] % 6 == 0))
            except Exception:
                self.status["errors"] += 1
            self.status["cycles"] += 1
            self.status["last_cycle_s"] = round(time.time() - t0, 1)
            self._stop.wait(max(1.0, 5.0 - (time.time() - t0)))
        self.status["running"] = False

    def cycle(self, full: bool = False) -> int:
        n = 0
        for mid, m in MARKETS.items():
            for ins in m.instruments:
                if self._stop.is_set():
                    return n
                open_ = venue_is_open(ins.venue)
                key = f"{mid}:{ins.symbol}"
                row = self.rows.setdefault(key, {"market": mid, "market_name": m.name, "symbol": ins.symbol, "name": ins.name, "h": {}})
                row["open"] = open_
                for tf, _ in HORIZONS:
                    if not open_ and tf != "1d":
                        continue
                    if tf == "1d" and not (open_ or full):
                        continue
                    cpu0 = time.thread_time()
                    try:
                        rep = self.t.analyze(mid, ins.symbol, tf, persist=False)
                    except Exception:
                        self.status["errors"] += 1
                        continue
                    finally:
                        runtime.breathe(cpu0)
                    if not rep.get("ok"):
                        continue
                    new = summarize(rep)
                    old = row["h"].get(tf)
                    if old and (old["bias"], old["tier"]) != (new["bias"], new["tier"]) and "wait" != new["tier"]:
                        self.changes.insert(0, {"ts": time.time(), "market": mid, "symbol": ins.symbol, "tf": tf, "from": f"{old['bias']}/{old['tier']}", "to": f"{new['bias']}/{new['tier']}"})
                        del self.changes[_MAX_CHANGES:]
                    row["h"][tf] = new
                    n += 1
        self.status["analyzed"] = n
        return n

    def snapshot(self, market: str | None = None, tier: str | None = None) -> dict:
        ticks = getattr(self.ticker, "ticks", {}) if self.ticker else {}
        out = []
        for key, r in self.rows.items():
            if market and r["market"] != market:
                continue
            tk = ticks.get(key)
            live = tk[0] if tk and time.time() - tk[2] <= 30 else None
            hs = {}
            for tf, s in r["h"].items():
                d = dict(s)
                px = live if live is not None else s.get("price")
                d["state"] = sw.state_of(s["plan"], px) if s.get("plan") and px and s["tier"] != "wait" else None
                hs[tf] = d
            best = max(hs.values(), key=lambda d: ({"confirmed": 2, "candidate": 1, "wait": 0}[d["tier"]], d["conf"]), default=None)
            if tier and not any(d["tier"] == tier for d in hs.values()):
                continue
            out.append({**{k: r[k] for k in ("market", "market_name", "symbol", "name", "open")}, "live": live, "chg": tk[1] if tk else None,
                        "price": live if live is not None else (best or {}).get("price"), "h": hs, "rank": (best or {}).get("conf", 0) + (1 if best and best["tier"] == "confirmed" else 0)})
        out.sort(key=lambda x: -x["rank"])
        return {"rows": out, "changes": self.changes[:30], "status": self.status, "ts": time.time()}


_HS: HorizonScanner | None = None


def get_scanner() -> HorizonScanner:
    global _HS
    if _HS is None:
        from app.services.terminal import get_terminal
        from app.services import ticker
        _HS = HorizonScanner(get_terminal(), ticker.get_ticker())
    return _HS
