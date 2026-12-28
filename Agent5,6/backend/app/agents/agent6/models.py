"""Agent 6 — Impact & Alert ORM models (independent Agent 6 tables, prefix ``a6_``).

Agent 6 consumes Agent 5's authoritative assessment results read-only and keeps its own
records: banking relationship/exposure data, impact assessments, exposure scenarios,
prioritised alerts (lifecycle), alert rules/events and investigation cases.

All tables are additive; no existing table (Agent 5, monitoring pipeline, orchestrator,
transaction_fraud_v1) is altered.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, Index, Integer, JSON, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.core.database import Base


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class A6BankingRelationship(Base):
    __tablename__ = "a6_banking_relationships"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    relationship_manager: Mapped[str | None] = mapped_column(String(120), nullable=True)
    segment: Mapped[str | None] = mapped_column(String(120), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(120), nullable=True)
    monitoring_objective: Mapped[str | None] = mapped_column(Text, nullable=True)
    business_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    relationship_since: Mapped[str | None] = mapped_column(String(30), nullable=True)
    related_parties: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_source: Mapped[str] = mapped_column(String(24), default="RECORDED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6CreditFacility(Base):
    __tablename__ = "a6_credit_facilities"

    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    facility_type: Mapped[str] = mapped_column(String(80))
    limit_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    outstanding_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    maturity_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_payment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_payment_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    repayment_frequency: Mapped[str | None] = mapped_column(String(40), nullable=True)
    collateral_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    collateral_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    guarantee_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    guarantor: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_source: Mapped[str] = mapped_column(String(24), default="RECORDED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6TransactionRelationship(Base):
    __tablename__ = "a6_transaction_relationships"

    id: Mapped[int] = mapped_column(primary_key=True)
    relationship_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    relationship_type: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    criticality: Mapped[str] = mapped_column(String(20), default="MEDIUM")
    monthly_volume: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_source: Mapped[str] = mapped_column(String(24), default="RECORDED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6ImpactAssessment(Base):
    __tablename__ = "a6_impact_assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    impact_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    assessment_snapshot_id: Mapped[str] = mapped_column(String(120), index=True)
    data_nature: Mapped[str] = mapped_column(String(24), default="REAL")
    agent5_reference: Mapped[dict] = mapped_column(JSON, default=dict)
    inputs_basis: Mapped[dict] = mapped_column(JSON, default=dict)
    overall_impact_level: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    overall_confidence: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    overall_time_horizon: Mapped[str] = mapped_column(String(24), default="UNKNOWN")
    summary: Mapped[str] = mapped_column(Text, default="")
    findings: Mapped[list] = mapped_column(JSON, default=list)
    assumptions: Mapped[list] = mapped_column(JSON, default=list)
    evidence_gaps: Mapped[list] = mapped_column(JSON, default=list)
    recommended_actions: Mapped[list] = mapped_column(JSON, default=list)
    exposure_summary: Mapped[dict] = mapped_column(JSON, default=dict)
    methodology_version: Mapped[str] = mapped_column(String(48), default="AGENT6_IMPACT_RULES_V1")
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6ExposureScenario(Base):
    __tablename__ = "a6_exposure_scenarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    impact_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scenario_type: Mapped[str] = mapped_column(String(24), default="CUSTOM")
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    data_nature: Mapped[str] = mapped_column(String(24), default="REAL")
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6AlertRule(Base):
    __tablename__ = "a6_alert_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    rule_type: Mapped[str] = mapped_column(String(48))
    description: Mapped[str] = mapped_column(Text, default="")
    threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    params: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6Alert(Base):
    __tablename__ = "a6_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    alert_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    impact_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    assessment_snapshot_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str] = mapped_column(String(400))
    summary: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[str] = mapped_column(String(16), default="MEDIUM")
    priority: Mapped[str] = mapped_column(String(8), default="P3")
    urgency: Mapped[str] = mapped_column(String(16), default="SOON")
    status: Mapped[str] = mapped_column(String(32), default="NEW", index=True)
    dedup_key: Mapped[str | None] = mapped_column(String(240), nullable=True, index=True)
    correlation_group_id: Mapped[str | None] = mapped_column(String(160), nullable=True)
    related_alert_ids: Mapped[list] = mapped_column(JSON, default=list)
    trigger_rules: Mapped[list] = mapped_column(JSON, default=list)
    trigger_subject: Mapped[str | None] = mapped_column(Text, nullable=True)
    early_warning_signals: Mapped[list] = mapped_column(JSON, default=list)
    priority_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    impact_level: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    confidence: Mapped[str] = mapped_column(String(16), default="UNKNOWN")
    time_horizon: Mapped[str] = mapped_column(String(24), default="UNKNOWN")
    exposure_at_risk: Mapped[float | None] = mapped_column(Float, nullable=True)
    exposure_currency: Mapped[str | None] = mapped_column(String(8), nullable=True)
    exposure_basis: Mapped[str | None] = mapped_column(String(80), nullable=True)
    evidence_confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    agent5_risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    agent5_snapshot_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    linked_event_ids: Mapped[list] = mapped_column(JSON, default=list)
    linked_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    linked_facility_ids: Mapped[list] = mapped_column(JSON, default=list)
    recommended_action_ids: Mapped[list] = mapped_column(JSON, default=list)
    recommended_actions: Mapped[list] = mapped_column(JSON, default=list)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reopened_count: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    closed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6AlertEvent(Base):
    __tablename__ = "a6_alert_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    alert_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    event_type: Mapped[str] = mapped_column(String(48))
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6InvestigationCase(Base):
    __tablename__ = "a6_investigation_cases"

    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    alert_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    impact_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    assessment_snapshot_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)
    priority: Mapped[str] = mapped_column(String(8), default="P3")
    severity: Mapped[str] = mapped_column(String(16), default="MEDIUM")
    assigned_to: Mapped[str | None] = mapped_column(String(120), nullable=True)
    assigned_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    sla_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checklist: Mapped[list] = mapped_column(JSON, default=list)
    notes: Mapped[list] = mapped_column(JSON, default=list)
    evidence_collected: Mapped[list] = mapped_column(JSON, default=list)
    outcome: Mapped[str | None] = mapped_column(String(40), nullable=True)
    outcome_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    escalation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    completed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)


# ---------------------------------------------------------------------------------------------
# A6-03 — Alert Clustering & Cluster-to-Case Escalation (Module 4 + Module 6, additive tables)
# ---------------------------------------------------------------------------------------------
class A6AlertClusterRule(Base):
    __tablename__ = "a6_alert_cluster_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    group_by: Mapped[list] = mapped_column(JSON, default=list)
    match_criteria: Mapped[dict] = mapped_column(JSON, default=dict)
    severity_filter: Mapped[list] = mapped_column(JSON, default=list)
    time_window_hours: Mapped[int] = mapped_column(Integer, default=24)
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6AlertCluster(Base):
    __tablename__ = "a6_alert_clusters"

    id: Mapped[int] = mapped_column(primary_key=True)
    cluster_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)
    rule_id: Mapped[str] = mapped_column(String(80), index=True)
    rule_name: Mapped[str] = mapped_column(String(160), default="")
    rule_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(128), index=True)
    group_key: Mapped[str] = mapped_column(Text, default="")
    group_by: Mapped[list] = mapped_column(JSON, default=list)
    group_values: Mapped[dict] = mapped_column(JSON, default=dict)
    time_window_hours: Mapped[int] = mapped_column(Integer, default=24)
    time_bucket_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    time_bucket_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    previous_cluster_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    first_alert_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    latest_alert_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    escalated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    close_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6AlertClusterMembership(Base):
    __tablename__ = "a6_alert_cluster_memberships"
    __table_args__ = (
        UniqueConstraint("cluster_id", "alert_id", name="uq_a6_cluster_member_cluster_alert"),
        UniqueConstraint("alert_id", "rule_id", name="uq_a6_cluster_member_alert_rule"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    membership_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    cluster_id: Mapped[str] = mapped_column(String(80), index=True)
    alert_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    rule_id: Mapped[str] = mapped_column(String(80), index=True)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    alert_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reason: Mapped[dict] = mapped_column(JSON, default=dict)
    matched_fields: Mapped[dict] = mapped_column(JSON, default=dict)
    source: Mapped[str] = mapped_column(String(32), default="RULE_EVALUATION")


class A6AlertClusterEscalation(Base):
    __tablename__ = "a6_alert_cluster_escalations"
    __table_args__ = (
        UniqueConstraint("cluster_id", name="uq_a6_cluster_escalation_cluster"),
        UniqueConstraint("case_id", name="uq_a6_cluster_escalation_case"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    escalation_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    cluster_id: Mapped[str] = mapped_column(String(80), index=True)
    case_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    rule_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(120), index=True)
    selected_alert_ids: Mapped[list] = mapped_column(JSON, default=list)
    cluster_member_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    reason: Mapped[str] = mapped_column(Text)
    actor: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_evidence_refs: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class A6AlertClusterEscalationAttempt(Base):
    __tablename__ = "a6_alert_cluster_escalation_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    attempt_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    cluster_id: Mapped[str] = mapped_column(String(80), index=True)
    entity_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    case_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    selected_alert_ids: Mapped[list] = mapped_column(JSON, default=list)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor: Mapped[str | None] = mapped_column(String(120), nullable=True)
    outcome: Mapped[str] = mapped_column(String(24), default="COMPLETED", index=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


# ---------------------------------------------------------------------------------------------
# Wave 2A — Module 01 related-entity relationship network (additive table)
# ---------------------------------------------------------------------------------------------
class A6EntityRelationship(Base):
    __tablename__ = "a6_entity_relationships"
    # One ACTIVE relationship per (source, target, type); historical INACTIVE rows and reverse
    # relationships remain unconstrained. SQLite partial unique index; existing deployments are
    # migrated by services/relationships.py::ensure_relationship_active_unique_index.
    __table_args__ = (
        Index(
            "uq_a6_entity_relationships_active",
            "source_entity_id",
            "target_entity_id",
            "relationship_type",
            unique=True,
            sqlite_where=text("status = 'ACTIVE'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    relationship_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    source_entity_id: Mapped[str] = mapped_column(String(120), index=True)
    target_entity_id: Mapped[str] = mapped_column(String(120), index=True)
    relationship_type: Mapped[str] = mapped_column(String(60), index=True)
    direction: Mapped[str] = mapped_column(String(20), default="OUTBOUND")
    relation_basis: Mapped[str] = mapped_column(String(20), default="CONFIRMED")
    confidence: Mapped[str] = mapped_column(String(16), default="UNKNOWN")
    source_reference: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence_refs: Mapped[list] = mapped_column(JSON, default=list)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="ACTIVE")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_nature: Mapped[str] = mapped_column(String(24), default="RECORDED")
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


# ---------------------------------------------------------------------------------------------
# Wave 2C — Module 03 scenario run history (additive table; real scenario results stay separate
# from real assessments and no existing column is altered)
# ---------------------------------------------------------------------------------------------
class A6ScenarioRun(Base):
    __tablename__ = "a6_scenario_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    scenario_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    run_number: Mapped[int] = mapped_column(Integer, default=1)
    parameters: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    data_nature: Mapped[str] = mapped_column(String(24), default="REAL")
    methodology_version: Mapped[str] = mapped_column(String(64), default="AGENT6_EXPOSURE_SCENARIO_RULES_V1")
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
