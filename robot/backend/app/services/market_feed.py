"""Unified candle access: live provider -> (optional) simulated fallback, with caching and a circuit breaker.

DATA_MODE=live       : only real feeds; failures raise FeedError (decisions become NO_TRADE).
DATA_MODE=simulated  : only the simulator (demo / offline / tests).
DATA_MODE=auto       : try live first, fall back to the simulator. Every Frame carries `source` and
                       `is_simulated`, so the UI and the auditor always know what they are looking at.
"""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from app.core import runtime
from app.core.resample import drop_forming, resample
from app.core.types import Frame
from app.markets.registry import MACRO_REFS, MARKETS, get_instrument
from app.providers import live, simulated


class FeedError(RuntimeError):
    pass


_LOCK = threading.Lock()
_CACHE: dict[tuple, tuple[float, Frame]] = {}
_FAIL_UNTIL: dict[str, float] = {}
TTL = {"15m": 60, "1h": 120, "4h": 300, "1d": 600}
BREAKER_SEC = 90
_LAST_ERRORS: dict[str, str] = {}


def clear_cache() -> None:
    with _LOCK:
        _CACHE.clear()
        _FAIL_UNTIL.clear()


def peek(market: str, symbol: str) -> Frame | None:
    """Bellekteki en kısa vadeli mum seti; ağ isteği yapmaz."""
    from app.core import runtime as rt
    with _LOCK:
        for tf in ("15m", "1h", "4h", "1d"):
            hit = _CACHE.get((market, symbol, tf, rt.CFG.data_mode))
            if hit:
                return hit[1]
    return None


def feed_errors() -> dict:
    return dict(_LAST_ERRORS)


_LIVE_LAST: dict[tuple, Frame] = {}   # son başarılı GERÇEK mum seti (sağlayıcı geçici düşerse simülasyon yerine bu gösterilir)


def _yahoo_step(market: str, symbol: str, ysym: str, tf: str, venue: str) -> Frame:
    if _FAIL_UNTIL.get("yahoo", 0) > time.time():
        raise live.LiveFeedError(f"Yahoo devre kesici açık ({_LAST_ERRORS.get('yahoo', '?')[:90]})")
    try:
        if tf == "4h":  # Yahoo'da 4s yok: 1s'ten türet
            f = live.fetch_yahoo(market, symbol, ysym, "1h", venue)
            f = drop_forming(resample(f, "4h", venue), venue)
        else:
            f = live.fetch_yahoo(market, symbol, ysym, tf, venue)
        _LAST_ERRORS.pop("yahoo", None)
        return f
    except Exception as exc:
        st = getattr(exc, "status", None)
        if st in (404, 400, 422) or "boş veri" in str(exc) or "veri yok" in str(exc).lower():
            raise   # sembole özgü hata (bulunamadı/boş): Yahoo'nun TAMAMINI kapatma, yalnız bu sembol başarısız sayılır
        _LAST_ERRORS["yahoo"] = f"{type(exc).__name__}: {exc}"[:200]
        _FAIL_UNTIL["yahoo"] = time.time() + BREAKER_SEC
        raise


def _live_frame(market: str, symbol: str, timeframe: str, limit: int) -> Frame:
    if market == "crypto":
        ins = get_instrument(market, symbol)
        try:
            return live.fetch_binance(market, symbol, ins.binance, timeframe, max(limit, 400))
        except live.LiveFeedError as exc:
            try:
                return live.fetch_kraken(market, symbol, ins.binance, timeframe)
            except Exception as exc2:
                raise live.LiveFeedError(f"{exc} | {exc2}") from exc
    if market == "macro":
        ysym = next(v[0] for v in MACRO_REFS.values() if v[0] == symbol)
        venue = next(v[1] for v in MACRO_REFS.values() if v[0] == symbol)
    else:
        ins = get_instrument(market, symbol)
        ysym, venue = ins.yahoo, ins.venue
    from app.providers import keyed
    errs: list[str] = []
    steps = (list(keyed.CHAINS.get(market, [])) if market != "macro" else []) + [("yahoo", lambda *a: _yahoo_step(market, symbol, ysym, timeframe, venue))] \
        + list(keyed.LAST_RESORT.get(market, []))
    for name, fn in steps:   # anahtarlı sağlayıcılar → Yahoo → Stooq; her biri bağımsız, biri düşünce sıradaki denenir
        try:
            f = fn(market, symbol, ysym, timeframe, venue)
            _LAST_ERRORS.pop(name, None)
            return f
        except Exception as exc:
            msg = f"{type(exc).__name__}: {exc}"[:200]
            if "ayarlı değil" in msg or "kapsam dışı" in msg or "yalnız ABD" in msg:   # yapılandırma/kapsam: hata değil, sıradakine geç
                continue
            errs.append(f"{name}: {msg[:90]}")
            if name != "yahoo":
                _LAST_ERRORS[name] = msg
    raise live.LiveFeedError(" | ".join(errs) or "sağlayıcı yok")


def get_frame(market: str, symbol: str, timeframe: str, limit: int = 500, now: datetime | None = None, allow_sim: bool = False) -> Frame:
    """Gerçek veri önceliklidir. Simülasyon YALNIZCA DATA_MODE=simulated iken (veya allow_sim=True + DATA_MODE=auto) kullanılır;
    canlı kaynak geçici düşerse son gerçek mum seti 'eski veri' notuyla gösterilir, sahte veri üretilmez."""
    mode = runtime.CFG.data_mode
    now = now or datetime.now(timezone.utc)
    key = (market, symbol, timeframe, mode)
    ttl = TTL.get(timeframe, 120)
    if market == "crypto" and mode != "simulated":
        ttl = 15
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and time.time() - hit[0] < ttl:
            return hit[1].tail(limit)
    frame: Frame | None = None
    err = ""
    if mode in ("live", "auto"):
        bkey = f"{market}:{symbol}:{timeframe}"
        if _FAIL_UNTIL.get(bkey, 0) > time.time():
            err = _LAST_ERRORS.get(bkey, "kısa süre önce başarısız")
        else:
            try:
                frame = _live_frame(market, symbol, timeframe, limit)
                _LIVE_LAST[key] = frame
            except Exception as exc:
                err = f"{type(exc).__name__}: {exc}"[:300]
                _LAST_ERRORS[bkey] = err
                _FAIL_UNTIL[bkey] = time.time() + 45
                if market == "crypto":
                    _LAST_ERRORS["binance"] = err[:200]
    if frame is None and key in _LIVE_LAST:
        frame = _LIVE_LAST[key]
        frame.delayed = True
        frame.note = f"Son alınan GERÇEK veri (yenilenemedi: {err[:110]})"
    if frame is None:
        if mode == "simulated" or (mode == "auto" and allow_sim):
            frame = simulated.get_frame(market, symbol, timeframe, 1500, now)
            if err:
                frame.note = f"SİMÜLASYON (canlı veri alınamadı: {err[:120]})"
        else:
            raise FeedError(f"Canlı veri alınamadı: {err or 'bilinmeyen hata'}")
    with _LOCK:
        _CACHE[key] = (time.time(), frame)
    return frame.tail(limit)


def macro_frame(key: str, timeframe: str = "1d", limit: int = 300) -> Frame:
    sym = MACRO_REFS[key][0]
    return get_frame("macro", sym, timeframe, limit)
