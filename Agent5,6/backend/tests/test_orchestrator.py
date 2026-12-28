"""Phase 12 orchestrator tests (offline fixtures — no network)."""
from __future__ import annotations

from datetime import datetime, timezone

DT = datetime(2026, 12, 20, tzinfo=timezone.utc)


def _doc(title, content, url, source="CNBC Business"):
    return {"title": title, "content": content, "url": url, "published_at": DT, "source_name": source}


def _verified_feed(url: str):
    """Two independent outlets report the same lawsuit → verified."""
    if "cnbc" in url:
        return [_doc("Acme Corp faces class action lawsuit",
                     "Shareholders filed a class action lawsuit against Acme Corp alleging product defects.", "https://cnbc.test/acme-1")]
    if "dowjones" in url:
        return [_doc("Acme Corp faces class action lawsuit over defects",
                     "Investors accuse Acme Corp of misleading disclosures; a lawsuit was filed this week.", "https://mw.test/acme-2", "MarketWatch Top Stories")]
    raise RuntimeError("source unavailable")


# --- planner ------------------------------------------------------------------
def test_goal_classification_and_plans():
    from app.services.orchestrator.planner import build_plan, classify_goal

    assert classify_goal("Monitor Acme Corp news") == "company_monitoring"
    assert classify_goal("Investigate the corporate risk of Acme") == "corporate_risk_investigation"
    assert classify_goal("Check regulatory and legal exposure") == "regulatory_legal_investigation"
    assert classify_goal("What are the recent risk changes?") == "recent_risk_changes"
    assert classify_goal("Verify the evidence for Acme") == "evidence_verification"
    assert classify_goal("Produce a full intelligence report") == "full_corporate_intelligence_report"

    actions = [s["action"] for s in build_plan("corporate_risk_investigation")]
    assert actions == ["collect", "match", "detect", "verify", "assess", "alert"]
    assert [s["action"] for s in build_plan("recent_risk_changes")] == ["assess", "alert"]
    assert [s["action"] for s in build_plan("evidence_verification")] == ["verify_existing", "assess", "alert"]
    assert all(s["step"] == i + 1 and s["reason"] for i, s in enumerate(build_plan("company_monitoring")))


# --- end-to-end: plan → dynamic agents → human review pause → resume → case → report
def test_full_investigation_pauses_for_high_risk_alert_then_resumes(client, monkeypatch):
    from app.services.monitoring import feeds as feeds_mod

    monkeypatch.setattr(feeds_mod, "fetch_feed", _verified_feed)

    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk for Acme Corp", "company_name": "Acme Corp"})
    assert r.status_code == 201
    task = r.json()
    tid = task["task_id"]
    assert task["task_type"] == "corporate_risk_investigation"
    assert task["status"] == "waiting_review"
    assert task["plan"][0]["action"] == "collect"

    # real execution trace: one step per agent, all successful, with durations
    steps = task["steps"]
    assert [s["action"] for s in steps] == ["collect", "match", "detect", "verify", "assess", "alert"]
    assert all(s["status"] == "success" for s in steps)
    assert all(s["duration_ms"] >= 0 for s in steps)
    assert steps[0]["data_sources"] and "CNBC Business" in steps[0]["data_sources"]
    assert steps[4]["triggered_next"] is False  # first assessment: no previous score to compare against
    # event/evidence/score are real results from the agents
    res = task["result"]
    assert res["documents_fetched"] == 2 and res["documents_matched"] == 2
    assert len(res["events"]) == 2 and len(res["evidence"]) == 2
    assert all(e["verification_status"] == "verified" for e in res["evidence"])
    assert res["assessment"]["risk_score"] == 60.0
    assert res["assessment"]["risk_level"] == "PENDING_APPROVAL"
    assert res["assessment"]["completeness"] == "PARTIAL"
    assert len(res["alerts"]) >= 1
    assert res["case_ids"] == []  # case deferred until the high-risk alert is confirmed

    # human review rows: important_event (2 verified legal events) + high_risk_alert (>=1)
    reviews = client.get(f"/api/orchestrator/reviews?task_id={tid}&status=pending").json()
    types = [rv["review_type"] for rv in reviews]
    assert types.count("important_event") == 2
    assert types.count("high_risk_alert") >= 1
    assert task["steps"][-1]["needs_human"] is True

    # cannot resume while reviews are pending
    blocked = client.post(f"/api/orchestrator/tasks/{tid}/resume")
    assert blocked.status_code == 409

    # human decisions: confirm the high-risk alert(s), confirm the important events
    alerts_before = client.get("/api/monitor/alerts").json()
    for rv in reviews:
        patched = client.patch(f"/api/orchestrator/reviews/{rv['review_id']}", json={"status": "confirmed", "notes": "confirmed by analyst"})
        assert patched.status_code == 200
        assert patched.json()["status"] == "confirmed"
    # confirming a high-risk alert moved the alert to "pending" (being worked)
    alert_now = client.get("/api/monitor/alerts").json()
    assert any(a["status"] == "pending" for a in alert_now)
    assert len(alerts_before) == len(alert_now)

    # resume → re-assess, re-evaluate alerts, create risk case
    resumed = client.post(f"/api/orchestrator/tasks/{tid}/resume")
    assert resumed.status_code == 200
    t2 = resumed.json()
    assert t2["status"] == "completed"
    actions = [s["action"] for s in t2["steps"]]
    assert actions[:6] == ["collect", "match", "detect", "verify", "assess", "alert"]
    assert "assess" in actions[6:] and "alert" in actions[6:]
    assert len(t2["result"]["case_ids"]) == 1

    # risk case is linked to alert / event / evidence / assessment
    cases = client.get("/api/orchestrator/cases").json()
    assert len(cases) == 1
    case = cases[0]
    assert case["entity_id"] == t2["entity_id"]
    assert case["status"] == "open" and case["priority"] == "HIGH"
    assert case["risk_category"] == "legal_regulatory_risk"
    assert case["alert_ids"] and case["triggering_event_ids"] and case["evidence_ids"]
    assert case["assessment_id"]

    # case management: owner / status / notes / resolution
    upd = client.patch(f"/api/orchestrator/cases/{case['case_id']}", json={"status": "in_progress", "owner": "analyst-1", "note": "starting review"}).json()
    assert upd["status"] == "in_progress" and upd["owner"] == "analyst-1" and len(upd["notes"]) >= 2
    upd2 = client.patch(f"/api/orchestrator/cases/{case['case_id']}", json={"status": "resolved", "resolution": "confirmed and escalated"}).json()
    assert upd2["status"] == "resolved" and upd2["resolution"] == "confirmed and escalated"

    # final intelligence report is built from the real results
    report = t2["result"]["report"]
    assert "Acme Corp" in report["executive_summary"]
    assert report["key_findings"] and report["evidence_basis"]
    assert report["risk_assessment"]["risk_score"] == 60.0
    assert any("PENDING_APPROVAL" in x for x in report["limitations"])

    # overview reflects the run
    ov = client.get("/api/orchestrator/overview").json()
    assert ov["tasks_total"] == 1 and ov["tasks_completed"] == 1
    assert ov["success_rate"] == 100.0
    assert ov["pending_reviews"] == 0
    assert ov["open_cases"] == 0 and ov["cases_total"] == 1
    assert ov["recent_alerts"]
    assert len(ov["agent_status"]) >= 5


# --- entity match uncertainty → human review → confirm → resume extracts events
def test_entity_match_review_pauses_and_resume_after_confirm(client, monkeypatch):
    from app.services.monitoring import feeds as feeds_mod

    def keyword_only_feed(url: str):
        if "cnbc" in url:
            return [_doc("Tech IPO market heats up amid lawsuit chatter", "An IPO filing mentions a lawsuit filed this week.", "https://cnbc.test/ipo-1")]
        return []

    monkeypatch.setattr(feeds_mod, "fetch_feed", keyword_only_feed)

    # target with keyword IPO → the document matches on keyword only → needs_review
    created = client.post("/api/monitor/targets", json={"company_name": "Acme Corp", "keywords": ["IPO"], "entity_id": "mon-acme"})
    assert created.status_code == 201

    r = client.post("/api/orchestrator/tasks", json={"goal": "Monitor Acme Corp", "entity_id": "mon-acme"})
    assert r.status_code == 201
    task = r.json()
    tid = task["task_id"]
    assert task["task_type"] == "company_monitoring"
    assert task["status"] == "waiting_review"
    actions = [s["action"] for s in task["steps"]]
    assert actions == ["collect", "match", "detect", "verify", "assess", "alert"]  # skipped steps recorded
    assert [s["status"] for s in task["steps"]][2:] == ["skipped", "skipped", "skipped", "skipped"]
    assert task["steps"][1]["needs_human"] is True
    assert task["result"]["assessment"] is None

    reviews = client.get(f"/api/orchestrator/reviews?task_id={tid}&status=pending").json()
    assert len(reviews) == 1 and reviews[0]["review_type"] == "entity_match"

    # confirm → document becomes matched; resume extracts events from the confirmed document
    client.patch(f"/api/orchestrator/reviews/{reviews[0]['review_id']}", json={"status": "confirmed", "notes": "yes it is Acme"})
    docs = client.get("/api/monitor/documents?entity_id=mon-acme").json()
    assert docs and docs[0]["match_status"] == "matched"

    resumed = client.post(f"/api/orchestrator/tasks/{tid}/resume").json()
    assert resumed["status"] == "completed"
    res = resumed["result"]
    assert len(res["events"]) >= 1
    assert res["assessment"]["risk_score"] == 15.0  # one partially_supported lawsuit event → legal_regulatory_risk 15
    assert res["alerts"] == []  # provisional legal score 15 does not reach any alert rule threshold
    assert any(s["action"] == "detect" and s["agent"].startswith("Agent 3") for s in resumed["steps"][6:])
    # merged report covers the whole investigation (no stale "no events" placeholder, matched count carried over)
    assert all("No new risk events" not in f for f in res["report"]["key_findings"])
    assert res["report"]["key_findings"]
    assert "1 matched" in res["report"]["executive_summary"]


# --- insufficient evidence → autonomous remediation round collects from other sources
def test_insufficient_evidence_triggers_autonomous_remediation(client, monkeypatch):
    from app.services.monitoring import feeds as feeds_mod

    calls = {"cnbc": 0}

    def remediating_feed(url: str):
        if "cnbc" in url:
            calls["cnbc"] += 1
            return [_doc("Acme Corp denies class action lawsuit claims", "Acme Corp denies the lawsuit allegations filed this week.", "https://cnbc.test/denial")]
        if "dowjones" in url and calls["cnbc"] >= 2:
            return [_doc("Acme Corp faces regulatory investigation", "Regulators opened an investigation into Acme Corp.", "https://mw.test/inv", "MarketWatch Top Stories")]
        raise RuntimeError("source unavailable")

    monkeypatch.setattr(feeds_mod, "fetch_feed", remediating_feed)

    r = client.post("/api/orchestrator/tasks", json={"goal": "Investigate corporate risk for Acme Corp", "company_name": "Acme Corp"})
    assert r.status_code == 201
    task = r.json()
    actions = [s["action"] for s in task["steps"]]
    assert "remediate" in actions
    assert task["rounds"] == 1
    rem = [s for s in task["steps"] if s["action"] == "remediate"][0]
    assert rem["agent"].startswith("Orchestrator")
    assert rem["output_summary"]["new_documents"] >= 1
    assert rem["output_summary"]["new_events"] >= 1
    res = task["result"]
    statuses = {e["verification_status"] for e in res["evidence"]}
    assert "contradicted" in statuses  # first-round evidence was a denial
    assert statuses & {"verified", "partially_supported"}  # remediation found supporting evidence
    assert task["status"] == "completed"
    assert res["budget_used"] <= task["budget"]
    # a contradiction review was raised for the human (flow did not block on it)
    revs = client.get(f"/api/orchestrator/reviews?task_id={task['task_id']}").json()
    assert any(rv["review_type"] == "evidence_conflict" for rv in revs)


# --- all sources failing → task failed, nothing fabricated
def test_all_sources_failed_marks_task_failed(client, monkeypatch):
    from app.services.monitoring import feeds as feeds_mod

    def dead_feed(url: str):
        raise RuntimeError("network down")

    monkeypatch.setattr(feeds_mod, "fetch_feed", dead_feed)
    r = client.post("/api/orchestrator/tasks", json={"goal": "Monitor Acme Corp", "company_name": "Acme Corp"})
    task = r.json()
    assert task["status"] == "failed"
    assert task["steps"][0]["status"] == "failed"
    assert task["result"]["events"] == [] and task["result"]["alerts"] == []
    assert task["result"]["assessment"]["risk_score"] is None
    report = task["result"]["report"]
    assert "0/" in report["executive_summary"]
    ov = client.get("/api/orchestrator/overview").json()
    assert ov["tasks_failed"] == 1 and ov["success_rate"] == 0.0


# --- task types without collection: recent risk changes / evidence verification
def test_recent_risk_changes_task_type(client, monkeypatch):
    from app.services.monitoring import feeds as feeds_mod

    monkeypatch.setattr(feeds_mod, "fetch_feed", _verified_feed)
    client.post("/api/monitor/targets", json={"company_name": "Acme Corp", "entity_id": "mon-acme"})
    client.post("/api/monitor/targets/mon-acme/run")  # seed events/evidence/assessment

    r = client.post("/api/orchestrator/tasks", json={"goal": "What are the recent risk changes for Acme Corp?", "entity_id": "mon-acme"})
    task = r.json()
    assert task["task_type"] == "recent_risk_changes"
    assert [s["action"] for s in task["steps"]] == ["assess", "alert"]
    assert task["status"] == "completed"
    assert task["result"]["assessment"]["risk_score"] == 60.0

    r2 = client.post("/api/orchestrator/tasks", json={"goal": "Verify evidence for Acme Corp", "entity_id": "mon-acme"})
    t2 = r2.json()
    assert t2["task_type"] == "evidence_verification"
    assert [s["action"] for s in t2["steps"]] == ["verify_existing", "assess", "alert"]
    assert t2["result"]["assessment"]["risk_score"] == 60.0


def test_new_target_matches_previously_unmatched_backlog(client, monkeypatch):
    """A target added later can pick up documents already collected but unmatched."""
    from app.services.monitoring import feeds as feeds_mod

    def feed(url: str):
        if "cnbc" in url:
            return [_doc("Beta Corp faces class action lawsuit", "Shareholders sued Beta Corp in a class action lawsuit.", "https://cnbc.test/beta-1")]
        return []

    monkeypatch.setattr(feeds_mod, "fetch_feed", feed)
    client.post("/api/monitor/targets", json={"company_name": "Acme Corp", "entity_id": "mon-acme"})
    first = client.post("/api/monitor/targets/mon-acme/run").json()
    assert first["documents_fetched"] == 1 and first["documents_matched"] == 0

    client.post("/api/monitor/targets", json={"company_name": "Beta Corp", "entity_id": "mon-beta"})
    task = client.post("/api/orchestrator/tasks", json={"goal": "Monitor Beta Corp", "entity_id": "mon-beta"}).json()
    assert task["result"]["documents_fetched"] == 0  # incremental: no new RSS items
    assert task["result"]["documents_matched"] == 1   # matched from the previously unmatched backlog
    assert len(task["result"]["events"]) == 1
    assert task["result"]["assessment"]["risk_score"] == 15.0
    assert task["status"] == "completed"


def test_validation_errors(client):
    assert client.post("/api/orchestrator/tasks", json={"goal": "x"}).status_code == 422
    assert client.post("/api/orchestrator/tasks", json={"goal": "Monitor something"}).status_code == 422  # no target
    assert client.post("/api/orchestrator/tasks", json={"goal": "Monitor something", "entity_id": "missing"}).status_code == 422
    assert client.get("/api/orchestrator/tasks/missing").status_code == 404
    assert client.post("/api/orchestrator/tasks/missing/resume").status_code == 404
    assert client.patch("/api/orchestrator/reviews/missing", json={"status": "confirmed"}).status_code == 404
    assert client.patch("/api/orchestrator/cases/missing", json={"status": "closed"}).status_code == 404
