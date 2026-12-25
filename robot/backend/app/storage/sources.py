"""Read adapters for news / analyst / fundamentals data used by the engines.

`BaseSources` serves fundamentals + DEMO data from the document store. `SqlSources` additionally merges the real
rows from the v0.2 SQL tables (news_articles, analyst_forecasts ...). Demo rows are always flagged demo=True.
"""
from __future__ import annotations

import time
import zlib

from app.storage.docstore import DocStore, get_store

DEMO_ANALYSTS = {1: ("DEMO Analist A (uzun, isabetli geçmiş)", 24, 17), 2: ("DEMO Analist B (az tahmin)", 6, 4),
                 3: ("DEMO Analist C (zayıf geçmiş)", 30, 13)}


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
        now = time.time()
        rows = [r for r in self._real_news(since_ts) if al & {s.upper() for s in r.get("symbols", [])}]
        for d in self.store.list("demo_news"):
            if al & {s.upper() for s in d["symbols"]}:
                rows.append({**d, "published_ts": now - d["age_hours"] * 3600, "demo": True})
        return [r for r in rows if r["published_ts"] >= since_ts]

    def recent_news(self, limit: int = 60) -> list[dict]:
        now = time.time()
        rows = self._real_news(now - 72 * 3600)
        for d in self.store.list("demo_news"):
            rows.append({**d, "published_ts": now - d["age_hours"] * 3600, "demo": True})
        rows.sort(key=lambda r: -r["published_ts"])
        return rows[:limit]

    def fundamentals(self, symbol: str) -> dict | None:
        return self.store.get("fundamental", symbol.upper())

    def analyst_forecasts(self, symbol: str) -> list[dict]:
        now = time.time()
        out = [f for f in self._real_forecasts() if f["symbol"].upper() == symbol.upper()]
        for d in self.store.list("demo_forecast"):
            if d["symbol"].upper() == symbol.upper():
                out.append({**d, "published_ts": now - d["age_days"] * 86400, "status": "pending", "demo": True})
        return out

    def analyst_stats(self) -> dict:
        stats = {k: {"name": v[0], "n": v[1], "correct": v[2], "demo": True} for k, v in DEMO_ANALYSTS.items()}
        stats.update({("real", k): v for k, v in self._real_stats().items()})
        return stats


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
                     "published_ts": r.published_at.timestamp(), "url": r.canonical_url, "demo": False} for r in rows]

    def _real_forecasts(self) -> list[dict]:
        from sqlalchemy import select

        from app.db.analyst_models import AnalystForecast

        with self._sf() as db:
            rows = db.scalars(select(AnalystForecast).where(AnalystForecast.status == "pending")).all()
            return [{"analyst_id": ("real", r.analyst_id), "symbol": r.symbol, "target_price": float(r.target_price),
                     "horizon_days": r.horizon_days, "published_ts": r.published_at.timestamp(), "status": r.status, "demo": False} for r in rows]

    def _real_stats(self) -> dict:
        from sqlalchemy import select

        from app.db.analyst_models import Analyst, AnalystForecast

        out: dict = {}
        with self._sf() as db:
            names = {a.id: a.name for a in db.scalars(select(Analyst)).all()}
            for f in db.scalars(select(AnalystForecast).where(AnalystForecast.status == "resolved")).all():
                s = out.setdefault(f.analyst_id, {"name": names.get(f.analyst_id, f"Analist #{f.analyst_id}"), "n": 0, "correct": 0, "demo": False})
                s["n"] += 1
                s["correct"] += 1 if f.directional_correct else 0
            for aid, nm in names.items():
                out.setdefault(aid, {"name": nm, "n": 0, "correct": 0, "demo": False})
        return out


def seed_demo(store: DocStore, markets: dict) -> bool:
    """Seed clearly-labelled DEMO news / analyst targets / fundamentals once, so every engine can be seen working."""
    if store.get("meta", "demo_seeded"):
        return False
    news_templates = [
        ("{n} güçlü bilanço açıkladı, beklentilerin üzerinde kâr (growth, beats)", 0.7, "corroborated", 5, ("reuters.demo", "bloomberg.demo")),
        ("{n} için analistler hedef fiyatı yükseltti: upgrade, strong outlook", 0.6, "corroborated", 14, ("cnbc.demo", "ft.demo")),
        ("{n} hakkında soruşturma iddiası sosyal medyada yayılıyor (investigation, fraud)", -0.7, "unverified", 3, ("rumor.demo",)),
        ("{n} yeni sipariş kazandı, record backlog", 0.5, "corroborated", 9, ("kap.demo", "reuters.demo")),
        ("{n} için kâr uyarısı: misses, warning, cuts guidance", -0.6, "corroborated", 7, ("wsj.demo", "marketwatch.demo")),
    ]
    i = 0
    for m in markets.values():
        for ins in m.instruments:
            if m.asset_class not in ("equity", "crypto"):
                continue
            h = zlib.crc32(ins.symbol.encode())
            # 2-3 demo items per instrument, deterministic
            for k in range(3):
                t = news_templates[(h + k * 2) % len(news_templates)]
                i += 1
                store.put("demo_news", f"dn{i}", {"title": t[0].format(n=ins.name), "domain": t[4][0], "symbols": list(ins.aliases) or [ins.symbol],
                                                   "sentiment_score": t[1], "verification_status": t[2], "trust": 0.7 if t[2] == "corroborated" else 0.3,
                                                   "age_hours": t[3] + (h % 5) + k, "source_name": "DEMO", "url": f"https://demo.invalid/{i}"})
            if m.asset_class == "equity":
                rnd = (h % 100) / 100.0
                store.put("fundamental", ins.symbol.upper(), {
                    "symbol": ins.symbol, "pe": 8 + rnd * 35, "pb": 0.9 + rnd * 7, "ev_ebitda": 6 + rnd * 18, "debt_equity": 0.2 + ((h >> 3) % 100) / 40,
                    "roe": 4 + ((h >> 5) % 100) / 4, "rev_growth": -3 + ((h >> 7) % 100) / 3.5, "net_margin": 2 + ((h >> 9) % 100) / 4.5,
                    "fcf_yield": -1 + ((h >> 11) % 100) / 14, "as_of_ts": time.time() - 30 * 86400, "source": "DEMO (örnek veri, gerçek değil)", "demo": True})
            for a in (1, 2, 3):
                if (h + a) % 3 == 0:
                    rel = (((h >> a) % 300) - 100) / 1000.0  # -10% .. +20%
                    i += 1
                    store.put("demo_forecast", f"df{i}", {"analyst_id": a, "symbol": ins.symbol, "target_rel": rel, "horizon_days": 60, "age_days": 8 + (h % 20), "name": DEMO_ANALYSTS[a][0]})
    store.put("meta", "demo_seeded", {"at": time.time()})
    return True
