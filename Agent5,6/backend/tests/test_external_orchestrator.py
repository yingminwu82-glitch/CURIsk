import httpx
from app.services.orchestrator import external_agents


def _gw_responses():
    return {
        "/api/integration/entities": [{"c_entity_id": "ent_xinghe_001", "a_entity_id": "ent_xinghe_001",
                                       "company_name": "星河智能股份有限公司", "aliases": ["星河智能"]}],
        "/api/integration/collect": {"a_entity_id": "ent_xinghe_001", "total": 1, "warnings": [],
                                     "sources": [{"source": "示例财经新闻", "status": "ok", "items": 1}],
                                     "documents": [{"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
                                                    "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
                                                    "title": "星河智能面临诉讼", "content": "……", "published_at": "2026-12-18T09:00:00+08:00",
                                                    "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
                                                    "canonical_url": "https://example.com/1", "source_item_id": "s1", "content_hash": "h1"}]},
        "/api/integration/match": {"a_entity_id": "ent_xinghe_001", "documents": [],
                                   "matches": [{"match_id": "m1", "document_id": "DOC-1", "target_entity_id": "ent_xinghe_001",
                                                "decision": "direct", "match_confidence": 0.92, "needs_human_review": False, "review_reason": None}]},
        "/api/integration/detect": {"events": [{"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "legal_regulatory",
                                                "event_subtype": "lawsuit", "dimension_id": "legal_regulatory_risk",
                                                "event_title": "星河智能面临诉讼", "event_time": "2026-12-18", "event_status": "new",
                                                "event_severity": "high", "description": "desc", "document_ids": ["DOC-1"],
                                                "timeline": [{"event_time": "2026-12-18", "document_id": "DOC-1", "note": None, "status": "new"}]}],
                                    "review_items": [], "ignored_documents": []},
        "/api/integration/verify": {"a_entity_id": "ent_xinghe_001", "warnings": [], "results": [{
            "event_id": "evt_1",
            "verification": {"event_id": "evt_1", "verification_status": "verified", "independent_sources": 2, "independent_sources_total": 2,
                             "supporting_evidence": ["evd_1", "evd_2"], "contradicting_evidence": [], "unverified_claims": [],
                             "contradictions": [], "needs_human_review": False, "review_reasons": [], "created_at": "2026-12-18T10:00:00+00:00",
                             "evidence": [
                                 {"evidence_id": "evd_1", "document_id": "DOC-1", "source": "示例财经新闻", "source_type": "mainstream_news", "url": "https://example.com/1", "published_at": "2026-12-18T09:00:00+08:00", "independence_group": "g1", "reliability_score": 0.8, "verification_status": "verified", "supports_event": True, "claims": {}, "snippet": ""},
                                 {"evidence_id": "evd_2", "document_id": "DOC-2", "source": "示例监管公告", "source_type": "regulator", "url": "https://example.com/2", "published_at": "2026-12-18T09:30:00+08:00", "independence_group": "g2", "reliability_score": 0.9, "verification_status": "verified", "supports_event": True, "claims": {}, "snippet": ""}]},
            "c_event": {"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "lawsuit", "event_time": "2026-12-18T00:00:00+00:00", "description": "星河智能面临诉讼", "event_cluster_id": "evt_1", "evidence_ids": ["evd_1", "evd_2"], "structured_attributes": {}},
            "c_evidence": [
                {"evidence_id": "evd_1", "event_id": "evt_1", "source_url": "https://example.com/1", "verification_status": "verified", "source_reliability": 0.8, "published_at": "2026-12-18T09:00:00+08:00", "verified_at": "2026-12-18T10:00:00+00:00", "contradiction_group_id": None, "verification_notes": "x"},
                {"evidence_id": "evd_2", "event_id": "evt_1", "source_url": "https://example.com/2", "verification_status": "verified", "source_reliability": 0.9, "published_at": "2026-12-18T09:30:00+08:00", "verified_at": "2026-12-18T10:00:00+00:00", "contradiction_group_id": None, "verification_notes": "x"}]}]},
    }


def _install_fake(monkeypatch, responses):
    def handler(request):
        return httpx.Response(200, json=responses[request.url.path])
    monkeypatch.setattr(external_agents, "build_gateway_client",
                        lambda: external_agents.GatewayClient("http://gw", 5.0, transport=httpx.MockTransport(handler)))


def test_full_external_task_runs_a_b_and_c_steps(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    _install_fake(monkeypatch, _gw_responses())
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201
    task = r.json()
    assert task["entity_id"] == "ent_xinghe_001"
    steps = task["steps"]
    assert [s["action"] for s in steps] == ["collect", "match", "detect", "verify", "assess", "alert"]
    assert all(s["status"] == "success" for s in steps), [(s["action"], s["status"], s["output_summary"]) for s in steps]
    assert all(s["output_summary"].get("via") == "external" for s in steps[:4])
    assert task["result"]["events"][0]["event_id"] == "evt_1"
    assert task["result"]["events"][0]["verification_status"] == "verified"
    assert task["result"]["assessment"]["risk_score"] == 30.0
    assert len(task["result"]["evidence"]) == 2


def test_second_external_task_does_not_duplicate_rows(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    _install_fake(monkeypatch, _gw_responses())
    client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
    from app.models.monitoring_entities import MonitorDocument
    with SessionLocal() as db:
        assert db.query(MonitorDocument).filter(MonitorDocument.document_id == "DOC-1").count() == 1
        assert db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == "evt_1").count() == 1
        assert db.query(Evidence).filter(Evidence.evidence_id.in_(["evd_1", "evd_2"])).count() == 2


def test_detect_without_subtype_uses_event_type(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    responses = _gw_responses()
    responses["/api/integration/detect"]["events"][0].update(event_subtype=None, dimension_id=None)
    responses["/api/integration/verify"]["results"] = []
    _install_fake(monkeypatch, responses)
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201
    assert r.json()["result"]["events"][0]["event_type"] == "legal_regulatory"


def test_external_step_failure_is_traced(client, monkeypatch):
    monkeypatch.setattr("app.shared.core.config.settings.orchestrator_agent_mode", "external")
    def handler(request):
        if request.url.path == "/api/integration/entities":
            return httpx.Response(200, json=_gw_responses()["/api/integration/entities"])
        raise httpx.ConnectError("gateway down", request=request)
    monkeypatch.setattr(external_agents, "build_gateway_client",
                        lambda: external_agents.GatewayClient("http://gw:8200", 1.0, transport=httpx.MockTransport(handler)))
    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 201
    task = r.json()
    assert task["steps"][0]["status"] == "failed" and "http://gw:8200" in task["steps"][0]["output_summary"]["error"]
    assert task["status"] == "completed"
