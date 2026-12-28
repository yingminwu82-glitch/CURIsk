"""Bridge between member A, B and C contracts.

Member B already owns the A->B (``from_a``) and B->C (``to_c``) adapters and the
pydantic models they use.  The gateway imports them from B's project directory
instead of duplicating the mapping rules.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .clients import UpstreamError
from .config import DIMENSION_KEYS, PROVISIONAL_VERIFICATION_POINTS


def ensure_member_b_importable(member_b_project_dir: str | Path) -> None:
    path = str(Path(member_b_project_dir).resolve())
    if path not in sys.path:
        sys.path.insert(0, path)


def b_documents_from_a(
    a_documents: list[dict],
    a_matches: list[dict],
    *,
    a_entity_id: str,
    company_name: str | None,
    member_b_project_dir: str | Path,
) -> list[dict]:
    """Map A's MonitoringDocument + EntityMatchResult JSON to B's Document JSON."""
    ensure_member_b_importable(member_b_project_dir)
    from member_b.adapters.from_a import documents_from_a

    try:
        documents = documents_from_a(
            a_documents,
            a_matches,
            target_entity_id=a_entity_id,
            entity_name=company_name,
        )
        return [document.model_dump(mode="json") for document in documents]
    except (ValueError, TypeError, KeyError) as exc:
        raise UpstreamError(
            "upstream member_b returned an invalid document payload",
            upstream="member_b", code="upstream_schema_error", http_status=502,
        ) from exc


def b_payloads_to_c(
    event: dict,
    verification: dict,
    *,
    c_entity_id: str,
    a_entity_id: str,
    member_b_project_dir: str | Path,
) -> dict:
    """Map B's Event + VerificationResult JSON to C's RiskEventInput / EvidenceInput."""
    ensure_member_b_importable(member_b_project_dir)
    from member_b.adapters.to_c import to_c_payloads
    from shared.schemas.models import Event, VerificationResult

    try:
        payloads = to_c_payloads(Event.model_validate(event), VerificationResult.model_validate(verification))
    except (ValueError, TypeError, KeyError) as exc:
        raise UpstreamError(
            "upstream member_b returned an invalid event/verification payload",
            upstream="member_b", code="upstream_schema_error", http_status=502,
        ) from exc
    c_event = dict(payloads["events"][0])
    c_event["entity_id"] = c_entity_id
    attributes = dict(c_event.get("structured_attributes") or {})
    attributes["a_entity_id"] = a_entity_id
    c_event["structured_attributes"] = attributes
    return {"event": c_event, "evidence": list(payloads["evidence"])}


def provisional_dimension_scores(
    c_events: list[dict],
    status_by_event: dict[str, str],
) -> dict[str, float | None]:
    """PROVISIONAL monitoring-derived dimension scores (mirrors C pipeline)."""
    totals = {key: 0.0 for key in DIMENSION_KEYS}
    for event in c_events:
        dimension = (event.get("structured_attributes") or {}).get("dimension_id")
        if dimension in totals:
            status = status_by_event.get(event["event_id"], "pending")
            totals[dimension] += PROVISIONAL_VERIFICATION_POINTS.get(status, 0.0)
    return {key: (min(100.0, float(totals[key])) if totals[key] > 0 else None) for key in DIMENSION_KEYS}
