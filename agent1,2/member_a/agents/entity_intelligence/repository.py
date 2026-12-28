from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, func, inspect, or_, select, text
from sqlalchemy.orm import Session, sessionmaker

from shared.common.errors import ConflictError, NotFoundError
from shared.common.ids import new_id
from shared.common.text import normalize_key
from shared.common.time import ensure_utc, utcnow
from shared.db import create_db_engine
from shared.schemas.entity import (
    EntityAlias,
    EntityCandidate,
    EntityCreate,
    EntityIdentifier,
    EntityMatchResult,
    EntityProfile,
    EvidenceSpan,
    Relationship,
    RelationshipEvidence,
    RelationshipPathStep,
)

from .models import (
    Base,
    EntityAliasRecord,
    EntityIdentifierRecord,
    EntityMatchRecord,
    EntityRecord,
    RelationshipEvidenceRecord,
    RelationshipRecord,
)

UTC = timezone.utc


def _as_utc(value: datetime) -> datetime:
    return ensure_utc(value)


class EntityRepository:
    def __init__(self, database_url: str) -> None:
        self.engine = create_db_engine(database_url)
        self.Session = sessionmaker(
            self.engine,
            expire_on_commit=False,
            future=True,
        )
        Base.metadata.create_all(self.engine)
        self._ensure_entity_match_columns()

    def close(self) -> None:
        self.engine.dispose()

    def _ensure_entity_match_columns(self) -> None:
        """Add Day 6-8 match fields to databases created by Day 1-5.

        The project does not use Alembic yet, so this is a small, idempotent
        compatibility migration. New databases already have these columns from
        ``create_all`` and skip the ALTER statements.
        """
        inspector = inspect(self.engine)
        if "entity_matches" not in inspector.get_table_names():
            return
        columns = {
            column["name"] for column in inspector.get_columns("entity_matches")
        }
        statements: list[str] = []
        if "via_entity_ids_json" not in columns:
            statements.append(
                "ALTER TABLE entity_matches ADD COLUMN via_entity_ids_json JSON"
            )
        if "relationship_path_json" not in columns:
            statements.append(
                "ALTER TABLE entity_matches ADD COLUMN relationship_path_json JSON"
            )
        if statements:
            with self.engine.begin() as connection:
                for statement in statements:
                    connection.execute(text(statement))

    def _profile_from_record(
        self,
        session: Session,
        record: EntityRecord,
    ) -> EntityProfile:
        alias_records = session.scalars(
            select(EntityAliasRecord)
            .where(EntityAliasRecord.entity_id == record.entity_id)
            .order_by(EntityAliasRecord.id)
        ).all()
        identifier_records = session.scalars(
            select(EntityIdentifierRecord)
            .where(EntityIdentifierRecord.entity_id == record.entity_id)
            .order_by(EntityIdentifierRecord.id)
        ).all()
        return EntityProfile(
            entity_id=record.entity_id,
            entity_kind=record.entity_kind,
            company_name=record.company_name,
            aliases=[
                EntityAlias(
                    name=row.name,
                    alias_type=row.alias_type,
                    is_confirmed=row.is_confirmed,
                    source=row.source,
                )
                for row in alias_records
            ],
            identifiers=[
                EntityIdentifier(
                    identifier_type=row.identifier_type,
                    value=row.value,
                    exchange=row.exchange,
                    is_primary=row.is_primary,
                )
                for row in identifier_records
            ],
            registration=dict(record.registration_json or {}),
            status=record.status,
            created_at=_as_utc(record.created_at),
            updated_at=_as_utc(record.updated_at),
        )

    def upsert_entity(self, create: EntityCreate) -> EntityProfile:
        with self.Session() as session:
            entity_id = create.entity_id or new_id("ent")
            record = session.get(EntityRecord, entity_id)
            now = utcnow()
            if record is None:
                record = EntityRecord(
                    entity_id=entity_id,
                    entity_kind=create.entity_kind.value,
                    company_name=create.company_name,
                    registration_json=dict(create.registration),
                    status=create.status,
                    created_at=now,
                    updated_at=now,
                )
                session.add(record)
                session.flush()
            else:
                record.entity_kind = create.entity_kind.value
                record.company_name = create.company_name
                record.registration_json = dict(create.registration)
                record.status = create.status
                record.updated_at = now

            session.execute(
                delete(EntityAliasRecord).where(
                    EntityAliasRecord.entity_id == entity_id
                )
            )
            session.execute(
                delete(EntityIdentifierRecord).where(
                    EntityIdentifierRecord.entity_id == entity_id
                )
            )
            session.flush()

            alias_keys: set[tuple[str, str]] = set()
            for alias in create.aliases:
                normalized = normalize_key(alias.name)
                if not normalized:
                    continue
                key = (normalized, alias.alias_type)
                if key in alias_keys:
                    continue
                alias_keys.add(key)
                session.add(
                    EntityAliasRecord(
                        entity_id=entity_id,
                        name=alias.name,
                        normalized_name=normalized,
                        alias_type=alias.alias_type,
                        is_confirmed=alias.is_confirmed,
                        source=alias.source,
                    )
                )

            identifier_keys: set[tuple[str, str]] = set()
            for identifier in create.identifiers:
                normalized = normalize_key(identifier.value)
                if not normalized:
                    continue
                key = (identifier.identifier_type, normalized)
                if key in identifier_keys:
                    continue
                identifier_keys.add(key)
                conflict = session.scalar(
                    select(EntityIdentifierRecord).where(
                        EntityIdentifierRecord.identifier_type
                        == identifier.identifier_type,
                        EntityIdentifierRecord.normalized_value == normalized,
                        EntityIdentifierRecord.entity_id != entity_id,
                    )
                )
                if conflict is not None:
                    raise ConflictError(
                        "Identifier already belongs to another entity: "
                        f"{identifier.identifier_type}={identifier.value}"
                    )
                session.add(
                    EntityIdentifierRecord(
                        entity_id=entity_id,
                        identifier_type=identifier.identifier_type,
                        value=identifier.value,
                        normalized_value=normalized,
                        exchange=identifier.exchange,
                        is_primary=identifier.is_primary,
                    )
                )
            session.commit()
            session.refresh(record)
            return self._profile_from_record(session, record)

    def get_entity(self, entity_id: str) -> EntityProfile:
        with self.Session() as session:
            record = session.get(EntityRecord, entity_id)
            if record is None:
                raise NotFoundError(f"Entity not found: {entity_id}")
            return self._profile_from_record(session, record)

    def list_entities(self) -> list[EntityProfile]:
        with self.Session() as session:
            records = session.scalars(
                select(EntityRecord).order_by(EntityRecord.entity_id)
            ).all()
            return [
                self._profile_from_record(session, record) for record in records
            ]

    def save_match_results(self, results: list[EntityMatchResult]) -> None:
        if not results:
            return
        with self.Session() as session:
            for result in results:
                session.add(
                    EntityMatchRecord(
                        match_id=result.match_id,
                        document_id=result.document_id,
                        revision_id=result.revision_id,
                        target_entity_id=result.target_entity_id,
                        decision=result.decision.value,
                        match_confidence=result.match_confidence,
                        matched_entity_ids_json=list(result.matched_entity_ids),
                        evidence_json=[
                            item.model_dump(mode="json")
                            for item in result.evidence
                        ],
                        relation_path_json=list(result.relation_path),
                        candidates_json=[
                            item.model_dump(mode="json")
                            for item in result.candidates
                        ],
                        via_entity_ids_json=list(result.via_entity_ids),
                        relationship_path_json=[
                            item.model_dump(mode="json")
                            for item in result.relationship_path
                        ],
                        needs_human_review=result.needs_human_review,
                        review_reason=result.review_reason,
                        algorithm_version=result.algorithm_version,
                        created_at=result.created_at,
                    )
                )
            session.commit()

    def _match_to_schema(self, row: EntityMatchRecord) -> EntityMatchResult:
        return EntityMatchResult(
            match_id=row.match_id,
            document_id=row.document_id,
            revision_id=row.revision_id,
            target_entity_id=row.target_entity_id,
            decision=row.decision,
            matched_entity_ids=list(row.matched_entity_ids_json or []),
            match_confidence=row.match_confidence,
            evidence=[
                EvidenceSpan.model_validate(item)
                for item in (row.evidence_json or [])
            ],
            relation_path=list(row.relation_path_json or []),
            via_entity_ids=list(row.via_entity_ids_json or []),
            relationship_path=[
                RelationshipPathStep.model_validate(item)
                for item in (row.relationship_path_json or [])
            ],
            candidates=[
                EntityCandidate.model_validate(item)
                for item in (row.candidates_json or [])
            ],
            needs_human_review=row.needs_human_review,
            review_reason=row.review_reason,
            algorithm_version=row.algorithm_version,
            created_at=_as_utc(row.created_at),
        )

    def list_match_results(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
        document_id: str | None = None,
        target_entity_id: str | None = None,
    ) -> tuple[list[EntityMatchResult], int]:
        with self.Session() as session:
            statement = select(EntityMatchRecord)
            count_statement = select(func.count()).select_from(EntityMatchRecord)
            if document_id is not None:
                statement = statement.where(
                    EntityMatchRecord.document_id == document_id
                )
                count_statement = count_statement.where(
                    EntityMatchRecord.document_id == document_id
                )
            if target_entity_id is not None:
                statement = statement.where(
                    EntityMatchRecord.target_entity_id == target_entity_id
                )
                count_statement = count_statement.where(
                    EntityMatchRecord.target_entity_id == target_entity_id
                )
            total = session.scalar(count_statement) or 0
            rows = session.scalars(
                statement.order_by(
                    EntityMatchRecord.created_at.desc(),
                    EntityMatchRecord.match_id.desc(),
                )
                .limit(limit)
                .offset(offset)
            ).all()
            return [self._match_to_schema(row) for row in rows], total

    # ------------------------------------------------------------------
    # Relationship graph storage
    # ------------------------------------------------------------------
    def _relationship_to_schema(
        self,
        session: Session,
        record: RelationshipRecord,
    ) -> Relationship:
        evidence_rows = session.scalars(
            select(RelationshipEvidenceRecord)
            .where(
                RelationshipEvidenceRecord.relationship_id
                == record.relationship_id
            )
            .order_by(RelationshipEvidenceRecord.id)
        ).all()
        return Relationship(
            relationship_id=record.relationship_id,
            source_entity_id=record.source_entity_id,
            target_entity_id=record.target_entity_id,
            relationship_type=record.relationship_type,
            ownership_pct=record.ownership_pct,
            valid_from=_as_utc(record.valid_from) if record.valid_from else None,
            valid_to=_as_utc(record.valid_to) if record.valid_to else None,
            confidence=record.confidence,
            evidence=[
                RelationshipEvidence(
                    document_id=row.document_id,
                    revision_id=row.revision_id,
                    source_url=row.source_url,
                    quote=row.quote,
                )
                for row in evidence_rows
            ],
            extraction_method=record.extraction_method,
            review_status=record.review_status,
        )

    @staticmethod
    def _evidence_key(
        evidence: RelationshipEvidence,
    ) -> tuple[str | None, str | None, str | None, str | None]:
        return (
            evidence.document_id,
            evidence.revision_id,
            evidence.source_url,
            evidence.quote,
        )

    def _merge_evidence(
        self,
        session: Session,
        relationship_id: str,
        evidence_items: list[RelationshipEvidence],
    ) -> None:
        existing = session.scalars(
            select(RelationshipEvidenceRecord).where(
                RelationshipEvidenceRecord.relationship_id == relationship_id
            )
        ).all()
        keys = {
            (
                row.document_id,
                row.revision_id,
                row.source_url,
                row.quote,
            )
            for row in existing
        }
        for evidence in evidence_items:
            key = self._evidence_key(evidence)
            if key in keys:
                continue
            keys.add(key)
            session.add(
                RelationshipEvidenceRecord(
                    relationship_id=relationship_id,
                    document_id=evidence.document_id,
                    revision_id=evidence.revision_id,
                    source_url=evidence.source_url,
                    quote=evidence.quote,
                )
            )

    def _natural_relationship_query(self, claim: Relationship):
        statement = select(RelationshipRecord).where(
            RelationshipRecord.source_entity_id == claim.source_entity_id,
            RelationshipRecord.target_entity_id == claim.target_entity_id,
            RelationshipRecord.relationship_type == claim.relationship_type,
            RelationshipRecord.review_status != "rejected",
        )
        if claim.ownership_pct is None:
            statement = statement.where(RelationshipRecord.ownership_pct.is_(None))
        else:
            statement = statement.where(
                RelationshipRecord.ownership_pct == claim.ownership_pct
            )
        if claim.valid_from is None:
            statement = statement.where(RelationshipRecord.valid_from.is_(None))
        else:
            statement = statement.where(
                RelationshipRecord.valid_from == claim.valid_from
            )
        if claim.valid_to is None:
            statement = statement.where(RelationshipRecord.valid_to.is_(None))
        else:
            statement = statement.where(RelationshipRecord.valid_to == claim.valid_to)
        return statement

    def upsert_relationship(self, relationship: Relationship) -> Relationship:
        with self.Session() as session:
            now = utcnow()
            record = session.get(
                RelationshipRecord,
                relationship.relationship_id,
            )
            if record is None:
                record = RelationshipRecord(
                    relationship_id=relationship.relationship_id,
                    source_entity_id=relationship.source_entity_id,
                    target_entity_id=relationship.target_entity_id,
                    relationship_type=relationship.relationship_type,
                    ownership_pct=relationship.ownership_pct,
                    valid_from=relationship.valid_from,
                    valid_to=relationship.valid_to,
                    confidence=relationship.confidence,
                    extraction_method=relationship.extraction_method,
                    review_status=relationship.review_status,
                    created_at=now,
                    updated_at=now,
                )
                session.add(record)
                session.flush()
            else:
                record.source_entity_id = relationship.source_entity_id
                record.target_entity_id = relationship.target_entity_id
                record.relationship_type = relationship.relationship_type
                record.ownership_pct = relationship.ownership_pct
                record.valid_from = relationship.valid_from
                record.valid_to = relationship.valid_to
                record.confidence = relationship.confidence
                record.extraction_method = relationship.extraction_method
                record.review_status = relationship.review_status
                record.updated_at = now
            self._merge_evidence(
                session,
                relationship.relationship_id,
                relationship.evidence,
            )
            session.commit()
            session.refresh(record)
            return self._relationship_to_schema(session, record)

    def save_claim(self, claim: Relationship) -> tuple[Relationship, bool]:
        """Save an extracted claim, deduplicating by endpoints/type/validity."""
        with self.Session() as session:
            existing = session.scalar(self._natural_relationship_query(claim))
            now = utcnow()
            if existing is not None:
                if claim.confidence > existing.confidence:
                    existing.confidence = claim.confidence
                existing.updated_at = now
                self._merge_evidence(
                    session,
                    existing.relationship_id,
                    claim.evidence,
                )
                session.commit()
                session.refresh(existing)
                return self._relationship_to_schema(session, existing), False

            record = RelationshipRecord(
                relationship_id=claim.relationship_id,
                source_entity_id=claim.source_entity_id,
                target_entity_id=claim.target_entity_id,
                relationship_type=claim.relationship_type,
                ownership_pct=claim.ownership_pct,
                valid_from=claim.valid_from,
                valid_to=claim.valid_to,
                confidence=claim.confidence,
                extraction_method=claim.extraction_method,
                review_status=claim.review_status,
                created_at=now,
                updated_at=now,
            )
            session.add(record)
            session.flush()
            self._merge_evidence(session, record.relationship_id, claim.evidence)
            session.commit()
            session.refresh(record)
            return self._relationship_to_schema(session, record), True

    def get_relationship(self, relationship_id: str) -> Relationship:
        with self.Session() as session:
            record = session.get(RelationshipRecord, relationship_id)
            if record is None:
                raise NotFoundError(f"Relationship not found: {relationship_id}")
            return self._relationship_to_schema(session, record)

    def update_relationship_review(
        self,
        relationship_id: str,
        decision: str,
    ) -> Relationship:
        if decision not in {"accepted", "rejected"}:
            raise ConflictError(f"Unsupported relationship review decision: {decision}")
        with self.Session() as session:
            record = session.get(RelationshipRecord, relationship_id)
            if record is None:
                raise NotFoundError(f"Relationship not found: {relationship_id}")
            record.review_status = decision
            record.updated_at = utcnow()
            session.commit()
            session.refresh(record)
            return self._relationship_to_schema(session, record)

    def list_relationships(
        self,
        *,
        relationship_types: list[str] | None = None,
        as_of: datetime | None = None,
        accepted_only: bool = False,
        include_rejected: bool = False,
        entity_id: str | None = None,
    ) -> list[Relationship]:
        with self.Session() as session:
            statement = select(RelationshipRecord)
            if accepted_only:
                statement = statement.where(
                    RelationshipRecord.review_status == "accepted"
                )
            elif not include_rejected:
                statement = statement.where(
                    RelationshipRecord.review_status != "rejected"
                )
            if relationship_types:
                statement = statement.where(
                    RelationshipRecord.relationship_type.in_(relationship_types)
                )
            if entity_id is not None:
                statement = statement.where(
                    or_(
                        RelationshipRecord.source_entity_id == entity_id,
                        RelationshipRecord.target_entity_id == entity_id,
                    )
                )
            records = session.scalars(
                statement.order_by(RelationshipRecord.relationship_id)
            ).all()
            relationships = [
                self._relationship_to_schema(session, record)
                for record in records
            ]

        if as_of is not None:
            point_in_time = ensure_utc(as_of)
            relationships = [
                item
                for item in relationships
                if (item.valid_from is None or item.valid_from <= point_in_time)
                and (item.valid_to is None or point_in_time < item.valid_to)
            ]
        return relationships
