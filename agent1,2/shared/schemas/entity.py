from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import Field, model_validator

from shared.common.time import UTCDateTime
from shared.schemas.common import APIModel
from shared.schemas.monitoring import MonitoringDocument


class EntityKind(StrEnum):
    COMPANY = "company"
    PERSON = "person"
    FUND = "fund"
    OTHER = "other"


class EntityDecision(StrEnum):
    DIRECT = "direct"
    INDIRECT = "indirect"
    AMBIGUOUS = "ambiguous"
    UNMATCHED = "unmatched"


class MentionType(StrEnum):
    LEGAL_NAME = "legal_name"
    ALIAS = "alias"
    IDENTIFIER = "identifier"


class EntityAlias(APIModel):
    name: str = Field(min_length=1)
    alias_type: str = "alias"
    is_confirmed: bool = True
    source: str | None = None


class EntityIdentifier(APIModel):
    identifier_type: str = Field(min_length=1)
    value: str = Field(min_length=1)
    exchange: str | None = None
    is_primary: bool = False


class EntityProfileBase(APIModel):
    entity_kind: EntityKind = EntityKind.COMPANY
    company_name: str = Field(min_length=1)
    aliases: list[EntityAlias] = Field(default_factory=list)
    identifiers: list[EntityIdentifier] = Field(default_factory=list)
    registration: dict[str, Any] = Field(default_factory=dict)
    status: str = "active"


class EntityCreate(EntityProfileBase):
    entity_id: str | None = None


class EntityProfile(EntityProfileBase):
    entity_id: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class EvidenceSpan(APIModel):
    field: Literal["title", "content"]
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    term: str
    quote: str
    mention_type: MentionType
    candidate_entity_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_span(self) -> "EvidenceSpan":
        if self.end < self.start:
            raise ValueError("evidence end must be greater than or equal to start")
        return self


class EntityCandidate(APIModel):
    entity_id: str
    company_name: str
    match_confidence: float = Field(ge=0, le=1)
    matched_terms: list[str] = Field(default_factory=list)
    evidence: list[EvidenceSpan] = Field(default_factory=list)


class EntityResolveRequest(APIModel):
    text: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=100)


class EntityResolveResponse(APIModel):
    candidates: list[EntityCandidate] = Field(default_factory=list)
    ambiguous: bool = False


class EntityMatchRequest(APIModel):
    document: MonitoringDocument
    target_entity_ids: list[str] = Field(min_length=1)


class RelationshipEvidence(APIModel):
    document_id: str | None = None
    revision_id: str | None = None
    source_url: str | None = None
    quote: str | None = None


class RelationshipBase(APIModel):
    source_entity_id: str
    target_entity_id: str
    relationship_type: str
    ownership_pct: float | None = Field(default=None, ge=0, le=100)
    valid_from: UTCDateTime | None = None
    valid_to: UTCDateTime | None = None
    confidence: float = Field(default=0.5, ge=0, le=1)
    evidence: list[RelationshipEvidence] = Field(default_factory=list)
    extraction_method: str = "manual_import"
    review_status: str = "pending"

    @model_validator(mode="after")
    def validate_validity_window(self) -> "RelationshipBase":
        if (
            self.valid_from is not None
            and self.valid_to is not None
            and self.valid_to < self.valid_from
        ):
            raise ValueError("valid_to must be greater than or equal to valid_from")
        return self


class Relationship(RelationshipBase):
    relationship_id: str


class RelationshipCreate(RelationshipBase):
    relationship_id: str | None = None


class RelationshipReviewRequest(APIModel):
    decision: Literal["accepted", "rejected"]


class RelationshipPathStep(APIModel):
    relationship_id: str
    source_entity_id: str
    target_entity_id: str
    relationship_type: str
    ownership_pct: float | None = None
    confidence: float = Field(ge=0, le=1)
    review_status: str
    evidence: list[RelationshipEvidence] = Field(default_factory=list)


class EntityMatchResult(APIModel):
    match_id: str
    document_id: str
    revision_id: str
    target_entity_id: str
    decision: EntityDecision
    matched_entity_ids: list[str] = Field(default_factory=list)
    match_confidence: float = Field(ge=0, le=1)
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    relation_path: list[str] = Field(default_factory=list)
    via_entity_ids: list[str] = Field(default_factory=list)
    relationship_path: list[RelationshipPathStep] = Field(default_factory=list)
    candidates: list[EntityCandidate] = Field(default_factory=list)
    needs_human_review: bool = False
    review_reason: str | None = None
    algorithm_version: str
    created_at: UTCDateTime


class EntityMatchBatch(APIModel):
    document_id: str
    revision_id: str
    results: list[EntityMatchResult] = Field(default_factory=list)


class EntityMatchList(APIModel):
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    items: list[EntityMatchResult] = Field(default_factory=list)


class RelationshipExtractionRequest(APIModel):
    document: MonitoringDocument
    persist: bool = True


class RelationshipExtractionResponse(APIModel):
    document_id: str
    revision_id: str
    relationships: list[Relationship] = Field(default_factory=list)
    created_count: int = 0
    existing_count: int = 0


class GraphNode(APIModel):
    entity_id: str
    company_name: str
    entity_kind: EntityKind
    aliases: list[str] = Field(default_factory=list)
    industry: str | None = None


class GraphQueryRequest(APIModel):
    entity_id: str
    depth: int = Field(default=2, ge=1, le=3)
    relationship_types: list[str] = Field(default_factory=list)
    as_of: UTCDateTime | None = None
    accepted_only: bool = False


class GraphSubgraph(APIModel):
    root_entity_id: str
    depth: int = Field(ge=1, le=3)
    as_of: UTCDateTime
    nodes: list[GraphNode] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)


class GraphPath(APIModel):
    source_entity_id: str
    target_entity_id: str
    max_depth: int = Field(ge=1, le=3)
    as_of: UTCDateTime
    path_entity_ids: list[str] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)
    path_confidence: float = Field(ge=0, le=1)
