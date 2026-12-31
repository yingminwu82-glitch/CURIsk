"""LLM access for Member B.

The default is an offline MockLLMClient so the demo always runs.  Set
DEEPSEEK_API_KEY (and optionally LLM_PROVIDER=deepseek) to use the real model.
There is no Agent framework here on purpose: one function call per document
with a JSON response is enough for Agent 3.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Protocol

from shared.schemas.models import Document, EventSubtype

from .agents.event_detection.rules import (
    detect_event_type,
    looks_like_risk,
    looks_like_risk_text,
    severity_for,
    subtype_for_title,
)

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover - optional convenience
    pass

try:  # httpx is only needed for the real API path
    import httpx
except ImportError:  # pragma: no cover - exercised only without requirements.txt
    httpx = None  # type: ignore[assignment]


class LLMClient(Protocol):
    def extract_event(self, document: Document) -> dict[str, Any] | None: ...


class MockLLMClient:
    """Deterministic keyword extractor for offline demos and tests."""

    def extract_event(self, document: Document) -> dict[str, Any] | None:
        title = document.title or ""
        content = document.content or ""
        title_is_risk = looks_like_risk(title)
        if not title_is_risk and not looks_like_risk_text(content[:4000]):
            return {"is_risk_event": False}

        # Keep title-based classification stable for existing data.  Only when
        # the headline is neutral do we use the document body as the signal.
        classification_text = title if title_is_risk else f"{title}\n{content[:4000]}"
        event_title = title
        if not title_is_risk:
            first_line = next(
                (line.strip() for line in content.splitlines() if line.strip()),
                "",
            )
            event_title = first_line[:160] or title
        return {
            "is_risk_event": True,
            "event_type": detect_event_type(classification_text).value,
            "event_subtype": subtype_for_title(classification_text).value,
            "event_title": event_title,
            "event_time": document.published_at.date().isoformat(),
            "event_severity": severity_for(classification_text).value,
            "description": (content or title)[:500],
            "confidence": 0.80 if title_is_risk else 0.65,
        }


SYSTEM_PROMPT = f"""You extract risk events from corporate news and announcements for a bank's risk monitoring team.

Return one JSON object with exactly these keys:
- is_risk_event: boolean. Use false if the document is not a material risk event.
- event_type: one of financial, legal_regulatory, reputational, operational, transaction, cyber
- event_subtype: one of {", ".join(subtype.value for subtype in EventSubtype)}
- event_title: short headline of the event (not just a copy of the source title)
- event_time: YYYY-MM-DD, the date the event happened (fall back to publication date)
- event_severity: one of low, medium, high, critical (preliminary event severity, NOT the final risk score)
- description: 1-2 factual sentences, no speculation
- confidence: number between 0 and 1

The event_type is the coarse family; event_subtype is the fine-grained type used by the downstream risk agent.
Only use facts in the document. Do not invent amounts, dates or people.
If the document describes normal business activity, return {{"is_risk_event": false}}.
"""


class DeepSeekLLMClient:
    """OpenAI-compatible DeepSeek chat client using JSON mode."""

    def __init__(
        self,
        api_key: str,
        model: str = "deepseek-chat",
        base_url: str = "https://api.deepseek.com",
        timeout: float = 30.0,
    ) -> None:
        if httpx is None:
            raise RuntimeError("httpx is not installed. Run: pip install -r requirements.txt")
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def extract_event(self, document: Document) -> dict[str, Any] | None:
        user_prompt = (
            f"Document ID: {document.document_id}\n"
            f"Source: {document.source}\n"
            f"Published: {document.published_at.isoformat()}\n"
            f"Title: {document.title}\n"
            f"Company: {document.entity_name or 'unknown'}\n"
            f"Content:\n{document.content[:6000]}"
        )
        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0,
                "response_format": {"type": "json_object"},
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        content = payload["choices"][0]["message"]["content"]
        return _parse_json(content)


def _parse_json(text: str) -> dict[str, Any]:
    """Parse a JSON object, tolerating accidental Markdown fences."""

    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("LLM did not return a JSON object")
    return data


def build_llm_client() -> LLMClient:
    """Choose a real LLM when configured, otherwise use the deterministic mock."""

    provider = os.getenv("LLM_PROVIDER", "auto").lower()
    api_key = os.getenv("DEEPSEEK_API_KEY", "").strip()

    if provider == "mock" or (provider == "auto" and not api_key):
        return MockLLMClient()
    if provider in {"deepseek", "auto"}:
        if not api_key:
            raise RuntimeError("LLM_PROVIDER=deepseek requires DEEPSEEK_API_KEY")
        return DeepSeekLLMClient(
            api_key=api_key,
            model=os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
            base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            timeout=float(os.getenv("DEEPSEEK_TIMEOUT", "30")),
        )
    raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}. Use auto, mock or deepseek.")
