import os
os.environ.setdefault("DATA_MODE", "simulated")
import numpy as np
import pytest
from app.services import updown as ud
from app.services import market_feed as feed


def test_probabilities_consistent_and_walk_forward_sane():
    f = feed.get_frame("crypto", "BTC/USDT", "1h", 1500)
    r = ud.analyze(f, 1, 0.5)
    assert abs(r["p_up"] + r["p_down"] - 1) < 1e-3 and 0 < r["p_up"] < 1
    wf = r["walk_forward"]
    assert wf["n"] > 200 and 0.3 < wf["hit"] < 0.7 and wf["brier"] < 0.4
    assert sum(b["n"] for b in wf["buckets"]) == wf["n"]
    assert r["verdict"] in ("AVANTAJ VAR", "FİYAT PAHALI", "KANITLANMADI")
    if not r["proven"]:
        assert r["risk_pct"] == 0.0           # kanıtsız yöntemde boyut önerilmez
    assert r["risk_pct"] <= ud.RISK_CAP


def test_random_walk_is_not_proven():
    rng = np.random.default_rng(7)
    c = 100 * np.cumprod(1 + rng.normal(0, 0.01, 1500))
    f = feed.get_frame("crypto", "BTC/USDT", "1h", 1500)
    f.c, f.h, f.l, f.o = c, c * 1.003, c * 0.997, c
    f.t = np.arange(len(c), dtype=float) * 3600; f.v = np.ones(len(c))
    r = ud.analyze(f, 1, 0.5)
    assert not r["proven"] and r["verdict"] == "KANITLANMADI"   # rastgele yürüyüşte avantaj bulunmamalı


def test_price_validation_and_short_history():
    f = feed.get_frame("crypto", "BTC/USDT", "1h", 1500)
    with pytest.raises(ValueError):
        ud.analyze(f, 1, 1.5)
    f.t, f.o, f.h, f.l, f.c, f.v = (x[:60] for x in (f.t, f.o, f.h, f.l, f.c, f.v))
    with pytest.raises(ValueError):
        ud.analyze(f, 1, 0.5)
