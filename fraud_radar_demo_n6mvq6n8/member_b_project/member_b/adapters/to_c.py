"""B -> C adapter.

C's Agent 5 contract is frozen in
``backend/app/agents/agent5/schemas/corporate.py``:

- RiskEventInput: 8 fields, with fine-grained ``event_type``
- EvidenceInput: 9 fields, with per-evidence ``verification_status``

B's richer event/evidence output is mapped into those exact field names.
"""

from __future__ import annotations

from datetime import datetime, time, timezone

from shared.schemas.models import (
    Event,
    VerificationResult,
    VerificationStatus,
)
from shared.schemas.taxonomy import default_subtype_for_event_type


def _event_subtype(event: Event) -> str:
    if event.event_subtype is not None:
        return event.event_subtype.value
    return default_subtype_for_event_type(event.event_type).value


def _event_time(event: Event) -> str:
    return datetime.combine(event.event_time, time.min, tzinfo=timezone.utc).isoformat()


def to_c_event(
    event: Event,
    verification: VerificationResult | None = None,
) -> dict:
    """Map B's Event to C's ``RiskEventInput`` payload."""

    evidence_ids = (
        [item.evidence_id for item in verification.evidence]
        if verification is not None
        else []
    )
    structured_attributes: dict = {
        "b_event_id": event.event_id,
        "original_event_type": event.event_type.value,
        "event_subtype": _event_subtype(event),
        "dimension_id": event.dimension_id.value if event.dimension_id else None,
        "event_status": event.event_status.value,
        "event_severity": event.event_severity.value,
        "event_title": event.event_title,
        "description": event.description,
        "timeline": [item.model_dump(mode="json") for item in event.timeline],
        "source_document_ids": event.document_ids,
    }
    if verification is not None:
        structured_attributes.update(
            {
                "verification_status": verification.verification_status.value,
                "needs_human_review": verification.needs_human_review,
                "review_reasons": verification.review_reasons,
                "independent_sources": verification.independent_sources,
                "contradictions": [
                    conflict.model_dump(mode="json")
                    for conflict in verification.contradictions
                ],
            }
        )

    return {
        "event_id": event.event_id,
        "entity_id": event.entity_id,
        "event_type": _event_subtype(event),
        "event_time": _event_time(event),
        "description": event.event_title,
        "event_cluster_id": event.event_id,
        "evidence_ids": evidence_ids,
        "structured_attributes": structured_attributes,
    }


def to_c_evidence(
    event: Event,
    verification: VerificationResult,
) -> list[dict]:
    """Map B's evidence items to C's ``EvidenceInput`` payloads."""

    payloads: list[dict] = []
    for item in verification.evidence:
        is_contradiction = item.verification_status == VerificationStatus.CONTRADICTED
        notes = (
            f"supports_event={item.supports_event}; "
            f"origin_group={item.independence_group}; "
            f"claims={item.claims}"
        )
        payloads.append(
            {
                "evidence_id": item.evidence_id,
                "event_id": event.event_id,
                "source_url": item.url,
                "verification_status": item.verification_status.value,
                "source_reliability": item.reliability_score,
                "published_at": item.published_at.isoformat(),
                "verified_at": (
                    verification.created_at.isoformat()
                    if item.verification_status == VerificationStatus.VERIFIED
                    else None
                ),
                "contradiction_group_id": (
                    f"contradiction:{event.event_id}" if is_contradiction else None
                ),
                "verification_notes": notes,
            }
        )
    return payloads


def to_c_payloads(
    event: Event,
    verification: VerificationResult | None = None,
) -> dict:
    """Return both payloads for C's ingestion endpoints."""

    return {
        "events": [to_c_event(event, verification)],
        "evidence": (
            to_c_evidence(event, verification) if verification is not None else []
        ),
    }
