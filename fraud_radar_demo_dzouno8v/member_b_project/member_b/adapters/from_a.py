"""A -> B adapter.

A's API returns a ``MonitoringDocument`` plus a separate ``EntityMatchResult``.
B's Agent 3/4 consume one flat ``Document``.  This module maps the real A
contract into B's contract while preserving revision/provenance fields.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

from shared.schemas.models import Document, SourceType


def _plain(value: Any) -> Any:
    return value.value if hasattr(value, "value") else value


def _map_source_type(source_type: Any, source_name: str, source_id: str) -> SourceType:
    value = str(_plain(source_type) or "").lower()
    name = f"{source_name} {source_id}".lower()
    if value == "regulator":
        return SourceType.REGULATOR
    if value == "news":
        return SourceType.MAINSTREAM_NEWS
    if value == "announcement":
        if any(token in name for token in ("hkex", "exchange", "交易所", "證券交易所")):
            return SourceType.EXCHANGE
        return SourceType.COMPANY_OFFICIAL
    return SourceType.UNKNOWN


def _published_at(document: Mapping[str, Any]) -> datetime:
    value = document.get("published_at") or document.get("fetched_at")
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    return datetime.now(timezone.utc)


def document_from_a(
    monitoring_document: Mapping[str, Any],
    entity_match: Mapping[str, Any] | None = None,
    entity_name: str | None = None,
) -> Document:
    source = monitoring_document.get("source") or {}
    if not isinstance(source, Mapping):
        source = {}
    source_name = str(source.get("source_name") or source.get("source_id") or "unknown")
    source_id = str(source.get("source_id") or "")
    source_type = _map_source_type(
        source.get("source_type"), source_name, source_id
    )

    decision = _plain(entity_match.get("decision")) if entity_match else None
    match = entity_match or {}
    metadata = {
        "a_source_id": source_id,
        "a_source_type": _plain(source.get("source_type")),
        "a_retrieval_target_ids": monitoring_document.get("retrieval_target_ids", []),
        "a_match_id": match.get("match_id"),
        "a_target_entity_id": match.get("target_entity_id"),
        "a_relation_path": match.get("relation_path", []),
        "a_via_entity_ids": match.get("via_entity_ids", []),
        "a_availability_status": _plain(monitoring_document.get("availability_status")),
    }

    return Document(
        document_id=str(monitoring_document["document_id"]),
        revision_id=monitoring_document.get("revision_id"),
        revision_no=monitoring_document.get("revision_no"),
        source=source_name,
        title=str(monitoring_document.get("title") or ""),
        published_at=_published_at(monitoring_document),
        collected_at=monitoring_document.get("fetched_at")
        or monitoring_document.get("created_at"),
        url=str(
            monitoring_document.get("canonical_url")
            or monitoring_document.get("url")
            or ""
        ),
        canonical_url=monitoring_document.get("canonical_url"),
        content=str(monitoring_document.get("content") or ""),
        source_item_id=monitoring_document.get("source_item_id"),
        entity_id=match.get("target_entity_id"),
        entity_name=entity_name,
        match_confidence=match.get("match_confidence"),
        match_decision=decision,
        needs_human_review=bool(match.get("needs_human_review", False)),
        review_reason=match.get("review_reason"),
        source_type=source_type,
        original_source_url=None,
        is_reprint=False,
        language=monitoring_document.get("language"),
        metadata=metadata,
    )


def documents_from_a(
    monitoring_documents: list[Mapping[str, Any]],
    entity_matches: list[Mapping[str, Any]] | None = None,
    target_entity_id: str | None = None,
    entity_name: str | None = None,
) -> list[Document]:
    """Map A documents and optional Agent 2 match results to B documents.

    If several match results exist for one document (e.g. multiple targets),
    pass ``target_entity_id`` to select the right one.
    """

    by_document: dict[str, list[Mapping[str, Any]]] = {}
    for match in entity_matches or []:
        if target_entity_id and match.get("target_entity_id") != target_entity_id:
            continue
        by_document.setdefault(str(match.get("document_id")), []).append(match)

    documents: list[Document] = []
    for monitoring_document in monitoring_documents:
        match_list = by_document.get(str(monitoring_document.get("document_id")), [])
        match = match_list[0] if match_list else None
        documents.append(
            document_from_a(monitoring_document, match, entity_name=entity_name)
        )
    return documents
