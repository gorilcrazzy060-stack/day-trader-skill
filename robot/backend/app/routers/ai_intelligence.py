from fastapi import APIRouter, HTTPException, Query, Request

from app.ai import api as ai
from app.routers._guard import guard

router = APIRouter(prefix="/v1/ai", tags=["AI Intelligence"])


@router.get("/insight")
def insight(request: Request, market: str = Query(...), symbol: str = Query(...)):
    guard(request)
    r = ai.insight(market, symbol)
    if not r.get("ok"):
        raise HTTPException(502, r.get("error", "Analiz yapılamadı"))
    return r


@router.get("/regime")
def regime(request: Request):
    guard(request)
    return ai.regime()


@router.get("/predictions")
def predictions(request: Request):
    guard(request)
    return ai.predictions()
