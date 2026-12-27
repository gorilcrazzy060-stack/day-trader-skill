import os
os.environ.setdefault("DATA_MODE", "simulated")
import types

import numpy as np
import pytest

from app.services import candle_desk as D, events, market_card, notifier, telegram_link as tl
from app.storage.docstore import MemoryDocStore

BTC = "BINANCE:BTCUSDT"


def frame(drift, now, n=600, seed=3):
    rng = np.random.default_rng(seed)
    t = (now // 900 - n + np.arange(n)) * 900.0               # son mum tam kapanmış
    c = 100 * np.exp(np.cumsum(rng.normal(0, .003, n)))
    c[-40:] = c[-41] * (1 + drift * np.arange(1, 41) + .004 * np.sin(np.arange(40) * 1.3))
    o = np.r_[c[0], c[:-1]]
    return types.SimpleNamespace(t=t, o=o, c=c, h=np.maximum(o, c) * 1.0004, l=np.minimum(o, c) * .9996, is_simulated=True)


@pytest.fixture
def W(monkeypatch):
    w = types.SimpleNamespace(out=[], now=1_800_000_000.0, drift=.0012, px=None, seen=0)
    w.T = types.SimpleNamespace(store=MemoryDocStore(), price_of=lambda m, s: w.px)
    from app.services import market_feed, terminal
    monkeypatch.setenv("NOTIFY_IN_SIMULATED", "1")
    monkeypatch.setattr(market_feed, "get_frame", lambda *a, **k: frame(w.drift, w.now))
    monkeypatch.setattr(terminal, "get_terminal", lambda: w.T)
    monkeypatch.setattr(tl, "_store", MemoryDocStore()); monkeypatch.setattr(tl, "creds", lambda: ("t", "-1")); monkeypatch.setattr(tl, "want", lambda: dict(tl.WANT))
    monkeypatch.setattr(tl, "call", lambda m, **k: w.out.append((m, k.get("caption") or k.get("text"), k)))
    monkeypatch.setattr(D, "start", lambda *a: None)
    D._hold.clear(); D._live.update(store=None, ts=0.0, ids=[])
    w.N, w.seq = notifier.Notifier(), events.last_seq()

    def pump():
        for e in events.since(w.seq):
            w.seq = e["seq"]; w.N.handle(e)
        for q in w.N._queue:
            q["due"] = 0
        w.N._flush()

    def ask():
        w.px = float(frame(w.drift, w.now).c[-1])
        return D.request(w.T, BTC, w.now)["plan"]

    def go(dt, k=1.0):
        w.now += dt; w.px *= k; D.check(w.T, w.now); pump()
        return D.rows(w.T.store)[0]
    w.pump, w.ask, w.go = pump, ask, go
    return w


@pytest.mark.parametrize("drift,word", [(.0012, "🟢 BUY"), (-.0012, "🔴 SELL")])
def test_plan_waits_15_minutes_then_opens_and_hits_target(W, drift, word):
    W.drift = drift
    p = W.ask()
    d = p["side"]
    assert d == (1 if drift > 0 else -1) and p["due"] - W.now == 900
    m, text, kw = W.out[0]
    assert m == "sendPhoto" and text.startswith(word) and "15 dakika sonra" in text and "Sanal hesap" in text and "tavsiye" not in text.lower() and len(text) <= 1024 and kw["file"][3][:4] == b"\x89PNG"
    assert W.go(890)["status"] == "wait" and len(W.out) == 1
    p = W.go(15)
    assert p["status"] == "open" and (p["target"] - p["entry"]) * d > 0 > (p["stop"] - p["entry"]) * d and p["risk_amt"] == 100
    assert "İşlem açıldı: " + word[2:] in W.out[1][1]
    W.px = p["target"] * (1 + d * .001); p = W.go(60)
    assert p["status"] == "closed" and p["reason"] == "hedef" and 0 < p["pnl"] < 200 and "🎯 TP geldi" in W.out[2][1]
    W.go(60); assert len(W.out) == 3 and D.view(W.T)["balance"] == pytest.approx(10000 + p["pnl"])


def test_stop_loses_about_one_percent(W):
    W.ask(); p = W.go(905); W.px = p["stop"]; p = W.go(30)
    assert p["reason"] == "stop" and -175 < p["pnl"] <= -100 and "🛑 SL geldi" in W.out[-1][1]


def test_time_limit(W):
    W.ask(); W.go(905); p = W.go(D.MAX_BARS * 900 + 1)
    assert p["reason"] == "süre" and "Süre doldu" in W.out[-1][1]


def test_cancelled_when_candles_turn(W):
    W.ask(); W.drift = -.0012; p = W.go(905)
    assert p["status"] == "cancel" and "mumlar yön değiştirdi" in W.out[-1][1] and "opened" not in p


def test_cancelled_when_price_left_plan_or_missing_or_late(W):
    W.ask(); assert W.go(905, .9)["reason"] == "Fiyat beklerken plandan çıktı"
    W.ask(); W.px = 0; W.now += 905; D.check(W.T, W.now); assert D.rows(W.T.store)[0]["status"] == "wait"
    W.now += 700; D.check(W.T, W.now); assert D.rows(W.T.store)[0]["reason"] == "Canlı fiyat gelmedi"
    W.ask(); assert W.go(5000)["reason"].startswith("Sunucu")


def test_no_direction_says_wait_once_per_candle(W, monkeypatch):
    r = {**D.read("crypto", "BTC/USDT", W.now), "side": 0, "why": "Mumlar net yön vermiyor", "net": 1}
    monkeypatch.setattr(D, "read", lambda *a: r)
    assert W.ask() is None and W.ask() is None
    assert len(W.out) == 1 and W.out[0][1].startswith("⚪ BEKLE") and not D.rows(W.T.store)


def test_guards(W, monkeypatch):
    W.ask()
    with pytest.raises(ValueError, match="zaten"):
        W.ask()
    with pytest.raises(ValueError, match="listesinde"):
        D.request(W.T, "TVC:DXY", W.now)
    D.end(W.T, 1); W.pump(); assert "sen vazgeçtin" in W.out[-1][1]
    with pytest.raises(ValueError):
        D.end(W.T, 1)
    monkeypatch.setattr(D, "is_open", lambda m, s, ts: False)
    with pytest.raises(ValueError, match="kapalı"):
        W.ask()
    monkeypatch.setattr(D, "is_open", lambda m, s, ts: ts <= W.now)
    with pytest.raises(ValueError, match="kapanıyor"):
        W.ask()


def test_failed_send_keeps_nothing(W, monkeypatch):
    def boom(*a, **k):
        raise tl.TgError("ulaşılamadı")
    monkeypatch.setattr(tl, "call", boom)
    with pytest.raises(tl.TgError):
        W.ask()
    assert not D.rows(W.T.store)


def test_messages_missed_during_restart_are_sent(W):
    import time
    tl.mark(fill_ts=time.time() - 100)
    W.now = time.time() - 950; W.ask(); W.now += 905; D.check(W.T, W.now)
    n = notifier.Notifier(); n._catch_up(); [q.update(due=0) for q in n._queue]; n._flush()
    assert "İşlem açıldı" in W.out[-1][1]


def test_signs_do_not_look_ahead():
    from app.analysis import indicators as I
    f = frame(.0012, 1_800_000_000.0)
    g = lambda k: D.signs(f.o[:k], f.h[:k], f.l[:k], f.c[:k], np.nan_to_num(I.atr(f.h[:k], f.l[:k], f.c[:k], 14)))
    assert (g(600)[:, :500] == g(500)).all()


def test_gold_falls_back_to_futures(W, monkeypatch):
    real = D.read
    monkeypatch.setattr(D, "read", lambda m, s, n: real(m, s, n) if m == "commodities" else 1 / 0)
    W.px = float(frame(W.drift, W.now).c[-1])
    p = D.request(W.T, "OANDA:XAUUSD", W.now)["plan"]
    assert p["symbol"] == "GC=F"
    with pytest.raises(ValueError, match="zaten"):
        D.request(W.T, "OANDA:XAUUSD", W.now)
