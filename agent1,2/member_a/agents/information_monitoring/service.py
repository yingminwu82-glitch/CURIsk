from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import httpx

from shared.common.errors import BadRequestError
from shared.common.ids import (
    new_id,
    stable_document_id,
    stable_revision_id,
)
from shared.common.text import normalize_key
from shared.common.time import ensure_utc, utcnow
from shared.schemas.common import ErrorItem
from shared.schemas.monitoring import (
    AvailabilityStatus,
    ChangeType,
    CoverageSummary,
    DocumentChange,
    DocumentRevision,
    MonitoringDocument,
    MonitoringRun,
    RunCounts,
    RunMode,
    RunStatus,
    SourceConfig,
    SourceHealth,
    SourceHealthStatus,
    SourceMetadata,
    SourceRunResult,
    WatchProfile,
    WatchProfileCreate,
)

from .adapters import SourceAdapterError, build_adapter
from .normalizer import (
    NormalizedDocument,
    diff_document_fields,
    normalize_raw_document,
)
from .repository import MonitoringRepository

logger = logging.getLogger(__name__)
UTC = timezone.utc


class MonitoringService:
    def __init__(
        self,
        repository: MonitoringRepository,
        *,
        project_root: Path,
        sources: list[SourceConfig] | None = None,
        seed_targets: list[WatchProfileCreate] | None = None,
        client: httpx.Client | None = None,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.repository = repository
        self.project_root = Path(project_root)
        self.client = client or httpx.Client(
            timeout=20.0,
            follow_redirects=True,
            headers={"User-Agent": "FraudRadar2.0-Agent1/1.0"},
        )
        self.clock = clock
        if sources:
            self.repository.upsert_sources(sources)
        if seed_targets and not self.repository.list_targets():
            for profile in seed_targets:
                self.repository.upsert_target(profile)
            if self.repository.list_all_documents():
                self.refresh_target_links()

    def _now(self) -> datetime:
        return ensure_utc(self.clock())

    # ------------------------------------------------------------------
    # Sources and coverage
    # ------------------------------------------------------------------
    def list_sources(self, *, enabled_only: bool = False) -> list[SourceHealth]:
        return self.repository.list_sources(enabled_only=enabled_only)

    def get_source(self, source_id: str) -> SourceHealth:
        return self.repository.get_source(source_id)

    def coverage(self) -> CoverageSummary:
        sources = self.repository.list_sources()
        enabled = [item for item in sources if item.enabled]
        covered = [
            item
            for item in enabled
            if item.health_status == SourceHealthStatus.HEALTHY
            and item.last_success_at is not None
        ]
        failed = [
            item
            for item in enabled
            if item.health_status == SourceHealthStatus.FAILED
        ]
        never = [
            item
            for item in enabled
            if item.health_status == SourceHealthStatus.NEVER
        ]
        ratio = len(covered) / len(enabled) if enabled else 0.0
        return CoverageSummary(
            generated_at=self._now(),
            total_sources=len(sources),
            enabled_sources=len(enabled),
            covered_sources=len(covered),
            failed_sources=len(failed),
            never_attempted_sources=len(never),
            disabled_sources=len(sources) - len(enabled),
            coverage_ratio=ratio,
            sources=sources,
        )

    # ------------------------------------------------------------------
    # Watch profiles and target linking
    # ------------------------------------------------------------------
    def upsert_target(self, create: WatchProfileCreate) -> WatchProfile:
        profile = self.repository.upsert_target(create)
        self.refresh_target_links()
        return self.repository.get_target(profile.target_id)

    def list_targets(self, *, active_only: bool = False) -> list[WatchProfile]:
        return self.repository.list_targets(active_only=active_only)

    def get_target(self, target_id: str) -> WatchProfile:
        return self.repository.get_target(target_id)

    @staticmethod
    def _profile_terms(profile: WatchProfile) -> list[str]:
        terms: list[str] = []
        for value in [
            *profile.company_names,
            *profile.stock_codes,
            *([profile.industry] if profile.industry else []),
            *profile.keywords_include,
        ]:
            if value and value not in terms:
                terms.append(value)
        return terms

    @staticmethod
    def _text_matches(
        profile: WatchProfile,
        *,
        source_id: str,
        title: str,
        content: str,
    ) -> list[str]:
        if profile.source_ids and source_id not in profile.source_ids:
            return []
        text = normalize_key(f"{title}\n{content}")
        excludes = [
            normalize_key(term)
            for term in profile.keywords_exclude
            if term and normalize_key(term)
        ]
        if any(term in text for term in excludes):
            return []
        matched: list[str] = []
        for term in MonitoringService._profile_terms(profile):
            key = normalize_key(term)
            if key and key in text and term not in matched:
                matched.append(term)
        return matched

    def _link_targets(
        self,
        *,
        source_id: str,
        title: str,
        content: str,
        profiles: list[WatchProfile] | None = None,
    ) -> tuple[list[str], list[str]]:
        active_profiles = (
            profiles
            if profiles is not None
            else self.repository.list_targets(active_only=True)
        )
        target_ids: list[str] = []
        keywords: list[str] = []
        for profile in active_profiles:
            matched = self._text_matches(
                profile,
                source_id=source_id,
                title=title,
                content=content,
            )
            if matched:
                target_ids.append(profile.target_id)
                for term in matched:
                    if term not in keywords:
                        keywords.append(term)
        return sorted(set(target_ids)), keywords

    def refresh_target_links(self) -> int:
        """Recompute retrieval hints after profiles change.

        This is intentionally separate from entity matching. A target keyword
        hit is only a retrieval hint; Agent 2 makes the authoritative entity
        decision later.
        """
        profiles = self.repository.list_targets(active_only=True)
        documents = self.repository.list_all_documents()
        changed = 0
        for document in documents:
            target_ids, keywords = self._link_targets(
                source_id=document.source.source_id,
                title=document.title,
                content=document.content,
                profiles=profiles,
            )
            if set(target_ids) == set(document.retrieval_target_ids) and set(
                keywords
            ) == set(document.matched_keywords):
                continue
            self.repository.set_target_links(
                document.document_id,
                target_ids=target_ids,
                matched_keywords=keywords,
            )
            changed += 1
        return changed

    # ------------------------------------------------------------------
    # Runs
    # ------------------------------------------------------------------
    def _resolve_run_scope(
        self,
        target_ids: list[str] | None,
        source_ids: list[str] | None,
    ) -> tuple[list[str], list[str]]:
        all_targets = self.repository.list_targets()
        all_sources = self.repository.list_sources()
        source_map = {item.source_id: item for item in all_sources}
        target_map = {item.target_id: item for item in all_targets}

        if target_ids:
            missing = [item for item in target_ids if item not in target_map]
            if missing:
                raise BadRequestError(
                    f"Unknown target_ids: {', '.join(missing)}",
                    code="unknown_target",
                )
            selected_target_ids = target_ids
        else:
            selected_target_ids = [
                item.target_id for item in all_targets if item.active
            ]

        if source_ids:
            missing_sources = [item for item in source_ids if item not in source_map]
            if missing_sources:
                raise BadRequestError(
                    f"Unknown source_ids: {', '.join(missing_sources)}",
                    code="unknown_source",
                )
            disabled = [
                item for item in source_ids if not source_map[item].enabled
            ]
            if disabled:
                raise BadRequestError(
                    f"Source is disabled: {', '.join(disabled)}",
                    code="source_disabled",
                )
            selected_source_ids = source_ids
        else:
            selected_source_ids = [
                item.source_id for item in all_sources if item.enabled
            ]

        return selected_target_ids, selected_source_ids

    def create_run(
        self,
        *,
        target_ids: list[str] | None = None,
        source_ids: list[str] | None = None,
        mode: RunMode = RunMode.INCREMENTAL,
    ) -> MonitoringRun:
        selected_targets, selected_sources = self._resolve_run_scope(
            target_ids,
            source_ids,
        )
        now = self._now()
        run = MonitoringRun(
            run_id=new_id("run"),
            status=RunStatus.QUEUED,
            mode=mode,
            target_ids=selected_targets,
            source_ids=selected_sources,
            created_at=now,
        )
        self.repository.insert_run(run)
        return run

    @staticmethod
    def _source_error(
        source_id: str,
        code: str,
        message: str,
        *,
        retryable: bool,
    ) -> ErrorItem:
        return ErrorItem(
            code=code,
            message=message,
            source_id=source_id,
            retryable=retryable,
        )

    def _build_document(
        self,
        *,
        document_id: str,
        revision_id: str,
        revision_no: int,
        normalized: NormalizedDocument,
        source: SourceHealth,
        created_at: datetime,
        updated_at: datetime,
    ) -> MonitoringDocument:
        return MonitoringDocument(
            document_id=document_id,
            revision_id=revision_id,
            revision_no=revision_no,
            source=SourceMetadata(
                source_id=source.source_id,
                source_name=source.source_name,
                source_type=source.source_type,
            ),
            title=normalized.title,
            content=normalized.content,
            published_at=normalized.published_at,
            fetched_at=normalized.fetched_at,
            url=normalized.url,
            canonical_url=normalized.canonical_url,
            source_item_id=normalized.source_item_id,
            content_hash=normalized.content_hash,
            language=normalized.language,
            retrieval_target_ids=[],
            matched_keywords=[],
            raw_payload=normalized.raw_payload,
            availability_status=AvailabilityStatus.ACTIVE,
            created_at=created_at,
            updated_at=updated_at,
        )

    def execute_run(self, run_id: str) -> MonitoringRun:
        run = self.repository.get_run(run_id)
        if run.status != RunStatus.QUEUED:
            return run

        run.status = RunStatus.RUNNING
        run.started_at = self._now()
        self.repository.update_run(run)

        profiles = self.repository.list_targets(active_only=True)
        all_sources = {item.source_id: item for item in self.repository.list_sources()}
        selected_sources = [
            all_sources[source_id]
            for source_id in run.source_ids
            if source_id in all_sources
        ]

        changes = list(run.changes)
        errors = list(run.errors)
        source_results = list(run.source_results)
        counts = RunCounts(
            new_documents=run.counts.new_documents,
            updated_documents=run.counts.updated_documents,
            unchanged_documents=run.counts.unchanged_documents,
            failed_sources=run.counts.failed_sources,
        )

        if not selected_sources:
            errors.append(
                ErrorItem(
                    code="no_sources",
                    message="No enabled sources were selected for this run.",
                )
            )
            run.status = RunStatus.FAILED
            run.errors = errors
            run.finished_at = self._now()
            self.repository.update_run(run)
            return run

        for source in selected_sources:
            source_started = self._now()
            source_new = 0
            source_updated = 0
            source_unchanged = 0
            source_item_errors: list[ErrorItem] = []
            source_error: ErrorItem | None = None
            raw_documents = []

            try:
                adapter = build_adapter(
                    source,
                    client=self.client,
                    project_root=self.project_root,
                )
                raw_documents = adapter.fetch(source)
            except SourceAdapterError as exc:
                source_error = self._source_error(
                    source.source_id,
                    exc.code,
                    exc.message,
                    retryable=exc.retryable,
                )
            except Exception as exc:  # pragma: no cover - defensive boundary
                logger.exception(
                    "Unexpected adapter error for source %s",
                    source.source_id,
                )
                source_error = self._source_error(
                    source.source_id,
                    "source_unexpected_error",
                    f"Unexpected source error: {exc}",
                    retryable=True,
                )

            if source_error is None:
                for raw in raw_documents:
                    fetched_at = self._now()
                    try:
                        normalized = normalize_raw_document(
                            raw,
                            fetched_at=fetched_at,
                        )
                        existing = self.repository.find_document_by_identity(
                            source.source_id,
                            normalized.source_item_id,
                        )
                        target_ids, matched_keywords = self._link_targets(
                            source_id=source.source_id,
                            title=normalized.title,
                            content=normalized.content,
                            profiles=profiles,
                        )

                        if existing is None:
                            document_id = stable_document_id(
                                source.source_id,
                                normalized.source_item_id,
                            )
                            revision_id = stable_revision_id(document_id, 1)
                            document = self._build_document(
                                document_id=document_id,
                                revision_id=revision_id,
                                revision_no=1,
                                normalized=normalized,
                                source=source,
                                created_at=fetched_at,
                                updated_at=fetched_at,
                            )
                            document.retrieval_target_ids = target_ids
                            document.matched_keywords = matched_keywords
                            self.repository.insert_document(
                                document,
                                changed_fields=[],
                            )
                            changes.append(
                                DocumentChange(
                                    document_id=document.document_id,
                                    revision_id=document.revision_id,
                                    revision_no=document.revision_no,
                                    source_id=source.source_id,
                                    change_type=ChangeType.NEW,
                                    changed_fields=[],
                                    previous_revision_id=None,
                                    detected_at=fetched_at,
                                )
                            )
                            source_new += 1
                        else:
                            changed_fields = diff_document_fields(
                                existing,
                                normalized,
                            )
                            if not changed_fields:
                                self.repository.touch_document(
                                    existing.document_id,
                                    normalized.fetched_at,
                                )
                                source_unchanged += 1
                                continue

                            revision_no = existing.revision_no + 1
                            revision_id = stable_revision_id(
                                existing.document_id,
                                revision_no,
                            )
                            document = self._build_document(
                                document_id=existing.document_id,
                                revision_id=revision_id,
                                revision_no=revision_no,
                                normalized=normalized,
                                source=source,
                                created_at=existing.created_at,
                                updated_at=fetched_at,
                            )
                            document.retrieval_target_ids = target_ids
                            document.matched_keywords = matched_keywords
                            self.repository.update_document(
                                document,
                                changed_fields=changed_fields,
                            )
                            changes.append(
                                DocumentChange(
                                    document_id=document.document_id,
                                    revision_id=document.revision_id,
                                    revision_no=document.revision_no,
                                    source_id=source.source_id,
                                    change_type=ChangeType.UPDATED,
                                    changed_fields=changed_fields,
                                    previous_revision_id=existing.revision_id,
                                    detected_at=fetched_at,
                                )
                            )
                            source_updated += 1
                    except Exception as exc:  # pragma: no cover - defensive boundary
                        logger.exception(
                            "Failed to process source item %s from %s",
                            raw.source_item_id,
                            source.source_id,
                        )
                        source_item_errors.append(
                            self._source_error(
                                source.source_id,
                                "document_processing_error",
                                f"Failed to process item {raw.source_item_id}: {exc}",
                                retryable=True,
                            )
                        )

            source_finished = self._now()
            if source_error is None and source_item_errors:
                source_error = source_item_errors[0]

            if source_error is not None:
                source_status = "failed"
                errors.extend([source_error, *source_item_errors[1:]])
                self.repository.record_source_failure(
                    source.source_id,
                    attempted_at=source_started,
                    error=source_error,
                )
                counts.failed_sources += 1
            else:
                source_status = "success"
                self.repository.record_source_success(
                    source.source_id,
                    attempted_at=source_started,
                    success_at=source_finished,
                    document_count=len(raw_documents),
                )

            source_results.append(
                SourceRunResult(
                    source_id=source.source_id,
                    status=source_status,
                    new_documents=source_new,
                    updated_documents=source_updated,
                    unchanged_documents=source_unchanged,
                    error=source_error,
                    started_at=source_started,
                    finished_at=source_finished,
                )
            )
            counts.new_documents += source_new
            counts.updated_documents += source_updated
            counts.unchanged_documents += source_unchanged

            run.source_results = source_results
            run.changes = changes
            run.errors = errors
            run.counts = counts
            self.repository.update_run(run)

        if not source_results:
            run.status = RunStatus.FAILED
        elif all(item.status == "success" for item in source_results):
            run.status = RunStatus.SUCCESS
        elif any(item.status == "success" for item in source_results):
            run.status = RunStatus.PARTIAL
        else:
            run.status = RunStatus.FAILED

        run.finished_at = self._now()
        run.source_results = source_results
        run.changes = changes
        run.errors = errors
        run.counts = counts
        self.repository.update_run(run)
        return run

    def run_once(
        self,
        *,
        target_ids: list[str] | None = None,
        source_ids: list[str] | None = None,
        mode: RunMode = RunMode.INCREMENTAL,
    ) -> MonitoringRun:
        run = self.create_run(
            target_ids=target_ids,
            source_ids=source_ids,
            mode=mode,
        )
        return self.execute_run(run.run_id)

    def get_run(self, run_id: str) -> MonitoringRun:
        return self.repository.get_run(run_id)

    def list_runs(
        self,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[MonitoringRun], int]:
        return self.repository.list_runs(limit=limit, offset=offset)

    # ------------------------------------------------------------------
    # Read-side helpers
    # ------------------------------------------------------------------
    def get_document(self, document_id: str) -> MonitoringDocument:
        return self.repository.get_document(document_id)

    def list_documents(
        self,
        *,
        target_id: str | None = None,
        source_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[MonitoringDocument], int]:
        return self.repository.list_documents(
            target_id=target_id,
            source_id=source_id,
            limit=limit,
            offset=offset,
        )

    def list_document_revisions(self, document_id: str) -> list[DocumentRevision]:
        return self.repository.list_document_revisions(document_id)

    def close(self) -> None:
        self.client.close()
        self.repository.close()
