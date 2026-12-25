class ProviderNotConfigured(RuntimeError):
    pass


class UnconfiguredEquityProvider:
    def __init__(self, market: str):
        self.market = market

    def fetch_ohlcv(self, symbol: str, timeframe: str, limit: int):
        raise ProviderNotConfigured(
            f"{self.market} data provider is not configured. Add a licensed provider adapter and credentials first."
        )
