from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from shared.common.errors import ConflictError, NotFoundError
from shared.common.ids import new_id
from shared.common.time import ensure_utc, utcnow
from shared.db import create_db_engine
from shared.schemas.common import ErrorItem
from shared.schemas.monitoring import (
    MonitoringDocument,
    MonitoringRun,
    SourceConfig,
    SourceHealth,
    SourceHealthStatus,
    SourceMetadata,
    SourceRunResult,
    WatchProfile,
    WatchProfileCreate,
    DocumentChange,
    DocumentRevision,
    RunCounts,
)

from .models import (
    Base,
    DocumentRecord,
    DocumentRevisionRecord,
    DocumentTargetRecord,
    RunRecord,
    SourceRecord,
    WatchProfileRecord,
)

UTC = timezone.utc


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return ensure_utc(value)


class MonitoringRepository:
    def __init__(self, database_url: str) -> None:
        self.engine = create_db_engine(database_url)
        self.Session = sessionmaker(
            self.engine,
            expire_on_commit=False,
            future=True,
        )
        Base.metadata.create_all(self.engine)

    def close(self) -> None:
        self.engine.dispose()

    # ------------------------------------------------------------------
    # Source registry and health
    # ------------------------------------------------------------------
    def upsert_sources(self, sources: list[SourceConfig]) -> None:
        with self.Session() as session:
            for config in sources:
                row = session.get(SourceRecord, config.source_id)
                if row is None:
                    row = SourceRecord(
                        source_id=config.source_id,
                        source_name=config.source_name,
                        source_type=config.source_type.value,
                        adapter=config.adapter,
                        enabled=config.enabled,
                        schedule_seconds=config.schedule_seconds,
                        endpoint=config.endpoint,
                        config_json=dict(config.config),
                        health_status=SourceHealthStatus.NEVER.value,
                        cursor_json={},
                    )
                    session.add(row)
                else:
                    row.source_name = config.source_name
                    row.source_type = config.source_type.value
                    row.adapter = config.adapter
                    row.enabled = config.enabled
                    row.schedule_seconds = config.schedule_seconds
                    row.endpoint = config.endpoint
                    row.config_json = dict(config.config)
                row.updated_at = utcnow()
            session.commit()

    def _source_to_schema(self, row: SourceRecord) -> SourceHealth:
        return SourceHealth(
            source_id=row.source_id,
            source_name=row.source_name,
            source_type=row.source_type,
            adapter=row.adapter,
            enabled=row.enabled,
            schedule_seconds=row.schedule_seconds,
            endpoint=row.endpoint,
            config=dict(row.config_json or {}),
            last_attempt_at=_as_utc(row.last_attempt_at),
            last_success_at=_as_utc(row.last_success_at),
            health_status=row.health_status,
            consecutive_failures=row.consecutive_failures,
            last_error=(
                ErrorItem.model_validate(row.last_error_json)
                if row.last_error_json
                else None
            ),
            last_document_count=row.last_document_count,
        )

    def list_sources(self, *, enabled_only: bool = False) -> list[SourceHealth]:
        with self.Session() as session:
            statement = select(SourceRecord).order_by(SourceRecord.source_id)
            if enabled_only:
                statement = statement.where(SourceRecord.enabled.is_(True))
            rows = session.scalars(statement).all()
            return [self._source_to_schema(row) for row in rows]

    def get_source(self, source_id: str) -> SourceHealth:
        with self.Session() as session:
            row = session.get(SourceRecord, source_id)
            if row is None:
                raise NotFoundError(f"Source not found: {source_id}")
            return self._source_to_schema(row)

    def record_source_success(
        self,
        source_id: str,
        *,
        attempted_at: datetime,
        success_at: datetime,
        document_count: int,
    ) -> None:
        with self.Session() as session:
            row = session.get(SourceRecord, source_id)
            if row is None:
                raise NotFoundError(f"Source not found: {source_id}")
            attempted = ensure_utc(attempted_at)
            success = ensure_utc(success_at)
            row.last_attempt_at = attempted
            row.last_success_at = success
            row.health_status = SourceHealthStatus.HEALTHY.value
            row.consecutive_failures = 0
            row.last_error_json = None
            row.last_document_count = document_count
            row.cursor_json = {"last_success_at": success.isoformat()}
            row.updated_at = success
            session.commit()

    def record_source_failure(
        self,
        source_id: str,
        *,
        attempted_at: datetime,
        error: ErrorItem,
    ) -> None:
        with self.Session() as session:
            row = session.get(SourceRecord, source_id)
            if row is None:
                raise NotFoundError(f"Source not found: {source_id}")
            row.last_attempt_at = ensure_utc(attempted_at)
            row.health_status = SourceHealthStatus.FAILED.value
            row.consecutive_failures = (row.consecutive_failures or 0) + 1
            row.last_error_json = error.model_dump(mode="json")
            row.last_document_count = 0
            row.updated_at = ensure_utc(attempted_at)
            session.commit()

    # ------------------------------------------------------------------
    # Watch profiles
    # ------------------------------------------------------------------
    def upsert_target(self, create: WatchProfileCreate) -> WatchProfile:
        with self.Session() as session:
            target_id = create.target_id or new_id("tgt")
            row = session.get(WatchProfileRecord, target_id)
            now = utcnow()
            payload = create.model_dump(mode="json", exclude={"target_id"})
            if row is None:
                row = WatchProfileRecord(
                    target_id=target_id,
                    label=create.label,
                    payload_json=payload,
                    version=1,
                    active=create.active,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.label = create.label
                row.payload_json = payload
                row.active = create.active
                row.version = (row.version or 0) + 1
                row.updated_at = now
            session.commit()
            session.refresh(row)
            return self._target_to_schema(row)

    def _target_to_schema(self, row: WatchProfileRecord) -> WatchProfile:
        payload: dict[str, Any] = dict(row.payload_json or {})
        return WatchProfile(
            target_id=row.target_id,
            version=row.version,
            created_at=_as_utc(row.created_at),
            updated_at=_as_utc(row.updated_at),
            **payload,
        )

    def list_targets(
        self,
        *,
        active_only: bool = False,
        target_ids: list[str] | None = None,
    ) -> list[WatchProfile]:
        with self.Session() as session:
            statement = select(WatchProfileRecord).order_by(
                WatchProfileRecord.target_id
            )
            if active_only:
                statement = statement.where(WatchProfileRecord.active.is_(True))
            if target_ids is not None:
                statement = statement.where(
                    WatchProfileRecord.target_id.in_(target_ids)
                )
            rows = session.scalars(statement).all()
            return [self._target_to_schema(row) for row in rows]

    def get_target(self, target_id: str) -> WatchProfile:
        with self.Session() as session:
            row = session.get(WatchProfileRecord, target_id)
            if row is None:
                raise NotFoundError(f"Watch profile not found: {target_id}")
            return self._target_to_schema(row)

    # ------------------------------------------------------------------
    # Runs
    # ------------------------------------------------------------------
    def insert_run(self, run: MonitoringRun) -> None:
        with self.Session() as session:
            row = RunRecord(
                run_id=run.run_id,
                status=run.status.value,
                mode=run.mode.value,
                target_ids_json=list(run.target_ids),
                source_ids_json=list(run.source_ids),
                created_at=run.created_at,
                started_at=run.started_at,
                finished_at=run.finished_at,
                new_documents=run.counts.new_documents,
                updated_documents=run.counts.updated_documents,
                unchanged_documents=run.counts.unchanged_documents,
                failed_sources=run.counts.failed_sources,
                source_results_json=[
                    item.model_dump(mode="json") for item in run.source_results
                ],
                changes_json=[
                    item.model_dump(mode="json") for item in run.changes
                ],
                errors_json=[
                    item.model_dump(mode="json") for item in run.errors
                ],
            )
            session.add(row)
            session.commit()

    def update_run(self, run: MonitoringRun) -> None:
        with self.Session() as session:
            row = session.get(RunRecord, run.run_id)
            if row is None:
                raise NotFoundError(f"Run not found: {run.run_id}")
            row.status = run.status.value
            row.mode = run.mode.value
            row.target_ids_json = list(run.target_ids)
            row.source_ids_json = list(run.source_ids)
            row.started_at = run.started_at
            row.finished_at = run.finished_at
            row.new_documents = run.counts.new_documents
            row.updated_documents = run.counts.updated_documents
            row.unchanged_documents = run.counts.unchanged_documents
            row.failed_sources = run.counts.failed_sources
            row.source_results_json = [
                item.model_dump(mode="json") for item in run.source_results
            ]
            row.changes_json = [item.model_dump(mode="json") for item in run.changes]
            row.errors_json = [item.model_dump(mode="json") for item in run.errors]
            session.commit()

    def _run_to_schema(self, row: RunRecord) -> MonitoringRun:
        return MonitoringRun(
            run_id=row.run_id,
            status=row.status,
            mode=row.mode,
            target_ids=list(row.target_ids_json or []),
            source_ids=list(row.source_ids_json or []),
            created_at=_as_utc(row.created_at),
            started_at=_as_utc(row.started_at),
            finished_at=_as_utc(row.finished_at),
            counts=RunCounts(
                new_documents=row.new_documents,
                updated_documents=row.updated_documents,
                unchanged_documents=row.unchanged_documents,
                failed_sources=row.failed_sources,
            ),
            source_results=[
                SourceRunResult.model_validate(item)
                for item in (row.source_results_json or [])
            ],
            changes=[
                DocumentChange.model_validate(item)
                for item in (row.changes_json or [])
            ],
            errors=[
                ErrorItem.model_validate(item) for item in (row.errors_json or [])
            ],
        )

    def get_run(self, run_id: str) -> MonitoringRun:
        with self.Session() as session:
            row = session.get(RunRecord, run_id)
            if row is None:
                raise NotFoundError(f"Run not found: {run_id}")
            return self._run_to_schema(row)

    def list_runs(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[MonitoringRun], int]:
        with self.Session() as session:
            total = session.scalar(select(func.count()).select_from(RunRecord)) or 0
            rows = session.scalars(
                select(RunRecord)
                .order_by(
                    RunRecord.created_at.desc(),
                    RunRecord.run_id.desc(),
                )
                .limit(limit)
                .offset(offset)
            ).all()
            return [self._run_to_schema(row) for row in rows], total

    # ------------------------------------------------------------------
    # Documents and revisions
    # ------------------------------------------------------------------
    def _document_to_schema(
        self,
        row: DocumentRecord,
        target_ids: list[str],
    ) -> MonitoringDocument:
        return MonitoringDocument(
            document_id=row.document_id,
            revision_id=row.current_revision_id,
            revision_no=row.current_revision_no,
            source=SourceMetadata(
                source_id=row.source_id,
                source_name=row.source_name,
                source_type=row.source_type,
            ),
            title=row.title,
            content=row.content,
            published_at=_as_utc(row.published_at),
            fetched_at=_as_utc(row.fetched_at),
            url=row.url,
            canonical_url=row.canonical_url,
            source_item_id=row.source_item_id,
            content_hash=row.content_hash,
            language=row.language,
            retrieval_target_ids=target_ids,
            matched_keywords=list(row.matched_keywords_json or []),
            raw_payload=dict(row.raw_payload_json) if row.raw_payload_json else None,
            availability_status=row.availability_status,
            created_at=_as_utc(row.created_at),
            updated_at=_as_utc(row.updated_at),
        )

    def _revision_to_schema(self, row: DocumentRevisionRecord) -> DocumentRevision:
        return DocumentRevision(
            revision_id=row.revision_id,
            document_id=row.document_id,
            revision_no=row.revision_no,
            title=row.title,
            content=row.content,
            published_at=_as_utc(row.published_at),
            fetched_at=_as_utc(row.fetched_at),
            url=row.url,
            canonical_url=row.canonical_url,
            source_item_id=row.source_item_id,
            content_hash=row.content_hash,
            raw_payload=(
                dict(row.raw_payload_json) if row.raw_payload_json else None
            ),
            changed_fields=list(row.changed_fields_json or []),
            created_at=_as_utc(row.created_at),
        )

    def _target_map(
        self,
        session: Session,
        document_ids: list[str],
    ) -> dict[str, list[str]]:
        if not document_ids:
            return {}
        rows = session.execute(
            select(DocumentTargetRecord.document_id, DocumentTargetRecord.target_id)
            .where(DocumentTargetRecord.document_id.in_(document_ids))
            .order_by(DocumentTargetRecord.target_id)
        ).all()
        result: dict[str, list[str]] = {document_id: [] for document_id in document_ids}
        for document_id, target_id in rows:
            result.setdefault(document_id, []).append(target_id)
        return result

    def find_document_by_identity(
        self,
        source_id: str,
        source_item_id: str,
    ) -> MonitoringDocument | None:
        with self.Session() as session:
            row = session.scalar(
                select(DocumentRecord).where(
                    DocumentRecord.source_id == source_id,
                    DocumentRecord.source_item_id == source_item_id,
                )
            )
            if row is None:
                return None
            target_map = self._target_map(session, [row.document_id])
            return self._document_to_schema(
                row,
                target_map.get(row.document_id, []),
            )

    def _replace_target_links(
        self,
        session: Session,
        document_id: str,
        target_ids: list[str],
    ) -> None:
        session.execute(
            delete(DocumentTargetRecord).where(
                DocumentTargetRecord.document_id == document_id
            )
        )
        for target_id in sorted(set(target_ids)):
            session.add(
                DocumentTargetRecord(
                    document_id=document_id,
                    target_id=target_id,
                )
            )

    def insert_document(
        self,
        document: MonitoringDocument,
        *,
        changed_fields: list[str],
    ) -> None:
        with self.Session() as session:
            row = DocumentRecord(
                document_id=document.document_id,
                source_id=document.source.source_id,
                source_name=document.source.source_name,
                source_type=document.source.source_type.value,
                source_item_id=document.source_item_id,
                url=document.url,
                canonical_url=document.canonical_url,
                title=document.title,
                content=document.content,
                published_at=document.published_at,
                fetched_at=document.fetched_at,
                language=document.language,
                content_hash=document.content_hash,
                raw_payload_json=document.raw_payload,
                current_revision_id=document.revision_id,
                current_revision_no=document.revision_no,
                availability_status=document.availability_status.value,
                matched_keywords_json=list(document.matched_keywords),
                created_at=document.created_at,
                updated_at=document.updated_at,
            )
            revision = DocumentRevisionRecord(
                revision_id=document.revision_id,
                document_id=document.document_id,
                revision_no=document.revision_no,
                title=document.title,
                content=document.content,
                published_at=document.published_at,
                fetched_at=document.fetched_at,
                url=document.url,
                canonical_url=document.canonical_url,
                source_item_id=document.source_item_id,
                content_hash=document.content_hash,
                raw_payload_json=document.raw_payload,
                changed_fields_json=list(changed_fields),
                created_at=document.created_at,
            )
            session.add(row)
            session.add(revision)
            self._replace_target_links(
                session,
                document.document_id,
                document.retrieval_target_ids,
            )
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise ConflictError(
                    f"Document already exists for {document.source_item_id}"
                ) from exc

    def update_document(
        self,
        document: MonitoringDocument,
        *,
        changed_fields: list[str],
    ) -> None:
        with self.Session() as session:
            row = session.get(DocumentRecord, document.document_id)
            if row is None:
                raise NotFoundError(f"Document not found: {document.document_id}")
            row.source_name = document.source.source_name
            row.source_type = document.source.source_type.value
            row.url = document.url
            row.canonical_url = document.canonical_url
            row.title = document.title
            row.content = document.content
            row.published_at = document.published_at
            row.fetched_at = document.fetched_at
            row.language = document.language
            row.content_hash = document.content_hash
            row.raw_payload_json = document.raw_payload
            row.current_revision_id = document.revision_id
            row.current_revision_no = document.revision_no
            row.availability_status = document.availability_status.value
            row.matched_keywords_json = list(document.matched_keywords)
            row.updated_at = document.updated_at
            revision = DocumentRevisionRecord(
                revision_id=document.revision_id,
                document_id=document.document_id,
                revision_no=document.revision_no,
                title=document.title,
                content=document.content,
                published_at=document.published_at,
                fetched_at=document.fetched_at,
                url=document.url,
                canonical_url=document.canonical_url,
                source_item_id=document.source_item_id,
                content_hash=document.content_hash,
                raw_payload_json=document.raw_payload,
                changed_fields_json=list(changed_fields),
                created_at=document.updated_at,
            )
            session.add(revision)
            self._replace_target_links(
                session,
                document.document_id,
                document.retrieval_target_ids,
            )
            session.commit()

    def touch_document(self, document_id: str, fetched_at: datetime) -> None:
        with self.Session() as session:
            row = session.get(DocumentRecord, document_id)
            if row is None:
                raise NotFoundError(f"Document not found: {document_id}")
            row.fetched_at = ensure_utc(fetched_at)
            session.commit()

    def set_target_links(
        self,
        document_id: str,
        *,
        target_ids: list[str],
        matched_keywords: list[str],
    ) -> None:
        with self.Session() as session:
            row = session.get(DocumentRecord, document_id)
            if row is None:
                raise NotFoundError(f"Document not found: {document_id}")
            self._replace_target_links(session, document_id, target_ids)
            row.matched_keywords_json = list(matched_keywords)
            row.updated_at = utcnow()
            session.commit()

    def get_document(self, document_id: str) -> MonitoringDocument:
        with self.Session() as session:
            row = session.get(DocumentRecord, document_id)
            if row is None:
                raise NotFoundError(f"Document not found: {document_id}")
            target_map = self._target_map(session, [document_id])
            return self._document_to_schema(
                row,
                target_map.get(document_id, []),
            )

    def list_document_revisions(self, document_id: str) -> list[DocumentRevision]:
        with self.Session() as session:
            if session.get(DocumentRecord, document_id) is None:
                raise NotFoundError(f"Document not found: {document_id}")
            rows = session.scalars(
                select(DocumentRevisionRecord)
                .where(DocumentRevisionRecord.document_id == document_id)
                .order_by(DocumentRevisionRecord.revision_no)
            ).all()
            return [self._revision_to_schema(row) for row in rows]

    def list_documents(
        self,
        *,
        target_id: str | None = None,
        source_id: str | None = None,
        limit: int | None = 50,
        offset: int = 0,
    ) -> tuple[list[MonitoringDocument], int]:
        with self.Session() as session:
            statement = select(DocumentRecord)
            count_statement = select(func.count()).select_from(DocumentRecord)
            if target_id is not None:
                statement = statement.join(
                    DocumentTargetRecord,
                    DocumentTargetRecord.document_id == DocumentRecord.document_id,
                ).where(DocumentTargetRecord.target_id == target_id)
                count_statement = count_statement.join(
                    DocumentTargetRecord,
                    DocumentTargetRecord.document_id == DocumentRecord.document_id,
                ).where(DocumentTargetRecord.target_id == target_id)
            if source_id is not None:
                statement = statement.where(DocumentRecord.source_id == source_id)
                count_statement = count_statement.where(
                    DocumentRecord.source_id == source_id
                )
            statement = statement.order_by(
                func.coalesce(
                    DocumentRecord.published_at, DocumentRecord.fetched_at
                ).desc(),
                DocumentRecord.created_at.desc(),
            )
            if limit is not None:
                statement = statement.limit(limit).offset(offset)
            total = session.scalar(count_statement) or 0
            rows = session.scalars(statement).all()
            target_map = self._target_map(
                session,
                [row.document_id for row in rows],
            )
            items = [
                self._document_to_schema(
                    row,
                    target_map.get(row.document_id, []),
                )
                for row in rows
            ]
            return items, total

    def list_all_documents(self) -> list[MonitoringDocument]:
        items, _ = self.list_documents(limit=None)
        return items
