import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import agent_playbook as pb


def _r(side="LONG", go=False, agree=2, osc=30.0, rsi=60.0, n=50, win=0.5, exp_r=0.2, risk=0.01, sim=False, votes=None):
    """Sentetik Ajan Masası çıktısı (veri akışına bağlı olmadan)."""
    v = votes or {}
    ua, da = (80.0, 50.0) if side == "LONG" else (50.0, 80.0) if side == "SHORT" else (50.0, 50.0)
    ag = [
        {"id": "taker", "name": "TAKER", "vote": side if go else "PASS", "metrics": {"agree": agree, "of": 5}},
        {"id": "spotter", "name": "SPOTTER", "vote": v.get("spotter", side), "metrics": {"aroon_up": ua, "aroon_down": da, "osc": osc, "fresh_highs": 3, "fresh_lows": 0, "rsi": rsi}},
        {"id": "prior", "name": "PRIOR", "vote": v.get("prior", side), "metrics": {"n": n, "win": win, "exp_r": exp_r}},
        {"id": "edge", "name": "EDGE", "vote": v.get("edge", side), "metrics": {"exp_r": exp_r, "breakeven_win": 0.333}},
        {"id": "kelly", "name": "KELLY", "vote": v.get("kelly", side), "metrics": {"kelly": 0.1, "risk_pct": risk, "risk_amount": 10000 * risk, "qty": 1.5}},
        {"id": "closer", "name": "CLOSER", "vote": side, "metrics": {"stop": 95.0, "target": 110.0, "atr": 3.0, "max_bars": 20}},
    ]
    return {"price": 100.0, "side": side, "go": go, "agents": ag, "state": "güçlü yükseliş", "simulated": sim, "warnings": [], "market": "crypto", "symbol": "TEST", "tf": "1h"}


def _ids(p):
    return [o["id"] for o in p["options"]]


def test_go_gives_apply_steps_with_stop_target_size():
    p = pb.build(_r(go=True, agree=5, osc=70, risk=0.012))
    assert p["recommended"] == "uygula"
    o = next(o for o in p["options"] if o["id"] == "uygula")
    assert o["available"] and o["risk_pct"] == 0.012
    txt = " ".join(o["steps"])
    assert "Stop" in txt and "Hedef" in txt and "Zaman stopu" in txt and "Erken çıkış" in txt and "Boyut" in txt
    assert "bekle" not in _ids(p)          # 5/5 iken bekleme seçeneği çıkmaz


def test_not_go_blocks_apply_and_names_short_term_condition():
    p = pb.build(_r(go=False, agree=3, osc=30, votes={"spotter": "PASS"}))
    assert p["recommended"] == "bekle"
    assert not next(o for o in p["options"] if o["id"] == "uygula")["available"]
    b = next(o for o in p["options"] if o["id"] == "bekle")
    assert any("50" in s for s in b["steps"])          # |osilatör| 50 eşiği koşulu


def test_overbought_long_waits_for_rsi_to_cool():
    p = pb.build(_r(go=False, agree=4, osc=70, rsi=80, votes={"spotter": "PASS"}))
    assert any(b["agent"] == "SPOTTER" and "RSI" in b["until"] for b in p["blockers"])


def test_only_structural_blockers_recommend_watch_not_wait():
    p = pb.build(_r(go=False, agree=2, osc=70, n=10, exp_r=-0.3, win=0.3, votes={"prior": "PASS", "edge": "PASS", "kelly": "PASS"}, risk=0.0))
    assert p["recommended"] == "izle"
    assert all(b["kind"] == "yapisal" for b in p["blockers"])
    bek = next(o for o in p["options"] if o["id"] == "bekle")
    assert "düşük olasılık" in bek["title"]


def test_flat_has_watch_and_no_wait():
    p = pb.build(_r(side="FLAT", go=False, agree=0, osc=0, votes={"spotter": "PASS", "prior": "PASS", "edge": "PASS", "kelly": "PASS"}, risk=0.0))
    assert p["recommended"] == "izle" and "bekle" not in _ids(p)
    assert p["blockers"][0]["agent"] == "SPOTTER"


def test_simulated_go_is_labelled_rehearsal():
    p = pb.build(_r(go=True, agree=5, osc=70, sim=True))
    assert p["options"][0]["steps"][0].startswith("Veri SİMÜLASYON")


def test_army_on_simulated_data_is_consistent():
    a = pb.army()
    s = a["summary"]
    assert len(a["rows"]) == 6 and s["go"] + s["wait"] + s["watch"] + s["flat"] + s["failed"] == 6
    risk = 0.0
    for r in a["rows"]:
        if not r["ok"]:
            continue
        assert r["recommended"] in ("uygula", "bekle", "izle")
        assert (r["recommended"] == "uygula") == r["go"]
        assert r["playbook"]["agree"] == r["agree"]
        risk += r["risk_pct"]
    assert abs(risk - s["total_risk_pct"]) < 1e-3
    assert a["steps"] and "yatırım tavsiyesi değildir" in a["note"].lower()
