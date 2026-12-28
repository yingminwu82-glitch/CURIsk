"""Wave 2 external-mode tests: evidence counting, backlog re-matching,
legacy-row reporting, entity mapping and pause -> resume."""
import httpx
from app.services.orchestrator import external_agents

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能面临诉讼", "content": "……", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "content_hash": "h1"}
B_EVENT = {"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "legal_regulatory",
           "event_subtype": "lawsuit", "dimension_id": "legal_regulatory_risk",
           "event_title": "星河智能面临诉讼", "event_time": "2026-12-18", "event_status": "new",
           "event_severity": "high", "description": "desc", "document_ids": ["DOC-1"], "timeline": []}


def _verification(status="verified"):
    return {"event_id": "evt_1", "verification_status": status, "independent_sources": 2, "independent_sources_total": 2,
            "supporting_evidence": ["evd_1", "evd_2"], "contradicting_evidence": [], "unverified_claims": [],
            "contradictions": [], "needs_human_review": status == "contradicted", "review_reasons": [], "created_at": "2026-12-18T10:00:00+00:00",
            "evidence": [
                {"evidence_id": "evd_1", "document_id": "DOC-1", "source": "示例财经新闻", "source_type": "mainstream_news", "url": "https://example.com/1", "published_at": "2026-12-18T09:00:00+08:00", "independence_group": "g1", "reliability_score": 0.8, "verification_status": status, "supports_event": status == "verified", "claims": {}, "snippet": ""},
                {"evidence_id": "evd_2", "document_id": "DOC-2", "source": "示例监管公告", "source_type": "regulator", "url": "https://example.com/2", "published_at": "2026-12-18T09:30:00+08:00", "independence_group": "g2", "reliability_score": 0.9, "verification_status": status, "supports_event": status == "verified", "claims": {}, "snippet": ""}]}


def _c_evidence(status="verified"):
    return [
        {"evidence_id": "evd_1", "event_id": "evt_1", "source_url": "https://example.com/1", "verification_status": status, "source_reliability": 0.8, "published_at": "2026-12-18T09:00:00+08:00", "verified_at": "2026-12-18T10:00:00+00:00", "contradiction_group_id": ("contradiction:evt_1" if status == "contradicted" else None), "verification_notes": "x"},
        {"evidence_id": "evd_2", "event_id": "evt_1", "source_url": "https://example.com/2", "verification_status": status, "source_reliability": 0.9, "published_at": "2026-12-18T09:30:00+08:00", "verified_at": "2026-12-18T10:00:00+00:00", "contradiction_group_id": ("contradiction:evt_1" if status == "contradicted" else None), "verification_notes": "x"},
    ]


def _responses(entity_id="ent_xinghe_001", verification_status="verified", c_entity_id="ent_xinghe_001"):
    return {
        "/api/integration/entities": [{"c_entity_id": c_entity_id, "a_entity_id": entity_id,
                                       "company_name": "星河智能股份有限公司", "aliases": ["星河智能"]}],
        "/api/integration/collect": {"a_entity_id": entity_id, "total": 1, "warnings": [],
                                     "sources": [{"source": "示例财经新闻", "status": "ok", "items": 1}],
                                     "documents": [A_DOC]},
        "/api/integration/match": {"a_entity_id": entity_id, "documents": [], "warnings": [],
                                   "matches": [{"match_id": "m1", "document_id": "DOC-1", "target_entity_id": entity_id,
                                                "decision": "direct", "match_confidence": 0.92, "needs_human_review": False, "review_reason": None}]},
        "/api/integration/detect": {"events": [B_EVENT], "review_items": [], "ignored_documents": []},
        "/api/integration/verify": {"a_entity_id": entity_id, "warnings": [], "results": [{
            "event_id": "evt_1", "verification": _verification(verification_status),
            "c_event": {"event_id": "evt_1", "entity_id": c_entity_id, "event_type": "lawsuit", "event_time": "2026-12-18T00:00:00+00:00",
                        "description": "星河智能面临诉讼", "event_cluster_id": "evt_1", "evidence_ids": ["evd_1", "evd_2"], "structured_attributes": {}},
            "c_evidence": _c_evidence(verification_status)}]},
    }


class _Recorder:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, request):
        self.calls.append((request.url.path, request.content))
        return httpx.Response(200, json=self.responses[request.url.path])


def _install(monkeypatch, recorder):
    monkeypatch.setattr(external_agents, "build_gateway_client",
                        lambda: external_agents.GatewayClient("http://gw", 5.0, transport=httpx.MockTransport(recorder)))


def _target(db, entity_id="ent_xinghe_001"):
    from app.services.monitoring.service import MonitoringService
    return MonitoringService(db).create_target("星河智能股份有限公司", entity_id=entity_id)


# --- verify: only newly created evidence is counted as created ---------------
def test_verify_counts_only_new_evidence_and_reports_skipped(client, monkeypatch):
    _install(monkeypatch, _Recorder(_responses()))
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent
    with SessionLocal() as db:
        target = _target(db)
        from datetime import datetime, timezone
        row = CorporateRiskEvent(event_id="evt_1", entity_id=target.entity_id, event_type="lawsuit",
                                 dimension_id="legal_regulatory_risk", event_time=datetime(2026, 12, 18, tzinfo=timezone.utc), description="d",
                                 event_cluster_id="evt_1", evidence_ids=[], structured_attributes={"b_event": B_EVENT})
        db.add(row); db.commit()
        dicts = [{"event_id": "evt_1", "event_type": "lawsuit", "dimension_id": "legal_regulatory_risk", "b_event": B_EVENT}]
        stats1, stats2 = {}, {}
        first = external_agents.verify(db, target, [row], dicts, stats=stats1)
        assert [e["evidence_id"] for e in first] == ["evd_1", "evd_2"]
        assert stats1["evidence_skipped_existing"] == []
        dicts2 = [{"event_id": "evt_1", "event_type": "lawsuit", "dimension_id": "legal_regulatory_risk", "b_event": B_EVENT}]
        second = external_agents.verify(db, target, [row], dicts2, stats=stats2)
        assert second == []
        assert stats2["evidence_skipped_existing"] == ["evd_1", "evd_2"]


# --- match: historical unmatched documents are re-matched via gateway cache --
def test_match_rescans_historical_unmatched_documents(client, monkeypatch):
    responses = _responses()
    responses["/api/integration/match"]["matches"].append(
        {"match_id": "m-old", "document_id": "DOC-OLD", "target_entity_id": "ent_xinghe_001",
         "decision": "direct", "match_confidence": 0.88, "needs_human_review": False, "review_reason": None})
    recorder = _Recorder(responses)
    _install(monkeypatch, recorder)
    import json
    from app.shared.core.database import SessionLocal
    from app.models.monitoring_entities import MonitorDocument
    with SessionLocal() as db:
        target = _target(db)
        legacy = MonitorDocument(document_id="DOC-OLD", source_name="旧来源", title="旧文档", content="旧内容",
                                 url="https://example.com/old", content_hash="h-old", match_status="unmatched", entity_id=None)
        db.add(legacy); db.commit()
        new_doc = MonitorDocument(document_id="DOC-1", source_name="示例财经新闻", title="星河智能面临诉讼", content="……",
                                  url="https://example.com/1", content_hash="h1", match_status="unmatched", entity_id=None)
        db.add(new_doc); db.commit()
        state = {"a_documents": [A_DOC]}
        matched = external_agents.match(db, target, state, [new_doc])
        assert {d.document_id for d in matched} == {"DOC-1", "DOC-OLD"}
        assert all(d.match_status == "matched" and d.entity_id == "ent_xinghe_001" for d in matched)
        match_bodies = [json.loads(body) for path, body in recorder.calls if path == "/api/integration/match"]
        assert [d["document_id"] for d in match_bodies[0]["documents"]] == ["DOC-1"]
        assert match_bodies[0]["document_ids"] == ["DOC-OLD"]


# --- verify_existing: legacy rows without b_event are reported, not created --
def test_verify_existing_reports_skipped_legacy_rows(client, monkeypatch):
    _install(monkeypatch, _Recorder(_responses()))
    import json
    from datetime import datetime, timezone
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
    with SessionLocal() as db:
        target = _target(db)
        db.add(CorporateRiskEvent(event_id="evt-old", entity_id=target.entity_id, event_type="lawsuit",
                                  dimension_id="legal_regulatory_risk", event_time=datetime(2026, 12, 1, tzinfo=timezone.utc),
                                  description="legacy", event_cluster_id="evt-old", evidence_ids=[], structured_attributes={}))
        db.add(CorporateRiskEvent(event_id="evt_1", entity_id=target.entity_id, event_type="lawsuit",
                                  dimension_id="legal_regulatory_risk", event_time=datetime(2026, 12, 18, tzinfo=timezone.utc),
                                  description="d", event_cluster_id="evt_1", evidence_ids=[],
                                  structured_attributes={"b_event": B_EVENT}))
        db.commit()
        dicts, ev, skipped = external_agents.verify_existing(db, target)
        assert [d["event_id"] for d in dicts] == ["evt_1"]
        assert [e["evidence_id"] for e in ev] == ["evd_1", "evd_2"]
        assert skipped == [{"event_id": "evt-old", "reason": "no b_event provenance (legacy internal-pipeline row)"}]
        assert db.query(Evidence).filter(Evidence.event_id == "evt-old").count() == 0
        assert db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == "evt-old").count() == 1


# --- external task end-to-end with c_entity_id != a_entity_id ----------------
def test_external_task_maps_different_entity_ids_into_c_tables(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    recorder = _Recorder(_responses(c_entity_id="c-entity-9"))
    _install(monkeypatch, recorder)
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201, r.text
    task = r.json()
    assert task["entity_id"] == "c-entity-9"
    assert all(s["status"] == "success" for s in task["steps"]), [(s["action"], s["status"], s["output_summary"]) for s in task["steps"]]
    assert all(s["output_summary"].get("via") == "external" for s in task["steps"][:4])
    import json
    collect_bodies = [json.loads(b) for p, b in recorder.calls if p == "/api/integration/collect"]
    verify_bodies = [json.loads(b) for p, b in recorder.calls if p == "/api/integration/verify"]
    assert collect_bodies[0]["c_entity_id"] == "c-entity-9" and collect_bodies[0]["company_name"] == "星河智能股份有限公司"
    assert verify_bodies[0]["c_entity_id"] == "c-entity-9"
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
    with SessionLocal() as db:
        rows = db.query(CorporateRiskEvent).all()
        assert [r.entity_id for r in rows] == ["c-entity-9"]
        assert db.query(Evidence).count() == 2
        from app.models.monitoring_entities import MonitorDocument
        assert db.query(MonitorDocument).filter(MonitorDocument.document_id == "DOC-1").first().match_status == "matched"


# --- pause -> resume in external mode does not repeat completed steps --------
def test_external_task_pauses_on_high_risk_alert_then_resumes_without_redoing_steps(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    recorder = _Recorder(_responses(verification_status="verified"))
    _install(monkeypatch, recorder)
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201
    task = r.json()
    assert task["status"] == "waiting_review", [(s["action"], s["status"]) for s in task["steps"]]
    pending = [rv for rv in task["reviews"] if rv["status"] == "pending"]
    assert any(rv["review_type"] == "high_risk_alert" for rv in pending)
    detect_calls_before = sum(1 for p, _ in recorder.calls if p == "/api/integration/detect")
    assert detect_calls_before == 1

    for review in pending:
        patch = client.patch(f"/api/orchestrator/reviews/{review['review_id']}", json={"status": "confirmed"})
        assert patch.status_code == 200
    resumed = client.post(f"/api/orchestrator/tasks/{task['task_id']}/resume")
    assert resumed.status_code == 200, resumed.text
    after = resumed.json()
    actions = [s["action"] for s in after["steps"]]
    assert actions == ["collect", "match", "detect", "verify", "assess", "alert", "assess", "alert"]
    assert sum(1 for p, _ in recorder.calls if p == "/api/integration/detect") == detect_calls_before
    assert after["status"] in ("completed", "waiting_review")
    assert after["result"]["assessment"]["risk_score"] is not None


# --- evidence_verification plan (verify_existing) in external mode -----------
def test_external_verify_existing_plan_reports_legacy_skip(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    _install(monkeypatch, _Recorder(_responses()))
    from datetime import datetime, timezone
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
    with SessionLocal() as db:
        target = _target(db)
        db.add(CorporateRiskEvent(event_id="evt-old", entity_id=target.entity_id, event_type="lawsuit",
                                  dimension_id="legal_regulatory_risk", event_time=datetime(2026, 12, 1, tzinfo=timezone.utc),
                                  description="legacy", event_cluster_id="evt-old", evidence_ids=[], structured_attributes={}))
        db.add(CorporateRiskEvent(event_id="evt_1", entity_id=target.entity_id, event_type="lawsuit",
                                  dimension_id="legal_regulatory_risk", event_time=datetime(2026, 12, 18, tzinfo=timezone.utc),
                                  description="d", event_cluster_id="evt_1", evidence_ids=[],
                                  structured_attributes={"b_event": B_EVENT}))
        db.commit()
    r = client.post("/api/orchestrator/tasks", json={"goal": "Verify the evidence", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201, r.text
    task = r.json()
    assert [s["action"] for s in task["steps"]] == ["verify_existing", "assess", "alert"]
    out = task["steps"][0]["output_summary"]
    assert task["steps"][0]["status"] == "success" and out["via"] == "external"
    assert out["evidence_created"] == 2 and out["skipped_legacy_rows"] == 1
    assert out["skipped_legacy_event_ids"] == ["evt-old"] and "b_event" in out["skipped_reason"]
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
    with SessionLocal() as db:
        assert db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == "evt-old").count() == 1
        assert db.query(Evidence).filter(Evidence.event_id == "evt-old").count() == 0
