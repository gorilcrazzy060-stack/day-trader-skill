from fastapi import APIRouter, Request

from app.ai import api as ai
from app.routers._guard import guard

router = APIRouter(prefix="/v1/opportunities", tags=["Opportunities"])


@router.get("")
def opportunities(request: Request, limit: int = 15, include_simulated: bool = False):
    guard(request)
    return {"items": ai.opportunities(limit, include_simulated)}
