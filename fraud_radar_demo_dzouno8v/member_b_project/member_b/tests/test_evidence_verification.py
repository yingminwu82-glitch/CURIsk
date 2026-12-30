from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_b.agents.event_detection.service import EventDetectionService
from member_b.agents.evidence_verification.service import (
    EvidenceVerificationService,
)
from member_b.llm import MockLLMClient
from member_b.tests.fixtures import load_documents
from shared.schemas.models import VerificationStatus


class EvidenceVerificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.documents = load_documents()
        detection = EventDetectionService(llm=MockLLMClient()).detect(
            cls.documents
        )
        cls.events = detection.events
        cls.service = EvidenceVerificationService()

    def event_with(self, keyword: str):
        for event in self.events:
            haystack = f"{event.event_title} {event.description}".lower()
            if keyword in haystack:
                return event
        self.fail(f"No event containing {keyword!r}")

    def verify(self, event):
        return self.service.verify(event, self.documents)

    def test_default_event_is_contradicted(self) -> None:
        event = self.event_with("defaulted")
        result = self.verify(event)

        self.assertEqual(result.verification_status, VerificationStatus.CONTRADICTED)
        self.assertTrue(result.needs_human_review)
        self.assertIn("default_status", [conflict.claim for conflict in result.contradictions])
        self.assertIn("DOC-004", result.supporting_evidence)
        self.assertIn("DOC-001", result.contradicting_evidence)
        self.assertEqual(result.independent_sources, 2)
        self.assertEqual(result.independent_sources_total, 4)

    def test_reprints_are_not_independent_sources(self) -> None:
        event = self.event_with("defaulted")
        result = self.verify(event)
        evidence = {item.document_id: item for item in result.evidence}

        self.assertEqual(
            evidence["DOC-002"].independence_group,
            evidence["DOC-003"].independence_group,
        )
        self.assertEqual(
            evidence["DOC-001"].independence_group,
            evidence["DOC-018"].independence_group,
        )

    def test_official_plus_media_event_is_verified(self) -> None:
        event = self.event_with("fines")
        result = self.verify(event)

        self.assertEqual(result.verification_status, VerificationStatus.VERIFIED)
        self.assertFalse(result.needs_human_review)
        self.assertFalse(result.contradictions)

    def test_two_media_sources_can_verify_an_event(self) -> None:
        event = self.event_with("lawsuit")
        result = self.verify(event)

        self.assertEqual(result.verification_status, VerificationStatus.VERIFIED)
        self.assertFalse(result.needs_human_review)

    def test_single_low_reliability_source_is_pending(self) -> None:
        event = self.event_with("data breach")
        result = self.verify(event)

        self.assertEqual(result.verification_status, VerificationStatus.PENDING)
        self.assertTrue(result.needs_human_review)
        self.assertIn("data_breach", result.unverified_claims)
        self.assertEqual(result.independent_sources, 1)

    def test_verified_event_can_have_an_unverified_ancillary_claim(self) -> None:
        event = self.event_with("director")
        result = self.verify(event)

        self.assertEqual(result.verification_status, VerificationStatus.VERIFIED)
        self.assertIn("liquidity_status", result.unverified_claims)
        self.assertTrue(result.needs_human_review)

    def test_evidence_has_ids_revisions_and_per_evidence_status(self) -> None:
        event = self.event_with("defaulted")
        result = self.verify(event)
        evidence = {item.document_id: item for item in result.evidence}

        for item in result.evidence:
            self.assertTrue(item.evidence_id.startswith("evd_"))
            self.assertTrue(item.revision_id)
        self.assertEqual(
            evidence["DOC-001"].verification_status,
            VerificationStatus.CONTRADICTED,
        )
        self.assertEqual(
            evidence["DOC-004"].verification_status,
            VerificationStatus.VERIFIED,
        )
        self.assertEqual(
            evidence["DOC-005"].verification_status,
            VerificationStatus.PARTIALLY_SUPPORTED,
        )
        self.assertEqual(evidence["DOC-001"].revision_id, "REV-DOC-001-1")


if __name__ == "__main__":
    unittest.main()
