from __future__ import annotations

import logging
import os
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from shared.common.errors import ServiceError
from shared.schemas.common import APIResponse, ErrorItem

logger = logging.getLogger(__name__)

DEFAULT_DASHBOARD_ORIGINS = [
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:4173",
    "http://localhost:4173",
]


def add_dashboard_cors(app: FastAPI) -> None:
    """Allow the standalone Member A dashboard to call the agent APIs."""
    configured = os.getenv("AGENT_DASHBOARD_ORIGINS")
    if configured:
        origins = [
            item.strip()
            for item in configured.split(",")
            if item.strip()
        ]
        origin_regex = None
    else:
        origins = list(DEFAULT_DASHBOARD_ORIGINS)
        # Vite moves to the next available port (for example, 5174) when 5173
        # is already occupied. Keep local dashboard integration working then.
        origin_regex = r"^https?://(?:localhost|127\.0\.0\.1)(?::\d+)?$"
    if "*" in origins:
        origins = ["*"]
        origin_regex = None
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_origin_regex=origin_regex,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )


def success_envelope(
    data: Any,
    *,
    task_id: str | None = None,
    status: str = "success",
) -> APIResponse[Any]:
    return APIResponse[Any](task_id=task_id, status=status, data=data)


def error_envelope(
    *,
    code: str,
    message: str,
    source_id: str | None = None,
    retryable: bool = False,
    details: dict[str, Any] | None = None,
) -> APIResponse[Any]:
    return APIResponse[Any](
        status="failed",
        data=None,
        errors=[
            ErrorItem(
                code=code,
                message=message,
                source_id=source_id,
                retryable=retryable,
                details=details,
            )
        ],
    )


def _json_error(status_code: int, error: APIResponse[Any]) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=error.model_dump(mode="json"),
    )


def install_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ServiceError)
    async def handle_service_error(_: Request, exc: ServiceError) -> JSONResponse:
        return _json_error(
            exc.http_status,
            error_envelope(code=exc.code, message=exc.message),
        )

    @app.exception_handler(HTTPException)
    async def handle_http_error(_: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict):
            message = str(detail.get("message", detail))
        else:
            message = str(detail)
        return _json_error(
            exc.status_code,
            error_envelope(
                code=f"http_{exc.status_code}",
                message=message,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        safe_errors = [
            {
                "loc": list(item.get("loc", [])),
                "msg": item.get("msg", "invalid value"),
                "type": item.get("type", "validation_error"),
            }
            for item in exc.errors()
        ]
        first = safe_errors[0]["msg"] if safe_errors else "invalid request"
        return _json_error(
            422,
            error_envelope(
                code="validation_error",
                message=first,
                details={"errors": safe_errors},
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API error", exc_info=exc)
        return _json_error(
            500,
            error_envelope(
                code="internal_error",
                message="Internal server error",
            ),
        )
