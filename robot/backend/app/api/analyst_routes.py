from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.analyst import AnalystCreate, AnalystOut, ForecastCreate, ForecastOut, ForecastResolve, TargetRevisionCreate
from app.services.analyst_tracking import (create_analyst, create_forecast, get_leaderboard, get_target_history,
                                           resolve_forecast, revise_target)

router = APIRouter(prefix="/v1/analysts", tags=["Analyst Intelligence"])


@router.post("", response_model=AnalystOut)
def add_analyst(data: AnalystCreate, db: Session = Depends(get_db)):
    return create_analyst(db, data)


@router.post("/forecasts", response_model=ForecastOut)
def add_forecast(data: ForecastCreate, db: Session = Depends(get_db)):
    try:
        return create_forecast(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/forecasts/{forecast_id}/target", response_model=ForecastOut)
def update_target(forecast_id: int, data: TargetRevisionCreate, db: Session = Depends(get_db)):
    try:
        return revise_target(db, forecast_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/forecasts/{forecast_id}/resolve", response_model=ForecastOut)
def close_forecast(forecast_id: int, data: ForecastResolve, db: Session = Depends(get_db)):
    try:
        return resolve_forecast(db, forecast_id, data.actual_price)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/leaderboard")
def leaderboard(market: str | None = Query(default=None, pattern="^(bist|us_equities|crypto)$"), db: Session = Depends(get_db)):
    return {"market": market or "all", "ranking": get_leaderboard(db, market),
            "note": "Only resolved forecasts are included. Small samples are not statistically reliable."}


@router.get("/forecasts/{forecast_id}/target-history")
def target_history(forecast_id: int, db: Session = Depends(get_db)):
    try:
        revisions = get_target_history(db, forecast_id)
        return [{"old_target_price": r.old_target_price, "new_target_price": r.new_target_price,
                 "changed_at": r.changed_at, "reason": r.reason} for r in revisions]
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
