"""Pydantic schemas for Phase 13A Risk Change Intelligence (Agent 5 only).

These are additive, separate from the frozen Corporate Risk API Contract v1.0.0
models in ``app.agents.agent5.schemas.corporate``.
"""
from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class ChangeExplainRequest(BaseModel):
    previous_snapshot_id: str | None = None
    current_snapshot_id: str | None = None


class RiskChangeExplanation(BaseModel):
    """Structured narrative for a risk change. Narrative only — never computes or overrides scores."""

    executive_summary: str
    what_changed: list[str] = Field(default_factory=list)
    why_it_changed: list[str] = Field(default_factory=list)
    key_risk_drivers: list[str] = Field(default_factory=list)
    evidence_supporting_change: list[str] = Field(default_factory=list)
    positive_developments: list[str] = Field(default_factory=list)
    data_quality_and_limitations: list[str] = Field(default_factory=list)
    recommended_investigation: list[str] = Field(default_factory=list)
    citations: dict[str, list[str]] = Field(
        default_factory=lambda: {"snapshot_ids": [], "event_ids": [], "evidence_ids": []}
    )

    @field_validator("executive_summary")
    @classmethod
    def _summary_length(cls, v: str) -> str:
        if len(v) > 4000:
            raise ValueError("executive_summary exceeds 4000 characters")
        return v

    @field_validator(
        "what_changed", "why_it_changed", "key_risk_drivers", "evidence_supporting_change",
        "positive_developments", "data_quality_and_limitations", "recommended_investigation",
    )
    @classmethod
    def _list_bounds(cls, v: list[str]) -> list[str]:
        if len(v) > 40:
            raise ValueError("list exceeds 40 items")
        for item in v:
            if len(item) > 2000:
                raise ValueError("list item exceeds 2000 characters")
        return v
