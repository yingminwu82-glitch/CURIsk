"""FastAPI app for the integration gateway (A -> B -> C over HTTP)."""

from __future__ import annotations

import copy
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .clients import GatewayClients, UpstreamError
from .config import GatewaySettings, load_entity_map
from .document_cache import DocumentCache
from .pipeline import RUN_STEP_NAMES, IntegrationPipeline
from .runs import RunStore, new_run_record, now_iso

logger = logging.getLogger("integration.api")

DASHBOARD_ORIGINS = [
    "http://localhost:5173", "http://127.0.0.1:5173",
    "http://localhost:4173", "http://127.0.0.1:4173",
    "http://localhost:8000", "http://127.0.0.1:8000",
]


class CollectRequest(BaseModel):
    c_entity_id: str
    company_name: str | None = None
    run_collection: bool = True


class MatchRequest(BaseModel):
    c_entity_id: str
    company_name: str | None = None
    documents: list[dict[str, Any]] | None = None
    document_ids: list[str] | None = None


class DetectRequest(BaseModel):
    c_entity_id: str | None = None
    documents: list[dict[str, Any]] | None = None
    document_ids: list[str] | None = None
    task_id: str | None = None


class VerifyRequest(BaseModel):
    c_entity_id: str
    company_name: str | None = None
    events: list[dict[str, Any]]
    documents: list[dict[str, Any]] | None = None
    task_id: str | None = None


class RunRequest(BaseModel):
    c_entity_id: str
    company_name: str | None = None
    run_collection: bool = True
    weights: dict[str, float] | None = None


def create_app(
    settings: GatewaySettings | None = None,
    transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    settings = settings or GatewaySettings.from_env()
    clients = GatewayClients(settings, transport=transport)
    pipeline = IntegrationPipeline(settings, clients, DocumentCache(settings.state_dir / "documents.json"))
    run_store = RunStore(settings.state_dir / "runs.json")

    app = FastAPI(title="Fraud Radar 2.0 · Integration Gateway", version="1.1.0")
    app.add_middleware(
        CORSMiddleware, allow_origins=DASHBOARD_ORIGINS, allow_credentials=False,
        allow_methods=["*"], allow_headers=["*"],
    )
    app.state.settings = settings
    app.state.clients = clients
    app.state.pipeline = pipeline
    app.state.run_store = run_store

    @app.exception_handler(ValueError)
    async def _value_error(request: Request, exc: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={
            "status": "failed", "detail": str(exc),
            "error": {"code": "invalid_request", "message": str(exc), "upstream": None, "upstream_status": None},
        })

    @app.exception_handler(UpstreamError)
    async def _upstream_error(request: Request, exc: UpstreamError) -> JSONResponse:
        logger.warning("gateway request %s %s failed: %s (%s)", request.method, request.url.path, exc, exc.code)
        return JSONResponse(status_code=exc.http_status, content={
            "status": "failed",
            "error": {
                "code": exc.code, "message": str(exc),
                "upstream": exc.upstream, "upstream_status": exc.upstream_status,
            },
            "errors": [str(exc)],
        })

    @app.get("/health")
    def health() -> dict:
        probes = {
            "agent1": f"{settings.agent1_url}/health",
            "agent2": f"{settings.agent2_url}/health",
            "member_b": f"{settings.member_b_url}/health",
            "member_c": f"{settings.member_c_url}/api/health",
        }
        with ThreadPoolExecutor(max_workers=len(probes)) as pool:
            futures = {name: pool.submit(clients.probe, url) for name, url in probes.items()}
            upstreams = {name: future.result() for name, future in futures.items()}
        all_ok = all(item["ok"] for item in upstreams.values())
        return {"status": "ok" if all_ok else "degraded", "gateway": "ok", "upstreams": upstreams}

    @app.get("/api/integration/entities")
    def entities() -> list[dict]:
        return load_entity_map(settings.entity_map_path)

    @app.post("/api/integration/collect")
    def collect(body: CollectRequest) -> dict:
        return pipeline.collect(body.c_entity_id, body.company_name, body.run_collection)

    @app.post("/api/integration/match")
    def match(body: MatchRequest) -> dict:
        return pipeline.match(body.c_entity_id, body.company_name, body.documents, body.document_ids)

    @app.post("/api/integration/detect")
    def detect(body: DetectRequest) -> dict:
        return pipeline.detect(body.c_entity_id, body.documents, body.document_ids, body.task_id)

    @app.post("/api/integration/verify")
    def verify(body: VerifyRequest) -> dict:
        return pipeline.verify(
            body.c_entity_id, body.events, body.documents, body.task_id, body.company_name
        )

    @app.post("/api/integration/run")
    def run(body: RunRequest) -> dict:
        return pipeline.run(body.c_entity_id, body.company_name, body.run_collection, body.weights)

    @app.post("/api/integration/runs", status_code=202)
    def start_run(body: RunRequest, response: Response, sync: bool = False) -> dict:
        record = new_run_record(
            entity_id=body.c_entity_id, company_name=body.company_name,
            run_collection=body.run_collection, step_names=RUN_STEP_NAMES,
        )
        run_id = record["run_id"]
        run_store.add(record)

        def on_step(steps_snapshot: list[dict]) -> None:
            run_store.update(run_id, steps=steps_snapshot)

        def execute() -> None:
            try:
                result = pipeline.run(
                    body.c_entity_id, body.company_name, body.run_collection, body.weights,
                    on_step=on_step,
                )
                run_store.update(
                    run_id, status=result["status"], finished_at=now_iso(),
                    steps=result["steps"], result=result,
                    errors=result["errors"], warnings=result["warnings"],
                )
            except Exception as exc:  # never leave a run stuck in "running"
                logger.exception("integration run %s crashed", run_id)
                current = run_store.get(run_id) or {}
                steps = copy.deepcopy(current.get("steps") or [])
                for step in steps:
                    if step["status"] == "running":
                        step["status"] = "failed"
                        step["error"] = "internal gateway error"
                        step["reason"] = "internal gateway error"
                    elif step["status"] == "pending":
                        step["status"] = "skipped"
                        step["reason"] = "skipped because of an internal gateway error"
                run_store.update(
                    run_id, status="failed", finished_at=now_iso(), steps=steps,
                    errors=["internal gateway error"],
                )

        if sync:
            # Serverless functions are frozen once the response is sent, so a
            # background thread would never finish. Callers that cannot rely on
            # background work (e.g. the Vercel deployment) pass `sync=true` and
            # receive the completed run record directly.
            execute()
            response.status_code = 200
        else:
            threading.Thread(target=execute, name=f"integration-{run_id}", daemon=True).start()
        return run_store.get(run_id) or record

    @app.get("/api/integration/runs")
    def list_runs(limit: int = 20) -> dict:
        return {"runs": run_store.list(limit=max(1, min(limit, 30)))}

    @app.get("/api/integration/runs/{run_id}")
    def get_run(run_id: str) -> Any:
        record = run_store.get(run_id)
        if record is None:
            return JSONResponse(status_code=404, content={
                "detail": "run not found",
                "error": {"code": "run_not_found", "message": "run not found", "upstream": None, "upstream_status": None},
            })
        return record

    return app


app = create_app()
