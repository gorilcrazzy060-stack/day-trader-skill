-- Global AI Trading v0.2 intelligence tables (PostgreSQL)
-- For a fresh development database, SQLAlchemy create_all also creates these tables.
-- Apply this migration only if the three tables do not already exist.
CREATE TABLE IF NOT EXISTS intelligence_sources (
    id SERIAL PRIMARY KEY,
    name VARCHAR(160) NOT NULL,
    source_type VARCHAR(24) NOT NULL DEFAULT 'rss',
    url VARCHAR(1000) NOT NULL UNIQUE,
    domain VARCHAR(255) NOT NULL,
    trust_weight DOUBLE PRECISION NOT NULL DEFAULT 0.5,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_intelligence_sources_domain ON intelligence_sources(domain);

CREATE TABLE IF NOT EXISTS news_articles (
    id SERIAL PRIMARY KEY,
    source_id INTEGER REFERENCES intelligence_sources(id),
    source_name VARCHAR(160) NOT NULL,
    domain VARCHAR(255) NOT NULL,
    canonical_url VARCHAR(1500) NOT NULL UNIQUE,
    title VARCHAR(700) NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    content_hash VARCHAR(64) NOT NULL,
    symbols JSON NOT NULL DEFAULT '[]'::json,
    published_at TIMESTAMPTZ NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    sentiment VARCHAR(16) NOT NULL DEFAULT 'neutral',
    sentiment_score DOUBLE PRECISION NOT NULL DEFAULT 0,
    verification_status VARCHAR(24) NOT NULL DEFAULT 'unverified',
    corroborating_domains JSON NOT NULL DEFAULT '[]'::json
);
CREATE INDEX IF NOT EXISTS ix_news_published ON news_articles(published_at);
CREATE INDEX IF NOT EXISTS ix_news_articles_domain ON news_articles(domain);
CREATE INDEX IF NOT EXISTS ix_news_articles_content_hash ON news_articles(content_hash);

CREATE TABLE IF NOT EXISTS predictions (
    id SERIAL PRIMARY KEY,
    market VARCHAR(24) NOT NULL,
    symbol VARCHAR(64) NOT NULL,
    direction VARCHAR(12) NOT NULL,
    reference_price DOUBLE PRECISION NOT NULL,
    target_price DOUBLE PRECISION,
    stop_price DOUBLE PRECISION,
    horizon_hours INTEGER NOT NULL,
    confidence DOUBLE PRECISION NOT NULL,
    rationale TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    due_at TIMESTAMPTZ NOT NULL,
    outcome_price DOUBLE PRECISION,
    outcome_at TIMESTAMPTZ,
    outcome_return_pct DOUBLE PRECISION,
    outcome_correct BOOLEAN,
    status VARCHAR(16) NOT NULL DEFAULT 'open'
);
CREATE INDEX IF NOT EXISTS ix_prediction_symbol_created ON predictions(symbol, created_at);
