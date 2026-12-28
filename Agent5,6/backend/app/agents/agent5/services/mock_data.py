"""Mock data and fixtures for the corporate risk agent.

These are explicitly labelled mock inputs used to run Agent 5 standalone before
Agent 3 / Agent 4 are wired. They are NOT real company assessments.
"""
from __future__ import annotations

SAMPLE_EVENTS: list[dict] = [
    {
        "event_id": "mock-evt-fin-1",
        "entity_id": "MOCK-CO",
        "event_type": "financial_distress",
        "event_time": "2026-01-10T00:00:00Z",
        "description": "Mock: liquidity warning",
        "evidence_ids": ["mock-evid-fin-1"],
    },
    {
        "event_id": "mock-evt-legal-1",
        "entity_id": "MOCK-CO",
        "event_type": "regulatory_investigation",
        "event_time": "2026-01-11T00:00:00Z",
        "description": "Mock: regulator opened an inquiry",
        "evidence_ids": ["mock-evid-legal-1"],
    },
    {
        "event_id": "mock-evt-cyber-1",
        "entity_id": "MOCK-CO",
        "event_type": "data_breach",
        "event_time": "2026-01-12T00:00:00Z",
        "description": "Mock: disclosed breach",
        "evidence_ids": ["mock-evid-cyber-1"],
    },
]

SAMPLE_EVIDENCE: list[dict] = [
    {
        "evidence_id": "mock-evid-fin-1",
        "event_id": "mock-evt-fin-1",
        "source_url": "https://example.mock/fin",
        "verification_status": "verified",
        "source_reliability": 0.85,
        "published_at": "2026-01-10T00:00:00Z",
        "verified_at": "2026-01-13T00:00:00Z",
    },
    {
        "evidence_id": "mock-evid-legal-1",
        "event_id": "mock-evt-legal-1",
        "source_url": "https://example.mock/legal",
        "verification_status": "pending",
        "source_reliability": 0.5,
        "published_at": "2026-01-11T00:00:00Z",
    },
    {
        "evidence_id": "mock-evid-cyber-1",
        "event_id": "mock-evt-cyber-1",
        "source_url": "https://example.mock/cyber",
        "verification_status": "verified",
        "source_reliability": 0.9,
        "published_at": "2026-01-12T00:00:00Z",
        "verified_at": "2026-01-13T00:00:00Z",
    },
]

# Explicitly mock dimension scores for the standalone demo. These are NOT the
# team-approved event-severity mapping (that registry is still PENDING_APPROVAL);
# they are illustrative inputs to exercise the scoring pipeline.
MOCK_WEIGHTS: dict[str, float] = {
    "financial_risk": 1 / 6,
    "legal_regulatory_risk": 1 / 6,
    "reputation_risk": 1 / 6,
    "operational_risk": 1 / 6,
    "transaction_risk": 1 / 6,
    "cyber_network_risk": 1 / 6,
}

MOCK_DIMENSION_SCORES: dict[str, float] = {
    "financial_risk": 62.0,
    "legal_regulatory_risk": 74.0,
    "reputation_risk": 41.0,
    "operational_risk": 28.0,
    "transaction_risk": 55.0,
    "cyber_network_risk": 86.0,
}
