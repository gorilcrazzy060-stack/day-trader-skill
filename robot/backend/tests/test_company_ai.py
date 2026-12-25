"""AMD / NVIDIA bağımsız robotlar — çevrimdışı, deterministik."""
import os
os.environ.update(DATA_MODE="simulated", DOCSTORE="memory", MONITOR_ENABLED="false", SEED_DEMO="true", CO_ENABLED="0")
import time
from types import SimpleNamespace

import numpy as np
import pytest
from starlette.testclient import TestClient

from app.api import terminal_api
from app.services import bootstrap, company_ai as co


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


def item(i, title, src="Google News", summ="", ts=None):
    return {"id": f"https://x.test/{i}", "title": title, "link": f"https://x.test/{i}", "source": src, "summary": summ, "ts": ts or time.time()}


def test_classify_claim_verified_and_publisher():
    c = co.classify("AMD announces Instinct MI450 launch - Reuters", "", "Google News", "https://x")
    assert c["publisher"] == "Reuters" and c["category"] in ("product", "customer") and c["credibility"] == 0.8
    r = co.classify("Nvidia reportedly in talks for new deal - Bloomberg", "", "Google News")
    assert r["claim"] and "iddia" in r["verification"]
    s = co.classify("SEC 8-K: Önemli olay bildirimi", "Form 8-K", "SEC EDGAR", "https://www.sec.gov/Archives/x")
    assert s["category"] == "sec" and s["credibility"] == 0.95 and "doğrulanmış" in s["verification"]
    assert co.classify("Chip stock surges on record growth", "", "Yahoo Finance")["sentiment_label"] == "olumlu"
    assert co.classify("Export ban delay hits shares, shares fall", "", "Yahoo Finance")["sentiment_label"] == "olumsuz"


def test_sec_and_finnhub_parsers():
    now = time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now - 86400))
    p = {"filings": {"recent": {"form": ["8-K", "ARS", "4"], "filingDate": [day, day, "2020-01-01"], "accessionNumber": ["0000002488-26-000001", "0000002488-26-000002", "0000002488-20-000003"], "primaryDocument": ["a.htm", "b.htm", "c.htm"]}}}
    out = co.parse_sec_submissions(p, "0000002488", now)
    assert len(out) == 1 and out[0]["link"].endswith("/2488/000000248826000001/a.htm")
    assert co.parse_finnhub_metric({"metric": {"grossMarginTTM": 52.1, "peTTM": 40}})["gross_margin_ttm"] == 52.1
    assert co.parse_finnhub_targets({"targetMean": 200, "targetHigh": 250, "targetLow": 150, "targetMedian": 195, "lastUpdated": "2026-11-01"})["mean"] == 200
    assert co.parse_finnhub_reco([{"period": "2026-11-01", "strongBuy": 10, "buy": 20, "hold": 5, "sell": 1, "strongSell": 0}])["buy"] == 20
    assert co.parse_finnhub_earnings({"earningsCalendar": [{"date": "2026-11-20", "epsEstimate": 1.2}]})[0]["date"] == "2026-11-20"


def test_prediction_build_resolve_immutable_and_performance():
    amd = co.COMPANIES["amd"]
    p = co.build_prediction(amd, "short", 100.0, 2.0, {"action": "BUY", "confidence": 0.6, "headline": "x"}, 8.0, 1000.0)
    assert p["direction"] == "up" and p["target"] > 100 > p["stop"] and p["expected_return_pct"] < p["expected_gross_pct"]
    assert co._sha(p["core"]) == p["sha256"]
    hit = co.resolve_prediction(p, p["target"] + 0.01, 1000.0 + 3600)
    assert hit["status"] == "target" and hit["hit_dir"] and hit["net_return_pct"] > 0 and hit["miss_reason"] is None
    miss = co.resolve_prediction(p, p["stop"] - 0.01, 1000.0 + 600)
    assert miss["status"] == "stop" and not miss["hit_dir"] and miss["miss_reason"]
    assert co.resolve_prediction(p, 100.5, 1000.0 + 3600) is None
    exp = co.resolve_prediction(p, 100.5, 1000.0 + p["horizon_days"] * 86400 * 2)
    assert exp["status"] == "expired" and exp["hit_dir"]
    flat = co.build_prediction(amd, "mid", 100.0, 2.0, {"action": "HOLD"}, 8.0, 1000.0)
    assert flat["direction"] == "flat" and flat["target"] is None
    assert co.resolve_prediction(flat, 101.0, 1000.0 + 30 * 86400 * 2)["hit_dir"]
    # performans: sonuç yokken oranlar None
    empty = co.performance([{**p, "status": "open"}])
    assert empty["all"]["direction_accuracy_pct"] is None and empty["all"]["open"] == 1
    done = [{**p, **hit}, {**p, **miss}]
    perf = co.performance(done)
    assert perf["all"]["direction_accuracy_pct"] == 50.0 and perf["all"]["target_hit_pct"] == 50.0 and perf["short"]["resolved"] == 2 and perf["mid"]["resolved"] == 0
    assert co.calibrate(0.7, 0, 0) is None and 0.5 < co.calibrate(0.7, 8, 10) < 0.8


def fake_frames(robot, simulated=False):
    n = 300
    c = 100 + np.cumsum(np.random.default_rng(3).normal(0, 1, n))
    mk = lambda: SimpleNamespace(c=c, h=c + 1.5, l=c - 1.5, o=c, v=np.full(n, 1e6), t=np.arange(n) * 86400.0 + 1.7e9, is_simulated=simulated, source="yahoo", delayed=False)  # noqa: E731
    robot.frames = lambda: {"1h": mk(), "1d": mk()}


def test_robots_are_independent_and_dedup(client, auth):
    hub = co.get_hub(terminal_api.T())
    a, n = hub.robots["amd"], hub.robots["nvda"]
    assert a.k["news"] != n.k["news"] and a.k["pred"] != n.k["pred"] and a is not n
    now = time.time()
    items = [item(1, "AMD unveils new Instinct MI450 GPU - Reuters", ts=now), item(2, "Nvidia Blackwell demand surges - CNBC", ts=now),
             item(3, "AMD unveils new Instinct MI450 GPU - Bloomberg", ts=now + 1), item(4, "Weather in Paris", ts=now)]
    assert a.ingest(items) == 1 and n.ingest(items) == 1   # alakasız ve çift haber elendi
    an, nn = a.news(), n.news()
    assert all("AMD" in x["title"] for x in an) and all("Nvidia" in x["title"] for x in nn)
    assert a.dup_count() == 1 and n.dup_count() == 0
    # AMD haberi yalnız AMD haritasında kanıt sayılır; NVIDIA'nın kendi deposu etkilenmez
    pa = {e["name"]: e for e in a.projects()["competitors"] + a.projects()["suppliers"]}
    assert pa["TSMC"]["status"].startswith("genel bilgi") and pa["TSMC"]["verified"] is False
    fake_frames(a); fake_frames(n)
    real_analyze = a.t.analyze
    a.t.analyze = lambda m, s, tf, persist=False: {"action": "BUY" if s == "AMD" else "SELL", "confidence": 0.6, "headline": s, "plan": {"costs": {}}}
    ma, mn = a.make_predictions(force=True), n.make_predictions(force=True)
    assert {p["direction"] for p in ma} == {"up"} and {p["direction"] for p in mn} == {"down"}
    assert len(a.preds()) == 3 and len(n.preds()) == 3 and all(p["co"] == "amd" for p in a.preds())
    assert all(a.verify(p) for p in a.preds()) and all(p["conf_calibrated"] is None and "kalibre edilmedi" in p["calibration_note"] for p in a.preds())
    first = a.preds()[0]
    a.preds()[0]["price"] = 1  # bellekteki kopya; çekirdek mühür kopyadan etkilenmez
    assert a.verify({**first, "core": {**first["core"], "price": 1}}) is False
    # yön değişince yeni sürüm, eskisi korunur
    a.t.analyze = lambda m, s, tf, persist=False: {"action": "SELL", "confidence": 0.6, "headline": "d", "plan": {"costs": {}}}
    a.make_predictions(force=True)
    vs = [p for p in a.preds() if p["horizon"] == "short"]
    assert len(vs) == 2 and vs[0]["version"] == 2 and vs[0]["supersedes"] == vs[1]["seq"] and vs[1]["direction"] == "up"
    a.t.analyze = real_analyze
    for r in (a, n):
        del r.frames


def test_simulated_data_is_not_predicted(client, auth):
    r = co.get_hub(terminal_api.T()).robots["amd"]
    before = len(r.preds())
    fake_frames(r, simulated=True)
    assert r.make_predictions(force=True) == [] and len(r.preds()) == before
    assert "SİMÜLASYON" in r.health["predict"]["err"]
    del r.frames


def test_routes_and_report(client, auth):
    assert client.get("/co/status").status_code == 401
    st = client.get("/co/status", headers=auth).json()
    assert {x["id"] for x in st["robots"]} == {"amd", "nvda"} and st["auto_orders"] is False
    for cid in ("amd", "nvda"):
        for ep in ("market", "news", "projects", "signals", "predictions", "performance", "report"):
            r = client.get(f"/co/{cid}/{ep}", headers=auth)
            assert r.status_code == 200, (cid, ep, r.text[:200])
        m = client.get(f"/co/{cid}/market", headers=auth).json()
        assert m["status"] in ("SİMÜLASYON", "veri yok") and m["unavailable"]
    assert client.get("/co/zzz/market", headers=auth).status_code == 404
    rep = client.post("/co/amd/report/build", headers=auth).json()["report"]
    sec = rep["sections"]
    assert [k.split("_")[0] for k in sec] == [str(i) for i in range(1, 10)] and "birleştirilmedi" in rep["status_line"]
    assert client.get("/co/amd/report", headers=auth).json()["report"]["date"] == rep["date"]
    assert client.post("/co/amd/approve", headers=auth, json={"horizon": "bad"}).status_code == 400
    assert client.post("/co/amd/approve", headers=auth, json={"horizon": "short"}).status_code == 400  # simüle veri / öneri yok → onay verilemez


def test_analyst_sec_global_parsers_and_routes(client, auth, monkeypatch):
    rec = co.parse_finnhub_reco_all([{"period": "2026-11-01", "strongBuy": 12, "buy": 20, "hold": 8, "sell": 1, "strongSell": 0}])
    c = co.consensus(rec[0])
    assert c["analysts"] == 41 and c["label"] == "AL yönlü"
    assert co.consensus(None) is None and co.consensus({"strong_buy": 0, "buy": 0, "hold": 0, "sell": 0, "strong_sell": 0}) is None
    assert co.parse_finnhub_surprises([{"period": "2026-09-30", "actual": 1.1, "estimate": 1.0, "surprisePercent": 10}])[0]["surprise_pct"] == 10
    n = co.parse_finnhub_company_news([{"headline": "AMD wins", "url": "https://x.test/a", "datetime": 1760000000, "source": "Reuters"}, {"headline": "", "url": ""}])
    assert len(n) == 1 and n[0]["source"] == "Reuters"
    sec = co.parse_sec_recent({"filings": {"recent": {"form": ["10-Q", "ARS"], "filingDate": ["2026-11-01", "2026-10-01"], "accessionNumber": ["0000002488-26-000009", "0000002488-26-000008"], "primaryDocument": ["q.htm", "a.htm"]}}}, "0000002488")
    assert sec[0]["label"] == "Çeyreklik rapor" and sec[1]["label"] is None and "/2488/000000248826000009/q.htm" in sec[0]["link"]
    # anahtar yokken: dürüst "bağlı değil", kurumlar kaynak listesi olarak
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    a = client.get("/co/amd/analysts", headers=auth).json()
    assert a["available"] is False and "FINNHUB_API_KEY" in a["unavailable_note"] and "Goldman Sachs" in a["institutions"] and "teyidi değildir" in a["note"]
    assert client.post("/co/amd/analyst-snapshot", headers=auth).status_code == 400
    assert client.get("/co/nvda/analyst-history", headers=auth).json()["history"] == []
    # anahtar varsa: anlık görüntü + hedef fiyat değişim uyarısı (ağ sahte)
    monkeypatch.setenv("FINNHUB_API_KEY", "k")
    r = co.get_hub(terminal_api.T()).robots["amd"]
    pay = {"stock/recommendation": [{"period": "2026-11-01", "strongBuy": 10, "buy": 20, "hold": 5, "sell": 1, "strongSell": 0}], "stock/earnings": [],
           "stock/price-target": {"targetMean": 200.0, "targetHigh": 250, "targetLow": 150, "targetMedian": 195, "lastUpdated": "2026-11-01"}}
    r._fh = lambda path, **q: pay[path]
    s1 = r.analyst_snapshot(1_760_000_000.0)
    assert s1["target_mean"] == 200.0 and s1["consensus"]["label"] == "AL yönlü"
    pay["stock/price-target"] = {**pay["stock/price-target"], "targetMean": 210.0}
    r.analyst_snapshot(1_760_000_000.0 + 86400)
    h = r.analyst_history()
    assert [x["target_mean"] for x in h] == [210.0, 200.0]
    assert any(al.get("kind") == "co_target" for al in terminal_api.T().store.list("alert", 20))
    del r._fh
    # SEC: ağ hatası → boş liste + açık hata
    r._fetch = lambda url: (_ for _ in ()).throw(OSError("offline"))
    sj = client.get("/co/amd/sec", headers=auth).json()
    assert sj["filings"] == [] and "SEC'e erişilemedi" in sj["error"]
    del r._fetch
    # küresel liste
    wl = client.get("/global/watchlist", headers=auth).json()["stocks"]
    assert [x["symbol"] for x in wl] == ["AMD", "NVDA", "TSM", "ASML", "AVGO", "MU", "ARM", "INTC"]
    monkeypatch.delenv("FINNHUB_API_KEY", raising=False)
    g = client.get("/global/market", headers=auth).json()
    assert len(g["stocks"]) == 8 and all(x["status"] in ("SİMÜLASYON", "veri yok") for x in g["stocks"]) and all(x["fundamentals_available"] is False for x in g["stocks"])
    assert client.get("/global/stock/TSM", headers=auth).status_code == 200 and client.get("/global/stock/ZZZ", headers=auth).status_code == 404
    assert client.get("/global/news", headers=auth).json()["available"] is False


def test_alpha_xbrl_summary_critical_technical(client, auth, monkeypatch):
    import json as _j
    a = co.parse_alpha_news({"feed": [{"title": "AMD beats", "url": "https://x.test/1", "time_published": "20261101T120000", "source": "Reuters", "summary": "s",
                                       "ticker_sentiment": [{"ticker": "AMD", "ticker_sentiment_score": "0.4", "ticker_sentiment_label": "Bullish", "relevance_score": "0.9"}]}]}, "AMD")
    assert len(a) == 1 and a[0]["av_score"] == pytest.approx(0.4)
    with pytest.raises(RuntimeError):
        co.parse_alpha_news({"Information": "rate limit"}, "AMD")
    c = co.classify("AMD neutral note", "", "Reuters", "https://x.test/1", 0.5)
    assert c["sentiment_source"] and c["sentiment"] > 0
    q = lambda end, v, fp: {"end": end, "val": v, "form": "10-Q", "fy": 2026, "fp": fp, "start": None}
    s = co.news_summary([{"sentiment": 0.6, "credibility": 0.7, "category_label": "Bilanço"}, {"sentiment": -0.1, "credibility": 0.5, "category_label": "Bilanço"}])
    assert s["articles"] == 2 and "bias" in s
    r = co.get_hub(terminal_api.T()).robots["amd"]
    monkeypatch.setattr(r, "_fetch", lambda url: (_ for _ in ()).throw(OSError("offline")))
    assert r.sec_fundamentals()["available"] is False
    # kritik akış: tekrar yazmaz
    assert r._crit("news", "high", "Test olayı", key="t1") is True and r._crit("news", "high", "Test olayı", key="t1") is False
    ev = client.get("/co/critical", headers=auth).json()
    assert any(e["text"] == "Test olayı" for e in ev["events"]) and "amd" in ev["scanners"]
    assert client.get("/co/amd/critical", headers=auth).json()["events"][0]["co"] == "amd"
    assert client.get("/co/nvda/critical", headers=auth).json()["events"] == [] or all(e["co"] == "nvda" for e in client.get("/co/nvda/critical", headers=auth).json()["events"])
    r.cycle()
    assert r.scan["cycles"] >= 1 and r.scan["last_ms"] is not None
    t = client.get("/co/amd/technical?tf=1d", headers=auth).json()
    assert t["available"] in (True, False)
    if t["available"]:
        assert len(t["rsi"]) == len(t["macd"]) == len(t["macd_hist"]) and t["verdict"]
    assert "summary" in client.get("/co/amd/news", headers=auth).json()


def test_rules_ml_backtest(client, auth):
    from app.services import watch_tools
    r = client.post("/price-rules", json={"symbol": "INTC", "kind": "PRICE_ABOVE", "threshold": 25}, headers=auth)
    assert r.status_code == 200, r.text
    assert client.post("/price-rules", json={"symbol": "ZZZ", "kind": "PRICE_ABOVE", "threshold": 1}, headers=auth).status_code == 400
    assert client.post("/price-rules", json={"symbol": "AMD", "kind": "BAD", "threshold": 1}, headers=auth).status_code == 400
    t = terminal_api.T()
    px = iter([24.0, 25.5, 26.0])
    assert watch_tools.check_rules(t, lambda m, s: next(px)) == 0   # ilk okuma: kesişim yok
    assert watch_tools.check_rules(t, lambda m, s: next(px)) == 1   # 24 -> 25.5: kesişti
    assert watch_tools.check_rules(t, lambda m, s: next(px)) == 0   # tekrar uyarmaz
    assert any(a.get("kind") == "price_rule" for a in t.store.list("alert", 50))
    rid = client.get("/price-rules", headers=auth).json()["rules"][0]["id"]
    assert client.delete(f"/price-rules/{rid}", headers=auth).status_code == 200 and client.delete(f"/price-rules/{rid}", headers=auth).status_code == 404
    ml = client.get("/global/stock/AMD/ml", headers=auth).json()
    assert ml["available"] is False and "SİMÜLASYON" in ml["reason"]
    bt = client.get("/global/stock/AMD/backtest", headers=auth).json()
    assert bt["available"] and "strategy_return_pct" in bt and bt["simulated"] is True
    # modelin kendisi: gerçek (simüle olmayan) sentetik seri ile
    import numpy as np
    from types import SimpleNamespace
    rng = np.random.default_rng(1); c = 100 * np.cumprod(1 + rng.normal(0.0005, 0.01, 900))
    watch_tools._frame = lambda m, s, tf="1d", n=1200: SimpleNamespace(c=c, is_simulated=False)
    m = watch_tools.ml_forecast("us_equities", "AMD")
    assert (m["available"] and 0 <= m["probability_up_5d"] <= 1 and "naive_baseline" in m) or "scikit-learn" in m["reason"]


def test_env_loader_and_live_quotes(tmp_path, monkeypatch):
    from app.core import envload
    from app.services import live_quotes as lq
    from app.services.ticker import Ticker
    f = tmp_path / ".env"
    f.write_text('# yorum\nFOO_TEST_KEY=abc123\nexport BAR_TEST="iki kelime"\nEMPTY_TEST=\nKEEP_TEST=yeni  # not\n')
    monkeypatch.setenv("KEEP_TEST", "eski"); monkeypatch.delenv("FOO_TEST_KEY", raising=False); monkeypatch.delenv("BAR_TEST", raising=False)
    envload.load_env([f])
    import os
    assert os.environ["FOO_TEST_KEY"] == "abc123" and os.environ["BAR_TEST"] == "iki kelime" and os.environ["KEEP_TEST"] == "eski" and "EMPTY_TEST" not in os.environ
    assert lq.parse_finnhub_quote({"c": 127.5, "dp": 1.2, "t": 1700000000}) == (127.5, 1.2, 1700000000.0)
    assert lq.parse_finnhub_quote({"c": 0, "t": 0}) is None
    q = lq.parse_twelve_quotes({"XAU/USD": {"symbol": "XAU/USD", "close": "2720.5", "percent_change": "0.4", "timestamp": 1700000000, "is_market_open": True}, "BAD": {"status": "error"}})
    assert list(q) == ["XAU/USD"] and q["XAU/USD"][0] == 2720.5
    assert lq.parse_twelve_quotes({"symbol": "EUR/USD", "close": "1.08", "percent_change": "0.1", "timestamp": 1})["EUR/USD"][0] == 1.08
    t = Ticker(); t.set_priority("us_equities:AMD", 130.0, 1.0, 1700000000, "finnhub")
    ch = {}; t._set("us_equities:AMD", 99.0, None, time.time(), ch)   # Yahoo/Binance öncelikli değeri ezmez
    assert t.ticks["us_equities:AMD"][0] == 130.0 and ch == {}
    assert lq.td_symbol("XAUUSD") == "XAU/USD"


def test_report_text_and_auto_robot(client, auth):
    r = co.get_hub(terminal_api.T()).robots["nvda"]
    assert client.post("/co/nvda/report/build", json={}, headers=auth).status_code == 200
    tx = client.get("/co/nvda/report/text", headers=auth).json()["text"]
    assert "NVIDIA" in tx and "1) PİYASA" in tx and "9) KAYNAKLAR" in tx and "yatırım tavsiyesi değildir" in tx
    both = client.get("/co/report/text", headers=auth).json()["text"]
    assert "NVIDIA" in both
    a = client.get("/co/nvda/auto", headers=auth).json()
    assert a["config"]["enabled"] is False and a["trades"] == 0
    assert client.post("/co/nvda/auto", json={"budget": 5}, headers=auth).status_code == 400
    assert client.post("/co/nvda/auto", json={"horizons": ["x"]}, headers=auth).status_code == 400
    a = client.post("/co/nvda/auto", json={"enabled": True, "budget": 20000, "min_conf": 60, "horizons": ["short"]}, headers=auth).json()
    assert a["config"]["enabled"] and a["config"]["budget"] == 20000
    # simüle veri / kapalı piyasa: robot işlem AÇMAZ
    r.auto_trade(time.time())
    assert client.get("/co/nvda/auto", headers=auth).json()["open"] == []
    # kapıları geç: açık piyasa + gerçek veri + onay veren analiz -> tek pozisyon, bütçe sınırlı
    from types import SimpleNamespace
    import numpy as np
    d = SimpleNamespace(is_simulated=False, c=np.array([100.0] * 40), t=np.arange(40.0), h=np.array([101.0] * 40), l=np.array([99.0] * 40), o=np.array([100.0] * 40), v=np.array([1e6] * 40), source="x")
    r.frames = lambda: {"1d": d, "1h": d}
    r.market_open = lambda: True
    real = r.t.analyze
    r.t.analyze = lambda m, s, tf, persist=False: {"action": "BUY", "confidence": 0.8, "plan": {"side": "long", "entry": 100.0, "stop": 95.0, "target": 110.0, "costs": {"half_spread_bps": 1, "slippage_bps": 1, "commission_bps": 1}},
                                                      "sizing": {"qty": 500}, "data": {"is_simulated": False, "source": "x"}, "market": r.co["market"], "symbol": r.co["symbol"], "blockers": []}
    r.preds = lambda: [{"horizon": "short", "status": "open", "direction": "up", "conf_raw": 0.8, "conf_calibrated": None, "seq": 991}]
    try:
        r.auto_trade(time.time())
        st = client.get("/co/nvda/auto", headers=auth).json()
        assert len(st["open"]) == 1 and st["open"][0]["qty"] * st["open"][0]["entry"] <= 20000 * 1.01 and st["open"][0]["auto"] is True
        r.auto_trade(time.time())   # aynı tahmin için ikinci deneme yok
        assert len(client.get("/co/nvda/auto", headers=auth).json()["open"]) == 1
    finally:
        r.t.analyze = real
        del r.frames, r.market_open, r.preds


def test_feed_chain_independent_and_no_silent_simulation(monkeypatch):
    import numpy as np
    from app.core import runtime
    from app.core.types import Frame
    from app.providers import keyed, live
    from app.services import market_feed as mf

    def mk(src):
        t = np.arange(1, 60, dtype=float) * 86400 + 1.7e9
        z = np.linspace(100, 110, len(t))
        return Frame("us_equities", "AMD", "1d", src, t, z, z + 1, z - 1, z, np.ones(len(t)) * 1000)

    monkeypatch.setattr(runtime.CFG, "data_mode", "auto")
    mf.clear_cache(); mf._LIVE_LAST.clear(); mf._FAIL_UNTIL.clear(); mf._LAST_ERRORS.clear()
    boom = lambda *a, **k: (_ for _ in ()).throw(live.LiveFeedError("kapalı"))
    monkeypatch.setattr(live, "fetch_yahoo", boom)
    monkeypatch.setitem(keyed.CHAINS, "us_equities", [("twelvedata", boom)])
    monkeypatch.setitem(keyed.LAST_RESORT, "us_equities", [("stooq", boom)])
    with pytest.raises(mf.FeedError):                      # hepsi düştü → sahte veri YOK
        mf.get_frame("us_equities", "AMD", "1d", 50)
    # Yahoo devre kesici açıkken bile anahtarlı sağlayıcı çalışır
    mf._FAIL_UNTIL.clear(); mf._FAIL_UNTIL["yahoo"] = 9e12
    monkeypatch.setitem(keyed.CHAINS, "us_equities", [("twelvedata", lambda *a: mk("twelvedata"))])
    f = mf.get_frame("us_equities", "AMD", "1d", 50)
    assert f.source == "twelvedata" and not f.is_simulated
    # sonra tamamen düşerse son gerçek veri 'eski' notuyla döner
    mf._CACHE.clear(); mf._FAIL_UNTIL.clear()
    monkeypatch.setitem(keyed.CHAINS, "us_equities", [("twelvedata", boom)])
    g = mf.get_frame("us_equities", "AMD", "1d", 50)
    assert g.delayed and "GERÇEK" in g.note and not g.is_simulated
