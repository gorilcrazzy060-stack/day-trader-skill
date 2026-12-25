"""Çalışma Masası: 12 ajanlık tek iş akışı + onaylı SANAL emir. Ağ yok (simüle veri)."""
import os
import pathlib
import time
from datetime import datetime, timezone

import pytest

os.environ.setdefault("DATA_MODE", "simulated")
os.environ.setdefault("DOCSTORE", "memory")

from app.execution import paper_trading  # noqa: E402
from app.risk import kill_switch  # noqa: E402
from app.services import daytrader as dt  # noqa: E402
from app.services import workdesk as wd  # noqa: E402

_UP = pathlib.Path(__file__).resolve().parents
ROOT = _UP[min(3, len(_UP) - 1)]
SYM = "BTC/USDT"


@pytest.fixture()
def term():
    from app.services.terminal import Terminal
    from app.storage.docstore import MemoryDocStore
    return Terminal(MemoryDocStore())


@pytest.fixture()
def live(monkeypatch):
    """Açık seans + aralığın üstünde taze kapanış. live["mult"] mum kapanışlarını, live["ref"] fiyatı belirler."""
    real, box = dt.sessions, {"mult": [1.0, 1.01, 1.005, 1.03]}

    def fake(market, symbol, n=700):
        f, days = real(market, symbol, n)
        today = datetime.now(timezone.utc).date()
        c0 = box.setdefault("ref", list(days.values())[-1][-1]["c"])
        t0 = int(datetime(today.year, today.month, today.day, tzinfo=timezone.utc).timestamp())
        days = {d: b for d, b in days.items() if d != today}
        days[today] = [{"t": t0 + 900 * i, "o": c0 * k, "h": c0 * k * 1.002, "l": c0 * k * 0.998, "c": c0 * k, "v": 1.0} for i, k in enumerate(box["mult"])]
        return f, days

    monkeypatch.setattr(dt, "sessions", fake)
    monkeypatch.setattr(wd, "_session", lambda m, s: {"open": True, "today": datetime.now(timezone.utc).date(), "tz": "UTC", "flat_by": "23:55", "mins_left": 300})
    return box


@pytest.mark.parametrize("copy,orig", [("trader_facts.py", "trader-analyst/facts.py"), ("trader_ptr.py", "trader-pelosi/ptr.py")])
def test_skill_copies_match_originals(copy, orig):
    src = ROOT / orig
    if not src.exists():
        pytest.skip("robot/ depodan ayrı kullanılıyor")
    assert (pathlib.Path(wd.__file__).parents[1] / "skills" / copy).read_bytes() == src.read_bytes()


@pytest.mark.parametrize("market", ["crypto", "us_equities", "bist", "forex"])
def test_run_every_station_reports(term, market):
    r = wd.run(term, "u", market, replays=1000)
    assert [s["id"] for s in r["stations"]] == [a[0] for a in wd.AGENTS]
    assert all(s["headline"] and s["status"] in ("ok", "warn", "block", "wait", "off") for s in r["stations"])
    assert r["sim"] is True and "SİMÜLASYON" in r["disclaimer"]
    assert r["can_approve"] == ("run_id" in r) and r["verdict"]["code"] in ("HAZIR", "DİKKAT", "BEKLE", "TEKRAR", "ENGEL")
    by = {s["id"]: s for s in r["stations"]}
    assert by["analyst"]["status"] == by["congress"]["status"] == "off"        # simülasyonda dış kaynak uydurulmaz


@pytest.mark.parametrize("mult,phase", [([1.0], "forming"), ([1, 1.01, 1.005], "waiting"), ([1, 1.01, 0.97], "below"), ([1, 1.01, 1.03], "enter"),
                                        ([1, 1.01, 1.03, 1.05], "late"), ([1, 1.01, 1.03, 1.0], "done_stop"), ([1, 1.01, 1.03, 1.10], "done_target")])
def test_phases(live, mult, phase):
    live["mult"] = mult
    assert wd._setup("crypto", SYM, 2, "or_mid", 2.0)["phase"] == phase


def test_approve_opens_one_paper_position(term, live):
    r = wd.run(term, "u", "crypto", SYM, replays=1000)
    assert r["phase"] == "enter" and r["can_approve"], r["verdict"]
    assert r["ticket"]["max_loss"] <= 50 and r["size"]["cost"] <= 2500.01
    with pytest.raises(LookupError):
        wd.approve(term, "baskasi", r["run_id"])
    out = wd.approve(term, "u", r["run_id"])
    assert out["opened"]["symbol"] == SYM and len(out["alarms"]) == 2
    assert len(paper_trading.positions(term.store, "open")) == 1
    with pytest.raises(ValueError, match="kullanıldı"):
        wd.approve(term, "u", r["run_id"])
    assert wd._today_usage(term.store, "crypto")[1] == 1
    r2 = wd.run(term, "u", "crypto", SYM, replays=1000)
    if r2["can_approve"]:
        with pytest.raises(ValueError, match="açık sanal pozisyon"):
            wd.approve(term, "u", r2["run_id"])


def test_approve_rechecks_now(term, live, monkeypatch):
    ids = [wd.run(term, "u", "crypto", SYM, replays=1000)["run_id"] for _ in range(3)]
    live["mult"] = [1.0, 1.01, 1.005, 1.03, 1.045]                              # fiyat 0,5R'den fazla kaçtı
    with pytest.raises(ValueError, match="geçerli değil"):
        wd.approve(term, "u", ids[0])
    live["mult"] = [1.0, 1.01, 1.005, 1.03]
    kill_switch.trip(term.store, "test")
    with pytest.raises(ValueError, match="Kill switch"):
        wd.approve(term, "u", ids[1])
    assert wd.run(term, "u", "crypto", SYM, replays=1000)["verdict"]["code"] == "ENGEL"
    monkeypatch.setattr(wd.time, "time", lambda t=time.time() + wd.RUN_TTL + 5: t)
    with pytest.raises(ValueError, match="15 dakikadan"):
        wd.approve(term, "u", ids[2])
    assert not paper_trading.positions(term.store, "open")


@pytest.mark.parametrize("price", [0.00001234, 0.0721, 1.0843, 38.5, 64000.0])
def test_small_prices_keep_their_levels(price):
    p = dt.plan(price, "or_mid", 0.0, 2.0, price * 0.99, price * 0.97, dt.dp_for(price, False))
    assert p["stop"] == pytest.approx(price * 0.98, rel=2e-3) and p["target"] == pytest.approx(price * 1.04, rel=2e-3)
    assert p["stop"] < p["entry"] < p["target"]
