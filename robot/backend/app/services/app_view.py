"""Uygulama ekranları (Bugün, Piyasa, Robotlar) için toplu ve hızlı görünüm.

Yeni karar üretmez: piyasa robotları, Kripto Robotu ve şirket robotlarını tek listede birleştirir ve her robotun
neden işlem açmadığını düz cümleyle söyler. Bütün işlemler sanaldır.
"""
from __future__ import annotations

import time

from app.execution import paper_trading
from app.markets.registry import MARKETS
from app.risk import kill_switch
from app.services import autotrader, robots, ticker

FRESH_S = 20


def live_state() -> dict:
    """Canlı fiyat durumu: kaç varlığın fiyatı taze, kaynak hatası var mı."""
    from app.core import runtime
    tk = ticker.get_ticker()
    now = time.time()
    fresh = [k for k, v in list(tk.ticks.items()) if now - v[2] <= FRESH_S]
    err = [tk.status[k]["err"] for k in ("crypto", "yahoo") if tk.status[k].get("err")]
    mode = runtime.CFG.data_mode
    return {"mode": mode, "fresh": len(fresh), "open": tk.status.get("open_instruments", 0), "lat_ms": tk.status.get("lat_ms"),
            "state": "sim" if mode == "simulated" else "live" if fresh else "wait", "error": err[0] if err and not fresh else None}


def _fresh_markets() -> set[str]:
    now = time.time()
    return {k.split(":", 1)[0] for k, v in list(ticker.get_ticker().ticks.items()) if now - v[2] <= FRESH_S}


def _why_market(mid: str, led: dict, cfg: dict, ctx: dict) -> tuple[str, str]:
    """-> (durum, cümle). Durum: unset | off | halted | wait | ready"""
    if led["state"] == "unset":
        return "unset", "Sanal bakiye ver, çalışmaya başlasın."
    if led["state"] == "off":
        return "off", "Kapalı. Yeni işlem açmaz."
    if led["state"] == "halted":
        return "halted", f"Zarar sınırına ulaştı (%{led['loss_pct']:.0f}), kendini durdurdu."
    if not ctx["auto"]:
        return "off", "Otomatik işlem kapalı."
    if ctx["kill"]:
        return "halted", "Acil durdurma açık, yeni işlem açılmaz."
    if ctx["sim"]:
        return "wait", "Simülasyonda işlem açmaz, canlı fiyat bekler."
    if not ctx["open"].get(mid):
        return "wait", "Piyasa kapalı, açılışı bekliyor."
    if mid not in ctx["fresh"]:
        return "wait", "Canlı fiyat bekliyor."
    if led["open"] >= cfg["max_open"]:
        return "ready", f"{led['open']} işlem açık, sınıra ulaştı."
    n = ctx["confirmed"].get(mid, 0)
    if n:
        return "ready", f"{n} onaylı sinyal var, fiyatın giriş bölgesine gelmesini bekliyor."
    return "ready", "Tarıyor, onaylı sinyal bekliyor."


def _simple(enabled: bool, ctx: dict, opened: int, is_open: bool, live: bool) -> tuple[str, str]:
    if not enabled:
        return "off", "Kapalı. Yeni işlem açmaz."
    if ctx["kill"]:
        return "halted", "Acil durdurma açık, yeni işlem açılmaz."
    if ctx["sim"]:
        return "wait", "Simülasyonda işlem açmaz, canlı fiyat bekler."
    if not is_open:
        return "wait", "Piyasa kapalı, açılışı bekliyor."
    if not live:
        return "wait", "Canlı fiyat bekliyor."
    return "ready", f"{opened} işlem açık, yenisini arıyor." if opened else "Tarıyor, güçlü sinyal bekliyor."


def robot_list(terminal) -> dict:
    from app.services import company_ai, crypto_ai, horizon
    store = terminal.store
    acc = terminal.account_view()
    live = live_state()
    conf: dict[str, int] = {}
    for r in list(horizon.get_scanner().rows.values()):
        if any(h and h.get("tier") == "confirmed" for h in r.get("h", {}).values()):
            conf[r["market"]] = conf.get(r["market"], 0) + 1
    ctx = {"auto": autotrader.enabled(store), "kill": kill_switch.status(store)["active"], "sim": live["state"] == "sim", "fresh": _fresh_markets(), "confirmed": conf,
           "open": _open_map()}
    out = []
    for mid, m in MARKETS.items():
        c = robots.get_cfg(store, mid)
        led = robots.ledger(store, mid, acc, c)
        st, why = _why_market(mid, led, c, ctx)
        out.append({"id": "m:" + mid, "market": mid, "name": m.name, "kind": "Piyasa robotu", "enabled": bool(c["enabled"]) and led["budget"] > 0, "budget": led["budget"],
                    "equity": led["equity"], "pnl": led["realized"] + led["unrealized"], "open": led["open"], "currency": m.currency, "state": st, "why": why})
    opens = {p["id"]: p for p in acc["open_positions"]}
    closed = paper_trading.positions(store, "closed")

    def own(src: str) -> tuple[int, float]:
        o = [p for p in opens.values() if p.get("source") == src]
        return len(o), sum(p["unrealized"] for p in o) + sum(p["pnl"] for p in closed if p.get("source") == src)

    cc = crypto_ai.get_bot().cfg()
    n, pnl = own("crypto_bot")
    st, why = _simple(cc["enabled"], ctx, n, True, "crypto" in ctx["fresh"])
    out.append({"id": "crypto", "market": "crypto", "name": "Kripto Robotu", "kind": "İndikatör ve piyasa duygusu", "enabled": bool(cc["enabled"]), "budget": cc["budget"], "equity": cc["budget"] + pnl,
                "pnl": pnl, "open": n, "currency": "USDT", "state": st, "why": why})
    for cid, nm in (("amd", "AMD Robotu"), ("nvda", "NVIDIA Robotu")):
        r = company_ai.robot(cid)
        c = r.auto_cfg()
        n, pnl = own(f"co:{cid}")
        st, why = _simple(c["enabled"], ctx, n, r.market_open(), r.co["market"] in ctx["fresh"])
        out.append({"id": "co:" + cid, "market": r.co["market"], "name": nm, "kind": "Tek hisse", "enabled": bool(c["enabled"]), "budget": c["budget"], "equity": c["budget"] + pnl,
                    "pnl": pnl, "open": n, "currency": "USD", "state": st, "why": why})
    return {"robots": out, "auto": ctx["auto"], "kill": ctx["kill"], "live": live, "equity": acc["equity"], "log": activity(store),
            "unallocated": max(0.0, acc["equity"] - sum(r["budget"] for r in out if r["id"].startswith("m:")))}


def _open_map() -> dict[str, bool]:
    from datetime import datetime, timezone
    from app.markets.registry import market_status
    now = datetime.now(timezone.utc)
    return {mid: bool(market_status(mid, now)["open"]) for mid in MARKETS}


def activity(store, limit: int = 25) -> list[dict]:
    """Bütün robotların son hareketleri tek akışta."""
    rows = [{"ts": x["ts"], "who": "Piyasa robotları", "kind": x["kind"], "msg": x["msg"]} for x in (store.get("auto", "log") or {"items": []})["items"]]
    rows += [{"ts": x["ts"], "who": "Kripto Robotu", "kind": x.get("kind", "info"), "msg": x["msg"]} for x in (store.get("crypto_meta", "log") or {"items": []})["items"]]
    from app.services import company_ai
    for cid, nm in (("amd", "AMD Robotu"), ("nvda", "NVIDIA Robotu")):
        rows += [{"ts": x["ts"], "who": nm, "kind": "open" if x.get("ok") else "skip", "msg": x["text"]} for x in (store.get(company_ai.robot(cid).k["meta"], "auto_log") or {}).get("rows", [])]
    rows.sort(key=lambda r: -r["ts"])
    return rows[:limit]


def set_robot(terminal, rid: str, enabled: bool | None, budget: float | None) -> dict:
    """Tek anahtar: robotu aç/kapat, sanal bakiyesini değiştir. Hatalı değerde ValueError."""
    from app.services import company_ai, crypto_ai
    store = terminal.store
    patch: dict = {}
    if budget is not None:
        if not budget == budget or budget < 100:
            raise ValueError("Bakiye en az 100 olmalı")
        patch["budget"] = float(budget)
    if enabled is not None:
        patch["enabled"] = bool(enabled)
    if not patch:
        raise ValueError("Değişiklik yok")
    if rid.startswith("m:"):
        mid = rid[2:]
        if mid not in MARKETS:
            raise LookupError("Robot bulunamadı")
        if patch.get("enabled") and "budget" not in patch and robots.get_cfg(store, mid)["budget"] <= 0:
            raise ValueError("Önce bu robota sanal bakiye ver")
        if "budget" in patch:
            free = terminal.account_view()["equity"] - sum(robots.get_cfg(store, x)["budget"] for x in MARKETS if x != mid)
            if patch["budget"] > free + 1e-6:
                raise ValueError(f"Bu robota en çok {int(max(0, free)):,} verebilirsin".replace(",", "."))
        robots.set_cfg(store, mid, patch)
        if patch.get("enabled") and not autotrader.enabled(store):
            autotrader.set_enabled(store, True)
    elif rid == "crypto":
        crypto_ai.get_bot().set_cfg(patch)
    elif rid.startswith("co:"):
        company_ai.robot(rid[3:]).set_auto(patch)
    else:
        raise LookupError("Robot bulunamadı")
    return robot_list(terminal)


def set_all(terminal, enabled: bool) -> dict:
    """Bütün robotları başlat / durdur. Bakiyesi olmayan piyasa robotlarına dağıtılabilir bakiye eşit bölünür.
    Durdurmak yalnız yeni işlemi keser: açık işlemlerin stop ve hedefi izlenmeye devam eder."""
    from app.services import company_ai, crypto_ai
    store = terminal.store
    if enabled:
        cfgs = {m: robots.get_cfg(store, m) for m in MARKETS}
        unset = [m for m, c in cfgs.items() if c["budget"] <= 0]
        share = float(int((terminal.account_view()["equity"] - sum(c["budget"] for c in cfgs.values())) / len(unset))) if unset else 0.0
        if share >= 100:
            for m in unset:
                robots.set_cfg(store, m, {"budget": share})
        if not autotrader.enabled(store):
            autotrader.set_enabled(store, True)
    robots.set_cfg(store, "*", {"enabled": enabled})
    crypto_ai.get_bot().set_cfg({"enabled": enabled})
    for cid in ("amd", "nvda"):
        company_ai.robot(cid).set_auto({"enabled": enabled})
    return robot_list(terminal)


def sparks(market: str, n: int = 40) -> dict[str, list[float]]:
    """Mini grafikler: yalnız bellekteki son mumlar, dışarıya yeni istek atmaz."""
    from app.services import market_feed as feed
    out: dict[str, list[float]] = {}
    if market not in MARKETS:
        return out
    for ins in MARKETS[market].instruments:
        f = feed.peek(market, ins.symbol)
        if f is not None and len(f.c) > 2:
            out[ins.symbol] = [float(x) for x in f.c[-n:]]
    return out


def quotes(market: str) -> list[dict]:
    """Son fiyatlar, analiz beklemeden: önce canlı akış, yoksa bellekteki son mum. Fiyatı bilinmeyen varlık listeye girmez."""
    from app.services import market_feed as feed
    if market not in MARKETS:
        return []
    tk, out = ticker.get_ticker().ticks, []
    for ins in MARKETS[market].instruments:
        v, sim = tk.get(f"{market}:{ins.symbol}"), False
        if v:
            px, chg = v[0], v[1]
        if not v or chg is None:   # yüzde akışta yoksa bellekteki mumlardan
            f = feed.peek(market, ins.symbol)
            if f is None or not len(f.c):
                if not v:
                    continue
                f = None
        if not v:
            px, sim = float(f.c[-1]), bool(f.is_simulated)
        if not v or (chg is None and f is not None and not f.is_simulated):
            day = [float(c) for t, c in zip(f.t, f.c) if t <= f.t[-1] - 86400]
            chg = (px / day[-1] - 1) * 100 if day and day[-1] else None
        out.append({"market": market, "symbol": ins.symbol, "name": ins.name, "price": px, "change_pct": chg, "simulated": sim})
    return out
