import os
os.environ.setdefault("DATA_MODE", "simulated")
import pytest
from app.services import crypto_arena as ca
from app.services.terminal import get_terminal


def test_arena_shape_and_turkish():
    a = ca.arena(get_terminal(), "BTC/USDT")
    assert 0 <= a["power"] <= 1 and a["kind"] in ("bull", "bear", "flat")
    assert a["verdict"].split()[0] in ("BOĞA", "AYI", "YATAY") and a["commentary"]


def test_trade_buy_then_sell_and_guards():
    t = get_terminal()
    with pytest.raises(ValueError):
        ca.trade(t, "u", "ETH/USDT", "SELL", 100)       # pozisyon yok
    with pytest.raises(ValueError):
        ca.trade(t, "u", "ETH/USDT", "BUY", 1)          # tutar çok küçük
    r = ca.trade(t, "u", "ETH/USDT", "BUY", 200)
    assert r["ok"] and r["stop"] < r["price"] < r["target"]
    with pytest.raises(ValueError):
        ca.trade(t, "u", "ETH/USDT", "BUY", 200)        # çift açılış yok
    assert ca.trade(t, "u", "ETH/USDT", "SELL", 0)["ok"]
