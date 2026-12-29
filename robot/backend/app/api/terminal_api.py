"""Trading-terminal API (Starlette app). Mounted into the FastAPI application at /v1/terminal.

Kept framework-light on purpose: every endpoint is a plain function `handler(ctx) -> dict`.
All endpoints except /health, /public/closed-signals, /auth/status, /auth/login and the first-user /auth/register require a Bearer token."""
from __future__ import annotations

import os

import json
import threading
import time
from types import SimpleNamespace

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from app.analysis import indicators as I
from app.analysis import strategies as strat
from app.backtesting import backtest_engine, monte_carlo, walk_forward
from app.core import runtime, security
from app.core.types import clean
from app.execution import paper_trading
from app.markets.registry import MARKETS, get_instrument, get_market, market_status
from app.risk import kill_switch
from app.services import events
from app.services import market_feed as feed
from app.services.monitor import Monitor
from app.services.terminal import Terminal, get_terminal

VERSION = "0.3.0"
ROUTES: list[tuple[str, str, bool, callable]] = []
_MONITOR: Monitor | None = None


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        self.status, self.message = status, message


def route(method: str, path: str, auth: bool = True):
    def deco(fn):
        ROUTES.append((method, path, auth, fn))
        return fn
    return deco


def T() -> Terminal:
    return get_terminal()


def set_monitor(m: Monitor | None) -> None:
    global _MONITOR
    _MONITOR = m


def _need(q: dict, *names):
    for n in names:
        if not q.get(n):
            raise ApiError(422, f"'{n}' parametresi gerekli")
    return [q[n] for n in names]


def _market_symbol(q: dict) -> tuple[str, str]:
    market, symbol = _need(q, "market", "symbol")
    try:
        get_instrument(market, symbol)
    except KeyError as exc:
        raise ApiError(404, str(exc).strip("'\"")) from exc
    return market, symbol


# ------------------------------------------------------------------ public
@route("GET", "/health", auth=False)
def health(ctx):
    from app.services import econ_alert, goril_spiker, keep_awake, notifier, public_channel, sade_kanal, telegram_link, whatsapp
    st = notifier.get_notifier().status
    return {"telegram": {"ana": {"bagli": bool(notifier.channels()), "giden": st["sent"], "son": st["last_ts"] and round(st["last_ts"])}, "kanal": public_channel.durum(), "sade": sade_kanal.durum()}, "whatsapp": {"bagli": whatsapp.linked(), "giden": whatsapp.view()["sent"], "hata": whatsapp.view()["error"] or None, "kod": whatsapp.view()["code"]}, "haber": _haber(), "goril": goril_spiker.view(), "status": "ok", "version": VERSION, "mode": "paper", "live_trading": False, "data_mode": runtime.CFG.data_mode, "light": runtime.light(), "feed": _feed(), "awake": keep_awake.state(), "econ": {**econ_alert.src, "tcmb_rate": econ_alert._tc["rate"], "piyasa": telegram_link.marks().get("piyasa"), "goril_yon": sum(bool(v[1]) for v in econ_alert._yon.values()), "tufe_rate": (econ_alert._tf["last"] or {}).get("year"), "tufe_next": "-".join(map(str, econ_alert._tf["next"]))}}


def _haber() -> dict:
    """Türkçe haber kaynaklarından kaçı açık, son haber mesajının saati."""
    from app.services import news_feed, news_push, telegram_link
    st = news_feed.get_feed().status
    return {"kaynak": sum(bool(st.get(n, {}).get("ok")) for n in news_push.SOURCES), "son": round((telegram_link.marks().get("haberler") or {}).get("at") or 0) or None}


def _feed() -> dict:
    from app.services import app_view
    return {k: v for k, v in app_view.live_state().items() if k != "mode"}


@route("GET", "/public/closed-signals", auth=False)
def public_closed_signals(ctx):
    """Girişsiz: robotların son 24 saatte kapanan sanal işlemlerinden kaçı kâr, kaçı zarar. Ürün, yön, fiyat ve hesap bilgisi yoktur."""
    from app.services import agent_trader, closed_signals
    return clean(closed_signals.view(T().store, list(agent_trader.get_trader().closed)))


@route("GET", "/auth/status", auth=False)
def auth_status(ctx):
    return {"setup_required": not T().store.list("user", 1), "version": VERSION, "mode": "paper", "data_mode": runtime.CFG.data_mode}


@route("POST", "/auth/register", auth=False)
def register(ctx):
    st = T().store
    with st.lock:
        if st.list("user", 1):
            raise ApiError(403, "Kurulum tamamlanmış; yeni kullanıcı bu uç noktadan oluşturulamaz")
        u, p = str(ctx.body.get("username", "")).strip(), str(ctx.body.get("password", ""))
        if len(u) < 3 or len(u) > 40:
            raise ApiError(422, "Kullanıcı adı 3-40 karakter olmalı")
        err = security.validate_password_strength(p)
        if err:
            raise ApiError(422, err)
        st.put("user", u.lower(), {"username": u, "pw": security.hash_password(p), "created_ts": time.time(), "role": "admin"})
    return {"token": security.create_token(st, u.lower()), "username": u}


@route("POST", "/auth/login", auth=False)
def login(ctx):
    st = T().store
    u, p = str(ctx.body.get("username", "")).strip().lower(), str(ctx.body.get("password", ""))
    key = f"{ctx.ip}|{u}"
    if not security.check_throttle(key):
        raise ApiError(429, "Çok fazla hatalı deneme. 5 dakika sonra tekrar deneyin.")
    doc = st.get("user", u)
    if not doc or not security.verify_password(p, doc["pw"]):
        security.record_failure(key)
        raise ApiError(401, "Kullanıcı adı veya şifre hatalı")
    security.clear_failures(key)
    return {"token": security.create_token(st, u), "username": doc["username"]}


# ------------------------------------------------------------------ protected
@route("GET", "/me")
def me(ctx):
    return {"username": ctx.user}


@route("GET", "/overview")
def overview(ctx):
    out = T().overview()
    out["monitor"] = dict(_MONITOR.state) if _MONITOR else None
    return out


@route("GET", "/markets")
def markets(ctx):
    return {"markets": [{"id": m.id, "name": m.name, "short": m.short, "currency": m.currency, "asset_class": m.asset_class, "shortable": m.shortable,
                         "default_tf": m.default_tf, "status": market_status(m.id),
                         "instruments": [{"symbol": i.symbol, "name": i.name, "venue": i.venue} for i in m.instruments]} for m in MARKETS.values()]}


@route("GET", "/scan")
def scan(ctx):
    (market,) = _need(ctx.q, "market")
    if market not in MARKETS:
        raise ApiError(404, "Bilinmeyen piyasa")
    return {"market": market, "status": market_status(market), "rows": T().scan_market(market, persist=False)}


@route("GET", "/analysis")
def analysis(ctx):
    market, symbol = _market_symbol(ctx.q)
    tf = ctx.q.get("timeframe") or None
    if tf and tf not in ("15m", "1h", "4h", "1d"):
        raise ApiError(422, "Geçersiz zaman dilimi")
    return T().analyze(market, symbol, tf, persist=True)


@route("GET", "/candles")
def candles(ctx):
    market, symbol = _market_symbol(ctx.q)
    tf = ctx.q.get("timeframe") or get_market(market).default_tf
    limit = max(50, min(500, int(ctx.q.get("limit", 220))))
    f = feed.get_frame(market, symbol, tf, 600)
    ind = I.compute_all(f)
    a = max(0, len(f) - limit)
    pack = lambda k: [None if x != x else float(x) for x in ind[k][a:]]
    from app.analysis import technical_analysis as ta
    from app.analysis import price_action as PA
    lv = ta.levels_summary(f, ind)
    return clean({"market": market, "symbol": symbol, "timeframe": tf, "source": f.source, "simulated": f.is_simulated, "candles": f.candles(limit),
                  "overlays": {"ema20": pack("ema20"), "ema50": pack("ema50"), "ema200": pack("ema200"), "bb_up": pack("bb_up"), "bb_lo": pack("bb_lo")},
                  "levels": [x["price"] for x in lv["sr"]["levels"]],
                  "markers": PA.markers(ind, limit),
                  "fib": __import__("app.analysis.fibonacci", fromlist=["compute"]).compute(f.candles(limit))})


@route("GET", "/ticks")
def ticks(ctx):
    from app.services import ticker
    return ticker.get_ticker().snapshot()


@route("GET", "/signals")
def signals(ctx):
    from app.services import signal_watch as sw, ticker
    tk = ticker.get_ticker().ticks
    rows = []
    for s in sw.active_signals(T().store):
        px, fresh = sw.live_price(tk, s)
        v = sw.plan_view(s["plan"])
        st = sw.state_of(s["plan"], px) if px is not None else None
        rows.append({"market": s["market"], "symbol": s["symbol"], "name": s.get("name"), "action": s["action"], "confidence": s.get("confidence"),
                     "timeframe": s.get("timeframe"), "created_ts": s.get("created_ts"), "price": px, "live": fresh, "market_open": s.get("market_open"),
                     "simulated": s.get("simulated"), "audit": s.get("audit"), "plan": v, "atr": s["plan"].get("atr"), "state": st,
                     "state_text": sw.STATE_TEXT.get(st, "") if st else ""})
    rows.sort(key=lambda r: -(r["confidence"] or 0))
    return {"signals": rows, "zone_atr": sw.ZONE_ATR, "state_text": sw.STATE_TEXT}


@route("GET", "/orderflow")
def orderflow(ctx):
    from app.services import orderflow as of
    try:
        return of.analyze(ctx.q.get("symbol", "BTC/USDT"))
    except LookupError:
        raise
    except Exception as e:
        raise ApiError(502, f"Emir defteri alınamadı: {str(e)[:120]}")


@route("GET", "/notify")
def notify_status(ctx):
    from app.services import notifier
    return notifier.get_notifier().snapshot()


def _tg(fn):
    from app.services import telegram_link
    try:
        return fn(telegram_link)
    except telegram_link.TgError as e:
        raise ApiError(400, str(e))


@route("POST", "/notify/telegram/connect")
def notify_tg_connect(ctx):
    return _tg(lambda L: L.connect(str(ctx.body.get("token", ""))[:2000]))


@route("GET", "/notify/telegram/chats")
def notify_tg_chats(ctx):
    return _tg(lambda L: {"chats": L.chats()})


@route("POST", "/notify/telegram/choose")
def notify_tg_choose(ctx):
    from app.services import notifier, telegram_link
    out = _tg(lambda L: L.choose(str(ctx.body.get("id", ""))))
    telegram_link.mark(fill_ts=time.time())      # bağlanmadan önceki işlemler topluca dökülmesin
    notifier.get_notifier().start()
    return out


@route("POST", "/notify/telegram/want")
def notify_tg_want(ctx):
    return _tg(lambda L: L.set_want(ctx.body))


@route("POST", "/notify/telegram/unlink")
def notify_tg_unlink(ctx):
    return _tg(lambda L: L.unlink())


@route("POST", "/notify/telegram/public")
def notify_tg_public(ctx):
    """Herkese açık ders kanalı: seç (id), yer değiştir, ayır, iletişim adı, dersi şimdi paylaş."""
    from app.services import public_channel
    b = ctx.body
    acts = {"sec": lambda L: L.choose_public(str(b.get("id", ""))), "degistir": lambda L: L.swap(), "ayir": lambda L: L.drop_public(),
            "iletisim": lambda L: L.set_contact(str(b.get("name", ""))[:80]), "ders": lambda L: public_channel.send_lesson()}
    if b.get("act") not in acts:
        raise ApiError(400, "Bilinmeyen istek")
    return _tg(acts[b["act"]])


@route("POST", "/notify/telegram/sade")
def notify_tg_sade(ctx):
    """İkinci bot (sade işlem kanalı): anahtar, kanal ara, seç, ayır."""
    from app.services import notifier, sade_kanal as S, telegram_link as L_
    b = ctx.body
    acts = {"bot": lambda: S.connect(str(b.get("token", ""))[:2000]), "ara": lambda: {"chats": [] if S.linked() else S.chats(), "durum": S.view()}, "sec": lambda: S.choose(str(b.get("id", ""))), "ayir": S.unlink,
            "kanal_ara": lambda: {"chats": [] if S.kanal() else [c for c in S.chats() if c["type"] != "private" and c["id"] not in (L_.creds()[1], L_.public())], "durum": S.view()}, "kanal_sec": lambda: S.add_channel(str(b.get("id", ""))), "kanal_ayir": S.drop_channel}
    if b.get("act") not in acts:
        raise ApiError(400, "Bilinmeyen istek")
    out = _tg(lambda L: acts[b["act"]]())
    if b["act"] in ("bot", "sec"):
        notifier.get_notifier().start()
    return out


@route("POST", "/notify/whatsapp")
def notify_wa(ctx):
    """Kullanıcının kendi WhatsApp'ı: bagla (numara ve kod) ya da ayir."""
    from app.services import notifier, whatsapp as W
    b = ctx.body
    if b.get("act") == "ayir":
        return _tg(lambda L: W.unlink())
    if b.get("act") != "bagla":
        raise ApiError(400, "Bilinmeyen istek")
    out = _tg(lambda L: W.connect(str(b.get("phone", ""))[:30], str(b.get("key", ""))[:60]))
    notifier.get_notifier().start()
    return out


@route("POST", "/notify/telegram/video")
def notify_tg_video(ctx):
    """Goril spiker şimdi bir bülten hazırlayıp kanala göndersin."""
    from app.services import goril_spiker
    return _tg(lambda L: goril_spiker.ask())


@route("POST", "/notify/telegram/market")
def notify_tg_market(ctx):
    """Bir piyasanın BUY / SELL / HOLD resmi: Ajan Ordusu listesi (name), Emir Masası (desk), Ajan Masası (market + symbol, açık işlemde pos)."""
    from app.services import market_card, telegram_link
    try:
        b = {k: str(ctx.body.get(k) or "") for k in ("name", "market", "symbol", "tf", "pos")}
        if b["name"]:
            return market_card.send(b["name"])
        if ctx.body.get("desk"):
            return market_card.send_desk(b["market"], b["symbol"])
        return market_card.send_agent(b["market"], b["symbol"], b["tf"] or "1h", b["pos"])
    except telegram_link.TgError as e:
        raise ApiError(400, str(e))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, "Bu piyasanın fiyatı şu an alınamadı, birazdan tekrar dene") from exc


@route("GET", "/econ/alerts")
def econ_alerts(ctx):
    """Sıradaki Fed kararı ve önemli veriler."""
    from app.services import econ_alert
    return econ_alert.upcoming()


@route("POST", "/notify/telegram/econ")
def notify_tg_econ(ctx):
    from app.services import econ_alert
    return _tg(lambda L: econ_alert.send_list())


@route("GET", "/notify/telegram-id")
def notify_tg_id(ctx):
    """Bota Telegram'da /start yazdıktan sonra sohbet numaranı bulur (token .env'den okunur)."""
    from app.services import notifier
    if not notifier._env("TELEGRAM_BOT_TOKEN"):
        raise ApiError(400, "TELEGRAM_BOT_TOKEN .env içinde tanımlı değil")
    try:
        cid = notifier.telegram_chat_id()
    except Exception as e:  # noqa: BLE001
        raise ApiError(502, f"Telegram'a ulaşılamadı ({type(e).__name__})")
    return {"chat_id": cid, "hint": "" if cid else "Önce Telegram'da botuna /start yaz, sonra yenile."}


@route("POST", "/notify/test")
def notify_test(ctx):
    from app.services import notifier
    n = notifier.get_notifier()
    if not notifier.channels():
        raise ApiError(400, "Hiçbir bildirim kanalı ayarlı değil (Bildirimler sayfasından bağla)")
    return {"result": n.deliver(n.summary_text())}


@route("GET", "/ai/opportunities")
def ai_opportunities(ctx):
    from app.ai import opportunity_scanner
    from app.services import ticker
    return {"rows": opportunity_scanner.scan(T().store, ticker.get_ticker().ticks, 30)}


@route("GET", "/ai/correlation")
def ai_correlation(ctx):
    from app.ai import correlation
    from app.services import market_feed
    return correlation.report(correlation.fetch_series(market_feed.get_frame))


@route("GET", "/ai/portfolio")
def ai_portfolio(ctx):
    import numpy as np
    from app.ai import correlation, opportunity_scanner, portfolio_optimizer
    from app.services import market_feed, ticker
    t = T()
    picks = [(p["market"], p["symbol"]) for p in t.account_view()["open_positions"]]
    for o in opportunity_scanner.scan(t.store, ticker.get_ticker().ticks, 12):
        if (o["market"], o["symbol"]) not in picks and len(picks) < 8:
            picks.append((o["market"], o["symbol"]))
    series = {}
    for m, s in picks:
        try:
            f = market_feed.get_frame(m, s, "1d", 150)
            series[s] = (f.t, f.c)
        except Exception:
            continue
    names, rets = correlation.aligned_returns(series) if len(series) >= 2 else (list(series), np.zeros((0, 0)))
    res = portfolio_optimizer.optimize(names, rets) if len(rets) else {"ok": False, "error": "Yeterli ortak veri yok (en az 2 varlık)"}
    res["source"] = "açık pozisyonlar + en iyi fırsatlar"
    return res


@route("GET", "/ai/predictions")
def ai_predictions(ctx):
    from app.ai import prediction_tracker, self_learning
    from app.decision.decision_engine import BASE_WEIGHTS
    st = prediction_tracker.stats(T().store, ctx.q.get("sim") == "1")
    st["suggestions"] = self_learning.suggest(st["leaderboard"], BASE_WEIGHTS)
    return st


@route("GET", "/ai/report")
def ai_report(ctx):
    from app.ai import daily_report
    from app.services import news_feed, ticker
    nf = news_feed.get_feed().snapshot(8)["items"]
    r = daily_report.build(T(), ticker.get_ticker().ticks, nf)
    r["text"] = daily_report.to_text(r)
    return r


@route("POST", "/ai/report/send")
def ai_report_send(ctx):
    from app.services import notifier
    if not notifier.channels():
        raise ApiError(400, "Bildirim kanalı ayarlı değil (Bildirimler sayfasına bak)")
    return {"result": notifier.get_notifier().deliver(ai_report(ctx)["text"][:3500])}


@route("GET", "/ai/insight")
def ai_insight(ctx):
    from app.ai import api as ai
    market, symbol = _market_symbol(ctx.q)
    r = ai.insight(market, symbol)
    if not r.get("ok"):
        raise ApiError(502, r.get("error", "Analiz yapılamadı"))
    return clean(r)


@route("GET", "/ai/regime")
def ai_regime(ctx):
    from app.ai import api as ai
    return ai.regime()


@route("POST", "/ai/backtest")
def ai_backtest(ctx):
    from app.ai import api as ai
    market, symbol = _market_symbol(ctx.body)
    try:
        return clean(ai.backtest(market, symbol, ctx.body.get("timeframe") or "1h"))
    except ValueError as e:
        raise ApiError(422, str(e))


@route("GET", "/auto")
def auto_status(ctx):
    from app.services import autotrader
    from app.execution import paper_trading
    st = autotrader.status(T().store)
    st["open"] = clean(paper_trading.positions(T().store, "open"))
    return st


@route("GET", "/trades")
def trades(ctx):
    from app.services import robots
    return clean(robots.trades_report(T(), ctx.q.get("status", "all"), ctx.q.get("market", ""), ctx.q.get("source", ""), ctx.q.get("horizon", ""), float(ctx.q.get("since") or 0)))


@route("GET", "/robots")
def robots_get(ctx):
    from app.services import robots
    return clean(robots.overview(T()))


@route("POST", "/robots/config")
def robots_cfg(ctx):
    from app.services import robots
    b = ctx.body or {}
    try:
        robots.set_cfg(T().store, str(b.get("market", "")), {k: v for k, v in b.items() if k != "market"})
    except (ValueError, TypeError) as e:
        raise ApiError(400, str(e))
    return clean(robots.overview(T()))


@route("POST", "/robots/quickstart")
def robots_quickstart(ctx):
    """Tek tıkla: dağıtılabilir bakiyeyi kurulmamış piyasa robotlarına eşit bölüp hepsini başlatır, otomatik işlemi açar (yalnız paper)."""
    from app.services import autotrader, robots
    ov = robots.overview(T())
    unset = [m["market"] for m in ov["markets"] if m["budget"] <= 0]
    free = max(0.0, ov["unallocated"])
    if unset and free > 0:
        # yalnızca robot kurulabilen piyasalara böl; her robota özsermayenin eşit payı
        share = float(int(free / len(unset)))
        for mk in unset:
            robots.set_cfg(T().store, mk, {"budget": share, "enabled": True})
    robots.set_cfg(T().store, "*", {"enabled": True})
    autotrader.set_enabled(T().store, True)
    return clean(robots.overview(T()))


@route("POST", "/auto/toggle")
def auto_toggle(ctx):
    from app.services import autotrader
    autotrader.set_enabled(T().store, bool(ctx.body.get("enabled")))
    return autotrader.status(T().store)


@route("GET", "/connectors")
def connectors(ctx):
    from app.integrations import connectors as cn
    return {"items": cn.status()}


@route("GET", "/global-markets")
def global_markets(ctx):
    from app.markets.registry import MACRO_REFS
    from app.services import market_feed as feed
    rows = []
    for k, (ysym, venue, label) in MACRO_REFS.items():
        try:
            f = feed.macro_frame(k, "1d", 5)
            last, prev = float(f.c[-1]), float(f.c[-2]) if len(f.c) > 1 else None
            rows.append({"key": k, "label": label, "price": last, "chg_pct": (last / prev - 1) * 100 if prev else None,
                         "simulated": bool(f.is_simulated), "delayed": bool(f.delayed), "source": f.source, "asof": float(f.t[-1])})
        except Exception as e:
            rows.append({"key": k, "label": label, "price": None, "error": str(e)[:80]})
    return {"items": rows}


@route("GET", "/context")
def context(ctx):
    from app.integrations import context_hub as ch
    return clean(ch.refresh(ctx.q.get("force") == "1"))


@route("GET", "/horizons")
def horizons(ctx):
    from app.services import horizon
    d = horizon.get_scanner().snapshot(ctx.q.get("market") or None, ctx.q.get("tier") or None)
    d["kill"] = bool(kill_switch.status(T().store).get("active"))
    return clean(d)


@route("GET", "/live-news")
def news(ctx):
    from app.services import news_feed
    nf = news_feed.get_feed()
    nf.start()
    return nf.snapshot(min(300, int(ctx.q.get("limit", 100))), ctx.q.get("source") or None, ctx.q.get("q") or None)


_POS = ("surge", "soar", "rally", "beat", "record high", "upgrade", "approve", "approval", "etf inflow", "rate cut", "jump", "gain", "yüksel", "rekor", "onay", "artış")
_NEG = ("plunge", "crash", "slump", "miss", "downgrade", "hack", "ban", "lawsuit", "rate hike", "war", "default", "bankrupt", "sell-off", "selloff", "düş", "çök", "yasak", "savaş")


@route("GET", "/commentary")
def commentary(ctx):
    from app.services import commentary as cm
    c = cm.get(T()); c.start()
    return clean(c.snapshot(int(ctx.q.get("limit", 40) or 40)))


@route("GET", "/brief")
def brief(ctx):
    from app.services import daily_brief
    try:
        d = daily_brief.get(T(), ctx.q.get("date"), ctx.q.get("refresh") == "1")
    except ValueError as e:
        raise ApiError(404, str(e))
    return clean({**d, "dates": daily_brief.dates(T().store)})


@route("GET", "/radar")
def radar(ctx):
    """Tek akışta öne çıkanlar: onaylı AL/SAT sinyalleri, yeni haberler, kritik uyarılar. Önem = güven × tazelik."""
    from app.services import horizon, news_feed, signal_watch as sw, ticker
    now = time.time()
    items: list[dict] = []
    try:
        for r in horizon.get_scanner().snapshot()["rows"][:80]:
            best = None
            for tf, h in r["h"].items():
                if h.get("tier") == "confirmed" and h.get("bias") in ("BUY", "SELL") and (best is None or h["conf"] > best[1]["conf"]):
                    best = (tf, h)
            if best:
                tf, h = best
                side = "AL" if h["bias"] == "BUY" else "SAT"
                items.append({"kind": "signal", "side": side, "title": f"{r['symbol']} · {side}", "sub": f"{r['name'] or r['market_name']} · {tf} onaylı · güven %{round(h['conf'] * 100) if h['conf'] <= 1 else round(h['conf'])}",
                              "ts": now, "score": 60 + (h["conf"] * 40 if h["conf"] <= 1 else h["conf"] * 0.4), "symbol": r["symbol"], "market": r["market"], "price": r.get("price"), "chg": r.get("chg"),
                              "href": f"#/market/{r['market']}/{r['symbol']}"})
    except Exception:
        pass
    try:
        tk = ticker.get_ticker().ticks
        for sg in sw.active_signals(T().store)[:40]:
            if sg["action"] not in ("BUY", "SELL", "AL", "SAT"):
                continue
            side = "AL" if sg["action"] in ("BUY", "AL") else "SAT"
            px, _ = sw.live_price(tk, sg)
            items.append({"kind": "plan", "side": side, "title": f"{sg['symbol']} · {side} planı", "sub": f"giriş/stop/hedef planlı · güven %{round((sg.get('confidence') or 0) * 100)}",
                          "ts": sg.get("created_ts") or now, "score": 55 + (sg.get("confidence") or 0) * 40, "symbol": sg["symbol"], "market": sg["market"], "price": px,
                          "href": f"#/market/{sg['market']}/{sg['symbol']}"})
    except Exception:
        pass
    try:
        nf = news_feed.get_feed(); nf.start()
        for n in nf.snapshot(40)["items"]:
            age_h = (now - n["ts"]) / 3600
            if age_h > 12:
                continue
            t = (n["title"] + " " + n.get("summary", "")).lower()
            pos, neg = sum(k in t for k in _POS), sum(k in t for k in _NEG)
            side = "AL" if pos > neg else "SAT" if neg > pos else "HABER"
            items.append({"kind": "news", "side": side, "title": n["title"], "sub": f"{n['source']} · anahtar-kelime tonu (kesin değil)", "ts": n["ts"], "summary": n.get("summary", ""),
                          "why": [f"Olumlu anahtar kelime: {k}" for k in _POS if k in t] + [f"Olumsuz anahtar kelime: {k}" for k in _NEG if k in t], "score": max(20, 52 - age_h * 3) + 4 * abs(pos - neg),
                          "href": n["link"], "external": True})
    except Exception:
        pass
    issues = 0
    for a in T().store.list("alert", 80):
        if a.get("kind") == "no_data":
            issues += 1
            continue
        if now - a["ts"] > 6 * 3600:
            continue
        lv = {"critical": 90, "warn": 58, "info": 30}.get(a.get("level"), 30)
        m = a["message"]
        side = "SAT" if " SAT" in m else "AL" if " AL" in m else "UYARI"
        items.append({"kind": "alert", "side": side, "title": m[:140], "sub": a.get("kind", ""), "ts": a["ts"], "score": lv, "summary": m, "level": a.get("level"), "symbol": a.get("symbol"), "market": a.get("market"),
                      "href": f"#/market/{a['market']}/{a['symbol']}" if a.get("market") and a.get("symbol") else ""})
    hidden = 0
    try:
        from app.services import signal_verify, ticker as _tk
        cand = [i for i in items if i["kind"] in ("signal", "plan") and i.get("symbol")]
        cand.sort(key=lambda i: -i["score"])
        res = signal_verify.verify_many(T(), [{"market": i["market"], "symbol": i["symbol"], "side": i["side"]} for i in cand[:16]], _tk.get_ticker().ticks)
        keep = []
        for i in items:
            if i["kind"] in ("signal", "plan") and i.get("symbol"):
                v = res.get(f"{i['market']}:{i['symbol']}:{i['side']}")
                if v:
                    i["verify"] = {k: v[k] for k in ("status", "score", "passed", "total")}
                    if v["status"] == "REJECTED":
                        hidden += 1
                        continue
                    if v["status"] == "WARN":
                        i["score"] -= 25
                    elif v["status"] == "VERIFIED":
                        i["score"] += 10
                else:
                    i["verify"] = {"status": "PENDING"}
                    i["score"] -= 5
            keep.append(i)
        items = keep
    except Exception:
        pass
    for it in items:
        it["rank"] = it["score"] - min(30, (now - it["ts"]) / 600)  # her 10 dk = -1 puan
    items.sort(key=lambda x: -x["rank"])
    seen, out = set(), []
    for it in items:
        k = (it["kind"], it["title"])
        if k in seen:
            continue
        seen.add(k); out.append(it)
    return clean({"items": out[:30], "data_issues": issues, "hidden_unverified": hidden, "ts": now,
                  "note": "Önem = güven × tazelik. Haber tonu yalnızca anahtar-kelimeye dayanır; sinyaller bilgi amaçlıdır, emir göndermez."})


@route("GET", "/radar/detail")
def radar_detail(ctx):
    """Radar kartına tıklanınca: neden bu sinyal? Kurul oyları, karşı tez, göstergeler, plan, senaryolar."""
    market, symbol = _market_symbol(ctx.q)
    r = T().analyze(market, symbol, None, persist=False)
    ind = r.get("indicators") or {}
    c = r.get("council") or {}
    dv = r.get("devil") or {}
    sc = r.get("scenarios") or {}
    checks = []
    if ind.get("rsi") is not None:
        v = ind["rsi"]; checks.append({"name": "RSI", "value": round(v, 1), "read": "aşırı alım" if v > 70 else "aşırı satım" if v < 30 else "güçlü" if v > 55 else "zayıf" if v < 45 else "nötr", "dir": -1 if v > 70 else 1 if v < 30 else 1 if v > 55 else -1 if v < 45 else 0})
    if ind.get("macd_hist") is not None:
        v = ind["macd_hist"]; checks.append({"name": "MACD histogram", "value": round(v, 4), "read": "yükseliş ivmesi" if v > 0 else "düşüş ivmesi", "dir": 1 if v > 0 else -1})
    if ind.get("ema20") and ind.get("ema50") and r.get("price"):
        pr = r["price"]; up = pr > ind["ema20"] > ind["ema50"]; dn = pr < ind["ema20"] < ind["ema50"]
        checks.append({"name": "EMA20/50 dizilimi", "value": f"{ind['ema20']:.4g} / {ind['ema50']:.4g}", "read": "fiyat üstte, yükseliş dizilimi" if up else "fiyat altta, düşüş dizilimi" if dn else "karışık", "dir": 1 if up else -1 if dn else 0})
    if ind.get("adx") is not None:
        v = ind["adx"]; checks.append({"name": "ADX (trend gücü)", "value": round(v, 1), "read": "güçlü trend" if v > 25 else "zayıf/yatay", "dir": 0})
    if ind.get("cmf") is not None:
        v = ind["cmf"]; checks.append({"name": "CMF (para akışı)", "value": round(v, 3), "read": "alıcı baskısı" if v > 0.05 else "satıcı baskısı" if v < -0.05 else "dengeli", "dir": 1 if v > 0.05 else -1 if v < -0.05 else 0})
    ver = None
    side = {"BUY": "AL", "SELL": "SAT"}.get(r.get("action"))
    if side:
        from app.services import signal_verify, ticker as _tk
        try:
            ver = signal_verify.verify(T(), market, symbol, side, _tk.get_ticker().ticks.get(f"{market}:{symbol}"))
        except Exception:
            ver = None
    return clean({"verify": ver, "market": market, "symbol": symbol, "name": r.get("name"), "price": r.get("price"), "action": r.get("action"), "action_label": r.get("action_label"),
                  "confidence": r.get("confidence"), "timeframe": r.get("timeframe"), "regime": (r.get("regime") or {}).get("label"),
                  "reasons": (r.get("reasons") or [])[:6], "blockers": r.get("blockers") or [],
                  "council": {"summary": c.get("summary"), "buy": c.get("buy_votes"), "sell": c.get("sell_votes"), "agents": c.get("agents") or []},
                  "devil": {"verdict": dv.get("verdict"), "thesis": dv.get("thesis"), "args": [a.get("text") for a in dv.get("arguments") or []], "invalidation": (dv.get("invalidation") or {}).get("text")},
                  "checks": checks, "plan": r.get("plan"), "scenarios": sc.get("scenarios"), "horizon_text": sc.get("horizon_text"),
                  "smart_money": (r.get("smart_money") or {}).get("label"), "data": r.get("data"), "simulated": (r.get("data") or {}).get("is_simulated")})


@route("GET", "/decisions")
def decisions(ctx):
    rows = T().store.list("decision", min(200, int(ctx.q.get("limit", 50))))
    return {"decisions": [T().summary(r) for r in rows]}


@route("GET", "/decisions/{id}")
def decision_get(ctx):
    d = T().store.get("decision", ctx.path["id"])
    if not d:
        raise ApiError(404, "Karar bulunamadı")
    return d


@route("POST", "/decisions/{id}/approve")
def approve(ctx):
    try:
        return clean(T().approve_paper(int(ctx.path["id"]), ctx.user))
    except LookupError as exc:
        raise ApiError(404, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc


@route("GET", "/paper/account")
def paper_account(ctx):
    acc = T().account_view()
    closed = paper_trading.positions(T().store, "closed")[:50]
    return clean({"account": acc, "closed": closed, "kill_switch": kill_switch.status(T().store)})


@route("POST", "/paper/close/{id}")
def paper_close(ctx):
    pid = int(ctx.path["id"])
    p = T().store.get("position", str(pid))
    if not p or p["status"] != "open":
        raise ApiError(404, "Açık pozisyon yok")
    px = T().price_of(p["market"], p["symbol"]) or p["mark"]
    return clean(paper_trading.close_position(T().store, pid, px, f"manuel kapatma ({ctx.user})"))


def _lot(fn):
    from app.services import lot_desk, ticker
    try:
        return clean(fn(lot_desk, ticker.get_ticker().ticks))
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc


@route("GET", "/lot")
def lot_view(ctx):
    return _lot(lambda L, ticks: L.view(T(), ticks))


@route("POST", "/lot/open")
def lot_open(ctx):
    b = ctx.body
    return _lot(lambda L, ticks: L.open_trade(T(), ticks, b.get("item"), b.get("side"), b.get("lot"), b.get("sl"), b.get("tp"), b.get("ref")))


def _egitim(fn):
    from app.services import academy
    try:
        fn(academy, T().store)
        return academy.view(T().store)
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc


@route("GET", "/egitim")
def egitim_view(ctx):
    return _egitim(lambda A, st: None)


@route("POST", "/egitim/ogrenci")
def egitim_add(ctx):
    return _egitim(lambda A, st: A.add(st, ctx.body.get("name"), ctx.body.get("package"), ctx.body.get("fee")))


@route("POST", "/egitim/ogrenci/{id}/{is}")
def egitim_do(ctx):
    sid, b = ctx.path["id"], ctx.body
    do = {"odeme": lambda A, st: A.pay(st, sid, b.get("amount")), "odeme-geri": lambda A, st: A.unpay(st, sid),
          "ders": lambda A, st: A.lesson(st, sid, b.get("lesson")), "sil": lambda A, st: A.remove(st, sid)}.get(ctx.path["is"])
    if not do:
        raise ApiError(404, "Böyle bir işlem yok")
    return _egitim(do)


@route("POST", "/egitim/islem")
def egitim_trade(ctx):
    """Adım adım derste açılan sanal işlem: her adım onaylanmadan sunucu da kabul etmez."""
    from app.services import academy
    b, who = ctx.body, str(ctx.body.get("student") or "")
    if b.get("approved") != ["urun", "yon", "lot", "sl", "tp", "son"]:
        raise ApiError(422, "Bütün adımlar onaylanmadan işlem açılmaz")
    if who and not academy.exists(T().store, who):
        raise ApiError(409, "Bu öğrenci kayıtlı değil")
    return _lot(lambda L, ticks: L.open_trade(T(), ticks, b.get("item"), b.get("side"), b.get("lot"), b.get("sl"), b.get("tp"), b.get("ref"), lesson=who or "kendim"))


@route("POST", "/lot/close/{id}")
def lot_close(ctx):
    return _lot(lambda L, ticks: L.close_trade(T(), ticks, int(ctx.path["id"])))


@route("POST", "/lot/reset")
def lot_reset(ctx):
    if ctx.body.get("confirm") != "SIFIRLA":
        raise ApiError(422, "Onay için confirm='SIFIRLA' gönderin")
    _lot(lambda L, ticks: L.reset(T().store))
    return {"ok": True}


@route("POST", "/paper/reset")
def paper_reset(ctx):
    if ctx.body.get("confirm") != "SIFIRLA":
        raise ApiError(422, "Onay için confirm='SIFIRLA' gönderin")
    paper_trading.reset_account(T().store)
    T().store.put("kill", "main", {"active": False, "reason": "", "tripped_ts": None, "by": ctx.user})
    return {"ok": True}


@route("GET", "/backup")
def backup_get(ctx):
    from app.services import backup
    return Response(json.dumps(backup.export(T().store), ensure_ascii=False), media_type="application/json", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})   # sayılar yuvarlanmaz


@route("GET", "/backup/info")
def backup_info(ctx):
    from app.services import backup
    return {**backup.summary(T().store), "hosted": bool(os.environ.get("RENDER"))}


@route("POST", "/backup/restore")
def backup_restore(ctx):
    from app.services import backup
    if ctx.body.get("confirm") != "GERI-YUKLE":
        raise ApiError(422, "Onay için confirm='GERI-YUKLE' gönderin")
    return backup.restore(T().store, ctx.body.get("backup"))


backup_restore.max_body = 8_000_000


@route("GET", "/risk/status")
def risk_status(ctx):
    cfg = runtime.CFG
    acc = T().account_view()
    return clean({"kill_switch": kill_switch.status(T().store), "account": {k: v for k, v in acc.items() if k != "open_positions"},
                  "limits": {"risk_per_trade_pct": cfg.risk_per_trade_pct, "max_position_pct": cfg.max_position_pct, "max_daily_loss_pct": cfg.max_daily_loss_pct,
                             "max_drawdown_pct": cfg.max_drawdown_pct, "max_open_positions": cfg.max_open_positions, "max_market_exposure_pct": cfg.max_market_exposure_pct,
                             "min_net_reward_risk": cfg.min_net_reward_risk, "min_confidence": cfg.min_confidence, "max_data_age_factor": cfg.max_data_age_factor}})


@route("POST", "/risk/kill/trip")
def kill_trip(ctx):
    d = kill_switch.trip(T().store, str(ctx.body.get("reason") or "Kullanıcı tarafından durduruldu"), ctx.user)
    T().add_alert("critical", "kill_switch", f"KILL SWITCH elle devreye alındı ({ctx.user})")
    return d


@route("POST", "/risk/kill/reset")
def kill_reset(ctx):
    try:
        d = kill_switch.reset(T().store, T().account_view(), ctx.user)
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc
    T().add_alert("info", "kill_switch", f"Kill Switch sıfırlandı ({ctx.user})")
    return d


@route("POST", "/backtest")
def backtest(ctx):
    b = ctx.body
    market, symbol = _market_symbol(b)
    tf = b.get("timeframe") or "1h"
    if tf not in ("1h", "1d"):
        raise ApiError(422, "Backtest için 1h veya 1d seçin")
    try:
        f = feed.get_frame(market, symbol, tf, 1500)
    except Exception as exc:
        raise ApiError(502, f"Veri alınamadı: {exc}") from exc
    if len(f) < 450:
        raise ApiError(422, f"Backtest için en az 450 mum gerekir (mevcut {len(f)})")
    mdef = get_market(market)
    try:
        params = {k: float(b[k]) for k in ("entry_th", "stop_atr", "target_r", "risk_pct") if b.get(k) not in (None, "")}
    except (TypeError, ValueError) as exc:
        raise ApiError(422, "Parametreler sayısal olmalı") from exc
    if not (0.05 <= params.get("entry_th", 0.3) <= 0.9 and 0.5 <= params.get("stop_atr", 2) <= 6 and 0.5 <= params.get("target_r", 2.5) <= 8 and 0.05 <= params.get("risk_pct", 0.5) <= 3):
        raise ApiError(422, "Parametre aralığı geçersiz")
    pre = backtest_engine.score_series(f)
    res = backtest_engine.run(f, mdef, params, pre=pre)
    wf = walk_forward.run(f, mdef, params)
    mc = monte_carlo.trade_bootstrap(res["trades_list"])
    return clean({"market": market, "symbol": symbol, "timeframe": tf, "source": f.source, "simulated": f.is_simulated, "bars": len(f), "result": {**res, "trades_list": res["trades_list"][-100:]},
                  "walk_forward": wf, "monte_carlo": mc,
                  "warnings": ["Backtest yalnızca teknik motoru test eder; haber/analist/temel veriler geçmiş için noktasal (point-in-time) saklanmadığından dahil edilmez.",
                               "Geçmiş performans geleceği garanti etmez." + (" Veri SİMÜLASYON olduğundan sonuçlar gerçek piyasa performansı değildir." if f.is_simulated else "")]})


@route("POST", "/strategies/evaluate")
def strategies_evaluate(ctx):
    b = ctx.body
    market, symbol = _market_symbol(b)
    tf = b.get("timeframe") or "1d"
    if tf not in ("1h", "1d"):
        raise ApiError(422, "1h veya 1d seçin")
    try:
        f = feed.get_frame(market, symbol, tf, 1500)
    except Exception as exc:
        raise ApiError(502, f"Veri alınamadı: {exc}") from exc
    crypto = market == "crypto"
    ppy = (8760 if crypto else 1638) if tf == "1h" else (365 if crypto else 252)
    try:
        cost = float(b.get("cost_pct", 0.1)) / 100
    except (TypeError, ValueError) as exc:
        raise ApiError(422, "Maliyet sayısal olmalı") from exc
    if not 0 <= cost <= 0.02:
        raise ApiError(422, "Maliyet %0–2 arasında olmalı")
    try:
        res = strat.evaluate(f, ppy, cost, min_bars=400)
    except ValueError as exc:
        raise ApiError(422, str(exc)) from exc
    return clean({"market": market, "symbol": symbol, "timeframe": tf, "source": f.source, "simulated": f.is_simulated,
                  **res, "warnings": ["Sıralama yalnızca görülmemiş TEST diliminde yapılır; parametreler eğitim diliminde seçilir.",
                                      "Geçmiş performans geleceği garanti etmez; birkaç işlemle elde edilen sonuçlar güvenilir sayılmaz.",
                                      "Sanal (paper) analizdir; gerçek emir gönderilmez."] + (["Veri SİMÜLASYON — sonuçlar gerçek değildir."] if f.is_simulated else [])})


@route("GET", "/news")
def news(ctx):
    now = time.time()
    rows = T().sources.recent_news(60)
    if not rows:                                             # gerçek haber sitelerinin canlı akışı
        from app.services import news_feed
        rows = [{"title": r["title"], "domain": r["source"], "verification_status": "unverified", "sentiment_score": None, "published_ts": r["ts"]}
                for r in news_feed.get_feed().snapshot(60)["items"]]
    return {"news": [{"title": r["title"], "domain": r["domain"], "status": r["verification_status"], "sentiment": r["sentiment_score"], "trust": r.get("trust"),
                      "age_hours": (now - r["published_ts"]) / 3600, "symbols": r.get("symbols", [])[:4]} for r in rows]}


@route("GET", "/analysts")
def analysts(ctx):
    from app.analysis.analyst_engine import reputation
    out = []
    for k, s in T().sources.analyst_stats().items():
        rep, w = reputation(s["n"], s["correct"])
        out.append({"name": s["name"], "resolved": s["n"], "correct": s["correct"], "raw_accuracy_pct": (s["correct"] / s["n"] * 100) if s["n"] else None,
                    "shrunk_accuracy_pct": rep * 100, "weight": w})
    out.sort(key=lambda r: -r["weight"])
    return {"analysts": out, "note": "Az sayıda sonuçlanmış tahmini olan analistler düşük ağırlık alır (Beta öncül ile daraltılmış doğruluk)."}


@route("PUT", "/fundamentals")
def put_fundamentals(ctx):
    b = ctx.body
    sym = str(b.get("symbol", "")).strip()
    if not sym:
        raise ApiError(422, "symbol gerekli")
    doc = {"symbol": sym, "as_of_ts": time.time(), "source": str(b.get("source") or "manuel giriş")}
    for k in ("pe", "pb", "ev_ebitda", "debt_equity", "roe", "rev_growth", "net_margin", "fcf_yield"):
        if b.get(k) not in (None, ""):
            try:
                doc[k] = float(b[k])
            except (TypeError, ValueError) as exc:
                raise ApiError(422, f"{k} sayısal olmalı") from exc
    T().store.put("fundamental", sym.upper(), doc)
    return {"ok": True, "saved": doc}


@route("GET", "/alerts")
def alerts(ctx):
    return {"alerts": T().store.list("alert", min(200, int(ctx.q.get("limit", 60))))}


@route("GET", "/monitor")
def monitor_status(ctx):
    return {"monitor": dict(_MONITOR.state) if _MONITOR else None, "feed_errors": feed.feed_errors(), "data_mode": runtime.CFG.data_mode}


@route("POST", "/monitor/scan")
def monitor_scan(ctx):
    if not _MONITOR:
        raise ApiError(503, "İzleyici başlatılmadı")
    return _MONITOR.scan_once()


RULES = [
    ("Veri güncel değilse işlem sinyali üretilmez", "analysis/data_quality.py · risk/risk_gate.py", "aktif"),
    ("Kaynaklar çelişiyorsa belirsizlik gösterilir", "decision/independent_auditor.py (ENGINE_CONFLICT)", "aktif"),
    ("Doğrulanmamış habere dayanarak işlem yapılmaz", "intelligence/news_engine.py · independent_auditor.py", "aktif"),
    ("Yetersiz likiditede işlem açılmaz", "intelligence/liquidity_intelligence.py · risk_gate.py", "aktif (OHLCV tabanlı; emir defteri yok)"),
    ("Komisyon, spread ve kayma hesaba katılır", "risk/costs.py · decision/trade_plan.py · backtesting", "aktif"),
    ("Her işlem için stop-loss ve risk limiti hesaplanır", "decision/trade_plan.py · risk/position_sizing.py", "aktif"),
    ("Günlük/toplam kayıp sınırında sistem durur", "risk/kill_switch.py", "aktif"),
    ("Her kararın nedeni ve kullanılan veri saklanır", "services/terminal.py (decision kayıtları)", "aktif"),
    ("Geleceği biliyormuş gibi test yapılmaz", "backtesting/ (sonraki mumda dolum, walk-forward)", "aktif"),
    ("İlk aşamada gerçek para yok; simülasyon + paper", "execution/broker_adapters (gerçek emir kodu yok)", "aktif"),
]


@route("GET", "/rules")
def rules(ctx):
    return {"rules": [{"no": i + 1, "text": t, "where": w, "status": s} for i, (t, w, s) in enumerate(RULES)]}


# ------------------------------------------------------------------ plumbing
HEAVY = {"ai_opportunities", "ai_correlation", "ai_portfolio", "ai_insight", "ai_regime", "ai_report", "scan", "analysis", "radar", "agents_army", "agents_dip",
         "agents_playbook", "dt_scan", "intraday_route", "updown_route"}
_TURN, _FRESH = threading.Lock(), {}


def _turn(handler, ctx, request):
    """Zayıf sunucuda ağır sayfalar sırayla hesaplanır; aynı istek 45 sn içinde yeniden gelirse hazır cevap döner."""
    if handler.__name__ not in HEAVY or request.method != "GET" or not runtime.light():
        return handler(ctx)
    key = (ctx.user, request.url.path, tuple(sorted(ctx.q.items())))
    with _TURN:
        c = _FRESH.get(key)
        if c and time.time() - c[0] < 45:
            return c[1]
        data = handler(ctx)
        for k in [k for k, v in _FRESH.items() if time.time() - v[0] > 45]:
            del _FRESH[k]
        _FRESH[key] = (time.time(), data)
        return data


def _make_endpoint(handler, auth: bool):
    async def endpoint(request: Request) -> Response:
        try:
            ctx = SimpleNamespace(q=dict(request.query_params), path=dict(request.path_params), body={}, user=None,
                                  ip=request.client.host if request.client else "?")
            if auth:
                h = request.headers.get("authorization", "")
                user = security.decode_token(T().store, h[7:]) if h.lower().startswith("bearer ") else None
                if not user or not T().store.get("user", user):
                    raise ApiError(401, "Oturum geçersiz veya süresi dolmuş")
                ctx.user = user
            if request.method in ("POST", "PUT", "PATCH"):
                raw = await request.body()
                if len(raw) > getattr(handler, "max_body", 100_000):
                    raise ApiError(413, "İstek çok büyük")
                if raw:
                    try:
                        ctx.body = json.loads(raw)
                    except ValueError as exc:
                        raise ApiError(400, "Geçersiz JSON") from exc
                    if not isinstance(ctx.body, dict):
                        raise ApiError(400, "JSON nesnesi bekleniyor")
            # sağlık cevabı sıra beklemez: geç kalırsa Render sunucuyu yeniden başlatır
            data = handler(ctx) if handler.__name__ == "health" else await run_in_threadpool(_turn, handler, ctx, request)
            return data if isinstance(data, Response) else _json(data)
        except ApiError as e:
            return _json({"error": e.message}, e.status)
        except (KeyError, LookupError) as e:
            if type(e).__name__ == "ZoneInfoNotFoundError":
                return _json({"error": "Saat dilimi verisi eksik: 'pip install tzdata' çalıştırıp sunucuyu yeniden başlatın"}, 500)
            return _json({"error": str(e).strip("'\"") or "Bulunamadı"}, 404)
        except ValueError as e:
            return _json({"error": str(e)}, 400)
        except Exception as e:  # never leak internals
            import logging
            logging.getLogger("terminal").exception("unhandled error in %s", handler.__name__)
            return _json({"error": f"Sunucu hatası ({type(e).__name__})"}, 500)
    return endpoint


def _json(data, status: int = 200) -> Response:
    body = json.dumps(clean(data), allow_nan=False, default=str, ensure_ascii=False)
    return Response(body, status_code=status, media_type="application/json", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


async def stream_endpoint(request: Request) -> Response:
    """Server-Sent Events: tarama sonuçları, fiyatlar ve uyarılar anlık akar. Kimlik: Authorization başlığı (fetch ile okunur)."""
    import asyncio

    from starlette.responses import StreamingResponse

    h = request.headers.get("authorization", "")
    user = security.decode_token(T().store, h[7:]) if h.lower().startswith("bearer ") else None
    if not user or not T().store.get("user", user):
        return _json({"error": "Oturum geçersiz veya süresi dolmuş"}, 401)

    async def gen():
        seq = events.last_seq()
        yield "retry: 5000\n\n"
        yield "event: hello\ndata: " + json.dumps({"seq": seq, "ts": time.time()}) + "\n\n"
        idle = 0
        while True:
            if await request.is_disconnected():
                return
            batch = events.since(seq)
            for e in batch:
                seq = e["seq"]
                yield f"id: {seq}\nevent: {e['type']}\ndata: " + json.dumps(clean(e["data"]), allow_nan=False, default=str, ensure_ascii=False) + "\n\n"
            idle = 0 if batch else idle + 1
            if idle >= 15:
                idle = 0
                yield ": ping\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------- AMD / NVIDIA bağımsız istihbarat robotları
def _co(ctx):
    from app.services import company_ai
    try:
        return company_ai.robot(ctx.path["co"])
    except LookupError as e:
        raise ApiError(404, str(e))


@route("GET", "/phone-info", auth=False)
def phone_info(ctx):
    import socket
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); ips.append(s.getsockname()[0]); s.close()
    except Exception:
        pass
    try:
        ips += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except Exception:
        pass
    port = os.getenv("PORT", "8000")
    ips = list(dict.fromkeys(i for i in ips if not i.startswith(("127.", "169.254."))))   # ilk sıra = Wi-Fi'ye çıkan asıl adres
    return {"urls": [f"http://{i}:{port}/app/" for i in ips], "port": port, "note": "Telefon ve bilgisayar aynı Wi-Fi'de olmalı; sunucu 'telefon' kipinde başlatılmış olmalı."}


@route("GET", "/live-quotes")
def live_quotes_status(ctx):
    from app.services import live_quotes, ticker
    q = live_quotes.get_quotes()
    fh, td = q.keys()
    tk = ticker.get_ticker().ticks
    now = time.time()
    return clean({"keys": {"finnhub": bool(fh), "twelvedata": bool(td)}, "status": q.status,
                  "ticks": {k: {"price": v[0], "change_pct": v[1], "age_s": round(now - v[2], 1)} for k, v in tk.items() if k.split(":")[1] in live_quotes.FH_PRIMARY + live_quotes.FH_SECONDARY + live_quotes.TD_FX}})


# ------------------------------------------------------------------ Kripto Robotu · indikatörler · küresel kaynaklar
@route("GET", "/ind")
def ind_catalog(ctx):
    from app.analysis.indicators_ext import compute_catalog
    market, symbol = _market_symbol(ctx.q)
    tf = ctx.q.get("tf") or get_market(market).default_tf
    try:
        f = feed.get_frame(market, symbol, tf, 500)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc
    cat = compute_catalog(f)
    return clean({**cat, "market": market, "symbol": symbol, "tf": tf, "source": f.source, "simulated": bool(f.is_simulated), "delayed": bool(f.delayed), "note": f.note,
                  "last_candle_ts": float(f.t[-1]) if len(f.t) else None})


@route("GET", "/desk/sectors")
def desk_sectors(ctx):
    from app.services import desk
    return clean(desk.sectors())


@route("GET", "/desk/board")
def desk_board(ctx):
    from app.services import desk_engine
    q = ctx.q
    try:
        after = int(q.get("after") or 0)
        limit = max(1, min(int(q.get("limit") or 400), 600))
    except ValueError:
        raise ApiError(400, "after/limit sayı olmalı") from None
    action = (q.get("action") or "").upper()
    if action and action not in ("BUY", "SELL", "HOLD"):
        raise ApiError(400, "action BUY/SELL/HOLD olmalı")
    return clean(desk_engine.get_engine().board(q.get("market") or "", action, after, limit))


@route("GET", "/agents/options")
def agents_options(ctx):
    """Gün içi zamanlama: her ajan, her zaman diliminde teker teker AL / SAT / BEKLE oyu verir (agent_desk çıktısından)."""
    from app.services import agent_desk
    market, symbol = _market_symbol(ctx.q)
    tfs, agents, final, sim = ["15m", "1h", "4h", "1d"], {}, {}, False
    for tf in tfs:
        try:
            o = agent_desk.run(market, symbol, tf)
        except Exception:  # noqa: BLE001
            continue
        sim = sim or bool(o.get("simulated"))
        final[tf] = {"action": "BUY" if o["side"] == "LONG" else "SELL" if o["side"] == "SHORT" else "HOLD", "go": bool(o["go"])}
        for a in o["agents"]:
            if a["id"] == "taker":
                continue
            from app.services import personas
            pp = personas.get(a["id"]); ag = agents.setdefault(a["id"], {"id": a["id"], "name": f'{pp["name"]} · {a["name"]}', "role": a["role"], "by_tf": {}})
            ag["by_tf"][tf] = {"action": "BUY" if a["vote"] == "LONG" else "SELL" if a["vote"] == "SHORT" else "HOLD", "score": a.get("score"), "say": a.get("say", "")}
    return clean({"market": market, "symbol": symbol, "tfs": tfs, "agents": list(agents.values()), "final": final, "simulated": sim})


@route("GET", "/agents/desk")
def agents_desk(ctx):
    from app.services import agent_desk, agent_playbook
    market, symbol = _market_symbol(ctx.q)
    try:
        equity = float(ctx.q.get("equity") or 10000)
        out = agent_desk.run(market, symbol, ctx.q.get("tf") or get_market(market).default_tf, equity)
        out["playbook"] = agent_playbook.build(out, equity)   # sinyale göre seçenekler ve adımlar (aynı hesaptan)
        return clean(out)
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc


@route("GET", "/content/plan")
def content_plan(ctx):
    """YouTube Shorts / TikTok senaryosu: kind=day (günün sanal sonuçları) veya kind=series&ep=0..5 (nasıl çalışır)."""
    from app.services import agent_trader, content_agents
    if (ctx.q.get("kind") or "day") == "series":
        try:
            return clean(content_agents.series_script(int(ctx.q.get("ep") or 0)))
        except ValueError:
            raise ApiError(400, "ep sayı olmalı") from None
    return clean(content_agents.day_script(agent_trader.get_trader().account(0)))


@route("GET", "/newsroom/state")
def newsroom_state(ctx):
    """Yayın Odası: 24 ajan, canlı sohbet akışı (after=<son id>), kurallar, videolar."""
    from app.services import newsroom
    try:
        after = int(ctx.q.get("after") or 0)
    except ValueError:
        raise ApiError(400, "after sayı olmalı") from None
    return clean(newsroom.get_newsroom().state(after))


@route("GET", "/newsroom/journal")
def newsroom_journal(ctx):
    """Kayıt defteri: tüm ajan mesajları (kalıcı)."""
    from app.services import newsroom
    return clean({"items": newsroom.get_newsroom().journal(int(ctx.q.get("limit") or 1000))})


@route("POST", "/newsroom/pause")
def newsroom_pause(ctx):
    from app.services import newsroom
    n = newsroom.get_newsroom()
    n.paused = bool((ctx.body or {}).get("paused"))
    return {"paused": n.paused}


@route("GET", "/newsroom/calendar")
def newsroom_calendar(ctx):
    """Ekonomik takvim: yaklaşan/yeni olaylar + beklenti analizi (kural tabanlı). Takvim alınamazsa events boş + error."""
    from app.services import econ_video
    from app.services import newsroom
    r = econ_video.upcoming(int(ctx.q.get("limit") or 14)); r["status"] = econ_video.status(newsroom.get_newsroom().done_cal)
    return clean(r)


@route("POST", "/newsroom/calendar/video")
def newsroom_calendar_video(ctx):
    """body: {id, mode?: pre|post}. Seçilen takvim olayı için beklenti/sonuç videosu üretir (arka planda)."""
    import threading

    from app.services import econ_video, studio_crew, video_render
    b = ctx.body or {}
    ev = econ_video.find(str(b.get("id") or ""))
    if not ev:
        raise ApiError(404, "Olay bulunamadı (takvim yenilenmiş olabilir)")
    mode = b.get("mode") or ("post" if ev["actual"] else "pre")
    if mode not in ("pre", "post") or (mode == "post" and not ev["actual"]):
        raise ApiError(400, "mode pre veya post olmalı; post için olay açıklanmış olmalı")
    c = studio_crew.get_crew(); st = video_render.tools_status()
    if not (st["pillow"] and st["ffmpeg"]):
        raise ApiError(503, "Video için Pillow ve ffmpeg gerekir: pip install Pillow imageio-ffmpeg")
    if c.busy:
        raise ApiError(409, "Bir video zaten üretiliyor, bitmesini bekleyin")
    threading.Thread(target=lambda: c.make_calendar(ev, mode), daemon=True).start()
    return {"started": True, "event": ev["id"], "mode": mode, "note": "Video arka planda üretiliyor; İçerik Stüdyosu ve Yayın Odası'nda görünür."}


@route("GET", "/floor/state")
def floor_state(ctx):
    """Canlı Borsa Katı: piyasa ajanlarının gerçek veriye tepki veren sohbeti (after=<son id>)."""
    from app.services import floor
    try:
        after = int(ctx.q.get("after") or 0)
    except ValueError:
        raise ApiError(400, "after sayı olmalı") from None
    if runtime.light():
        floor.maybe_start()
    return clean(floor.get_floor().state(after))


@route("GET", "/floor/journal")
def floor_journal(ctx):
    from app.services import floor
    return clean({"items": floor.get_floor().journal(int(ctx.q.get("limit") or 1000))})


@route("POST", "/floor/pause")
def floor_pause(ctx):
    from app.services import floor
    f = floor.get_floor()
    f.paused = bool((ctx.body or {}).get("paused"))
    return {"paused": f.paused}


@route("GET", "/studio/crew")
def studio_crew_state(ctx):
    """Yayın ekibi: ekip, araç durumu, 'anlar' ve üretilen videolar."""
    from app.services import studio_crew
    c = studio_crew.get_crew()
    c.start()
    return clean(c.state())


@route("POST", "/studio/telegram/{id}")
def studio_to_telegram(ctx):
    """Listedeki hazır videoyu elle kanala gönderir."""
    from app.services import studio_crew, telegram_link
    c = studio_crew.get_crew()
    v = next((x for x in c.videos if x["id"] == ctx.path["id"]), None)
    if not v:
        raise ApiError(404, "Bu video listede yok")
    try:
        studio_crew.send_video(v)
    except telegram_link.TgError as e:
        raise ApiError(400, str(e)) from None
    except Exception:  # noqa: BLE001
        raise ApiError(503, "Video gönderilemedi, birazdan tekrar dene") from None
    return {"ok": True}


@route("POST", "/studio/make")
def studio_make(ctx):
    """body: {moment_id} | {best:true} | {compile:true}. Arka planda üretir; durum /studio/crew'de görünür."""
    import threading

    from app.services import studio_crew, video_render
    c = studio_crew.get_crew()
    st = video_render.tools_status()
    if not (st["pillow"] and st["ffmpeg"]):
        raise ApiError(503, "Video için Pillow ve ffmpeg gerekir: pip install Pillow imageio-ffmpeg")
    if c.busy:
        raise ApiError(409, "Bir video zaten üretiliyor, bitmesini bekleyin")
    b = ctx.body or {}
    if b.get("compile_trend"):
        mk = str(b.get("compile_trend"))
        if len(c._clips(24, None if mk == "all" else mk)) < 2:
            raise ApiError(400, "Bu trend için son 24 saatte en az 2 hazır klip gerekir" if mk != "all" else "Tüm trendleri birleştirmek için en az 2 hazır klip gerekir")
        try:
            threading.Thread(target=c.compile_trend, args=(None if mk == "all" else mk,), daemon=True).start()
        except Exception as exc:  # noqa: BLE001
            raise ApiError(500, str(exc)) from exc
        return {"ok": True, "what": "compile_trend", "market": mk}
    if b.get("compile"):
        try:
            threading.Thread(target=c.compile_day, daemon=True).start()
        except Exception as exc:  # noqa: BLE001
            raise ApiError(500, str(exc)) from exc
        return {"ok": True, "what": "compile"}
    mid = b.get("moment_id") or (c.best() or {}).get("id")
    if not mid or mid not in c.moments:
        raise ApiError(404, "Uygun an yok: ajanlar henüz işlem açmadı/kapatmadı ya da 'neredeyse anlaştı' anı yakalamadı")
    threading.Thread(target=c.make_clip, args=(mid,), daemon=True).start()
    return {"ok": True, "what": mid}


@route("POST", "/studio/sample")
def studio_sample(ctx):
    """body: {market: kripto|forex|hisse|endeks|emtia|vadeli}. 15 sn örnek video üretir (arka planda)."""
    import threading

    from app.services import market_story as ornek_15sn, studio_crew, video_render
    c = studio_crew.get_crew()
    st = video_render.tools_status()
    if not (st["pillow"] and st["ffmpeg"]):
        raise ApiError(503, "Video için Pillow ve ffmpeg gerekir: pip install Pillow imageio-ffmpeg")
    if c.busy:
        raise ApiError(409, "Bir video zaten üretiliyor, bitmesini bekleyin")
    k = (ctx.body or {}).get("market")
    if k not in ornek_15sn.MARKETS:
        raise ApiError(400, "Piyasa: " + ", ".join(ornek_15sn.MARKETS))
    hz = (ctx.body or {}).get("horizon") or "plan"
    if hz not in ornek_15sn.HORIZONS:
        raise ApiError(400, "horizon: " + ", ".join(ornek_15sn.HORIZONS))
    threading.Thread(target=c.make_sample, args=(k, hz), daemon=True).start()
    return {"ok": True, "what": k}


@route("GET", "/studio/roster")
def studio_roster(ctx):
    from app.services import studio_roster
    return {"total": len(studio_roster.ROSTER), "people": studio_roster.ROSTER}


@route("POST", "/studio/auto")
def studio_auto(ctx):
    from app.services import studio_crew
    c = studio_crew.get_crew()
    c.auto = bool((ctx.body or {}).get("on"))
    return {"auto": c.auto}


@route("GET", "/agents/playbook")
def agents_playbook(ctx):
    """Tek enstrüman: sinyale göre seçenekler ve adımlar (uygula / onay bekle / izle / açık pozisyon)."""
    from app.services import agent_playbook
    market, symbol = _market_symbol(ctx.q)
    try:
        return clean(agent_playbook.run(market, symbol, ctx.q.get("tf") or get_market(market).default_tf, float(ctx.q.get("equity") or 10000)))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc


@route("GET", "/agents/army")
def agents_army(ctx):
    """Ajan Ordusu: 6 piyasanın operasyon planı + toplam açık risk özeti."""
    from app.services import agent_playbook
    try:
        return clean(agent_playbook.army(float(ctx.q.get("equity") or 10000), ctx.q.get("tf") or "1h"))
    except ValueError as e:
        raise ApiError(400, str(e)) from None


@route("GET", "/updown")
def updown_route(ctx):
    from app.services import updown
    market, symbol = _market_symbol(ctx.q)
    try:
        return clean(updown.run(market, symbol, ctx.q.get("tf") or get_market(market).default_tf, int(ctx.q.get("h") or 1), float(ctx.q.get("price") or 0.5)))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc


@route("GET", "/agents/account")
def agents_account(ctx):
    from app.services import agent_trader
    tr = agent_trader.get_trader()
    tr.start()
    try:
        after = int(ctx.q.get("after") or 0)
    except ValueError:
        raise ApiError(400, "after sayı olmalı") from None
    return clean(tr.account(after))


@route("POST", "/agents/account/reset")
def agents_account_reset(ctx):
    from app.services import agent_trader
    agent_trader.get_trader().reset()
    return {"ok": True}


@route("GET", "/desk/funding")
def desk_funding(ctx):
    from app.services import desk
    syms = [i.symbol for i in get_market("crypto").instruments]
    return clean(desk.funding(syms))


@route("GET", "/intraday")
def intraday_route(ctx):
    from app.services import intraday
    market, symbol = _market_symbol(ctx.q)
    try:
        return clean(intraday.timing(market, symbol, ctx.q.get("tf") or "15m"))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except KeyError as e:
        raise ApiError(404, str(e)) from None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc


@route("GET", "/screener")
def screener_route(ctx):
    from app.services import screener
    return clean(screener.query(ctx.q.get("preset", ""), ctx.q.get("market", ""), ctx.q.get("force") == "1"))


@route("GET", "/agents/dip")
def agents_dip(ctx):
    """Dip Avcısı ajanı: BIST'te düşüşteki hisseleri 4 kriterle süzer. Seçenekler: c=price,multiples,growth,cash · drop=% · show=aday|gecen|hepsi."""
    from app.services import dip_hunter
    try:
        enabled, drop, show = dip_hunter.parse_opts(ctx.q)
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    return clean(dip_hunter.run(enabled, drop, show))


@route("GET", "/agents/dip/crew")
def agents_dip_crew(ctx):
    """Dip Ekibi: 9 ajanın canlı konuşması + dip panosu (after=<son mesaj id>). API anahtarı gerekmez."""
    from app.services import dip_crew
    try:
        after = int(ctx.q.get("after") or 0)
    except ValueError:
        raise ApiError(400, "after sayı olmalı") from None
    if runtime.light():
        dip_crew.maybe_start()
    return clean(dip_crew.get_crew().state(after))


@route("POST", "/agents/dip/crew/pause")
def agents_dip_crew_pause(ctx):
    from app.services import dip_crew
    c = dip_crew.get_crew(); c.paused = bool(ctx.body.get("paused"))
    return {"ok": True, "paused": c.paused}


@route("GET", "/agents/dip/template")
def agents_dip_template(ctx):
    from app.services import dip_hunter
    return {"csv": dip_hunter.template_csv(), "columns": dip_hunter.COLS}


@route("POST", "/agents/dip/data")
def agents_dip_data(ctx):
    """Bilanço verisini (CSV metni) kaydeder: backend/universe/bist_fundamentals.csv. Uydurma veri üretilmez."""
    from app.services import dip_hunter
    try:
        return {"ok": True, **dip_hunter.save_csv(str(ctx.body.get("csv") or ""))}
    except ValueError as e:
        raise ApiError(400, str(e)) from None


@route("GET", "/agents/dj/roster")
def agents_dj_roster(ctx):
    """DJ Stüdyosu: 80 ajan, türler, ruh halleri."""
    from app.services import dj_studio
    return clean(dj_studio.roster_info())


@route("POST", "/agents/dj/make")
def agents_dj_make(ctx):
    """80 ajan özgün bir parça üretir: genre, mood, bpm?, key?, scale?, seed? (aynı seed = aynı parça). API anahtarı gerekmez."""
    from app.services import dj_studio
    b = ctx.body or {}
    try:
        return clean(dj_studio.make(b.get("genre") or "house", b.get("mood") or "enerjik", b.get("bpm"), b.get("key"), b.get("seed"), b.get("scale") or None))
    except ValueError as e:
        raise ApiError(400, str(e)) from None


@route("POST", "/agents/dj/set")
def agents_dj_set(ctx):
    """Camelot uyumlu, enerji eğrili DJ seti planı (n=2-8)."""
    from app.services import dj_studio
    b = ctx.body or {}
    try:
        return clean(dj_studio.plan_set(b.get("n") or 6, b.get("genre") or "house", b.get("mood") or None, b.get("seed"), b.get("bpm")))
    except (ValueError, TypeError) as e:
        raise ApiError(400, str(e)) from None


@route("GET", "/agents/dj/publish/roster")
def agents_dj_publish_roster(ctx):
    """DJ yayın ekibi: 8 ajan (Short kırpıcı, kapak, başlık, bölüm, etiket, telif, QC, dağıtım)."""
    from app.services import dj_produce
    return clean(dj_produce.roster())


@route("POST", "/agents/dj/publish")
def agents_dj_publish(ctx):
    """Parça besteler ve yayın paketini üretir (YouTube başlık/açıklama/bölümler/etiketler, Short penceresi, ajan kararları). Ses render'ı yapmaz."""
    from app.services import dj_produce
    b = ctx.body or {}
    try:
        return clean(dj_produce.publish(b.get("genre") or "house", b.get("mood") or "enerjik", b.get("bpm"), b.get("key"), b.get("seed"), b.get("scale") or None, b.get("short_sec") or dj_produce.SHORT_SEC))
    except (ValueError, TypeError) as e:
        raise ApiError(400, str(e)) from None


@route("POST", "/agents/dj/clip")
def agents_dj_clip(ctx):
    """DJ klip birleştirici: tarayıcıda kesilip birleştirilen mono WAV (base64) → YouTube 16:9 veya Short 9:16 MP4 (base64)."""
    from app.services import dj_clip
    b = ctx.body or {}
    raw = b.get("wav_b64")
    if not isinstance(raw, str) or not raw:
        raise ApiError(400, "wav_b64 alanı gerekli")
    if len(raw) > dj_clip.MAX_WAV_BYTES * 4 // 3 + 16:
        raise ApiError(413, "Klip çok büyük; en fazla yaklaşık 90 saniye")
    try:
        return clean(dj_clip.build_mp4_b64(raw, str(b.get("title") or "DJ Klip"), str(b.get("color") or "#38bdf8"), str(b.get("format") or "short")))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except RuntimeError as e:
        raise ApiError(500, str(e)) from None


@route("GET", "/replay/run")
def replay_run(ctx):
    from app.services import replay
    market, symbol = _market_symbol(ctx.q)
    tf = ctx.q.get("tf") or get_market(market).default_tf
    try:
        f = feed.get_frame(market, symbol, tf, 1500)
        res = replay.simulate(f, ctx.q.get("strategy") or "ema_cross")
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc
    k = ctx.q.get("i")
    if k is not None and k != "":
        idx = int(k)
        if not 0 <= idx < len(res["trades"]):
            raise ApiError(404, "İşlem bulunamadı")
        return clean({"window": replay.window(f, res["trades"][idx]), "trade": res["trades"][idx]})
    res["trades"] = res["trades"][-150:]
    return clean({**res, "market": market, "symbol": symbol, "tf": tf, "source": f.source, "simulated": bool(f.is_simulated), "delayed": bool(f.delayed), "bars": len(f),
                  "strategies": [{"id": k2, "name": v[0], "category": v[1]} for k2, v in __import__("app.analysis.strategies", fromlist=["STRATEGIES"]).STRATEGIES.items()]})


@route("GET", "/eulerpool/profile")
def eulerpool_profile(ctx):
    from app.services import eulerpool
    try:
        return clean(eulerpool.profile(ctx.q.get("isin", "")))
    except ValueError as e:
        raise ApiError(400, str(e)) from None
    except PermissionError as e:
        raise ApiError(503, str(e)) from None
    except RuntimeError as e:
        raise ApiError(502, str(e)) from None


@route("GET", "/global/signals")
def global_signals_route(ctx):
    from app.services import global_signals
    return clean(global_signals.build(T()))


@route("GET", "/ind/agents")
def ind_agents(ctx):
    """İndikatör Ajanları: her indikatör bir ajan (canlı çizgi + AL/SAT/BEKLE + gerekçe) ve ajanların birbirine konuşması. Canlı fiyat varsa son mum güncellenir."""
    from app.services import indicator_agents
    market, symbol = _market_symbol(ctx.q)
    tf = ctx.q.get("tf") or get_market(market).default_tf
    try:
        f = feed.get_frame(market, symbol, tf, 500)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc
    if len(f.c) < 60:
        raise ApiError(503, f"Yetersiz mum ({len(f.c)}); ajanlar için en az 60 gerekir")
    return clean(indicator_agents.get(f, market, symbol, tf, max(20, min(int(ctx.q.get("n") or 60), 120))))


@route("GET", "/hub/agents")
def hub_agents(ctx):
    """Merkez: her seçeneğin ajanı (durum + sıradaki geliştirme önerileri). Kural tabanlı tanılar."""
    from app.services import hub_agents
    return clean(hub_agents.build())


@route("GET", "/ind/chart")
def ind_chart(ctx):
    """İndikatör sayfası için canlı grafik verisi: mumlar + EMA/Bollinger + RSI/MACD/Stoch/ADX/OBV serileri."""
    from app.analysis import indicators as I
    market, symbol = _market_symbol(ctx.q)
    tf = ctx.q.get("tf") or get_market(market).default_tf
    n = max(40, min(int(ctx.q.get("n") or 120), 300))
    try:
        f = feed.get_frame(market, symbol, tf, 600)
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, f"Gerçek veri alınamadı: {exc}") from exc
    ind = I.compute_all(f)

    def tail(a):
        return [None if (x != x) else round(float(x), 6) for x in a[-n:]]
    return clean({"market": market, "symbol": symbol, "tf": tf, "source": f.source, "simulated": bool(f.is_simulated), "delayed": bool(f.delayed), "note": f.note,
                  "t": [float(x) for x in f.t[-n:]], "o": tail(f.o), "h": tail(f.h), "l": tail(f.l), "c": tail(f.c), "v": tail(f.v),
                  "series": {k: tail(ind[k]) for k in ("ema20", "ema50", "ema200", "bb_up", "bb_lo", "bb_mid", "vwap", "rsi", "macd", "macd_signal", "macd_hist",
                                                       "stoch_k", "stoch_d", "adx", "pdi", "mdi", "obv", "cmf", "atr")}})


@route("GET", "/crypto/status")
def crypto_status(ctx):
    from app.services import crypto_ai
    return clean(crypto_ai.get_bot().status())


@route("GET", "/crypto/global")
def crypto_global(ctx):
    from app.services import crypto_ai
    return clean(crypto_ai.global_overview())


@route("GET", "/crypto/derivs")
def crypto_derivs(ctx):
    from app.services import crypto_ai
    sym = ctx.q.get("symbol") or "BTC/USDT"
    ins = get_instrument("crypto", sym)
    return clean({"symbol": sym, "derivs": crypto_ai.derivs(ins.binance) if ins.binance else None, "error": crypto_ai.ERRORS.get(f"derivs:{ins.binance}")})


@route("GET", "/readiness")
def readiness_route(ctx):
    from app.services import readiness
    return clean(readiness.build(T()))


@route("GET", "/ai/ping")
def ai_ping(ctx):
    from app.services import llm_analyst
    try:
        return llm_analyst.ping()
    except llm_analyst.AIError as exc:
        return {"ok": False, "error": str(exc), "model": llm_analyst.model()}


@route("GET", "/ai/status")
def ai_status(ctx):
    from app.services import llm_analyst
    return llm_analyst.status()


@route("GET", "/ai/analyze")
def ai_analyze(ctx):
    from app.services import llm_analyst
    market, symbol = _market_symbol(ctx.q)
    try:
        return clean(llm_analyst.analyze(T(), ctx.user, market, symbol, ctx.q.get("tf") or "1h"))
    except llm_analyst.AIError as exc:
        raise ApiError(exc.code, str(exc)) from exc


@route("POST", "/ai/chat")
def ai_chat(ctx):
    from app.services import llm_analyst
    b = ctx.body or {}
    try:
        return clean(llm_analyst.chat(T(), ctx.user, b.get("message"), b.get("history")))
    except llm_analyst.AIError as exc:
        raise ApiError(exc.code, str(exc)) from exc


@route("POST", "/ai/trade/confirm")
def ai_confirm(ctx):
    from app.services import llm_analyst
    try:
        return clean(llm_analyst.confirm(T(), ctx.user, str((ctx.body or {}).get("id", ""))))
    except llm_analyst.AIError as exc:
        raise ApiError(exc.code, str(exc)) from exc


def _skill(fn):
    from app.services import llm_analyst
    try:
        return clean(fn())
    except LookupError as exc:
        raise ApiError(404, str(exc)) from exc
    except llm_analyst.AIError as exc:
        raise ApiError(exc.code, str(exc)) from exc


@route("GET", "/skills")
def skills_list(ctx):
    from app.services import skill_library
    return _skill(skill_library.listing)


@route("GET", "/skills/{sid}")
def skills_detail(ctx):
    from app.services import skill_library
    return _skill(lambda: skill_library.detail(ctx.path["sid"]))


@route("POST", "/skills/{sid}/run")
def skills_run(ctx):
    from app.services import skill_library
    b = ctx.body or {}
    market, symbol = _market_symbol({"market": b.get("market"), "symbol": b.get("symbol")})
    return _skill(lambda: skill_library.run(T(), ctx.user, ctx.path["sid"], market, symbol, b.get("question")))


@route("POST", "/ai/ask")
def ai_ask(ctx):
    from app.services import llm_analyst
    b = ctx.body or {}
    market, symbol = _market_symbol({"market": b.get("market"), "symbol": b.get("symbol")})
    try:
        return clean(llm_analyst.ask(T(), ctx.user, market, symbol, b.get("question"), b.get("history")))
    except llm_analyst.AIError as exc:
        raise ApiError(exc.code, str(exc)) from exc


@route("GET", "/tv/signal")
def tv_signal(ctx):
    from app.services import tv_signal as ts
    try:
        return clean(ts.signal(T(), ctx.q.get("tv") or "BINANCE:BTCUSDT", ctx.q.get("tf") or "1h"))
    except LookupError as exc:
        raise ApiError(404, str(exc)) from exc


def _mum(fn):
    from app.services import candle_desk, telegram_link
    try:
        return clean(fn(candle_desk))
    except (telegram_link.TgError, ValueError) as e:
        raise ApiError(400, str(e)) from None
    except Exception as exc:  # noqa: BLE001
        raise ApiError(503, "Bu ürünün mumları şu an alınamadı, birazdan tekrar dene") from exc


@route("GET", "/mum")
def mum_view(ctx):
    return _mum(lambda C: C.view(T()))


@route("POST", "/mum")
def mum_ask(ctx):
    """Seçili ürünün mumlarına göre 15 dakika sonra açılacak sanal işlem planı; Telegram'a gider."""
    def go(C):
        r = C.request(T(), str(ctx.body.get("tv") or ""))
        return {"plan": bool(r["plan"]), "why": r.get("why"), "reasons": r.get("reasons"), "name": r.get("name"), "view": C.view(T())}
    return _mum(go)


@route("POST", "/mum/{id}/bitir")
def mum_end(ctx):
    def go(C):
        C.end(T(), int(ctx.path["id"]))
        return C.view(T())
    return _mum(go)


@route("GET", "/crypto/arena")
def crypto_arena(ctx):
    from app.services import crypto_arena
    return clean(crypto_arena.arena(T(), ctx.q.get("symbol") or "BTC/USDT", ctx.q.get("tf") or "1h"))


@route("POST", "/crypto/trade")
def crypto_trade(ctx):
    from app.services import crypto_arena
    b = ctx.body or {}
    try:
        return clean(crypto_arena.trade(T(), ctx.user, b.get("symbol") or "BTC/USDT", b.get("side"), b.get("usdt")))
    except PermissionError as exc:
        raise ApiError(423, str(exc)) from exc
    except LookupError as exc:
        raise ApiError(503, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc


@route("POST", "/crypto/config")
def crypto_config(ctx):
    from app.services import crypto_ai
    return clean(crypto_ai.get_bot().set_cfg(ctx.body or {}))


@route("POST", "/crypto/scan")
def crypto_scan(ctx):
    from app.services import crypto_ai
    return clean(crypto_ai.get_bot().scan())


@route("GET", "/countries")
def countries_list(ctx):
    from app.services import countries
    rows = countries.all_countries()
    if not rows:
        raise ApiError(503, "Ülke listesi alınamadı (World Bank'a ulaşılamıyor)")
    return {"count": len(rows), "countries": rows, "source": "World Bank API (ücretsiz, anahtarsız)"}


@route("GET", "/countries/profile")
def countries_profile(ctx):
    from app.services import countries
    (iso,) = _need(ctx.q, "iso")
    try:
        p = countries.profile(iso)
        y = int(ctx.q.get("year") or time.gmtime().tm_year)
        try:
            p["holidays"] = countries.holidays(iso, y)
        except Exception:  # noqa: BLE001
            p["holidays"] = None
        return clean(p)
    except KeyError as exc:
        raise ApiError(404, "Bilinmeyen ülke kodu") from exc
    except ValueError as exc:
        raise ApiError(422, str(exc)) from exc


@route("GET", "/sources/catalog")
def sources_catalog(ctx):
    from app.services import source_discovery
    return source_discovery.list_sources(ctx.q.get("category") or None, ctx.q.get("region") or None)


@route("POST", "/sources/check")
def sources_check(ctx):
    from app.services import source_discovery
    ids = ctx.body.get("ids") if isinstance(ctx.body, dict) else None
    return source_discovery.check_sources(ids if isinstance(ids, list) and ids else None)


@route("GET", "/co/status")
def co_status(ctx):
    from app.services import company_ai
    return clean({"robots": [r.status() for r in company_ai.get_hub().robots.values()], "independent": True, "auto_orders": False,
                  "note": "İki robot ayrı veri kümesi, ayrı iş parçacığı ve ayrı tahmin veritabanı kullanır; birbirinin verisini okumaz."})


@route("GET", "/co/health")
def co_health(ctx):
    from app.services import company_ai
    return clean({"health": {r.id: r.status()["health"] for r in company_ai.get_hub().robots.values()}})


@route("GET", "/co/{co}/market")
def co_market(ctx):
    return clean(_co(ctx).market())


@route("GET", "/co/{co}/news")
def co_news(ctx):
    r = _co(ctx)
    from app.services.company_ai import news_summary
    rows = r.news(int(ctx.q.get("limit", 60)), float(ctx.q["hours"]) if ctx.q.get("hours") else None)
    return clean({"news": rows, "summary": news_summary(rows), "duplicates_filtered": r.dup_count(), "health": r.health["news"]})


@route("GET", "/co/critical")
def co_critical_all(ctx):
    from app.services import company_ai
    h = company_ai.get_hub()
    hrs = float(ctx.q["hours"]) if ctx.q.get("hours") else None
    return clean({"events": h.critical(int(ctx.q.get("limit", 80)), hrs), "scanners": {r.id: r.status()["scanner"] for r in h.robots.values()},
                  "prices": {r.id: r.market().get("price") for r in h.robots.values()},
                  "note": "Tarama: fiyat ~1 sn, haber/SEC 45 sn, teknik/hacim 30 sn. Gerçek gecikme sağlayıcıya bağlıdır; milisaniye değil, ölçülen döngü süresi gösterilir."})


@route("GET", "/co/{co}/critical")
def co_critical(ctx):
    r = _co(ctx)
    return clean({"events": r.critical(int(ctx.q.get("limit", 80)), float(ctx.q["hours"]) if ctx.q.get("hours") else None), "scanner": r.status()["scanner"]})


@route("GET", "/co/{co}/technical")
def co_technical(ctx):
    return clean(_co(ctx).technical(ctx.q.get("tf", "1d"), int(ctx.q.get("n", 120))))


@route("GET", "/co/{co}/projects")
def co_projects(ctx):
    return clean(_co(ctx).projects())


@route("GET", "/co/{co}/analysis")
def co_analysis(ctx):
    r = _co(ctx)
    return clean({"analysis": r.analysis(), "fundamentals": r.fundamentals(), "market": r.market()})


@route("GET", "/co/{co}/signals")
def co_signals(ctx):
    return clean(_co(ctx).signals())


@route("GET", "/co/{co}/predictions")
def co_predictions(ctx):
    r = _co(ctx)
    rows = r.preds()[: int(ctx.q.get("limit", 60))]
    return clean({"predictions": [{k: v for k, v in p.items() if k != "core"} | {"integrity": r.verify(p)} for p in rows]})


@route("GET", "/co/{co}/performance")
def co_performance(ctx):
    return clean(_co(ctx).performance())


@route("GET", "/co/{co}/report")
def co_report(ctx):
    r = _co(ctx)
    day = ctx.q.get("date")
    return clean({"report": r.store.get(r.k["report"], day) if day else r.latest_report(), "days": sorted(x["date"] for x in r.store.list(r.k["report"], 60) if x.get("date"))[-14:]})


@route("POST", "/co/{co}/report/build")
def co_report_build(ctx):
    return clean({"report": _co(ctx).build_report()})


@route("POST", "/co/{co}/predict")
def co_predict(ctx):
    made = _co(ctx).make_predictions(force=True)
    return clean({"made": len(made), "predictions": [{k: v for k, v in p.items() if k != "core"} for p in made], "health": _co(ctx).health["predict"]})


@route("GET", "/co/report/text")
def co_report_text_all(ctx):
    from app.services import company_ai
    parts = [r.report_text() for r in company_ai.get_hub().robots.values()]
    return {"text": ("\n\n" + "=" * 60 + "\n\n").join(p for p in parts if p)}


@route("GET", "/co/{co}/report/text")
def co_report_text(ctx):
    r = _co(ctx)
    day = ctx.q.get("date")
    rep = r.store.get(r.k["report"], day) if day else r.latest_report()
    return {"text": r.report_text(rep) if rep else "", "date": (rep or {}).get("date")}


@route("GET", "/co/{co}/auto")
def co_auto(ctx):
    return clean(_co(ctx).auto_status())


@route("POST", "/co/{co}/auto")
def co_auto_set(ctx):
    r = _co(ctx)
    try:
        r.set_auto(ctx.body or {})
    except (ValueError, TypeError) as e:
        raise ApiError(400, str(e))
    return clean(r.auto_status())


@route("POST", "/co/{co}/approve")
def co_approve(ctx):
    hz = str(ctx.body.get("horizon", "short"))
    from app.services import company_ai
    if hz not in company_ai.HORIZONS:
        raise ApiError(400, "horizon: short | mid | long")
    try:
        return clean({"position": _co(ctx).approve(hz, ctx.user or "")})
    except ValueError as e:
        raise ApiError(400, str(e))


@route("GET", "/co/{co}/analysts")
def co_analysts(ctx):
    return clean(_co(ctx).analysts())


@route("GET", "/co/{co}/analyst-history")
def co_analyst_history(ctx):
    return clean({"history": _co(ctx).analyst_history()})


@route("POST", "/co/{co}/analyst-snapshot")
def co_analyst_snapshot(ctx):
    snap = _co(ctx).analyst_snapshot()
    if snap is None:
        raise ApiError(400, "Analist verisi alınamadı (FINNHUB_API_KEY yok veya erişilemiyor)")
    return clean({"snapshot": snap})


@route("GET", "/co/{co}/sec")
def co_sec(ctx):
    return clean(_co(ctx).sec_filings())


@route("GET", "/global/watchlist")
def g_watchlist(ctx):
    from app.services import global_intel
    return {"stocks": [{"symbol": s, "company": v[1], "market": v[0]} for s, v in global_intel.WATCHLIST.items()]}


@route("GET", "/global/market")
def g_market(ctx):
    from app.services import global_intel
    return clean(global_intel.market(T()))


@route("GET", "/global/news")
def g_news(ctx):
    from app.services import global_intel
    return clean(global_intel.news(None))


def _wl(ctx):
    from app.services import global_intel
    s = ctx.path["symbol"].upper()
    if s not in global_intel.WATCHLIST:
        raise ApiError(404, "Takip listesinde yok")
    return s, global_intel.WATCHLIST[s][0]


@route("GET", "/global/stock/{symbol}/ml")
def g_ml(ctx):
    from app.services import watch_tools
    s, mk = _wl(ctx)
    return clean(watch_tools.ml_forecast(mk, s))


@route("GET", "/global/stock/{symbol}/backtest")
def g_bt(ctx):
    from app.services import watch_tools
    s, mk = _wl(ctx)
    return clean(watch_tools.backtest_sma(mk, s, int(ctx.q.get("days", 500))))


@route("GET", "/price-rules")
def price_rules_list(ctx):
    from app.services import watch_tools
    return clean({"rules": watch_tools.rules(T().store)})


@route("POST", "/price-rules")
def price_rules_add(ctx):
    from app.services import watch_tools, global_intel
    sym = str(ctx.body.get("symbol", "")).upper()
    if sym not in global_intel.WATCHLIST:
        raise ApiError(400, "Sembol takip listesinde değil")
    try:
        return clean({"rule": watch_tools.add_rule(T().store, global_intel.WATCHLIST[sym][0], sym, str(ctx.body.get("kind", "")), float(ctx.body.get("threshold", 0)))})
    except (ValueError, TypeError) as e:
        raise ApiError(400, str(e))


@route("DELETE", "/price-rules/{rid}")
def price_rules_del(ctx):
    from app.services import watch_tools
    if not watch_tools.delete_rule(T().store, int(ctx.path["rid"])):
        raise ApiError(404, "Kural yok")
    return {"ok": True}


@route("GET", "/global/stock/{symbol}")
def g_stock(ctx):
    from app.services import global_intel
    s = ctx.path["symbol"].upper()
    if s not in global_intel.WATCHLIST:
        raise ApiError(404, "Takip listesinde yok")
    return clean({"stock": global_intel.quote(T(), s), "fundamentals": global_intel.fundamentals(s), "news": global_intel.news(s)})


def build_app() -> Starlette:
    routes = [Route(path, _make_endpoint(fn, auth), methods=[method]) for method, path, auth, fn in ROUTES]
    routes.append(Route("/stream", stream_endpoint, methods=["GET"]))
    return Starlette(routes=routes)


@route("GET", "/bulletin/list")
def bulletin_list(ctx):
    from app.services import econ_bulletin
    return {"days": econ_bulletin.list_days(), "enabled": econ_bulletin.ENABLED}


@route("GET", "/bulletin/get")
def bulletin_get(ctx):
    from datetime import datetime
    from app.services import econ_bulletin
    day = str(ctx.q.get("date") or datetime.now().date().isoformat())[:10]
    b = econ_bulletin.load(day)
    if b is None and day == datetime.now().date().isoformat():
        b = econ_bulletin.make()
        b["md"] = econ_bulletin.to_md(b); b["html"] = econ_bulletin.to_html(b); b["slides"] = econ_bulletin.to_slides(b)
    if b is None:
        raise ApiError(404, "Bu tarih için bülten yok")
    return clean(b)


@route("POST", "/bulletin/make")
def bulletin_make(ctx):
    from app.services import econ_bulletin
    b = econ_bulletin.make(force=True); b["md"] = econ_bulletin.to_md(b); b["html"] = econ_bulletin.to_html(b); b["slides"] = econ_bulletin.to_slides(b)
    return clean(b)


@route("GET", "/bulletin/pdf")
def bulletin_pdf(ctx):
    import base64
    from datetime import datetime
    from app.services import econ_bulletin
    day = str(ctx.q.get("date") or datetime.now().date().isoformat())[:10]
    b = econ_bulletin.load(day) or (econ_bulletin.make() if day == datetime.now().date().isoformat() else None)
    if b is None:
        raise ApiError(404, "Bu tarih için bülten yok")
    pdf = econ_bulletin.to_pdf(b)
    if not pdf:
        return {"ok": False, "msg": "Sunucuda PDF üretici (Playwright/Chromium) yok. Slayt sayfasını açıp 'Yazdır → PDF olarak kaydet' kullanın."}
    return {"ok": True, "name": f"{day}_gunluk-bulten.pdf", "b64": base64.b64encode(pdf).decode()}


@route("GET", "/bulletin/live")
def bulletin_live(ctx):
    from app.services import econ_bulletin
    return clean(econ_bulletin.live(int(ctx.q.get("after") or 0)))


# ---------------------------------------------------------------- Day Trader modülü (sanal hesap, emir yok)
def _dt_num(v, default, lo, hi, what):
    try:
        x = float(v) if v not in (None, "") else float(default)
    except (TypeError, ValueError):
        raise ApiError(400, f"{what} sayı olmalı")
    if not (lo <= x <= hi):
        raise ApiError(400, f"{what} {lo:g}–{hi:g} arasında olmalı")
    return x


@route("GET", "/workdesk/roster")
def wd_roster(ctx):
    from app.services import workdesk
    return clean(workdesk.roster())


@route("POST", "/workdesk/run")
def wd_run(ctx):
    from app.services import daytrader, workdesk
    b = ctx.body or {}
    mk = str(b.get("market") or "").strip()
    if not mk:
        raise ApiError(400, "market gerekli")
    rule = str(b.get("stop_rule") or "or_mid")
    if rule not in ("or_mid", "or_low"):
        raise ApiError(400, "stop_rule or_mid veya or_low olmalı")
    try:
        return clean(workdesk.run(
            T(), ctx.user, mk, str(b.get("symbol") or "").strip(), _dt_num(b.get("account"), 5000, 100, 1e9, "account"),
            _dt_num(b.get("max_loss"), 50, 1, 1e7, "max_loss"), int(_dt_num(b.get("or_bars"), 2, 1, 4, "or_bars")), rule,
            _dt_num(b.get("target_r"), 2, 0.25, 5, "target_r"), int(_dt_num(b.get("replays"), 5000, 1000, 20000, "replays"))))
    except KeyError as e:
        raise ApiError(404, str(e).strip("'\""))
    except daytrader.DTError as e:
        raise ApiError(400, str(e))


@route("POST", "/workdesk/approve")
def wd_approve(ctx):
    from app.services import workdesk
    try:
        return clean(workdesk.approve(T(), ctx.user, str((ctx.body or {}).get("run_id") or "")))
    except LookupError as e:
        raise ApiError(404, str(e))
    except ValueError as e:
        raise ApiError(409, str(e))


@route("GET", "/dt/scan")
def dt_scan(ctx):
    from app.services import daytrader
    mk = str(ctx.q.get("market") or "").strip()
    if not mk:
        raise ApiError(400, "market gerekli")
    try:
        return clean(daytrader.scan(mk, int(_dt_num(ctx.q.get("or_bars"), 2, 1, 4, "or_bars"))))
    except KeyError as e:
        raise ApiError(404, str(e))


@route("POST", "/dt/run")
def dt_run(ctx):
    from app.services import daytrader
    b = ctx.body or {}
    mk, sym = str(b.get("market") or "").strip(), str(b.get("symbol") or "").strip()
    if not mk or not sym:
        raise ApiError(400, "market ve symbol gerekli")
    rule = str(b.get("stop_rule") or "or_mid")
    if rule not in ("or_mid", "or_low"):
        raise ApiError(400, "stop_rule or_mid veya or_low olmalı")
    try:
        return clean(daytrader.full_run(
            mk, sym, _dt_num(b.get("account"), 5000, 100, 1e9, "account"), _dt_num(b.get("max_loss"), 50, 1, 1e7, "max_loss"),
            int(_dt_num(b.get("or_bars"), 2, 1, 4, "or_bars")), rule, _dt_num(b.get("target_r"), 1, 0.25, 5, "target_r"),
            int(_dt_num(b.get("replays"), 10000, 1000, 20000, "replays"))))
    except KeyError as e:
        raise ApiError(404, str(e))
    except daytrader.DTError as e:
        raise ApiError(400, str(e))


# ---------------------------------------------------------------- uygulama ekranları
@route("GET", "/app/robots")
def app_robots(ctx):
    from app.services import app_view
    return clean(app_view.robot_list(T()))


@route("POST", "/app/robots")
def app_robots_set(ctx):
    from app.services import app_view
    b = ctx.body or {}
    try:
        if b.get("id") == "all":
            return clean(app_view.set_all(T(), bool(b.get("enabled"))))
        return clean(app_view.set_robot(T(), str(b.get("id") or ""), b.get("enabled"), None if b.get("budget") is None else float(b["budget"])))
    except LookupError as e:
        raise ApiError(404, str(e))
    except (ValueError, TypeError) as e:
        raise ApiError(400, str(e))


@route("GET", "/app/sparks")
def app_sparks(ctx):
    from app.services import app_view
    return {"market": ctx.q.get("market", "crypto"), "sparks": clean(app_view.sparks(ctx.q.get("market", "crypto")))}


@route("GET", "/app/quotes")
def app_quotes(ctx):
    from app.services import app_view
    mk = ctx.q.get("market", "crypto")
    return clean({"market": mk, "rows": app_view.quotes(mk), "sparks": app_view.sparks(mk)})


@route("GET", "/app/live")
def app_live(ctx):
    from app.services import app_view
    return app_view.live_state()
