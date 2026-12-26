"""Read adapters for news / analyst / fundamentals data used by the engines.

Yalnız gerçek veri: `BaseSources` elle girilen bilançoyu, `SqlSources` ayrıca SQL tablolarındaki haber ve analist
kayıtlarını verir. Veri yoksa boş döner; o motor karara katılmaz.
"""
from __future__ import annotations

import time

from app.storage.docstore import DocStore, get_store


class BaseSources:
    def __init__(self, store: DocStore | None = None) -> None:
        self.store = store or get_store()

    # -- real data hooks (overridden by SqlSources)
    def _real_news(self, since_ts: float) -> list[dict]:
        return []

    def _real_forecasts(self) -> list[dict]:
        return []

    def _real_stats(self) -> dict:
        return {}

    # -- public API
    def news_articles(self, aliases: list[str], since_ts: float) -> list[dict]:
        al = {a.upper() for a in aliases}
        return [r for r in self._real_news(since_ts) if al & {s.upper() for s in r.get("symbols", [])} and r["published_ts"] >= since_ts]

    def recent_news(self, limit: int = 60) -> list[dict]:
        return sorted(self._real_news(time.time() - 72 * 3600), key=lambda r: -r["published_ts"])[:limit]

    def fundamentals(self, symbol: str) -> dict | None:
        d = self.store.get("fundamental", symbol.upper())
        return None if d and d.get("demo") else d          # eski örnek kayıt silinene kadar da hesaba girmez

    def analyst_forecasts(self, symbol: str) -> list[dict]:
        return [f for f in self._real_forecasts() if f["symbol"].upper() == symbol.upper()]

    def analyst_stats(self) -> dict:
        return {("real", k): v for k, v in self._real_stats().items()}


class SqlSources(BaseSources):
    """Production adapter: reads the real v0.2 tables with SQLAlchemy sessions."""

    def __init__(self, session_factory, store: DocStore | None = None) -> None:
        super().__init__(store)
        self._sf = session_factory

    def _real_news(self, since_ts: float) -> list[dict]:
        from datetime import datetime, timezone

        from sqlalchemy import select

        from app.db.intelligence_models import IntelligenceSource, NewsArticle

        since = datetime.fromtimestamp(since_ts, timezone.utc)
        with self._sf() as db:
            trust = {s.id: s.trust_weight for s in db.scalars(select(IntelligenceSource)).all()}
            rows = db.scalars(select(NewsArticle).where(NewsArticle.published_at >= since).order_by(NewsArticle.published_at.desc()).limit(500)).all()
            return [{"title": r.title, "domain": r.domain, "symbols": list(r.symbols or []), "sentiment_score": r.sentiment_score,
                     "verification_status": r.verification_status, "trust": trust.get(r.source_id, 0.25),
                     "published_ts": r.published_at.timestamp(), "url": r.canonical_url} for r in rows]

    def _real_forecasts(self) -> list[dict]:
        from sqlalchemy import select

        from app.db.analyst_models import AnalystForecast

        with self._sf() as db:
            rows = db.scalars(select(AnalystForecast).where(AnalystForecast.status == "pending")).all()
            return [{"analyst_id": ("real", r.analyst_id), "symbol": r.symbol, "target_price": float(r.target_price),
                     "horizon_days": r.horizon_days, "published_ts": r.published_at.timestamp(), "status": r.status} for r in rows]

    def _real_stats(self) -> dict:
        from sqlalchemy import select

        from app.db.analyst_models import Analyst, AnalystForecast

        out: dict = {}
        with self._sf() as db:
            names = {a.id: a.name for a in db.scalars(select(Analyst)).all()}
            for f in db.scalars(select(AnalystForecast).where(AnalystForecast.status == "resolved")).all():
                s = out.setdefault(f.analyst_id, {"name": names.get(f.analyst_id, f"Analist #{f.analyst_id}"), "n": 0, "correct": 0})
                s["n"] += 1
                s["correct"] += 1 if f.directional_correct else 0
            for aid, nm in names.items():
                out.setdefault(aid, {"name": nm, "n": 0, "correct": 0})
        return out


def purge_demo(store: DocStore) -> int:
    """Eski sürümlerin eklediği örnek (gerçek olmayan) haber, analist ve bilanço kayıtlarını siler; elle girilen bilanço kalır."""
    if not store.get("meta", "demo_seeded"):
        return 0
    n = len(store.list("demo_news")) + len(store.list("demo_forecast"))
    store.replace(["demo_news", "demo_forecast"], [], {})
    for key, d in store.items("fundamental"):
        if d.get("demo"):
            store.delete("fundamental", key)
            n += 1
    store.delete("meta", "demo_seeded")
    return n
