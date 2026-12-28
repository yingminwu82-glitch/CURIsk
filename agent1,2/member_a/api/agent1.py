from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import BackgroundTasks, Depends, FastAPI, Query, Request
from fastapi.responses import RedirectResponse, Response

from member_a.agents.information_monitoring.factory import build_default_service
from member_a.agents.information_monitoring.service import MonitoringService
from shared.common.http import (
    add_dashboard_cors,
    install_exception_handlers,
    success_envelope,
)
from shared.schemas.common import APIResponse
from shared.schemas.monitoring import (
    CoverageSummary,
    DocumentList,
    DocumentRevision,
    MonitoringDocument,
    MonitoringRun,
    RunCreateRequest,
    RunList,
    SourceHealth,
    WatchProfile,
    WatchProfileCreate,
)


def get_service(request: Request) -> MonitoringService:
    return request.app.state.service


def create_app(service: MonitoringService | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        created = False
        if getattr(app.state, "service", None) is None:
            app.state.service = build_default_service()
            created = True
        yield
        if created:
            app.state.service.close()

    app = FastAPI(
        title="Fraud Radar 2.0 · Agent 1 · Information Monitoring",
        version="1.0.0",
        description=(
            "Collects news, announcements, and regulatory documents; "
            "normalizes them; detects new and changed documents; and tracks source health."
        ),
        lifespan=lifespan,
    )
    install_exception_handlers(app)
    add_dashboard_cors(app)
    if service is not None:
        app.state.service = service

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        """Send browser visitors to the interactive Swagger UI."""
        return RedirectResponse(url="/docs", status_code=307)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon() -> Response:
        return Response(status_code=204)

    @app.get("/health", response_model=APIResponse[dict[str, str]])
    def health() -> APIResponse[Any]:
        return success_envelope(
            {"status": "ok", "service": "agent1", "schema_version": "1.0"}
        )

    @app.post(
        "/api/v1/monitoring/targets",
        response_model=APIResponse[WatchProfile],
        summary="Create or update a watch profile",
    )
    def upsert_target(
        body: WatchProfileCreate,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        profile = svc.upsert_target(body)
        return success_envelope(profile)

    @app.get(
        "/api/v1/monitoring/targets",
        response_model=APIResponse[list[WatchProfile]],
    )
    def list_targets(
        active_only: bool = False,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.list_targets(active_only=active_only))

    @app.get(
        "/api/v1/monitoring/targets/{target_id}",
        response_model=APIResponse[WatchProfile],
    )
    def get_target(
        target_id: str,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.get_target(target_id))

    @app.post(
        "/api/v1/monitoring/runs",
        response_model=APIResponse[MonitoringRun],
        status_code=202,
        summary="Queue an incremental or backfill monitoring run",
    )
    def create_run(
        body: RunCreateRequest,
        background_tasks: BackgroundTasks,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        run = svc.create_run(
            target_ids=body.target_ids,
            source_ids=body.source_ids,
            mode=body.mode,
        )
        background_tasks.add_task(svc.execute_run, run.run_id)
        return success_envelope(run, task_id=body.task_id)

    @app.get(
        "/api/v1/monitoring/runs",
        response_model=APIResponse[RunList],
        summary="List recent monitoring runs for the activity timeline",
    )
    def list_runs(
        limit: int = Query(default=50, ge=1, le=200),
        offset: int = Query(default=0, ge=0),
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        items, total = svc.list_runs(limit=limit, offset=offset)
        return success_envelope(
            RunList(total=total, limit=limit, offset=offset, items=items)
        )

    @app.get(
        "/api/v1/monitoring/runs/{run_id}",
        response_model=APIResponse[MonitoringRun],
    )
    def get_run(
        run_id: str,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.get_run(run_id))

    @app.get(
        "/api/v1/documents",
        response_model=APIResponse[DocumentList],
    )
    def list_documents(
        target_id: str | None = None,
        source_id: str | None = None,
        limit: int = Query(default=50, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        items, total = svc.list_documents(
            target_id=target_id,
            source_id=source_id,
            limit=limit,
            offset=offset,
        )
        return success_envelope(
            DocumentList(total=total, limit=limit, offset=offset, items=items)
        )

    @app.get(
        "/api/v1/documents/{document_id}",
        response_model=APIResponse[MonitoringDocument],
    )
    def get_document(
        document_id: str,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.get_document(document_id))

    @app.get(
        "/api/v1/documents/{document_id}/revisions",
        response_model=APIResponse[list[DocumentRevision]],
    )
    def list_document_revisions(
        document_id: str,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.list_document_revisions(document_id))

    @app.get(
        "/api/v1/sources",
        response_model=APIResponse[list[SourceHealth]],
    )
    def list_sources(
        enabled_only: bool = False,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.list_sources(enabled_only=enabled_only))

    @app.get(
        "/api/v1/sources/{source_id}",
        response_model=APIResponse[SourceHealth],
    )
    def get_source(
        source_id: str,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.get_source(source_id))

    @app.get(
        "/api/v1/sources/{source_id}/health",
        response_model=APIResponse[SourceHealth],
    )
    def get_source_health(
        source_id: str,
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.get_source(source_id))

    @app.get(
        "/api/v1/coverage",
        response_model=APIResponse[CoverageSummary],
    )
    def get_coverage(
        svc: MonitoringService = Depends(get_service),
    ) -> APIResponse[Any]:
        return success_envelope(svc.coverage())

    return app


app = create_app()
