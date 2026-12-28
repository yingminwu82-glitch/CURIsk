import httpx
from app.services.orchestrator import external_agents
from app.services.monitoring.service import MonitoringService

def _fake_gateway(responses, seen):
    def handler(request):
        seen.append((request.method, request.url.path, request.content))
        return httpx.Response(200, json=responses[request.url.path])
    return httpx.MockTransport(handler)

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "content_hash": "h1", "language": "zh"}
A_DOC_2 = dict(A_DOC, document_id="DOC-2", title="无关新闻", content_hash="h2", canonical_url="https://example.com/2", url="https://example.com/2")
COLLECT = {"a_entity_id": "ent_xinghe_001", "documents": [A_DOC, A_DOC_2], "total": 2,
           "sources": [{"source": "示例财经新闻", "status": "ok", "items": 2}], "warnings": []}
MATCHES = {"a_entity_id": "ent_xinghe_001", "documents": [], "matches": [
    {"match_id": "m1", "document_id": "DOC-1", "target_entity_id": "ent_xinghe_001", "decision": "direct", "match_confidence": 0.92, "needs_human_review": False, "review_reason": None},
    {"match_id": "m2", "document_id": "DOC-2", "target_entity_id": "ent_xinghe_001", "decision": "ambiguous", "match_confidence": 0.55, "needs_human_review": True, "review_reason": "same name"}]}

def _patch(monkeypatch, transport):
    monkeypatch.setattr(external_agents, "build_gateway_client", lambda: external_agents.GatewayClient("http://gw", 5.0, transport=transport))

def test_collect_persists_monitor_documents_and_is_idempotent(client, monkeypatch):
    seen = []
    _patch(monkeypatch, _fake_gateway({"/api/integration/collect": COLLECT}, seen))
    from app.shared.core.database import SessionLocal
    from app.models.monitoring_entities import MonitorTarget
    with SessionLocal() as db:
        target = MonitoringService(db).create_target("星河智能股份有限公司", entity_id="ent_xinghe_001")
        state = {}
        out = external_agents.collect(db, target, state)
        assert out[0] == COLLECT["sources"] and out[2] == "completed"
        assert [d.document_id for d in out[1]] == ["DOC-1", "DOC-2"] and state["a_documents"][0]["document_id"] == "DOC-1"
        again = external_agents.collect(db, target, state)
        assert again[1] == []
        assert db.query(MonitorTarget).count() == 1

def test_match_maps_decisions_to_c_statuses(client, monkeypatch):
    seen = []
    _patch(monkeypatch, _fake_gateway({"/api/integration/collect": COLLECT, "/api/integration/match": MATCHES}, seen))
    from app.shared.core.database import SessionLocal
    with SessionLocal() as db:
        target = MonitoringService(db).create_target("星河智能股份有限公司", entity_id="ent_xinghe_001")
        state = {}
        _, docs, _ = external_agents.collect(db, target, state)
        matched = external_agents.match(db, target, state, docs)
        assert {d.document_id: d.match_status for d in matched} == {"DOC-1": "matched", "DOC-2": "needs_review"}
        assert all(d.entity_id == "ent_xinghe_001" for d in matched)

def test_gateway_client_raises_gateway_error_with_url():
    def handler(request): raise httpx.ConnectError("refused", request=request)
    c = external_agents.GatewayClient("http://gw:8200", 1.0, transport=httpx.MockTransport(handler))
    try:
        c.get_entities()
    except external_agents.GatewayError as exc:
        assert "http://gw:8200" in str(exc)
    else:
        raise AssertionError("expected GatewayError")
