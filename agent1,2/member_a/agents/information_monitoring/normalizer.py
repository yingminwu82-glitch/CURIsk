from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from shared.common.text import canonicalize_url, clean_document_text
from shared.common.time import ensure_utc
from shared.schemas.monitoring import MonitoringDocument

from .adapters import RawDocument

UTC = timezone.utc


@dataclass(frozen=True)
class NormalizedDocument:
    source_item_id: str
    title: str
    content: str
    url: str
    canonical_url: str
    published_at: datetime | None
    fetched_at: datetime
    language: str | None
    content_hash: str
    raw_payload: dict[str, Any]


def document_content_hash(title: str, content: str) -> str:
    payload = f"{title}\n{content}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def normalize_raw_document(
    raw: RawDocument,
    *,
    fetched_at: datetime,
) -> NormalizedDocument:
    title = clean_document_text(raw.title)
    content = clean_document_text(raw.content)
    if not title:
        raise ValueError("Normalized document title is empty.")
    if not content:
        raise ValueError("Normalized document content is empty.")
    canonical_url = canonicalize_url(raw.url)
    if not canonical_url:
        raise ValueError("Document URL is empty after canonicalization.")
    return NormalizedDocument(
        source_item_id=raw.source_item_id,
        title=title,
        content=content,
        url=raw.url,
        canonical_url=canonical_url,
        published_at=ensure_utc(raw.published_at) if raw.published_at else None,
        fetched_at=ensure_utc(fetched_at),
        language=raw.language,
        content_hash=document_content_hash(title, content),
        raw_payload=raw.raw_payload,
    )


def diff_document_fields(
    current: MonitoringDocument,
    normalized: NormalizedDocument,
) -> list[str]:
    """Return the meaningful fields that differ from the stored document."""
    changed: list[str] = []
    if current.title != normalized.title:
        changed.append("title")
    if current.content != normalized.content:
        changed.append("content")
    if current.url != normalized.url:
        changed.append("url")
    if current.canonical_url != normalized.canonical_url:
        changed.append("canonical_url")
    if current.published_at != normalized.published_at:
        changed.append("published_at")
    if current.language != normalized.language:
        changed.append("language")
    return changed
