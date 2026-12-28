"""Wave 2 gateway reliability tests: error mapping, health, cache isolation,
match backlog, run step semantics, manual-review signalling and async runs."""
import importlib
import json
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from integration.api import create_app
from integration.config import GatewaySettings
from integration.document_cache import DocumentCache

FAKE_URLS = dict(agent1_url="http://agent1", agent2_url="http://agent2",
                 member_b_url="http://member_b", member_c_url="http://member_c")

A_DOC = {"document_id": "DOC-1", "revision_id": "REV-1", "revision_no": 1,
         "source": {"source_id": "mock_news", "source_name": "示例财经新闻", "source_type": "news"},
         "title": "星河智能公告", "content": "内容", "published_at": "2026-12-18T09:00:00+08:00",
         "fetched_at": "2026-12-18T10:00:00+08:00", "url": "https://example.com/1",
         "canonical_url": "https://example.com/1", "source_item_id": "s1", "content_hash": "h1",
         "language": "zh", "retrieval_target_ids": ["target_xinghe"], "availability_status": "active"}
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


class Fake:
    """Configurable fake upstreams; override any attribute to inject a failure."""

    def __init__(self, overrides=None, **kw):
        self.overrides = {**(overrides or {}), **kw}
        self.calls = []

    def __call__(self, request):
        host, path = request.url.host, request.url.path
        self.calls.append((host, path))
        key = (host, path)
        if key in self.overrides:
            override = self.overrides[key]
            return override(request) if callable(override) else override
        if host == "agent1" and path == "/api/v1/monitoring/targets":
            return httpx.Response(200, json={"status": "success", "data": [{"target_id": "target_xinghe", "company_names": ["星河智能股份有限公司"]}]})
        if host == "agent1" and path == "/api/v1/monitoring/runs":
            return httpx.Response(202, json={"status": "success", "data": {"run_id": "run-1", "status": "queued"}})
        if host == "agent1" and path == "/api/v1/monitoring/runs/run-1":
            return httpx.Response(200, json={"status": "success", "data": {"run_id": "run-1", "status": "success"}})
        if host == "agent1" and path == "/api/v1/documents":
            return httpx.Response(200, json={"status": "success", "data": {"total": 1, "limit": 500, "offset": 0, "items": [A_DOC]}})
        if host == "agent1" and path == "/api/v1/sources":
            return httpx.Response(200, json={"status": "success", "data": [{"source_id": "mock_news", "source_name": "示例财经新闻", "enabled": True, "health_status": "healthy", "last_document_count": 1}]})
        if host == "agent2" and path == "/api/v1/entities/match":
            body = json.loads(request.content)
            results = [dict(A_MATCH, document_id=body["document"]["document_id"],
                            revision_id=body["document"].get("revision_id", "REV-1"))]
            return httpx.Response(200, json={"status": "success", "data": {"document_id": body["document"]["document_id"],
                                                                           "revision_id": body["document"].get("revision_id", "REV-1"), "results": results}})
        if host == "member_b" and path == "/events/detect":
            return httpx.Response(200, json={"events": [B_EVENT], "review_items": [], "ignored_documents": []})
        if host == "member_b" and path == "/evidence/verify":
            return httpx.Response(200, json={"task_id": "t", "result": B_VERIFICATION})
        if host == "member_c":
            body = json.loads(request.content) if request.content else None
            if path == "/api/corporate/events":
                return httpx.Response(200, json={"ingested": ["evt_1"], "skipped_existing": []})
            if path == "/api/corporate/evidence":
                return httpx.Response(200, json={"ingested": 1, "skipped_existing": []})
            if path.endswith("/assess"):
                return httpx.Response(200, json={"entity_id": "ent_xinghe_001", "risk_score": 30.0,
                                                 "risk_level": "PENDING_APPROVAL",
                                                 "evidence_confidence": {"confidence_score": 0.49, "confidence_level": "LIMITED"}})
            if path.endswith("/impact-assessments"):
                return httpx.Response(200, json={"impact_id": "imp-1", "overall_impact_level": "MEDIUM"})
            if path.endswith("/alerts/evaluate"):
                return httpx.Response(200, json={"created": [], "created_count": 0, "skipped_duplicates": 0})
        if host in ("agent1", "agent2", "member_b") and path == "/health":
            return httpx.Response(200, json={"status": "ok"})
        if host == "member_c" and path == "/api/health":
            return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(404, json={"detail": f"unexpected {host} {path}"})


def _client(tmp_path, fake, **kw):
    settings = GatewaySettings(state_dir=tmp_path / ".state", run_poll_interval_seconds=0.0, **FAKE_URLS, **kw)
    return TestClient(create_app(settings, transport=httpx.MockTransport(fake)))


# --- 1. unified upstream errors ---------------------------------------------
def test_upstream_timeout_maps_to_504(tmp_path):
    def slow(request):
        raise httpx.ReadTimeout("slow", request=request)
    client = _client(tmp_path, Fake({("member_b", "/events/detect"): slow}))
    r = client.post("/api/integration/detect", json={"documents": [B_DOC]})
    assert r.status_code == 504
    body = r.json()
    assert body["status"] == "failed" and body["error"]["code"] == "upstream_timeout"
    assert body["error"]["upstream"] == "member_b"
    assert body["errors"] == [body["error"]["message"]]


def test_upstream_connect_error_maps_to_502_unreachable(tmp_path):
    def down(request):
        raise httpx.ConnectError("refused 10.0.0.5", request=request)
    r = _client(tmp_path, Fake({("agent1", "/api/v1/documents"): down})).post(
        "/api/integration/collect", json={"c_entity_id": "ent_xinghe_001", "run_collection": False})
    assert r.status_code == 502
    body = r.json()
    assert body["error"]["code"] == "upstream_unreachable" and "agent1" in body["error"]["message"]
    assert "10.0.0.5" not in r.text  # internal details are not leaked


def test_upstream_http_error_hides_raw_body(tmp_path):
    r = _client(tmp_path, Fake({("member_b", "/events/detect"): httpx.Response(500, json={"detail": "secret stack boom"})})).post(
        "/api/integration/detect", json={"documents": [B_DOC]})
    assert r.status_code == 502
    body = r.json()
    assert body["error"]["code"] == "upstream_http_error" and body["error"]["upstream_status"] == 500
    assert "boom" not in r.text


def test_upstream_non_json_2xx_is_bad_gateway(tmp_path):
    r = _client(tmp_path, Fake({("member_b", "/events/detect"): httpx.Response(200, text="<html>not json</html>")})).post(
        "/api/integration/detect", json={"documents": [B_DOC]})
    assert r.status_code == 502 and r.json()["error"]["code"] == "upstream_invalid_response"


def test_upstream_wrong_shape_is_bad_gateway(tmp_path):
    r = _client(tmp_path, Fake({("member_b", "/events/detect"): httpx.Response(200, json={"unexpected": True})})).post(
        "/api/integration/detect", json={"documents": [B_DOC]})
    assert r.status_code == 502 and r.json()["error"]["code"] == "upstream_invalid_response"


def test_upstream_schema_validation_error_is_bad_gateway(tmp_path):
    bad_verification = {"event_id": "evt_1"}  # missing required verification fields
    r = _client(tmp_path, Fake({("member_b", "/evidence/verify"): httpx.Response(200, json={"result": bad_verification})})).post(
        "/api/integration/verify", json={"c_entity_id": "ent_xinghe_001", "events": [B_EVENT], "documents": [B_DOC]})
    assert r.status_code == 502
    body = r.json()
    assert body["error"]["code"] == "upstream_schema_error" and body["error"]["upstream"] == "member_b"


def test_agent_failed_envelope_is_not_disguised_as_success(tmp_path):
    failed_env = httpx.Response(200, json={"status": "failed", "data": None, "errors": [{"message": "adapter crashed"}]})
    r = _client(tmp_path, Fake({("agent1", "/api/v1/documents"): failed_env})).post(
        "/api/integration/collect", json={"c_entity_id": "ent_xinghe_001", "run_collection": False})
    assert r.status_code == 502 and r.json()["error"]["code"] == "upstream_business_error"


def test_unknown_entity_still_422_with_detail(tmp_path):
    r = _client(tmp_path, Fake()).post("/api/integration/collect", json={"c_entity_id": "nope", "run_collection": False})
    assert r.status_code == 422 and "unknown entity" in r.json()["detail"]


# --- 2. health ---------------------------------------------------------------
def test_health_reports_per_upstream_status_and_is_degraded_when_one_down(tmp_path):
    def slow(request):
        time.sleep(0.3)
        raise httpx.ReadTimeout("slow", request=request)
    fake = Fake({("member_b", "/health"): slow, ("member_c", "/api/health"): slow})
    started = time.perf_counter()
    h = _client(tmp_path, fake, health_timeout_seconds=0.1, timeout_seconds=0.1).get("/health")
    elapsed = time.perf_counter() - started
    assert h.status_code == 200
    body = h.json()
    assert body["status"] == "degraded" and body["gateway"] == "ok"
    assert body["upstreams"]["agent1"]["ok"] is True and body["upstreams"]["agent1"]["status"] == "ok"
    assert body["upstreams"]["member_b"]["ok"] is False and body["upstreams"]["member_b"]["status"] == "timeout"
    assert body["upstreams"]["member_c"]["status"] == "timeout"
    assert elapsed < 0.55  # concurrent probes: two 0.3s hangs overlap instead of adding up


def test_health_ok_when_all_upstreams_healthy(tmp_path):
    body = _client(tmp_path, Fake()).get("/health").json()
    assert body["status"] == "ok" and all(v["ok"] for v in body["upstreams"].values())


# --- 3. DocumentCache entity isolation + A-doc cache -------------------------
def test_document_cache_isolates_b_documents_per_entity(tmp_path):
    cache = DocumentCache(tmp_path / "docs.json")
    cache.put_b_documents("ent_1", [{"document_id": "A", "entity_id": "ent_1"}])
    cache.put_b_documents("ent_2", [{"document_id": "A", "entity_id": "ent_2"}, {"document_id": "B", "entity_id": "ent_2"}])
    assert [d["entity_id"] for d in cache.all_b_documents("ent_1")] == ["ent_1"]
    assert {d["document_id"] for d in cache.all_b_documents("ent_2")} == {"A", "B"}
    found, missing = cache.get_b_documents("ent_1", ["A", "B", "Z"])
    assert [d["document_id"] for d in found] == ["A"] and missing == ["B", "Z"]
    assert cache.all_b_documents("ent_unknown") == []


def test_document_cache_stores_a_documents_separately(tmp_path):
    cache = DocumentCache(tmp_path / "docs.json")
    cache.put_a_documents([{"document_id": "A", "title": "a"}, {"document_id": "B", "title": "b"}])
    cache.put_b_documents("ent_1", [{"document_id": "A"}])
    found, missing = cache.get_a_documents(["A", "Z"])
    assert [d["title"] for d in found] == ["a"] and missing == ["Z"]
    found_b, _ = cache.get_b_documents("ent_1", ["A", "B"])
    assert [d["document_id"] for d in found_b] == ["A"]


# --- 4. match backlog by document_ids ----------------------------------------
def test_match_accepts_document_ids_from_a_document_cache(tmp_path):
    fake = Fake()
    client = _client(tmp_path, fake)
    r1 = client.post("/api/integration/match", json={"c_entity_id": "ent_xinghe_001", "documents": [A_DOC]})
    assert r1.status_code == 200
    r2 = client.post("/api/integration/match", json={"c_entity_id": "ent_xinghe_001", "document_ids": ["DOC-1", "DOC-MISSING"]})
    assert r2.status_code == 200
    body = r2.json()
    assert [d["document_id"] for d in body["documents"]] == ["DOC-1"]
    assert body["matches"][0]["document_id"] == "DOC-1"
    assert any("DOC-MISSING" in w for w in body["warnings"])
    match_calls = [c for c in fake.calls if c == ("agent2", "/api/v1/entities/match")]
    assert len(match_calls) == 2


def test_detect_scopes_cached_documents_to_entity(tmp_path):
    seen = {}
    def detect(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"events": [], "review_items": [], "ignored_documents": []})
    fake = Fake({("member_b", "/events/detect"): detect})
    client = _client(tmp_path, fake)
    client.post("/api/integration/detect", json={"c_entity_id": "ent_xinghe_001", "documents": [B_DOC]})
    r = client.post("/api/integration/detect", json={"c_entity_id": "ent_other", "document_ids": ["DOC-1"]})
    assert r.status_code == 200 and seen["body"]["documents"] == []
    r2 = client.post("/api/integration/detect", json={"c_entity_id": "ent_xinghe_001", "document_ids": ["DOC-1"]})
    assert r2.status_code == 200 and [d["document_id"] for d in seen["body"]["documents"]] == ["DOC-1"]


# --- 5. run step semantics, skip reasons, manual review ----------------------
def test_run_skipped_steps_carry_reason_and_counts(tmp_path):
    fake = Fake({("member_b", "/events/detect"): httpx.Response(503, json={"detail": "down"})})
    body = _client(tmp_path, fake).post("/api/integration/run", json={"c_entity_id": "ent_xinghe_001"}).json()
    assert body["status"] == "partial"
    steps = {s["name"]: s for s in body["steps"]}
    assert [s["name"] for s in body["steps"]] == ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]
    assert steps["collect"]["status"] == "success" and steps["collect"]["output_count"] == 1
    assert steps["match"]["status"] == "success" and steps["match"]["input_count"] == 1
    assert steps["detect"]["status"] == "failed" and "member_b" in steps["detect"]["error"]
    for name in ("verify", "ingest", "assess", "impact", "alert"):
        assert steps[name]["status"] == "skipped"
        assert "detect" in steps[name]["reason"]
        assert steps[name]["duration_ms"] == 0.0
    for step in body["steps"]:
        assert {"name", "status", "duration_ms", "input_count", "output_count", "summary", "reason", "error"} <= set(step)


def test_run_result_contains_documents_events_evidence_and_manual_review(tmp_path):
    alerts = httpx.Response(200, json={"created": [{"alert_id": "a1", "priority": "P1", "title": "High risk", "severity": "CRITICAL"}],
                                       "created_count": 1, "skipped_duplicates": 0})
    body = _client(tmp_path, Fake({("member_c", "/api/agent6/entities/ent_xinghe_001/alerts/evaluate"): alerts})).post(
        "/api/integration/run", json={"c_entity_id": "ent_xinghe_001"}).json()
    assert body["status"] == "ok"
    assert body["documents"][0]["document_id"] == "DOC-1" and body["documents"][0]["match_decision"] == "direct"
    assert body["matches"][0]["match_id"] == "m1"
    assert body["events"][0]["event_id"] == "evt_1" and body["events"][0]["verification_status"] == "verified"
    assert body["evidence_items"][0]["evidence_id"] == "evd_1"
    assert body["evidence_items"][0]["source_name"] == "示例财经新闻"
    assert body["manual_review"]["required"] is True
    assert body["manual_review"]["status"] == "pending_human_review"
    assert body["manual_review"]["alert_ids"] == ["a1"]
    alert_step = next(s for s in body["steps"] if s["name"] == "alert")
    assert alert_step["output_count"] == 1


def test_run_manual_review_not_required_without_high_priority_alerts(tmp_path):
    body = _client(tmp_path, Fake()).post("/api/integration/run", json={"c_entity_id": "ent_xinghe_001"}).json()
    assert body["manual_review"]["required"] is False and body["manual_review"]["status"] == "not_required"


def test_run_collect_failure_marks_all_remaining_skipped(tmp_path):
    fake = Fake({("agent1", "/api/v1/monitoring/targets"): httpx.Response(503, json={"detail": "down"})})
    body = _client(tmp_path, fake).post("/api/integration/run", json={"c_entity_id": "ent_xinghe_001"}).json()
    assert body["status"] == "failed"
    assert body["steps"][0]["status"] == "failed"
    assert all(s["status"] == "skipped" and "collect" in s["reason"] for s in body["steps"][1:])


# --- 6. async runs + history --------------------------------------------------
def test_async_run_reaches_completion_and_is_listed_in_history(tmp_path):
    client = _client(tmp_path, Fake())
    r = client.post("/api/integration/runs", json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司"})
    assert r.status_code == 202
    run_id = r.json()["run_id"]
    body = None
    for _ in range(100):
        body = client.get(f"/api/integration/runs/{run_id}").json()
        if body["status"] != "running":
            break
        time.sleep(0.02)
    assert body["status"] == "ok", body
    assert [s["name"] for s in body["steps"]] == ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]
    assert all(s["status"] == "success" for s in body["steps"])
    assert body["result"]["assessment"]["risk_score"] == 30.0
    history = client.get("/api/integration/runs").json()
    assert history["runs"][0]["run_id"] == run_id and history["runs"][0]["status"] == "ok"
    assert history["runs"][0]["risk_score"] == 30.0
    saved = json.loads((tmp_path / ".state" / "runs.json").read_text(encoding="utf-8"))
    assert run_id in saved


def test_async_run_unknown_id_is_404(tmp_path):
    assert _client(tmp_path, Fake()).get("/api/integration/runs/does-not-exist").status_code == 404


def test_sync_run_completes_inline_without_polling(tmp_path):
    client = _client(tmp_path, Fake())
    r = client.post(
        "/api/integration/runs?sync=true",
        json={"c_entity_id": "ent_xinghe_001", "company_name": "星河智能股份有限公司"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok", body
    assert body["finished_at"]
    assert [s["name"] for s in body["steps"]] == ["collect", "match", "detect", "verify", "ingest", "assess", "impact", "alert"]
    assert all(s["status"] == "success" for s in body["steps"])
    assert body["result"]["assessment"]["risk_score"] == 30.0
    history = client.get("/api/integration/runs").json()
    assert history["runs"][0]["run_id"] == body["run_id"] and history["runs"][0]["status"] == "ok"
