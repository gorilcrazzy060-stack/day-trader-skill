import os
os.environ.setdefault("DATA_MODE", "simulated")
from app.analysis import strategies as S
from app.services import market_feed as feed, replay


def test_replay_all_strategies_and_rules():
    f = feed.get_frame("crypto", "BTC/USDT", "1h", 1500)
    tot = 0
    for sid in S.STRATEGIES:
        r = replay.simulate(f, sid)
        tot += r["summary"]["n"]
        for t in r["trades"]:
            assert t["entry_i"] > t["signal_i"] and t["exit_i"] >= t["entry_i"] and t["bars"] <= replay.MAX_BARS
            assert t["stop"] < t["entry"] < t["target"]
            if t["outcome"] == "STOP":
                assert t["r"] < 0
    assert tot > 0
    r = replay.simulate(f, "ema_cross")
    if r["trades"]:
        w = replay.window(f, r["trades"][0])
        assert w["entry_k"] <= w["exit_k"] < len(w["c"])
