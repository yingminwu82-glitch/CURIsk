"""Corporate risk assessment ORM models (corporate_risk_v1).

Independent of ``app.models.entities`` (transaction_fraud_v1). Uses the same
SQLAlchemy 2.0 ``Mapped`` style and the same ``Base`` metadata, so the existing
``create_all`` wiring picks these up without touching the old engine.

Aligned to the frozen unified contract: events/assessments are keyed by
``entity_id``; assessments carry the envelope fields ``schema_version``,
``task_id`` and ``errors`` alongside ``created_at``.

Snapshot design: ``CorporateAssessment`` is the live result; ``AssessmentSnapshot``
is the append-only immutable record. Each snapshot captures the score *and* the
weights it was computed under, so a later weight change is never mistaken for a
real change in the company's risk.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.core.database import Base


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    entity_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    industry: Mapped[str | None] = mapped_column(String(120), nullable=True)
    country: Mapped[str | None] = mapped_column(String(2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class CorporateRiskEvent(Base):
    __tablename__ = "corporate_risk_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    event_type: Mapped[str] = mapped_column(String(80))
    dimension_id: Mapped[str | None] = mapped_column(String(60), nullable=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    event_cluster_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    structured_attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class Evidence(Base):
    __tablename__ = "corporate_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    evidence_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    event_id: Mapped[str] = mapped_column(String(120), index=True)
    source_url: Mapped[str] = mapped_column(String(2048))
    verification_status: Mapped[str] = mapped_column(String(40))
    source_reliability: Mapped[float] = mapped_column(Float)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    contradiction_group_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class CorporateAssessment(Base):
    __tablename__ = "corporate_assessments"

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    model_version: Mapped[str] = mapped_column(String(40), default="corporate_risk_v1")
    schema_version: Mapped[str] = mapped_column(String(20), default="1.0")
    task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(40))
    completeness_status: Mapped[str] = mapped_column(String(20))
    weights: Mapped[dict] = mapped_column(JSON, default=dict)
    dimension_scores: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_confidence: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="COMPLETED")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class AssessmentSnapshot(Base):
    __tablename__ = "corporate_assessment_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("corporate_assessments.id"), index=True)
    snapshot_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(40))
    weights_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    dimension_scores_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_confidence_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    model_version: Mapped[str] = mapped_column(String(40))
    schema_version: Mapped[str] = mapped_column(String(20), default="1.0")
    task_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    snapshot_reason: Mapped[str | None] = mapped_column(String(120), nullable=True)
    errors: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class AssessmentContextSnapshot(Base):
    """Phase 13A — internal record of the events/evidence present at assessment time.

    Additive table that does not alter ``AssessmentSnapshot`` or the frozen
    snapshot read model (API contract v1.0.0). It lets Risk Change Intelligence
    compare the evidence *state recorded at each snapshot* instead of inferring
    past states from current rows. Legacy snapshots created before Phase 13A
    have no row here.
    """

    __tablename__ = "corporate_assessment_contexts"

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    assessment_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    events_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    evidence_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
