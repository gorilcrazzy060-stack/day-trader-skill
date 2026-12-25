import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import global_signals as g
from app.services.terminal import get_terminal


def test_rules_risk_off_and_calm():
    snap = {"risk": -0.6, "factors": {"vix": {"z20": 2.0}, "dxy": {"z20": 1.5}}}
    ids = {s["id"] for s in g.rules(snap)}
    assert {"riskoff", "dxy"} <= ids
    assert g.rules({"risk": 0, "factors": {}})[0]["side"] == "İZLE"


def test_build_shape():
    r = g.build(get_terminal())
    assert r["markets"] and r["signals"] and "missing" in r
    assert g.tilt("Stocks plunge on recession fears") < 0
