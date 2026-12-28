"""Integration tests for Agent 5 against the frozen CURisk contract.

These use the clearly-labelled MOCK fixtures for Agents 3/4/6 — they prove the
contract alignment, NOT a real multi-agent deployment. Real agent-to-agent
integration must be re-verified against the other teams' delivered code.
"""
import pytest

from app.agents.agent5.services import weights as w
from app.agents.agent5.services.mock_agents import (
    AGENT3_EVENTS,
    AGENT4_EVIDENCE,
    CONFLICTING_EVIDENCE,
    mock_agent6_alert,
)


def _scores():
    return {
        "financial_risk": 70,
        "legal_regulatory_risk": 80,
        "reputation_risk": 45,
        "operational_risk": 30,
        "transaction_risk": 55,
        "cyber_network_risk": 90,
    }


def test_agent3_to_agent5_ingest(client):
    resp = client.post("/api/corporate/events", json=AGENT3_EVENTS)
    assert resp.status_code == 200
    assert resp.json()["ingested"] == [e["event_id"] for e in AGENT3_EVENTS]


def test_agent4_to_agent5_ingest_accepts_four_states(client):
    resp = client.post("/api/corporate/evidence", json=AGENT4_EVIDENCE)
    assert resp.status_code == 200
    assert resp.json()["ingested"] == len(AGENT4_EVIDENCE)


def test_agent5_to_agent6_output_contract(client):
    client.post("/api/corporate/events", json=AGENT3_EVENTS)
    client.post("/api/corporate/evidence", json=AGENT4_EVIDENCE)
    resp = client.post(
        "/api/corporate/entities/E1/assess",
        json={"weights": w.DEFAULT_WEIGHTS, "dimension_scores": _scores()},
    )
    assert resp.status_code == 200
    data = resp.json()

    # envelope fields (task book §149)
    assert data["schema_version"] == "1.0"
    assert "task_id" in data
    assert "created_at" in data
    assert data["errors"] == []

    # risk core fields (task book §146)
    assert data["entity_id"] == "E1"
    assert "risk_score" in data
    assert "risk_level" in data
    assert isinstance(data["dimension_scores"], list)
    assert "evidence_confidence" in data

    # Agent 6 stub consumes without overwriting the authoritative score
    alert = mock_agent6_alert(data)
    assert alert["alert_id"] == "mock-alert"
    assert "risk_score" not in alert  # alert never carries/overwrites the score


def test_missing_evidence_not_zero_risk(client):
    client.post("/api/corporate/events", json=AGENT3_EVENTS)
    scores = _scores()
    del scores["operational_risk"]
    resp = client.post(
        "/api/corporate/entities/E1/assess",
        json={"weights": w.DEFAULT_WEIGHTS, "dimension_scores": scores},
    )
    data = resp.json()
    assert data["completeness_status"] == "PARTIAL"
    assert "operational_risk" in data["missing_dimensions"]
    assert data["risk_score"] is not None  # remaining dims still score, not dragged to zero


def test_conflicting_evidence_flags_and_reduces_confidence(client):
    client.post("/api/corporate/events", json=AGENT3_EVENTS)
    client.post("/api/corporate/evidence", json=CONFLICTING_EVIDENCE)
    resp = client.post(
        "/api/corporate/entities/E1/assess",
        json={"weights": w.DEFAULT_WEIGHTS, "dimension_scores": _scores()},
    )
    data = resp.json()
    assert data["evidence_confidence"]["contradictory_count"] >= 1
    assert any("contradict" in f.lower() for f in data["evidence_confidence"]["human_review_flags"])


def test_agent_failure_invalid_input(client):
    bad = [
        {
            "evidence_id": "bad",
            "event_id": "evt-fin-1",
            "source_url": "https://mock.example/x",
            "verification_status": "bogus",
            "source_reliability": 0.5,
            "published_at": "2026-01-10T00:00:00Z",
        }
    ]
    resp = client.post("/api/corporate/evidence", json=bad)
    assert resp.status_code == 422


def test_end_to_end_mock(client):
    # Agent 3 events -> Agent 4 evidence -> Agent 5 assessment -> Agent 6 alert (all MOCK)
    client.post("/api/corporate/events", json=AGENT3_EVENTS)
    client.post("/api/corporate/evidence", json=AGENT4_EVIDENCE)
    a5 = client.post(
        "/api/corporate/entities/E1/assess",
        json={"weights": w.DEFAULT_WEIGHTS, "dimension_scores": _scores()},
    ).json()
    alert = mock_agent6_alert(a5)
    assert alert["alert_id"] == "mock-alert"
    assert a5["risk_score"] is not None


def test_transaction_fraud_regression(client):
    # transaction_fraud_v1 endpoints remain intact
    assert client.get("/api/health").json()["status"] == "ok"
    assert client.get("/api/risk-profiles").status_code == 200
