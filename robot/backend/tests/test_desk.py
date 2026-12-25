import os, time
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import desk, screener


def test_sectors_and_funding_offline(monkeypatch):
    screener.ensure(force=True)
    t0 = time.time()
    while screener._ST["scanning"] and time.time() - t0 < 90:
        time.sleep(0.5)
    r = desk.sectors()
    assert r["sectors"] and r["movers"] and all(abs(s["avg_chg"]) < 50 for s in r["sectors"])
    def boom(*a, **k): raise OSError("offline")
    monkeypatch.setattr(desk.urllib.request, "urlopen", boom); desk._F.update(ts=0, data=None)
    f = desk.funding(["BTC/USDT"])
    assert f["ok"] is False and f["rows"] == []
