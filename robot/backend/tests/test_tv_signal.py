import os
os.environ.setdefault("DATA_MODE", "simulated")
import pytest
from app.services import tv_signal as ts
from app.services.terminal import get_terminal


def test_mapping():
    assert ts.map_symbol("BINANCE:BTCUSDT") == ("crypto", "BTC/USDT")
    assert ts.map_symbol("BIST:THYAO") == ("bist", "THYAO")
    assert ts.map_symbol("NASDAQ:NVDA") == ("us_equities", "NVDA")
    assert ts.map_symbol("FX:EURUSD") == ("forex", "EURUSD")
    assert ts.map_symbol("TVC:USOIL") == ("commodities", "CL=F")
    assert ts.map_symbol("FOO:BAR") is None


def test_signal_shape():
    s = ts.signal(get_terminal(), "BINANCE:BTCUSDT")
    assert s["side"] in ("AL", "SAT", "BEKLE") and 0 <= s["power"] <= 100 and s["degree"] in ("NÖTR", "ZAYIF", "ORTA", "GÜÇLÜ", "ÇOK GÜÇLÜ")
    with pytest.raises(LookupError):
        ts.signal(get_terminal(), "FOO:BAR")
