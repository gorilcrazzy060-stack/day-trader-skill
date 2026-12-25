from fastapi import APIRouter, Query, Request

from app.ai import api as ai
from app.ai import risk_manager
from app.routers._guard import guard

router = APIRouter(prefix="/v1/risk", tags=["Risk"])


@router.get("/overview")
def overview(request: Request):
    guard(request)
    return ai.risk_overview()


@router.get("/position-size")
def position_size(request: Request, equity: float = Query(..., gt=0), entry: float = Query(..., gt=0), stop: float = Query(..., gt=0), risk_pct: float = Query(0.5, gt=0, le=5)):
    guard(request)
    return risk_manager.size(equity, entry, stop, risk_pct)
