from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class AnalystCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    organization: str | None = Field(default=None, max_length=160)
    profile_url: HttpUrl | None = None


class ForecastCreate(BaseModel):
    analyst_id: int = Field(gt=0)
    market: str = Field(pattern="^(bist|us_equities|crypto)$")
    symbol: str = Field(min_length=1, max_length=64)
    currency: str = Field(default="USD", max_length=12)
    published_at: datetime
    entry_price: Decimal = Field(gt=0)
    target_price: Decimal = Field(gt=0)
    horizon_days: int = Field(ge=1, le=3650)
    source_url: HttpUrl | None = None
    notes: str | None = None

    @field_validator("published_at")
    @classmethod
    def validate_publication_date(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("published_at must include a timezone")
        if value > datetime.now(timezone.utc):
            raise ValueError("Publication date cannot be in the future")
        return value


class TargetRevisionCreate(BaseModel):
    new_target_price: Decimal = Field(gt=0)
    reason: str | None = None


class ForecastResolve(BaseModel):
    actual_price: Decimal = Field(gt=0)


class AnalystOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    organization: str | None


class ForecastOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    analyst_id: int
    market: str
    symbol: str
    currency: str
    published_at: datetime
    entry_price: Decimal
    target_price: Decimal
    horizon_days: int
    status: str
    actual_price: Decimal | None
    directional_correct: bool | None
    target_error_pct: Decimal | None
