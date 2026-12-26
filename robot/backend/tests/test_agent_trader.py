import os
os.environ.setdefault("STUDIO_AUTO", "0")
import os
os.environ.setdefault("DATA_MODE", "simulated")
import time
from app.services import agent_trader as at


def _r(side="LONG", px=100.0, risk=0.01, stop=98.0, tgt=104.0, go=True):
    ag = [{"id": "kelly", "metrics": {"risk_pct": risk}}, {"id": "closer", "metrics": {"stop": stop, "target": tgt}}]
    return {"market": "crypto", "symbol": "BTC/USDT", "name": "Bitcoin", "go": go, "side": side, "price": px, "agents": ag, "simulated": False}


def test_open_sizing_and_risk_limits():
    t = at.AgentTrader()
    p = t.try_open(_r())
    assert p and abs(p["risk_amt"] - 100.0) < 1e-6          # %1 × 10.000
    assert p["qty"] * abs(p["entry"] - p["stop"]) <= 100.0 * 1.01 + 1e-6 or p["qty"] * p["entry"] <= 2500 + 1e-6
    assert p["qty"] * p["entry"] <= 10000 * at.MAX_NOTIONAL + 1e-6
    assert t.try_open(_r()) is None                           # aynı sembol ikinci kez açılmaz
    assert t.try_open(_r(go=False)) is None


def test_stop_target_and_pnl_math():
    t = at.AgentTrader()
    p = t.try_open(_r())
    t.manage({"crypto:BTC/USDT": 97.0})                        # stop
    assert not t.open and len(t.closed) == 1
    tr = t.closed[0]
    assert tr["reason"] == "Stop çalıştı" and tr["pnl"] < 0 and tr["r"] < 0
    assert abs(t.realized - tr["pnl"]) < 1e-9
    assert t.equity() == at.START_EQUITY + t.realized
    t2 = at.AgentTrader()
    t2.try_open(_r(side="SHORT", stop=102.0, tgt=96.0))
    t2.manage({"crypto:BTC/USDT": 95.0})
    assert t2.closed[0]["reason"] == "Hedefe ulaştı" and t2.closed[0]["pnl"] > 0


def test_cooldown_time_stop_and_total_risk_cap():
    t = at.AgentTrader()
    t.try_open(_r())
    t.manage({"crypto:BTC/USDT": 100.5}, now=time.time() + 40 * 3600)   # zaman stopu
    assert t.closed[-1]["reason"] == "Zaman stopu"
    assert t.try_open(_r()) is None and any(e["kind"] == "skip" for e in t.events)   # bekleme süresi
    t3 = at.AgentTrader()
    for i in range(10):
        r = _r(risk=0.02); r["symbol"] = f"S{i}"
        t3.try_open(r)
    assert len(t3.open) <= at.MAX_OPEN and t3.open_risk() <= t3.equity() * at.MAX_TOTAL_RISK + 1e-6


def test_scan_one_posts_events_and_account_shape():
    t = at.AgentTrader()
    t.scan_one("crypto", "BTC/USDT", "Bitcoin")
    assert t.events and t.events[-1]["kind"] in ("scan", "signal", "open", "error")   # sinyal güçlüyse aynı turda işlem de açılır
    a = t.account()
    assert {"equity", "open", "closed", "stats", "events", "scan", "note"} <= set(a)
    assert a["stats"]["reliable"] is False
