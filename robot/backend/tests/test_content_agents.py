import time
from app.services import content_agents as ca


def _acc(closed):
    return {"closed": closed, "events": [], "open": [], "scan": {"n": 100, "cycles": 3}, "equity": 10000, "stats": {"reliable": False, "n": len(closed)}}


def test_day_script_uses_real_numbers_and_disclosure():
    now = time.time()
    cl = [{"symbol": "BTC", "pnl": 50.0, "closed": now - 100}, {"symbol": "ETH", "pnl": -20.0, "closed": now - 200}, {"symbol": "OLD", "pnl": 999.0, "closed": now - 90000}]
    r = ca.day_script(_acc(cl), now)
    assert r["day"]["n"] == 2 and r["day"]["pnl"] == 30.0
    assert "999" not in " ".join(s["say"] for s in r["scenes"])
    assert r["compliance"]["ok"] and "yatırım tavsiyesi değil" in r["scenes"][-1]["say"].lower().replace("dir", "")  or "tavsiyesi" in r["scenes"][-1]["say"]
    assert ca.DISCLOSURE in r["captions"]["tiktok"]["description"] and len(r["captions"]["youtube"]["title"]) <= 100


def test_no_trade_day_and_series_and_banned_phrases():
    r = ca.day_script(_acc([]))
    assert "hiç işlem açmadı" in r["scenes"][0]["say"] and r["day"]["n"] == 0
    s = ca.series_script(99)
    assert s["episode"] == len(ca.EPISODES) - 1 and s["total_sec"] > 0
    assert ca._check("kesin kazanç garanti") and not ca._check("sanal hesapta ölçüm")
    assert all(ca.series_script(i)["compliance"]["ok"] for i in range(len(ca.EPISODES)))
