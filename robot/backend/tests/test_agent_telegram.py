import os
os.environ.setdefault("DATA_MODE", "simulated")
import io

import pytest

from app.services import agent_desk, agent_trader as at, desk_engine, events, market_card as C, notifier, telegram_link as tl
from app.storage.docstore import MemoryDocStore
from tests.test_agent_trader import _r


@pytest.fixture
def bot(monkeypatch):
    out = []
    monkeypatch.setenv("NOTIFY_IN_SIMULATED", "1")
    monkeypatch.setattr(tl, "_store", MemoryDocStore()); monkeypatch.setattr(tl, "creds", lambda: ("t", "-1")); monkeypatch.setattr(tl, "want", lambda: dict(tl.WANT))
    monkeypatch.setattr(tl, "call", lambda m, **k: out.append((m, k)))
    t = at.AgentTrader(); monkeypatch.setattr(at, "_AT", t); monkeypatch.setattr(t, "_moment", lambda *a: None)
    C._sent.clear()
    return out, t


def run(n, seq):
    for e in events.since(seq):
        n.handle(e)
    for q in n._queue:
        q["due"] = 0
    n._flush()


@pytest.mark.parametrize("side,word,px", [("LONG", "🟢 BUY", 105.0), ("SHORT", "🔴 SELL", 90.0)])
def test_every_agent_trade_goes_out_once_with_picture(bot, side, word, px):
    from PIL import Image
    out, t = bot
    n, s = notifier.Notifier(), events.last_seq()
    st, tg = (98.0, 104.0) if side == "LONG" else (102.0, 96.0)
    t.try_open(_r(side=side, stop=st, tgt=tg)); run(n, s); run(n, s)
    assert [m for m, _ in out] == ["sendPhoto"]
    k = out[0][1]
    assert k["caption"].startswith(word + " Bitcoin (BTC/USDT)") and "Goril sinyali · Sanal hesap" in k["caption"] and "tavsiye" not in k["caption"].lower()
    assert Image.open(io.BytesIO(k["file"][3])).size[0] == C.W
    s = events.last_seq(); t.manage({"crypto:BTC/USDT": px}); run(n, s)
    assert out[-1][0] == "sendMessage" and "🎯 TP geldi" in out[-1][1]["text"] and len(out) == 2


def test_picture_failure_still_sends_text_and_switch_works(bot, monkeypatch):
    out, t = bot
    n, s = notifier.Notifier(), events.last_seq()
    monkeypatch.setattr(C, "trade_png", lambda p: 1 / 0)
    t.try_open(_r()); run(n, s)
    assert out[0][0] == "sendMessage" and out[0][1]["text"].startswith("🟢 BUY")
    monkeypatch.setattr(tl, "want", lambda: {**tl.WANT, "agents": False})
    s = events.last_seq(); t.manage({"crypto:BTC/USDT": 90.0}); run(n, s)
    assert len(out) == 1


def test_manual_buttons(bot):
    out, t = bot
    C.send_agent("crypto", "ETH/USDT", "15m")
    assert out[-1][1]["caption"].split("\n")[1].split(" ")[0] in ("BUY", "SELL", "HOLD")
    p = t.try_open(_r(side="SHORT", stop=102.0, tgt=96.0))
    C.send_agent("crypto", "BTC/USDT", "1h", p["id"]); assert "SELL · İŞLEM AÇIK" in out[-1][1]["caption"]
    for a in (("crypto", "BTC/USDT", "1h", "yok"), ("crypto", "YOK", "1h"), ("crypto", "BTC/USDT", "9z")):
        with pytest.raises(ValueError):
            C.send_agent(*a)


@pytest.mark.parametrize("act", ["BUY", "SELL", "HOLD"])
def test_order_desk_picture(bot, monkeypatch, act):
    out, _ = bot
    e = desk_engine.DeskEngine(); monkeypatch.setattr(desk_engine, "_E", e)
    with pytest.raises(tl.TgError):
        C.send_desk("crypto", "BTC/USDT")
    from app.services import intraday
    px = intraday.timing("crypto", "BTC/USDT", "15m")["price"]; g = 1 if act == "BUY" else -1
    e.rows["crypto:BTC/USDT"] = {"m": "crypto", "s": "BTC/USDT", "px": px, "chg": -.8, "lv": True, "sim": True, "a": act, "c": .7, "rsi": 41.0,
                                 **({} if act == "HOLD" else {"plan": {"e": px, "st": px * (1 - g * .03), "tg": px * (1 + g * .06)}})}
    C.send_desk("crypto", "BTC/USDT")
    c = out[-1][1]["caption"]
    assert c.split("\n")[1].startswith(act) and "SİMÜLASYON" in c and ("Hedef: " in c) == (act != "HOLD") and c.endswith("Goril sinyali · Sanal hesap")


def test_closed_market_is_not_scanned(monkeypatch):
    seen = []
    t = at.AgentTrader()
    monkeypatch.setattr(at, "venue_is_open", lambda v: v == at.get_instrument("crypto", "BTC/USDT").venue)
    monkeypatch.setattr(t, "scan_one", lambda m, s, n: seen.append(m) or (len(seen) > 25 and t._stop.set()))
    monkeypatch.setattr(at, "SCAN_EVERY", 0); t._stop.wait = lambda s: False
    t._scan_loop(); assert set(seen) == {"crypto"}
