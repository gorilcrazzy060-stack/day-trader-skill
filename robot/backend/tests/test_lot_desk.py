import time

import pytest

from app.core import runtime
from app.services import events, lot_desk as L, trade_messages as M
from app.services.terminal import Terminal
from app.storage.docstore import MemoryDocStore
from app.storage.sources import BaseSources


@pytest.fixture
def desk(monkeypatch):
    st = MemoryDocStore(); t = Terminal(st, BaseSources(st))
    monkeypatch.setattr(runtime.CFG, "data_mode", "auto") if not getattr(type(runtime.CFG), "__dataclass_params__", None) or not type(runtime.CFG).__dataclass_params__.frozen else monkeypatch.setattr(runtime, "CFG", __import__("dataclasses").replace(runtime.CFG, data_mode="auto"))
    monkeypatch.setattr(L, "is_open", lambda i: True); monkeypatch.setattr(t, "price_of", lambda m, s: 100.0)
    ticks = {}

    def px(item, v, age=0):
        it = L.ITEMS[item]; ticks[f"{it['market']}:{it['symbol']}"] = [v, 0, time.time() - age]
    for k, v in (("btc", 100_000), ("gold", 4000), ("spx", 6000)):
        px(k, v)
    out = []; monkeypatch.setattr(events, "publish", lambda k, d: out.append((k, d["what"])))
    return t, ticks, px, out


def test_gold_buy_reaches_tp_with_steps(desk):
    t, k, px, out = desk
    p = L.open_trade(t, k, "gold", "buy", 0.10, 3980, 4040, "r1")
    assert p["qty"] == 10 and p["entry"] == pytest.approx(4000.2) and p["margin"] == pytest.approx(400.02)
    assert L.open_trade(t, k, "gold", "buy", 0.10, 3980, 4040, "r1")["id"] == p["id"]
    px("gold", 4021); L.check(t, k); L.check(t, k)
    q = t.store.get("lot", "1"); assert q["step"] == 50 and out == [("fill", "open"), ("fill", "step")]
    assert "BUY 0,10 lot Altın (XAUUSD)" in M.lot_opened(q) and "yol: %50" in M.lot_step(q) and "+205,99 $" in M.lot_step(q)
    px("gold", 4100); L.check(t, k)
    c = t.store.get("lot", "1"); assert c["reason"] == "hedef" and c["pnl"] == pytest.approx(398)
    assert M.lot_closed(c).startswith("🎯 TP geldi") and "100.398,00 $" in M.lot_closed(c)
    v = L.view(t, k); assert v["account"]["balance"] == pytest.approx(100_398) and not v["open"] and out[-1] == ("fill", "close")
    assert t.account_view()["equity"] == 100_000                     # robotların hesabı değişmedi


def test_sell_stop_uses_real_price(desk):
    t, k, px, _ = desk
    p = L.open_trade(t, k, "btc", "sell", 1, 101_000, 98_000)
    px("btc", 102_000); L.check(t, k); c = t.store.get("lot", str(p["id"]))
    assert c["reason"] == "stop" and c["exit"] == pytest.approx(102_010.2) and c["pnl"] == pytest.approx(99_990 - 102_010.2)
    assert "SELL 1,00 lot" in M.lot_closed(c) and "-2.020,20 $" in M.lot_closed(c)


@pytest.mark.parametrize("a", [("btc", "buy", 0.05, 99_000, 102_000), ("btc", "buy", 3.5, 99_000, 102_000), ("btc", "buy", 1, 101_000, 102_000), ("btc", "buy", 1, 99_000, 99_500),
                               ("btc", "sell", 1, 99_000, 98_000), ("btc", "buy", float("nan"), 1, 2), ("btc", "up", 1, 99_000, 102_000), ("eth", "buy", 1, 1, 2), ("btc", "buy", 1, None, 102_000)])
def test_bad_orders(desk, a):
    t, k, _, _ = desk
    with pytest.raises(ValueError):
        L.open_trade(t, k, *a)
    assert not t.store.list("lot")


def test_stale_or_closed_market_does_nothing(desk, monkeypatch):
    t, k, px, _ = desk
    p = L.open_trade(t, k, "spx", "buy", 3, 5970, 6060); px("spx", 5000, age=200); L.check(t, k)
    assert t.store.get("lot", "1")["status"] == "open"
    with pytest.raises(ValueError, match="canlı fiyat"):
        L.close_trade(t, k, p["id"])
    monkeypatch.setattr(L, "is_open", lambda i: False); px("spx", 6000)
    with pytest.raises(ValueError, match="kapalı"):
        L.open_trade(t, k, "spx", "buy", 1, 5970, 6060)
    v = next(i for i in L.view(t, k)["items"] if i["id"] == "spx"); assert not v["live"] and v["opens_ts"] is not None or v["open"] is False


def test_margin_limit_and_stop_out(desk):
    t, k, px, _ = desk
    for i in range(8):
        L.open_trade(t, k, "gold", "buy", 3, 1000, 9000)
    with pytest.raises(ValueError, match="yetmiyor"):
        L.open_trade(t, k, "gold", "buy", 3, 1000, 9000)
    px("gold", 3970); assert L.check(t, k) >= 1
    v = L.view(t, k)["account"]; assert v["equity"] > v["margin"] * 0.5
    assert any(p["reason"] == "teminat" for p in L.rows(t.store, "closed"))


def test_close_reset_and_backup(desk):
    t, k, px, _ = desk
    p = L.open_trade(t, k, "btc", "buy", 0.5, 99_000, 102_000)
    with pytest.raises(ValueError):
        L.reset(t.store)
    c = L.close_trade(t, k, p["id"]); assert c["pnl"] == pytest.approx(-10)
    with pytest.raises(ValueError):
        L.close_trade(t, k, p["id"])
    from app.services import backup
    b = backup.export(t.store); assert {"lot", "lot_acc"} <= {r[0] for r in b["rows"]} and b["counters"]["lot"] == 1
    L.reset(t.store); assert L.view(t, k)["account"]["balance"] == 100_000
