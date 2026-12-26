"""Kripto Robotu · indikatör kataloğu · kaynak dizini — çevrimdışı."""
import os
os.environ.update(DATA_MODE="simulated", DOCSTORE="memory", MONITOR_ENABLED="false", SEED_DEMO="true", CO_ENABLED="0", CRYPTO_BOT_ENABLED="0")
from datetime import datetime, timezone

import numpy as np
import pytest
from starlette.testclient import TestClient

from app.analysis import indicators_ext as X
from app.api import terminal_api
from app.providers import simulated
from app.services import bootstrap, crypto_ai as ca, source_discovery as sd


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


def frame(sym="BTC/USDT", tf="1h", n=500):
    return simulated.get_frame("crypto", sym, tf, 1500, datetime.now(timezone.utc)).tail(n)


def test_indicator_math_known_values():
    c = np.array([44, 44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64], dtype=float)
    r = X.I.rsi(c[1:], 14)
    assert 69.5 < r[14] < 71.5                  # StockCharts Wilder örneği: ilk RSI = 70.53
    assert X.roc(c, 5)[-1] == pytest.approx((c[-1] / c[-6] - 1) * 100)
    h, l = c + 1, c - 1
    wr = X.williams_r(h, l, c, 14)
    assert -100 <= wr[-1] <= 0
    st, dr = X.supertrend(np.linspace(10, 30, 80) + 1, np.linspace(10, 30, 80) - 1, np.linspace(10, 30, 80))
    assert dr[-1] == 1                           # yükselen seride trend yukarı
    assert X.psar(np.linspace(10, 30, 60) + 1, np.linspace(10, 30, 60) - 1)[-1] < 30


def test_catalog_has_all_groups_and_summary():
    cat = X.compute_catalog(frame())
    assert cat["ok"] and len(cat["items"]) >= 35
    groups = {i["group"] for i in cat["items"]}
    assert groups >= {"ma", "osc", "trend", "vol", "volume"}
    s = cat["summary"]["all"]
    assert s["buy"] + s["sell"] + s["neutral"] == s["total"] and s["verdict"] in ("GÜÇLÜ AL", "AL", "NÖTR", "SAT", "GÜÇLÜ SAT")
    assert {i["label"] for i in cat["items"]} <= {"AL", "SAT", "NÖTR"}
    assert "pivot" in cat["levels"]
    assert not X.compute_catalog(frame(n=30))["ok"]


def test_parsers_and_scoring():
    assert ca.parse_fng({"data": [{"value": "25", "value_classification": "Extreme Fear", "timestamp": "1"}, {"value": "30"}]})["value"] == 25
    g = ca.parse_paprika_global({"market_cap_usd": 3e12, "volume_24h_usd": 1e11, "bitcoin_dominance_percentage": 58.2, "market_cap_change_24h": 1.2})
    assert g["btc_dominance"] == 58.2
    d = ca.parse_derivs({"lastFundingRate": "0.0009", "markPrice": "100", "indexPrice": "99.9", "nextFundingTime": 0}, {"openInterest": "5"},
                        [{"sumOpenInterestValue": "100"}, {"sumOpenInterestValue": "110"}], [{"longShortRatio": "2.4", "longAccount": "0.7"}], [{"buySellRatio": "0.8"}])
    assert d["funding_pct"] == 0.09 and d["oi_change_pct"] == 10.0 and d["long_short"] == 2.4
    cat = X.compute_catalog(frame())
    hot = ca.score_coin(cat, cat, d, {"value": 85, "label": "Extreme Greed"})
    cool = ca.score_coin(cat, cat, {"funding": -0.0005, "long_short": 0.6, "taker_ratio": 1.3}, {"value": 10, "label": "Extreme Fear"})
    assert cool["score"] > hot["score"]          # kalabalık long + açgözlülük, kalabalık short + korkudan daha kötü
    assert ca.score_coin(None, None, None, None)["signal"] == "VERİ YOK"
    assert {p["name"] for p in hot["parts"]} == {"İndikatör 1s", "İndikatör 1g", "Türev", "Duygu"}


def test_source_catalog_is_honest():
    r = sd.list_sources()
    assert r["counts"]["global_sources"] >= 15 and r["counts"]["country_portals"] >= 50
    assert all(x["free_status"] == "portal_listed_api_not_yet_verified" for x in r["country_portals"])
    assert any(x["id"] == "binance-futures" for x in r["global_sources"])
    assert sd.list_sources(category="crypto_market")["global_sources"]


def test_api_endpoints_and_bot(client, auth):
    r = client.get("/ind", params={"market": "crypto", "symbol": "ETH/USDT", "tf": "1h"}, headers=auth)
    assert r.status_code == 200 and r.json()["ok"] and r.json()["simulated"] is True
    assert client.get("/ind", params={"market": "us_equities", "symbol": "AMD", "tf": "1d"}, headers=auth).json()["ok"]   # tüm piyasalar
    assert client.get("/sources/catalog", headers=auth).json()["counts"]["global_sources"] >= 15
    c = client.post("/crypto/config", json={"enabled": True, "budget": 5000, "min_conf": 55}, headers=auth).json()
    assert c["enabled"] and c["budget"] == 5000
    ca.derivs = lambda s: None                    # ağ yok
    ca.fear_greed = lambda: {"value": 20, "label": "Extreme Fear"}
    st = client.post("/crypto/scan", headers=auth).json()
    assert len(st["rows"]) == 11 and st["paper_only"] is True
    assert all(r["signal"] in ("AL", "SAT", "BEKLE", "VERİ YOK") for r in st["rows"])
    assert st["used_budget"] <= 5000


def test_country_parsers_and_profile(client, auth, monkeypatch):
    from app.services import countries as co
    payload = [{"page": 1}, [
        {"id": "TUR", "iso2Code": "TR", "name": "Turkiye", "region": {"id": "ECS", "value": "Europe & Central Asia"}, "incomeLevel": {"value": "Upper middle income"}, "capitalCity": "Ankara", "longitude": "32.36", "latitude": "39.7"},
        {"id": "WLD", "iso2Code": "1W", "name": "World", "region": {"id": "NA", "value": "Aggregates"}, "incomeLevel": {"value": "Aggregates"}},
        {"id": "SRB", "iso2Code": "RS", "name": "Serbia", "region": {"id": "ECS", "value": "Europe & Central Asia"}, "incomeLevel": {"value": "Upper middle income"}, "capitalCity": "Belgrade"},
    ]]
    rows = co.parse_countries(payload)
    assert [r["iso2"] for r in rows] == ["RS", "TR"]                      # toplulukları (World) eler
    assert co.parse_indicator([{}, [{"value": 3.5, "date": "2024"}]]) == {"value": 3.5, "date": "2024"}
    assert co.parse_indicator([{}, [{"value": None, "date": "2024"}]]) is None

    def fake(url, timeout=8.0):
        if "/indicator/" in url:
            return [{}, [{"value": 1.5, "date": "2023"}]]
        if "date.nager" in url:
            return [{"date": "2026-01-01", "localName": "Yılbaşı", "name": "New Year"}]
        return payload
    monkeypatch.setattr(co, "_get", fake)
    from app.services import crypto_ai
    crypto_ai._CACHE.clear()
    r = client.get("/countries", headers=auth).json()
    assert r["count"] == 2
    p = client.get("/countries/profile", params={"iso": "TR"}, headers=auth).json()
    assert p["country"]["name"] == "Turkiye" and len(p["indicators"]) == len(co.INDICATORS) and p["holidays"][0]["name"] == "Yılbaşı"
    assert client.get("/countries/profile", params={"iso": "ZZ"}, headers=auth).status_code == 404
    assert client.get("/countries/profile", params={"iso": "../x"}, headers=auth).status_code == 422


def test_extended_catalog_keys_and_countries():
    r = sd.list_sources()
    ids = {x["id"] for x in r["global_sources"]}
    assert r["counts"]["global_sources"] >= 90 and {"btcturk", "upbit", "bitflyer", "k-fred", "k-evds", "nbs-kurs"} <= ids
    keyed = [x for x in r["global_sources"] if x.get("key_required")]
    assert keyed and all(x["signup_url"].startswith("https://") and x["env_key"] for x in keyed)
    assert all(x["key_status"] in ("tanımlı", "eksik") for x in keyed)
    assert len({x["id"] for x in r["global_sources"]}) == len(r["global_sources"])
