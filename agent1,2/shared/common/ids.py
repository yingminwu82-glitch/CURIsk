from __future__ import annotations

from uuid import NAMESPACE_URL, uuid4, uuid5


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def stable_document_id(source_id: str, source_item_id: str) -> str:
    """Stable logical-document id across repeated ingestion runs."""
    raw = f"fraud-radar:document:{source_id}:{source_item_id}"
    return f"doc_{uuid5(NAMESPACE_URL, raw).hex}"


def stable_revision_id(document_id: str, revision_no: int) -> str:
    raw = f"fraud-radar:revision:{document_id}:{revision_no}"
    return f"rev_{uuid5(NAMESPACE_URL, raw).hex}"
