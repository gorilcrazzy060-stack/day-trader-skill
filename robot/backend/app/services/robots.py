"""Piyasa robotları (yalnız paper): her piyasanın kendi ayarı vardır — açık/kapalı, vade (kısa/orta/uzun/hepsi),
işlem büyüklüğü (risk % / sabit tutar / özsermaye %) ve en çok açık pozisyon.

Giriş: yalnız sunucu taramasında ONAYLI sinyal + canlı fiyat giriş bölgesindeyken. Açmadan hemen önce o vadede analiz
yenilenir ve tüm risk kapıları (kill switch, seans, veri tazeliği, açık pozisyon limiti) tekrar sınanır.
Çıkış: canlı fiyat stop/hedefe değince (autotrader) veya aynı vadede ters yönde ONAYLI sinyal gelince.
Boyut kuralı ne olursa olsun işlem, pozisyon üst sınırına (MAX_POSITION_PCT) ve işlem başına en çok %2 özsermaye kaybına kısılır.
"""
from __future__ import annotations

import os
import time

from app.core import runtime
from app.execution import paper_trading
from app.markets.registry import MARKETS, get_market
from app.services import signal_watch as sw

HORIZONS = {"short": ["15m"], "mid": ["1h"], "long": ["1d"], "all": ["15m", "1h", "1d"]}
HLABEL = {"15m": "kısa", "1h": "orta", "1d": "uzun"}
MODES = ("risk", "fixed", "pct")
MAX_LOSS_PCT = 2.0
COOLDOWN_S = 600


def defaults() -> dict:
    h = os.getenv("ROBOT_HORIZON", "all")
    return {"enabled": True, "horizon": h if h in HORIZONS else "all", "size_mode": "risk", "size_value": float(runtime.CFG.risk_per_trade_pct), "max_open": 3, "budget": 0.0, "max_dd": 20.0}


def get_cfg(store, market: str) -> dict:
    return {**defaults(), **(store.get("robot", "cfg:" + market) or {})}


def set_cfg(store, market: str, patch: dict) -> dict:
    markets = list(MARKETS) if market in ("*", "all") else [market]
    for m in markets:
        if m not in MARKETS:
            raise ValueError(f"Bilinmeyen piyasa: {m}")
    out = None
    for m in markets:
        c = get_cfg(store, m)
        if "enabled" in patch:
            c["enabled"] = bool(patch["enabled"])
        if "horizon" in patch:
            if patch["horizon"] not in HORIZONS:
                raise ValueError("Vade: short, mid, long veya all olmalı")
            c["horizon"] = patch["horizon"]
        if "size_mode" in patch:
            if patch["size_mode"] not in MODES:
                raise ValueError("Boyut modu: risk, fixed veya pct olmalı")
            c["size_mode"] = patch["size_mode"]
        if "size_value" in patch:
            v = float(patch["size_value"])
            lim = {"risk": (0.05, 2.0), "pct": (0.1, 25.0), "fixed": (1.0, 1e9)}[c["size_mode"]]
            if not lim[0] <= v <= lim[1]:
                raise ValueError(f"Değer {lim[0]} – {lim[1]} aralığında olmalı ({c['size_mode']})")
            c["size_value"] = v
        if "max_dd" in patch:
            v = float(patch["max_dd"])
            if not 5.0 <= v <= 90.0:
                raise ValueError("Maks. zarar % 5 – 90 aralığında olmalı")
            c["max_dd"] = v
        if "budget" in patch:
            v = float(patch["budget"])
            if v < 0:
                raise ValueError("Bakiye negatif olamaz")
            c["budget"] = v
            others = sum(get_cfg(store, x)["budget"] for x in MARKETS if x != m)
            eq = _account_equity(store)
            if eq is not None and others + v > eq + 1e-6:
                raise ValueError(f"Robotlara dağıtılan toplam bakiye ({others + v:,.0f}) hesap özsermayesini ({eq:,.0f}) aşamaz")
        if "max_open" in patch:
            c["max_open"] = max(1, min(20, int(patch["max_open"])))
        store.put("robot", "cfg:" + m, c)
        out = c
    log(store, "info", f"Robot ayarı ({'tüm piyasalar' if len(markets) > 1 else get_market(markets[0]).name}): " + ", ".join(f"{k}={v}" for k, v in patch.items()))
    return out


def _account_equity(store):
    try:
        from app.services.terminal import get_terminal
        t = get_terminal()
        return t.account_view()["equity"] if t.store is store else None
    except Exception:
        return None


def ledger(store, mid: str, acc: dict, cfg: dict | None = None) -> dict:
    """Piyasa robotunun kendi kasası: bakiye + gerçekleşen + açık K/Z; kullanılan ve serbest tutar; durum."""
    cfg = cfg or get_cfg(store, mid)
    budget = float(cfg["budget"])
    realized = sum(p["pnl"] for p in paper_trading.positions(store, "closed") if p["market"] == mid and p.get("robot"))
    opens = [p for p in acc["open_positions"] if p["market"] == mid and p.get("robot")]
    unreal = sum(p["unrealized"] for p in opens)
    used = sum(abs(p["entry"] * p["qty"]) for p in opens)
    eq = budget + realized + unreal
    dd = (budget - eq) / budget * 100 if budget > 0 else 0.0
    state = "unset" if budget <= 0 else "off" if not cfg["enabled"] else "halted" if dd >= cfg["max_dd"] else "active"
    return {"budget": budget, "realized": realized, "unrealized": unreal, "equity": eq, "used": used, "free": max(0.0, eq - used), "open": len(opens), "loss_pct": max(0.0, dd), "state": state}


def log(store, kind: str, msg: str) -> None:
    from app.services import autotrader
    autotrader.log(store, kind, msg)


def size_qty(rep: dict, cfg: dict, equity: float, free: float | None = None) -> tuple[float, str]:
    """Seçilen kurala göre miktar. `equity` = robotun kendi özsermayesi; `free` = robotun serbest tutarı. Üst sınırlara kısılır."""
    import math
    plan, mdef = rep["plan"], get_market(rep["market"])
    entry, dist = plan["entry"], abs(plan["entry"] - plan["stop"])
    fractional = mdef.asset_class in ("crypto", "fx")
    mode, val = cfg["size_mode"], cfg["size_value"]
    cap_pos = equity * runtime.CFG.max_position_pct / 100.0 / entry
    if mode == "risk":
        eng = float((rep.get("sizing") or {}).get("qty") or 0)
        qty, note = min(eng, equity * val / 100.0 / dist if dist > 0 else 0.0), ""
    else:
        qty, note = (val if mode == "fixed" else equity * val / 100.0) / entry, ""
    if qty > cap_pos:
        qty, note = cap_pos, f"pozisyon üst sınırına (robot bakiyesinin %{runtime.CFG.max_position_pct:g}'i) kısıldı"
    loss_cap = equity * MAX_LOSS_PCT / 100.0 / dist if dist > 0 else 0.0
    if qty > loss_cap:
        qty, note = loss_cap, f"işlem başı en çok %{MAX_LOSS_PCT:g} kayıp kuralına kısıldı"
    if free is not None and qty * entry > free:
        qty, note = free / entry, "robotun serbest bakiyesine kısıldı"
    qty = math.floor(qty * 1e6) / 1e6 if fractional else float(math.floor(qty))
    return qty, note


def at_live_price(rep: dict, px: float) -> dict:
    """Planı canlı fiyata taşır: dolum son kapanan mumdan değil, o anki fiyattan olur. Stop ve hedef yerinde kalır;
    fiyat stop/hedefi geçmişse ya da kalan ödül riske değmiyorsa ValueError."""
    plan = rep["plan"]
    s = 1 if plan["side"] == "long" else -1
    risk, reward = (px - plan["stop"]) * s, (plan["target"] - px) * s
    if risk <= 0 or reward <= 0:
        raise ValueError("canlı fiyat stop ya da hedefi geçmiş")
    cost = plan["costs"]["round_trip_bps"] / 1e4 * px
    net = (reward - cost) / (risk + cost)
    if net < runtime.CFG.min_net_reward_risk:
        raise ValueError(f"canlı fiyatta kalan ödül/risk düşük ({net:.2f})")
    return {**rep, "plan": {**plan, "entry": px, "risk_per_unit": risk, "gross_rr": reward / risk, "net_rr": net}}


def _open(terminal, market: str, symbol: str, tf: str, cfg: dict, px: float | None = None) -> dict:
    store = terminal.store
    rep = terminal.analyze(market, symbol, tf, persist=False)
    if rep.get("action") not in ("BUY", "SELL") or not rep.get("plan"):
        raise ValueError("güncel analiz işlem önermiyor: " + str((rep.get("blockers") or ["kapılar geçmedi"])[0])[:80])
    if (rep.get("data") or {}).get("is_simulated"):
        raise ValueError("simüle veri: robot yalnız gerçek veriyle çalışır")
    if px:
        rep = at_live_price(rep, px)
    acc = terminal.account_view()
    if any(p["market"] == market and p["symbol"] == symbol for p in acc["open_positions"]):
        raise ValueError("bu varlıkta zaten açık pozisyon var")
    if sum(1 for p in acc["open_positions"] if p["market"] == market) >= cfg["max_open"]:
        raise ValueError(f"bu piyasada en çok {cfg['max_open']} açık pozisyon")
    if rep["action"] == "SELL" and not get_market(market).shortable:
        raise ValueError("bu piyasada açığa satış yok")
    led = ledger(store, market, acc, cfg)
    if led["state"] != "active":
        raise ValueError({"unset": "robota bakiye yüklenmemiş", "off": "robot kapalı", "halted": f"robot zarar limitine ulaştı (%{led['loss_pct']:.1f}), durduruldu"}[led["state"]])
    qty, note = size_qty(rep, cfg, led["equity"], led["free"])
    if qty <= 0:
        raise ValueError("hesaplanan miktar 0 (özsermaye/stop mesafesi çok küçük)")
    rep = {**rep, "sizing": {**(rep.get("sizing") or {}), "qty": qty, "notional": qty * rep["plan"]["entry"]}}
    pos = paper_trading.open_position(store, rep)
    with store.lock:
        pos["robot"] = {"tf": tf, "horizon": HLABEL[tf], "mode": cfg["size_mode"], "note": note}
        store.put("position", str(pos["id"]), pos)
    terminal.add_alert("info", "robot_open", f"{symbol} {HLABEL[tf]} vade {'AL' if pos['side'] == 'long' else 'SAT'} (robot): {pos['qty']:.6g} @ {pos['entry']:.5g}", market, symbol)
    log(store, "open", f"{symbol} {HLABEL[tf]} vade {'AL' if pos['side'] == 'long' else 'SAT'} açıldı: {pos['qty']:.6g} adet ≈ {pos['qty'] * pos['entry']:,.0f} {pos.get('currency', '')}, giriş {pos['entry']:.6g}, stop {pos['stop']:.6g}, hedef {pos['target']:.6g}" + (f" · {note}" if note else ""))
    return pos


def entries(terminal, ticks: dict, changed: dict, max_new: int = 2) -> int:
    from app.services import horizon
    store, now, opened = terminal.store, time.time(), 0
    rows = horizon.get_scanner().rows
    for key in changed:
        if opened >= max_new:
            break
        row = rows.get(key)
        tk = ticks.get(key)
        if not row or not tk or now - tk[2] > 15 or not row.get("open", True):
            continue
        market, symbol = row["market"], row["symbol"]
        cfg = get_cfg(store, market)
        if not cfg["enabled"] or cfg["budget"] <= 0:
            continue
        for tf in HORIZONS[cfg["horizon"]]:
            h = row["h"].get(tf)
            if not h or h["tier"] != "confirmed" or not h.get("plan") or sw.state_of(h["plan"], tk[0]) != "ENTER":
                continue
            tag = f"{key}:{tf}:{h['plan']['side']}"
            done = store.get("auto_done", tag)
            if done and now - done["ts"] < COOLDOWN_S:
                continue
            store.put("auto_done", tag, {"ts": now})
            try:
                _open(terminal, market, symbol, tf, cfg, tk[0])
                opened += 1
                break
            except (ValueError, LookupError) as e:
                log(store, "skip", f"{symbol} {HLABEL[tf]} vade atlandı: {e}")
    return opened


def reversal_exits(terminal, ticks: dict) -> int:
    from app.services import horizon
    rows, n = horizon.get_scanner().rows, 0
    for p in paper_trading.positions(terminal.store, "open"):
        rb = p.get("robot")
        row = rows.get(f"{p['market']}:{p['symbol']}")
        tk = ticks.get(f"{p['market']}:{p['symbol']}")
        if not rb or not row or not tk or time.time() - tk[2] > 15:
            continue
        h = row["h"].get(rb["tf"])
        opp = "SELL" if p["side"] == "long" else "BUY"
        if h and h["tier"] == "confirmed" and h["bias"] == opp:
            try:
                c = paper_trading.close_position(terminal.store, p["id"], tk[0], "ters sinyal (robot)")
                log(terminal.store, "close", f"{p['symbol']} kapandı: aynı vadede ters sinyal, K/Z {c['pnl']:+.2f}")
                terminal.add_alert("signal", "robot_close", f"{p['symbol']} robot kapattı (ters sinyal) K/Z {c['pnl']:+.2f}", p["market"], p["symbol"])
                n += 1
            except ValueError:
                pass
    return n


def overview(terminal) -> dict:
    store = terminal.store
    acc = terminal.account_view()
    out, alloc = [], 0.0
    for mid, m in MARKETS.items():
        c = get_cfg(store, mid)
        led = ledger(store, mid, acc, c)
        alloc += c["budget"]
        out.append({"market": mid, "name": m.name, "currency": m.currency, **c, "shortable": m.shortable, "ledger": led})
    return {"markets": out, "equity": acc["equity"], "allocated": alloc, "unallocated": acc["equity"] - alloc,
            "max_position_pct": runtime.CFG.max_position_pct, "max_loss_pct": MAX_LOSS_PCT}


def why_closed(p: dict) -> str:
    """Kapanış nedeni tek sözcükle: stop, hedef, ters (sinyal döndü), elle."""
    t = str(p.get("reason") or "").lower()
    return "stop" if "stop" in t else "hedef" if "hedef" in t else "ters" if "ters" in t else "elle"


def trade_cost(p: dict) -> float:
    """İşlemin tüm masrafı: iki yöndeki komisyon + alış satış farkı ve kayma (dolum fiyatına eklenmişti)."""
    return float(p.get("fees") or 0) + (p["entry"] + p.get("exit", p["entry"])) * p["qty"] * float(p.get("exit_bps") or 0) / 1e4


def trades_report(terminal, status: str = "all", market: str = "", source: str = "", horizon: str = "", since: float = 0.0) -> dict:
    """İşlem geçmişi + özet: açık (canlı K/Z) ve kapanan işlemler, piyasa/vade/kaynak kırılımı, kümülatif K/Z."""
    acc = terminal.account_view()
    names = {k: m.name for k, m in MARKETS.items()}
    rows = []
    for p in acc["open_positions"]:
        rows.append({**p, "status": "open", "pnl": p["unrealized"], "pnl_pct": p["unrealized_pct"], "ts": p["opened_ts"]})
    for p in paper_trading.positions(terminal.store, "closed"):
        base = p["entry"] * p["qty"]
        rows.append({**p, "pnl_pct": (p["pnl"] / base * 100) if base else 0.0, "ts": p.get("closed_ts") or p["opened_ts"]})
    def keep(p):
        rb = p.get("robot")
        return ((status in ("", "all") or p["status"] == status) and (not since or p["status"] == "open" or p.get("closed_ts", 0) >= since) and (not market or p["market"] == market)
                and (not source or (source == "robot") == bool(rb)) and (not horizon or (rb and rb["tf"] == horizon)))
    rows = [r for r in rows if keep(r)]
    for r in rows:
        r["market_name"] = names.get(r["market"], r["market"])
        r["source"] = "robot" if r.get("robot") else "elle"
        if r["status"] == "closed":
            r["why"], r["cost"] = why_closed(r), trade_cost(r)
        r["held_s"] = (r.get("closed_ts") or time.time()) - r["opened_ts"]
    rows.sort(key=lambda r: -r["ts"])
    closed = sorted([r for r in rows if r["status"] == "closed"], key=lambda r: r["closed_ts"])
    wins = [r["pnl"] for r in closed if r["pnl"] > 0]; losses = [r["pnl"] for r in closed if r["pnl"] <= 0]
    def agg(key_fn):
        out = {}
        for r in closed:
            k = key_fn(r); d = out.setdefault(k, {"n": 0, "pnl": 0.0, "wins": 0}); d["n"] += 1; d["pnl"] += r["pnl"]; d["wins"] += r["pnl"] > 0
        return [{"key": k, **v, "win_rate": v["wins"] / v["n"] * 100} for k, v in sorted(out.items(), key=lambda kv: -kv[1]["pnl"])]
    cum, run = [], 0.0
    for r in closed:
        run += r["pnl"]; cum.append([r["closed_ts"], round(run, 2)])
    stats = {"closed": len(closed), "open": sum(1 for r in rows if r["status"] == "open"), "realized": sum(r["pnl"] for r in closed),
             "unrealized": sum(r["pnl"] for r in rows if r["status"] == "open"), "win_rate": (len(wins) / len(closed) * 100) if closed else None,
             "profit_factor": (sum(wins) / -sum(losses)) if losses and sum(losses) < 0 else None, "avg_win": (sum(wins) / len(wins)) if wins else None,
             "avg_loss": (sum(losses) / len(losses)) if losses else None, "gross_win": sum(wins), "gross_loss": sum(losses), "best": max((r["pnl"] for r in closed), default=None), "worst": min((r["pnl"] for r in closed), default=None),
             "costs": sum(r["cost"] for r in closed)}
    return {"rows": rows[:300], "stats": stats, "cum": cum,
            "by_market": [{**a, "key": names.get(a["key"], a["key"])} for a in agg(lambda r: r["market"])],
            "by_horizon": agg(lambda r: HLABEL.get((r.get("robot") or {}).get("tf"), "elle (robot dışı)")),
            "by_reason": agg(lambda r: r["why"]),
            "by_source": agg(lambda r: r["source"]), "equity": acc["equity"],
            "account": {"balance": acc["initial"] + acc["realized_pnl"], "equity": acc["equity"], "unrealized": acc["unrealized_pnl"], "exposure": acc["gross_exposure"],
                        "free": acc["equity"] - acc["gross_exposure"], "initial": acc["initial"], "day_pnl": acc["day_pnl"]}}
