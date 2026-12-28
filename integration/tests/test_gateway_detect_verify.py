import json
import httpx
from fastapi.testclient import TestClient
from integration.api import create_app
from integration.config import GatewaySettings

FAKE_URLS = dict(agent1_url="http://agent1", agent2_url="http://agent2",
                 member_b_url="http://member_b", member_c_url="http://member_c")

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

def _fake(seen):
    def handler(request):
        host, path = request.url.host, request.url.path
        if host == "member_b" and path == "/events/detect":
            seen["detect_body"] = json.loads(request.content)
            return httpx.Response(200, json={"events": [B_EVENT], "review_items": [], "ignored_documents": []})
        if host == "member_b" and path == "/evidence/verify":
            seen["verify_body"] = json.loads(request.content)
            return httpx.Response(200, json={"task_id": "t", "result": B_VERIFICATION})
        return httpx.Response(404, json={"detail": f"unexpected {host} {path}"})
    return handler

def _client(tmp_path, seen):
    settings = GatewaySettings(state_dir=tmp_path / ".state", **FAKE_URLS)
    return TestClient(create_app(settings, transport=httpx.MockTransport(_fake(seen))))

def test_detect_with_documents_caches_and_returns_b_response(tmp_path):
    seen = {}
    r = _client(tmp_path, seen).post("/api/integration/detect", json={"documents": [B_DOC], "task_id": "task-1"})
    assert r.status_code == 200 and r.json()["events"][0]["event_id"] == "evt_1"
    assert seen["detect_body"]["documents"][0]["document_id"] == "DOC-1" and seen["detect_body"]["task_id"] == "task-1"

def test_detect_with_document_ids_reads_cache_and_warns_missing(tmp_path):
    seen = {}
    client = _client(tmp_path, seen)
    client.post("/api/integration/detect", json={"documents": [B_DOC]})
    r = client.post("/api/integration/detect", json={"document_ids": ["DOC-1", "DOC-MISSING"]})
    assert r.status_code == 200 and [d["document_id"] for d in seen["detect_body"]["documents"]] == ["DOC-1"]
    assert any("DOC-MISSING" in w for w in r.json()["warnings"])

def test_verify_uses_related_documents_and_rewrites_entity(tmp_path):
    seen = {}
    client = _client(tmp_path, seen)
    r = client.post("/api/integration/verify", json={"c_entity_id": "c-9", "company_name": "星河智能股份有限公司", "events": [B_EVENT], "documents": [B_DOC]})
    assert r.status_code == 200
    res = r.json()["results"][0]
    assert res["c_event"]["entity_id"] == "c-9"
    assert res["c_event"]["structured_attributes"]["a_entity_id"] == "ent_xinghe_001"
    assert res["c_event"]["event_type"] == "financial_distress"
    assert res["c_evidence"][0]["evidence_id"] == "evd_1"
    assert [d["document_id"] for d in seen["verify_body"]["documents"]] == ["DOC-1"]

def test_verify_falls_back_to_cached_documents_with_warning(tmp_path):
    seen = {}
    client = _client(tmp_path, seen)
    r = client.post("/api/integration/verify", json={"c_entity_id": "ent_xinghe_001", "events": [dict(B_EVENT, document_ids=[])]})
    assert r.status_code == 200 and any("no related documents" in w for w in r.json()["warnings"])
