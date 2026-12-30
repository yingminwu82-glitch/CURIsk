"""Agent 3 · Event Detection.

Turns normalized documents into a small set of risk events:

    documents -> LLM/rule extraction -> topic-aware clustering -> Event
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime
from uuid import uuid4

from shared.schemas.models import (
    Document,
    Event,
    EventDetectionResponse,
    EventSeverity,
    EventStatus,
    EventSubtype,
    EventType,
    ReviewItem,
    RiskDimension,
    TimelineEntry,
)
from shared.schemas.taxonomy import dimension_for_subtype

from ...llm import LLMClient
from .rules import (
    detect_event_type,
    has_update_marker,
    severity_for,
    subtype_for_title,
    text_similarity,
    topic_key,
)

SEVERITY_ORDER = {
    EventSeverity.LOW: 0,
    EventSeverity.MEDIUM: 1,
    EventSeverity.HIGH: 2,
    EventSeverity.CRITICAL: 3,
}


@dataclass
class EventCandidate:
    entity_id: str
    event_type: EventType
    event_subtype: EventSubtype
    dimension_id: RiskDimension
    event_title: str
    event_time: date
    event_severity: EventSeverity
    description: str
    document_id: str
    extraction_confidence: float


class EventDetectionService:
    def __init__(
        self,
        llm: LLMClient,
        min_match_confidence: float = 0.6,
        similarity_threshold: float = 0.30,
        max_event_gap_days: int = 14,
    ) -> None:
        self.llm = llm
        self.min_match_confidence = min_match_confidence
        self.similarity_threshold = similarity_threshold
        self.max_event_gap_days = max_event_gap_days

    def detect(
        self,
        documents: list[Document],
        task_id: str | None = None,
        min_match_confidence: float | None = None,
    ) -> EventDetectionResponse:
        threshold = (
            self.min_match_confidence
            if min_match_confidence is None
            else min_match_confidence
        )
        review_items: list[ReviewItem] = []
        ignored_documents: list[str] = []
        candidates: list[EventCandidate] = []

        for document in documents:
            if not document.entity_id:
                review_items.append(
                    ReviewItem(
                        document_id=document.document_id,
                        reason="missing_entity_id",
                        match_confidence=document.match_confidence,
                    )
                )
                continue

            if (
                document.match_confidence is not None
                and document.match_confidence < threshold
            ):
                review_items.append(
                    ReviewItem(
                        document_id=document.document_id,
                        reason="low_entity_match_confidence",
                        detail=document.review_reason,
                        entity_id=document.entity_id,
                        match_confidence=document.match_confidence,
                    )
                )
                continue

            if document.needs_human_review:
                review_items.append(
                    ReviewItem(
                        document_id=document.document_id,
                        reason="entity_match_needs_human_review",
                        detail=document.review_reason,
                        entity_id=document.entity_id,
                        match_confidence=document.match_confidence,
                    )
                )
                continue

            if document.match_decision in {"ambiguous", "unmatched"}:
                review_items.append(
                    ReviewItem(
                        document_id=document.document_id,
                        reason=f"entity_match_{document.match_decision}",
                        detail=document.review_reason,
                        entity_id=document.entity_id,
                        match_confidence=document.match_confidence,
                    )
                )
                continue

            try:
                raw = self.llm.extract_event(document)
            except Exception as exc:  # noqa: BLE001 - report instead of crashing
                review_items.append(
                    ReviewItem(
                        document_id=document.document_id,
                        reason=f"extraction_failed: {type(exc).__name__}: {exc}",
                        entity_id=document.entity_id,
                        match_confidence=document.match_confidence,
                    )
                )
                continue

            if not isinstance(raw, dict):
                review_items.append(
                    ReviewItem(
                        document_id=document.document_id,
                        reason="invalid_llm_response",
                        entity_id=document.entity_id,
                        match_confidence=document.match_confidence,
                    )
                )
                continue

            if raw.get("is_risk_event") is False:
                ignored_documents.append(document.document_id)
                continue

            candidates.append(self._to_candidate(document, raw))

        events = self._cluster(candidates)

        if events and not review_items:
            status = "ok"
        elif events and review_items:
            status = "partial"
        elif review_items:
            status = "error"
        else:
            status = "ok"

        return EventDetectionResponse(
            task_id=task_id or str(uuid4()),
            status=status,
            events=events,
            review_items=review_items,
            ignored_documents=ignored_documents,
        )

    def _to_candidate(
        self, document: Document, raw: dict
    ) -> EventCandidate:
        event_type = _coerce_event_type(
            raw.get("event_type"), document.title
        )
        event_subtype = _coerce_subtype(
            raw.get("event_subtype"), document.title
        )
        event_severity = _coerce_severity(
            raw.get("event_severity"), document.title
        )

        try:
            confidence = float(raw.get("confidence", 0.6))
        except (TypeError, ValueError):
            confidence = 0.6
        confidence = min(1.0, max(0.0, confidence))

        return EventCandidate(
            entity_id=document.entity_id or "UNKNOWN",
            event_type=event_type,
            event_subtype=event_subtype,
            dimension_id=dimension_for_subtype(event_subtype),
            event_title=str(
                raw.get("event_title") or document.title or "Untitled event"
            ),
            event_time=_parse_date(
                raw.get("event_time"), document.published_at.date()
            ),
            event_severity=event_severity,
            description=str(
                raw.get("description") or document.content or document.title
            ),
            document_id=document.document_id,
            extraction_confidence=confidence,
        )

    def _cluster(
        self, candidates: list[EventCandidate]
    ) -> list[Event]:
        clusters: list[list[EventCandidate]] = []

        for candidate in sorted(
            candidates, key=lambda item: (item.event_time, item.document_id)
        ):
            best_index: int | None = None
            best_score = -1.0

            for index, cluster in enumerate(clusters):
                reference = cluster[0]
                if (
                    reference.entity_id != candidate.entity_id
                    or reference.event_type != candidate.event_type
                ):
                    continue
                if (
                    abs((candidate.event_time - reference.event_time).days)
                    > self.max_event_gap_days
                ):
                    continue

                reference_topic = topic_key(reference.event_title)
                candidate_topic = topic_key(candidate.event_title)

                if (
                    reference_topic
                    and candidate_topic
                    and reference_topic != candidate_topic
                ):
                    continue

                if reference_topic and reference_topic == candidate_topic:
                    score = 1.0
                else:
                    score = max(
                        text_similarity(
                            reference.event_title, candidate.event_title
                        ),
                        text_similarity(
                            reference.description, candidate.description
                        ),
                    )
                    if score < self.similarity_threshold:
                        continue

                if score > best_score:
                    best_score = score
                    best_index = index

            if best_index is None:
                clusters.append([candidate])
            else:
                clusters[best_index].append(candidate)

        return [self._build_event(cluster) for cluster in clusters]

    def _build_event(
        self, cluster: list[EventCandidate]
    ) -> Event:
        cluster = sorted(
            cluster, key=lambda item: (item.event_time, item.document_id)
        )
        earliest = cluster[0]
        latest = cluster[-1]
        span_days = (latest.event_time - earliest.event_time).days

        if len(cluster) == 1:
            event_status = EventStatus.NEW
        elif any(
            has_update_marker(item.event_title) for item in cluster[1:]
        ):
            event_status = EventStatus.UPDATE
        elif span_days >= 3:
            event_status = EventStatus.ONGOING
        else:
            event_status = EventStatus.NEW

        document_ids = list(
            dict.fromkeys(item.document_id for item in cluster)
        )
        hash_input = (
            f"{earliest.entity_id}|{earliest.event_type.value}|"
            f"{','.join(sorted(document_ids))}"
        )
        event_id = "evt_" + hashlib.sha1(hash_input.encode()).hexdigest()[:10]

        timeline = [
            TimelineEntry(
                event_time=item.event_time,
                document_id=item.document_id,
                note=item.event_title,
                status=EventStatus.NEW if index == 0 else EventStatus.UPDATE,
            )
            for index, item in enumerate(cluster)
        ]

        severity = max(
            (item.event_severity for item in cluster),
            key=lambda value: SEVERITY_ORDER[value],
        )

        return Event(
            event_id=event_id,
            entity_id=earliest.entity_id,
            event_type=earliest.event_type,
            event_subtype=earliest.event_subtype,
            dimension_id=earliest.dimension_id,
            event_title=earliest.event_title,
            event_time=earliest.event_time,
            event_status=event_status,
            event_severity=severity,
            description=earliest.description,
            document_ids=document_ids,
            timeline=timeline,
            extraction_confidence=max(
                item.extraction_confidence for item in cluster
            ),
        )


def _coerce_event_type(value: object, fallback_title: str) -> EventType:
    try:
        return EventType(str(value).lower())
    except (ValueError, TypeError):
        return detect_event_type(fallback_title)


def _coerce_subtype(value: object, fallback_title: str) -> EventSubtype:
    try:
        return EventSubtype(str(value).lower())
    except (ValueError, TypeError):
        return subtype_for_title(fallback_title)


def _coerce_severity(value: object, fallback_title: str) -> EventSeverity:
    try:
        return EventSeverity(str(value).lower())
    except (ValueError, TypeError):
        return severity_for(fallback_title)


def _parse_date(value: object, fallback: date) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError:
            return fallback
    return fallback
