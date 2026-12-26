import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.services import signal_verify as sv
from app.services.terminal import get_terminal


def test_vote_counts_direction():
    ind = {"ema20": 11, "ema50": 10, "rsi": 60, "macd_hist": 0.5, "cmf": 0.2, "vwap": 10}
    ok, n, _ = sv._vote(ind, 12, 1)
    assert (ok, n) == (5, 5)
    ok, n, _ = sv._vote(ind, 12, -1)
    assert ok == 0


def test_simulated_never_marked_verified():
    t = get_terminal()
    v = sv.verify(t, "crypto", "BTC/USDT", "AL")
    assert v["status"] == "SIM"
    assert any(c["id"] == "real" and c["ok"] is False for c in v["checks"])


def test_stale_tick_gives_na_not_fail():
    t = get_terminal()
    sv._CACHE.clear()
    v = sv.verify(t, "crypto", "ETH/USDT", "AL", tick=(1.0, 0.0, 0.0))
    c = next(x for x in v["checks"] if x["id"] == "cross")
    assert c["ok"] is None


def test_daily_brief_builds_offline_and_labels_simulation(monkeypatch):
    from app.services import daily_brief as db
    monkeypatch.setattr(db, "_get", lambda *a, **k: (_ for _ in ()).throw(OSError("offline")))
    d = db.build(get_terminal())
    assert [s["id"] for s in d["slides"]] == ["ozet", "takvim", "fed", "abd", "bist", "kripto", "risk"]
    assert d["simulated"] and any("SİMÜLASYON" in w for w in d["warnings"])
    assert any("Takvim alınamadı" in w for w in d["warnings"])


def test_daily_brief_calendar_parse_and_why(monkeypatch):
    from datetime import datetime, timezone
    from app.services import daily_brief as db
    now = datetime.now(timezone.utc)
    ev = [{"title": "FOMC Meeting Minutes", "country": "USD", "date": now.isoformat(), "impact": "High", "forecast": "", "previous": ""},
          {"title": "Low thing", "country": "USD", "date": now.isoformat(), "impact": "Low"}]
    monkeypatch.setattr(db, "_get", lambda *a, **k: ev)
    c = db.fetch_calendar(now)
    assert len(c["events"]) >= 1 and c["events"][0]["why"] and all(e["impact"] != "Low" for e in c["events"])
