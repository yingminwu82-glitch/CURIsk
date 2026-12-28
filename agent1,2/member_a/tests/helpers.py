from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shared.schemas.monitoring import (
    MonitoringDocument,
    SourceConfig,
    SourceMetadata,
    SourceType,
    WatchProfileCreate,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
UTC = timezone.utc
NOW = datetime(2025, 2, 1, 8, 0, tzinfo=UTC)


def feed_document(
    item_id: str,
    title: str,
    content: str,
    *,
    published_at: str | None = "2025-01-15T09:00:00+08:00",
    url: str | None = None,
) -> dict[str, Any]:
    return {
        "source_item_id": item_id,
        "url": url or f"https://example.invalid/test/{item_id}",
        "title": title,
        "content": content,
        "published_at": published_at,
        "language": "zh",
    }


def write_feed(path: Path, documents: list[dict[str, Any]]) -> None:
    path.write_text(
        json.dumps({"documents": documents}, ensure_ascii=False),
        encoding="utf-8",
    )


def source_config(
    source_id: str,
    endpoint: str,
    *,
    adapter: str = "fixture",
    source_type: SourceType = SourceType.NEWS,
    enabled: bool = True,
    schedule_seconds: int = 3600,
) -> SourceConfig:
    return SourceConfig(
        source_id=source_id,
        source_name=f"Test source {source_id}",
        source_type=source_type,
        adapter=adapter,
        enabled=enabled,
        schedule_seconds=schedule_seconds,
        endpoint=endpoint,
    )


def watch_profile(
    *,
    target_id: str = "target_test",
    company_names: list[str] | None = None,
    stock_codes: list[str] | None = None,
    industry: str | None = None,
    keywords_include: list[str] | None = None,
    keywords_exclude: list[str] | None = None,
) -> WatchProfileCreate:
    return WatchProfileCreate(
        target_id=target_id,
        label="Test target",
        company_names=company_names or ["星河智能"],
        stock_codes=stock_codes or [],
        industry=industry,
        keywords_include=keywords_include or [],
        keywords_exclude=keywords_exclude or [],
    )


def make_document(
    *,
    title: str,
    content: str,
    document_id: str = "doc_test",
    revision_id: str = "rev_test",
    source_id: str = "source_test",
) -> MonitoringDocument:
    return MonitoringDocument(
        document_id=document_id,
        revision_id=revision_id,
        revision_no=1,
        source=SourceMetadata(
            source_id=source_id,
            source_name="Test source",
            source_type=SourceType.NEWS,
        ),
        title=title,
        content=content,
        published_at=NOW,
        fetched_at=NOW,
        url="https://example.invalid/test/document",
        canonical_url="https://example.invalid/test/document",
        source_item_id=document_id,
        content_hash="test-hash",
        language="zh",
        created_at=NOW,
        updated_at=NOW,
    )
