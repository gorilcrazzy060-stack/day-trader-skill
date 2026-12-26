"""Geniş tarayıcı: kayıtlı tüm piyasalardaki enstrümanları günlük mumlarla tarar; hacim patlaması, kırılım, aşırı satım, güçlü trend, gap ve volatilite filtreleri.
Veri alınamayan semboller 'failed' olarak raporlanır; hiçbir değer uydurulmaz. Yatırım tavsiyesi değildir."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from app.core import runtime
from app.analysis import indicators as I
from app.markets.registry import EXTRA, MARKETS
from app.services import market_feed as feed

PRESETS = {
    "breakout": ("Kırılım", "20 günlük zirveyi hacimle aşanlar"),
    "volume": ("Hacim patlaması", "Hacmi 20 günlük ortalamanın 2 katı+"),
    "oversold": ("Aşırı satım", "RSI(14) ≤ 30 — dönüş adayı, düşen bıçak riski var"),
    "trend": ("Güçlü trend", "Fiyat > EMA50 > EMA200 ve ADX ≥ 25"),
    "gap": ("Gap (açılış boşluğu)", "Önceki kapanışa göre |%2|+ boşluk"),
    "volatile": ("Yüksek volatilite", "ATR/fiyat en yüksekler"),
    "high52": ("52 hafta zirvesine yakın", "Son 252 günün zirvesinin %3'ü içinde"),
}


def _num(x):
    x = float(x)
    return x if x == x else None


def metrics(market: str, ins, f) -> dict | None:
    n = len(f.c)
    if n < 60:
        return None
    ind = I.compute_all(f)
    c, h, l, o, v = (np.asarray(x, float) for x in (f.c, f.h, f.l, f.o, f.v))
    vol = None
    if v[-1] > 0 and np.nanmean(v[-21:-1]) > 0:
        vol = float(v[-1] / np.nanmean(v[-21:-1]))
    rsi, adx, atr = _num(ind["rsi"][-1]), _num(ind["adx"][-1]), _num(ind["atr"][-1])
    e50, e200 = _num(ind["ema50"][-1]), _num(ind["ema200"][-1])
    hi20, lo20, hi252 = float(np.nanmax(h[-21:-1])), float(np.nanmin(l[-21:-1])), float(np.nanmax(h[-252:]))
    gap = float(o[-1] / c[-2] - 1) * 100 if c[-2] else 0.0
    tags = []
    if c[-1] > hi20 and (vol or 0) >= 1.5:
        tags.append("breakout")
    if (vol or 0) >= 2:
        tags.append("volume")
    if rsi is not None and rsi <= 30:
        tags.append("oversold")
    if e50 and e200 and c[-1] > e50 > e200 and (adx or 0) >= 25:
        tags.append("trend")
    if abs(gap) >= 2:
        tags.append("gap")
    if c[-1] >= 0.97 * hi252:
        tags.append("high52")
    return {"market": market, "symbol": ins.symbol, "name": ins.name, "price": float(c[-1]), "chg": float(c[-1] / c[-2] - 1) * 100, "chg5": float(c[-1] / c[-6] - 1) * 100,
            "vol_x": None if vol is None else round(vol, 2), "rsi": None if rsi is None else round(rsi, 1), "adx": None if adx is None else round(adx, 1),
            "atr_pct": None if not atr else round(atr / c[-1] * 100, 2), "gap": round(gap, 2), "below_hi52": round((c[-1] / hi252 - 1) * 100, 1), "tags": tags,
            "broke_down": bool(c[-1] < lo20), "source": f.source, "simulated": bool(f.is_simulated), "delayed": bool(f.delayed)}


_LOCK = threading.Lock()
_ST = {"rows": {}, "failed": {}, "scanning": False, "done": 0, "total": 0, "ts": 0.0, "started": 0.0}


def universe() -> list:
    return [(m, i) for m, md in MARKETS.items() for i in (*md.instruments, *EXTRA.get(m, ()))]


def _one(job):
    m, ins = job
    key = f"{m}:{ins.symbol}"
    cpu0 = time.thread_time()
    try:
        r = metrics(m, ins, feed.get_frame(m, ins.symbol, "1d", 400))
        return key, r, None
    except Exception as exc:  # noqa: BLE001 - tek sembol taramayı bozmasın
        return key, None, f"{type(exc).__name__}: {str(exc)[:80]}"
    finally:
        runtime.breathe(cpu0, .03)


def _run():
    jobs = universe()
    with _LOCK:
        _ST.update(scanning=True, done=0, total=len(jobs), started=time.time())
    try:
        with ThreadPoolExecutor(max_workers=runtime.workers(12), thread_name_prefix="screen") as ex:
            for key, r, err in ex.map(_one, jobs):
                with _LOCK:
                    _ST["done"] += 1
                    if r:
                        _ST["rows"][key] = r
                        _ST["failed"].pop(key, None)
                    elif err:
                        _ST["failed"][key] = err
    finally:
        with _LOCK:
            _ST.update(scanning=False, ts=time.time())


def ensure(force: bool = False, ttl: float = 300.0) -> None:
    ttl = max(ttl, 3600.0) if runtime.light() else ttl      # zayıf sunucuda tam tur uzun sürer, durmadan yeniden başlamasın
    with _LOCK:
        if _ST["scanning"] or (not force and _ST["rows"] and time.time() - _ST["ts"] < ttl):
            return
        _ST["scanning"] = True
    threading.Thread(target=_run, daemon=True, name="screener").start()


def query(preset: str = "", market: str = "", force: bool = False, wait_s: float = 8.0) -> dict:
    ensure(force)
    t0 = time.time()
    while time.time() - t0 < wait_s and not _ST["rows"]:   # ilk açılışta ilk sonuçları kısaca bekle
        time.sleep(0.2)
    with _LOCK:
        allrows, failed = list(_ST["rows"].values()), dict(_ST["failed"])
        prog = {"scanning": _ST["scanning"], "done": _ST["done"], "total": _ST["total"] or len(universe()), "ts": _ST["ts"]}
    rows = [r for r in allrows if (not market or r["market"] == market)]
    counts = {k: sum(k in r["tags"] for r in allrows) for k in PRESETS}
    if preset == "volatile":
        rows = sorted([r for r in rows if r["atr_pct"]], key=lambda r: -r["atr_pct"])[:25]
    elif preset in PRESETS:
        rows = [r for r in rows if preset in r["tags"]]
        rows.sort(key=lambda r: -(r["vol_x"] or 0) if preset in ("volume", "breakout") else (r["rsi"] or 100) if preset == "oversold" else -abs(r["gap"]) if preset == "gap" else -(r["adx"] or 0))
    else:
        rows = sorted(rows, key=lambda r: -abs(r["chg"]))
    return {"rows": rows[:200], "counts": counts, "presets": {k: {"name": v[0], "desc": v[1]} for k, v in PRESETS.items()}, "scanned": len(allrows), "total": prog["total"],
            "scanning": prog["scanning"], "done": prog["done"], "failed": [{"fail": k, "err": v} for k, v in list(failed.items())[:30]], "failed_n": len(failed),
            "age_s": round(time.time() - prog["ts"]) if prog["ts"] else None, "simulated": any(r["simulated"] for r in allrows),
            "note": "Günlük mumlarla tarama; hacim verisi olmayan piyasalarda hacim filtreleri boş kalır. Evren: backend/universe/*.txt dosyaları. Yatırım tavsiyesi değildir."}
