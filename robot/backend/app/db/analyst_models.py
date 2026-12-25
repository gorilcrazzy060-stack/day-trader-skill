from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utc_now():
    return datetime.now(timezone.utc)


class Analyst(Base):
    __tablename__ = "analysts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    organization: Mapped[str | None] = mapped_column(String(160))
    profile_url: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AnalystForecast(Base):
    __tablename__ = "analyst_forecasts"
    __table_args__ = (
        Index("ix_forecast_analyst_market", "analyst_id", "market"),
        Index("ix_forecast_symbol_status", "symbol", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    analyst_id: Mapped[int] = mapped_column(ForeignKey("analysts.id"), nullable=False, index=True)
    market: Mapped[str] = mapped_column(String(24), nullable=False)
    symbol: Mapped[str] = mapped_column(String(64), nullable=False)
    currency: Mapped[str] = mapped_column(String(12), default="USD", nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    entry_price: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    target_price: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    horizon_days: Mapped[int] = mapped_column(nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000))
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    actual_price: Mapped[Decimal | None] = mapped_column(Numeric(24, 10))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    directional_correct: Mapped[bool | None] = mapped_column(Boolean)
    target_error_pct: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class AnalystTargetRevision(Base):
    __tablename__ = "analyst_target_revisions"
    __table_args__ = (UniqueConstraint("forecast_id", "changed_at", name="uq_forecast_target_revision_time"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    forecast_id: Mapped[int] = mapped_column(ForeignKey("analyst_forecasts.id"), nullable=False, index=True)
    old_target_price: Mapped[Decimal | None] = mapped_column(Numeric(24, 10))
    new_target_price: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
