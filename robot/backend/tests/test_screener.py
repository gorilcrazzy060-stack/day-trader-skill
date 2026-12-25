import os, time
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import screener


def test_screener_scans_all_and_filters():
    r = screener.query(force=True)
    t0 = time.time()
    while r["scanning"] and time.time() - t0 < 90:
        time.sleep(0.5)
        r = screener.query()
    assert r["total"] >= 300 and r["scanned"] + r["failed_n"] == r["total"] and r["scanned"] > 250
    for k in screener.PRESETS:
        out = screener.query(k)
        assert all(k in x["tags"] for x in out["rows"]) or k == "volatile"
    v = screener.query("volatile")["rows"]
    assert v[0]["atr_pct"] >= v[-1]["atr_pct"]
