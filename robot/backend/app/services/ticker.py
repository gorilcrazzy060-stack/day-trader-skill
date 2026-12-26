"""Saniyelik canlı fiyat katmanı (yalnızca AÇIK seanstaki ürünler).

- Kripto: Binance halka açık toplu uçları (/ticker/price her TICK_SEC sn, /ticker/24hr her 15 sn) — tek istekle tüm semboller.
- Hisse/FX/emtia/endeks (Yahoo, resmî değil, gecikmeli): toplu 'spark' ucu her YAHOO_TICK_SEC sn, yalnızca seansı açık olanlar.
- SİMÜLASYON modunda tick üretilmez (sahte canlı fiyat yok).
Bu katman yalnızca fiyatı günceller. Formasyon/karar analizi KAPANMIŞ mumlar üzerinden yapılır (yeniden boyama yok).
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
from datetime import datetime, timezone

from app.core import runtime
from app.markets.registry import MARKETS, venue_is_open
from app.providers import live
from app.providers.live import BINANCE_HOSTS, LiveFeedError, _http_get
from app.services import events

TICK_SEC = max(1.0, float(os.environ.get("TICK_SEC", "1")))
YAHOO_TICK_SEC = max(3.0, float(os.environ.get("YAHOO_TICK_SEC", "5")))
CHUNK = 20


def parse_binance_prices(raw: list) -> dict[str, float]:
    return {r["symbol"]: float(r["price"]) for r in raw if "symbol" in r and "price" in r}


def parse_binance_24h(raw: list) -> dict[str, float]:
    """24 saatlik % değişim. MINI yanıtında hazır yüzde yoktur; açılış ve son fiyattan hesaplanır."""
    out = {}
    for r in raw:
        if "priceChangePercent" in r:
            out[r["symbol"]] = float(r["priceChangePercent"])
        elif float(r.get("openPrice") or 0) > 0 and r.get("lastPrice"):
            out[r["symbol"]] = (float(r["lastPrice"]) / float(r["openPrice"]) - 1) * 100
    return out


def parse_yahoo_spark(payload: dict) -> dict[str, tuple[float, float | None]]:
    """-> {yahoo_symbol: (son_fiyat, günlük_değişim_%)}. Hem liste hem sözlük biçimini kabul eder."""
    out: dict[str, tuple[float, float | None]] = {}
    sp = payload.get("spark", payload)
    res = sp.get("result") if isinstance(sp, dict) else None
    items = []
    if isinstance(res, list):
        for r in res:
            for resp in (r.get("response") or []):
                items.append((r.get("symbol"), resp.get("meta") or {}, ((resp.get("indicators") or {}).get("quote") or [{}])[0].get("close")))
    elif isinstance(sp, dict):
        for sym, r in sp.items():
            if isinstance(r, dict) and ("close" in r or "chartPreviousClose" in r):
                items.append((sym, r, r.get("close")))
    for sym, meta, closes in items:
        px = meta.get("regularMarketPrice")
        if px is None and closes:
            px = next((c for c in reversed(closes) if c is not None), None)
        prev = meta.get("chartPreviousClose") or meta.get("previousClose")
        if sym and px:
            out[sym] = (float(px), (float(px) / float(prev) - 1) * 100 if prev else None)
    return out


class Ticker:
    def __init__(self) -> None:
        self.ticks: dict[str, list] = {}  # "market:symbol" -> [price, change_pct, ts]
        self.status = {"running": False, "crypto": {"ok": None, "err": None, "ts": None}, "yahoo": {"ok": None, "err": None, "ts": None}, "open_instruments": 0, "cycles": 0}
        self._chg: dict[str, float] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._yahoo_next = 0.0
        self._kraken_next = 0.0
        self._chg_next = 0.0
        self._yahoo_fail_until = 0.0
        self._pri: dict[str, tuple[str, float]] = {}  # anahtar -> (kaynak, geliş zamanı): anahtarlı canlı kaynak öncelikli

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="live-ticker", daemon=True)
        self._thread.start()
        self.status["running"] = True

    def stop(self) -> None:
        self._stop.set()
        self.status["running"] = False

    def _open_map(self) -> dict[str, list[tuple[str, str, str]]]:
        """{'crypto': [(market, symbol, provider_symbol)], 'yahoo': [...]} yalnızca açık seanstakiler."""
        now = datetime.now(timezone.utc)
        out: dict[str, list] = {"crypto": [], "yahoo": []}
        for mid, m in MARKETS.items():
            for ins in m.instruments:
                try:
                    if not venue_is_open(ins.venue, now):
                        continue
                except Exception:
                    continue
                if mid == "crypto" and ins.binance:
                    out["crypto"].append((mid, ins.symbol, ins.binance))
                elif ins.yahoo:
                    out["yahoo"].append((mid, ins.symbol, ins.yahoo))
        return out

    def _binance_get(self, path: str) -> list:
        last = None
        for host in (os.environ.get("BINANCE_BASE") and (os.environ["BINANCE_BASE"],) or BINANCE_HOSTS):
            try:
                return json.loads(_http_get(host + path, timeout=5))
            except Exception as e:
                last = e
        raise LiveFeedError(f"Binance erişilemedi: {last}")

    def _do_crypto(self, items: list, changed: dict) -> None:
        t_req = time.time()
        syms = json.dumps([p for _, _, p in items], separators=(",", ":"))
        q = urllib.parse.quote(syms)
        try:
            prices = parse_binance_prices(self._binance_get(f"/api/v3/ticker/price?symbols={q}"))
            if time.time() >= self._chg_next:
                self._chg.update(parse_binance_24h(self._binance_get(f"/api/v3/ticker/24hr?type=MINI&symbols={q}")))
                self._chg_next = time.time() + 15
            now = time.time()
            for mid, sym, ps in items:
                if ps in prices:
                    self._set(f"{mid}:{sym}", prices[ps], self._chg.get(ps), now, changed)
            self.status["crypto"] = {"ok": True, "err": None, "ts": now}
            self.status["lat_ms"] = int((now - t_req) * 1000)
        except Exception as e:
            self._do_kraken(items, changed, str(e)[:120])

    def _do_kraken(self, items: list, changed: dict, why: str) -> None:
        """Yedek kaynak: Binance yanıt vermezse Kraken (anahtarsız). 24 saatlik % bu uçta yoktur, eldeki değer korunur."""
        if time.time() < self._kraken_next:
            return
        self._kraken_next = time.time() + 5
        try:
            prices = live.kraken_prices([p for _, _, p in items])
            now = time.time()
            for mid, sym, ps in items:
                if ps in prices:
                    self._set(f"{mid}:{sym}", prices[ps], self._chg.get(ps), now, changed)
            self.status["crypto"] = {"ok": True, "err": None, "ts": now, "src": "kraken"}
        except Exception as e:
            self.status["crypto"] = {"ok": False, "err": f"{why} | Kraken: {e}"[:200], "ts": time.time()}

    def _do_yahoo(self, items: list, changed: dict) -> None:
        if time.time() < self._yahoo_fail_until:
            return
        by = {y: (m, s) for m, s, y in items}
        ys = list(by)
        try:
            for i in range(0, len(ys), CHUNK):
                part = ys[i:i + CHUNK]
                url = "https://query1.finance.yahoo.com/v8/finance/spark?range=1d&interval=1m&symbols=" + urllib.parse.quote(",".join(part), safe=",")
                got = parse_yahoo_spark(json.loads(_http_get(url, timeout=6)))
                now = time.time()
                for y, (px, chg) in got.items():
                    if y in by:
                        self._set(f"{by[y][0]}:{by[y][1]}", px, chg, now, changed)
            self.status["yahoo"] = {"ok": True, "err": None, "ts": time.time()}
        except Exception as e:
            self.status["yahoo"] = {"ok": False, "err": str(e)[:160], "ts": time.time()}
            self._yahoo_fail_until = time.time() + 60  # devre kesici: Yahoo'yu boğma

    def set_priority(self, key: str, px: float, chg: float | None, ts: float, src: str) -> None:
        """Anahtarlı kaynak (Finnhub/Twelve Data): ts = borsa zamanı. Yahoo/Binance toplu döngüsü 20 sn boyunca bunu ezmez."""
        old = self.ticks.get(key)
        if chg is None and old:
            chg = old[1]
        self.ticks[key] = [px, chg, ts]
        self._pri[key] = (src, time.time())
        if not old or old[0] != px:
            try:
                events.publish("tick", {"prices": {key: [px, chg, ts]}, "n": 1, "lat_ms": None})
            except Exception:
                pass

    def _set(self, key: str, px: float, chg: float | None, ts: float, changed: dict) -> None:
        pr = self._pri.get(key)
        if pr and time.time() - pr[1] < 20:
            return
        old = self.ticks.get(key)
        if chg is None and old:
            chg = old[1]
        self.ticks[key] = [px, chg, ts]
        if not old or old[0] != px:
            changed[key] = [px, chg, ts]

    def cycle(self) -> dict:
        changed: dict = {}
        mode = runtime.CFG.data_mode
        if mode == "simulated":
            return changed
        om = self._open_map()
        self.status["open_instruments"] = len(om["crypto"]) + len(om["yahoo"])
        if om["crypto"]:
            self._do_crypto(om["crypto"], changed)
        if om["yahoo"] and time.time() >= self._yahoo_next:
            self._yahoo_next = time.time() + YAHOO_TICK_SEC
            self._do_yahoo(om["yahoo"], changed)
        self.status["cycles"] += 1
        try:
            from app.services import lot_desk
            from app.services.terminal import get_terminal
            lot_desk.check(get_terminal(), self.ticks)
        except Exception as e:
            self.status["lot_err"] = str(e)[:120]
        if changed:
            events.publish("tick", {"prices": changed, "n": len(changed), "lat_ms": self.status.get("lat_ms")})
            try:
                from app.services import signal_watch
                from app.services.terminal import get_terminal
                self.status["alerts_fired"] = self.status.get("alerts_fired", 0) + signal_watch.check(get_terminal(), self.ticks, changed)
                from app.services import autotrader
                self.status["auto_actions"] = self.status.get("auto_actions", 0) + autotrader.check(get_terminal(), self.ticks, changed)
            except Exception as e:
                self.status["watch_err"] = str(e)[:120]
        return changed

    def _loop(self) -> None:
        while not self._stop.is_set():
            t0 = time.time()
            try:
                self.cycle()
            except Exception as e:
                self.status["crypto"]["err"] = f"döngü hatası: {e}"[:160]
            self._stop.wait(max(0.2, (3.0 if runtime.light() else TICK_SEC) - (time.time() - t0)))

    def snapshot(self) -> dict:
        return {"ticks": self.ticks, "status": self.status, "tick_sec": TICK_SEC, "yahoo_tick_sec": YAHOO_TICK_SEC, "mode": runtime.CFG.data_mode}


_T: Ticker | None = None


def get_ticker() -> Ticker:
    global _T
    if _T is None:
        _T = Ticker()
    return _T
