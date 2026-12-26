"""Kripto Robotu (yalnız SANAL / paper): tüm kripto evreni için indikatör + türev + duygu verisini birleştirir.

Girdiler (hepsi herkese açık, anahtarsız): Binance spot mumları (market_feed), Binance Futures fonlama / açık pozisyon /
long-short / taker oranı, alternative.me Korku-Açgözlülük endeksi, CoinPaprika küresel piyasa, DefiLlama zincir TVL,
mempool.space ücretleri. Her veri parçası bağımsız çalışır; biri düşerse puandan çıkar ve ekranda nedeni görünür.
Sahte veri üretilmez. Hiçbir koşulda gerçek emir gönderilmez.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from app.core import runtime
from app.analysis.indicators_ext import compute_catalog
from app.markets.registry import MARKETS

UA = "GlobalAITrading/0.5 (+crypto-robot)"
SCAN_SEC = 45
CFG_DEFAULT = {"enabled": False, "budget": 10000.0, "min_conf": 62, "max_open": 3, "tf": "1h", "cooldown_min": 60, "use_derivs": True, "use_sentiment": True}

_CACHE: dict[str, tuple[float, object]] = {}
_CLOCK = threading.Lock()
ERRORS: dict[str, str] = {}


def _get(url: str, timeout: float = 8.0):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - sabit https sunucular
        return json.loads(r.read())


def cached(key: str, ttl: float, fn):
    now = time.time()
    with _CLOCK:
        hit = _CACHE.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    try:
        val = fn()
        ERRORS.pop(key, None)
    except Exception as exc:  # noqa: BLE001
        ERRORS[key] = f"{type(exc).__name__}: {str(exc)[:110]}"
        with _CLOCK:
            hit = _CACHE.get(key)
        return hit[1] if hit else None   # eski değer varsa onu kullan (zaman damgası içinde)
    with _CLOCK:
        _CACHE[key] = (now, val)
    return val


# ---------------------------------------------------------------- ayrıştırıcılar (ağdan bağımsız, test edilebilir)
def parse_fng(p: dict) -> dict | None:
    d = (p or {}).get("data") or []
    if not d:
        return None
    cur = d[0]
    prev = d[1] if len(d) > 1 else None
    return {"value": int(cur["value"]), "label": cur.get("value_classification", ""), "prev": int(prev["value"]) if prev else None, "ts": int(cur.get("timestamp", 0) or 0)}


def parse_paprika_global(p: dict) -> dict | None:
    if not p or "market_cap_usd" not in p:
        return None
    return {"market_cap": p.get("market_cap_usd"), "volume_24h": p.get("volume_24h_usd"), "btc_dominance": p.get("bitcoin_dominance_percentage"),
            "mcap_change_24h": p.get("market_cap_change_24h"), "volume_change_24h": p.get("volume_24h_change_24h"), "coins": p.get("cryptocurrencies_number")}


def parse_derivs(prem: dict | None, oi: dict | None, oi_hist: list | None, ls: list | None, taker: list | None) -> dict:
    out: dict = {}
    if prem and "lastFundingRate" in prem:
        fr = float(prem["lastFundingRate"])
        out["funding"] = fr
        out["funding_pct"] = round(fr * 100, 4)
        out["mark"] = float(prem.get("markPrice", 0) or 0)
        out["index"] = float(prem.get("indexPrice", 0) or 0)
        if out["index"]:
            out["basis_pct"] = round((out["mark"] / out["index"] - 1) * 100, 4)
        out["next_funding_ts"] = int(prem.get("nextFundingTime", 0) or 0) / 1000.0
    if oi and "openInterest" in oi:
        out["open_interest"] = float(oi["openInterest"])
    if oi_hist:
        vals = [float(x["sumOpenInterestValue"]) for x in oi_hist if "sumOpenInterestValue" in x]
        if len(vals) >= 2 and vals[0] > 0:
            out["oi_value"] = vals[-1]
            out["oi_change_pct"] = round((vals[-1] / vals[0] - 1) * 100, 2)
            out["oi_window_h"] = len(vals)
    if ls:
        out["long_short"] = float(ls[-1]["longShortRatio"])
        out["long_pct"] = round(float(ls[-1]["longAccount"]) * 100, 1)
    if taker:
        out["taker_ratio"] = float(taker[-1]["buySellRatio"])
    return out


def parse_chains(p: list) -> list[dict]:
    rows = [{"name": x.get("name"), "tvl": x.get("tvl"), "token": x.get("tokenSymbol")} for x in (p or []) if x.get("tvl")]
    rows.sort(key=lambda r: r["tvl"], reverse=True)
    return rows[:8]


# ---------------------------------------------------------------- ağ çağrıları (önbellekli)
def fear_greed() -> dict | None:
    return cached("fng", 600, lambda: parse_fng(_get("https://api.alternative.me/fng/?limit=2")))


def global_market() -> dict | None:
    return cached("paprika", 300, lambda: parse_paprika_global(_get("https://api.coinpaprika.com/v1/global")))


def defi_chains() -> list | None:
    return cached("defillama", 900, lambda: parse_chains(_get("https://api.llama.fi/v2/chains")))


def mempool_fees() -> dict | None:
    return cached("mempool", 120, lambda: _get("https://mempool.space/api/v1/fees/recommended"))


def _opt(url: str):
    try:
        return _get(url)
    except Exception as exc:  # noqa: BLE001
        ERRORS["derivs:last"] = f"{type(exc).__name__}: {str(exc)[:100]}"
        return None


def derivs(binance_symbol: str) -> dict | None:
    def run():
        b = "https://fapi.binance.com"
        s = binance_symbol
        prem = _opt(f"{b}/fapi/v1/premiumIndex?symbol={s}")
        if prem is None:
            raise RuntimeError(ERRORS.get("derivs:last", "Binance Futures yanıt vermedi"))
        return parse_derivs(prem, _opt(f"{b}/fapi/v1/openInterest?symbol={s}"),
                            _opt(f"{b}/futures/data/openInterestHist?symbol={s}&period=1h&limit=24"),
                            _opt(f"{b}/futures/data/globalLongShortAccountRatio?symbol={s}&period=1h&limit=3"),
                            _opt(f"{b}/futures/data/takerlongshortRatio?symbol={s}&period=1h&limit=3"))
    return cached(f"derivs:{binance_symbol}", 120, run)


def global_overview() -> dict:
    fng, gm, ch, mp = fear_greed(), global_market(), defi_chains(), mempool_fees()
    return {"fear_greed": fng, "market": gm, "chains": ch, "mempool": mp,
            "errors": {k: v for k, v in ERRORS.items() if k in ("fng", "paprika", "defillama", "mempool")}, "ts": time.time()}


# ---------------------------------------------------------------- puanlama (saf fonksiyon, test edilebilir)
def score_coin(cat1h: dict | None, cat1d: dict | None, dv: dict | None, fng: dict | None, use_derivs: bool = True, use_sentiment: bool = True) -> dict:
    """Bileşenler [-1,1]; ağırlıklı toplam. Yalnız mevcut bileşenler hesaba katılır (ağırlık yeniden dağıtılır)."""
    parts: list[tuple[str, float, float, str]] = []   # (ad, ağırlık, değer, açıklama)
    reasons: list[str] = []
    if cat1h and cat1h.get("ok"):
        s = cat1h["summary"]["all"]
        parts.append(("İndikatör 1s", 0.34, s["score"], f"1s: {s['verdict']} (AL {s['buy']} / SAT {s['sell']} / NÖTR {s['neutral']})"))
    if cat1d and cat1d.get("ok"):
        s = cat1d["summary"]["all"]
        parts.append(("İndikatör 1g", 0.26, s["score"], f"1g: {s['verdict']} (AL {s['buy']} / SAT {s['sell']} / NÖTR {s['neutral']})"))
    if use_derivs and dv:
        v, why = 0.0, []
        fr = dv.get("funding")
        if fr is not None:
            if fr > 0.0005:
                v -= 0.5; why.append(f"fonlama yüksek (%{fr * 100:.3f}): kalabalık long")
            elif fr < -0.0002:
                v += 0.5; why.append(f"fonlama negatif (%{fr * 100:.3f}): kalabalık short")
        lsr = dv.get("long_short")
        if lsr is not None:
            if lsr > 2.0:
                v -= 0.3; why.append(f"long/short {lsr:.2f} (aşırı long)")
            elif lsr < 0.8:
                v += 0.3; why.append(f"long/short {lsr:.2f} (aşırı short)")
        tk = dv.get("taker_ratio")
        if tk is not None:
            if tk > 1.1:
                v += 0.3; why.append(f"taker alım baskın ({tk:.2f})")
            elif tk < 0.9:
                v -= 0.3; why.append(f"taker satım baskın ({tk:.2f})")
        parts.append(("Türev", 0.25, max(-1.0, min(1.0, v)), "; ".join(why) or "türev verisi nötr"))
    if use_sentiment and fng:
        x = fng["value"]
        v = 0.6 if x <= 20 else 0.3 if x <= 35 else -0.6 if x >= 80 else -0.3 if x >= 65 else 0.0
        parts.append(("Duygu", 0.15, v, f"Korku/Açgözlülük {x} ({fng.get('label', '')})"))
    if not parts:
        return {"score": 0.0, "signal": "VERİ YOK", "confidence": 0, "parts": [], "reasons": ["Hiçbir veri kaynağı yanıt vermedi"]}
    wsum = sum(p[1] for p in parts)
    sc = sum(p[1] * p[2] for p in parts) / wsum
    reasons = [p[3] for p in parts]
    signal = "AL" if sc >= 0.25 else "SAT" if sc <= -0.25 else "BEKLE"
    # indikatör ve türev zıt yöndeyse güveni düşür
    signs = [1 if p[2] > 0.15 else -1 if p[2] < -0.15 else 0 for p in parts]
    agree = abs(sum(signs)) / max(1, len([s for s in signs if s]))
    conf = int(round(min(95.0, 45.0 + abs(sc) * 55.0) * (0.75 + 0.25 * agree))) if signal != "BEKLE" else int(round(40 + (0.25 - abs(sc)) * 40))
    return {"score": round(sc, 3), "signal": signal, "confidence": conf, "parts": [{"name": p[0], "weight": round(p[1] / wsum, 2), "value": round(p[2], 2), "note": p[3]} for p in parts], "reasons": reasons}


# ---------------------------------------------------------------- robot
class CryptoBot:
    def __init__(self, terminal):
        self.t = terminal
        self.store = terminal.store
        self.rows: dict[str, dict] = {}
        self.stats = {"cycles": 0, "last_ts": 0.0, "last_ms": 0, "last_err": ""}
        self._stop = threading.Event()
        self._th: threading.Thread | None = None
        self._scan_lock = threading.Lock()

    # --- ayar / günlük
    def cfg(self) -> dict:
        d = self.store.get("crypto_meta", "cfg") or {}
        return {**CFG_DEFAULT, **d}

    def set_cfg(self, patch: dict) -> dict:
        c = self.cfg()
        for k, typ in (("enabled", bool), ("budget", float), ("min_conf", int), ("max_open", int), ("cooldown_min", int), ("use_derivs", bool), ("use_sentiment", bool)):
            if k in patch:
                c[k] = typ(patch[k])
        if patch.get("tf") in ("15m", "1h", "4h", "1d"):
            c["tf"] = patch["tf"]
        c["budget"] = max(100.0, min(c["budget"], 1e9))
        c["min_conf"] = max(50, min(c["min_conf"], 95))
        c["max_open"] = max(1, min(c["max_open"], 10))
        with self.store.lock:
            self.store.put("crypto_meta", "cfg", c)
        return c

    def log(self, kind: str, msg: str) -> None:
        with self.store.lock:
            d = self.store.get("crypto_meta", "log") or {"items": []}
            d["items"] = ([{"ts": time.time(), "kind": kind, "msg": msg}] + d["items"])[:120]
            self.store.put("crypto_meta", "log", d)

    def get_log(self) -> list[dict]:
        return (self.store.get("crypto_meta", "log") or {"items": []})["items"]

    # --- tarama
    def _frame(self, sym: str, tf: str, n: int):
        from app.services import market_feed as feed
        return feed.get_frame("crypto", sym, tf, n)

    def _one(self, ins, cfg: dict) -> dict:
        sym = ins.symbol
        row = {"symbol": sym, "name": ins.name, "market": "crypto", "ts": time.time(), "error": None}
        try:
            f1 = self._frame(sym, cfg["tf"], 500)
            try:
                f1d = self._frame(sym, "1d", 300)
            except Exception:  # noqa: BLE001
                f1d = None
            cat1 = compute_catalog(f1)
            cat1d = compute_catalog(f1d) if f1d is not None else None
            dv = derivs(ins.binance) if (cfg["use_derivs"] and ins.binance) else None
            sc = score_coin(cat1, cat1d, dv, fear_greed() if cfg["use_sentiment"] else None, cfg["use_derivs"], cfg["use_sentiment"])
            px = float(f1.c[-1])
            atr = next((i["value"] for i in cat1.get("items", []) if i["id"] == "atr"), None)
            prev = float(f1.c[-25]) if len(f1.c) > 25 else None
            row.update({"price": px, "change_24h": round((px / prev - 1) * 100, 2) if prev else None, "tf": cfg["tf"], "source": f1.source, "delayed": bool(f1.delayed), "note": f1.note,
                        "signal": sc["signal"], "confidence": sc["confidence"], "score": sc["score"], "parts": sc["parts"], "reasons": sc["reasons"],
                        "ind": {"h1": cat1["summary"]["all"] if cat1.get("ok") else None, "d1": cat1d["summary"]["all"] if cat1d and cat1d.get("ok") else None},
                        "derivs": dv, "atr": atr,
                        "plan": ({"entry": px, "stop": round(px - 1.5 * atr, 8), "target": round(px + 3.0 * atr, 8), "rr": 2.0} if atr and sc["signal"] == "AL" else None)})
        except Exception as exc:  # noqa: BLE001
            row.update({"signal": "VERİ YOK", "confidence": 0, "error": f"{type(exc).__name__}: {str(exc)[:160]}"})
        return row

    def scan(self) -> dict:
        if not self._scan_lock.acquire(blocking=False):
            return self.status()
        t0 = time.time()
        try:
            cfg = self.cfg()
            ins = MARKETS["crypto"].instruments
            with ThreadPoolExecutor(max_workers=runtime.workers(4)) as ex:
                rows = list(ex.map(lambda i: self._one(i, cfg), ins))
            for r in rows:
                self.rows[r["symbol"]] = r
            self.stats.update({"cycles": self.stats["cycles"] + 1, "last_ts": time.time(), "last_ms": int((time.time() - t0) * 1000), "last_err": ""})
            if cfg["enabled"]:
                self._auto(cfg)
        except Exception as exc:  # noqa: BLE001
            self.stats["last_err"] = f"{type(exc).__name__}: {exc}"[:200]
        finally:
            self._scan_lock.release()
        return self.status()

    # --- otomatik sanal işlem
    def _bot_positions(self) -> list[dict]:
        from app.execution import paper_trading
        return [p for p in paper_trading.positions(self.store, "open") if p.get("source") == "crypto_bot"]

    def _auto(self, cfg: dict) -> None:
        from app.execution import paper_trading
        from app.risk import kill_switch
        if kill_switch.status(self.store)["active"]:
            return
        mine = self._bot_positions()
        # çıkış: güçlü ters sinyal
        for p in mine:
            r = self.rows.get(p["symbol"])
            if r and r.get("signal") == "SAT" and r.get("confidence", 0) >= cfg["min_conf"] and r.get("price"):
                try:
                    c = paper_trading.close_position(self.store, p["id"], r["price"], "kripto robotu: ters sinyal")
                    self.log("close", f"{p['symbol']} kapandı (SAT sinyali, güven %{r['confidence']}), K/Z {c['pnl']:+.2f}")
                except ValueError:
                    pass
        mine = self._bot_positions()
        used = sum(p["qty"] * p["entry"] for p in mine)
        held = {p["symbol"] for p in self.t.account_view()["open_positions"] if p["market"] == "crypto"}
        cands = sorted((r for r in self.rows.values() if r.get("signal") == "AL" and r.get("confidence", 0) >= cfg["min_conf"] and not r.get("error")), key=lambda r: -r["confidence"])
        tries = self.store.get("crypto_meta", "tries") or {}
        for r in cands:
            if len(mine) >= cfg["max_open"]:
                break
            sym = r["symbol"]
            if sym in held or time.time() - tries.get(sym, 0) < cfg["cooldown_min"] * 60:
                continue
            tries[sym] = time.time()
            try:
                rep = self.t.analyze("crypto", sym, cfg["tf"], persist=False)
                if rep.get("action") != "BUY" or not rep.get("plan"):
                    self.log("skip", f"{sym}: robot AL dedi ama ana analiz kapıları geçmedi — " + str((rep.get("blockers") or ["işlem önermiyor"])[0])[:90])
                    continue
                if (rep.get("data") or {}).get("is_simulated"):
                    self.log("skip", f"{sym}: simüle veri, işlem açılmadı")
                    continue
                sz = rep.get("sizing") or {}
                left = cfg["budget"] - used
                qty = min(sz.get("qty", 0), left / rep["plan"]["entry"])
                if qty * rep["plan"]["entry"] < 10:
                    self.log("skip", f"{sym}: robot bakiyesi yetersiz (kalan {left:.0f})")
                    continue
                rep = {**rep, "sizing": {**sz, "qty": qty}}
                pos = paper_trading.open_position(self.store, rep)
                with self.store.lock:
                    pos["source"] = "crypto_bot"
                    pos["auto"] = True
                    pos["approved_by"] = "robot"
                    self.store.put("position", str(pos["id"]), pos)
                used += qty * pos["entry"]
                mine.append(pos)
                self.log("open", f"{sym} SANAL AL: giriş {pos['entry']:.6g}, stop {pos['stop']:.6g}, hedef {pos['target']:.6g} (güven %{r['confidence']})")
                self.t.add_alert("info", "crypto_bot", f"Kripto robotu {sym} sanal pozisyon açtı (güven %{r['confidence']})", "crypto", sym)
            except Exception as exc:  # noqa: BLE001
                self.log("error", f"{sym}: {type(exc).__name__}: {str(exc)[:100]}")
        with self.store.lock:
            self.store.put("crypto_meta", "tries", tries)

    # --- durum
    def status(self) -> dict:
        cfg = self.cfg()
        rows = sorted(self.rows.values(), key=lambda r: (-(r.get("confidence", 0) if r.get("signal") in ("AL", "SAT") else -1), r["symbol"]))
        mine = self._bot_positions()
        return {"config": cfg, "rows": rows, "stats": {**self.stats, "age_s": round(time.time() - self.stats["last_ts"], 1) if self.stats["last_ts"] else None, "scan_sec": SCAN_SEC},
                "positions": mine, "used_budget": round(sum(p["qty"] * p["entry"] for p in mine), 2), "log": self.get_log()[:40],
                "errors": dict(ERRORS), "paper_only": True,
                "counts": {"AL": sum(1 for r in rows if r.get("signal") == "AL"), "SAT": sum(1 for r in rows if r.get("signal") == "SAT"), "BEKLE": sum(1 for r in rows if r.get("signal") == "BEKLE"), "VERİ YOK": sum(1 for r in rows if r.get("signal") == "VERİ YOK")}}

    # --- iş parçacığı
    def start(self) -> None:
        if self._th and self._th.is_alive():
            return
        self._stop.clear()

        def loop():
            time.sleep(3)
            while not self._stop.is_set():
                self.scan()
                self._stop.wait(SCAN_SEC)
        self._th = threading.Thread(target=loop, name="crypto-bot", daemon=True)
        self._th.start()

    def stop(self) -> None:
        self._stop.set()


_BOT: CryptoBot | None = None


def get_bot(terminal=None) -> CryptoBot:
    global _BOT
    if _BOT is None:
        if terminal is None:
            from app.services.terminal import get_terminal
            terminal = get_terminal()
        _BOT = CryptoBot(terminal)
    return _BOT
