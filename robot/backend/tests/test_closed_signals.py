import os
os.environ.setdefault("DATA_MODE", "simulated")
import json

from starlette.testclient import TestClient

from app.api import terminal_api
from app.services import closed_signals as C
from app.storage.docstore import MemoryDocStore

NOW = 1_800_000_000.0


def pos(i, **k):
    return {"id": i, "market": "crypto", "symbol": f"S{i}", "name": f"Ad{i}", "side": "long", "qty": 7.0, "entry": 100.0, "stop": 95.0, "target": 110.0, "exit": 110.0, "opened_ts": NOW - 9000,
            "closed_ts": NOW - 100, "status": "closed", "pnl": 63.0, "data_source": "binance", "robot": {"note": "gizli"}, "approved_by": "kullanici", **k}


def mum(i, **k):
    return {"id": i, "market": "forex", "symbol": f"M{i}", "name": f"M{i}", "side": -1, "qty": 2.0, "entry": 50.0, "stop": 52.0, "target": 46.0, "exit": 52.0, "opened": NOW - 5000, "ended": NOW - 50,
            "status": "closed", "pnl": -4.1, "sim": False, "balance": 9999, **k}


def ajan(i, **k):
    return {"id": f"a{i}", "market": "bist", "symbol": f"A{i}", "name": f"A{i}", "side": 1, "qty": 1.0, "entry": 10.0, "stop": 9.0, "target": 12.0, "exit": 12.0, "opened": NOW - 5000, "closed": NOW - 10, "pnl": 1.9, "sim": False, "risk_amt": 5, **k}


def view(ps=(), ms=(), ags=()):
    st = MemoryDocStore()
    for p in ps:
        st.put("position", str(p["id"]), p)
    for m in ms:
        st.put("mum", str(m["id"]), m)
    return C.view(st, list(ags), NOW)


def test_wins_and_losses_from_all_robots():
    v = view([pos(1)], [mum(1)], [ajan(1)])
    assert [(r["symbol"], r["side"], r["result_pct"], r["win"]) for r in v["rows"]] == [("A1", "AL", 19.0, True), ("M1", "SAT", -4.1, False), ("S1", "AL", 9.0, True)]
    assert (v["total"], v["wins"], v["losses"]) == (3, 2, 1)


def test_only_settled_real_robot_trades():
    v = view([pos(1, status="open"), pos(2, robot=None), pos(3, robot=None, auto=False, source="co:x"), pos(4, data_source="simulated"), pos(5, closed_ts=NOW - 90000), pos(6, robot=None, auto=True)],
             [mum(1, status="open"), mum(2, status="wait"), mum(3, sim=True), mum(4, status="cancel")], [ajan(1, sim=True), ajan(2, closed=NOW - 90000)])
    assert [r["symbol"] for r in v["rows"]] == ["S6"]


def test_no_money_or_account_details():
    v = view([pos(1)], [mum(1)], [ajan(1)])
    assert all(set(r) == {"market", "symbol", "name", "side", "entry", "target", "stop", "exit", "result_pct", "win", "opened_ts", "closed_ts"} for r in v["rows"])
    assert not any(w in json.dumps(v) for w in ("qty", "pnl", "balance", "risk", "approved", "gizli", "kullanici"))


def test_page_needs_no_login_but_others_do(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "t.db"))
    c = TestClient(terminal_api.build_app())
    r = c.get("/public/closed-signals")
    assert r.status_code == 200 and r.json()["note"] == C.NOTE
    assert c.get("/trades").status_code == 401 and c.get("/signals").status_code == 401
