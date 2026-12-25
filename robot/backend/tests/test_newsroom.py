import os
os.environ["STUDIO_AUTO"] = "0"
os.environ["NEWSROOM"] = "0"
import time
from app.services import newsroom as nr


def _row(k, s, a, c, chg, d=0.5):
    return {"k": f"crypto:{s}", "m": "crypto", "s": s, "a": a, "c": c, "chg": chg, "d": d, "lv": True, "sim": False}


def test_roster_and_rules():
    assert len(nr.YT) == 12 and len(nr.TT) == 12 and len(nr.RULES) == 10
    assert nr._hits("Kaçırma, kesin kazandıran sinyal") and not nr._hits("sanal hesapta okuma")


def test_topic_pick_disagreement_and_veto(monkeypatch):
    n = nr.Newsroom()
    rows = [_row("a", "BTC/USDT", "BUY", 0.8, 0.5), _row("b", "ETH/USDT", "HOLD", 0.0, 4.2)]
    monkeypatch.setattr(n, "_board", lambda: rows)
    n.cycle = 2; n._s_trend(); n._s_ideas()
    txt = " | ".join(m["text"] for m in n.msgs)
    assert n.ctx["topic"]["s"] == "BTC/USDT" and "Anlaşamadık" in txt           # YT sinyal, TT hareket
    assert any(m["kind"] == "reject" and m["rule"] == "R2" for m in n.msgs) and any(m["kind"] == "approve" for m in n.msgs)
    assert n.stats["rejects"] >= 1


def test_no_data_means_no_topic(monkeypatch):
    n = nr.Newsroom(); monkeypatch.setattr(n, "_board", lambda: [])
    n._s_trend(); n._s_ideas(); n._s_script(); n._s_video()
    assert n.ctx["topic"] is None and "uydurma" in n.msgs[-1]["text"] and not any(m["kind"] == "reject" for m in n.msgs)


def test_full_cycle_runs_offline_and_state_shape(monkeypatch):
    n = nr.Newsroom(); monkeypatch.setattr(n, "_board", lambda: [])
    for _ in range(len(n.STEPS)):
        n.tick()
    st = n.state(0)
    assert st["stats"]["cycles"] == 1 and len(st["agents"]) == 24 and st["messages"] and st["rules"] and "kural tabanlı" in st["note"]
    assert n.step == 0 and n.next_at > time.time()


def test_never_idle_tiers_are_labelled(monkeypatch):
    """Canlı fiyat yoksa ajanlar susmaz: önce gerçek son kapanış, o da yoksa simülasyon; her kademe konuşmada etiketlenir (R3)."""
    last = dict(_row("a", "BTC/USDT", "BUY", 0.8, 0.5), lv=False, sim=False)
    n = nr.Newsroom(); monkeypatch.setattr(n, "_board", lambda: [last])
    n._s_trend()
    assert n.ctx["tier"] == "last" and n.ctx["topic"]["s"] == "BTC/USDT" and "son kapanış" in n.msgs[0]["text"]
    sim = dict(_row("b", "NVDA", "BUY", 0.7, 0.4), lv=False, sim=True)
    n2 = nr.Newsroom(); monkeypatch.setattr(n2, "_board", lambda: [sim])
    n2._s_trend()
    assert n2.ctx["tier"] == "sim" and "SİMÜLASYON" in n2.msgs[0]["text"]
    live = dict(_row("c", "ETH/USDT", "BUY", 0.6, 0.3), lv=True, sim=False)
    n3 = nr.Newsroom(); monkeypatch.setattr(n3, "_board", lambda: [last, sim, live])
    n3._s_trend()
    assert n3.ctx["tier"] == "live" and n3.ctx["topic"]["s"] == "ETH/USDT"
