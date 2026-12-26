from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.market_data import CandleOut, FetchCandlesRequest
from app.services.market_data import fetch_and_store, read_candles
from app.providers.unconfigured import ProviderNotConfigured

router = APIRouter()


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected", "service": "global-ai-trading-core"}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@router.get("/v1/markets")
def markets():
    return {
        "markets": [
            {"id": "crypto", "name": "Cryptocurrency", "status": "available", "venues": ["binance"]},
            {"id": "bist", "name": "Borsa Istanbul", "status": "provider_required", "venues": []},
            {"id": "us_equities", "name": "US Equities", "status": "provider_required", "venues": []},
        ],
        "note": "Only public Binance crypto OHLCV is wired in v0.1. Equity feeds require a licensed provider adapter.",
    }


@router.post("/v1/market-data/fetch")
def fetch_market_data(payload: FetchCandlesRequest, db: Session = Depends(get_db)):
    try:
        count = fetch_and_store(db, payload.market, payload.symbol, payload.timeframe, payload.limit)
        return {"status": "ok", "stored_or_updated": count, "market": payload.market,
                "symbol": payload.symbol, "timeframe": payload.timeframe}
    except ProviderNotConfigured as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=f"Market data provider error: {type(exc).__name__}") from exc


@router.get("/v1/market-data/candles", response_model=list[CandleOut])
def candles(
    market: str = Query(pattern="^(crypto|bist|us_equities)$"),
    symbol: str = Query(min_length=3, max_length=64),
    timeframe: str = Query(pattern="^(1m|3m|5m|15m|30m|1h|2h|4h|1d)$"),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    return read_candles(db, market, symbol, timeframe, limit)
