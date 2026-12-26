"""Uygulama ekranları: tek robot listesi, tek anahtar, dürüst durum cümlesi. Ağ yok."""
import os
import time

import pytest

os.environ.setdefault("DATA_MODE", "simulated")
os.environ.setdefault("DOCSTORE", "memory")

from app.core import runtime  # noqa: E402
from app.markets.registry import MARKETS  # noqa: E402
from app.risk import kill_switch  # noqa: E402
from app.services import app_view, autotrader, company_ai, crypto_ai, robots, ticker  # noqa: E402


@pytest.fixture()
def term(monkeypatch):
    from app.services.terminal import Terminal
    from app.storage.docstore import MemoryDocStore
    t = Terminal(MemoryDocStore())
    bot = crypto_ai.CryptoBot(t)
    monkeypatch.setattr(crypto_ai, "get_bot", lambda *a: bot)
    for c in ("amd", "nvda"):
        monkeypatch.setattr(company_ai.robot(c), "store", t.store)
    monkeypatch.setattr(ticker, "_T", ticker.Ticker())
    return t


def by(d, rid):
    return next(r for r in d["robots"] if r["id"] == rid)


def test_list_has_every_robot_and_starts_idle(term):
    d = app_view.robot_list(term)
    assert {r["id"] for r in d["robots"]} == {"m:" + m for m in MARKETS} | {"crypto", "co:amd", "co:nvda"}
    assert not any(r["enabled"] for r in d["robots"])
    assert by(d, "m:crypto")["state"] == "unset"


def test_switch_needs_budget_then_works(term):
    with pytest.raises(ValueError):
        app_view.set_robot(term, "m:crypto", True, None)
    r = by(app_view.set_robot(term, "m:crypto", True, 5000), "m:crypto")
    assert r["enabled"] and r["budget"] == 5000
    r = by(app_view.set_robot(term, "m:crypto", False, None), "m:crypto")
    assert not r["enabled"] and r["budget"] == 5000 and r["state"] == "off"


def test_switch_turns_auto_back_on(term):
    autotrader.set_enabled(term.store, False)
    app_view.set_robot(term, "m:crypto", True, 1000)
    assert autotrader.enabled(term.store)


def test_bad_input(term):
    for b in (0, -5, float("nan"), 1e12):
        with pytest.raises(ValueError):
            app_view.set_robot(term, "m:crypto", True, b)
    with pytest.raises(LookupError):
        app_view.set_robot(term, "yok", True, 500)
    with pytest.raises(LookupError):
        app_view.set_robot(term, "m:yok", True, 500)
    with pytest.raises(ValueError):
        app_view.set_robot(term, "m:crypto", None, None)


def test_all_on_never_exceeds_account_and_off_keeps_budget(term):
    app_view.set_robot(term, "m:crypto", True, 40000)
    d = app_view.set_all(term, True)
    assert all(r["enabled"] for r in d["robots"])
    assert by(d, "m:crypto")["budget"] == 40000
    assert sum(r["budget"] for r in d["robots"] if r["id"].startswith("m:")) <= d["equity"]
    d = app_view.set_all(term, False)
    assert not any(r["enabled"] for r in d["robots"]) and by(d, "m:crypto")["budget"] == 40000


def test_state_sentence_is_honest(term, monkeypatch):
    app_view.set_robot(term, "m:crypto", True, 5000)
    assert "Simülasyon" in by(app_view.robot_list(term), "m:crypto")["why"]
    monkeypatch.setattr(runtime.CFG, "data_mode", "auto")
    assert by(app_view.robot_list(term), "m:crypto")["state"] == "wait"
    ticker.get_ticker().ticks["crypto:BTC/USDT"] = [100.0, 1.0, time.time()]
    assert by(app_view.robot_list(term), "m:crypto")["state"] == "ready"
    ticker.get_ticker().ticks["crypto:BTC/USDT"][2] -= 60
    assert by(app_view.robot_list(term), "m:crypto")["state"] == "wait"
    ticker.get_ticker().ticks["crypto:BTC/USDT"][2] = time.time()
    kill_switch.trip(term.store, "test", "test")
    assert by(app_view.robot_list(term), "m:crypto")["state"] == "halted"


def test_live_state(term, monkeypatch):
    assert app_view.live_state()["state"] == "sim"
    monkeypatch.setattr(runtime.CFG, "data_mode", "auto")
    tk = ticker.get_ticker()
    tk.status["crypto"] = {"ok": False, "err": "erişilemedi", "ts": 1}
    s = app_view.live_state()
    assert s["state"] == "wait" and s["error"] == "erişilemedi"
    tk.ticks["crypto:BTC/USDT"] = [1.0, 0.0, time.time()]
    s = app_view.live_state()
    assert s["state"] == "live" and s["fresh"] == 1 and s["error"] is None


def test_sparks_do_no_network(term, monkeypatch):
    from app.services import market_feed as feed
    feed.clear_cache()
    assert app_view.sparks("crypto") == {} and app_view.sparks("yok") == {}
    feed.get_frame("crypto", "BTC/USDT", "1h", 100)
    assert len(app_view.sparks("crypto")["BTC/USDT"]) == 40


def test_quotes_prefer_live_tick_and_never_invent(term):
    from app.services import market_feed as feed
    feed.clear_cache()
    assert app_view.quotes("crypto") == [] and app_view.quotes("yok") == []
    feed.get_frame("crypto", "ETH/USDT", "1h", 100)
    ticker.get_ticker().ticks["crypto:BTC/USDT"] = [123.0, 1.5, time.time()]
    d = {r["symbol"]: r for r in app_view.quotes("crypto")}
    assert set(d) == {"BTC/USDT", "ETH/USDT"}
    assert d["BTC/USDT"]["price"] == 123.0 and not d["BTC/USDT"]["simulated"]
    assert d["ETH/USDT"]["simulated"]


def test_binance_mini_change_is_computed():
    got = ticker.parse_binance_24h([{"symbol": "BTCUSDT", "openPrice": "200", "lastPrice": "210"}])
    assert abs(got["BTCUSDT"] - 5.0) < 1e-9


def test_kraken_takes_over_when_binance_is_down(term, monkeypatch):
    import json
    from app.providers import live
    from app.services import market_feed as feed
    monkeypatch.setattr(runtime.CFG, "data_mode", "auto")
    now = int(time.time()) // 3600 * 3600

    def get(url, timeout=0):
        if "kraken" not in url:
            raise live.LiveFeedError("HTTP 451", status=451)
        if "Ticker" in url:
            return json.dumps({"error": [], "result": {"XBTUSDT": {"c": ["50000.5", "1"]}}}).encode()
        return json.dumps({"error": [], "result": {"XBTUSDT": [[now - 3600 * i, "1", "3", "1", "2", "1.5", "9", 4] for i in range(5, -1, -1)], "last": now}}).encode()
    monkeypatch.setattr(live, "_http_get", get)
    monkeypatch.setattr(ticker, "_http_get", get)
    tk = ticker.get_ticker()
    tk._do_crypto([("crypto", "BTC/USDT", "BTCUSDT")], {})
    assert tk.ticks["crypto:BTC/USDT"][0] == 50000.5 and app_view.live_state()["state"] == "live"
    feed.clear_cache()
    f = feed.get_frame("crypto", "BTC/USDT", "1h", 100)
    assert f.source == "kraken" and not f.is_simulated and len(f) == 5
    feed.clear_cache()


def test_light_mode_switch(monkeypatch):
    monkeypatch.delenv("LIGHT", raising=False)
    monkeypatch.delenv("RENDER", raising=False)
    assert not runtime.light()
    monkeypatch.setenv("RENDER", "true")
    assert runtime.light()
    monkeypatch.setenv("LIGHT", "0")
    assert not runtime.light()
