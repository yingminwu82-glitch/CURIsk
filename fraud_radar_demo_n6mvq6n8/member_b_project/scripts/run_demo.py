"""Headless demo for Agent 3 + Agent 4.

Run from the project root:
    python scripts/run_demo.py

It uses the deterministic MockLLMClient, so it works without an API key and
without FastAPI.  This is useful for a quick smoke test or a terminal demo.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_b.agents.event_detection.service import EventDetectionService
from member_b.agents.evidence_verification.service import (
    EvidenceVerificationService,
)
from member_b.llm import MockLLMClient
from member_b.storage import EventRepository
from shared.schemas.models import Document


def main() -> None:
    documents = [
        Document.model_validate(item)
        for item in json.loads(
            (ROOT / "shared" / "mock_data" / "documents.json").read_text(
                encoding="utf-8"
            )
        )
    ]

    detection = EventDetectionService(llm=MockLLMClient()).detect(documents)
    verifier = EvidenceVerificationService()
    repository = EventRepository(ROOT / "member_b" / "data" / "demo.db")

    print(f"Documents: {len(documents)}")
    print(f"Events:    {len(detection.events)}")
    print()

    for event in detection.events:
        related = [
            document
            for document in documents
            if document.document_id in set(event.document_ids)
        ]
        result = verifier.verify(event, related)
        repository.upsert_event(event)
        repository.save_verification(result)

        conflicts = ", ".join(
            conflict.claim for conflict in result.contradictions
        ) or "none"
        print(f"- {event.event_title}")
        print(
            f"  type={event.event_type.value} subtype="
            f"{event.event_subtype.value if event.event_subtype else '-'} dimension="
            f"{event.dimension_id.value if event.dimension_id else '-'} "
            f"status={event.event_status.value} severity={event.event_severity.value}"
        )
        print(f"  verification={result.verification_status.value} review={result.needs_human_review}")
        print(f"  supporting_sources={result.independent_sources} total_sources={result.independent_sources_total} contradictions={conflicts}")
        print(f"  evidence={len(result.evidence)} unverified_claims={result.unverified_claims}")
        print()

    print(f"Review items: {len(detection.review_items)}")
    for item in detection.review_items:
        print(f"  {item.document_id}: {item.reason}")
    print(f"Ignored non-risk documents: {len(detection.ignored_documents)}")
    print("  " + ", ".join(detection.ignored_documents))
    print()
    print(f"SQLite demo DB: {ROOT / 'member_b' / 'data' / 'demo.db'}")


if __name__ == "__main__":
    main()
