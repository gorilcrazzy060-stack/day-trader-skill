from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.providers.base import NormalizedCandle
from app.services.market_data import DataQualityError, validate_candles


def sample(**overrides):
    now = datetime.now(timezone.utc)
    values = dict(
        market="crypto", venue="binance", symbol="BTC/USDT", timeframe="1m",
        open_time=now - timedelta(minutes=1), close_time=now,
        open=Decimal("10"), high=Decimal("12"), low=Decimal("9"),
        close=Decimal("11"), volume=Decimal("100"),
    )
    values.update(overrides)
    return NormalizedCandle(**values)


def test_valid_candle_passes():
    validate_candles([sample()])


def test_inconsistent_ohlc_fails():
    with pytest.raises(DataQualityError):
        validate_candles([sample(high=Decimal("10.5"))])


def test_future_candle_fails():
    with pytest.raises(DataQualityError):
        validate_candles([sample(open_time=datetime.now(timezone.utc) + timedelta(minutes=1))])
