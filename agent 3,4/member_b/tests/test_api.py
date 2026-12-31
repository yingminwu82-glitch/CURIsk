from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient

from member_b.api import app


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_health_and_mock_data(self) -> None:
        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["service"], "member_b")

        documents = self.client.get("/mock/documents")
        self.assertEqual(documents.status_code, 200)
        self.assertEqual(len(documents.json()["documents"]), 20)

    def test_detect_then_verify(self) -> None:
        documents = self.client.get("/mock/documents").json()["documents"]
        detection = self.client.post(
            "/events/detect", json={"documents": documents}
        )
        self.assertEqual(detection.status_code, 200)
        payload = detection.json()
        self.assertEqual(len(payload["events"]), 5)

        event = next(
            item
            for item in payload["events"]
            if "defaulted" in item["event_title"].lower()
        )
        related = [
            document
            for document in documents
            if document["document_id"] in event["document_ids"]
        ]
        verification = self.client.post(
            "/evidence/verify",
            json={"event": event, "documents": related},
        )
        self.assertEqual(verification.status_code, 200)
        self.assertEqual(
            verification.json()["result"]["verification_status"],
            "contradicted",
        )

        stored = self.client.get(f"/evidence/{event['event_id']}")
        self.assertEqual(stored.status_code, 200)
        self.assertEqual(
            stored.json()["result"]["verification_status"],
            "contradicted",
        )

    def test_events_are_persisted(self) -> None:
        documents = self.client.get("/mock/documents").json()["documents"]
        self.client.post("/events/detect", json={"documents": documents})

        events = self.client.get("/events").json()["events"]
        self.assertEqual(len(events), 5)
        stats = self.client.get("/stats").json()
        self.assertGreaterEqual(stats["events"], 5)

    def test_claim_and_evidence_graph_endpoints(self) -> None:
        documents = self.client.get("/mock/documents").json()["documents"]
        payload = self.client.post(
            "/events/detect", json={"documents": documents}
        ).json()
        event = next(
            item
            for item in payload["events"]
            if "defaulted" in item["event_title"].lower()
        )
        related = [
            document
            for document in documents
            if document["document_id"] in event["document_ids"]
        ]
        verification = self.client.post(
            "/evidence/verify",
            json={"event": event, "documents": related},
        )
        self.assertEqual(verification.status_code, 200)

        claims = self.client.get(f"/evidence/{event['event_id']}/claims")
        self.assertEqual(claims.status_code, 200)
        claim_body = claims.json()
        self.assertEqual(claim_body["verification_status"], "contradicted")
        self.assertIn("default_status", claim_body["claim_values"])
        self.assertTrue(claim_body["needs_human_review"])

        graph = self.client.get(f"/evidence/{event['event_id']}/graph")
        self.assertEqual(graph.status_code, 200)
        graph_body = graph.json()
        node_types = {node["type"] for node in graph_body["nodes"]}
        self.assertEqual(node_types, {"event", "evidence", "source_group"})
        relations = {edge["relation"] for edge in graph_body["edges"]}
        self.assertIn("supports", relations)
        self.assertIn("contradicts", relations)
        self.assertIn("belongs_to", relations)
        self.assertTrue(graph_body["source_groups"])
        group = graph_body["source_groups"][0]
        self.assertIn("supporting_count", group)
        self.assertIn("contradicting_count", group)
        self.assertIn("max_reliability", group)

        history = self.client.get(f"/evidence/{event['event_id']}/history")
        self.assertEqual(history.status_code, 200)
        history_body = history.json()
        self.assertTrue(history_body["history"])
        self.assertEqual(
            history_body["history"][0]["verification"]["verification_status"],
            "contradicted",
        )

    def test_dashboard_is_served(self) -> None:
        dashboard = self.client.get("/dashboard/")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn("Event &amp; Evidence Console", dashboard.text)

    def test_interface_playbook_is_served(self) -> None:
        playbook = self.client.get("/playbook")
        self.assertEqual(playbook.status_code, 200)
        self.assertIn("Member B", playbook.text)


if __name__ == "__main__":
    unittest.main()
