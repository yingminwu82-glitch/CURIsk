from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import Field, model_validator

from shared.common.time import UTCDateTime
from shared.schemas.common import APIModel, ErrorItem, SCHEMA_VERSION


class SourceType(StrEnum):
    NEWS = "news"
    ANNOUNCEMENT = "announcement"
    REGULATOR = "regulator"
    OTHER = "other"


class SourceHealthStatus(StrEnum):
    NEVER = "never"
    HEALTHY = "healthy"
    FAILED = "failed"


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


class RunMode(StrEnum):
    INCREMENTAL = "incremental"
    BACKFILL = "backfill"


class ChangeType(StrEnum):
    NEW = "new"
    UPDATED = "updated"
    WITHDRAWN = "withdrawn"


class AvailabilityStatus(StrEnum):
    ACTIVE = "active"
    INCOMPLETE = "incomplete"
    WITHDRAWN = "withdrawn"


class SourceConfig(APIModel):
    source_id: str = Field(min_length=1)
    source_name: str = Field(min_length=1)
    source_type: SourceType = SourceType.OTHER
    adapter: str = "fixture"
    enabled: bool = True
    schedule_seconds: int = Field(default=3600, ge=1)
    endpoint: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)


class SourceMetadata(APIModel):
    source_id: str
    source_name: str
    source_type: SourceType


class SourceHealth(SourceConfig):
    last_attempt_at: UTCDateTime | None = None
    last_success_at: UTCDateTime | None = None
    health_status: SourceHealthStatus = SourceHealthStatus.NEVER
    consecutive_failures: int = Field(default=0, ge=0)
    last_error: ErrorItem | None = None
    last_document_count: int = Field(default=0, ge=0)


class WatchProfileBase(APIModel):
    label: str = Field(min_length=1)
    company_names: list[str] = Field(default_factory=list)
    stock_codes: list[str] = Field(default_factory=list)
    industry: str | None = None
    keywords_include: list[str] = Field(default_factory=list)
    keywords_exclude: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    schedule_seconds: int = Field(default=3600, ge=1)
    active: bool = True

    @model_validator(mode="after")
    def require_include_signal(self) -> "WatchProfileBase":
        if not (
            self.company_names
            or self.stock_codes
            or self.keywords_include
            or self.industry
        ):
            raise ValueError(
                "A watch profile needs at least one of company_names, stock_codes, "
                "industry, or keywords_include."
            )
        return self


class WatchProfileCreate(WatchProfileBase):
    target_id: str | None = None


class WatchProfile(WatchProfileBase):
    target_id: str
    version: int = Field(default=1, ge=1)
    created_at: UTCDateTime
    updated_at: UTCDateTime


class MonitoringDocument(APIModel):
    schema_version: str = SCHEMA_VERSION
    task_id: str | None = None
    document_id: str
    revision_id: str
    revision_no: int = Field(ge=1)
    source: SourceMetadata
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    published_at: UTCDateTime | None = None
    fetched_at: UTCDateTime
    url: str = Field(min_length=1)
    canonical_url: str = Field(min_length=1)
    source_item_id: str = Field(min_length=1)
    content_hash: str = Field(min_length=1)
    language: str | None = None
    retrieval_target_ids: list[str] = Field(default_factory=list)
    matched_keywords: list[str] = Field(default_factory=list)
    raw_payload: dict[str, Any] | None = None
    availability_status: AvailabilityStatus = AvailabilityStatus.ACTIVE
    created_at: UTCDateTime
    updated_at: UTCDateTime


class DocumentRevision(APIModel):
    revision_id: str
    document_id: str
    revision_no: int = Field(ge=1)
    title: str
    content: str
    published_at: UTCDateTime | None = None
    fetched_at: UTCDateTime
    url: str
    canonical_url: str
    source_item_id: str
    content_hash: str
    raw_payload: dict[str, Any] | None = None
    changed_fields: list[str] = Field(default_factory=list)
    created_at: UTCDateTime


class DocumentChange(APIModel):
    document_id: str
    revision_id: str
    revision_no: int = Field(ge=1)
    source_id: str | None = None
    change_type: ChangeType
    changed_fields: list[str] = Field(default_factory=list)
    previous_revision_id: str | None = None
    detected_at: UTCDateTime


class DocumentList(APIModel):
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: list[MonitoringDocument] = Field(default_factory=list)


class RunCreateRequest(APIModel):
    task_id: str | None = None
    target_ids: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    mode: RunMode = RunMode.INCREMENTAL


class RunCounts(APIModel):
    new_documents: int = 0
    updated_documents: int = 0
    unchanged_documents: int = 0
    failed_sources: int = 0


class SourceRunResult(APIModel):
    source_id: str
    status: Literal["success", "failed"]
    new_documents: int = 0
    updated_documents: int = 0
    unchanged_documents: int = 0
    error: ErrorItem | None = None
    started_at: UTCDateTime | None = None
    finished_at: UTCDateTime | None = None


class MonitoringRun(APIModel):
    run_id: str
    status: RunStatus = RunStatus.QUEUED
    mode: RunMode = RunMode.INCREMENTAL
    target_ids: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    created_at: UTCDateTime
    started_at: UTCDateTime | None = None
    finished_at: UTCDateTime | None = None
    counts: RunCounts = Field(default_factory=RunCounts)
    source_results: list[SourceRunResult] = Field(default_factory=list)
    changes: list[DocumentChange] = Field(default_factory=list)
    errors: list[ErrorItem] = Field(default_factory=list)


class RunList(APIModel):
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: list[MonitoringRun] = Field(default_factory=list)


class CoverageSummary(APIModel):
    generated_at: UTCDateTime
    total_sources: int = Field(ge=0)
    enabled_sources: int = Field(ge=0)
    covered_sources: int = Field(ge=0)
    failed_sources: int = Field(ge=0)
    never_attempted_sources: int = Field(ge=0)
    disabled_sources: int = Field(ge=0)
    coverage_ratio: float = Field(ge=0, le=1)
    sources: list[SourceHealth] = Field(default_factory=list)
