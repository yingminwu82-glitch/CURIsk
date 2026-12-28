"""Pydantic request schemas for Agent 6 — Impact & Alert (independent Agent 6 models)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class RelationshipUpsert(BaseModel):
    relationship_manager: str | None = Field(default=None, max_length=120)
    segment: str | None = Field(default=None, max_length=120)
    industry: str | None = Field(default=None, max_length=120)
    monitoring_objective: str | None = Field(default=None, max_length=2000)
    business_context: str | None = Field(default=None, max_length=4000)
    relationship_since: str | None = Field(default=None, max_length=30)
    related_parties: list[str] | None = None
    notes: str | None = Field(default=None, max_length=4000)


class FacilityCreate(BaseModel):
    facility_type: str = Field(min_length=1, max_length=80)
    limit_amount: float | None = Field(default=None, ge=0)
    outstanding_amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default="USD", max_length=8)
    maturity_date: str | None = Field(default=None, max_length=30)
    next_payment_date: str | None = Field(default=None, max_length=30)
    next_payment_amount: float | None = Field(default=None, ge=0)
    repayment_frequency: str | None = Field(default=None, max_length=40)
    collateral_value: float | None = Field(default=None, ge=0)
    collateral_description: str | None = Field(default=None, max_length=2000)
    guarantee_value: float | None = Field(default=None, ge=0)
    guarantor: str | None = Field(default=None, max_length=160)
    status: Literal["ACTIVE", "CLOSED", "MATURED"] | None = "ACTIVE"
    notes: str | None = Field(default=None, max_length=2000)


class FacilityUpdate(BaseModel):
    facility_type: str | None = Field(default=None, max_length=80)
    limit_amount: float | None = Field(default=None, ge=0)
    outstanding_amount: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    maturity_date: str | None = Field(default=None, max_length=30)
    next_payment_date: str | None = Field(default=None, max_length=30)
    next_payment_amount: float | None = Field(default=None, ge=0)
    repayment_frequency: str | None = Field(default=None, max_length=40)
    collateral_value: float | None = Field(default=None, ge=0)
    collateral_description: str | None = Field(default=None, max_length=2000)
    guarantee_value: float | None = Field(default=None, ge=0)
    guarantor: str | None = Field(default=None, max_length=160)
    status: Literal["ACTIVE", "CLOSED", "MATURED"] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class TransactionCreate(BaseModel):
    relationship_type: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    criticality: Literal["HIGH", "MEDIUM", "LOW"] | None = "MEDIUM"
    monthly_volume: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    notes: str | None = Field(default=None, max_length=2000)


class ImpactCreate(BaseModel):
    assessment_snapshot_id: str | None = Field(default=None, max_length=120)
    actor: str | None = Field(default=None, max_length=120)


class ScenarioCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    scenario_type: Literal["BASE", "DOWNSIDE", "SEVERE", "CUSTOM", "HYPOTHETICAL"] = "CUSTOM"
    dimension_threshold: float | None = Field(default=40.0, ge=0, le=100)
    affected_fraction: float | None = Field(default=1.0, ge=0, le=1)
    loss_rate: float | None = Field(default=None, ge=0, le=1)
    score_shock: float | None = Field(default=None, ge=-100, le=100)
    thresholds: list[float] | None = None
    impact_id: str | None = Field(default=None, max_length=120)
    created_by: str | None = Field(default=None, max_length=120)
    # Wave 2C — scenario builder (network / assumptions) additive fields
    network_depth: int | None = Field(default=None, ge=0, le=3)
    network_types: list[str] | None = None
    network_basis: list[str] | None = None
    network_min_confidence: Literal["HIGH", "MEDIUM", "LOW", "UNKNOWN"] | None = None
    affected_entities: list[str] | None = None
    exposure_change_pct: float | None = Field(default=None, ge=-100, le=100)
    duration_months: float | None = Field(default=None, ge=0.25, le=120)
    confidence_scale: float | None = Field(default=None, ge=0, le=1.5)
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    event_types: list[str] | None = None
    event_window_days: int | None = Field(default=None, ge=1, le=3650)
    user_assumptions: list[str] | None = None


class ScenarioUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    scenario_type: Literal["BASE", "DOWNSIDE", "SEVERE", "CUSTOM", "HYPOTHETICAL"] | None = None
    dimension_threshold: float | None = Field(default=None, ge=0, le=100)
    affected_fraction: float | None = Field(default=None, ge=0, le=1)
    loss_rate: float | None = Field(default=None, ge=0, le=1)
    score_shock: float | None = Field(default=None, ge=-100, le=100)
    thresholds: list[float] | None = None
    network_depth: int | None = Field(default=None, ge=0, le=3)
    network_types: list[str] | None = None
    network_basis: list[str] | None = None
    network_min_confidence: Literal["HIGH", "MEDIUM", "LOW", "UNKNOWN"] | None = None
    affected_entities: list[str] | None = None
    exposure_change_pct: float | None = Field(default=None, ge=-100, le=100)
    duration_months: float | None = Field(default=None, ge=0.25, le=120)
    confidence_scale: float | None = Field(default=None, ge=0, le=1.5)
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] | None = None
    event_types: list[str] | None = None
    event_window_days: int | None = Field(default=None, ge=1, le=3650)
    user_assumptions: list[str] | None = None
    actor: str | None = Field(default=None, max_length=120)


class ScenarioDuplicateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, max_length=200)
    actor: str | None = Field(default=None, max_length=120)


class ScenarioRunRequest(BaseModel):
    actor: str | None = Field(default=None, max_length=120)
    parameters: dict[str, Any] | None = None


class ScenarioCompareRequest(BaseModel):
    scenario_ids: list[str] = Field(min_length=2, max_length=6)


class StressTestRequest(BaseModel):
    base_parameters: dict[str, Any] | None = None
    custom_cases: list[dict[str, Any]] | None = None


class SensitivityAnalysisRequest(BaseModel):
    parameter: str = Field(default="dimension_threshold", max_length=60)
    values: list[float | int] | None = None
    base_parameters: dict[str, Any] | None = None


class EntityRelationshipCreate(BaseModel):
    target_entity_id: str = Field(min_length=1, max_length=120)
    relationship_type: str = Field(min_length=1, max_length=60)
    direction: Literal["OUTBOUND", "BIDIRECTIONAL"] = "OUTBOUND"
    relation_basis: Literal["CONFIRMED", "INFERRED"] | None = None
    confidence: Literal["HIGH", "MEDIUM", "LOW", "UNKNOWN"] = "UNKNOWN"
    source_reference: str | None = Field(default=None, max_length=4000)
    evidence_refs: list[str] | None = None
    valid_from: str | None = Field(default=None, max_length=30)
    valid_until: str | None = Field(default=None, max_length=30)
    status: Literal["ACTIVE", "INACTIVE"] = "ACTIVE"
    notes: str | None = Field(default=None, max_length=4000)
    created_by: str | None = Field(default=None, max_length=120)


class EntityRelationshipUpdate(BaseModel):
    target_entity_id: str | None = Field(default=None, min_length=1, max_length=120)
    relationship_type: str | None = Field(default=None, max_length=60)
    direction: Literal["OUTBOUND", "BIDIRECTIONAL"] | None = None
    relation_basis: Literal["CONFIRMED", "INFERRED"] | None = None
    confidence: Literal["HIGH", "MEDIUM", "LOW", "UNKNOWN"] | None = None
    source_reference: str | None = Field(default=None, max_length=4000)
    evidence_refs: list[str] | None = None
    valid_from: str | None = Field(default=None, max_length=30)
    valid_until: str | None = Field(default=None, max_length=30)
    status: Literal["ACTIVE", "INACTIVE"] | None = None
    notes: str | None = Field(default=None, max_length=4000)


class SensitivityRequest(BaseModel):
    dimension_threshold: float | None = Field(default=40.0, ge=0, le=100)
    affected_fraction: float | None = Field(default=1.0, ge=0, le=1)
    loss_rate: float | None = Field(default=None, ge=0, le=1)
    score_shock: float | None = Field(default=None, ge=-100, le=100)
    thresholds: list[float] | None = None


class RuleUpdate(BaseModel):
    enabled: bool | None = None
    threshold: float | None = None
    name: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    params: dict[str, Any] | None = None


class AlertEvaluateRequest(BaseModel):
    impact_id: str | None = Field(default=None, max_length=120)
    scenario_id: str | None = Field(default=None, max_length=120)
    actor: str | None = Field(default=None, max_length=120)


class AlertTransitionRequest(BaseModel):
    action: Literal["ACKNOWLEDGE", "START_INVESTIGATION", "REQUIRE_ACTION", "RESOLVE", "CLOSE", "REOPEN"]
    note: str | None = Field(default=None, max_length=4000)
    actor: str | None = Field(default=None, max_length=120)
    resolution_summary: str | None = Field(default=None, max_length=4000)
    resolution_outcome: Literal["CONFIRMED_IMPACT", "NO_MATERIAL_IMPACT", "PARTIALLY_CONFIRMED", "ESCALATED", "OTHER"] | None = None


class AlertEscalateRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
    actor: str | None = Field(default=None, max_length=120)


class CaseCreate(BaseModel):
    title: str | None = Field(default=None, max_length=300)
    assigned_to: str | None = Field(default=None, max_length=120)
    assigned_by: str | None = Field(default=None, max_length=120)
    sla_days: int | None = Field(default=None, ge=1, le=365)
    due_date: str | None = Field(default=None, max_length=30)
    checklist: list[str] | None = None
    initial_note: str | None = Field(default=None, max_length=4000)
    actor: str | None = Field(default=None, max_length=120)


class CaseUpdate(BaseModel):
    status: Literal["OPEN", "IN_PROGRESS", "PENDING_REVIEW", "ESCALATED", "CANCELLED"] | None = None
    assigned_to: str | None = Field(default=None, max_length=120)
    due_date: str | None = Field(default=None, max_length=30)
    title: str | None = Field(default=None, max_length=300)
    note: str | None = Field(default=None, max_length=2000)
    actor: str | None = Field(default=None, max_length=120)


class CaseChecklistUpdate(BaseModel):
    done: bool | None = None
    note: str | None = Field(default=None, max_length=2000)
    actor: str | None = Field(default=None, max_length=120)


class CaseNoteCreate(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    author: str | None = Field(default=None, max_length=120)


class CaseEvidenceCreate(BaseModel):
    ref_type: Literal["EVENT", "EVIDENCE", "SNAPSHOT", "FACILITY", "EXTERNAL"]
    ref_id: str = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=2000)
    added_by: str | None = Field(default=None, max_length=120)


class CaseEscalateRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)
    actor: str | None = Field(default=None, max_length=120)


class CaseOutcomeRequest(BaseModel):
    outcome: Literal["CONFIRMED_IMPACT", "NO_MATERIAL_IMPACT", "PARTIALLY_CONFIRMED", "ESCALATED", "OTHER"]
    outcome_notes: str | None = Field(default=None, max_length=4000)
    completed_by: str | None = Field(default=None, max_length=120)


# ---------------------------------------------------------------------------------------------
# A6-03 — Alert Clustering & Cluster-to-Case Escalation (Module 4 + Module 6)
# ---------------------------------------------------------------------------------------------
SeverityCode = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
PriorityCode = Literal["P1", "P2", "P3", "P4"]
ImpactLevelCode = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL", "UNKNOWN"]
AlertStatusCode = Literal["NEW", "ACKNOWLEDGED", "INVESTIGATION_IN_PROGRESS", "ACTION_REQUIRED", "RESOLVED", "CLOSED"]


class ClusterMatchCriteria(BaseModel):
    model_config = ConfigDict(extra="forbid")
    severities: list[SeverityCode] | None = None
    priorities: list[PriorityCode] | None = None
    impact_levels: list[ImpactLevelCode] | None = None
    statuses: list[AlertStatusCode] | None = None
    trigger_rule_ids: list[str] | None = None


class ClusterRuleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{2,79}$")
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    enabled: bool = True
    priority: int = Field(default=100, ge=1, le=1000)
    group_by: list[str] = Field(min_length=1, max_length=6)
    match_criteria: ClusterMatchCriteria | None = None
    severity_filter: list[SeverityCode] | None = None
    time_window_hours: int = Field(default=24, ge=1, le=720)


class ClusterRuleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    enabled: bool | None = None
    priority: int | None = Field(default=None, ge=1, le=1000)
    group_by: list[str] | None = Field(default=None, min_length=1, max_length=6)
    match_criteria: ClusterMatchCriteria | None = None
    severity_filter: list[SeverityCode] | None = None
    time_window_hours: int | None = Field(default=None, ge=1, le=720)


class ClusterEvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str | None = Field(default=None, max_length=120)
    rule_ids: list[str] | None = Field(default=None, max_length=50)
    alert_ids: list[str] | None = Field(default=None, max_length=500)


class ClusterDryRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(min_length=1, max_length=120)
    limit: int = Field(default=50, ge=1, le=200)


class ClusterBackfillRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entity_id: str = Field(min_length=1, max_length=120)
    actor: str | None = Field(default=None, max_length=120)


class ClusterCloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=2000)
    actor: str | None = Field(default=None, max_length=120)


class ClusterEscalationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=2000)
    alert_ids: list[str] | None = Field(default=None, max_length=500)
    idempotency_key: str | None = Field(default=None, min_length=8, max_length=120, pattern=r"^[A-Za-z0-9._:-]+$")
    title: str | None = Field(default=None, max_length=300)
    assigned_to: str | None = Field(default=None, max_length=120)
    assigned_by: str | None = Field(default=None, max_length=120)
    sla_days: int | None = Field(default=None, ge=1, le=365)
    due_date: str | None = Field(default=None, max_length=30)
    initial_note: str | None = Field(default=None, max_length=4000)
    actor: str | None = Field(default=None, max_length=120)
    checklist: list[str] | None = None
