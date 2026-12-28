"""Pydantic schemas for Phase 13C Persistent Claim & Temporal Risk Intelligence (Agent 5 only).

Additive; separate from the frozen Corporate Risk API Contract v1.0.0 models.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator


class ClaimSyncRequest(BaseModel):
    entity_id: str = Field(min_length=1, max_length=120)


RESOLUTION_TYPES = ("ISSUE_REMEDIATED", "REGULATORY_MATTER_CLOSED", "CONTRACTUAL_DISPUTE_SETTLED", "INCIDENT_CONTAINED", "FALSE_POSITIVE_CONFIRMED", "OTHER")


class ResolutionCreate(BaseModel):
    """Phase 13D Resolution Management.

    Backward compatible with Phase 13C: ``assessment_id`` (optional, = effective-from assessment) and
    ``resolution_note`` (legacy alias for the reason) are still accepted.
    """

    assessment_id: str | None = Field(default=None, max_length=120)
    resolution_note: str | None = Field(default=None, max_length=2000)
    resolution_type: Literal["ISSUE_REMEDIATED", "REGULATORY_MATTER_CLOSED", "CONTRACTUAL_DISPUTE_SETTLED", "INCIDENT_CONTAINED", "FALSE_POSITIVE_CONFIRMED", "OTHER"] = "OTHER"
    resolution_reason: str | None = Field(default=None, max_length=2000)
    resolution_description: str | None = Field(default=None, max_length=4000)
    verification_notes: str | None = Field(default=None, max_length=4000)
    resolution_date: str | None = Field(default=None, max_length=40)
    evidence_ids: list[str] = Field(default_factory=list)
    recorded_by: str | None = Field(default=None, max_length=120)


class MatchReviewDecision(BaseModel):
    decision: Literal["CONFIRM_MATCH", "KEEP_SEPARATE"]
    reason: str = Field(min_length=3, max_length=2000)
    target_persistent_claim_id: str | None = Field(default=None, max_length=120)
    reviewed_by: str | None = Field(default=None, max_length=120)


class ClaimEvolutionExplainRequest(BaseModel):
    previous_assessment_id: str | None = None
    current_assessment_id: str | None = None
    persistent_claim_id: str | None = None
    assessment_id: str | None = None


class ClaimEvolutionExplanation(BaseModel):
    """Structured claim-evolution narrative. Narrative only — never computes or overrides statuses/scores."""

    summary: str
    claim_changes: list[str] = Field(default_factory=list)
    evidence_evolution: list[str] = Field(default_factory=list)
    risk_score_independence: list[str] = Field(default_factory=list)
    unresolved_or_uncertain: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    citations: dict[str, list[str]] = Field(default_factory=lambda: {
        "persistent_claim_ids": [], "claim_ids": [], "assessment_ids": [], "event_ids": [],
        "evidence_ids": [], "observation_ids": [], "source_ids": [],
    })

    @field_validator("summary")
    @classmethod
    def _summary_length(cls, v: str) -> str:
        if len(v) > 4000:
            raise ValueError("summary exceeds 4000 characters")
        return v

    @field_validator("claim_changes", "evidence_evolution", "risk_score_independence", "unresolved_or_uncertain", "open_questions")
    @classmethod
    def _list_bounds(cls, v: list[str]) -> list[str]:
        if len(v) > 60:
            raise ValueError("list exceeds 60 items")
        for item in v:
            if len(item) > 2500:
                raise ValueError("list item exceeds 2500 characters")
        return v
