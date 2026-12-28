"""Pydantic schemas for the corporate risk assessment agent (corporate_risk_v1).

Aligned to the frozen unified contract in the task book ("七、统一 Schema +
Mock Data"): Agent 3 emits events keyed by ``entity_id``; Agent 4 emits evidence
with a four-state ``verification_status``; Agent 5 emits ``risk_score``,
``risk_level``, ``dimension_scores`` and ``evidence_confidence``; every output
carries the envelope fields ``schema_version``, ``task_id``, ``status``,
``created_at`` and ``errors``.

These schemas are separate from ``app.schemas.risk`` (transaction_fraud_v1).
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = "1.0"

# Verification states defined by the task book (Agent 4).
VERIFICATION_STATUSES = Literal["verified", "partially_supported", "pending", "contradicted"]


# --- Agent 3 input contract ------------------------------------------------
class RiskEventInput(BaseModel):
    event_id: str = Field(min_length=1, max_length=120)
    entity_id: str = Field(min_length=1, max_length=120)
    event_type: str = Field(min_length=1, max_length=80)
    event_time: datetime
    description: str | None = None
    event_cluster_id: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    structured_attributes: dict[str, Any] = Field(default_factory=dict)


# --- Agent 4 input contract ------------------------------------------------
class EvidenceInput(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=120)
    event_id: str = Field(min_length=1, max_length=120)
    source_url: str = Field(min_length=1, max_length=2048)
    verification_status: VERIFICATION_STATUSES
    source_reliability: float = Field(ge=0, le=1)
    published_at: datetime
    verified_at: datetime | None = None
    contradiction_group_id: str | None = None
    verification_notes: str | None = None


# --- Internal normalized records -------------------------------------------
class CorporateEvent(RiskEventInput):
    dimension_id: str | None = None


class EvidenceRecord(EvidenceInput):
    dimension_id: str | None = None


# --- Scoring engine output --------------------------------------------------
class DimensionScoreResult(BaseModel):
    dimension_id: str
    dimension_name: str
    score: float | None
    weight: float
    effective_weight: float | None
    weighted_contribution: float | None
    status: Literal["available", "unavailable"]


class CorporateScoreResult(BaseModel):
    model_version: str
    risk_score: float | None
    risk_level: str
    dimension_scores: list[DimensionScoreResult]
    missing_dimensions: list[str]
    weight_coverage: float
    completeness_status: Literal["COMPLETE", "PARTIAL", "EMPTY"]


# --- Evidence confidence engine output --------------------------------------
class EvidenceConfidenceResult(BaseModel):
    confidence_score: float
    confidence_level: str
    verified_count: int
    unverified_count: int
    contradictory_count: int
    missing_dimensions: list[str]
    covered_dimensions: list[str]
    coverage_ratio: float
    source_reliability_mean: float
    freshness_days_mean: float | None
    human_review_flags: list[str]


# --- Assessment request -----------------------------------------------------
class AssessRequest(BaseModel):
    weights: dict[str, float]
    dimension_scores: dict[str, float | None] = Field(default_factory=dict)


# --- Agent 6 output contract ------------------------------------------------
class CorporateAssessmentResponse(BaseModel):
    # envelope (task book §149)
    schema_version: str
    task_id: str | None = None
    status: str
    created_at: datetime
    errors: list[str] = Field(default_factory=list)

    entity_id: str
    model_version: str
    assessment_id: str | None

    # risk core fields (task book §146)
    risk_score: float | None
    risk_level: str
    dimension_scores: list[DimensionScoreResult]
    evidence_confidence: EvidenceConfidenceResult

    completeness_status: str
    missing_dimensions: list[str]
    weight_coverage: float
    events: list[CorporateEvent]
    report: dict


class AssessmentSnapshotRead(BaseModel):
    snapshot_id: str
    entity_id: str
    risk_score: float | None
    risk_level: str
    weights_snapshot: dict
    dimension_scores_snapshot: dict
    evidence_confidence_snapshot: dict | None
    model_version: str
    schema_version: str = "1.0"
    task_id: str | None = None
    snapshot_reason: str | None = None
    created_at: datetime
    errors: list[str] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


# --- LLM explanation (Phase 6) ----------------------------------------------
class CorporateExplanation(BaseModel):
    """Structured explanation output. Narrative only — never carries the score."""

    executive_summary: str
    dimension_explanations: dict[str, str]
    key_risk_drivers: list[str]
    evidence_limitations: list[str]
    recommended_attention: list[str]

    @model_validator(mode="after")
    def requires_all_dimensions(self):
        required = {
            "financial_risk",
            "legal_regulatory_risk",
            "reputation_risk",
            "operational_risk",
            "transaction_risk",
            "cyber_network_risk",
        }
        if not required.issubset(self.dimension_explanations):
            raise ValueError("explanation is missing required dimension(s)")
        if len(self.executive_summary) > 4000:
            raise ValueError("executive_summary exceeds 4000 characters")
        if any(len(v) > 4000 for v in self.dimension_explanations.values()):
            raise ValueError("dimension explanation exceeds 4000 characters")
        for attr in ("key_risk_drivers", "evidence_limitations", "recommended_attention"):
            if len(getattr(self, attr)) > 30:
                raise ValueError(f"{attr} exceeds 30 items")
        return self


class CorporateExplanationResponse(BaseModel):
    # envelope
    schema_version: str
    task_id: str | None = None
    status: str
    created_at: datetime
    errors: list[str] = Field(default_factory=list)

    entity_id: str
    model_version: str
    risk_score: float | None
    risk_level: str
    generation_mode: str
    explanation: CorporateExplanation
