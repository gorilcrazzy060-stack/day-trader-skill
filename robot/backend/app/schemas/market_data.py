from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Market = Literal["crypto", "us_equities", "bist"]


class FetchCandlesRequest(BaseModel):
    market: Market
    symbol: str = Field(min_length=3, max_length=64, examples=["BTC/USDT"])
    timeframe: str = Field(default="1m", pattern=r"^(1m|3m|5m|15m|30m|1h|2h|4h|1d)$")
    limit: int = Field(default=100, ge=10, le=1000)


class CandleOut(BaseModel):
    market: str
    venue: str
    symbol: str
    timeframe: str
    open_time: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

    model_config = {"from_attributes": True}
