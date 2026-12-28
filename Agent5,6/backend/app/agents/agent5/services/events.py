"""Corporate event normalization and deduplication.

Normalizes raw Agent 3 events into ``CorporateEvent`` records and classifies
each into a risk dimension. Deduplication removes exact duplicate event ids and
collapses events sharing a cluster into their earliest representative.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.agents.agent5.schemas.corporate import CorporateEvent, RiskEventInput
from app.agents.agent5.services.severity import event_dimension


def normalize_events(events: list[dict]) -> list[CorporateEvent]:
    normalized: list[CorporateEvent] = []
    for raw in events:
        parsed = RiskEventInput.model_validate(raw)
        normalized.append(
            CorporateEvent(
                **parsed.model_dump(),
                dimension_id=event_dimension(parsed.event_type),
            )
        )
    return normalized


@dataclass
class DedupResult:
    kept: list[CorporateEvent] = field(default_factory=list)
    dropped_duplicates: list[str] = field(default_factory=list)
    dropped_cluster_members: list[str] = field(default_factory=list)


def deduplicate_events(events: list[CorporateEvent]) -> DedupResult:
    result = DedupResult()
    seen_ids: set[str] = set()
    cluster_representatives: dict[str, CorporateEvent] = {}

    for event in events:
        if event.event_id in seen_ids:
            result.dropped_duplicates.append(event.event_id)
            continue
        seen_ids.add(event.event_id)

        cluster_id = event.event_cluster_id
        if cluster_id is None:
            result.kept.append(event)
            continue

        existing = cluster_representatives.get(cluster_id)
        if existing is None:
            cluster_representatives[cluster_id] = event
            result.kept.append(event)
        elif event.event_time < existing.event_time:
            result.kept.remove(existing)
            result.kept.append(event)
            cluster_representatives[cluster_id] = event
            result.dropped_cluster_members.append(existing.event_id)
        else:
            result.dropped_cluster_members.append(event.event_id)

    return result
