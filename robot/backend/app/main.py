import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.analyst_routes import router as analyst_router
from app.api.deps import require_user
from app.api.intelligence_routes import router as intelligence_router
from app.api.routes import router
from app.api.terminal_api import build_app as build_terminal_api
from app.core.config import settings
from app.db import analyst_models, intelligence_models  # noqa: F401 - register tables
from app.db.base import Base
from app.db.models import Candle  # noqa: F401
from app.db.session import SessionLocal, engine
from app.services import bootstrap

VERSION = "0.3.0"


class FreshStatic(StaticFiles):
    """Arayüz dosyaları her açılışta sunucuya sorulur (telefonda eski sürüm kalmasın)."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp


@asynccontextmanager
async def lifespan(app: FastAPI):
    # MVP convenience. Use Alembic / migrations/*.sql before production deployments.
    Base.metadata.create_all(bind=engine)
    os.environ.setdefault("DOCSTORE", "sql")  # terminal state lives in the same PostgreSQL database
    bootstrap.startup(sql_session_factory=SessionLocal)
    yield
    bootstrap.shutdown()


app = FastAPI(title=settings.app_name, version=VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["*"],
)

# v0.1 market data (public) + v0.2 intelligence / analyst routers (now behind login)
app.include_router(router)
from app.routers.market_data import router as market_data_router  # noqa: E402

app.include_router(market_data_router)
from app.routers.ai_intelligence import router as ai_router  # noqa: E402
from app.routers.opportunities import router as opp_router  # noqa: E402
from app.routers.risk import router as risk_router  # noqa: E402
from app.routers.portfolio import router as portfolio_router  # noqa: E402

for _r in (ai_router, opp_router, risk_router, portfolio_router):
    app.include_router(_r)
app.include_router(intelligence_router, dependencies=[Depends(require_user)])
app.include_router(analyst_router, dependencies=[Depends(require_user)])

# v0.3 trading terminal: JSON API + web dashboard
app.mount("/v1/terminal", build_terminal_api())
app.mount("/app", FreshStatic(directory=str(Path(__file__).parent / "static"), html=True), name="dashboard")


@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/app/")
