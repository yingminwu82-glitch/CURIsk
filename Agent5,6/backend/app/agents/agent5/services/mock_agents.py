"""MOCK contract fixtures and stubs for CURisk Agents 1/2/3/4/6.

⚠️ MOCK ONLY — these stand in for the other teams' agents so Agent 5 can be
integration-tested end-to-end before their code is delivered. They are NOT real
agent implementations and must never be presented as such.

They follow the frozen unified contract (task book §七): events are keyed by
``entity_id`` and evidence carries the four-state ``verification_status``.
"""
from __future__ import annotations


# Agent 3 (Event Detection) output -> Agent 5 /events input.
AGENT3_EVENTS: list[dict] = [
    {
        "event_id": "evt-fin-1",
        "entity_id": "E1",
        "event_type": "financial_distress",
        "event_time": "2026-01-10T00:00:00Z",
        "description": "Liquidity warning",
        "event_cluster_id": None,
        "evidence_ids": ["evid-fin-1"],
        "structured_attributes": {},
    },
    {
        "event_id": "evt-legal-1",
        "entity_id": "E1",
        "event_type": "lawsuit",
        "event_time": "2026-01-11T00:00:00Z",
        "description": "Class action filing",
        "event_cluster_id": None,
        "evidence_ids": ["evid-legal-1"],
        "structured_attributes": {},
    },
    {
        "event_id": "evt-rep-1",
        "entity_id": "E1",
        "event_type": "negative_media",
        "event_time": "2026-01-12T00:00:00Z",
        "description": "Negative press coverage",
        "event_cluster_id": None,
        "evidence_ids": ["evid-rep-1"],
        "structured_attributes": {},
    },
    {
        "event_id": "evt-cyber-1",
        "entity_id": "E1",
        "event_type": "data_breach",
        "event_time": "2026-01-13T00:00:00Z",
        "description": "Customer data breach disclosed",
        "event_cluster_id": None,
        "evidence_ids": ["evid-cyber-1"],
        "structured_attributes": {},
    },
]


# Agent 4 (Evidence Verification) output -> Agent 5 /evidence input (4-state).
AGENT4_EVIDENCE: list[dict] = [
    {
        "evidence_id": "evid-fin-1",
        "event_id": "evt-fin-1",
        "source_url": "https://mock.example/fin",
        "verification_status": "verified",
        "source_reliability": 0.9,
        "published_at": "2026-01-10T00:00:00Z",
        "verified_at": "2026-01-14T00:00:00Z",
        "contradiction_group_id": None,
        "verification_notes": None,
    },
    {
        "evidence_id": "evid-legal-1",
        "event_id": "evt-legal-1",
        "source_url": "https://mock.example/legal",
        "verification_status": "partially_supported",
        "source_reliability": 0.6,
        "published_at": "2026-01-11T00:00:00Z",
        "verified_at": None,
        "contradiction_group_id": None,
        "verification_notes": None,
    },
    {
        "evidence_id": "evid-rep-1",
        "event_id": "evt-rep-1",
        "source_url": "https://mock.example/rep",
        "verification_status": "pending",
        "source_reliability": 0.4,
        "published_at": "2026-01-12T00:00:00Z",
        "verified_at": None,
        "contradiction_group_id": None,
        "verification_notes": None,
    },
    {
        "evidence_id": "evid-cyber-1",
        "event_id": "evt-cyber-1",
        "source_url": "https://mock.example/cyber",
        "verification_status": "contradicted",
        "source_reliability": 0.5,
        "published_at": "2026-01-13T00:00:00Z",
        "verified_at": None,
        "contradiction_group_id": "grp-1",
        "verification_notes": "Conflicts with an independent report",
    },
]

# Conflicting-evidence fixture: the contradicted item only.
CONFLICTING_EVIDENCE: list[dict] = [AGENT4_EVIDENCE[3]]


def mock_agent6_alert(agent5_output: dict) -> dict:
    """MOCK Agent 6 (Impact & Alert) stub.

    Consumes Agent 5's Risk output and produces a mock alert. It only READS
    ``risk_score`` / ``risk_level`` / ``dimension_scores`` / ``evidence_confidence``;
    it never recomputes or overwrites them, so the returned alert deliberately
    carries no ``risk_score`` field of its own.
    """
    return {
        "alert_id": "mock-alert",
        "priority": "MOCK",
        "impact_analysis": (
            f"Mock impact analysis for risk_score {agent5_output.get('risk_score')} "
            f"({agent5_output.get('risk_level')})."
        ),
        "recommended_actions": [
            "Review supporting evidence",
            "Escalate for human confirmation if evidence is insufficient or contradictory",
        ],
    }
