from datetime import datetime, timedelta, timezone
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.db.intelligence_models import Prediction


def create_prediction(db: Session, payload) -> Prediction:
    now = datetime.now(timezone.utc)
    item = Prediction(market=payload.market, symbol=payload.symbol.upper(), direction=payload.direction,
        reference_price=payload.reference_price, target_price=payload.target_price, stop_price=payload.stop_price,
        horizon_hours=payload.horizon_hours, confidence=payload.confidence, rationale=payload.rationale,
        created_at=now, due_at=now + timedelta(hours=payload.horizon_hours), status="open")
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def resolve_prediction(db: Session, item: Prediction, outcome_price: float, outcome_at: datetime) -> Prediction:
    if item.status != "open":
        raise ValueError("Prediction is already resolved")
    if outcome_at.tzinfo is None:
        outcome_at = outcome_at.replace(tzinfo=timezone.utc)
    pct = (outcome_price / item.reference_price - 1) * 100
    if item.direction == "up":
        correct = pct > 0
    elif item.direction == "down":
        correct = pct < 0
    else:
        correct = abs(pct) < 0.25
    item.outcome_price = outcome_price
    item.outcome_at = outcome_at
    item.outcome_return_pct = round(pct, 6)
    item.outcome_correct = correct
    item.status = "resolved"
    db.commit()
    db.refresh(item)
    return item


def prediction_stats(db: Session, market: str | None = None, symbol: str | None = None) -> dict:
    query = select(Prediction).where(Prediction.status == "resolved")
    if market:
        query = query.where(Prediction.market == market)
    if symbol:
        query = query.where(Prediction.symbol == symbol.upper())
    rows = db.scalars(query).all()
    total = len(rows)
    correct = sum(1 for row in rows if row.outcome_correct)
    return {"sample_size": total, "correct": correct, "accuracy_pct": round(correct / total * 100, 2) if total else None,
            "average_return_pct": round(sum(row.outcome_return_pct or 0 for row in rows) / total, 4) if total else None,
            "warning": "Small samples are not statistically reliable; this is directional accuracy, not investment performance."}
