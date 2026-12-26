"""24/7 market monitor: periodically scans every watchlist symbol, persists changed decisions, raises alerts,
evaluates paper exits and the kill switch. Plain thread (works under any ASGI server)."""
from __future__ import annotations

import os
import threading
import time
import traceback

from app.core import runtime
from app.markets.registry import MARKETS, market_status
from app.services import events
from app.services.terminal import Terminal

PERSIST_EVERY = 3600


class Monitor:
    def __init__(self, terminal: Terminal) -> None:
        self.t = terminal
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._run_lock = threading.Lock()
        self.state = {"running": False, "last_scan_ts": None, "last_duration_s": None, "scans": 0, "analyzed": 0, "errors": [], "interval_s": runtime.CFG.monitor_interval_sec}

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="market-monitor", daemon=True)
        self._thread.start()
        self.state["running"] = True

    def stop(self) -> None:
        self._stop.set()
        self.state["running"] = False

    def _loop(self) -> None:
        """Kripto her crypto_fast_sec'te, seansı AÇIK piyasalar her open_scan_sec'te, hepsi her monitor_interval_sec'te taranır."""
        last_full = last_open = 0.0
        fast = max(10, runtime.CFG.crypto_fast_sec)
        open_sec = max(20, int(os.environ.get("OPEN_SCAN_SEC", "60")))
        while not self._stop.is_set():
            try:
                now = time.time()
                if now - last_full >= runtime.CFG.monitor_interval_sec:
                    self.scan_once()
                    last_full = last_open = time.time()
                elif now - last_open >= open_sec:
                    ids = [m for m in MARKETS if m != "crypto" and market_status(m)["open"]] + ["crypto"]
                    self.scan_once(ids)
                    last_open = time.time()
                else:
                    self.scan_once(["crypto"])
            except Exception:
                self.state["errors"] = [traceback.format_exc()[-400:]]
            self._stop.wait(min(fast, runtime.CFG.monitor_interval_sec))

    def _resolve_predictions(self) -> None:
        from app.ai import prediction_tracker
        from app.services.ticker import get_ticker
        tk = get_ticker().ticks
        def px(m, sym):
            t = tk.get(f"{m}:{sym}")
            if t and time.time() - t[2] < 30:
                return t[0]
            lt = self.t.store.get("latest", f"{m}:{sym}")
            return lt.get("price") if lt else None
        prediction_tracker.resolve(self.t.store, px)

    def scan_once(self, only: list[str] | None = None) -> dict:
        if not self._run_lock.acquire(blocking=False):
            return {"skipped": "scan already running"}
        try:
            t0 = time.time()
            n, errs = 0, []
            prices: dict = {}
            for mid, m in MARKETS.items():
                if only and mid not in only:
                    continue
                for ins in m.instruments:
                    cpu0 = time.thread_time()
                    try:
                        rep = self.t.analyze(mid, ins.symbol, None, persist=False)
                        n += 1
                        self._handle(rep)
                        prices[f"{mid}:{ins.symbol}"] = [rep.get("price"), rep.get("change_pct"), rep.get("action"), rep.get("confidence")]
                    except Exception as exc:
                        errs.append(f"{mid}/{ins.symbol}: {type(exc).__name__}: {exc}"[:200])
                    finally:
                        if threading.current_thread() is self._thread:   # elle "Şimdi tara" bekletilmez
                            runtime.breathe(cpu0)
            try:
                self.t.housekeeping()
            except Exception as exc:
                errs.append(f"housekeeping: {exc}"[:200])
            try:
                self._resolve_predictions()
            except Exception:
                pass
            events.publish("scan", {"full": not only, "markets": only or list(MARKETS), "analyzed": n, "duration_s": round(time.time() - t0, 2), "prices": prices})
            self.state.update({"last_scan_ts": time.time(), "last_duration_s": time.time() - t0, "scans": self.state["scans"] + 1, "analyzed": n, "errors": errs[:10]})
            return dict(self.state)
        finally:
            self._run_lock.release()

    def _handle(self, rep: dict) -> None:
        key = f"{rep['market']}:{rep['symbol']}"
        prev = self.t.store.get("latest", key)
        changed = (not prev) or prev.get("action") != rep.get("action") or prev.get("bias") != rep.get("bias") or time.time() - (prev.get("created_ts") or 0) > PERSIST_EVERY
        if changed:
            self.t._persist(rep)
        if prev and prev.get("action") != rep.get("action") and rep.get("action") in ("BUY", "SELL", "EXIT"):
            self.t.add_alert("signal", "signal", f"{rep['symbol']} ({rep['name']}): {rep['action_label']} sinyali — güven %{rep['confidence'] * 100:.0f}"
                             + (" [SİMÜLASYON verisi]" if rep["data"].get("is_simulated") else ""), rep["market"], rep["symbol"], dedup=f"sig:{key}:{rep['action']}", ttl=3600)
        if rep.get("manipulation", {}).get("alarm"):
            self.t.add_alert("warn", "manipulation", f"{rep['symbol']}: manipülasyon alarmı — " + "; ".join(f["text"] for f in rep["manipulation"]["findings"][:2]), rep["market"], rep["symbol"], dedup=f"manip:{key}")
        d = rep.get("data", {})
        if rep.get("ok") and d.get("market_open") and not d.get("fresh"):
            self.t.add_alert("warn", "stale", f"{rep['symbol']}: veri eski, sinyal üretimi durduruldu — {d.get('freshness_note')}", rep["market"], rep["symbol"], dedup=f"stale:{key}", ttl=3600)
        if not rep.get("ok"):
            self.t.add_alert("warn", "no_data", f"{rep['symbol']}: {rep.get('error')}", rep["market"], rep["symbol"], dedup=f"nodata:{key}", ttl=3600)
