from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from member_b.agents.event_detection.rules import (
    detect_event_type,
    subtype_for_title,
)
from member_b.agents.event_detection.service import EventDetectionService
from member_b.llm import MockLLMClient
from member_b.tests.fixtures import load_documents


class EventDetectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.documents = load_documents()
        cls.service = EventDetectionService(llm=MockLLMClient())
        cls.response = cls.service.detect(cls.documents)

    def test_expected_event_types(self) -> None:
        types = {event.event_type.value for event in self.response.events}
        self.assertEqual(
            types,
            {"financial", "operational", "legal_regulatory", "cyber"},
        )

    def test_debt_reports_merge_into_one_event(self) -> None:
        events = [
            event
            for event in self.response.events
            if "default" in event.event_title.lower()
            or "liquidity" in event.event_title.lower()
        ]
        self.assertEqual(len(events), 1)

        event = events[0]
        self.assertEqual(event.event_type.value, "financial")
        self.assertEqual(event.event_status.value, "update")
        for document_id in ("DOC-001", "DOC-002", "DOC-003", "DOC-004", "DOC-005", "DOC-018"):
            self.assertIn(document_id, event.document_ids)
        self.assertEqual(len(event.timeline), 6)

    def test_low_entity_match_goes_to_review(self) -> None:
        items = {item.document_id: item for item in self.response.review_items}
        self.assertIn("DOC-016", items)
        self.assertEqual(items["DOC-016"].reason, "low_entity_match_confidence")

    def test_normal_documents_are_ignored(self) -> None:
        for document_id in ("DOC-011", "DOC-012", "DOC-013", "DOC-017", "DOC-019", "DOC-020"):
            self.assertIn(document_id, self.response.ignored_documents)

    def test_five_events_are_produced(self) -> None:
        self.assertEqual(len(self.response.events), 5)
        self.assertEqual(self.response.status, "partial")

    def test_event_subtypes_and_c_dimensions(self) -> None:
        expected = {
            "defaulted": ("financial_distress", "financial_risk"),
            "fines": ("regulatory_fine", "legal_regulatory_risk"),
            "lawsuit": ("lawsuit", "legal_regulatory_risk"),
            "director": ("key_person_departure", "operational_risk"),
            "data breach": ("data_breach", "cyber_network_risk"),
        }
        for keyword, (subtype, dimension) in expected.items():
            event = next(
                event
                for event in self.response.events
                if keyword in event.event_title.lower()
            )
            self.assertEqual(event.event_subtype.value, subtype)
            self.assertEqual(event.dimension_id.value, dimension)

    def test_content_only_risk_signal(self) -> None:
        source = next(
            document for document in self.documents if document.document_id == "DOC-001"
        )
        document = source.model_copy(
            update={
                "title": "ABC Trading publishes a routine monthly update",
                "content": "ABC Trading Limited said it has defaulted on a HK$5 million loan after missing an interest payment.",
            }
        )
        response = self.service.detect([document])
        self.assertEqual(len(response.events), 1)
        self.assertEqual(response.events[0].event_type.value, "financial")
        self.assertEqual(response.events[0].event_subtype.value, "financial_distress")

    def test_common_real_data_headline_forms(self) -> None:
        cases = {
            "ABC Trading downgraded on debt concerns": ("financial", "credit_downgrade"),
            "ABC Trading faces boycott after fraud allegations": ("reputational", "negative_media"),
            "ABC Trading accused of fraud in a transaction": ("transaction", "fraudulent_transaction"),
            "ABC Trading faces recall after fraud": ("reputational", "product_recall"),
            "ABC Trading factory shutdown after fraud": ("operational", "operational_disruption"),
            "ABC Trading supply chain disruption after fraud": ("operational", "supply_chain_failure"),
        }
        for title, (event_type, subtype) in cases.items():
            with self.subTest(title=title):
                self.assertEqual(detect_event_type(title).value, event_type)
                self.assertEqual(subtype_for_title(title).value, subtype)

    def test_a_review_flag_routes_to_human_review(self) -> None:
        source = next(
            document for document in self.documents if document.document_id == "DOC-001"
        )
        document = source.model_copy(
            update={
                "needs_human_review": True,
                "review_reason": "同名主体，需人工确认",
            }
        )
        response = self.service.detect([document])
        self.assertEqual(response.events, [])
        self.assertEqual(
            response.review_items[0].reason, "entity_match_needs_human_review"
        )
        self.assertEqual(response.review_items[0].detail, "同名主体，需人工确认")

    def test_ambiguous_match_decision_routes_to_review(self) -> None:
        source = next(
            document for document in self.documents if document.document_id == "DOC-001"
        )
        document = source.model_copy(
            update={
                "match_decision": "ambiguous",
                "match_confidence": 0.9,
                "needs_human_review": False,
            }
        )
        response = self.service.detect([document])
        self.assertEqual(response.events, [])
        self.assertEqual(response.review_items[0].reason, "entity_match_ambiguous")


if __name__ == "__main__":
    unittest.main()
