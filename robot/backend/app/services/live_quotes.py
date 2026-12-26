"""Anlık fiyat katmanı: Finnhub /quote (ABD hisseleri) + Twelve Data /quote (altın, gümüş, döviz; anahtar varsa).
Fiyat zaman damgası = BORSANIN verdiği zaman (seans kapalıyken eski görünür, canlıymış gibi gösterilmez).
Ücretsiz kota: Finnhub 60 istek/dk, Twelve Data 8 kredi/dk -> aralıklar buna göre sınırlı. Hata olursa yutmaz, durumda gösterir."""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request

from app.markets.registry import MARKETS

FH_PRIMARY = ("AMD", "NVDA")          # 3 sn'de bir (40 istek/dk)
FH_SECONDARY = ("TSM", "ASML", "AVGO", "MU", "ARM", "INTC")  # sırayla, 5 sn'de bir sembol (12 istek/dk)
TD_FX = ("XAUUSD", "XAGUSD", "EURUSD", "GBPUSD", "USDJPY", "USDTRY")


def parse_finnhub_quote(p: dict) -> tuple[float, float | None, float] | None:
    """-> (fiyat, günlük_%, borsa_zamanı) ; c=0/yok => None."""
    if not isinstance(p, dict) or not p.get("c") or not p.get("t"):
        return None
    return float(p["c"]), (float(p["dp"]) if p.get("dp") is not None else None), float(p["t"])


def parse_twelve_quotes(payload: dict) -> dict[str, tuple[float, float | None, float, bool]]:
    """Toplu ve tekil yanıt -> {'XAU/USD': (fiyat, %, zaman, seans_açık)}. Hatalı sembolleri atlar."""
    items = payload if all(isinstance(v, dict) for v in payload.values()) and "symbol" not in payload else {payload.get("symbol", "?"): payload}
    out = {}
    for sym, r in items.items():
        try:
            if r.get("status") == "error" or r.get("close") in (None, ""):
                continue
            out[r.get("symbol", sym)] = (float(r["close"]), float(r["percent_change"]) if r.get("percent_change") not in (None, "") else None,
                                         float(r.get("timestamp") or time.time()), bool(r.get("is_market_open", True)))
        except (TypeError, ValueError):
            continue
    return out


def td_symbol(sym: str) -> str:
    return f"{sym[:3]}/{sym[3:]}"


def _get(url: str, timeout: float = 5.0) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "GlobalAITrading/0.3"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (sabit https adresleri)
        return json.loads(r.read().decode("utf-8", "replace"))


class LiveQuotes:
    def __init__(self, ticker) -> None:
        self.ticker = ticker
        self.status = {"finnhub": {"ok": None, "err": None, "ts": None, "n": 0}, "twelvedata": {"ok": None, "err": None, "ts": None, "n": 0}, "running": False}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._sec_i = 0
        self._next = {"fh1": 0.0, "fh2": 0.0, "td": 0.0}
        self._backoff = {"finnhub": 0.0, "twelvedata": 0.0}

    @staticmethod
    def keys() -> tuple[str, str]:
        return os.environ.get("FINNHUB_API_KEY", "").strip(), os.environ.get("TWELVE_DATA_API_KEY", "").strip()

    def start(self) -> None:
        if os.environ.get("DATA_MODE", "auto").lower() == "simulated" or not any(self.keys()):
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="live-quotes", daemon=True)
        self._thread.start()
        self.status["running"] = True

    def stop(self) -> None:
        self._stop.set()
        self.status["running"] = False

    def _put(self, market: str, sym: str, px: float, chg: float | None, ts: float, src: str) -> None:
        self.ticker.set_priority(f"{market}:{sym}", px, chg, ts, src)

    def _fh(self, syms, key: str) -> None:
        if time.time() < self._backoff["finnhub"]:
            return
        for s in syms:
            try:
                q = parse_finnhub_quote(_get("https://finnhub.io/api/v1/quote?" + urllib.parse.urlencode({"symbol": s, "token": key})))
                if q:
                    self._put("us_equities", s, q[0], q[1], q[2], "finnhub")
                    self.status["finnhub"].update({"ok": True, "err": None, "ts": time.time(), "n": self.status["finnhub"]["n"] + 1})
            except urllib.error.HTTPError as e:
                self.status["finnhub"].update({"ok": False, "err": f"HTTP {e.code}" + (" (kota; 30 sn beklenir)" if e.code == 429 else " (anahtarı kontrol edin)" if e.code in (401, 403) else ""), "ts": time.time()})
                self._backoff["finnhub"] = time.time() + (30 if e.code == 429 else 120)
                return
            except Exception as e:
                self.status["finnhub"].update({"ok": False, "err": str(e)[:100], "ts": time.time()})
                return

    def _td(self, key: str, with_stocks: bool) -> None:
        if time.time() < self._backoff["twelvedata"]:
            return
        have = {i.symbol for m in MARKETS.values() for i in m.instruments}
        fx = [s for s in TD_FX if s in have]
        syms = [td_symbol(s) for s in fx] + (["AMD", "NVDA"] if with_stocks else [])
        if not syms:
            return
        try:
            got = parse_twelve_quotes(_get("https://api.twelvedata.com/quote?" + urllib.parse.urlencode({"symbol": ",".join(syms), "apikey": key}), 8))
            for k, (px, chg, ts, _open) in got.items():
                if "/" in k:
                    self._put("forex", k.replace("/", ""), px, chg, ts, "twelvedata")
                else:
                    self._put("us_equities", k, px, chg, ts, "twelvedata")
            self.status["twelvedata"].update({"ok": bool(got), "err": None if got else "yanıt boş/kapsam dışı", "ts": time.time(), "n": self.status["twelvedata"]["n"] + len(got)})
        except urllib.error.HTTPError as e:
            self.status["twelvedata"].update({"ok": False, "err": f"HTTP {e.code}", "ts": time.time()})
            self._backoff["twelvedata"] = time.time() + 60
        except Exception as e:
            self.status["twelvedata"].update({"ok": False, "err": str(e)[:100], "ts": time.time()})

    def cycle(self, now: float | None = None) -> None:
        now = now or time.time()
        fh, td = self.keys()
        if fh:
            if now >= self._next["fh1"]:
                self._next["fh1"] = now + 3.0 * len(FH_PRIMARY) / 2  # her sembol ~3 sn'de bir yenilenir
                self._fh(FH_PRIMARY, fh)
            if now >= self._next["fh2"]:
                self._next["fh2"] = now + 5.0
                self._fh((FH_SECONDARY[self._sec_i % len(FH_SECONDARY)],), fh)
                self._sec_i += 1
        if td and now >= self._next["td"]:
            self._next["td"] = now + 62.0  # 8 kredi/dk sınırı: tek toplu istek
            self._td(td, with_stocks=not fh)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.cycle()
            except Exception as e:
                self.status["finnhub"]["err"] = f"döngü: {e}"[:100]
            self._stop.wait(0.5)


_Q: LiveQuotes | None = None


def get_quotes(ticker=None) -> LiveQuotes:
    global _Q
    if _Q is None:
        from app.services import ticker as tk
        _Q = LiveQuotes(ticker or tk.get_ticker())
    return _Q
