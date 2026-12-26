import os
os.environ["DATA_MODE"] = "simulated"
import numpy as np
from app.services import indicator_agents as ia
from app.services import market_feed as feed


def _frame():
    return feed.get_frame("crypto", "BTC/USDT", "1h", 500)


def test_41_agents_with_lines_and_votes():
    r = ia.snapshot(_frame(), "crypto", "BTC/USDT")
    assert len(r["agents"]) == 41 and r["tally"]["total"] == 41
    assert r["tally"]["buy"] + r["tally"]["sell"] + r["tally"]["hold"] == 41
    for a in r["agents"]:
        assert a["vote"] in ("AL", "SAT", "BEKLE") and len(a["line"]) == 60 and a["line"][-1] is not None and a["say"] and a["streak"] >= 1
    assert len({a["id"] for a in r["agents"]}) == 41


def test_talk_has_debate_and_council():
    r = ia.snapshot(_frame(), "crypto", "BTC/USDT"); t = r["talk"]
    assert t[-1]["agent"] == "KURUL" and "yatırım tavsiyesi değildir" in t[-1]["text"]
    assert any(m["vote"] == "AL" for m in t) and any(m["vote"] == "SAT" for m in t)


def test_live_price_moves_agents(monkeypatch):
    f = _frame(); px = float(f.c[-1])
    from app.services import ticker
    tk = ticker.get_ticker(); import time
    tk.ticks["crypto:BTC/USDT"] = [px * 0.9, -10.0, time.time()]
    try:
        r = ia.snapshot(f, "crypto", "BTC/USDT")
        assert r["live_px"] == px * 0.9 and abs(r["price"] - px * 0.9) < 1e-6
    finally:
        tk.ticks.pop("crypto:BTC/USDT", None)
    r2 = ia.snapshot(f, "crypto", "BTC/USDT")
    assert r2["live_px"] is None and r["tally"]["sell"] >= r2["tally"]["sell"]    # %10 düşüş: SAT oyları azalmaz
