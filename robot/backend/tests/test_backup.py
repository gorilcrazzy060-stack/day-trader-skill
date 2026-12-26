import copy
import json

import pytest

from app.execution import paper_trading as pt
from app.services import backup, robots
from app.storage.docstore import MemoryDocStore, SqlDocStore, SqliteDocStore


def _sql(tmp_path):
    sa = pytest.importorskip("sqlalchemy")
    return SqlDocStore(sa.create_engine(f"sqlite:///{tmp_path}/a.db", connect_args={"check_same_thread": False}))


@pytest.fixture(params=["mem", "lite", "sql"])
def mk(request, tmp_path):
    n = iter(range(9))

    def make():
        d = tmp_path / str(next(n)); d.mkdir()
        return {"mem": MemoryDocStore, "lite": lambda: SqliteDocStore(str(d / "x.db")), "sql": lambda: _sql(d)}[request.param]()
    return make


def fill(st):
    c = {"half_spread_bps": 1, "slippage_bps": 1, "commission_bps": 10}
    for i, sym in enumerate(("BTC/USDT", "ETH/USDT", "LTC/USDT")):
        pt.open_position(st, _dec(sym, i, c))
    pt.close_position(st, 1, 108.0, "test")
    robots.set_cfg(st, "crypto", {"budget": 1000.0, "enabled": True})
    st.put("user", "ali", {"username": "Ali", "pw": "GIZLI-OZET", "created_ts": 1})
    st.put("meta", "jwt_secret", {"v": "GIZLI-ANAHTAR"})
    st.put("decision", "7", {"x": 1})


def _dec(sym, i, c):
    return {"market": "crypto", "symbol": sym, "id": i, "data": {"source": "t"}, "plan": {"side": "long", "entry": 100.0, "stop": 95.0, "target": 110.0, "costs": c}, "sizing": {"qty": 1.0}}


def test_round_trip_to_new_database(mk):
    a, b = mk(), mk()
    fill(a)
    raw = json.dumps(backup.export(a))
    assert "GIZLI" not in raw and '"user"' not in raw
    b.put("user", "veli", {"username": "Veli", "pw": "x", "created_ts": 2}); pt.get_account(b)
    out = backup.restore(b, json.loads(raw))
    assert out["summary"]["positions"] == 3 and out["summary"]["open"] == 2
    for k in ("position", "paper", "robot"):
        assert a.items(k) == b.items(k)
    assert robots.get_cfg(b, "crypto")["budget"] == 1000.0
    assert b.get("user", "veli") and not b.get("user", "ali")                   # hesap girişi yedeğe karışmaz
    assert b.next_id("position") == 4                                          # yeni işlem eskinin üstüne yazmaz
    b.put("position", "4", {"id": 4, "status": "open"}); assert b.list("position", 1)[0]["id"] == 4


def test_replaces_and_never_lowers_counter(mk):
    a = mk(); fill(a); old = backup.export(a)
    for _ in range(5):
        a.next_id("position")
    a.put("position", "8", {"id": 8, "status": "open"})
    backup.restore(a, old)
    assert len(a.items("position")) == 3 and a.next_id("position") == 9 and a.get("decision", "7")


@pytest.mark.parametrize("hurt", [lambda b: b.update(format="x"), lambda b: b.update(version=9), lambda b: b.update(rows=[]), lambda b: b["rows"][0][2].update(initial=9e9),
                                  lambda b: b["rows"].append(["user", "x", {}]), lambda b: b["rows"].append(b["rows"][0]), lambda b: b["rows"].pop(0)])
def test_bad_file_changes_nothing(mk, hurt):
    a = mk(); fill(a); good = backup.export(a); bad = copy.deepcopy(good); hurt(bad)
    with pytest.raises(ValueError):
        backup.restore(a, bad)
    assert backup.export(a)["rows"] == good["rows"]


def test_half_written_restore_rolls_back(mk):
    a = mk(); fill(a); before = backup.export(a)["rows"]
    with pytest.raises(Exception):
        a.replace(["position", "paper"], [["paper", "account", {}], ["position", "1", {"x": object()}]], {})
    assert backup.export(a)["rows"] == before


def test_items_limit_keeps_newest(mk):
    a = mk()
    for i in range(5):
        a.put("alert", str(i), {"i": i})
    assert [k for k, _ in a.items("alert", 2)] == ["3", "4"]


def test_phone_rewrites_numbers(mk):
    """JavaScript 100.0 sayısını 100 diye geri yazar; imza yine tutmalı."""
    a, b = mk(), mk(); fill(a)
    js = json.loads(json.dumps(backup.export(a)), parse_float=lambda x: int(float(x)) if float(x).is_integer() else float(x))
    assert isinstance(dict((r[1], r[2]) for r in js["rows"] if r[0] == "position")["2"]["stop"], int)
    assert backup.restore(b, js)["ok"]


def test_api_needs_login_and_confirm(tmp_path, monkeypatch):
    from starlette.testclient import TestClient

    from app.api import terminal_api
    from app.services.terminal import Terminal, set_terminal
    from app.storage.sources import BaseSources
    st = MemoryDocStore(); set_terminal(Terminal(st, BaseSources(st)))
    try:
        c = TestClient(terminal_api.build_app())
        assert c.get("/backup").status_code == 401 and c.post("/backup/restore", json={}).status_code == 401
        h = {"Authorization": "Bearer " + c.post("/auth/register", json={"username": "deneme", "password": "Deneme12345x"}).json()["token"]}
        b = c.get("/backup", headers=h).json()
        assert "pbkdf2" not in json.dumps(b) and c.post("/backup/restore", json={"backup": b}, headers=h).status_code == 422
        assert c.post("/backup/restore", json={"confirm": "GERI-YUKLE", "backup": b, "dolgu": "x" * 200_000}, headers=h).status_code == 200
        assert c.post("/paper/reset", json={"dolgu": "x" * 200_000}, headers=h).status_code == 413
        assert c.get("/backup/info", headers=h).json()["db_days_left"] == 30
    finally:
        set_terminal(None)
