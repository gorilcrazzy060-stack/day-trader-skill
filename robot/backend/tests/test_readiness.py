import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import readiness
from app.services.terminal import get_terminal


def test_never_ready_on_simulated_or_thin_record():
    r = readiness.build(get_terminal())
    assert r["verdict"] in ("HAZIR DEĞİL", "VERİ YETERSİZ") and r["kind"] != "ok"
    d = {c["id"]: c for c in r["checks"]}
    assert d["data"]["status"] == "fail" and d["n"]["status"] == "fail"
    assert len(r["plan"]) >= 4 and "gerçek emir göndermez" in r["note"]
