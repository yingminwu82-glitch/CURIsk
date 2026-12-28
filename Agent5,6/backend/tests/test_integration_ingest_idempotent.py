def test_ingest_is_idempotent(client):
    from app.agents.agent5.services.service import CorporateRiskService
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.schemas.corporate import RiskEventInput

    event = {"event_id": "evt-idem-1", "entity_id": "ent_xinghe_001", "event_type": "financial_distress",
             "event_time": "2026-12-18T00:00:00+00:00", "description": "d", "event_cluster_id": "evt-idem-1",
             "evidence_ids": [], "structured_attributes": {}}
    evidence = {"evidence_id": "evd-idem-1", "event_id": "evt-idem-1", "source_url": "https://example.com/1",
                "verification_status": "verified", "source_reliability": 0.8,
                "published_at": "2026-12-18T09:00:00+08:00", "verified_at": None,
                "contradiction_group_id": None, "verification_notes": "n"}
    RiskEventInput.model_validate(event)
    with SessionLocal() as db:
        svc = CorporateRiskService(db)
        first = svc.ingest_events([event, event])
        second = svc.ingest_events([event])
        assert first["ingested"] == ["evt-idem-1"] and first["dropped_duplicates"] == ["evt-idem-1"]
        assert second["ingested"] == [] and second["skipped_existing"] == ["evt-idem-1"]
        ev1 = svc.ingest_evidence([evidence])
        ev2 = svc.ingest_evidence([evidence])
        assert ev1 == {"ingested": 1, "skipped_existing": []}
        assert ev2 == {"ingested": 0, "skipped_existing": ["evd-idem-1"]}
