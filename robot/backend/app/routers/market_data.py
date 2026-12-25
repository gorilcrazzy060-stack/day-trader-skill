from fastapi import APIRouter, HTTPException, Query, Request

from app.integrations.market_data import get_quote, get_time_series

router = APIRouter(prefix="/v1/market-data", tags=["Market Data"])


def _guard(request: Request) -> None:
    """Yerel makineden (localhost) anahtarsız açık; uzaktan erişimde terminal oturum anahtarı (Bearer) gerekir.
    Böylece API kotan dışarıdan harcanamaz."""
    host = request.client.host if request.client else ""
    if host in ("127.0.0.1", "::1", "localhost"):
        return
    from app.api.terminal_api import T
    from app.core import security
    h = request.headers.get("authorization", "")
    user = security.decode_token(T().store, h[7:]) if h.lower().startswith("bearer ") else None
    if not user:
        raise HTTPException(status_code=401, detail="Oturum gerekli")


@router.get("/quote")
async def quote(request: Request, symbol: str = Query(..., min_length=1)):
    _guard(request)
    try:
        return await get_quote(symbol.upper())
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error))


@router.get("/time-series")
async def time_series(request: Request, symbol: str = Query(..., min_length=1), interval: str = "1day",
                      outputsize: int = Query(30, ge=1, le=5000)):
    _guard(request)
    try:
        return await get_time_series(symbol.upper(), interval, outputsize)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error))
