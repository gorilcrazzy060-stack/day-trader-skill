# Global AI Trading v0.2 — Intelligence package

This update adds source registration, RSS/Atom ingestion, URL safety checks, article deduplication, conservative cross-source corroboration, basic lexical sentiment tagging, and prediction outcome memory.

## Safety boundaries
- This release does not submit, amend, or cancel broker orders.
- `verification_status=corroborated` means matching article titles were seen on multiple registered domains. It is not proof that the underlying claim is true.
- Sentiment is a transparent keyword baseline, not an LLM judgment or a trading signal.
- Prediction outcomes are manually resolved in this version. Do not compare accuracy across tiny samples or different horizons as if they were statistically equivalent.
- RSS providers may impose licensing, attribution, and rate-limit requirements. Register only feeds you are permitted to use.

## New endpoints
- `GET /v1/intelligence/health`
- `POST /v1/intelligence/sources`
- `GET /v1/intelligence/sources`
- `POST /v1/intelligence/news/ingest`
- `POST /v1/intelligence/news/manual`
- `GET /v1/intelligence/news?symbol=AAPL&verification=corroborated`
- `POST /v1/intelligence/predictions`
- `GET /v1/intelligence/predictions`
- `POST /v1/intelligence/predictions/{id}/resolve`
- `GET /v1/intelligence/predictions/stats?market=us_equities&symbol=AAPL`

## Add a source
Use an HTTPS RSS/Atom feed URL you are licensed or otherwise allowed to access:
```json
{
  "name": "Example market feed",
  "url": "https://example.com/markets/rss.xml",
  "trust_weight": 0.7,
  "enabled": true
}
```
Trust weight is an operator-configured prior, not an automatically established measure of truth. Start conservatively and document why a source received its weight.

## Ingest news
```json
{"symbols":["AAPL","MSFT","ASELS"],"max_items_per_source":30}
```
Symbols are attached only when the ticker appears as a distinct token in the headline or summary. This avoids attaching every supplied symbol to every article, but it will miss aliases and company names until a security master is added.

## Create and resolve a prediction
```json
{
  "market":"us_equities", "symbol":"AAPL", "direction":"up",
  "reference_price":270, "target_price":285, "stop_price":262,
  "horizon_hours":72, "confidence":0.62,
  "rationale":"Example test forecast; not a trade instruction."
}
```
Resolve with a subsequently observed price:
```json
{"outcome_price":278,"outcome_at":"2026-11-02T16:00:00Z"}
```

## Database
New tables: `intelligence_sources`, `news_articles`, `predictions`. In development, the existing `Base.metadata.create_all()` startup path creates missing tables. It does not alter existing columns. For an existing production database, back up first and apply `backend/migrations/002_intelligence.sql` once, or convert it into a versioned Alembic migration before deployment.

## Run
```bash
cp .env.example .env
# If already running:
docker compose up --build -d
# Open Swagger:
http://localhost:8000/docs
```

## Current limitations / next engineering steps
- Add a security master for ticker/company aliases and exchange calendars.
- Add robust story clustering (not only exact normalized headline matches).
- Add signed provenance, source audit history, and per-source fetch telemetry.
- Add licensed real-time data adapters before intraday/scalping claims.
- Add automatic market-price resolution with corporate-action adjustment.
- Add proper walk-forward, fee/slippage-aware backtesting before model optimization.
- Add auth, rate limiting, secrets management, Alembic, observability, and backup/restore before public deployment.

## Smoke test performed during packaging
- Python syntax compilation passed.
- Intelligence unit tests passed (RSS/Atom parsing, URL validation, source corroboration rules, stale-news classification, sentiment baseline, and ticker matching).
- SQLAlchemy metadata created all four expected tables in an in-memory SQLite smoke test.
- FastAPI application imported and exposed the intelligence routes when pointed at SQLite for the import check.
- The complete test suite passed in the packaging environment. A live PostgreSQL/Docker integration run and external RSS fetch were not performed here.
