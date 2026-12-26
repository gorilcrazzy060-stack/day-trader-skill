"""Ajan Hesabı: Ajan Masası'nın ajanları SANAL hesapta sürekli çalışır.
- Tarayıcı: izleme listesindeki her enstrümanı sırayla (≈1.5 sn arayla) 6 ajanla analiz eder ve her adımı 'akış' olarak yazar.
- TAKER 5/5 uyuşma derse sanal pozisyon açar (boyut: çeyrek Kelly, yalnız avantaj kanıtlıysa; tek işlem ≤ %2 risk).
- Yönetici: her saniye canlı fiyatla stop/hedef/zaman stopunu izler, Aroon dönerse çıkar. Kapanan işlemler deftere yazılır.
Gerçek para YOKTUR, gerçek emir gönderilmez. Sonuçlar ancak yüzlerce işlemden sonra anlam kazanır; geçmiş sonuç geleceği garanti etmez."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from app.core import runtime
from app.markets.registry import MARKETS, get_instrument, venue_is_open
from app.services import agent_desk as ad, events

START_EQUITY = 10000.0
MAX_OPEN = 6
MAX_TOTAL_RISK = 0.06
MAX_NOTIONAL = 0.25
FEE = 0.001            # gidiş-dönüş
SLIP = 0.0005          # her yönde kayma
COOLDOWN = 4 * 3600
TF = "1h"
TF_SEC = 3600
SCAN_EVERY = 1.5


def watchlist(limit_per_market: int = 20) -> list[tuple[str, str, str]]:
    out = []
    for m, n in (("crypto", limit_per_market), ("us_equities", limit_per_market), ("bist", limit_per_market), ("forex", 6), ("commodities", 6)):
        md = MARKETS.get(m)
        if md:
            out += [(m, i.symbol, i.name) for i in list(md.instruments)[:n]]
    return out


class AgentTrader:
    def __init__(self, store=None) -> None:
        self.lock = threading.RLock()
        self.store = store
        self.open: dict[str, dict] = {}
        self.closed: list[dict] = []
        self.events: list[dict] = []
        self.seq = 0
        self.cool: dict[str, float] = {}
        self.realized = 0.0
        self.scan = {"i": 0, "n": 0, "current": None, "cycles": 0, "errors": 0}
        self.last_px: dict[str, float] = {}
        self.sim = False
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._load()

    # ------------------------------------------------------------------ kalıcılık
    def _load(self) -> None:
        if not self.store:
            return
        try:
            d = self.store.get("agent_ledger", "main")
            if d:
                self.open, self.closed, self.realized, self.cool = d.get("open", {}), d.get("closed", []), d.get("realized", 0.0), d.get("cool", {})
        except Exception:  # noqa: BLE001
            pass

    def reload(self) -> None:      # yedekten geri yükleme sonrası
        self.open, self.closed, self.realized, self.cool = {}, [], 0.0, {}
        self._load()

    def _save(self) -> None:
        if not self.store:
            return
        try:
            self.store.put("agent_ledger", "main", {"open": self.open, "closed": self.closed[-500:], "realized": self.realized, "cool": self.cool})
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------------ olaylar
    def event(self, kind: str, agent: str, sym: str, text: str, **extra) -> dict:
        with self.lock:
            self.seq += 1
            e = {"id": self.seq, "t": time.time(), "kind": kind, "agent": agent, "sym": sym, "text": text, **extra}
            self.events.append(e)
            del self.events[:-300]
            return e

    # ------------------------------------------------------------------ hesap
    def unrealized(self, prices: dict | None = None) -> float:
        tot = 0.0
        for k, p in self.open.items():
            px = (prices or {}).get(k) or p.get("last") or p["entry"]
            tot += p["side"] * (px - p["entry"]) * p["qty"]
        return tot

    def equity(self, prices: dict | None = None) -> float:
        return START_EQUITY + self.realized + self.unrealized(prices)

    def open_risk(self) -> float:
        return sum(p["risk_amt"] for p in self.open.values())

    # ------------------------------------------------------------------ işlem aç / kapat
    def try_open(self, r: dict, now: float | None = None) -> dict | None:
        now = now or time.time()
        key = f"{r['market']}:{r['symbol']}"
        sym = r["symbol"]
        if not r["go"]:
            return None
        with self.lock:
            if key in self.open:
                return None
            if now < self.cool.get(key, 0):
                self.event("skip", "TAKER", sym, f"{sym}: bekleme süresinde (son işlemden sonra 4 saat), açmıyorum.")
                return None
            kelly = next(a for a in r["agents"] if a["id"] == "kelly")["metrics"]
            closer = next(a for a in r["agents"] if a["id"] == "closer")["metrics"]
            eq = self.equity()
            risk_amt = eq * kelly["risk_pct"]
            if len(self.open) >= MAX_OPEN or self.open_risk() + risk_amt > eq * MAX_TOTAL_RISK or risk_amt <= 0:
                self.event("skip", "KELLY", sym, f"{sym}: toplam risk/pozisyon sınırı dolu, yeni işlem açmıyorum.")
                return None
            side = 1 if r["side"] == "LONG" else -1
            px = float(r["price"])
            entry = px * (1 + side * SLIP)
            stop_d = abs(entry - closer["stop"])
            qty = risk_amt / stop_d if stop_d > 0 else 0.0
            qty = min(qty, eq * MAX_NOTIONAL / entry)
            if qty <= 0:
                return None
            pos = {"id": f"{int(now)}-{sym}", "key": key, "market": r["market"], "symbol": sym, "name": r.get("name") or sym, "side": side, "qty": qty, "entry": entry,
                   "stop": float(closer["stop"]), "target": float(closer["target"]), "risk_amt": risk_amt, "opened": now, "expire": now + ad.MAX_BARS * TF_SEC, "last": px, "sim": bool(r.get("simulated")),
                   "snap": [round(float(x), 8) for x in r.get("series", {}).get("c", [])[-60:]], "says": {a["id"]: a.get("say", "") for a in r["agents"]}}
            self.open[key] = pos
            self._save()
        self.event("open", "TAKER", sym, f"{sym}: {'AL' if side > 0 else 'SAT'} açtım. Giriş {entry:.6g}, stop {pos['stop']:.6g}, hedef {pos['target']:.6g}, risk {risk_amt:,.2f} USD.", side=side, pos=pos["id"])
        events.publish("fill", {"what": "open", "id": pos["id"], "ts": now, "agent": True})
        self._moment("open", pos, {"entry": entry, "stop": pos["stop"], "target": pos["target"], "risk_amt": risk_amt, "price": px})
        return pos

    def close(self, key: str, px: float, reason: str, now: float | None = None) -> dict | None:
        now = now or time.time()
        with self.lock:
            p = self.open.pop(key, None)
            if not p:
                return None
            exit_px = px * (1 - p["side"] * SLIP)
            fee = FEE * p["qty"] * p["entry"]
            pnl = p["side"] * (exit_px - p["entry"]) * p["qty"] - fee
            t = {**p, "exit": exit_px, "closed": now, "reason": reason, "pnl": pnl, "r": pnl / p["risk_amt"] if p["risk_amt"] else 0.0, "fee": fee}
            t.pop("last", None)
            self.closed.append(t)
            self.realized += pnl
            self.cool[key] = now + COOLDOWN
            self._save()
        self.event("close", "CLOSER", p["symbol"], f"{p['symbol']}: {reason}. Sonuç {pnl:+,.2f} USD ({t['r']:+.2f} R).", side=p["side"], pnl=pnl)
        events.publish("fill", {"what": "close", "id": t["id"], "ts": now, "agent": True})
        self._moment("close", p, {"entry": p["entry"], "exit": exit_px, "stop": p["stop"], "target": p["target"], "pnl": pnl, "r": t["r"], "reason": reason, "risk_amt": p["risk_amt"]})
        return t

    def find(self, pid: str, what: str) -> dict | None:
        with self.lock:
            return next((dict(p) for p in reversed([*self.closed, *(self.open.values() if what == "open" else ())]) if p["id"] == pid), None)

    def _moment(self, kind: str, p: dict, facts: dict) -> None:
        """Yayın ekibi için 'an' kaydı (video hammaddesi). Hata ana akışı bozmaz."""
        try:
            from app.services import studio_crew
            c = studio_crew.get_crew()
            c.start()
            c.add_moment(studio_crew.make_moment(kind, sym=p["symbol"], market=p["market"], side=p["side"], series=p.get("snap") or [], says=p.get("says") or {}, facts=facts))
        except Exception:  # noqa: BLE001
            pass

    def manage(self, prices: dict, now: float | None = None) -> int:
        """Açık pozisyonları fiyata göre izler; kapananların sayısını döndürür."""
        now = now or time.time()
        n = 0
        for key in list(self.open):
            p = self.open.get(key)
            px = (prices.get(key) or [None])[0] if isinstance(prices.get(key), (list, tuple)) else prices.get(key)
            if not px:
                continue
            p["last"] = float(px)
            s = p["side"]
            if (s > 0 and px <= p["stop"]) or (s < 0 and px >= p["stop"]):
                n += bool(self.close(key, px, "Stop çalıştı", now))
            elif (s > 0 and px >= p["target"]) or (s < 0 and px <= p["target"]):
                n += bool(self.close(key, px, "Hedefe ulaştı", now))
            elif now >= p["expire"]:
                n += bool(self.close(key, px, "Zaman stopu", now))
        return n

    # ------------------------------------------------------------------ tarama
    def scan_one(self, m: str, sym: str, name: str) -> dict | None:
        key = f"{m}:{sym}"
        self.scan["current"] = sym
        try:
            r = ad.run(m, sym, TF, self.equity())
        except Exception as exc:  # noqa: BLE001
            self.scan["errors"] += 1
            self.event("error", "SPOTTER", sym, f"{sym}: veri alınamadı ({str(exc)[:70]}).")
            return None
        r["name"] = name
        self.sim = bool(r.get("simulated"))
        ag = {a["id"]: a for a in r["agents"]}
        with self.lock:
            if key in self.open:
                self.open[key]["last"] = float(r["price"])
        if key in self.open and r["side"] != "FLAT" and (1 if r["side"] == "LONG" else -1) != self.open[key]["side"]:
            self.close(key, float(r["price"]), "Aroon yön değiştirdi")
            return r
        if r["go"]:
            self.event("signal", "TAKER", sym, f"{sym}: {ag['taker']['say']}", side=1 if r["side"] == "LONG" else -1)
            self.try_open(r)
        else:
            # en ilginç ajanın cümlesi: filtreyi geçip bir başka ajanda takılan, yoksa SPOTTER
            who = "spotter" if ag["spotter"]["vote"] == "PASS" else next((i for i in ("edge", "prior", "kelly") if ag[i]["vote"] == "PASS"), "taker")
            self.event("scan", who.upper(), sym, f"{sym}: {ag[who]['say']}")
            try:
                if (ag["taker"].get("metrics") or {}).get("agree", 0) >= 4 and r.get("series"):
                    from app.services import studio_crew
                    c = studio_crew.get_crew()
                    c.start()
                    c.add_moment(studio_crew.make_moment("near", sym=sym, market=m, side=(1 if r["side"] == "LONG" else -1 if r["side"] == "SHORT" else 0), series=r["series"]["c"], says={a["id"]: a.get("say", "") for a in r["agents"]}, facts={"price": float(r["price"])}))
            except Exception:  # noqa: BLE001
                pass
        return r

    def _scan_loop(self) -> None:
        i = 0
        while not self._stop.is_set():
            wl = [w for w in watchlist() if venue_is_open(get_instrument(w[0], w[1]).venue)]     # kapalı piyasanın eski fiyatıyla işlem açılmaz
            self.scan["n"] = len(wl)
            if not wl:
                self._stop.wait(5)
                continue
            m, sym, name = wl[i % len(wl)]
            self.scan["i"] = i % len(wl)
            if i and i % len(wl) == 0:
                self.scan["cycles"] += 1
            t0, cpu0 = time.time(), time.thread_time()
            try:
                self.scan_one(m, sym, name)
            except Exception:  # noqa: BLE001
                self.scan["errors"] += 1
            i += 1
            runtime.breathe(cpu0)                       # zayıf sunucuda sayfalar beklemesin
            self._stop.wait(max(0.2, SCAN_EVERY - (time.time() - t0)))

    def _manage_loop(self) -> None:
        while not self._stop.is_set():
            try:
                from app.services.ticker import get_ticker
                ticks = get_ticker().ticks
                prices = {k: v[0] for k, v in ticks.items() if v and v[0] and time.time() - float(v[2] or 0) < 90}
                self.manage(prices)
            except Exception:  # noqa: BLE001
                pass
            self._stop.wait(1.0)

    def start(self) -> None:
        if any(t.is_alive() for t in self._threads):
            return
        self._stop.clear()
        self._threads = [threading.Thread(target=self._scan_loop, daemon=True, name="agent-scan"), threading.Thread(target=self._manage_loop, daemon=True, name="agent-manage")]
        for t in self._threads:
            t.start()

    def stop(self) -> None:
        self._stop.set()

    def reset(self) -> None:
        with self.lock:
            self.open, self.closed, self.realized, self.cool = {}, [], 0.0, {}
            self.event("info", "TAKER", "", "Ajan hesabı sıfırlandı (10.000 USD sanal).")
            self._save()

    # ------------------------------------------------------------------ okuma
    def stats(self) -> dict:
        c = self.closed
        n = len(c)
        wins = [t["pnl"] for t in c if t["pnl"] > 0]
        loss = [-t["pnl"] for t in c if t["pnl"] <= 0]
        peak = dd = cum = 0.0
        for t in c:
            cum += t["pnl"]
            peak = max(peak, cum)
            dd = max(dd, peak - cum)
        return {"n": n, "win_rate": round(len(wins) / n, 3) if n else None, "pnl": round(self.realized, 2), "profit_factor": round(sum(wins) / sum(loss), 2) if loss and sum(loss) > 0 else None,
                "avg_r": round(sum(t["r"] for t in c) / n, 3) if n else None, "max_dd": round(dd, 2), "reliable": n >= 100}

    def account(self, after: int = 0, prices: dict | None = None) -> dict:
        if prices is None:
            try:
                from app.services.ticker import get_ticker
                prices = {k: v[0] for k, v in get_ticker().ticks.items() if v and v[0]}
            except Exception:  # noqa: BLE001
                prices = {}
        with self.lock:
            opens = []
            for k, p in self.open.items():
                px = prices.get(k) or p.get("last") or p["entry"]
                opens.append({**p, "px": px, "pnl": p["side"] * (px - p["entry"]) * p["qty"], "live": k in prices})
            curve, cum = [], 0.0
            for t in self.closed[-200:]:
                cum += t["pnl"]
                curve.append(round(cum, 2))
            return {"start": START_EQUITY, "equity": round(self.equity(prices), 2), "realized": round(self.realized, 2), "unrealized": round(self.unrealized(prices), 2),
                    "open": opens, "closed": list(reversed(self.closed[-40:])), "curve": curve, "stats": self.stats(), "events": [e for e in self.events if e["id"] > after][-80:],
                    "scan": dict(self.scan), "simulated": self.sim, "running": any(t.is_alive() for t in self._threads),
                    "note": "SANAL hesap: gerçek para ve gerçek emir yoktur. Sonuçlar yüzlerce işlemden önce kanıt sayılmaz; geçmiş sonuç geleceği garanti etmez."}


_AT: AgentTrader | None = None


def get_trader() -> AgentTrader:
    global _AT
    if _AT is None:
        try:
            from app.storage.docstore import get_store
            _AT = AgentTrader(get_store())
        except Exception:  # noqa: BLE001
            _AT = AgentTrader()
    return _AT


def maybe_start() -> None:
    """Ajan Masası sayfa kapalıyken de çalışır. Zayıf sunucuda açılış telaşı bitince başlar."""
    import os
    if os.environ.get("AGENT_TRADER", "1") == "0":
        return
    t = threading.Timer(240 if runtime.light() else 20, lambda: get_trader().start())
    t.daemon = True
    t.start()
