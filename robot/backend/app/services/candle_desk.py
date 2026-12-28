"""Mum Talebi: TradingView ekranındaki ürün için 15 dakikalık mumlara bakıp SANAL işlem planlar.
Talep → mumlar yön veriyorsa plan Telegram'a gider → 15 dakika sonra mumlara yeniden bakılır → yön sürüyorsa sanal işlem canlı fiyattan açılır, bozulduysa iptal edilir.
Mumlar TradingView'dan değil uygulamanın kendi fiyat kaynağından gelir (gömülü grafiğin verisi okunamaz). Ayrı sanal hesap: 10.000 $, işlem başına %1 risk. Gerçek emir yoktur."""
from __future__ import annotations

import threading
import time

import numpy as np

from app.analysis import indicators as I
from app.core import runtime
from app.markets.registry import get_instrument, get_market, venue_is_open

KIND, TF, BAR, WAIT = "mum", "15m", 900, 900
START, RISK = 10_000.0, 0.01
STOP_ATR, TGT_ATR, MAX_BARS, NEED = 3.0, 6.0, 64, 3          # 3 ATR(15 dk) ≈ 1,5 ATR(1 saat); en çok 16 saat açık kalır; NEED: 5 işaretin net oyu
MAX_LIVE = 6                                                # bekleyen + açık
LATE = 600                                                  # süre dolduktan sonra canlı fiyat bu kadar beklenir
FRESH = 90
ALT = {("forex", "XAUUSD"): ("commodities", "GC=F")}        # ons spot okunamazsa vadeli altın
SIGNS = (("15 dakikalık ortalamalar yukarı yönde", "15 dakikalık ortalamalar aşağı yönde"), ("Son 4 mumda alıcı baskın", "Son 4 mumda satıcı baskın"),
         ("Son mum alıcı mumu", "Son mum satıcı mumu"), ("Tepeler ve dipler yükseliyor", "Tepeler ve dipler alçalıyor"),
         ("Fiyat uzun ortalamanın üstünde", "Fiyat uzun ortalamanın altında"))
_lock = threading.RLock()
_live: dict = {"store": None, "ts": 0.0, "ids": []}
_hold: dict[str, tuple[float, dict]] = {}                    # aynı mum için ikinci "yön yok" mesajı gitmez
_thread: threading.Thread | None = None


# ---------------------------------------------------------------- mum okuma
def signs(o, h, l, c, atr) -> np.ndarray:
    """Her mum için 5 işaret: +1 alıcı, -1 satıcı, 0 belirsiz. Yalnız o muma kadarki veri kullanılır."""
    n = len(c)
    S = np.zeros((5, n), int)
    e20, e50, e200 = (np.nan_to_num(I.ema(c, k), nan=0.0) for k in (20, 50, 200))
    S[0] = np.where(e50 > 0, np.sign(e20 - e50), 0)
    mv = np.zeros(n)
    mv[4:] = (c[4:] - c[:-4]) / np.where(atr[4:] > 0, atr[4:], np.inf)
    S[1] = np.where(mv > .5, 1, np.where(mv < -.5, -1, 0))
    rng, body = np.maximum(h - l, 1e-12), np.abs(c - o)
    low, up = np.minimum(o, c) - l, h - np.maximum(o, c)
    S[2] = np.where(body >= .5 * rng, np.sign(c - o), np.where((low >= .6 * rng) & (low >= 2 * body), 1, np.where((up >= .6 * rng) & (up >= 2 * body), -1, 0)))
    for i in range(5, n):
        hi, lo = h[i - 2:i + 1].max() - h[i - 5:i - 2].max(), l[i - 2:i + 1].min() - l[i - 5:i - 2].min()
        S[3, i] = 1 if hi > 0 and lo > 0 else -1 if hi < 0 and lo < 0 else 0
    S[4] = np.where(e200 > 0, np.sign(c - e200), 0)
    return S


def past(o, h, l, c, atr, net, side: int, cost: float) -> dict:
    """Aynı kural geçmiş mumlarda ne yaptı: sinyalden bir mum (15 dk) sonra giriş; aynı mumda ikisi de görülürse stop sayılır."""
    n = win = 0
    tot, i = 0.0, 200
    while i < len(c) - 2:
        e = i + 2                                            # i kapandı, 15 dakika beklendi, sonraki mumun açılışı
        if net[i] * side < NEED or net[i + 1] * side < 1 or not atr[i] > 0 or e >= len(c):
            i += 1
            continue
        en, risk = o[e], STOP_ATR * atr[i]
        end, r = min(len(c) - 1, e + MAX_BARS - 1), None
        for k in range(e, end + 1):
            if (l[k] <= en - risk) if side > 0 else (h[k] >= en + risk):
                r = -1.0
            elif (h[k] >= en + TGT_ATR * atr[i]) if side > 0 else (l[k] <= en - TGT_ATR * atr[i]):
                r = TGT_ATR / STOP_ATR
            if r is not None:
                break
        if r is None:
            if end - e < MAX_BARS - 1:
                break                                        # sonucu henüz belli değil
            r = side * (c[end] - en) / risk
        r -= cost * en / risk
        n, win, tot, i = n + 1, win + (r > 0), tot + r, k + 1
    return {"n": n, "win": int(win), "r": round(float(tot) / n, 3) if n else None}


def cost_of(market: str) -> float:
    """Gidiş-dönüş masraf (oran): iki komisyon ve fiyat kayması."""
    m = get_market(market)
    return (2 * m.commission_bps + m.base_slippage_bps) / 1e4


def read(market: str, symbol: str, now: float | None = None) -> dict:
    """Kapanmış 15 dakikalık mumların okuması ve plan. side: 1 BUY, -1 SELL, 0 yön yok."""
    from app.services import market_feed
    now = now or time.time()
    f = market_feed.get_frame(market, symbol, TF, 1500)
    k = np.asarray(f.t, float) + BAR <= now + 5               # yarım mumla karar verilmez
    t, o, h, l, c = (np.asarray(x, float)[k] for x in (f.t, f.o, f.h, f.l, f.c))
    if len(c) < 260:
        raise ValueError("Bu ürün için yeterli mum yok")
    if not f.is_simulated and now - t[-1] > 3 * BAR + 300:
        raise ValueError("Yeni mum gelmiyor, birazdan tekrar dene")
    atr = np.nan_to_num(np.asarray(I.atr(h, l, c, 14), float))
    S = signs(o, h, l, c, atr)
    net, rsi, px, a = S.sum(0), float(I.rsi(c, 14)[-1]), float(c[-1]), float(atr[-1])
    v, side, cost, why = int(net[-1]), 0, cost_of(market), ""
    if abs(v) >= NEED:
        side = 1 if v > 0 else -1
        if side * (rsi - 50) >= 28:
            why, side = f"Fiyat çok hızlı {'yükseldi' if v > 0 else 'düştü'} (RSI {rsi:.0f}), peşinden gidilmez", 0
        elif cost * px > .6 * STOP_ATR * a:
            why, side = "Mumlar çok küçük, hareket işlem masrafını karşılamıyor", 0
    else:
        why = "Mumlar net yön vermiyor"
    s = {q: [float(x) for x in w[-120:]] for q, w in zip("tohlc", (t, o, h, l, c))}
    return {"market": market, "symbol": symbol, "name": get_instrument(market, symbol).name, "price": px, "side": side, "net": v, "votes": [int(x) for x in S[:, -1]], "rsi": rsi, "atr": a, "why": why, "bar": float(t[-1]),
            "past": past(o, h, l, c, atr, net, side, cost) if side else None, "simulated": bool(f.is_simulated), "series": s}


def reasons(r: dict) -> list[str]:
    """Yönü destekleyen işaretler; ters olanlar da söylenir."""
    d = r["side"] or (1 if r["net"] > 0 else -1)
    say = [SIGNS[i][0 if v > 0 else 1] for i, v in enumerate(r["votes"]) if v]
    ok = [SIGNS[i][0 if v > 0 else 1] for i, v in enumerate(r["votes"]) if v == d]
    return ok + ["Ters işaret: " + x[0].lower() + x[1:] for x in say if x not in ok]


# ---------------------------------------------------------------- fiyat ve kayıt
def live_px(terminal, market: str, symbol: str, now: float) -> float | None:
    if runtime.CFG.data_mode == "simulated":
        return terminal.price_of(market, symbol)
    from app.services.ticker import get_ticker
    t = get_ticker().ticks.get(f"{market}:{symbol}")
    return float(t[0]) if t and t[0] and now - float(t[2] or 0) <= FRESH else None


def is_open(market: str, symbol: str, ts: float) -> bool:
    from datetime import datetime, timezone
    return runtime.CFG.data_mode == "simulated" or venue_is_open(get_instrument(market, symbol).venue, datetime.fromtimestamp(ts, timezone.utc))


def rows(store) -> list[dict]:
    return store.list(KIND)


def _put(store, p: dict) -> None:
    store.put(KIND, str(p["id"]), p)
    _live["ts"] = 0.0


def balance(rs: list[dict]) -> float:
    return START + sum(p["pnl"] for p in rs if p["status"] == "closed")


def _tell(what: str, p: dict, ts: float) -> None:
    from app.services import events
    events.publish("fill", {"what": what, "id": p["id"], "ts": ts, "mum": True})


def request(terminal, tv: str, now: float | None = None) -> dict:
    """«Talep gönder» düğmesi. Plan Telegram'a ulaşmazsa kayıt da oluşmaz."""
    from app.services import market_card, sade_kanal, trade_messages as M
    from app.services.telegram_link import call, creds
    from app.services.tv_signal import map_symbol
    now, store = now or time.time(), terminal.store
    mp = map_symbol(tv)
    if not mp:
        raise ValueError("Bu ürün robotun listesinde yok")
    market_card.ready()
    with _lock:
        cand = [mp] + ([ALT[mp]] if mp in ALT else [])
        act = [p for p in rows(store) if p["status"] in ("wait", "open")]
        if any((p["market"], p["symbol"]) in cand for p in act):
            raise ValueError("Bu üründe zaten bekleyen ya da açık bir talep var")
        if len(act) >= MAX_LIVE:
            raise ValueError(f"En çok {MAX_LIVE} talep aynı anda çalışır; önce birini kapat")
        if not is_open(*mp, now):
            raise ValueError("Bu piyasa şu an kapalı. Açılınca talep gönderebilirsin")
        if not is_open(*mp, now + WAIT):
            raise ValueError("Bu piyasa 15 dakika içinde kapanıyor, işlem açılamaz")
        r, err = None, None
        for m, s in cand:
            try:
                r = read(m, s, now)
                break
            except Exception as e:  # noqa: BLE001
                err = err or e
        if r is None:
            raise err
        px = live_px(terminal, r["market"], r["symbol"], now)
        key = f"{r['market']}:{r['symbol']}"
        if not r["side"]:
            if (_hold.get(key) or (0,))[0] != r["bar"]:
                call("sendMessage", chat_id=creds()[1], text=(t := M.candle_hold(r, reasons(r))))
                if not r["simulated"]:
                    sade_kanal.post(t)
                _hold[key] = (r["bar"], {})
            return {"plan": None, "why": r["why"], "reasons": reasons(r), "name": r["name"]}
        e, d = px or r["price"], r["side"]
        p = {"id": store.next_id(KIND), "market": r["market"], "symbol": r["symbol"], "name": r["name"], "side": d, "status": "wait", "asked": now, "due": now + WAIT, "plan": e, "stop": e - d * STOP_ATR * r["atr"], "target": e + d * TGT_ATR * r["atr"],
             "atr": r["atr"], "why": reasons(r), "past": r["past"], "sim": r["simulated"]}
        png = _png(r, p, bool(px))
        text = M.candle_plan(p)
        if png:
            call("sendPhoto", timeout=40, file=("photo", "talep.png", "image/png", png), chat_id=creds()[1], caption=text[:1024])
        else:
            call("sendMessage", chat_id=creds()[1], text=text)
        sade_kanal.post_plan(p)
        _put(store, p)
    start(terminal)
    return {"plan": p}


def _png(r: dict, p: dict, live: bool) -> bytes | None:
    from app.services import market_card
    h = p["past"]
    try:
        return market_card._draw("Mum Talebi", {"market": r["market"], "symbol": r["symbol"], "price": p["plan"], "side": "LONG" if p["side"] > 0 else "SHORT", "go": True, "agents": [], "simulated": r["simulated"], "live": live, "tag": "15 DK SONRA",
                                 "plan": {"stop": p["stop"], "target": p["target"]}, "series": r["series"], "pin": True,
                                 "facts": [("İşaret", f"{sum(v == p['side'] for v in r['votes'])}/5"), ("RSI", f"{r['rsi']:.0f}"), ("Geçmiş", f"{h['win']}/{h['n']} kârlı" if h["n"] else "örnek yok")]}, None)
    except Exception:  # noqa: BLE001 - resim çizilemezse plan yazıyla gider
        return None


# ---------------------------------------------------------------- süre dolunca aç, sonra izle
def _cancel(store, p: dict, why: str, now: float) -> None:
    p.update(status="cancel", ended=now, reason=why)
    _put(store, p)
    _tell("cancel", p, now)


def _due(terminal, p: dict, now: float) -> None:
    store, d = terminal.store, p["side"]
    if not is_open(p["market"], p["symbol"], now):
        return _cancel(store, p, "Piyasa kapandı", now)
    px = live_px(terminal, p["market"], p["symbol"], now)
    r = None
    if px:
        try:
            r = read(p["market"], p["symbol"], now)
        except Exception:  # noqa: BLE001
            pass
    if r is None:
        return _cancel(store, p, "Canlı fiyat gelmedi", now) if now > p["due"] + LATE else None
    if now > p["due"] + LATE:
        return _cancel(store, p, "Sunucu yeniden başlarken süre geçti", now)
    if r["net"] * d < 1:
        return _cancel(store, p, "Mumlar yön değiştirdi", now)
    if (px - p["stop"]) * d <= 0 or (px - p["target"]) * d >= 0:
        return _cancel(store, p, "Fiyat beklerken plandan çıktı", now)
    half = cost_of(p["market"]) / 4                          # masrafın yarısı fiyat kaymasına, yarısı kapanışta ücrete
    en = px * (1 + d * half)
    risk = balance(rows(store)) * RISK
    p.update(status="open", entry=en, stop=en - d * STOP_ATR * p["atr"], target=en + d * TGT_ATR * p["atr"], qty=risk / (STOP_ATR * p["atr"]), risk_amt=risk, opened=now, expire=now + MAX_BARS * BAR, last=px)
    _put(store, p)
    _tell("open", p, now)


def _close(store, p: dict, px: float, why: str, now: float) -> None:
    half = cost_of(p["market"]) / 4
    ex = px * (1 - p["side"] * half)
    pnl = p["side"] * (ex - p["entry"]) * p["qty"] - 2 * half * p["entry"] * p["qty"]
    p.update(status="closed", exit=ex, pnl=pnl, ended=now, reason=why)
    p["balance"] = balance(rows(store)) + pnl
    _put(store, p)
    _tell("close", p, now)


def check(terminal, now: float | None = None) -> None:
    now, store = now or time.time(), terminal.store
    if _live["store"] is not store or now - _live["ts"] > 15 or not _live["ts"]:
        _live.update(store=store, ids=[p["id"] for p in rows(store) if p["status"] in ("wait", "open")], ts=now)
    for pid in list(_live["ids"]):
        with _lock:
            p = store.get(KIND, str(pid))
            if p and p["status"] == "wait" and now >= p["due"]:
                _due(terminal, p, now)
            elif p and p["status"] == "open" and is_open(p["market"], p["symbol"], now):
                px, d = live_px(terminal, p["market"], p["symbol"], now), p["side"]
                if not px:
                    continue
                if (px - p["stop"]) * d <= 0:
                    _close(store, p, px, "stop", now)
                elif (px - p["target"]) * d >= 0:
                    _close(store, p, p["target"], "hedef", now)
                elif now >= p["expire"]:
                    _close(store, p, px, "süre", now)


def end(terminal, pid: int) -> dict:
    """Beklerken vazgeç ya da açık işlemi kapat."""
    with _lock:
        now, p = time.time(), terminal.store.get(KIND, str(pid))
        if not p or p["status"] not in ("wait", "open"):
            raise ValueError("Bu talep zaten bitmiş")
        if p["status"] == "wait":
            _cancel(terminal.store, p, "Sen vazgeçtin", now)
            return p
        px = live_px(terminal, p["market"], p["symbol"], now)
        if not px or not is_open(p["market"], p["symbol"], now):
            raise ValueError("Piyasa kapalı ya da canlı fiyat gelmiyor, şu an kapatılamaz")
        _close(terminal.store, p, px, "elle", now)
        return p


def view(terminal) -> dict:
    now, rs = time.time(), rows(terminal.store)
    act = []
    for p in rs:
        if p["status"] not in ("wait", "open"):
            continue
        px = live_px(terminal, p["market"], p["symbol"], now)
        act.append({**p, "px": px, "pnl": p["side"] * ((px or p["entry"]) - p["entry"]) * p["qty"] if p["status"] == "open" else None})
    done = sorted((p for p in rs if p["status"] in ("closed", "cancel")), key=lambda p: -p["ended"])
    cl = [p for p in done if p["status"] == "closed"]
    return {"now": now, "active": sorted(act, key=lambda p: -p["asked"]), "done": done[:6], "closed": len(cl), "wins": sum(p["pnl"] > 0 for p in cl), "balance": balance(rs), "start": START, "simulated": runtime.CFG.data_mode == "simulated"}


def start(terminal=None) -> None:
    """Bekleyen talepler sayfa kapalıyken ve sunucu yeniden başlayınca da işler."""
    global _thread
    if _thread and _thread.is_alive():
        return

    def loop() -> None:
        from app.services.terminal import get_terminal
        while True:
            try:
                check(terminal or get_terminal())
            except Exception:  # noqa: BLE001
                pass
            time.sleep(1.0)
    _thread = threading.Thread(target=loop, daemon=True, name="candle-desk")
    _thread.start()
