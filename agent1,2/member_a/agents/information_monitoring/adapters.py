from __future__ import annotations

import calendar
import json
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import feedparser
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from shared.common.time import UTCDateTime, parse_datetime
from shared.schemas.monitoring import SourceConfig

logger = logging.getLogger(__name__)

UTC = timezone.utc


class SourceAdapterError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


class RawDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    source_item_id: str = Field(min_length=1)
    url: str = Field(min_length=1)
    title: str = Field(min_length=1)
    content: str = Field(min_length=1)
    published_at: UTCDateTime | None = None
    language: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)


class SourceAdapter(ABC):
    @abstractmethod
    def fetch(self, source: SourceConfig) -> list[RawDocument]:
        """Fetch all currently visible documents for a source.

        Agent 1 handles deduplication and revisions, so adapters may return the
        source's visible window repeatedly.
        """


def _parse_items(payload: object, source: SourceConfig) -> list[RawDocument]:
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = None
        for key in ("documents", "items", "data"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                items = candidate
                break
        if items is None:
            raise SourceAdapterError(
                "source_parse_error",
                "Feed JSON must be a list or an object containing a documents/items/data list.",
            )
    else:
        raise SourceAdapterError(
            "source_parse_error",
            "Feed JSON root must be an object or a list.",
        )

    parsed: list[RawDocument] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise SourceAdapterError(
                "source_parse_error",
                f"Feed item at index {index} is not an object.",
            )
        item_url = item.get("url") or item.get("link") or item.get("source_url")
        title = item.get("title") or item.get("headline")
        content = (
            item.get("content")
            or item.get("body")
            or item.get("text")
            or item.get("summary")
            or item.get("description")
        )
        item_id = (
            item.get("source_item_id")
            or item.get("id")
            or item.get("guid")
            or item_url
        )
        if not item_id or not item_url or not title or not content:
            raise SourceAdapterError(
                "source_parse_error",
                f"Feed item at index {index} is missing title, content, url, or source item id.",
            )
        raw_published = (
            item.get("published_at")
            or item.get("published")
            or item.get("pubDate")
            or item.get("date")
        )
        try:
            published_at = parse_datetime(raw_published)
            parsed.append(
                RawDocument(
                    source_item_id=str(item_id),
                    url=str(item_url),
                    title=str(title),
                    content=str(content),
                    published_at=published_at,
                    language=item.get("language"),
                    raw_payload=dict(item),
                )
            )
        except (ValidationError, ValueError, TypeError) as exc:
            raise SourceAdapterError(
                "source_parse_error",
                f"Invalid feed item at index {index}: {exc}",
            ) from exc
    return parsed


def _request(client: httpx.Client, url: str, headers: dict[str, str]) -> httpx.Response:
    try:
        response = client.get(url, headers=headers)
    except httpx.TimeoutException as exc:
        raise SourceAdapterError(
            "source_timeout",
            f"Request timed out: {url}",
            retryable=True,
        ) from exc
    except httpx.HTTPError as exc:
        raise SourceAdapterError(
            "source_network_error",
            f"Network error while requesting {url}: {exc}",
            retryable=True,
        ) from exc

    if response.status_code == 429:
        raise SourceAdapterError(
            "source_rate_limited",
            f"Source rate limited the request: {url}",
            retryable=True,
        )
    if response.status_code >= 500:
        raise SourceAdapterError(
            "source_http_error",
            f"Source returned HTTP {response.status_code}: {url}",
            retryable=True,
        )
    if response.status_code >= 400:
        raise SourceAdapterError(
            "source_http_error",
            f"Source returned HTTP {response.status_code}: {url}",
            retryable=False,
        )
    return response


class FixtureAdapter(SourceAdapter):
    """Read deterministic local JSON feeds for tests and standalone demos."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def fetch(self, source: SourceConfig) -> list[RawDocument]:
        if not source.endpoint:
            raise SourceAdapterError(
                "source_parse_error",
                f"Fixture source {source.source_id} has no endpoint.",
            )
        path = Path(source.endpoint)
        if not path.is_absolute():
            path = self.project_root / path
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise SourceAdapterError(
                "source_unavailable",
                f"Fixture file does not exist: {path}",
                retryable=False,
            ) from exc
        except OSError as exc:
            raise SourceAdapterError(
                "source_unavailable",
                f"Cannot read fixture file {path}: {exc}",
                retryable=True,
            ) from exc
        except json.JSONDecodeError as exc:
            raise SourceAdapterError(
                "source_parse_error",
                f"Fixture file is not valid JSON: {path}: {exc}",
                retryable=False,
            ) from exc
        return _parse_items(payload, source)


class JsonFeedAdapter(SourceAdapter):
    """Fetch a generic JSON feed from a configured URL."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def fetch(self, source: SourceConfig) -> list[RawDocument]:
        if not source.endpoint:
            raise SourceAdapterError(
                "source_parse_error",
                f"JSON feed source {source.source_id} has no endpoint.",
            )
        headers = source.config.get("headers", {})
        if not isinstance(headers, dict):
            headers = {}
        response = _request(self.client, source.endpoint, {str(k): str(v) for k, v in headers.items()})
        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceAdapterError(
                "source_parse_error",
                f"JSON feed returned invalid JSON: {source.endpoint}",
                retryable=False,
            ) from exc
        return _parse_items(payload, source)


class RssAdapter(SourceAdapter):
    """Fetch and parse an RSS/Atom feed."""

    def __init__(self, client: httpx.Client) -> None:
        self.client = client

    def fetch(self, source: SourceConfig) -> list[RawDocument]:
        if not source.endpoint:
            raise SourceAdapterError(
                "source_parse_error",
                f"RSS source {source.source_id} has no endpoint.",
            )
        headers = source.config.get("headers", {})
        if not isinstance(headers, dict):
            headers = {}
        response = _request(self.client, source.endpoint, {str(k): str(v) for k, v in headers.items()})
        parsed = feedparser.parse(response.text)
        if parsed.bozo and not parsed.entries:
            raise SourceAdapterError(
                "source_parse_error",
                f"RSS feed could not be parsed: {source.endpoint}",
                retryable=False,
            )

        documents: list[RawDocument] = []
        for entry in parsed.entries:
            link = entry.get("link")
            item_id = entry.get("id") or entry.get("guid") or link
            if not link or not item_id:
                continue
            title = entry.get("title") or "无标题"
            content = entry.get("summary") or entry.get("description") or title
            content_blocks = entry.get("content")
            if content_blocks:
                first_block = content_blocks[0]
                if isinstance(first_block, dict):
                    content = first_block.get("value") or content

            published_at: datetime | None = None
            for key in ("published_parsed", "updated_parsed"):
                parsed_time = entry.get(key)
                if parsed_time:
                    published_at = datetime.fromtimestamp(
                        calendar.timegm(parsed_time), tz=UTC
                    )
                    break
            if published_at is None:
                published_at = parse_datetime(
                    entry.get("published") or entry.get("updated")
                )
            absolute_url = urljoin(source.endpoint, str(link))
            raw_payload = {
                "id": entry.get("id"),
                "guid": entry.get("guid"),
                "link": str(link),
                "title": entry.get("title"),
                "published": entry.get("published"),
                "updated": entry.get("updated"),
                "summary": entry.get("summary") or entry.get("description"),
            }
            try:
                documents.append(
                    RawDocument(
                        source_item_id=str(item_id),
                        url=absolute_url,
                        title=str(title),
                        content=str(content),
                        published_at=published_at,
                        raw_payload=raw_payload,
                    )
                )
            except ValidationError as exc:
                raise SourceAdapterError(
                    "source_parse_error",
                    f"Invalid RSS entry: {exc}",
                ) from exc
        return documents


def build_adapter(
    source: SourceConfig,
    *,
    client: httpx.Client,
    project_root: Path,
) -> SourceAdapter:
    name = (source.adapter or "").strip().lower()
    if name in {"fixture", "json_file", "file", "manual_json"}:
        return FixtureAdapter(project_root)
    if name in {"json_feed", "http_json", "json"}:
        return JsonFeedAdapter(client)
    if name in {"rss", "atom", "rss_atom"}:
        return RssAdapter(client)
    raise SourceAdapterError(
        "unsupported_adapter",
        f"Unsupported source adapter: {source.adapter!r}",
    )
