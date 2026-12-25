"""Day Trader modülü: saf fonksiyonlar (ağ yok) + simüle veriyle uçtan uca."""
import os

import pytest

os.environ.setdefault("DATA_MODE", "simulated")

from app.services import daytrader as d  # noqa: E402


def _bars(closes, hl=0.5):
    return [{"t": 1_700_000_000 + 900 * i, "o": c, "h": c + hl, "l": c - hl, "c": c, "v": 1.0} for i, c in enumerate(closes)]


def test_orb_states():
    assert d.orb_state(_bars([100]), 2)["state"] == "forming"
    assert d.orb_state(_bars([100, 101]), 2)["state"] == "waiting"
    t = d.orb_state(_bars([100, 101, 100.8, 102.5]), 2)      # aralık üstü = 101.5
    assert t["state"] == "triggered" and t["entry"] == 102.5 and t["bar_index"] == 3
    assert d.orb_state(_bars([100, 101, 99, 98]), 2)["state"] == "below"


def test_plan_math_and_errors():
    with pytest.raises(d.DTError):
        d.plan(100, "or_mid", 0, 1.0, 101, 99)
    p = d.plan(102.5, "or_mid", 0, 2.0, 101.5, 99.5)
    assert p["stop"] == 100.5 and p["risk"] == 2.0 and p["target"] == 106.5 and p["reward_risk"] == 2.0
    with pytest.raises(d.DTError):
        d.plan(100, "pct", 0.01, 1)                          # çok yakın stop
    with pytest.raises(d.DTError):
        d.plan(0, "pct", 1, 1)


def test_size_and_risk_gates():
    p = d.plan(100, "pct", 2, 1)                             # risk 2
    s = d.size(5000, 50, p)
    assert s["qty"] == 25 and s["loss_at_stop"] == 50 and s["bound_by"] == "risk"
    assert d.size(1000, 50, p)["qty"] == 10 and d.size(1000, 50, p)["bound_by"] == "nakit"
    assert d.risk_check(p, s, 5000)["verdict"] == "GEÇTİ"
    assert d.risk_check(p, s, 5000, today_loss=120)["verdict"] == "ENGEL"            # günlük sınır
    assert d.risk_check(p, s, 5000, trades_today=3)["verdict"] == "ENGEL"
    assert d.risk_check(p, d.size(3000, 50, p), 3000)["verdict"] == "ENGEL"           # pozisyon %83 > %50
    f = d.size(5000, 50, d.plan(90000, "pct", 1.5, 1), fractional=True)
    assert 0 < f["qty"] < 1


def test_time_machine_deterministic_and_bounds():
    r1 = d.full_run("crypto", "BTC/USDT", replays=2000)
    r2 = d.full_run("crypto", "BTC/USDT", replays=2000)
    assert r1["state"]["state"] == "triggered" and r1["sim"] is True
    mc = r1["time_machine"]["mc"]
    assert abs(mc["p_target"] + mc["p_stop"] + mc["p_neither"] - 1) < 1e-3
    assert mc == r2["time_machine"]["mc"]                    # aynı seed -> aynı sonuç
    assert r1["risk"]["verdict"] in ("GEÇTİ", "ENGEL") and "disclaimer" in r1["time_machine"]


def test_scan_rows_sorted_and_api():
    r = d.scan("crypto", 2)
    assert r["rows"] and r["rows"][0]["state"] in ("triggered", "waiting")
    with pytest.raises(KeyError):
        d.scan("yok", 2)
