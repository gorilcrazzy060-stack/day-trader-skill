from fastapi import APIRouter, Request

from app.ai import api as ai
from app.routers._guard import guard

router = APIRouter(prefix="/v1/portfolio-ai", tags=["Portfolio"])


@router.get("/optimize")
def optimize(request: Request, keys: str = ""):
    guard(request)
    return ai.portfolio([k for k in keys.split(",") if ":" in k] or None)
