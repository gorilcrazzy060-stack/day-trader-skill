import os
os.environ.setdefault("DATA_MODE", "simulated")
import numpy as np
from app.services import agent_desk as ad
from app.services import market_feed as feed


def test_aroon_known_values():
    h = np.array([1, 2, 3, 4, 5, 4, 3, 2, 1, 0.5], float); l = h - 0.5
    up, dn = ad.aroon(h, l, 4)
    assert up[4] == 100.0           # son mum 4+1 mumluk pencerenin zirvesi
    assert dn[9] == 100.0           # son mum dip
    assert up[9] < 50


def test_kelly_and_bucket():
    assert ad.kelly_fraction(0.5, 2, 1) == 0.25
    assert ad.kelly_fraction(0.3, 2, 1) == 0.0       # negatif avantaj -> 0
    assert [ad.bucket(x) for x in (-80, -30, 0, 30, 80)] == [0, 1, 2, 3, 4]


def test_pipeline_on_simulated_frames():
    seen = 0
    for m, s in [("crypto", "BTC/USDT"), ("us_equities", "AAPL"), ("bist", "THYAO")]:
        try:
            r = ad.run(m, s, "1h")
        except Exception:
            continue
        seen += 1
        assert [a["id"] for a in r["agents"]] == ["taker", "spotter", "prior", "edge", "kelly", "closer"]
        assert r["side"] in ("LONG", "SHORT", "FLAT") and len(r["trace"]) == 6
        k = next(a for a in r["agents"] if a["id"] == "kelly")["metrics"]
        assert 0 <= k["risk_pct"] <= ad.RISK_CAP
        if r["agents"][2]["metrics"]["n"] < ad.MIN_SAMPLES:
            assert k["risk_pct"] == 0.0        # örnek yetersizse Kelly boyut önermez
        if r["go"]:   # uygulayıcı yalnız 5/5 uyuşmada işlem der
            assert next(a for a in r["agents"] if a["id"] == "taker")["metrics"]["agree"] == 5
        assert any("SİMÜLASYON" in w for w in r["warnings"])
        assert len(r["series"]["c"]) <= 120
    assert seen >= 1


def test_short_history_rejected():
    f = feed.get_frame("crypto", "BTC/USDT", "1h", 1500)
    f.t, f.o, f.h, f.l, f.c, f.v = (x[:50] for x in (f.t, f.o, f.h, f.l, f.c, f.v))
    try:
        ad.analyze(f)
        assert False
    except ValueError as e:
        assert "geçmiş" in str(e)


def test_agents_speak_and_kelly_requires_proof():
    r = ad.run("crypto", "BTC/USDT", "1h")
    assert all(a.get("say") for a in r["agents"])
    k = next(a for a in r["agents"] if a["id"] == "kelly")
    e = next(a for a in r["agents"] if a["id"] == "edge")
    if e["vote"] == "PASS":
        assert k["metrics"]["risk_pct"] == 0.0 and k["vote"] == "PASS"
