import json
import httpx
from fastapi.testclient import TestClient
from integration.api import create_app
from integration.config import GatewaySettings

FAKE_URLS = dict(agent1_url="http://agent1", agent2_url="http://agent2",
                 member_b_url="http://member_b", member_c_url="http://member_c")

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "language": "zh",
         "retrieval_target_ids": ["target_xinghe"], "availability_status": "active"}
A_MATCH = {"match_id": "m1", "document_id": "DOC-1", "revision_id": "REV-1", "target_entity_id": "ent_xinghe_001",
           "decision": "direct", "matched_entity_ids": ["ent_xinghe_001"], "match_confidence": 0.92,
           "relation_path": [], "via_entity_ids": [], "needs_human_review": False, "review_reason": None}
B_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1, "source": "示例财经新闻",
         "title": "星河智能违约", "published_at": "2026-12-18T09:00:00+08:00", "url": "https://example.com/1",
         "content": "内容", "entity_id": "ent_xinghe_001", "entity_name": "星河智能股份有限公司",
         "match_confidence": 0.92, "match_decision": "direct", "needs_human_review": False,
         "source_type": "mainstream_news", "is_reprint": False, "metadata": {}}
B_EVENT = {"event_id": "evt_1", "entity_id": "ent_xinghe_001", "event_type": "financial",
           "event_subtype": "financial_distress", "dimension_id": "financial_risk", "event_title": "星河智能违约",
           "event_time": "2026-12-18", "event_status": "new", "event_severity": "critical", "description": "desc",
           "document_ids": ["DOC-1"], "timeline": [{"event_time": "2026-12-18", "document_id": "DOC-1", "note": None, "status": "new"}]}
B_VERIFICATION = {"event_id": "evt_1", "verification_status": "verified", "independent_sources": 1,
                  "independent_sources_total": 1, "supporting_evidence": ["evd_1"], "contradicting_evidence": [],
                  "unverified_claims": [], "contradictions": [], "needs_human_review": False, "review_reasons": [],
                  "created_at": "2026-12-18T10:00:00+00:00",
                  "evidence": [{"evidence_id": "evd_1", "document_id": "DOC-1", "revision_id": "REV-1", "source": "示例财经新闻",
                                "source_type": "mainstream_news", "url": "https://example.com/1",
                                "published_at": "2026-12-18T09:00:00+08:00", "independence_group": "grp_1",
                                "reliability_score": 0.8, "verification_status": "verified", "supports_event": True,
                                "claims": {}, "snippet": ""}]}


class RunFake:
    def __init__(self, detect_fails=False):
        self.detect_fails = detect_fails
        self.c_calls = []
        self.bodies = {}

    def __call__(self, request):
        host, path = request.url.host, request.url.path
        body = json.loads(request.content) if request.content else None
        if host == "agent1" and path == "/api/v1/monitoring/targets":
            return httpx.Response(200, json={"status": "success", "data": [{"target_id": "target_xinghe", "company_names": ["星河智能股份有限公司"]}]})
        if host == "agent1" and path == "/api/v1/monitoring/runs" and request.method == "POST":
            return httpx.Response(202, json={"status": "success", "data": {"run_id": "run-1", "status": "queued"}})
        if host == "agent1" and path == "/api/v1/monitoring/runs/run-1":
            return httpx.Response(200, json={"status": "success", "data": {"run_id": "run-1", "status": "success"}})
        if host == "agent1" and path == "/api/v1/documents":
            return httpx.Response(200, json={"status": "success", "data": {"total": 1, "limit": 500, "offset": 0, "items": [A_DOC]}})
        if host == "agent1" and path == "/api/v1/sources":
            return httpx.Response(200, json={"status": "success", "data": [{"source_id": "mock_news", "source_name": "示例财经新闻", "enabled": True, "health_status": "healthy", "last_document_count": 1}]})
        if host == "agent2" and path == "/api/v1/entities/match":
            return httpx.Response(200, json={"status": "success", "data": {"document_id": "DOC-1", "revision_id": "REV-1", "results": [A_MATCH]}})
        if host == "member_b" and path == "/events/detect":
            if self.detect_fails:
                return httpx.Response(503, json={"detail": "member_b unavailable"})
            return httpx.Response(200, json={"events": [B_EVENT], "review_items": [], "ignored_documents": []})
        if host == "member_b" and path == "/evidence/verify":
            return httpx.Response(200, json={"task_id": "t", "result": B_VERIFICATION})
        if host == "member_c":
            self.c_calls.append((request.method, path))
            self.bodies[path] = body
            if path == "/api/corporate/events":
                return httpx.Response(200, json={"ingested": ["evt_1"], "skipped_existing": []})
            if path == "/api/corporate/evidence":
                return httpx.Response(200, json={"ingested": 1, "skipped_existing": []})
            if path.endswith("/assess"):
                return httpx.Response(200, json={"entity_id": "ent_xinghe_001", "risk_score": 30.0,
                                                 "risk_level": "PENDING_APPROVAL", "evidence_confidence": {"confidence_score": 0.6}})
            if path.endswith("/impact-assessments"):
                return httpx.Response(200, json={"impact_id": "imp-1"})
            if path.endswith("/alerts/evaluate"):
                return httpx.Response(200, json={"alerts": []})
        return httpx.Response(404, json={"detail": f"unexpected {host} {path}"})


def _client(tmp_path, fake):
    settings = GatewaySettings(state_dir=tmp_path / ".state", run_poll_interval_seconds=0.0, **FAKE_URLS)
    return TestClient(create_app(settings, transport=httpx.MockTransport(fake)))


def test_run_happy_path_calls_steps_in_order(tmp_path):
    seen = RunFake()
    r = _client(tmp_path, seen).post("/api/integration/run", json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司"})
    body = r.json()
    assert r.status_code == 200 and body["status"] == "ok", body
    assert [s["name"] for s in body["steps"]] == ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]
    assert all(s["status"] == "success" for s in body["steps"])
    assert seen.c_calls == [
        ("POST", "/api/corporate/events"), ("POST", "/api/corporate/evidence"),
        ("POST", "/api/corporate/entities/ent_xinghe_001/assess"),
        ("POST", "/api/agent6/entities/ent_xinghe_001/impact-assessments"),
        ("POST", "/api/agent6/entities/ent_xinghe_001/alerts/evaluate"),
    ]
    assert body["assessment"]["risk_score"] == 30.0
    assess_body = seen.bodies["/api/corporate/entities/ent_xinghe_001/assess"]
    assert assess_body["dimension_scores"]["financial_risk"] == 30.0
    assert assess_body["dimension_scores"]["legal_regulatory_risk"] is None
    assert assess_body["weights"] == {
        "financial_risk": 1/6, "legal_regulatory_risk": 1/6, "reputation_risk": 1/6,
        "operational_risk": 1/6, "transaction_risk": 1/6, "cyber_network_risk": 1/6}


def test_run_records_partial_failure_when_b_detect_fails(tmp_path):
    seen = RunFake(detect_fails=True)
    body = _client(tmp_path, seen).post("/api/integration/run", json={"c_entity_id": "ent_xinghe_001"}).json()
    assert body["status"] == "partial"
    assert any("member_b" in e for e in body["errors"])
    assert [s["status"] for s in body["steps"]][:4] == ["success", "success", "failed", "skipped"]
    assert seen.c_calls == []
