import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from packages.engine import ROLES, Settings
from packages.store import ROOT, Conflict, Store


def build(path=None, clock=True):
    async def worker():
        while True:
            await asyncio.sleep(1)
            try:
                await asyncio.to_thread(app.state.store.change, "tick")
            except Exception:
                logging.error("Simulation suspended")
                app.state.failed = True
                with suppress(Exception):
                    await asyncio.to_thread(app.state.store.change, "failure")
                return

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(path or os.getenv("KISE_DB", ROOT / "data/kise.db"))
        app.state.failed = False
        task = asyncio.create_task(worker()) if clock else None
        yield
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.middleware("http")
    async def protect(request: Request, call_next):
        if request.method == "POST" and (
            request.headers.get("x-kise") != "local"
            or request.headers.get("origin", str(request.base_url).rstrip("/"))
            != str(request.base_url).rstrip("/")
        ):
            return JSONResponse({}, 403)
        res = await call_next(request)
        res.headers.update(
            {
                "Cache-Control": "no-store",
                "Content-Security-Policy": "default-src 'self'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
                "X-Content-Type-Options": "nosniff",
            }
        )
        return res

    @app.exception_handler(RequestValidationError)
    async def invalid(req, exc):
        return JSONResponse(
            {
                "detail": "Parâmetros inválidos. Verifique banca, limites e participantes."
            },
            422,
        )

    @app.exception_handler(Conflict)
    async def conflict(req, exc):
        return JSONResponse({"detail": "Estado alterado. Atualize o painel."}, 409)

    @app.get("/api/state")
    def state(run: int | None = None):
        return app.state.store.snapshot(run) | dict(
            roles=ROLES, failed=app.state.failed, hosting="local"
        )

    @app.get("/api/export/{run}")
    def export(run: int):
        return JSONResponse(
            app.state.store.snapshot(run, True),
            headers={"Content-Disposition": f'attachment; filename="kise-{run}.json"'},
        )

    @app.get("/api/health")
    def health():
        with app.state.store.session() as db:
            db.execute("SELECT max(id) FROM experiments")
        return JSONResponse(
            {"simulation": True, "failed": app.state.failed},
            503 if app.state.failed else 200,
        )

    @app.post("/api/{action}/{expected}")
    def control(
        action: Literal["start", "pause", "resume", "stop"],
        expected: int,
        config: Settings | None = None,
    ):
        if action == "start" and not config:
            raise HTTPException(422)
        if action != "start" and config:
            raise HTTPException(422)
        if app.state.failed and action != "stop":
            raise HTTPException(503, "Reinicie o servidor")
        return {"id": app.state.store.change(action, expected, config)}

    app.mount("/", StaticFiles(directory=ROOT / "apps/dashboard", html=True))
    return app


app = build()
