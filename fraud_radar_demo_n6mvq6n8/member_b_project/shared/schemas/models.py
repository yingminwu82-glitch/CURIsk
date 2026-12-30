"""Shared Pydantic schemas for Fraud Radar 2.0.

Run from the project root.  These models are deliberately small and
versioned so A, B and C can develop independently with mock data.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0.0"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_task_id() -> str:
    return str(uuid4())


class SourceType(str, Enum):
    REGULATOR = "regulator"
    EXCHANGE = "exchange"
    COMPANY_OFFICIAL = "company_official"
    MAINSTREAM_NEWS = "mainstream_news"
    FINANCIAL_MEDIA = "financial_media"
    SELF_MEDIA = "self_media"
    UNKNOWN = "unknown"


class EventType(str, Enum):
    """Event types aligned with C's six risk dimensions."""

    FINANCIAL = "financial"
    LEGAL_REGULATORY = "legal_regulatory"
    REPUTATIONAL = "reputational"
    OPERATIONAL = "operational"
    TRANSACTION = "transaction"
    CYBER = "cyber"


class EventStatus(str, Enum):
    NEW = "new"
    ONGOING = "ongoing"
    UPDATE = "update"


class RiskDimension(str, Enum):
    """C's six corporate-risk dimensions (Agent 5 contract)."""

    FINANCIAL = "financial_risk"
    LEGAL_REGULATORY = "legal_regulatory_risk"
    REPUTATION = "reputation_risk"
    OPERATIONAL = "operational_risk"
    TRANSACTION = "transaction_risk"
    CYBER_NETWORK = "cyber_network_risk"


class EventSubtype(str, Enum):
    """Fine-grained event types used by C's Agent 5 ``event_dimension`` mapping."""

    FINANCIAL_DISTRESS = "financial_distress"
    DEFAULT_NOTICE = "default_notice"
    CREDIT_DOWNGRADE = "credit_downgrade"
    LIQUIDITY_CRISIS = "liquidity_crisis"
    LAWSUIT = "lawsuit"
    REGULATORY_FINE = "regulatory_fine"
    REGULATORY_INVESTIGATION = "regulatory_investigation"
    SANCTIONS_LISTING = "sanctions_listing"
    NEGATIVE_MEDIA = "negative_media"
    EXECUTIVE_MISCONDUCT = "executive_misconduct"
    PRODUCT_RECALL = "product_recall"
    OPERATIONAL_DISRUPTION = "operational_disruption"
    SUPPLY_CHAIN_FAILURE = "supply_chain_failure"
    KEY_PERSON_DEPARTURE = "key_person_departure"
    FRAUDULENT_TRANSACTION = "fraudulent_transaction"
    MONEY_LAUNDERING_FLAG = "money_laundering_flag"
    COUNTERPARTY_DEFAULT = "counterparty_default"
    DATA_BREACH = "data_breach"
    RANSOMWARE_ATTACK = "ransomware_attack"
    NETWORK_INTRUSION = "network_intrusion"


class EventSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    PARTIALLY_SUPPORTED = "partially_supported"
    PENDING = "pending"
    CONTRADICTED = "contradicted"


class BaseResponse(BaseModel):
    schema_version: str = SCHEMA_VERSION
    task_id: str = Field(default_factory=new_task_id)
    status: Literal["ok", "partial", "error"] = "ok"
    created_at: datetime = Field(default_factory=utc_now)
    errors: list[str] = Field(default_factory=list)


class Relationship(BaseModel):
    relation: str
    target: str
    target_type: str | None = None
    confidence: float | None = None


class Entity(BaseModel):
    entity_id: str
    company_name: str
    aliases: list[str] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)
    match_confidence: float | None = None


class Document(BaseModel):
    """A normalized document produced by A's Agent 1/2.

    Extra fields from A are ignored on purpose so A can add columns without
    breaking B.  B only requires the fields used below.
    """

    model_config = ConfigDict(extra="ignore")

    document_id: str
    revision_id: str | None = None
    revision_no: int | None = Field(default=None, ge=1)
    source: str
    title: str = ""
    published_at: datetime
    collected_at: datetime | None = None
    url: str
    canonical_url: str | None = None
    content: str
    source_item_id: str | None = None
    entity_id: str | None = None
    entity_name: str | None = None
    match_confidence: float | None = Field(default=None, ge=0, le=1)
    match_decision: str | None = None
    needs_human_review: bool = False
    review_reason: str | None = None
    source_type: SourceType | None = None
    original_source_url: str | None = None
    is_reprint: bool = False
    language: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TimelineEntry(BaseModel):
    event_time: date
    document_id: str
    note: str | None = None
    status: EventStatus = EventStatus.NEW


class Event(BaseModel):
    event_id: str
    entity_id: str
    event_type: EventType
    event_subtype: EventSubtype | None = None
    dimension_id: RiskDimension | None = None
    event_title: str
    event_time: date
    event_status: EventStatus = EventStatus.NEW
    event_severity: EventSeverity = EventSeverity.MEDIUM
    description: str
    document_ids: list[str] = Field(default_factory=list)
    timeline: list[TimelineEntry] = Field(default_factory=list)
    extraction_confidence: float | None = Field(default=None, ge=0, le=1)
    schema_version: str = SCHEMA_VERSION
    created_at: datetime = Field(default_factory=utc_now)


class ReviewItem(BaseModel):
    document_id: str
    reason: str
    detail: str | None = None
    entity_id: str | None = None
    match_confidence: float | None = None


class EventDetectionRequest(BaseModel):
    documents: list[Document] = Field(min_length=1)
    task_id: str | None = None
    min_match_confidence: float = Field(default=0.6, ge=0, le=1)


class EventDetectionResponse(BaseResponse):
    events: list[Event] = Field(default_factory=list)
    review_items: list[ReviewItem] = Field(default_factory=list)
    ignored_documents: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    evidence_id: str
    document_id: str
    revision_id: str | None = None
    source: str
    source_type: SourceType
    url: str
    published_at: datetime
    independence_group: str
    reliability_score: float = Field(ge=0, le=1)
    verification_status: VerificationStatus
    supports_event: bool | None = None
    claims: dict[str, str] = Field(default_factory=dict)
    snippet: str = ""


class ClaimConflict(BaseModel):
    claim: str
    values: dict[str, list[str]] = Field(default_factory=dict)
    note: str | None = None


class VerificationResult(BaseModel):
    event_id: str
    verification_status: VerificationStatus
    independent_sources: int
    independent_sources_total: int
    supporting_evidence: list[str] = Field(default_factory=list)
    contradicting_evidence: list[str] = Field(default_factory=list)
    unverified_claims: list[str] = Field(default_factory=list)
    contradictions: list[ClaimConflict] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    needs_human_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    verification_score: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="Rule-based heuristic, NOT a calibrated probability.",
    )
    schema_version: str = SCHEMA_VERSION
    created_at: datetime = Field(default_factory=utc_now)


class EvidenceVerificationRequest(BaseModel):
    event: Event
    documents: list[Document] = Field(min_length=1)
    task_id: str | None = None


class EvidenceVerificationResponse(BaseResponse):
    result: VerificationResult | None = None
