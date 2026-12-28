from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from shared.common.time import utcnow


class Base(DeclarativeBase):
    pass


class EntityRecord(Base):
    __tablename__ = "entities"

    entity_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    entity_kind: Mapped[str] = mapped_column(String(32), default="company")
    company_name: Mapped[str] = mapped_column(String(512))
    registration_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(32), default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class EntityAliasRecord(Base):
    __tablename__ = "entity_aliases"
    __table_args__ = (
        UniqueConstraint(
            "entity_id",
            "normalized_name",
            "alias_type",
            name="uq_entity_alias_entity_name_type",
        ),
        Index("ix_entity_aliases_normalized_name", "normalized_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id"), index=True
    )
    name: Mapped[str] = mapped_column(String(512))
    normalized_name: Mapped[str] = mapped_column(String(512))
    alias_type: Mapped[str] = mapped_column(String(64), default="alias")
    is_confirmed: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)


class EntityIdentifierRecord(Base):
    __tablename__ = "entity_identifiers"
    __table_args__ = (
        UniqueConstraint(
            "identifier_type",
            "normalized_value",
            name="uq_entity_identifier_type_value",
        ),
        Index("ix_entity_identifiers_normalized_value", "normalized_value"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id"), index=True
    )
    identifier_type: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(String(512))
    normalized_value: Mapped[str] = mapped_column(String(512))
    exchange: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class EntityMatchRecord(Base):
    __tablename__ = "entity_matches"

    match_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(128), index=True)
    revision_id: Mapped[str] = mapped_column(String(128), index=True)
    target_entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id"), index=True
    )
    decision: Mapped[str] = mapped_column(String(32))
    match_confidence: Mapped[float] = mapped_column()
    matched_entity_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    evidence_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    relation_path_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    via_entity_ids_json: Mapped[list[str] | None] = mapped_column(
        JSON, nullable=True, default=list
    )
    relationship_path_json: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON, nullable=True, default=list
    )
    candidates_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list
    )
    needs_human_review: Mapped[bool] = mapped_column(Boolean, default=False)
    review_reason: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    algorithm_version: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )


class RelationshipRecord(Base):
    __tablename__ = "relationships"
    __table_args__ = (
        Index("ix_relationships_source", "source_entity_id"),
        Index("ix_relationships_target", "target_entity_id"),
        Index("ix_relationships_type", "relationship_type"),
        Index("ix_relationships_status", "review_status"),
    )

    relationship_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    source_entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id")
    )
    target_entity_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("entities.entity_id")
    )
    relationship_type: Mapped[str] = mapped_column(String(64))
    ownership_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    valid_from: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    valid_to: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confidence: Mapped[float] = mapped_column(Float, default=0.5)
    extraction_method: Mapped[str] = mapped_column(String(64), default="manual_import")
    review_status: Mapped[str] = mapped_column(String(32), default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class RelationshipEvidenceRecord(Base):
    __tablename__ = "relationship_evidence"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    relationship_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("relationships.relationship_id"), index=True
    )
    document_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    revision_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow
    )
