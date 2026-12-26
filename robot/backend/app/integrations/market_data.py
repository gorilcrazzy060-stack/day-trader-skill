import os

import httpx

BASE_URL = "https://api.twelvedata.com"


def _key() -> str:
    key = os.getenv("TWELVE_DATA_API_KEY")  # her çağrıda okunur: .env sonradan eklense de çalışır
    if not key or key == "API_ANAHTARIN":
        raise ValueError("TWELVE_DATA_API_KEY is missing")
    return key


async def _get(path: str, params: dict) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(f"{BASE_URL}{path}", params={**params, "apikey": _key()})
        response.raise_for_status()
        data = response.json()
        if "code" in data and "message" in data:
            raise ValueError(data["message"])
        return data


async def get_quote(symbol: str) -> dict:
    return await _get("/quote", {"symbol": symbol})


async def get_time_series(symbol: str, interval: str = "1day", outputsize: int = 30) -> dict:
    return await _get("/time_series", {"symbol": symbol, "interval": interval, "outputsize": outputsize})
