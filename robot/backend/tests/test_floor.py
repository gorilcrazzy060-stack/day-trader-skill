import numpy as np

from app.services import desk_engine as de
from app.services import floor as fl


def _engine():
    eng = de.DeskEngine()
    rng = np.random.default_rng(1)
    for key, m, s, drift, sim in [("crypto:BTC/USDT", "crypto", "BTC/USDT", 0.002, False), ("us_equities:NVDA", "us_equities", "NVDA", 0.001, True)]:
        c = 100 * np.cumprod(1 + rng.normal(drift, 0.01, 300))
        eng.base[key] = de.build_base(c, c * 1.005, c * 0.995); eng.meta[key] = {"m": m, "s": s, "n": s, "src": "test", "sim": sim, "dl": False}
    eng.stats["started"] = True   # test: arka plan thread'i başlamasın
    return eng


def test_floor_never_idle_without_live_data(monkeypatch):
    eng = _engine(); monkeypatch.setattr(de, "_E", eng)
    f = fl.Floor(); f.last_event = 0
    eng.compute({}, 1000.0); f.step(1000.0)
    assert f.stats["mode"].startswith("son kapanış") and f.pending, "canlı fiyat yokken de nöbet konuşmalı"
    f._release(2000.0)
    assert any("son kapanış" in m["text"] for m in f.msgs), "canlı olmayan veri etiketlenmeli"


def test_move_reaction_and_debate(monkeypatch):
    eng = _engine(); monkeypatch.setattr(de, "_E", eng)
    f = fl.Floor(); f.last_event = 10 ** 12   # nöbet karışmasın
    t = 5000.0
    feed = lambda mult, t: (eng.compute({"crypto:BTC/USDT": [eng.base["crypto:BTC/USDT"]["c"] * mult, 0.3, t]}, t))
    feed(1.0, t); f.step(t); feed(1.005, t + 5); f.step(t + 5)
    assert f.stats["reactions"] == 1
    t += 5
    for _ in range(80):
        t += 0.25; feed(1.005, t); f.step(t)
    r = eng.rows["crypto:BTC/USDT"]
    eng.alerts.append({"id": 77, "t": t, "m": "crypto", "s": "BTC/USDT", "side": r["a"], "px": r["px"], "c": r["c"], "from": "HOLD"})
    if r["a"] != "HOLD":
        for _ in range(700):
            t += 0.25; feed(1.005, t); f.step(t)
        kinds = [m["agent"].split(".")[1] for m in f.msgs]
        assert "debater" in kinds and "risk" in kinds and "decide" in kinds


def test_compliance_veto():
    f = fl.Floor(); f._say("kripto.data", "Hemen al, kesin kazandırır", "say")
    assert f.msgs[-1]["kind"] == "veto" and f.stats["vetoes"] == 1


def test_roster_is_the_100_agent_army():
    f = fl.Floor(); ros = f.roster
    assert len(ros) == 100 and sorted(a["num"] for a in ros.values()) == list(range(1, 101))
    by = {a["num"]: a["label"] for a in ros.values()}
    assert by[1] == "Kripto Veri Toplayıcı" and by[19] == "Küresel Bağlam (Makro)" and by[20] == "BTC Trend Avcısı" and by[100] == "Ana Yapay Zeka"
