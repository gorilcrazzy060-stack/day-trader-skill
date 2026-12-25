from datetime import datetime, timezone
from urllib.parse import urlsplit
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, desc
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.db.intelligence_models import IntelligenceSource, NewsArticle, Prediction
from app.schemas.intelligence import SourceCreate, SourceOut, NewsIngestRequest, ManualNewsCreate, NewsOut, PredictionCreate, PredictionResolve, PredictionOut
from app.intelligence.source_verification import canonicalize_url, get_domain
from app.intelligence.news_intelligence import ingest_enabled_sources, upsert_article
from app.learning.prediction_memory import create_prediction, resolve_prediction, prediction_stats

router = APIRouter(prefix="/v1/intelligence", tags=["intelligence"])


@router.get("/health")
def intelligence_health():
    return {"module": "intelligence", "status": "ready", "execution_mode": "approval_required", "live_order_execution": False}


@router.post("/sources", response_model=SourceOut, status_code=201)
def create_source(payload: SourceCreate, db: Session = Depends(get_db)):
    try:
        url = canonicalize_url(str(payload.url))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    existing = db.scalar(select(IntelligenceSource).where(IntelligenceSource.url == url))
    if existing:
        raise HTTPException(409, "Source URL already exists")
    item = IntelligenceSource(name=payload.name, url=url, domain=get_domain(url), trust_weight=payload.trust_weight, enabled=payload.enabled)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.get("/sources", response_model=list[SourceOut])
def list_sources(db: Session = Depends(get_db)):
    return db.scalars(select(IntelligenceSource).order_by(IntelligenceSource.name)).all()


@router.post("/news/ingest")
async def ingest_news(payload: NewsIngestRequest, db: Session = Depends(get_db)):
    return await ingest_enabled_sources(db, payload.symbols, payload.max_items_per_source)


@router.post("/news/manual", response_model=NewsOut, status_code=201)
def add_manual_news(payload: ManualNewsCreate, db: Session = Depends(get_db)):
    try:
        item, created = upsert_article(db, source_id=None, source_name=payload.source_name,
            source_weight=0.25, url=str(payload.url), title=payload.title, summary=payload.summary,
            published_at=payload.published_at, symbols=payload.symbols)
        if not created:
            raise HTTPException(409, "This article URL has already been stored")
        db.commit()
        db.refresh(item)
        return item
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc


@router.get("/news", response_model=list[NewsOut])
def list_news(symbol: str | None = None, verification: str | None = None,
              limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db)):
    query = select(NewsArticle).order_by(desc(NewsArticle.published_at)).limit(limit)
    rows = db.scalars(query).all()
    if symbol:
        rows = [r for r in rows if symbol.upper() in (r.symbols or [])]
    if verification:
        rows = [r for r in rows if r.verification_status == verification]
    return rows


@router.post("/predictions", response_model=PredictionOut, status_code=201)
def add_prediction(payload: PredictionCreate, db: Session = Depends(get_db)):
    return create_prediction(db, payload)


@router.post("/predictions/{prediction_id}/resolve", response_model=PredictionOut)
def resolve_one(prediction_id: int, payload: PredictionResolve, db: Session = Depends(get_db)):
    item = db.get(Prediction, prediction_id)
    if not item:
        raise HTTPException(404, "Prediction not found")
    try:
        return resolve_prediction(db, item, payload.outcome_price, payload.outcome_at)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/predictions/stats")
def get_prediction_stats(market: str | None = None, symbol: str | None = None, db: Session = Depends(get_db)):
    return prediction_stats(db, market, symbol)


@router.get("/predictions", response_model=list[PredictionOut])
def list_predictions(status: str | None = None, symbol: str | None = None,
                     limit: int = Query(default=100, ge=1, le=500), db: Session = Depends(get_db)):
    query = select(Prediction).order_by(desc(Prediction.created_at)).limit(limit)
    rows = db.scalars(query).all()
    if status:
        rows = [r for r in rows if r.status == status]
    if symbol:
        rows = [r for r in rows if r.symbol == symbol.upper()]
    return rows
