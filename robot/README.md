# Global AI Trading Core v0.1

A starter backend for a multi-market trading research platform. This first module focuses on normalized market data ingestion and safe API foundations. It does **not** place orders or provide investment advice.

**Yeni:** 3D Çalışma Masası (`#/masa3d`), bkz. [README-v0.27-calisma-masasi.md](README-v0.27-calisma-masasi.md).

## Included
- FastAPI service
- PostgreSQL persistence via SQLAlchemy
- CCXT public market-data adapter (Binance spot OHLCV)
- Provider interfaces and explicit `not_configured` status for BIST/US equities
- OHLCV normalization and basic data-quality validation
- REST endpoints for health, supported markets, and candle history
- Docker Compose for local development and cloud portability

## Important market-data limitations
- Crypto adapter uses public Binance market data through CCXT. Availability, symbol formats, rate limits and exchange rules can change.
- BIST and US equity adapters are deliberately not wired to an unlicensed/free feed. Choose a licensed provider and implement its adapter before relying on those prices.
- This starter uses OHLCV candles, not tick/order-book data. Scalping needs low-latency, exchange/broker-grade feeds and careful execution-cost modelling.

## Quick start
1. Install Docker Desktop / Docker Engine with the Compose plugin.
2. Copy `.env.example` to `.env`.
3. Start services:
   ```bash
   docker compose up --build
   ```
4. Open API docs at `http://localhost:8000/docs`.
5. Check health: `GET http://localhost:8000/health`.
6. Check markets: `GET http://localhost:8000/v1/markets`.
7. Fetch Binance candles: `POST http://localhost:8000/v1/market-data/fetch` with:
   ```json
   {"market":"crypto","symbol":"BTC/USDT","timeframe":"1m","limit":100}
   ```
8. Read saved candles: `GET http://localhost:8000/v1/market-data/candles?market=crypto&symbol=BTC%2FUSDT&timeframe=1m&limit=100`.

## Run without Docker
Requires Python 3.11+ and PostgreSQL 16+.
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Set DATABASE_URL in environment, then:
uvicorn app.main:app --reload
```

## Environment
See `.env.example`. Never commit real credentials. Public crypto market data does not require an API key. Do not add broker trading keys to this first module.

## Next milestones
1. Add a licensed BIST data adapter.
2. Add a licensed US equities data adapter.
3. Add market calendars, exchange timezone handling and symbol master data.
4. Add backtesting with fees, spread, slippage and survivorship-bias controls.
5. Add paper trading and a separately permissioned execution service.

## Safety defaults
This service is read-only. There is no order-placement endpoint, broker secret, or automatic trading code in v0.1. Keep it that way until data licensing, backtesting, paper trading, authentication, audit logs, and risk controls are implemented and reviewed.

## v0.2 Intelligence package
See `README-v0.2-addendum.md` for new intelligence endpoints, source registration, news ingestion, prediction memory, migration notes, and safety limitations.

## v0.10 · DJ Ajanları
DJ Stüdyosu (80 ajan) ve DJ yayın ekibi (8 ajan) eklendi: see `README-v0.10-dj-ajanlari.md`.
