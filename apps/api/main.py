import asyncio
import base64
import logging
import os
from contextlib import asynccontextmanager, suppress
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from packages.assistant import AssistantError, LocalResearchAssistant
from packages.datasets import DatasetImport, DatasetStore
from packages.engine import ROLES, Settings
from packages.orchestration import JobRequest, JobStore
from packages.research import ExperimentSpec, ResearchStore
from packages.store import ROOT, Conflict, Store


class AssistantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    task: Literal[
        "summarize_literature",
        "formulate_hypothesis",
        "explain_report",
        "review_report",
    ]
    content: str = Field(default="", max_length=12_000)
    experiment_id: str | None = Field(default=None, max_length=128)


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
        app.state.datasets = DatasetStore(
            path or os.getenv("KISE_DB", ROOT / "data/kise.db")
        )
        app.state.research = ResearchStore(
            path or os.getenv("KISE_DB", ROOT / "data/kise.db")
        )
        app.state.jobs = JobStore(path or os.getenv("KISE_DB", ROOT / "data/kise.db"))
        app.state.assistant = LocalResearchAssistant()
        app.state.failed = False
        task = asyncio.create_task(worker()) if clock else None
        yield
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        await asyncio.to_thread(app.state.jobs.shutdown)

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
            roles=ROLES, failed=app.state.failed
        )

    @app.get("/api/export/{run}")
    def export(run: int):
        return JSONResponse(
            app.state.store.snapshot(run, True),
            headers={"Content-Disposition": f'attachment; filename="kise-{run}.json"'},
        )

    @app.get("/api/datasets")
    def datasets():
        return {"datasets": app.state.datasets.list()}

    @app.get("/api/datasets/{dataset_id}")
    def dataset(dataset_id: str):
        try:
            return app.state.datasets.snapshot(dataset_id)
        except KeyError:
            raise HTTPException(404, "Dataset não encontrado")

    @app.post("/api/datasets/import")
    def import_dataset(spec: DatasetImport):
        try:
            return app.state.datasets.import_csv(spec)
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    @app.post("/api/datasets/demo")
    def import_demo_dataset():
        fixture = ROOT / "fixtures/synthetic/demo-dataset.csv"
        try:
            content = fixture.read_bytes()
        except OSError as exc:
            logging.exception("Bundled demo dataset is unavailable")
            raise HTTPException(
                500, "Dataset sintético de demonstração indisponível"
            ) from exc
        try:
            return app.state.datasets.import_csv(
                DatasetImport(
                    filename=fixture.name,
                    content_base64=base64.b64encode(content).decode("ascii"),
                    source_name="Fixture sintética determinística do Kise Market Lab",
                    source_kind="synthetic",
                    source_reference="Bundled fixture: fixtures/synthetic/demo-dataset.csv",
                    usage_rights="Gerado deterministicamente pelo projeto; uso para demonstração local.",
                    instrument="EUR/USD",
                    market_type="synthetic",
                    timezone="UTC",
                )
            )
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/hypotheses")
    def hypotheses():
        return {"hypotheses": app.state.research.hypotheses()}

    @app.get("/api/experiments")
    def experiments():
        return {"experiments": app.state.research.list()}

    @app.get("/api/experiments/{experiment_id}")
    def experiment(experiment_id: str):
        try:
            return app.state.research.snapshot(experiment_id)
        except KeyError:
            raise HTTPException(404, "Experimento não encontrado")

    @app.post("/api/experiments/run")
    def run_experiment(spec: ExperimentSpec):
        try:
            return app.state.research.run(spec)
        except KeyError as exc:
            raise HTTPException(404, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    @app.get("/api/jobs")
    def jobs():
        return {"jobs": app.state.jobs.list()}

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str):
        try:
            return app.state.jobs.snapshot(job_id)
        except KeyError:
            raise HTTPException(404, "Job não encontrado")

    @app.post("/api/jobs")
    def start_job(request: JobRequest):
        try:
            return app.state.jobs.create(request.spec)
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: str):
        try:
            return app.state.jobs.cancel(job_id)
        except KeyError:
            raise HTTPException(404, "Job não encontrado")

    @app.post("/api/jobs/{job_id}/retry")
    def retry_job(job_id: str):
        try:
            return app.state.jobs.retry(job_id)
        except KeyError:
            raise HTTPException(404, "Job não encontrado")
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/assistant/status")
    def assistant_status():
        return app.state.assistant.status().__dict__

    @app.post("/api/assistant")
    def assist(request: AssistantRequest):
        report = None
        if request.experiment_id:
            try:
                report = app.state.research.snapshot(request.experiment_id)["report"]
            except KeyError:
                raise HTTPException(404, "Experimento não encontrado")
        if request.task in ("explain_report", "review_report") and report is None:
            raise HTTPException(
                422, "Esta tarefa exige experiment_id com relatório persistido"
            )
        try:
            return app.state.assistant.respond(request.task, request.content, report)
        except AssistantError as exc:
            raise HTTPException(503, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))

    @app.get("/api/health")
    def health():
        with app.state.store.session() as db:
            db.execute("SELECT max(id) FROM simulation_experiments")
        return JSONResponse(
            {
                "simulation": True,
                "source_kind": "synthetic",
                "authorized_historical": False,
                "failed": app.state.failed,
            },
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
