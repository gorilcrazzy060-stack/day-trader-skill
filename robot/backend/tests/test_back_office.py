"""Arka Ofis: dört yardımcı ekip masaya gerçek hesap verir. Ağ yok (simüle veri)."""
import os
import time

import pytest

os.environ.setdefault("DATA_MODE", "simulated")
os.environ.setdefault("DOCSTORE", "memory")

from app.services import back_office as bo  # noqa: E402
from app.services import econ_video  # noqa: E402
from app.services import workdesk as wd  # noqa: E402


@pytest.fixture()
def term():
    from app.services.terminal import Terminal
    from app.storage.docstore import MemoryDocStore
    return Terminal(MemoryDocStore())


def test_run_carries_back_office(term):
    r = wd.run(term, "u", "crypto", "BTC/USDT", replays=1000)
    b = {x["id"]: x for x in r["back"]}
    assert list(b) == [t[0] for t in bo.TEAMS] == [t["id"] for t in wd.roster()["back"]]
    t = b["b-ind"]["tally"]
    assert t["total"] == 41 == t["buy"] + t["sell"] + t["hold"]
    assert 0 <= b["b-ordu"]["on"] <= b["b-ordu"]["total"] and b["b-ordu"]["total"] >= 16
    assert b["b-ara"]["status"] == "off"                       # simülasyonda dışarı bağlanılmaz
    assert "SİMÜLASYON" in b["b-yayin"]["share"] and "danışmanlığı değildir" in b["b-yayin"]["share"]
    council = next(s for s in r["stations"] if s["id"] == "council")
    assert any(x.startswith("İndikatör Ekibi") for x in council["lines"])


def test_no_candles_is_said_not_invented(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("kaynak yok")
    monkeypatch.setattr(bo.feed, "get_frame", boom)
    r = bo.look("crypto", "BTC/USDT", None)
    assert r["b-ind"]["status"] == r["b-ordu"]["status"] == "off" and "kaynak yok" in r["b-ind"]["lines"][0]


@pytest.mark.parametrize("mins,status", [(30, "warn"), (600, "ok"), (3000, "ok"), (-20, "ok")])
def test_calendar(monkeypatch, mins, status):
    now = time.time()
    ev = {"ts": now + mins * 60, "impact": "High", "title": "TÜFE", "ctry": "ABD", "actual": ""}
    monkeypatch.setattr(econ_video, "events", lambda force=False: {"events": [ev], "error": None, "demo": False})
    r = bo.calendar(now)
    assert r["status"] == status and ("TÜFE" in str(r)) == (0 <= mins <= 1440)


def test_calendar_down(monkeypatch):
    monkeypatch.setattr(econ_video, "events", lambda force=False: {"events": [], "error": "ağ yok", "demo": False})
    assert bo.calendar()["status"] == "off"
