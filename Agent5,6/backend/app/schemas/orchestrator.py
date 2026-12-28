"""Pydantic request schemas for the Orchestrator API (Phase 12)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ReviewStatus = Literal["pending", "confirmed", "rejected", "more_evidence_requested", "irrelevant"]
CaseStatus = Literal["open", "in_progress", "pending_review", "resolved", "closed"]


class TaskCreate(BaseModel):
    goal: str = Field(min_length=3, max_length=2000)
    company_name: str | None = None
    entity_id: str | None = None


class ReviewUpdate(BaseModel):
    status: ReviewStatus
    notes: str | None = Field(default=None, max_length=2000)


class CaseUpdate(BaseModel):
    status: CaseStatus | None = None
    owner: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=2000)
    resolution: str | None = Field(default=None, max_length=2000)
