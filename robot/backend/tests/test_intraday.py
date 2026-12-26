import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.markets.registry import MARKETS
from app.services import intraday


def test_intraday_all_markets():
    for mid, md in MARKETS.items():
        r = intraday.timing(mid, md.instruments[0].symbol)
        assert r["verdict"] in ("UYGUN", "BEKLE", "KAPALI") and r["opening_range"]["high"] >= r["opening_range"]["low"]
        assert r["vwap"]["lower"] <= r["vwap"]["value"] <= r["vwap"]["upper"] and len(r["bars"]["c"]) == len(r["bars"]["vwap"])
