from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from datetime import datetime as DateTime
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
import httpx
import re
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.intelligence_models import IntelligenceSource, NewsArticle
from app.intelligence.source_verification import safe_feed_url, canonicalize_url, get_domain, text_hash, assess_verification

POSITIVE = {"beats", "surge", "growth", "profit", "upgrade", "record", "approval", "wins", "strong", "rises", " yükseliş"}
NEGATIVE = {"misses", "plunge", "loss", "downgrade", "fraud", "default", "warning", "falls", "decline", "crash", "investigation", "cuts"}


def score_sentiment(title: str, summary: str) -> tuple[str, float]:
    text = f"{title} {summary}".lower()
    pos = sum(text.count(word) for word in POSITIVE)
    neg = sum(text.count(word) for word in NEGATIVE)
    score = (pos - neg) / max(1, pos + neg)
    label = "positive" if score > 0.15 else "negative" if score < -0.15 else "neutral"
    return label, round(score, 4)


def parse_entry_date(entry) -> datetime:
    for key in ("published", "updated", "created"):
        value = entry.get(key)
        if value:
            try:
                parsed = parsedate_to_datetime(value)
                return parsed.replace(tzinfo=timezone.utc) if parsed.tzinfo is None else parsed.astimezone(timezone.utc)
            except (TypeError, ValueError):
                pass
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key)
        if value:
            return datetime(*value[:6], tzinfo=timezone.utc)
    return datetime.now(timezone.utc)


def match_symbols(title: str, summary: str, candidates: list[str]) -> list[str]:
    text = f" {title} {summary} ".upper()
    return sorted({s.upper() for s in candidates if re.search(rf"(?<![A-Z0-9]){re.escape(s.upper())}(?![A-Z0-9])", text)})


def upsert_article(db: Session, *, source_id: int | None, source_name: str, source_weight: float, url: str,
                   title: str, summary: str, published_at: datetime, symbols: list[str]) -> tuple[NewsArticle, bool]:
    canonical = canonicalize_url(url)
    domain = get_domain(canonical)
    digest = text_hash(title, summary)
    existing = db.scalar(select(NewsArticle).where(NewsArticle.canonical_url == canonical))
    if existing:
        return existing, False
    # Same text from another domain is retained as a separate source record, but linked as corroboration.
    duplicates = db.scalars(select(NewsArticle).where(NewsArticle.content_hash == digest)).all()
    corroborating = sorted({row.domain for row in duplicates if row.domain != domain})
    status, _ = assess_verification(published_at, source_weight, corroborating)
    sentiment, sentiment_score = score_sentiment(title, summary)
    article = NewsArticle(source_id=source_id, source_name=source_name, domain=domain, canonical_url=canonical,
        title=title[:700], summary=summary[:10000], content_hash=digest,
        symbols=match_symbols(title, summary, symbols),
        published_at=published_at, sentiment=sentiment, sentiment_score=sentiment_score,
        verification_status=status, corroborating_domains=corroborating)
    db.add(article)
    db.flush()
    # Update the existing matching story too, so both records show corroboration.
    for row in duplicates:
        row.corroborating_domains = sorted(set(row.corroborating_domains or []) | {domain})
        row.verification_status, _ = assess_verification(row.published_at, source_weight, row.corroborating_domains)
    db.flush()
    return article, True


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_feed_entries(content: bytes, max_items: int):
    root = ET.fromstring(content)
    entries = [node for node in root.iter() if _local_name(node.tag) in {"item", "entry"}]
    parsed = []
    for node in entries[:max_items]:
        values = {}
        link = ""
        for child in list(node):
            key = _local_name(child.tag)
            if key == "link":
                rel = child.attrib.get("rel", "alternate").lower()
                candidate = child.attrib.get("href") or (child.text or "").strip()
                if candidate and rel in {"alternate", ""}:
                    link = candidate
            elif key in {"title", "description", "summary", "content", "pubdate", "published", "updated"}:
                values[key] = " ".join("".join(child.itertext()).split())
        title = values.get("title", "")
        summary = values.get("summary") or values.get("description") or values.get("content") or ""
        date_text = values.get("published") or values.get("updated") or values.get("pubdate") or ""
        published = None
        if date_text:
            try:
                published = parsedate_to_datetime(date_text)
            except (TypeError, ValueError):
                try:
                    published = DateTime.fromisoformat(date_text.replace("Z", "+00:00"))
                except ValueError:
                    published = None
        if published is not None:
            published = published.replace(tzinfo=timezone.utc) if published.tzinfo is None else published.astimezone(timezone.utc)
        parsed.append({"link": link, "title": title, "summary": summary, "published_at": published or datetime.now(timezone.utc)})
    return parsed


async def ingest_enabled_sources(db: Session, symbols: list[str], max_items: int) -> dict:
    sources = db.scalars(select(IntelligenceSource).where(IntelligenceSource.enabled.is_(True))).all()
    added, skipped, errors = 0, 0, []
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=False, headers={"User-Agent": "GlobalAITrading/0.2 (+RSS reader)"}) as client:
        for source in sources:
            try:
                safe_url = safe_feed_url(source.url)
                response = await client.get(safe_url)
                response.raise_for_status()
                entries = parse_feed_entries(response.content, max_items)
                if not entries:
                    raise ValueError("No RSS/Atom entries found")
                for entry in entries:
                    link = entry["link"]
                    title = entry["title"].strip()
                    if not link or not title:
                        skipped += 1
                        continue
                    article, created = upsert_article(db, source_id=source.id, source_name=source.name,
                        source_weight=source.trust_weight, url=link, title=title, summary=entry["summary"],
                        published_at=entry["published_at"], symbols=symbols)
                    added += int(created)
                    skipped += int(not created)
                db.commit()
            except Exception as exc:
                db.rollback()
                errors.append({"source": source.name, "error": str(exc)[:300]})
    return {"sources_checked": len(sources), "added": added, "skipped": skipped, "errors": errors}
