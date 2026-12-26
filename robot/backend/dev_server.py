"""Lightweight single-process server (no PostgreSQL, no FastAPI): terminal API + dashboard.

    DATA_MODE=simulated python dev_server.py        # offline demo with simulated data
    python dev_server.py                            # live feeds when reachable, simulated fallback

State is kept in terminal_state.db (SQLite). The full stack (FastAPI + PostgreSQL) is started with docker compose.
"""
import os
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.responses import RedirectResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles


class FreshStatic(StaticFiles):
    """Arayüz dosyaları her açılışta sunucuya sorulur (telefonda eski sürüm kalmasın)."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache, must-revalidate"
        return resp

from app.api.terminal_api import build_app
from app.services import bootstrap


async def root(request):
    return RedirectResponse("/app/")


@asynccontextmanager
async def lifespan(app):
    bootstrap.startup()
    yield
    bootstrap.shutdown()


def make_app() -> Starlette:
    static = Path(__file__).parent / "app" / "static"
    app = Starlette(routes=[Route("/", root), Mount("/v1/terminal", build_app()), Mount("/app", FreshStatic(directory=str(static), html=True))],
                    lifespan=lifespan)
    return app


app = make_app()

def lan_urls(port: str) -> list[str]:
    import socket
    ips: list[str] = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); ips.append(s.getsockname()[0]); s.close()
    except Exception:
        pass
    try:
        ips += [i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)]
    except Exception:
        pass
    seen: list[str] = []
    for i in ips:
        if not i.startswith(("127.", "169.254.")) and i not in seen:
            seen.append(i)
    return [f"http://{i}:{port}/app/" for i in seen]


if __name__ == "__main__":
    if os.environ.get("HOST") == "0.0.0.0":
        print("\n  TELEFONDA AC (ayni Wi-Fi):")
        for u in lan_urls(os.environ.get("PORT", "8000")):
            print("     " + u)
        print()
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", "8000")))
