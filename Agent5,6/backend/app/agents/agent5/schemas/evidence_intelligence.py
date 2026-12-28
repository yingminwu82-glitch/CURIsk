"""Pydantic schemas for Phase 13B Evidence-to-Risk Intelligence (Agent 5 only).

Additive; separate from the frozen Corporate Risk API Contract v1.0.0 models.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class EvidenceExplainRequest(BaseModel):
    assessment_id: str | None = None
    claim_id: str | None = None


class EvidenceExplanation(BaseModel):
    """Structured evidence narrative. Narrative only — never computes or overrides scores or statuses."""

    claim_summary: str
    chain_of_evidence: list[str] = Field(default_factory=list)
    evidence_interpretation: list[str] = Field(default_factory=list)
    source_independence: list[str] = Field(default_factory=list)
    evidence_gaps_summary: list[str] = Field(default_factory=list)
    open_verification_questions: list[str] = Field(default_factory=list)
    citations: dict[str, list[str]] = Field(
        default_factory=lambda: {"assessment_ids": [], "claim_ids": [], "event_ids": [], "evidence_ids": [], "source_ids": []}
    )

    @field_validator("claim_summary")
    @classmethod
    def _summary_length(cls, v: str) -> str:
        if len(v) > 4000:
            raise ValueError("claim_summary exceeds 4000 characters")
        return v

    @field_validator("chain_of_evidence", "evidence_interpretation", "source_independence", "evidence_gaps_summary", "open_verification_questions")
    @classmethod
    def _list_bounds(cls, v: list[str]) -> list[str]:
        if len(v) > 40:
            raise ValueError("list exceeds 40 items")
        for item in v:
            if len(item) > 2000:
                raise ValueError("list item exceeds 2000 characters")
        return v
