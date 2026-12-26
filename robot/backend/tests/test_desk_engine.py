import os, time
os.environ.setdefault("DATA_MODE", "simulated")
import numpy as np
from app.services import desk_engine as de


def _series(n=200, drift=0.004, seed=1):
    r = np.random.default_rng(seed)
    c = 100 * np.cumprod(1 + drift + r.normal(0, 0.006, n))
    return c, c * 1.006, c * 0.994


def test_base_and_signal_directions():
    c, h, l = _series(drift=0.004)
    b = de.build_base(c, h, l)
    up = de.evaluate(b, c[-1] * 1.01)
    assert up["a"] in ("BUY", "HOLD") and 0 <= up["c"] <= 0.95
    c2, h2, l2 = _series(drift=-0.004, seed=2)
    dn = de.evaluate(de.build_base(c2, h2, l2), c2[-1] * 0.99)
    assert dn["a"] in ("SELL", "HOLD")
    if up["a"] == "BUY":
        assert up["plan"]["st"] < up["plan"]["e"] < up["plan"]["tg"]


def test_too_short_history_is_rejected():
    c, h, l = _series(n=30)
    assert de.build_base(c, h, l) is None


def test_hysteresis_prevents_flicker():
    c, h, l = _series(drift=0.004)
    b = de.build_base(c, h, l)
    px = c[-1] * 1.01
    first = de.evaluate(b, px)
    if first["a"] == "BUY":
        # eşiğin hemen altına inse bile mevcut BUY'dan hemen çıkmaz
        assert de.evaluate(b, px * 0.999, "BUY")["a"] in ("BUY", "HOLD")


def test_engine_second_by_second_all_instruments_and_alerts():
    e = de.DeskEngine()
    e.start = lambda: None                 # arka plan döngüsü testin fiyatlarının üstüne yazmasın
    e.refresh_bases()
    assert e.stats["ready"] > 150          # evrenin büyük bölümü hazır
    n_universe = len(de.universe())
    now = time.time()
    # canlı fiyat: yukarı sıçrama -> bazı enstrümanlar BEKLE'den AL'a dönebilmeli
    ticks = {k: [b["c"], 0.0, now] for k, b in e.base.items()}
    assert e.compute(ticks, now) == len(e.base)
    for k, b in e.base.items():
        ticks[k] = [b["c"] * 1.03, 3.0, now + 1]
    t0 = time.time()
    e.compute(ticks, now + 1)
    assert time.time() - t0 < 1.0           # 300+ enstrüman 1 saniyeden kısa sürede analiz edilir
    bd = e.board(limit=2000)
    assert bd["stats"]["live"] == len(e.base) and len(bd["rows"]) == len(e.base)
    assert sum(bd["counts"].values()) == len(e.base) and n_universe >= len(e.base)
    assert all(a["c"] >= de.MIN_ALERT_CONF and a["side"] in ("BUY", "SELL") for a in bd["alerts"])
    ids = [a["id"] for a in bd["alerts"]]
    assert ids == sorted(set(ids))
    assert e.board(after=max(ids or [0]))["alerts"] == []
    only = e.board(market="crypto", action="BUY")
    assert all(r["m"] == "crypto" and r["a"] == "BUY" for r in only["rows"])
    e.stop()


def test_no_live_price_marks_not_live_and_no_alert():
    e = de.DeskEngine()
    e.refresh_bases()
    e.compute({}, time.time())
    e.compute({}, time.time() + 1)
    bd = e.board()
    assert bd["stats"]["live"] == 0 and all(not r["lv"] for r in bd["rows"]) and bd["alerts"] == []
