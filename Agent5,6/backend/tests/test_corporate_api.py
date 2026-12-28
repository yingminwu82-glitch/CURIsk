import pytest

from app.agents.agent5.services import weights as w


def _events():
    return [
        {
            "event_id": "evt-1",
            "entity_id": "C1",
            "event_type": "data_breach",
            "event_time": "2026-01-01T00:00:00Z",
            "description": "Customer data breach",
            "evidence_ids": ["evid-1"],
        },
        {
            "event_id": "evt-2",
            "entity_id": "C1",
            "event_type": "lawsuit",
            "event_time": "2026-01-02T00:00:00Z",
            "evidence_ids": ["evid-2"],
        },
    ]


def _evidence():
    return [
        {
            "evidence_id": "evid-1",
            "event_id": "evt-1",
            "source_url": "https://example.com/a",
            "verification_status": "verified",
            "source_reliability": 0.9,
            "published_at": "2026-01-01T00:00:00Z",
            "verified_at": "2026-01-03T00:00:00Z",
        },
        {
            "evidence_id": "evid-2",
            "event_id": "evt-2",
            "source_url": "https://example.com/b",
            "verification_status": "pending",
            "source_reliability": 0.4,
            "published_at": "2026-01-02T00:00:00Z",
        },
    ]


def _scores():
    return {
        "financial_risk": 70,
        "legal_regulatory_risk": 80,
        "reputation_risk": 50,
        "operational_risk": 30,
        "transaction_risk": 20,
        "cyber_network_risk": 90,
    }


def test_assess_computes_score_and_independent_confidence(client):
    client.post("/api/corporate/events", json=_events())
    client.post("/api/corporate/evidence", json=_evidence())
    resp = client.post(
        "/api/corporate/entities/C1/assess",
        json={"weights": w.DEFAULT_WEIGHTS, "dimension_scores": _scores()},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["model_version"] == "corporate_risk_v1"
    assert data["risk_level"] == "PENDING_APPROVAL"  # thresholds not yet approved
    assert data["risk_score"] is not None
    assert data["evidence_confidence"]["verified_count"] == 1
    assert data["evidence_confidence"]["unverified_count"] == 1
    assert data["report"]["executive_summary"]


def test_assess_missing_dimension_is_partial_not_zero(client):
    client.post("/api/corporate/events", json=_events())
    scores = _scores()
    del scores["operational_risk"]
    resp = client.post(
        "/api/corporate/entities/C1/assess",
        json={"weights": w.DEFAULT_WEIGHTS, "dimension_scores": scores},
    )
    data = resp.json()
    assert data["completeness_status"] == "PARTIAL"
    assert "operational_risk" in data["missing_dimensions"]


def test_history_captures_weight_changes(client):
    client.post("/api/corporate/events", json=_events())
    w1 = w.DEFAULT_WEIGHTS
    client.post("/api/corporate/entities/C1/assess", json={"weights": w1, "dimension_scores": _scores()})
    w2 = dict(w1)
    w2["financial_risk"] += 0.1
    w2["cyber_network_risk"] -= 0.1
    client.post("/api/corporate/entities/C1/assess", json={"weights": w2, "dimension_scores": _scores()})
    hist = client.get("/api/corporate/entities/C1/history").json()
    assert len(hist) == 2
    assert hist[0]["weights_snapshot"] != hist[1]["weights_snapshot"]


def test_assess_rejects_invalid_weights(client):
    resp = client.post(
        "/api/corporate/entities/C1/assess",
        json={"weights": {"financial_risk": 0.5}, "dimension_scores": _scores()},
    )
    assert resp.status_code == 422


def test_ingest_deduplicates_duplicate_event_ids(client):
    events = _events() + [_events()[0]]
    resp = client.post("/api/corporate/events", json=events)
    assert resp.status_code == 200
    assert len(resp.json()["dropped_duplicates"]) == 1


def test_demo_endpoint_returns_mock_assessment(client):
    resp = client.post("/api/corporate/demo")
    assert resp.status_code == 200
    data = resp.json()
    assert data["entity_id"] == "MOCK-CO"
    assert data["model_version"] == "corporate_risk_v1"
    assert data["risk_score"] is not None
    assert data["evidence_confidence"]["verified_count"] >= 1


def test_demo_endpoint_is_idempotent(client):
    first = client.post("/api/corporate/demo")
    assert first.status_code == 200
    second = client.post("/api/corporate/demo")
    assert second.status_code == 200  # re-running demo must not 500 on duplicate mock data


def test_explain_endpoint_returns_engine_score_without_deepseek(client):
    client.post("/api/corporate/events", json=_events())
    scores = _scores()
    resp = client.post(
        "/api/corporate/entities/C1/explain",
        json={"weights": w.DEFAULT_WEIGHTS, "dimension_scores": scores},
    )
    assert resp.status_code == 200
    data = resp.json()
    # score always comes from the deterministic engine, regardless of LLM availability
    expected = sum(w.DEFAULT_WEIGHTS[k] * scores[k] for k in w.DIMENSION_KEYS)
    assert data["risk_score"] == pytest.approx(expected, abs=0.01)
    assert data["risk_level"] == "PENDING_APPROVAL"
    assert data["generation_mode"] in ("RULE_BASED", "RULE_BASED_FALLBACK")
    assert set(data["explanation"]["dimension_explanations"].keys()) == set(w.DIMENSION_KEYS)
