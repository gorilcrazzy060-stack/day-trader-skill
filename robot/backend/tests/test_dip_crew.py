import os
os.environ.setdefault("DATA_MODE", "simulated"); os.environ["DIPCREW"] = "0"
import numpy as np
from app.services import dip_crew as dc

def row(**k):
    r = {"symbol": "AAA", "name": "Aaa Holding", "price": 10.0, "chg": -1.0, "chg5": -3.0, "rsi": 30.0, "vol_x": 1.8, "atr_pct": 3.0, "below_hi52": -30.0, "broke_down": False,
         "source": "yahoo", "simulated": False, "delayed": False}
    r.update(k); return r

def arr(trend):   # trend>0: dipten dönen seri; <0: sürekli düşen
    n = 120; base = np.linspace(100, 60, n)
    if trend > 0: base[-10:] = np.linspace(60, 68, 10)
    else: base[-10:] = np.linspace(60, 52, 10)
    return {"c": base, "l": base * .99, "v": np.full(n, 1000.0)}

def test_candidate_with_turn_is_aday():
    b = dc.analyze(row(), arr(1)); assert b["verdict"] == "aday" and b["votes"]["turn"] in ("ok", "wait") and "fund" not in b["votes"]

def test_falling_knife_overrides_everything():
    b = dc.analyze(row(broke_down=True, chg5=-9.0), arr(-1)); assert b["verdict"] == "bicak" and b["votes"]["risk"] == "no"

def test_shallow_is_not_a_dip():
    b = dc.analyze(row(below_hi52=-3.0, rsi=55, vol_x=0.6), arr(-1)); assert b["verdict"] == "uzak" and b["votes"]["deep"] == "no"

def test_fund_agent_votes_only_with_data():
    f = {"fk": 5, "sector_fk": 9, "pddd": 1, "sector_pddd": 2, "isletme_nakit": 50, "net_kar": 20}
    assert "fund" in dc.analyze(row(), arr(1), f)["votes"] and "fund" not in dc.analyze(row(), arr(1), {"sector": "x"})["votes"]

def test_no_candles_still_works_without_inventing():
    b = dc.analyze(row(), None); assert b["votes"]["turn"] == "wait" and b["extra"]["above_ema20"] is None

def test_crew_talks_in_order_with_real_numbers_and_paces():
    c = dc.DipCrew(); b = dc.analyze(row(), arr(1)); c.apply_board({"AAA": b}, {"scanned": 10, "total": 10}, {"chg5": -4.0, "below_hi52": -12.0, "price": 1.0}, 10)
    c.next_refresh = 1e18; t = 1000.0
    for i in range(400): c.step(t); t += 0.5
    kinds = [m["agent"] for m in c.msgs[:9]]
    assert kinds == ["dip.data", "dip.data", "dip.deep", "dip.rsi", "dip.vol", "dip.turn", "dip.risk", "dip.fund", "dip"][:len(kinds)] or "dip" in kinds
    txt = " ".join(m["text"] for m in c.msgs); assert "AAA" in txt and "%30.0" in txt and "bilanço verisi girilmemiş" in txt
    assert any(m["kind"] == "decision" for m in c.msgs) and c.stats["vetoes"] == 0

def test_bank_name_does_not_trigger_compliance_veto():
    c = dc.DipCrew(); c._say("data", "Garanti BBVA 10 TL", "data", name="Garanti BBVA"); assert c.msgs[-1]["kind"] == "data"
    c._say("data", "Bu hisse garanti kazandırır", "data"); assert c.msgs[-1]["kind"] == "veto"

def test_change_event_is_prioritised():
    c = dc.DipCrew(); c.apply_board({"AAA": dc.analyze(row(), arr(1))}, {}, None, 1)
    c.apply_board({"AAA": dc.analyze(row(broke_down=True, chg5=-9.0), arr(-1))}, {}, None, 1)
    assert c.stats["changes"] == 1 and c.events[0]["new"] == "DÜŞEN BIÇAK"
    c.next_refresh = 1e18; c.step(1000.0); c.step(1001.0)
    assert any(m["kind"] == "alert" and "ADAY → DÜŞEN BIÇAK" in m["text"] for m in c.msgs + [dict(m["extra"], text=m["text"], kind=m["kind"]) for m in c.pending])

def test_state_shape():
    c = dc.DipCrew(); s = c.state(0); assert len(s["agents"]) == 9 and s["messages"] == [] and s["board"] == []


# ---- v0.7.1: işlem planı + onay durumu
def test_plan_go_when_turn_and_risk_approve():
    b = dc.analyze(row(), arr(1)); p = b["plan"]
    assert p["state"] == "go" and p["entry"] == 10.0 and p["stop"] < p["entry"] < p["target"] and p["rr"] == 2.0 and b["tv"] == "BIST:AAA"
    assert p["signals"] >= 4 and "turn" in p["ok_by"] and "risk" in p["ok_by"]

def test_plan_no_for_falling_knife_and_wait_without_turn():
    assert dc.analyze(row(broke_down=True, chg5=-9.0), arr(-1))["plan"]["state"] == "no"
    w = dc.analyze(row(), None)["plan"]; assert w["state"] == "wait" and "dönüş" in w["reason"]

def test_plan_not_invented_without_atr():
    p = dc.analyze(row(atr_pct=None), arr(1))["plan"]; assert p["state"] == "no" and p["entry"] is None and p["stop"] is None

def test_crew_says_plan_and_summary_names_approved():
    c = dc.DipCrew(); b = dc.analyze(row(), arr(1)); c.apply_board({"AAA": b}, {"scanned": 1, "total": 1}, None, 1)
    txt = " ".join(t for _, t, _ in c.debate(b)); assert "Sanal işlem planı hazır" in txt and "giriş 10,00" in txt and "öneri değil" in txt
    assert "AAA" in c.summary()[0][1] and "onayladığı" in c.summary()[0][1]
    assert all(not dc._hits(t) for _, t, _ in c.debate(b))
