from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

from shared.common.time import UTCDateTime, utcnow

SCHEMA_VERSION = "1.0"


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ErrorItem(APIModel):
    code: str
    message: str
    source_id: str | None = None
    retryable: bool = False
    details: dict[str, Any] | None = None


ResponseStatus = Literal["success", "partial", "failed"]
T = TypeVar("T")


class APIResponse(APIModel, Generic[T]):
    """Common envelope used by both Agent APIs and shared batch outputs."""

    schema_version: str = SCHEMA_VERSION
    task_id: str | None = None
    status: ResponseStatus = "success"
    created_at: UTCDateTime = Field(default_factory=utcnow)
    data: T | None = None
    errors: list[ErrorItem] = Field(default_factory=list)
