from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import Candle
from app.providers.ccxt_binance import BinancePublicProvider
from app.providers.unconfigured import ProviderNotConfigured, UnconfiguredEquityProvider


class DataQualityError(ValueError):
    pass


def validate_candles(candles):
    now = datetime.now(timezone.utc)
    for candle in candles:
        if candle.open_time.tzinfo is None or candle.close_time.tzinfo is None:
            raise DataQualityError("Candle timestamps must be timezone-aware.")
        if candle.open_time > now:
            raise DataQualityError("Candle open_time is in the future.")
        if candle.low > candle.high:
            raise DataQualityError("Candle low cannot exceed high.")
        if candle.low > min(candle.open, candle.close) or candle.high < max(candle.open, candle.close):
            raise DataQualityError("OHLC values are internally inconsistent.")
        if min(candle.open, candle.high, candle.low, candle.close, candle.volume) < 0:
            raise DataQualityError("OHLCV values cannot be negative.")


def get_provider(market: str):
    if market == "crypto":
        return BinancePublicProvider()
    if market == "bist":
        return UnconfiguredEquityProvider("BIST")
    if market == "us_equities":
        return UnconfiguredEquityProvider("US equities")
    raise ValueError("Unsupported market")


def fetch_and_store(db: Session, market: str, symbol: str, timeframe: str, limit: int):
    provider = get_provider(market)
    candles = provider.fetch_ohlcv(symbol, timeframe, limit)
    validate_candles(candles)
    if not candles:
        return 0

    rows = [{
        "market": c.market, "venue": c.venue, "symbol": c.symbol, "timeframe": c.timeframe,
        "open_time": c.open_time, "close_time": c.close_time,
        "open": c.open, "high": c.high, "low": c.low, "close": c.close, "volume": c.volume,
    } for c in candles]
    stmt = insert(Candle).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_candle_identity",
        set_={
            "close_time": stmt.excluded.close_time, "open": stmt.excluded.open,
            "high": stmt.excluded.high, "low": stmt.excluded.low,
            "close": stmt.excluded.close, "volume": stmt.excluded.volume,
        },
    )
    db.execute(stmt)
    db.commit()
    return len(rows)


def read_candles(db: Session, market: str, symbol: str, timeframe: str, limit: int):
    stmt = (select(Candle).where(
        Candle.market == market, Candle.symbol == symbol, Candle.timeframe == timeframe
    ).order_by(Candle.open_time.desc()).limit(limit))
    return list(reversed(db.scalars(stmt).all()))
