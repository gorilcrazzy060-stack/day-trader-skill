from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


class SourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    url: HttpUrl
    trust_weight: float = Field(default=0.5, ge=0, le=1)
    enabled: bool = True


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    source_type: str
    url: str
    domain: str
    trust_weight: float
    enabled: bool


class NewsIngestRequest(BaseModel):
    symbols: list[str] = Field(default_factory=list, max_length=50)
    max_items_per_source: int = Field(default=30, ge=1, le=100)

    @field_validator("symbols")
    @classmethod
    def clean_symbols(cls, values):
        return sorted({v.strip().upper() for v in values if v.strip()})


class ManualNewsCreate(BaseModel):
    source_name: str = Field(min_length=2, max_length=160)
    url: HttpUrl
    title: str = Field(min_length=5, max_length=700)
    summary: str = Field(default="", max_length=10000)
    published_at: datetime
    symbols: list[str] = Field(default_factory=list, max_length=50)


class NewsOut(BaseModel):
    id: int
    source_name: str
    domain: str
    canonical_url: str
    title: str
    summary: str
    symbols: list[str]
    published_at: datetime
    ingested_at: datetime
    sentiment: str
    sentiment_score: float
    verification_status: str
    corroborating_domains: list[str]

    model_config = ConfigDict(from_attributes=True)


class PredictionCreate(BaseModel):
    market: str = Field(pattern="^(bist|us_equities|crypto)$")
    symbol: str = Field(min_length=1, max_length=64)
    direction: str = Field(pattern="^(up|down|neutral)$")
    reference_price: float = Field(gt=0)
    target_price: float | None = Field(default=None, gt=0)
    stop_price: float | None = Field(default=None, gt=0)
    horizon_hours: int = Field(ge=1, le=24 * 365)
    confidence: float = Field(ge=0, le=1)
    rationale: str = Field(default="", max_length=10000)


class PredictionResolve(BaseModel):
    outcome_price: float = Field(gt=0)
    outcome_at: datetime


class PredictionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    market: str
    symbol: str
    direction: str
    reference_price: float
    target_price: float | None
    stop_price: float | None
    horizon_hours: int
    confidence: float
    rationale: str
    created_at: datetime
    due_at: datetime
    outcome_price: float | None
    outcome_at: datetime | None
    outcome_return_pct: float | None
    outcome_correct: bool | None
    status: str
