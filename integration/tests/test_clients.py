import json
import httpx
import pytest
from integration.config import GatewaySettings, load_entity_map, resolve_entry
from integration.clients import GatewayClients, UpstreamError

def _settings(tmp_path):
    return GatewaySettings(state_dir=tmp_path / ".state")

def test_entity_map_loads_default_company():
    entries = load_entity_map(GatewaySettings().entity_map_path)
    assert entries == [{"c_entity_id": "ent_xinghe_001", "a_entity_id": "ent_xinghe_001",
                        "company_name": "星河智能股份有限公司", "aliases": ["星河智能", "星河智造"]}]

def test_resolve_entry_by_id_then_name_and_alias():
    entries = load_entity_map(GatewaySettings().entity_map_path)
    assert resolve_entry(entries, c_entity_id="ent_xinghe_001")["a_entity_id"] == "ent_xinghe_001"
    assert resolve_entry(entries, c_entity_id="mon-legacy", company_name="星河智能股份有限公司") is not None
    assert resolve_entry(entries, company_name="星河智造") is not None
    assert resolve_entry(entries, company_name="不存在的公司") is None

def test_agent1_list_documents_unwraps_envelope(tmp_path):
    def handler(request):
        assert request.url.path == "/api/v1/documents" and request.url.params["limit"] == "500"
        return httpx.Response(200, json={"status": "success", "data": {"total": 1, "limit": 500, "offset": 0, "items": [{"document_id": "d1"}]}})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    assert c.agent1_list_documents() == [{"document_id": "d1"}]

def test_agent2_match_posts_document_and_targets(tmp_path):
    seen = {}
    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"status": "success", "data": {"document_id": "d1", "revision_id": "r1", "results": [{"match_id": "m1"}]}})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    out = c.agent2_match({"document_id": "d1"}, ["ent_xinghe_001"])
    assert seen == {"document": {"document_id": "d1"}, "target_entity_ids": ["ent_xinghe_001"]}
    assert out["results"][0]["match_id"] == "m1"

def test_member_c_create_impact_then_evaluate(tmp_path):
    paths = []
    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(200, json={"ok": True})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    c.member_c_create_impact("ent_xinghe_001")
    c.member_c_evaluate_alerts("ent_xinghe_001")
    assert paths == ["/api/agent6/entities/ent_xinghe_001/impact-assessments",
                     "/api/agent6/entities/ent_xinghe_001/alerts/evaluate"]

def test_clients_wrap_upstream_errors(tmp_path):
    def handler(request):
        raise httpx.ConnectError("connection refused", request=request)
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    with pytest.raises(UpstreamError, match="agent1"):
        c.agent1_list_documents()
    def handler500(request):
        return httpx.Response(500, json={"detail": "boom"})
    c2 = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler500))
    with pytest.raises(UpstreamError, match="member_b") as excinfo:
        c2.member_b_detect([])
    assert excinfo.value.upstream_status == 500 and excinfo.value.code == "upstream_http_error"

def test_member_b_verify_returns_result_field(tmp_path):
    def handler(request):
        assert request.url.path == "/evidence/verify"
        return httpx.Response(200, json={"task_id": "t", "result": {"event_id": "e1", "verification_status": "verified"}})
    c = GatewayClients(_settings(tmp_path), transport=httpx.MockTransport(handler))
    assert c.member_b_verify({"event_id": "e1"}, [])["verification_status"] == "verified"
