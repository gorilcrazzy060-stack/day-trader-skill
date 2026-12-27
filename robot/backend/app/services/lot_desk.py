"""Lotla elle AL/SAT: altın, Bitcoin, S&P 500. Yalnız sanal hesap; gerçek emir yoktur.

Robotların hesabından AYRIDIR: kaldıraçlı elle işlem robotların bütçesini değiştirmez, acil durdurmayı tetiklemez.
Fiyat canlı tick'ten gelir; piyasa kapalıysa ya da fiyat taze değilse işlem açılmaz/kapanmaz."""
from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone

from app.core import runtime
from app.markets.registry import get_instrument, venue_is_open

START, LEVERAGE, STOP_OUT, MAX_OPEN = 100_000.0, 100, 0.5, 10
LOT_MIN, LOT_MAX, LOTS = 0.10, 3.0, (0.10, 0.25, 0.50, 1.0, 2.0, 3.0)
STEPS = (25, 50, 75)        # hedefe giden yolun yüzdesi: kâr bilgisi bu noktalarda bir kez gider
# contract: 1 lot kaç birim; half: alış-satış farkının yarısı (onbinde); sl/tp: hazır gelen uzaklık (%)
ITEMS = {
    "gold": {"name": "Altın", "code": "XAUUSD", "market": "commodities", "symbol": "GC=F", "contract": 100, "unit": "ons", "half": 0.5, "sl": 0.5, "tp": 1.0, "fresh": 90},
    "btc": {"name": "Bitcoin", "code": "BTCUSD", "market": "crypto", "symbol": "BTC/USDT", "contract": 1, "unit": "BTC", "half": 1.0, "sl": 1.0, "tp": 2.0, "fresh": 25},
    "spx": {"name": "S&P 500", "code": "SPX500", "market": "indices", "symbol": "^GSPC", "contract": 10, "unit": "$/puan", "half": 0.4, "sl": 0.5, "tp": 1.0, "fresh": 90},
}
_last: dict[str, tuple[float, float | None]] = {}       # kapalı piyasanın son fiyatı
_next: dict[str, tuple[float, float | None]] = {}
_open: dict = {"store": None, "ts": 0.0, "ids": []}     # her saniye veritabanını taramamak için


def _acc(store) -> dict:
    return store.get("lot_acc", "main") or {"initial": START, "realized": 0.0, "created_ts": time.time()}


def rows(store, status: str) -> list[dict]:
    return [p for p in store.list("lot") if p["status"] == status]


def is_open(item: str) -> bool:
    it = ITEMS[item]
    return venue_is_open(get_instrument(it["market"], it["symbol"]).venue)


def next_open(item: str) -> float | None:
    at, val = _next.get(item, (0.0, None))
    if time.time() - at < 600 and (val is None or val > time.time()):
        return val
    it = ITEMS[item]
    venue, t, val = get_instrument(it["market"], it["symbol"]).venue, datetime.now(timezone.utc).replace(second=0, microsecond=0), None
    t -= timedelta(minutes=t.minute % 15)
    for _ in range(4 * 24 * 6):
        t += timedelta(minutes=15)
        if venue_is_open(venue, t):
            val = t.timestamp()
            break
    _next[item] = (time.time(), val)
    return val


def quote(terminal, ticks: dict, item: str, net: bool = True) -> dict:
    """{mid, bid, ask, live}: live yalnız piyasa açık ve fiyat tazeyken doğrudur; işlem yalnız o zaman yapılır."""
    it, sim = ITEMS[item], runtime.CFG.data_mode == "simulated"
    t, op = ticks.get(f"{it['market']}:{it['symbol']}"), sim or is_open(item)
    if sim:
        mid, live = terminal.price_of(it["market"], it["symbol"]), True
    elif t:
        mid, live = t[0], op and time.time() - t[2] <= it["fresh"]
    else:
        at, mid = _last.get(item, (0.0, None))
        if net and time.time() - at > (300 if mid else 60):
            mid = terminal.price_of(it["market"], it["symbol"])
            _last[item] = (time.time(), mid)
        live = False
    if not mid:
        return {"mid": None, "bid": None, "ask": None, "live": False, "open": op}
    h = it["half"] / 1e4
    return {"mid": mid, "bid": mid * (1 - h), "ask": mid * (1 + h), "live": live, "open": op}


def pnl_at(p: dict, px: float) -> float:
    return (px - p["entry"]) * p["qty"] * (1 if p["side"] == "long" else -1)


def _exit_px(p: dict, q: dict) -> float | None:
    return q["bid"] if p["side"] == "long" else q["ask"]


def _state(store, quotes: dict) -> tuple[dict, list[dict]]:
    acc, ops, un, used = _acc(store), [], 0.0, 0.0
    for p in rows(store, "open"):
        px = _exit_px(p, quotes[p["item"]]) or p["mark"]
        g = pnl_at(p, px)
        un, used = un + g, used + p["margin"]
        ops.append({**p, "mark": px, "pnl": g})
    bal = acc["initial"] + acc["realized"]
    return {"initial": acc["initial"], "balance": bal, "equity": bal + un, "pnl": un, "margin": used, "free": bal + un - used}, ops


def _quotes(terminal, ticks: dict, net: bool = True) -> dict:
    return {k: quote(terminal, ticks, k, net) for k in ITEMS}


def view(terminal, ticks: dict) -> dict:
    if runtime.CFG.data_mode == "simulated":
        check(terminal, ticks)              # simülasyonda tick döngüsü yoktur
    q = _quotes(terminal, ticks)
    acc, ops = _state(terminal.store, q)
    done = sorted(rows(terminal.store, "closed"), key=lambda p: -p["closed_ts"])
    items = [{"id": k, **{f: it[f] for f in ("name", "code", "contract", "unit", "half", "sl", "tp")}, "key": f"{it['market']}:{it['symbol']}", **q[k],
              "opens_ts": None if q[k]["open"] else next_open(k)} for k, it in ITEMS.items()]
    return {"account": acc, "items": items, "open": sorted(ops, key=lambda p: -p["opened_ts"]), "closed": done[:20], "wins": sum(p["pnl"] > 0 for p in done), "closed_count": len(done),
            "lots": list(LOTS), "lot_min": LOT_MIN, "lot_max": LOT_MAX, "leverage": LEVERAGE, "simulated": runtime.CFG.data_mode == "simulated"}


def _num(v, name: str) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        x = math.nan
    if not math.isfinite(x) or x <= 0:
        raise ValueError(f"{name} geçerli bir sayı olmalı")
    return x


def _tell(what: str, p: dict, ts: float) -> None:
    from app.services import events
    events.publish("fill", {"what": what, "id": p["id"], "ts": ts, "lot": True, "step": p["step"]})


def _need_live(item: str, q: dict) -> None:
    if not q["open"]:
        raise ValueError(f"{ITEMS[item]['name']} piyasası şu an kapalı")
    if not q["live"]:
        raise ValueError(f"{ITEMS[item]['name']} için canlı fiyat şu an gelmiyor, birazdan tekrar dene")


def open_trade(terminal, ticks: dict, item: str, side: str, lot, sl, tp, ref: str = "", lesson: str = "") -> dict:
    if item not in ITEMS:
        raise ValueError("Bu üründe lotlu işlem yok")
    if side not in ("buy", "sell"):
        raise ValueError("Yön AL ya da SAT olmalı")
    it, store, ref = ITEMS[item], terminal.store, str(ref or "")[:40]
    lot, sl, tp = round(_num(lot, "Lot"), 2), _num(sl, "Stop"), _num(tp, "Hedef")
    if not LOT_MIN <= lot <= LOT_MAX:
        raise ValueError("Lot 0,10 ile 3,00 arasında olmalı")
    q = _quotes(terminal, ticks)
    with store.lock:
        acc, ops = _state(store, q)
        same = next((p for p in store.list("lot") if ref and p.get("ref") == ref), None)
        if same:
            return same                     # aynı dokunuş iki kez geldi: ikinci işlem açılmaz
        _need_live(item, q[item])
        if len(ops) >= MAX_OPEN:
            raise ValueError(f"En çok {MAX_OPEN} açık işlem olabilir")
        long = side == "buy"
        entry = q[item]["ask"] if long else q[item]["bid"]
        now_exit = q[item]["bid"] if long else q[item]["ask"]
        if (tp <= entry or sl >= now_exit) if long else (tp >= entry or sl <= now_exit):
            raise ValueError("AL işleminde hedef fiyatın üstünde, stop altında olmalı" if long else "SAT işleminde hedef fiyatın altında, stop üstünde olmalı")
        qty = lot * it["contract"]
        margin = entry * qty / LEVERAGE
        if margin > acc["free"]:
            raise ValueError("Boştaki bakiye bu lot için yetmiyor; lotu küçült ya da açık bir işlemi kapat")
        now, pid = time.time(), store.next_id("lot")
        p = {"id": pid, "item": item, "name": it["name"], "symbol": it["code"], "side": "long" if long else "short", "lot": lot, "qty": qty, "entry": entry, "stop": sl, "target": tp,
             "margin": margin, "mark": now_exit, "opened_ts": now, "status": "open", "step": 0, "ref": ref, "currency": "USD"}
        if lesson:
            p["lesson"] = str(lesson)[:20]          # ders işlemi: Telegram kanalına gitmez
        if store.get("lot_acc", "main") is None:
            store.put("lot_acc", "main", _acc(store))
        store.put("lot", str(pid), p)
        _open["ts"] = 0.0
    _tell("open", p, now)
    return p


def _close(store, pid: int, px: float, reason: str) -> dict | None:
    with store.lock:
        p = store.get("lot", str(pid))
        if not p or p["status"] != "open":
            return None
        p.update({"status": "closed", "exit": px, "mark": px, "pnl": pnl_at(p, px), "closed_ts": time.time(), "reason": reason})
        acc = _acc(store)
        acc["realized"] += p["pnl"]
        p["balance"] = acc["initial"] + acc["realized"]
        store.put("lot_acc", "main", acc)
        store.put("lot", str(pid), p)
        _open["ts"] = 0.0
    _tell("close", p, p["closed_ts"])
    return p


def close_trade(terminal, ticks: dict, pid: int) -> dict:
    p = terminal.store.get("lot", str(pid))
    if not p or p["status"] != "open":
        raise ValueError("Bu işlem zaten kapanmış")
    q = quote(terminal, ticks, p["item"])
    _need_live(p["item"], q)
    c = _close(terminal.store, pid, _exit_px(p, q), "elle")
    if not c:
        raise ValueError("Bu işlem zaten kapanmış")
    return c


def check(terminal, ticks: dict) -> int:
    """Her fiyat turunda: hedef, stop, kâr basamağı ve teminat kontrolü."""
    store, now = terminal.store, time.time()
    if _open["store"] is not store or now - _open["ts"] > 15:
        _open.update(store=store, ids=[p["id"] for p in rows(store, "open")], ts=now)
    if not _open["ids"]:
        return 0
    n, q = 0, _quotes(terminal, ticks, net=False)       # fiyat döngüsü ağ beklemez
    for pid in list(_open["ids"]):
        p = store.get("lot", str(pid))
        if not p or p["status"] != "open" or not q[p["item"]]["live"]:
            continue
        px, long = _exit_px(p, q[p["item"]]), p["side"] == "long"
        if px <= p["stop"] if long else px >= p["stop"]:
            n += bool(_close(store, pid, px, "stop"))                   # boşlukla geçtiyse gerçek (daha kötü) fiyattan
            continue
        if px >= p["target"] if long else px <= p["target"]:
            n += bool(_close(store, pid, p["target"], "hedef"))
            continue
        done = (px - p["entry"]) / (p["target"] - p["entry"]) * 100
        step = max((s for s in STEPS if done >= s), default=0)
        if step > p["step"] or now - p.get("mark_ts", 0) > 60:
            with store.lock:
                p = store.get("lot", str(pid))
                if not p or p["status"] != "open":
                    continue
                up = step > p["step"]
                p.update(mark=px, mark_ts=now)
                if up:
                    p.update(step=step, step_ts=now, step_px=px, step_pnl=pnl_at(p, px))
                store.put("lot", str(pid), p)
            if up:
                _tell("step", p, now)
    acc, ops = _state(store, q)
    for p in sorted(ops, key=lambda x: x["pnl"]):
        if acc["equity"] > acc["margin"] * STOP_OUT:
            break
        if q[p["item"]]["live"] and _close(store, p["id"], p["mark"], "teminat"):
            n += 1
            acc, _ = _state(store, q)
    return n


def reset(store) -> None:
    with store.lock:
        if rows(store, "open"):
            raise ValueError("Önce açık işlemleri kapat")
        for p in store.list("lot"):
            store.delete("lot", str(p["id"]))
        store.put("lot_acc", "main", {"initial": START, "realized": 0.0, "created_ts": time.time()})
