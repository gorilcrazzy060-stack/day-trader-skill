from datetime import datetime, timezone, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.analyst_models import (
    Analyst,
    AnalystForecast,
    AnalystTargetRevision,
)


VALID_MARKETS = {
    "bist",
    "us_equities",
    "crypto",
}


def create_analyst(db: Session, data):
    analyst = Analyst(
        name=data.name,
        organization=data.organization,
        profile_url=(
            str(data.profile_url)
            if data.profile_url else None
        ),
    )

    db.add(analyst)
    db.commit()
    db.refresh(analyst)

    return analyst


def create_forecast(db: Session, data):
    if data.market not in VALID_MARKETS:
        raise ValueError("Unsupported market")

    analyst = db.get(Analyst, data.analyst_id)

    if not analyst:
        raise ValueError("Analyst not found")

    forecast = AnalystForecast(
        analyst_id=data.analyst_id,
        market=data.market,
        symbol=data.symbol.upper(),
        currency=data.currency.upper(),
        published_at=data.published_at,
        entry_price=data.entry_price,
        target_price=data.target_price,
        horizon_days=data.horizon_days,
        source_url=(
            str(data.source_url)
            if data.source_url else None
        ),
        notes=data.notes,
    )

    db.add(forecast)
    db.flush()

    db.add(
        AnalystTargetRevision(
            forecast_id=forecast.id,
            old_target_price=None,
            new_target_price=data.target_price,
            reason="Initial published target",
        )
    )

    db.commit()
    db.refresh(forecast)

    return forecast


def revise_target(db: Session, forecast_id: int, data):
    forecast = db.get(AnalystForecast, forecast_id)

    if not forecast:
        raise ValueError("Forecast not found")

    if forecast.status != "pending":
        raise ValueError(
            "Resolved forecasts cannot be edited"
        )

    old_target = forecast.target_price

    forecast.target_price = data.new_target_price

    revision = AnalystTargetRevision(
        forecast_id=forecast.id,
        old_target_price=old_target,
        new_target_price=data.new_target_price,
        changed_at=datetime.now(timezone.utc),
        reason=data.reason,
    )

    db.add(revision)
    db.commit()
    db.refresh(forecast)

    return forecast


def resolve_forecast(
    db: Session,
    forecast_id: int,
    actual_price: Decimal,
):
    forecast = db.get(AnalystForecast, forecast_id)

    if not forecast:
        raise ValueError("Forecast not found")

    if forecast.status != "pending":
        raise ValueError(
            "Forecast has already been resolved"
        )

    published_at = forecast.published_at

    if published_at.tzinfo is None:
        published_at = published_at.replace(
            tzinfo=timezone.utc
        )

    due_at = published_at + timedelta(
        days=forecast.horizon_days
    )

    now = datetime.now(timezone.utc)

    if now < due_at:
        raise ValueError(
            "Forecast horizon has not ended yet"
        )

    entry = Decimal(forecast.entry_price)
    target = Decimal(forecast.target_price)
    actual = Decimal(actual_price)

    if entry <= 0 or target <= 0 or actual <= 0:
        raise ValueError("Prices must be positive")

    predicted_direction = (
        (target > entry) - (target < entry)
    )

    actual_direction = (
        (actual > entry) - (actual < entry)
    )

    directional_correct = (
        predicted_direction == actual_direction
    )

    target_error_pct = (
        abs(actual - target) / entry
    ) * Decimal("100")

    forecast.actual_price = actual
    forecast.directional_correct = directional_correct
    forecast.target_error_pct = target_error_pct
    forecast.status = "resolved"
    forecast.resolved_at = now

    db.commit()
    db.refresh(forecast)

    return forecast


def get_leaderboard(
    db: Session,
    market: str | None = None,
):
    stmt = select(AnalystForecast).where(
        AnalystForecast.status == "resolved"
    )

    if market:
        if market not in VALID_MARKETS:
            raise ValueError("Unsupported market")

        stmt = stmt.where(
            AnalystForecast.market == market
        )

    forecasts = db.scalars(stmt).all()

    grouped = {}

    for forecast in forecasts:
        grouped.setdefault(
            forecast.analyst_id, []
        ).append(forecast)

    results = []

    for analyst_id, items in grouped.items():
        analyst = db.get(Analyst, analyst_id)

        if not analyst:
            continue

        count = len(items)

        correct = sum(
            1 for item in items
            if item.directional_correct is True
        )

        average_error = (
            sum(
                Decimal(item.target_error_pct)
                for item in items
            ) / Decimal(count)
        )

        results.append({
            "analyst_id": analyst.id,
            "analyst": analyst.name,
            "organization": analyst.organization,
            "market": market or "all",
            "resolved_forecasts": count,
            "directional_accuracy_pct": round(
                correct / count * 100, 2
            ),
            "average_target_error_pct": round(
                float(average_error), 2
            ),
        })

    return sorted(
        results,
        key=lambda item: (
            -item["directional_accuracy_pct"],
            item["average_target_error_pct"],
            -item["resolved_forecasts"],
        ),
    )


def get_target_history(db: Session, forecast_id: int):
    forecast = db.get(
        AnalystForecast,
        forecast_id,
    )

    if not forecast:
        raise ValueError("Forecast not found")

    stmt = (
        select(AnalystTargetRevision)
        .where(
            AnalystTargetRevision.forecast_id == forecast_id
        )
        .order_by(
            AnalystTargetRevision.changed_at.asc()
        )
    )

    return db.scalars(stmt).all()
