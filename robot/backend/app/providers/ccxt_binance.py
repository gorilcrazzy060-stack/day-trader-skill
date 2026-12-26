from datetime import datetime, timedelta, timezone
from decimal import Decimal


from app.providers.base import MarketDataProvider, NormalizedCandle

TIMEFRAME_SECONDS = {
    "1m": 60, "3m": 180, "5m": 300, "15m": 900,
    "30m": 1800, "1h": 3600, "2h": 7200, "4h": 14400, "1d": 86400,
}


class BinancePublicProvider(MarketDataProvider):
    def __init__(self) -> None:
        try:
            import ccxt
        except ImportError as exc:
            raise RuntimeError("CCXT is required for Binance market data. Install backend/requirements.txt.") from exc
        self.exchange = ccxt.binance({"enableRateLimit": True, "timeout": 15000})

    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int) -> list[NormalizedCandle]:
        if timeframe not in TIMEFRAME_SECONDS:
            raise ValueError(f"Unsupported timeframe: {timeframe}")
        rows = self.exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
        seconds = TIMEFRAME_SECONDS[timeframe]
        candles: list[NormalizedCandle] = []
        for row in rows:
            timestamp_ms, opn, high, low, close, volume = row
            open_time = datetime.fromtimestamp(timestamp_ms / 1000, tz=timezone.utc)
            candles.append(NormalizedCandle(
                market="crypto", venue="binance", symbol=symbol, timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + timedelta(seconds=seconds),
                open=Decimal(str(opn)), high=Decimal(str(high)), low=Decimal(str(low)),
                close=Decimal(str(close)), volume=Decimal(str(volume)),
            ))
        return candles
