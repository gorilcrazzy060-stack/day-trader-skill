"""v0.3 terminal tests — offline, deterministic (simulated data, in-memory store)."""
import os
os.environ.update(DATA_MODE="simulated", DOCSTORE="memory", MONITOR_ENABLED="false")
import numpy as np
import pytest
from starlette.testclient import TestClient

from app.analysis import indicators as ind
from app.api import terminal_api
from app.services import bootstrap


@pytest.fixture(scope="module")
def client():
    bootstrap.startup(start_monitor=False)
    with TestClient(terminal_api.build_app()) as c:
        yield c


@pytest.fixture(scope="module")
def auth(client):
    r = client.post("/auth/register", json={"username": "admin", "password": "GucluSifre123"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_indicators_are_causal():
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(0, 1, 400)); h = c + 1; l = c - 1
    full = ind.ema(c, 20); cut = ind.ema(c[:300], 20)
    assert np.allclose(full[:300], cut, equal_nan=True)
    assert np.allclose(ind.rsi(c, 14)[:300], ind.rsi(c[:300], 14), equal_nan=True)
    assert np.allclose(ind.atr(h, l, c)[:300], ind.atr(h[:300], l[:300], c[:300]), equal_nan=True)


def test_auth_required_and_policy(client, auth):
    assert client.get("/overview").status_code == 401
    assert client.get("/overview", headers=auth).status_code == 200
    # first-user-only registration
    assert client.post("/auth/register", json={"username": "x2", "password": "GucluSifre123"}).status_code in (400, 403, 409)
    assert client.post("/auth/login", json={"username": "admin", "password": "yanlis"}).status_code == 401


def test_every_market_scans_and_labels_simulation(client, auth):
    mk = client.get("/markets", headers=auth).json()["markets"]
    assert len(mk) == 9
    for m in mk:
        rows = client.get(f"/scan?market={m['id']}", headers=auth).json()["rows"]
        assert rows and all(r.get("simulated") for r in rows if not r.get("error"))


def test_analysis_structure_and_audit(client, auth):
    r = client.get("/analysis", params={"market": "crypto", "symbol": "BTC/USDT"}, headers=auth).json()
    assert r["ok"] and r["data"]["is_simulated"]
    assert len(r["engines"]) >= 7
    assert 0 <= r["confidence"] <= 1 and r["audit"]["verdict"] in ("pass", "clean", "caution", "block")
    assert r["gate"]["checks"]


def test_unknown_symbol_404(client, auth):
    assert client.get("/analysis", params={"market": "crypto", "symbol": "NOPE"}, headers=auth).status_code == 404


def test_backtest_no_lookahead_and_costs(client, auth):
    r = client.post("/backtest", json={"market": "us_equities", "symbol": "AAPL", "timeframe": "1h"}, headers=auth)
    assert r.status_code == 200, r.text
    j = r.json(); m = j["result"]["metrics"]
    assert j["simulated"] and "fees_paid" in m
    for t in j["result"]["trades_list"]:
        assert t["entry_ts"] <= t["exit_ts"]


def test_kill_switch_blocks_and_needs_human_reset(client, auth):
    assert client.post("/risk/kill/trip", json={"reason": "test"}, headers=auth).status_code == 200
    assert client.get("/risk/status", headers=auth).json()["kill_switch"]["active"]
    r = client.get("/analysis", params={"market": "crypto", "symbol": "BTC/USDT"}, headers=auth).json()
    assert r["gate"]["passed"] is False
    assert client.post("/risk/kill/reset", headers=auth).status_code == 200
    assert not client.get("/risk/status", headers=auth).json()["kill_switch"]["active"]


def test_no_live_trading():
    from app.execution.broker_adapters.base import DisabledBroker, LiveTradingDisabled
    with pytest.raises(LiveTradingDisabled):
        DisabledBroker().place_order({})


def test_price_action_is_causal_and_detects_engulfing():
    from app.analysis import price_action as PA
    from app.core.types import Frame
    from app.providers import simulated  # noqa: F401
    from app.services import market_feed as feed
    f = feed.get_frame("crypto", "BTC/USDT", "1h", 600)
    g = Frame(**{**f.__dict__, **{k: getattr(f, k)[:400] for k in "tohlcv"}})
    full, cut = ind.compute_all(f), ind.compute_all(g)
    sig = lambda x, j: [(e["key"], e["dir"], e["strength"]) for e in PA.events_at(x, j)]
    assert all(sig(full, j) == sig(cut, j) for j in range(60, 400))
    # sentetik: düşüş + büyük boğa yutan
    rng = np.random.default_rng(3)
    c = 100 - np.cumsum(np.abs(rng.normal(0.6, 0.2, 120))); o = c + 0.5; h = o + 0.3; l = c - 0.3; v = np.full(120, 1000.0)
    o[-1], c[-1] = c[-2] - 0.2, o[-2] + 1.5; h[-1], l[-1] = c[-1] + 0.2, o[-1] - 0.2
    sf = Frame(market="crypto", symbol="X", timeframe="1h", source="simulated", t=np.arange(120) * 3600.0 + 1.7e9, o=o, h=h, l=l, c=c, v=v, is_simulated=True)
    assert any(e["key"] == "bull_engulf" for e in PA.events_at(ind.compute_all(sf), 119))


def test_event_bus_and_stream_requires_auth(client):
    from app.services import events
    s0 = events.last_seq()
    events.publish("scan", {"x": 1})
    assert [e["type"] for e in events.since(s0)] == ["scan"]
    from starlette.testclient import TestClient as TC
    assert client.get("/stream").status_code == 401


def test_fibonacci_levels_and_rss_parse():
    from app.analysis import fibonacci
    cs = [[i, 100 + i, 101 + i, 99 + i, 100.5 + i, 1] for i in range(40)]  # düz yükseliş: dip başta, tepe sonda
    fb = fibonacci.compute(cs)
    assert fb["direction"] == "up" and abs(fb["levels"][0]["price"] - fb["high"]) < 1e-9
    r5 = [l for l in fb["levels"] if l["ratio"] == 0.5][0]["price"]
    assert abs(r5 - (fb["high"] + fb["low"]) / 2) < 1e-9
    assert fibonacci.compute(cs[:5]) is None
    from app.services.news_feed import parse_feed
    xml = b"""<rss><channel><item><title>BTC <b>rises</b></title><link>https://x.test/a</link><pubDate>Mon, 09 Nov 2026 10:00:00 GMT</pubDate></item>
    <item><title>bad</title><link>javascript:alert(1)</link></item></channel></rss>"""
    it = parse_feed(xml, "T")
    assert len(it) == 1 and it[0]["title"] == "BTC rises"
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>A</title><link href="https://y.test/1"/><updated>2026-11-09T10:00:00Z</updated></entry></feed>"""
    assert parse_feed(atom, "T")[0]["link"] == "https://y.test/1"


def test_ticker_parsers_and_simulated_no_ticks():
    from app.services import ticker
    assert ticker.parse_binance_prices([{"symbol": "BTCUSDT", "price": "74500.5"}]) == {"BTCUSDT": 74500.5}
    assert ticker.parse_binance_24h([{"symbol": "BTCUSDT", "priceChangePercent": "-0.92"}])["BTCUSDT"] == -0.92
    lst = {"spark": {"result": [{"symbol": "AAPL", "response": [{"meta": {"regularMarketPrice": 110.0, "chartPreviousClose": 100.0}}]}]}}
    px, ch = ticker.parse_yahoo_spark(lst)["AAPL"]; assert px == 110.0 and abs(ch - 10.0) < 1e-6
    old = {"AAPL": {"close": [1, 2, None, 3.0], "chartPreviousClose": 2.0}}
    assert ticker.parse_yahoo_spark(old)["AAPL"][0] == 3.0
    t = ticker.Ticker()
    assert t.cycle() == {}  # testler DATA_MODE=simulated: sahte tick üretilmez


def test_signal_states_and_watcher_alerts():
    import time
    from app.services import signal_watch as sw
    from app.services.terminal import get_terminal
    plan = {"side": "long", "entry": 100.0, "stop": 96.0, "target": 110.0, "atr": 2.0, "net_rr": 2.0, "gross_rr": 2.5}
    assert sw.state_of(plan, 100.2) == "ENTER" and sw.state_of(plan, 98.0) == "WAIT" and sw.state_of(plan, 104.0) == "CHASE"
    assert sw.state_of(plan, 110.0) == "TARGET" and sw.state_of(plan, 95.9) == "STOP"
    short = dict(plan, side="short", stop=104.0, target=90.0)
    assert sw.state_of(short, 99.9) == "ENTER" and sw.state_of(short, 102.0) == "WAIT" and sw.state_of(short, 96.0) == "CHASE" and sw.state_of(short, 90.0) == "TARGET"
    t = get_terminal()
    t.store.put("latest", "crypto:BTC/USDT", {"id": 999, "market": "crypto", "symbol": "BTC/USDT", "name": "Bitcoin", "action": "BUY", "plan": plan, "simulated": False, "price": 99.0})
    now = time.time()
    n = sw.check(t, {"crypto:BTC/USDT": [100.1, 0.0, now]}, {"crypto:BTC/USDT": [100.1, 0.0, now]})
    assert n == 1
    assert sw.check(t, {"crypto:BTC/USDT": [100.1, 0.0, now]}, {"crypto:BTC/USDT": [100.1, 0.0, now]}) == 0  # tekrar bildirim yok
    assert sw.check(t, {"crypto:BTC/USDT": [100.1, 0.0, now - 60]}, {"crypto:BTC/USDT": [95.0, 0.0, now - 60]}) == 0  # eski tick: bildirim yok
    t.store.put("latest", "crypto:BTC/USDT", {"market": "crypto", "symbol": "BTC/USDT", "action": "NO_TRADE", "plan": None})


def test_signal_engine_orderflow_and_market_data_router(monkeypatch):
    import time
    from app.engines.signal_engine import calculate_signal
    now = int(time.time() * 1000)
    r = calculate_signal("X", 101, 100, 300, 100, 900, 100, now)
    assert r["signal"] == "BUY" and r["execution_authorized"] is False
    assert calculate_signal("X", 99, 100, 300, 100, 100, 900, now)["signal"] == "SELL"
    assert calculate_signal("X", 100, 100, 100, 100, 1, 1, now - 5000)["reason"] == "STALE_MARKET_DATA"
    from app.services import orderflow
    tk = orderflow.get_ticker()
    def fake(path):
        if "depth" in path:
            return {"bids": [[100.0 - i * 0.01, 5.0] for i in range(100)], "asks": [[100.1 + i * 0.01, 1.0] for i in range(100)]}
        return [[0, 0, 0, 0, str(100 + i * 0.01), "10"] for i in range(61)]
    monkeypatch.setattr(tk, "_binance_get", fake)
    out = orderflow.analyze("BTC/USDT")
    assert out["order_book_imbalance"] > 0.5 and out["execution_authorized"] is False
    import pytest
    pytest.importorskip("fastapi"); pytest.importorskip("httpx")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient as FTC
    from app.routers.market_data import router
    monkeypatch.delenv("TWELVE_DATA_API_KEY", raising=False)
    a = FastAPI(); a.include_router(router)
    c = FTC(a)  # istemci 'testclient' adresi → uzak sayılır → oturum şart
    assert c.get("/v1/market-data/quote?symbol=AAPL").status_code == 401


def test_notifier_filters_ratelimit_and_channels(monkeypatch):
    from app.services import notifier
    for k in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "CALLMEBOT_PHONE", "CALLMEBOT_APIKEY"):
        monkeypatch.delenv(k, raising=False)
    assert notifier.channels() == []
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t"); monkeypatch.setenv("TELEGRAM_CHAT_ID", "1")
    monkeypatch.setenv("NOTIFY_MAX_PER_HOUR", "2"); monkeypatch.setenv("NOTIFY_IN_SIMULATED", "1")
    assert notifier.channels() == ["telegram"]
    n = notifier.Notifier(); got = []
    monkeypatch.setitem(notifier.SENDERS, "telegram", lambda text: got.append(text))
    ev = lambda t, d: {"type": t, "data": d, "seq": 1, "ts": 0}
    assert not n.handle(ev("news", {"title": "Fed faiz kararını açıkladı", "summary": "", "source": "X", "link": "https://a/1"}))  # dış haberler gitmez
    al = lambda i: ev("alert", {"id": i, "level": "warn", "kind": "x", "message": f"uyarı {i}"})
    assert n.handle(al(1)) and not n.handle(al(1)) and n.handle(al(2)) and not n.handle(al(3))  # tekrar ve saatlik sınır
    assert n.handle(ev("alert", {"id": 5, "level": "signal", "kind": "watch", "message": "BTC AL: giriş bölgesinde"}))  # sinyal sınıra takılmaz
    assert len(got) == 3 and got[-1].startswith("📈")
    assert not n.handle(ev("alert", {"id": 6, "level": "info", "kind": "x", "message": "önemsiz"}))


def test_ai_layer_end_to_end():
    from app.ai import api as ai
    r = ai.insight("crypto", "BTC/USDT")
    assert r["ok"] and r["consensus"]["agents"] and 0 <= r["bull_bear"]["bull_power"] <= 1
    assert r["smart_money"] and r["order_flow"]["source"] in ("binance_depth", "candle_proxy")
    assert "leaderboard" in ai.predictions()
    assert isinstance(ai.opportunities(5, True), list) and "overall" in ai.regime()
    rk = ai.risk_overview(); assert "emergency" in rk
    from app.ai import risk_manager as rm
    s = rm.size(100000, 100.0, 98.0, 0.5, 100.0)
    assert abs(s["risk_amount"] - 500.0) < 1e-6 and s["notional"] == 25000.0 or s["capped_by_max_position"]


def test_market_robots_open_close_size_and_horizon(monkeypatch):
    import time
    from app.execution import paper_trading as pt
    from app.services import autotrader as at, robots, horizon
    from app.services.terminal import get_terminal
    t = get_terminal(); now = time.time()
    costs = {"commission_bps": 2.0, "half_spread_bps": 5.0, "slippage_bps": 2.0, "per_side_bps": 9.0, "round_trip_bps": 18.0}
    plan = {"side": "long", "entry": 100.0, "stop": 96.0, "target": 110.0, "atr": 2.0, "net_rr": 2.0, "gross_rr": 2.5, "costs": costs}
    rep = {"ok": True, "market": "crypto", "symbol": "ETH/USDT", "name": "Ethereum", "action": "BUY", "bias": "BUY", "plan": plan, "confidence": 0.7,
           "sizing": {"qty": 1.0, "notional": 100.0}, "data": {"source": "binance", "is_simulated": False, "fresh": True, "market_open": True}, "blockers": []}
    monkeypatch.setattr(t, "analyze", lambda m, s, tf=None, persist=True: rep)
    hs = horizon.HorizonScanner(t, None); monkeypatch.setattr(horizon, "_HS", hs)
    key = "crypto:ETH/USDT"
    hs.rows[key] = {"market": "crypto", "market_name": "Kripto", "symbol": "ETH/USDT", "name": "Ethereum", "open": True,
                    "h": {"1h": {"bias": "BUY", "tier": "confirmed", "conf": 0.7, "score": 0.5, "price": 100.0, "why": "", "ts": now, "plan": {k: plan[k] for k in ("side", "entry", "stop", "target", "atr", "net_rr")}}}}
    tk = {key: [100.05, 0.0, now]}
    at.set_enabled(t.store, True)
    for m in robots.MARKETS: robots.set_cfg(t.store, m, {"enabled": False})
    assert robots.entries(t, tk, dict(tk)) == 0                                  # robot kapalı → işlem yok
    robots.set_cfg(t.store, "crypto", {"enabled": True, "horizon": "mid", "size_mode": "fixed", "size_value": 500})
    assert robots.entries(t, tk, dict(tk)) == 0                                  # bakiye yüklenmemiş → kurulmadı, işlem yok
    robots.set_cfg(t.store, "crypto", {"horizon": "short", "budget": 20_000})
    assert robots.entries(t, tk, dict(tk)) == 0                                  # vade kısa; sinyal yalnız orta vadede
    import pytest
    with pytest.raises(ValueError):
        robots.set_cfg(t.store, "bist", {"budget": 10_000_000})                  # toplam dağıtım özsermayeyi aşamaz
    robots.set_cfg(t.store, "crypto", {"horizon": "mid"})
    t.store.put("auto_done", "crypto:ETH/USDT:1h:long", {"ts": 0})
    assert robots.entries(t, tk, dict(tk)) == 1
    p = [x for x in pt.positions(t.store, "open") if x["symbol"] == "ETH/USDT"][0]
    assert abs(p["qty"] - 5.0) < 0.5 and p["robot"]["tf"] == "1h"               # 500 TL / ~100 = ~5 adet
    led = robots.ledger(t.store, "crypto", t.account_view())
    assert led["budget"] == 20_000 and led["state"] == "active" and led["used"] > 0 and led["free"] < led["equity"]
    # boyut üst sınırı: devasa sabit tutar robot bakiyesinin %10'una kısılır; serbest bakiye de sınırlar
    qty, note = robots.size_qty(rep, {**robots.get_cfg(t.store, "crypto"), "size_value": 10_000_000}, 20_000.0, 20_000.0)
    assert qty * 100 <= 20_000 * 0.10 + 1 and note
    assert robots.size_qty(rep, {**robots.get_cfg(t.store, "crypto"), "size_mode": "pct", "size_value": 25}, 20_000.0, 300.0)[0] * 100 <= 300.5
    # ters ONAYLI sinyal → kapanış
    hs.rows[key]["h"]["1h"].update(bias="SELL", tier="confirmed")
    assert robots.reversal_exits(t, tk) == 1
    assert all(x["symbol"] != "ETH/USDT" for x in pt.positions(t.store, "open"))
    # zarar limiti: robot bakiyesi %20 erirse durur
    t.store.put("position", "9990", {"id": 9990, "market": "crypto", "symbol": "ZZZ", "side": "long", "qty": 1.0, "entry": 1.0, "stop": 0.5, "target": 2.0, "opened_ts": now, "closed_ts": now, "status": "closed", "exit": 0.0, "pnl": -5000.0, "fees": 0.0, "reason": "stop", "robot": {"tf": "1h", "horizon": "orta", "mode": "risk", "note": ""}})
    assert robots.ledger(t.store, "crypto", t.account_view())["state"] == "halted"
    t.store.delete("position", "9990")
    try:
        robots.set_cfg(t.store, "crypto", {"horizon": "yok"}); assert False
    except ValueError:
        pass
    for m in robots.MARKETS: robots.set_cfg(t.store, m, {"enabled": True, "horizon": "all", "size_mode": "risk", "size_value": 0.5, "budget": 0})


def test_auto_and_connector_routes(client, auth):
    r = client.get("/auto", headers=auth); assert r.status_code == 200 and r.json()["mode"] == "paper"
    rb = client.get("/robots", headers=auth).json(); assert len(rb["markets"]) >= 8 and rb["markets"][0]["horizon"] in ("all", "short", "mid", "long")
    assert client.post("/robots/config", headers=auth, json={"market": "bist", "horizon": "bad"}).status_code == 400
    r = client.post("/auto/toggle", headers=auth, json={"enabled": False}); assert r.json()["enabled"] is False
    c = client.get("/connectors", headers=auth).json()["items"]
    assert any(x["id"] == "binance" and x["active"] for x in c)


def test_keyed_providers_context_hub_and_chain(monkeypatch):
    from datetime import datetime, timezone
    from app.providers import keyed
    from app.integrations import context_hub as ch
    now = datetime(2026, 11, 11, 12, 0, tzinfo=timezone.utc)
    a = keyed.parse_alpaca({"bars": [{"t": f"2026-11-0{d}T15:00:00Z", "o": 1, "h": 2, "l": 0.5, "c": 1.5, "v": 10} for d in (2, 3, 4)]}, "us_equities", "AAPL", "1d", "NYSE", now)
    assert a.source == "alpaca" and len(a) >= 2 and a.c[-1] == 1.5
    p = keyed.parse_polygon({"results": [{"t": 1762000000000 + i * 86400000, "o": 1, "h": 2, "l": 0.5, "c": 1.2, "v": 5} for i in range(3)]}, "us_equities", "AAPL", "1d", "NYSE", now)
    assert p.source == "polygon" and p.delayed
    td = keyed.parse_twelvedata({"status": "ok", "values": [{"datetime": "2026-11-03", "open": "9", "high": "10", "low": "8", "close": "9.5", "volume": "100"}, {"datetime": "2026-11-02", "open": "8", "high": "9", "low": "7", "close": "8.5", "volume": "90"}]}, "bist", "THYAO", "1d", "BIST", now)
    assert td.source == "twelvedata" and td.t[0] < td.t[1]
    import pytest
    from app.providers.live import LiveFeedError
    with pytest.raises(LiveFeedError):
        keyed.parse_twelvedata({"status": "error", "message": "plan"}, "bist", "X", "1d", "BIST", now)
    # FRED + rejim + EVDS + haber ayrıştırma
    fr = ch.parse_fred("VIXCLS", {"observations": [{"date": "2026-11-10", "value": "31.2"}, {"date": "2026-11-09", "value": "."}, {"date": "2026-11-06", "value": "25"}]})
    assert fr["value"] == 31.2 and fr["prev"] == 25.0
    assert ch.risk_regime({"VIXCLS": fr})["regime"] == "risk_off" and ch.risk_regime({})["regime"] == "unknown"
    assert ch.risk_regime({"VIXCLS": {"value": 14.0}})["regime"] == "risk_on"
    assert ch.parse_evds({"items": [{"Tarih": "10-11-2026", "TP_DK_USD_A": "42.1234"}]})["TP_DK_USD_A"]["value"] == 42.1234
    assert ch.parse_news_items({"articles": [{"title": "Borsa yükseldi", "domain": "x.com", "url": "https://x"}]}, "GDELT")[0]["via"] == "GDELT"
    # kaynak hatası diğerlerini bozmaz; anahtarsız → kapalı
    for k in ("FRED_API_KEY", "FINNHUB_API_KEY", "EVDS_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("GDELT", "0")
    d = ch.collect()
    assert d["sources"]["fred"] == "kapalı" and d["regime"]["regime"] == "unknown" and d["news"] == []
    # sağlayıcı zinciri: Alpaca hata verirse Yahoo'ya düşer (burada Yahoo da taklit)
    from app.services import market_feed as mf
    from app.providers import live
    calls = []
    monkeypatch.setitem(keyed.CHAINS, "us_equities", [("alpaca", lambda *a: (_ for _ in ()).throw(LiveFeedError("anahtar yok")))])
    monkeypatch.setattr(live, "fetch_yahoo", lambda *a: calls.append("yahoo") or a and a[0] and td)
    f = mf._live_frame("us_equities", "AAPL", "1d", 50)
    assert calls == ["yahoo"] and "alpaca" in mf.feed_errors()


def test_horizon_scanner_covers_all_markets_and_is_json_safe():
    import json
    from app.services import horizon
    from app.services.terminal import get_terminal
    hs = horizon.HorizonScanner(get_terminal(), None)
    n = hs.cycle(full=True)
    snap = hs.snapshot()
    assert n > 100 and len({r["market"] for r in snap["rows"]}) >= 8
    assert all(set(r["h"]) <= {"15m", "1h", "1d"} for r in snap["rows"])
    json.dumps(snap, default=float)
    only = hs.snapshot(market="crypto")["rows"]
    assert only and all(r["market"] == "crypto" for r in only)
    assert hs.snapshot(tier="confirmed")["rows"] is not None


def test_stop_ignores_prices_before_open():
    """İşlem açılmadan önceki düşüş stop sayılmaz; açıldıktan sonraki sayılır."""
    import numpy as np
    from app.core.types import Frame
    from app.execution import paper_trading as pt
    from app.storage.docstore import MemoryDocStore
    def run(rows, opened):
        st = MemoryDocStore()
        st.put("position", "1", {"id": 1, "market": "crypto", "symbol": "X/USDT", "side": "long", "qty": 1.0, "entry": 100.0, "stop": 98.0, "target": 106.0,
                                 "opened_ts": opened, "status": "open", "fees": 0.0, "exit_bps": 0.0, "commission_bps": 0.0})
        a = np.array(rows, float)
        return pt.check_exits(st, lambda m, s: Frame("crypto", "X/USDT", "1h", "binance", *[a[:, k] for k in range(6)]))
    first = [36000, 97, 101, 96, 100.5, 1]      # dip 96, işlem 10:40'ta açılmadan önce görüldü
    assert run([first], 36000 + 2400) == []
    assert run([first, [39600, 100, 101, 97, 99, 1]], 36000 + 2400)[0]["reason"] == "stop-loss"
    assert run([[36000, 97, 101, 96, 97.5, 1]], 36000 + 2400)[0]["reason"] == "stop-loss"      # mum stopun altında kapandı


def test_robot_fills_at_live_price():
    from app.services import robots
    rep = {"plan": {"side": "long", "entry": 100.0, "stop": 98.0, "target": 106.0, "costs": {"round_trip_bps": 10.0}}}
    p = robots.at_live_price(rep, 100.3)["plan"]
    assert p["entry"] == 100.3 and p["stop"] == 98.0 and p["target"] == 106.0 and abs(p["risk_per_unit"] - 2.3) < 1e-9
    for px in (97.9, 106.1, 102.0):      # stop altı, hedef üstü, kalan kazanç riske değmez
        with pytest.raises(ValueError):
            robots.at_live_price(rep, px)


def test_loss_reasons_and_costs():
    from app.services import robots
    assert [robots.why_closed({"reason": r}) for r in ("stop-loss (canlı)", "hedef (canlı)", "ters sinyal (robot)", "elle kapatıldı", None)] == ["stop", "hedef", "ters", "elle", "elle"]
    # iki yönde 5 bps fark/kayma + komisyon
    assert abs(robots.trade_cost({"entry": 100, "exit": 110, "qty": 2, "exit_bps": 5, "fees": 0.4}) - (0.4 + 210 * 2 * 5 / 1e4)) < 1e-9


def test_trades_report_aggregates():
    import time
    from app.services import robots
    from app.services.terminal import get_terminal
    t = get_terminal(); now = time.time()
    def pos(pid, sym, pnl, tf, mkt="crypto"):
        t.store.put("position", str(pid), {"id": pid, "market": mkt, "symbol": sym, "side": "long", "qty": 2.0, "entry": 100.0, "stop": 95.0, "target": 110.0,
            "opened_ts": now - 3600, "closed_ts": now - 60 * pid, "status": "closed", "exit": 100 + pnl / 2, "pnl": pnl, "fees": 0.1, "reason": "hedef",
            "robot": {"tf": tf, "horizon": robots.HLABEL[tf], "mode": "risk", "note": ""} if tf else None})
    pos(9001, "AAA/USDT", 30.0, "15m"); pos(9002, "BBB/USDT", -10.0, "1d"); pos(9003, "CCC", 5.0, None, "bist")
    r = robots.trades_report(t)
    cl = [x for x in r["rows"] if x["id"] in (9001, 9002, 9003)]
    assert len(cl) == 3 and r["stats"]["closed"] >= 3 and r["stats"]["profit_factor"] is not None
    assert all(x["status"] == "closed" for x in robots.trades_report(t, status="closed")["rows"])
    assert robots.trades_report(t, status="closed", since=now + 10)["rows"] == [] and "balance" in r["account"] and r["stats"]["gross_win"] >= 35
    only_robot = robots.trades_report(t, source="robot")["rows"]
    assert {9001, 9002} <= {x["id"] for x in only_robot} and 9003 not in {x["id"] for x in only_robot}
    assert [x["id"] for x in robots.trades_report(t, horizon="15m")["rows"] if x["id"] >= 9000] == [9001]
    assert any(h["key"] == "kısa" and h["pnl"] >= 30 for h in r["by_horizon"]) and len(r["cum"]) >= 3
    for i in (9001, 9002, 9003):
        t.store.delete("position", str(i))
