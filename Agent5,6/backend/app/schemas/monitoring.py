"""Request schemas for the monitoring API (Phase 11)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TargetCreate(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    entity_id: str | None = None
    aliases: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    industry: str | None = None


class DocumentMatchUpdate(BaseModel):
    match_status: Literal["matched", "needs_review", "unmatched"]


class AlertStatusUpdate(BaseModel):
    status: Literal["unread", "read", "pending", "closed"]


class RuleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    rule_type: Literal["new_verified_event", "score_increase", "dimension_threshold"]
    threshold: float | None = None


class RuleToggle(BaseModel):
    enabled: bool


class SchedulerStart(BaseModel):
    interval_seconds: int = Field(default=120, ge=10, le=86400)
