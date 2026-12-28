"""Agent 1 — Information Monitoring: RSS/Atom fetching via feedparser (BSD-2-Clause)."""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import feedparser
import httpx

DEFAULT_FEEDS: list[dict] = [
    {"name": "CNBC Business", "url": "https://www.cnbc.com/id/100003114/device/rss/rss.html"},
    {"name": "MarketWatch Top Stories", "url": "https://feeds.content.dowjones.io/public/rss/mw_topstories"},
    {"name": "PR Newswire", "url": "https://www.prnewswire.com/rss/news-releases-list.rss"},
]

_UA = {"User-Agent": "CURisk-Monitor/1.0 (+corporate risk monitoring)"}


def clean_text(value: str | None) -> str:
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", value)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        try:
            from datetime import date
            return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        except Exception:
            return None


def parse_feed_bytes(raw: bytes) -> list[dict]:
    parsed = feedparser.parse(raw)
    if getattr(parsed, "bozo", False) and not parsed.entries:
        raise ValueError("invalid feed")
    items: list[dict] = []
    for e in parsed.entries:
        title = clean_text(e.get("title"))
        url = (e.get("link") or "").strip()
        if not title or not url:
            continue
        content = clean_text(e.get("summary") or e.get("description") or "")
        items.append({
            "title": title[:500],
            "url": url[:1000],
            "content": content[:4000],
            "published_at": _parse_date(e.get("published") or e.get("updated")),
        })
    return items


def fetch_feed(url: str, timeout: float = 12.0) -> list[dict]:
    resp = httpx.get(url, timeout=timeout, headers=_UA, follow_redirects=True)
    resp.raise_for_status()
    return parse_feed_bytes(resp.content)
