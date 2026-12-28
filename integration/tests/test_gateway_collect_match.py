import json
import httpx
from fastapi.testclient import TestClient
from integration.api import create_app
from integration.config import GatewaySettings

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "language": "zh",
         "retrieval_target_ids": ["target_xinghe"], "availability_status": "active"}
A_MATCH = {"match_id": "m1", "document_id": "DOC-1", "revision_id": "REV-1", "target_entity_id": "ent_xinghe_001",
           "decision": "direct", "matched_entity_ids": ["ent_xinghe_001"], "match_confidence": 0.92,
           "relation_path": [], "via_entity_ids": [], "needs_human_review": False, "review_reason": None}

FAKE_URLS = dict(agent1_url="http://agent1", agent2_url="http://agent2",
                 member_b_url="http://member_b", member_c_url="http://member_c")


class FakeUpstreams:
    def __init__(self, run_statuses=("queued", "success"), sources_health="healthy"):
        self.run_statuses = list(run_statuses); self.sources_health = sources_health
        self.calls = []
    def __call__(self, request):
        self.calls.append((request.url.host, request.url.path))
        host, path = request.url.host, request.url.path
        if host == "agent1" and path == "/api/v1/monitoring/targets":
            return httpx.Response(200, json={"status": "success", "data": [{"target_id": "target_xinghe", "company_names": ["星河智能股份有限公司", "星河智能"]}]})
        if host == "agent1" and path == "/api/v1/monitoring/runs" and request.method == "POST":
            assert json.loads(request.content)["target_ids"] == ["target_xinghe"]
            return httpx.Response(202, json={"status": "success", "data": {"run_id": "run-1", "status": "queued"}})
        if host == "agent1" and path == "/api/v1/monitoring/runs/run-1":
            st = self.run_statuses.pop(0) if len(self.run_statuses) > 1 else self.run_statuses[0]
            return httpx.Response(200, json={"status": "success", "data": {"run_id": "run-1", "status": st}})
        if host == "agent1" and path == "/api/v1/documents":
            return httpx.Response(200, json={"status": "success", "data": {"total": 1, "limit": 500, "offset": 0, "items": [A_DOC]}})
        if host == "agent1" and path == "/api/v1/sources":
            return httpx.Response(200, json={"status": "success", "data": [
                {"source_id": "mock_news", "source_name": "示例财经新闻", "enabled": True, "health_status": self.sources_health, "last_document_count": 1}]})
        if host == "agent2" and path == "/api/v1/entities/match":
            return httpx.Response(200, json={"status": "success", "data": {"document_id": "DOC-1", "revision_id": "REV-1", "results": [A_MATCH]}})
        if host == "agent1" and path == "/health":
            return httpx.Response(200, json={"ok": True})
        return httpx.Response(404, json={"detail": f"unexpected {host} {path}"})

def _client(tmp_path, fake, **kw):
    settings = GatewaySettings(state_dir=tmp_path / ".state", run_poll_interval_seconds=0.0, **FAKE_URLS, **kw)
    return TestClient(create_app(settings, transport=httpx.MockTransport(fake)))

def test_collect_runs_a1_and_maps_sources_status(tmp_path):
    fake = FakeUpstreams(sources_health="failed")
    r = _client(tmp_path, fake).post("/api/integration/collect", json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 200
    body = r.json()
    assert body["a_entity_id"] == "ent_xinghe_001" and body["total"] == 1 and body["documents"][0]["document_id"] == "DOC-1"
    assert body["sources"] == [{"source": "示例财经新闻", "status": "error", "items": 1}]

def test_collect_resolves_a_entity_id_from_company_name_when_ids_differ(tmp_path):
    fake = FakeUpstreams()
    r = _client(tmp_path, fake).post("/api/integration/collect", json={"c_entity_id": "mon-legacy", "company_name": "星河智造", "run_collection": False})
    assert r.status_code == 200 and r.json()["a_entity_id"] == "ent_xinghe_001"

def test_collect_unknown_entity_is_422(tmp_path):
    r = _client(tmp_path, FakeUpstreams()).post("/api/integration/collect", json={"c_entity_id": "nope", "company_name": "不存在"})
    assert r.status_code == 422 and "unknown entity" in r.json()["detail"]

def test_collect_upstream_down_is_502(tmp_path):
    def down(request): raise httpx.ConnectError("refused", request=request)
    r = _client(tmp_path, down).post("/api/integration/collect", json={"c_entity_id": "ent_xinghe_001"})
    assert r.status_code == 502 and r.json()["status"] == "failed" and r.json()["errors"]

def test_collect_run_poll_timeout_returns_documents_with_warning(tmp_path):
    fake = FakeUpstreams(run_statuses=("running",))
    settings = GatewaySettings(state_dir=tmp_path / ".state", run_poll_interval_seconds=0.0,
                               run_poll_timeout_seconds=0.0, **FAKE_URLS)
    app = create_app(settings, transport=httpx.MockTransport(fake))
    r = TestClient(app).post("/api/integration/collect", json={"c_entity_id": "ent_xinghe_001"})
    assert r.status_code == 200 and r.json()["documents"][0]["document_id"] == "DOC-1"
    assert any("run" in w for w in r.json()["warnings"])

def test_match_returns_b_documents_and_caches_them(tmp_path):
    fake = FakeUpstreams()
    client = _client(tmp_path, fake)
    r = client.post("/api/integration/match", json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司", "documents": [A_DOC]})
    assert r.status_code == 200
    body = r.json()
    assert body["documents"][0]["document_id"] == "DOC-1" and body["documents"][0]["entity_id"] == "ent_xinghe_001"
    assert body["matches"][0]["match_id"] == "m1"
    cached = json.loads((tmp_path / ".state" / "documents.json").read_text(encoding="utf-8"))
    assert cached["entities"]["ent_xinghe_001"]["DOC-1"]["entity_id"] == "ent_xinghe_001"

def test_health_and_entities(tmp_path):
    fake = FakeUpstreams()
    client = _client(tmp_path, fake)
    assert client.get("/api/integration/entities").json()[0]["a_entity_id"] == "ent_xinghe_001"
    h = client.get("/health")
    assert h.status_code == 200 and set(h.json()["upstreams"]) == {"agent1", "agent2", "member_b", "member_c"}
