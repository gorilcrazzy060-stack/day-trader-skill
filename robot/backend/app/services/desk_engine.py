"""Terminal Masası motoru: TÜM evrenin (tüm piyasalar) saniyelik analizi.

Mimari (neden böyle): 313 enstrümanın günlük mumunu her saniye indirmek mümkün/gerekli değil. Bu yüzden
- arka planda her ~5 dk günlük mumlardan EMA9/21/50, RSI(Wilder), ATR durumu (taban) çıkarılır (feed önbelleğiyle paylaşılır),
- her SANİYE canlı fiyat (ticker) bu tabana işlenip EMA/RSI artımlı güncellenir ve AL / SAT / BEKLE yeniden hesaplanır.
Canlı fiyatı olmayan (seans kapalı vb.) enstrümanda son kapanış kullanılır ve 'canlı değil' işaretlenir; veri uydurulmaz.
Kural tabanlıdır, yatırım tavsiyesi değildir; sanal hesapta kullanım içindir.
"""
from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from app.core import runtime
from app.markets.registry import EXTRA, MARKETS
from app.services import market_feed as feed

BASE_TTL = 300.0
ENTER = 0.30   # EMA9-EMA21 farkı (ATR cinsinden) — sinyale giriş eşiği
STAY = 0.12    # histerezis: mevcut sinyalden çıkış eşiği (titreşimi önler)
MIN_ALERT_CONF = 0.55


def universe() -> list:
    return [(m, i) for m, md in MARKETS.items() for i in (*md.instruments, *EXTRA.get(m, ()))]


def build_base(c, h, l) -> dict | None:
    """Günlük kapanışlardan artımlı güncellenebilir durum."""
    c, h, l = (np.asarray(x, float) for x in (c, h, l))
    ok = ~(np.isnan(c) | np.isnan(h) | np.isnan(l))
    c, h, l = c[ok], h[ok], l[ok]
    n = len(c)
    if n < 60:
        return None

    def ema(k):
        a = 2.0 / (k + 1)
        e = c[0]
        for x in c[1:]:
            e = e + a * (x - e)
        return float(e)

    d = np.diff(c)
    g, ls = np.where(d > 0, d, 0.0), np.where(d < 0, -d, 0.0)
    ag, al = float(g[:14].mean()), float(ls[:14].mean())
    for i in range(14, len(d)):
        ag, al = (ag * 13 + g[i]) / 14, (al * 13 + ls[i]) / 14
    tr = np.maximum(h[1:] - l[1:], np.maximum(np.abs(h[1:] - c[:-1]), np.abs(l[1:] - c[:-1])))
    atr = float(tr[:14].mean())
    for x in tr[14:]:
        atr = (atr * 13 + x) / 14
    return {"c": float(c[-1]), "p": float(c[-2]), "e9": ema(9), "e21": ema(21), "e50": ema(50), "ag": ag, "al": al, "atr": atr}


def evaluate(base: dict, px: float, prev: str = "HOLD") -> dict:
    """Canlı fiyatı tabana işleyip sinyal üretir (saf fonksiyon; test edilebilir)."""
    e9 = base["e9"] + (px - base["e9"]) * 0.2
    e21 = base["e21"] + (px - base["e21"]) * (2 / 22)
    e50 = base["e50"] + (px - base["e50"]) * (2 / 51)
    ch = px - base["c"]
    ag, al = (base["ag"] * 13 + max(ch, 0.0)) / 14, (base["al"] * 13 + max(-ch, 0.0)) / 14
    rsi = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    atr = max(base["atr"], px * 0.002)
    diff = (e9 - e21) / atr
    up, dn = px > e50 and e21 > e50 * 0.998, px < e50 and e21 < e50 * 1.002
    thr_b = STAY if prev == "BUY" else ENTER
    thr_s = STAY if prev == "SELL" else ENTER
    act = "HOLD"
    if diff > thr_b and px > e50 and rsi < 72:
        act = "BUY"
    elif diff < -thr_s and px < e50 and rsi > 28:
        act = "SELL"
    conf = 0.0
    if act != "HOLD":
        conf = min(0.95, 0.45 + 0.25 * min(abs(diff), 1.5) + (0.08 if (up if act == "BUY" else dn) else 0.0) + (0.05 if 40 <= rsi <= 65 else 0.0))
    why = {"BUY": "EMA9 > EMA21, fiyat EMA50 üstünde", "SELL": "EMA9 < EMA21, fiyat EMA50 altında",
           "HOLD": "aşırı alım (RSI yüksek), giriş beklenir" if rsi >= 72 else "aşırı satım (RSI düşük), giriş beklenir" if rsi <= 28 else "trend net değil"}[act]
    out = {"a": act, "c": round(conf, 2), "rsi": round(rsi, 1), "why": why, "d": round(diff, 2)}
    if act != "HOLD":
        sgn = 1 if act == "BUY" else -1
        out["plan"] = {"e": px, "st": px - sgn * 1.5 * atr, "tg": px + sgn * 3 * atr}
    return out


AGENT_SIM = os.environ.get("AGENT_SIM_FALLBACK", "1") != "0"   # canlı veri hiç alınamazsa ajanlar boşta kalmasın: SİMÜLASYON ile çalış (her yerde etiketli)


class DeskEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.base: dict[str, dict] = {}
        self.meta: dict[str, dict] = {}
        self.failed: dict[str, str] = {}
        self.rows: dict[str, dict] = {}
        self.alerts: list[dict] = []
        self.seq = 0
        self.stats = {"total": 0, "ready": 0, "live": 0, "loop_ms": 0.0, "cycles": 0, "ts": 0.0, "base_ts": 0.0, "refreshing": False, "started": False}
        self._stop = threading.Event()
        self._th: threading.Thread | None = None
        self._refreshing = False

    # ---------------------------------------------------------------- taban (dakikalık-saatlik)
    def _one(self, job):
        m, ins = job
        key = f"{m}:{ins.symbol}"
        cpu0 = time.thread_time()
        try:
            f = feed.get_frame(m, ins.symbol, "1d", 400, allow_sim=AGENT_SIM)
            b = build_base(f.c, f.h, f.l)
            if not b:
                return key, None, None, "yetersiz mum"
            return key, b, {"m": m, "s": ins.symbol, "n": ins.name, "src": f.source, "sim": bool(f.is_simulated), "dl": bool(f.delayed)}, None
        except Exception as exc:  # noqa: BLE001 - tek sembol motoru durdurmasın
            return key, None, None, f"{type(exc).__name__}: {str(exc)[:80]}"
        finally:
            runtime.breathe(cpu0, 0.04)

    def refresh_bases(self) -> None:
        jobs = universe()
        with self._lock:
            self.stats.update(total=len(jobs), refreshing=True)
        try:
            with ThreadPoolExecutor(max_workers=1 if runtime.light() else 12, thread_name_prefix="deskbase") as ex:
                for key, b, meta, err in ex.map(self._one, jobs):
                    with self._lock:
                        if b:
                            self.base[key], self.meta[key] = b, meta
                            self.failed.pop(key, None)
                        elif err:
                            self.failed[key] = err
        finally:
            with self._lock:
                self.stats.update(refreshing=False, base_ts=time.time(), ready=len(self.base))

    # ---------------------------------------------------------------- saniyelik analiz
    def compute(self, ticks: dict | None = None, now: float | None = None) -> int:
        t0 = time.time()
        now = now or t0
        if ticks is None:
            try:
                from app.services.ticker import get_ticker
                ticks = get_ticker().ticks
            except Exception:  # noqa: BLE001
                ticks = {}
        with self._lock:
            items = list(self.base.items())
        live_n, new_alerts = 0, []
        out: dict[str, dict] = {}
        for key, b in items:
            meta = self.meta[key]
            tk = ticks.get(key)
            lv = bool(tk and tk[0] and now - float(tk[2] or 0) < 90)
            px = float(tk[0]) if lv else b["c"]
            chg = tk[1] if lv and tk[1] is not None else ((px / b["p"] - 1) * 100 if lv is False and b.get("p") else (px / b["c"] - 1) * 100)
            prev = self.rows.get(key, {}).get("a", "HOLD")
            ev = evaluate(b, px, prev)
            live_n += lv
            row = {"k": key, "m": meta["m"], "s": meta["s"], "n": meta["n"], "px": px, "chg": round(float(chg), 2), "lv": lv, "src": meta["src"], "sim": meta["sim"], **ev}
            out[key] = row
            old = self.rows.get(key)
            if old and old["a"] != ev["a"] and ev["a"] in ("BUY", "SELL") and ev["c"] >= MIN_ALERT_CONF and lv:
                new_alerts.append({"t": now, "m": meta["m"], "s": meta["s"], "side": ev["a"], "px": px, "c": ev["c"], "from": old["a"]})
        with self._lock:
            self.rows = out
            for a in new_alerts:
                self.seq += 1
                a["id"] = self.seq
                self.alerts.append(a)
            del self.alerts[:-100]
            self.stats.update(live=live_n, ready=len(self.base), loop_ms=round((time.time() - t0) * 1000, 1), cycles=self.stats["cycles"] + 1, ts=now)
        return len(out)

    def _loop(self) -> None:
        while not self._stop.is_set():
            t0 = time.time()
            try:
                if not self._refreshing and (not self.base or time.time() - self.stats["base_ts"] > BASE_TTL):
                    self._refreshing = True

                    def job():
                        try:
                            self.refresh_bases()
                        finally:
                            self._refreshing = False
                    threading.Thread(target=job, daemon=True, name="deskbase-run").start()
                self.compute()
            except Exception as exc:  # noqa: BLE001
                self.stats["err"] = f"{type(exc).__name__}: {exc}"[:160]
            self._stop.wait(5.0 if runtime.light() else max(0.2, 1.0 - (time.time() - t0)))

    def start(self) -> None:
        if self._th and self._th.is_alive():
            return
        self._stop.clear()
        self.stats["started"] = True
        self._th = threading.Thread(target=self._loop, daemon=True, name="desk-engine")
        self._th.start()

    def stop(self) -> None:
        self._stop.set()

    # ---------------------------------------------------------------- okuma
    def board(self, market: str = "", action: str = "", after: int = 0, limit: int = 400) -> dict:
        self.start()
        with self._lock:
            rows = list(self.rows.values())
            alerts = [a for a in self.alerts if a["id"] > after]
            st = dict(self.stats)
            failed = len(self.failed)
        allc = {"BUY": sum(r["a"] == "BUY" for r in rows), "SELL": sum(r["a"] == "SELL" for r in rows), "HOLD": sum(r["a"] == "HOLD" for r in rows)}
        per = {}
        for r in rows:
            p = per.setdefault(r["m"], {"n": 0, "BUY": 0, "SELL": 0})
            p["n"] += 1
            if r["a"] in ("BUY", "SELL"):
                p[r["a"]] += 1
        if market:
            rows = [r for r in rows if r["m"] == market]
        if action:
            rows = [r for r in rows if r["a"] == action]
        rows.sort(key=lambda r: (r["a"] == "HOLD", -r["c"], r["s"]))
        return {"rows": rows[:limit], "alerts": alerts, "counts": allc, "per_market": per, "failed": failed,
                "stats": {**st, "age_s": round(time.time() - st["ts"], 1) if st["ts"] else None, "fail_n": failed, "base_age_s": round(time.time() - st["base_ts"]) if st["base_ts"] else None}}


_E: DeskEngine | None = None


def get_engine() -> DeskEngine:
    global _E
    if _E is None:
        _E = DeskEngine()
    return _E


def maybe_start() -> None:
    if os.environ.get("DESK_ENGINE", "1") != "0":
        get_engine().start()
