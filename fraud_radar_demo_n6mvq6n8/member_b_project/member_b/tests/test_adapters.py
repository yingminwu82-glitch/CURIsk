from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_b.adapters.from_a import document_from_a, documents_from_a
from member_b.adapters.to_c import to_c_event, to_c_evidence, to_c_payloads
from member_b.agents.event_detection.service import EventDetectionService
from member_b.agents.evidence_verification.service import (
    EvidenceVerificationService,
)
from member_b.llm import MockLLMClient
from member_b.tests.fixtures import load_documents
from shared.schemas.models import SourceType


class FromAAdapterTests(unittest.TestCase):
    def sample_document(self) -> dict:
        return {
            "document_id": "DOC-A-1",
            "revision_id": "REV-A-1",
            "revision_no": 2,
            "source": {
                "source_id": "src-hkex",
                "source_name": "HKEX",
                "source_type": "announcement",
            },
            "title": "ABC Trading announces a regulatory penalty",
            "content": "ABC Trading Limited was fined.",
            "published_at": "2026-12-20T08:00:00+08:00",
            "fetched_at": "2026-12-20T08:05:00+08:00",
            "url": "https://example.invalid/a/1",
            "canonical_url": "https://example.invalid/a/1",
            "source_item_id": "item-1",
            "content_hash": "hash-1",
            "language": "en",
            "retrieval_target_ids": ["target-1"],
            "availability_status": "active",
            "created_at": "2026-12-20T08:05:00+08:00",
            "updated_at": "2026-12-20T08:05:00+08:00",
        }

    def sample_match(self) -> dict:
        return {
            "match_id": "match-1",
            "document_id": "DOC-A-1",
            "revision_id": "REV-A-1",
            "target_entity_id": "ent_abc",
            "decision": "ambiguous",
            "matched_entity_ids": ["ent_abc"],
            "match_confidence": 0.82,
            "evidence": [],
            "relation_path": [],
            "via_entity_ids": [],
            "relationship_path": [],
            "candidates": [],
            "needs_human_review": True,
            "review_reason": "shared short name",
            "algorithm_version": "v1",
            "created_at": "2026-12-20T08:06:00+08:00",
        }

    def test_document_and_match_are_mapped(self) -> None:
        document = document_from_a(
            self.sample_document(), self.sample_match(), entity_name="ABC Trading"
        )

        self.assertEqual(document.document_id, "DOC-A-1")
        self.assertEqual(document.revision_id, "REV-A-1")
        self.assertEqual(document.revision_no, 2)
        self.assertEqual(document.source, "HKEX")
        self.assertEqual(document.source_type, SourceType.EXCHANGE)
        self.assertEqual(document.entity_id, "ent_abc")
        self.assertEqual(document.match_decision, "ambiguous")
        self.assertTrue(document.needs_human_review)
        self.assertEqual(document.review_reason, "shared short name")
        self.assertEqual(document.canonical_url, "https://example.invalid/a/1")
        self.assertEqual(document.metadata["a_source_id"], "src-hkex")

    def test_target_filter_selects_the_right_match(self) -> None:
        other_match = {**self.sample_match(), "target_entity_id": "ent_other"}
        documents = documents_from_a(
            [self.sample_document()],
            [other_match, self.sample_match()],
            target_entity_id="ent_abc",
        )
        self.assertEqual(len(documents), 1)
        self.assertEqual(documents[0].entity_id, "ent_abc")


class ToCAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.documents = load_documents()
        detection = EventDetectionService(llm=MockLLMClient()).detect(
            cls.documents
        )
        cls.events = detection.events
        cls.verifier = EvidenceVerificationService()

    def debt_event(self):
        for event in self.events:
            if "defaulted" in event.event_title.lower():
                return event
        self.fail("debt event not found")

    def test_event_payload_matches_c_contract_fields(self) -> None:
        event = self.debt_event()
        result = self.verifier.verify(event, self.documents)
        payload = to_c_event(event, result)

        self.assertEqual(
            set(payload),
            {
                "event_id",
                "entity_id",
                "event_type",
                "event_time",
                "description",
                "event_cluster_id",
                "evidence_ids",
                "structured_attributes",
            },
        )
        self.assertEqual(payload["event_type"], "financial_distress")
        self.assertEqual(payload["entity_id"], event.entity_id)
        self.assertEqual(payload["event_cluster_id"], event.event_id)
        self.assertTrue(payload["event_time"].endswith("+00:00"))
        self.assertEqual(len(payload["evidence_ids"]), 6)
        self.assertEqual(
            payload["structured_attributes"]["dimension_id"], "financial_risk"
        )
        self.assertEqual(
            payload["structured_attributes"]["verification_status"],
            "contradicted",
        )
        self.assertTrue(
            payload["structured_attributes"]["needs_human_review"]
        )

    def test_evidence_payloads_match_c_contract_fields(self) -> None:
        event = self.debt_event()
        result = self.verifier.verify(event, self.documents)
        payloads = to_c_evidence(event, result)

        expected_keys = {
            "evidence_id",
            "event_id",
            "source_url",
            "verification_status",
            "source_reliability",
            "published_at",
            "verified_at",
            "contradiction_group_id",
            "verification_notes",
        }
        self.assertEqual(len(payloads), 6)
        for payload in payloads:
            self.assertEqual(set(payload), expected_keys)
            self.assertEqual(payload["event_id"], event.event_id)
            self.assertGreaterEqual(payload["source_reliability"], 0)
            self.assertLessEqual(payload["source_reliability"], 1)

        by_document_status = {
            payload["evidence_id"]: payload["verification_status"]
            for payload in payloads
        }
        # A verified/supporting item, a contradictory item and a weak supporter.
        self.assertIn("verified", by_document_status.values())
        self.assertIn("contradicted", by_document_status.values())
        self.assertIn("partially_supported", by_document_status.values())
        self.assertTrue(
            any(payload["contradiction_group_id"] for payload in payloads)
        )

    def test_payload_bundle(self) -> None:
        event = self.debt_event()
        result = self.verifier.verify(event, self.documents)
        payloads = to_c_payloads(event, result)
        self.assertEqual(len(payloads["events"]), 1)
        self.assertEqual(len(payloads["evidence"]), 6)


if __name__ == "__main__":
    unittest.main()
