"""Phase 13C ORM models — Persistent Claims, Claim Observations, Observation Evidence Snapshots.

Agent 5 internal tables (new; no existing table is altered and the frozen public API
contract is untouched).

- ``PersistentClaim``: a long-running risk proposition identity across assessments (projection).
- ``ClaimObservation``: immutable record of what one assessment said about one persistent claim.
- ``ClaimObservationEvidence``: immutable evidence snapshot used by one observation.
- ``ClaimResolutionRecord``: an explicitly recorded resolution result for a persistent claim
  (the only path — besides explicit resolution evidence — to lifecycle RESOLVED).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.core.database import Base


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class PersistentClaim(Base):
    __tablename__ = "corporate_persistent_claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    persistent_claim_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    data_nature: Mapped[str] = mapped_column(String(20), default="REAL")
    canonical_proposition: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[str] = mapped_column(String(80), default="other_risk_event")
    risk_dimension: Mapped[str | None] = mapped_column(String(60), nullable=True)
    event_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    anchor_event_ids: Mapped[list] = mapped_column(JSON, default=list)
    anchor_evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    first_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    first_assessment_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    last_assessment_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    current_lifecycle_status: Mapped[str] = mapped_column(String(40), default="NEW")
    latest_verification_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    latest_claim_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    identity_confidence: Mapped[float] = mapped_column(Float, default=1.0)
    match_certainty: Mapped[float] = mapped_column(Float, default=1.0)
    match_basis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    observation_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ClaimObservation(Base):
    __tablename__ = "corporate_claim_observations"

    id: Mapped[int] = mapped_column(primary_key=True)
    observation_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    persistent_claim_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    assessment_id: Mapped[str] = mapped_column(String(120), index=True)
    assessment_index: Mapped[int] = mapped_column(Integer, default=0)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    observation_result: Mapped[str] = mapped_column(String(30), default="OBSERVED")  # OBSERVED | NOT_OBSERVED
    verification_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lifecycle_status_before: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lifecycle_status_after: Mapped[str] = mapped_column(String(40), default="NEW")
    lifecycle_transition: Mapped[str] = mapped_column(String(40), default="NEW_CLAIM")
    change_types: Mapped[list] = mapped_column(JSON, default=list)
    evidence_changes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    evidence_status_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    event_ids: Mapped[list] = mapped_column(JSON, default=list)
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    claim_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    claim_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    match_result: Mapped[str] = mapped_column(String(30), default="NEW")
    match_certainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_basis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    coverage_status: Mapped[str] = mapped_column(String(30), default="COVERED")
    observation_basis: Mapped[str] = mapped_column(String(40), default="RECORDED_CONTEXT")
    resolution_applied: Mapped[bool] = mapped_column(Boolean, default=False)
    rules_applied: Mapped[list] = mapped_column(JSON, default=list)
    limitations: Mapped[list] = mapped_column(JSON, default=list)
    change_explanation: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ClaimObservationEvidence(Base):
    __tablename__ = "corporate_claim_observation_evidence"

    id: Mapped[int] = mapped_column(primary_key=True)
    observation_id: Mapped[str] = mapped_column(String(120), index=True)
    persistent_claim_id: Mapped[str] = mapped_column(String(120), index=True)
    evidence_id: Mapped[str] = mapped_column(String(120), index=True)
    event_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    source_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    evidence_status_at_observation: Mapped[str | None] = mapped_column(String(40), nullable=True)
    evidence_relationship: Mapped[str] = mapped_column(String(30), default="PENDING")  # SUPPORTING | CONTRADICTING | PENDING
    source_independence: Mapped[list | None] = mapped_column(JSON, nullable=True)
    independence_status: Mapped[str | None] = mapped_column(String(60), nullable=True)
    provenance_reference: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ClaimResolutionRecord(Base):
    __tablename__ = "corporate_claim_resolution_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    record_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    persistent_claim_id: Mapped[str] = mapped_column(String(120), index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    # legacy column: equals effective_from_assessment_id when one is known, else "" (see Phase 13D semantics)
    assessment_id: Mapped[str] = mapped_column(String(120), index=True)
    resolution_note: Mapped[str] = mapped_column(Text, default="")
    evidence_ids: Mapped[list] = mapped_column(JSON, default=list)
    recorded_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    # Phase 13D — resolution management fields (nullable / additive; migrated for existing SQLite databases)
    resolution_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    resolution_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    basis: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    effective_from_assessment_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    effective_assessment_id: Mapped[str | None] = mapped_column(String(120), nullable=True)


class ClaimSyncTask(Base):
    """Phase 13D — automatic / manual claim observation sync task per assessment (idempotent, retryable)."""

    __tablename__ = "corporate_claim_sync_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    assessment_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    trigger: Mapped[str] = mapped_column(String(20), default="AUTO")  # AUTO | RETRY | BACKFILL
    status: Mapped[str] = mapped_column(String(20), default="PENDING")  # PENDING | PROCESSING | COMPLETED | FAILED
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    observation_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ClaimMatchReviewRecord(Base):
    """Phase 13D — human review of a POSSIBLE_MATCH / UNCERTAIN identity candidate (never a silent merge)."""

    __tablename__ = "corporate_claim_match_reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    candidate_persistent_claim_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    target_persistent_claim_id: Mapped[str] = mapped_column(String(120), index=True)
    candidate_persistent_claim_ids: Mapped[list] = mapped_column(JSON, default=list)
    observation_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    match_result: Mapped[str] = mapped_column(String(30), default="POSSIBLE_MATCH")
    match_certainty: Mapped[float | None] = mapped_column(Float, nullable=True)
    match_basis: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING_REVIEW")  # PENDING_REVIEW | CONFIRMED_MATCH | KEPT_SEPARATE
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class ClaimCanonicalLink(Base):
    """Phase 13D — human-confirmed canonical relationship between two persistent claims (no merge, history preserved)."""

    __tablename__ = "corporate_claim_canonical_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    link_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    entity_id: Mapped[str] = mapped_column(String(120), index=True)
    canonical_persistent_claim_id: Mapped[str] = mapped_column(String(120), index=True)
    linked_persistent_claim_id: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    review_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
