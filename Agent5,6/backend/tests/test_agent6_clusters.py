"""Agent 6 — A6-03 Alert Clustering & Cluster-to-Case Escalation backend tests."""
from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError

from app.agents.agent5.models.corporate_entities import (
    AssessmentSnapshot,
    CorporateAssessment,
    CorporateRiskEvent,
    Evidence,
)
from app.agents.agent6.models import (
    A6Alert,
    A6AlertCluster,
    A6AlertClusterEscalation,
    A6AlertClusterEscalationAttempt,
    A6AlertClusterMembership,
    A6AlertClusterRule,
    A6AlertRule,
    A6CreditFacility,
    A6ImpactAssessment,
    A6InvestigationCase,
)
from app.agents.agent6.services import cases as cases_mod
from app.agents.agent6.services import cluster_escalation as ce_mod
from app.agents.agent6.services import clustering
from app.shared.core.database import SessionLocal

T0 = datetime(2026, 12, 20, 10, 0, 0, tzinfo=timezone.utc)
H = timedelta(hours=1)
D = timedelta(days=1)
DEFAULT_ENTITY = "E-CL"
UNSET = object()


def _alert(alert_id: str, *, entity_id: str = DEFAULT_ENTITY, created_at: datetime | None = None,
           severity: str = "HIGH", priority: str = "P2", status: str = "NEW", impact_level: str = "HIGH",
           linked_event_ids=None, linked_evidence_ids=None, linked_facility_ids=None,
           impact_id=UNSET, assessment_snapshot_id=UNSET, trigger_rules=UNSET, **kw) -> A6Alert:
    if impact_id is UNSET:
        impact_id = f"impact-{entity_id}-{alert_id}"
    if assessment_snapshot_id is UNSET:
        assessment_snapshot_id = f"snap-{entity_id}-{alert_id}"
    if trigger_rules is UNSET:
        trigger_rules = [{"rule_id": f"rule-{alert_id}", "rule_type": "IMPACT_LEVEL"}]
    ts = created_at or T0
    base = dict(
        alert_id=alert_id, entity_id=entity_id, title=f"Cluster test alert {alert_id}", summary="test",
        severity=severity, priority=priority, urgency="URGENT", status=status, impact_level=impact_level,
        confidence="MEDIUM", time_horizon="SHORT_TERM", impact_id=impact_id,
        assessment_snapshot_id=assessment_snapshot_id, trigger_rules=trigger_rules,
        linked_event_ids=linked_event_ids or [], linked_evidence_ids=linked_evidence_ids or [],
        linked_facility_ids=linked_facility_ids or [], escalation_level=0,
        created_at=ts, updated_at=ts,
    )
    base.update(kw)
    return A6Alert(**base)


def _save(*rows) -> None:
    db = SessionLocal()
    try:
        db.add_all(list(rows))
        db.commit()
    finally:
        db.close()


def _seed(*, events=(), evidence=(), facilities=(), impacts=(), snapshots=(), rules=(),
          entity: str = DEFAULT_ENTITY) -> None:
    db = SessionLocal()
    try:
        for eid in events:
            if db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == eid).first() is None:
                db.add(CorporateRiskEvent(
                    event_id=eid, entity_id=entity, event_type="lawsuit", dimension_id="legal_regulatory_risk",
                    event_time=T0, description="test event", evidence_ids=[],
                ))
        db.flush()
        if evidence:
            anchor = f"anchor-{entity}"
            if db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == anchor).first() is None:
                db.add(CorporateRiskEvent(
                    event_id=anchor, entity_id=entity, event_type="lawsuit", dimension_id="legal_regulatory_risk",
                    event_time=T0, description="anchor event for evidence validation", evidence_ids=[],
                ))
                db.flush()
            for evd in evidence:
                if db.query(Evidence).filter(Evidence.evidence_id == evd).first() is None:
                    db.add(Evidence(
                        evidence_id=evd, event_id=anchor, source_url=f"https://example.test/{evd}",
                        verification_status="verified", source_reliability=0.8, published_at=T0,
                    ))
        for fid in facilities:
            if db.query(A6CreditFacility).filter(A6CreditFacility.facility_id == fid).first() is None:
                db.add(A6CreditFacility(facility_id=fid, entity_id=entity, facility_type="TERM_LOAN", currency="USD"))
        for iid in impacts:
            if db.query(A6ImpactAssessment).filter(A6ImpactAssessment.impact_id == iid).first() is None:
                db.add(A6ImpactAssessment(
                    impact_id=iid, entity_id=entity, assessment_snapshot_id=f"impact-snap-{iid}",
                    overall_impact_level="HIGH", overall_confidence="MEDIUM", overall_time_horizon="SHORT_TERM",
                    summary="test impact",
                ))
        for sid in snapshots:
            if db.query(AssessmentSnapshot).filter(AssessmentSnapshot.snapshot_id == sid).first() is None:
                aid = f"assess-{sid}"
                assessment = db.query(CorporateAssessment).filter(CorporateAssessment.assessment_id == aid).first()
                if assessment is None:
                    assessment = CorporateAssessment(
                        assessment_id=aid, entity_id=entity, risk_level="MEDIUM", completeness_status="COMPLETE",
                    )
                    db.add(assessment)
                    db.flush()
                db.add(AssessmentSnapshot(
                    snapshot_id=sid, assessment_id=assessment.id, entity_id=entity, risk_level="MEDIUM",
                    model_version="corporate_risk_v1",
                ))
        for rid in rules:
            if db.query(A6AlertRule).filter(A6AlertRule.rule_id == rid).first() is None:
                db.add(A6AlertRule(rule_id=rid, name=rid, rule_type="IMPACT_LEVEL", description="test rule", enabled=True))
        db.commit()
    finally:
        db.close()


def _db_counts(case_id: str | None = None) -> dict:
    db = SessionLocal()
    try:
        return {
            "clusters": db.query(A6AlertCluster).count(),
            "memberships": db.query(A6AlertClusterMembership).count(),
            "escalations": db.query(A6AlertClusterEscalation).count(),
            "attempts": db.query(A6AlertClusterEscalationAttempt).count(),
            "completed_attempts": db.query(A6AlertClusterEscalationAttempt).filter(A6AlertClusterEscalationAttempt.outcome == "COMPLETED").count(),
            "failed_attempts": db.query(A6AlertClusterEscalationAttempt).filter(A6AlertClusterEscalationAttempt.outcome == "FAILED").count(),
            "cases": db.query(A6InvestigationCase).count(),
            "alerts": db.query(A6Alert).count(),
        }
    finally:
        db.close()


def _create_rule(client, **kw):
    body = {"name": "Test event rule", "group_by": ["event_id"], "time_window_hours": 1, "priority": 5, **kw}
    r = client.post("/api/agent6/cluster-rules", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _evaluate(client, entity_id=DEFAULT_ENTITY, body=None):
    r = client.post(f"/api/agent6/entities/{entity_id}/clusters/evaluate", json=body or {})
    assert r.status_code == 200, r.text
    return r.json()


# =====================================================================================================
# Rules & validation
# =====================================================================================================
def test_cluster_rules_defaults_validation_crud_and_dry_run(client):
    r = client.get("/api/agent6/cluster-rules")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 3 and {x["rule_id"] for x in data["items"]} == {
        "a6-crule-shared-event", "a6-crule-shared-evidence", "a6-crule-shared-facility",
    }
    assert "event_id" in data["group_by_fields"] and "entity_id" not in data["group_by_fields"]
    assert data["time_window_hours_range"] == {"min": 1, "max": 720}

    # Whitelist validation / strict schema (extra fields forbidden).
    bad_bodies = [
        {"name": "x", "group_by": ["entity_id"]},
        {"name": "x", "group_by": ["not_a_field"]},
        {"name": "x", "group_by": []},
        {"name": "x", "group_by": ["event_id"], "time_window_hours": 0},
        {"name": "x", "group_by": ["event_id"], "time_window_hours": 721},
        {"name": "x", "group_by": ["event_id"], "severity_filter": ["BOGUS"]},
        {"name": "x", "group_by": ["event_id"], "match_criteria": {"sql_injection": "1=1"}},
        {"name": "x", "group_by": ["event_id"], "match_criteria": {"severities": ["BOGUS"]}},
        {"name": "x", "group_by": ["event_id"], "unknown_field": True},
        {"name": "x", "group_by": ["event_id"], "rule_id": "BAD ID!"},
    ]
    for body in bad_bodies:
        resp = client.post("/api/agent6/cluster-rules", json=body)
        assert resp.status_code == 422, (body, resp.status_code, resp.text)

    # Create / update / duplicate / enable-disable.
    created = _create_rule(client, rule_id="a6-crule-test-fac", name="Facility critical", group_by=["facility_id"],
                           severity_filter=["CRITICAL", "HIGH"], time_window_hours=24, priority=7,
                           match_criteria={"priorities": ["P1", "P2"], "trigger_rule_ids": ["rule-a"]})
    assert created["rule_id"] == "a6-crule-test-fac" and created["group_by"] == ["facility_id"]
    assert created["time_window_hours"] == 24 and created["enabled"] is True
    dup = client.post("/api/agent6/cluster-rules", json={"rule_id": "a6-crule-test-fac", "name": "dup", "group_by": ["event_id"]})
    assert dup.status_code == 409
    patched = client.patch("/api/agent6/cluster-rules/a6-crule-test-fac", json={"enabled": False, "time_window_hours": 48, "name": "Facility critical v2"})
    assert patched.status_code == 200 and patched.json()["enabled"] is False and patched.json()["time_window_hours"] == 48
    assert client.patch("/api/agent6/cluster-rules/a6-crule-test-fac", json={"group_by": ["entity_id"]}).status_code == 422
    assert client.patch("/api/agent6/cluster-rules/a6-crule-test-fac", json={"extra": 1}).status_code == 422
    assert client.patch("/api/agent6/cluster-rules/nope", json={"enabled": True}).status_code == 404
    assert client.patch("/api/agent6/cluster-rules/a6-crule-test-fac", json={"enabled": True}).json()["enabled"] is True

    # Dry-run is read-only and applies filters.
    _seed(facilities=["fac-d1", "fac-d2"], rules=["rule-a", "rule-b"])
    _save(
        _alert("dr1", created_at=T0, linked_facility_ids=["fac-d1"], severity="CRITICAL", priority="P1",
               trigger_rules=[{"rule_id": "rule-a", "rule_type": "IMPACT_LEVEL"}]),
        _alert("dr2", created_at=T0 + 30 * timedelta(minutes=1), linked_facility_ids=["fac-d1"], severity="HIGH", priority="P2",
               trigger_rules=[{"rule_id": "rule-a", "rule_type": "IMPACT_LEVEL"}]),
        _alert("dr3", created_at=T0, linked_facility_ids=["fac-d1"], severity="LOW", priority="P4",
               trigger_rules=[{"rule_id": "rule-a", "rule_type": "IMPACT_LEVEL"}]),  # severity_filter excludes
        _alert("dr4", created_at=T0, linked_facility_ids=["fac-d2"], severity="CRITICAL", priority="P1",
               trigger_rules=[{"rule_id": "rule-b", "rule_type": "IMPACT_LEVEL"}]),  # trigger_rule_ids excludes
    )
    before = _db_counts()
    dr = client.post("/api/agent6/cluster-rules/a6-crule-test-fac/dry-run", json={"entity_id": DEFAULT_ENTITY, "limit": 50})
    assert dr.status_code == 200, dr.text
    body = dr.json()
    assert body["read_only"] is True and body["matched_alert_ids"] == ["dr1", "dr2"]
    assert body["would_create_clusters"] == 1 and len(body["groups"]) == 1
    assert body["groups"][0]["group_values"] == {"facility_id": ["fac-d1"]}
    assert any(s["alert_id"] == "dr3" and s["reason"] == "SEVERITY_FILTER" for s in body["skipped"])
    assert _db_counts() == before  # dry-run made no writes
    assert client.post("/api/agent6/cluster-rules/a6-crule-test-fac/dry-run", json={"entity_id": ""}).status_code == 422
    assert client.post("/api/agent6/cluster-rules/nope/dry-run", json={"entity_id": DEFAULT_ENTITY}).status_code == 404


# =====================================================================================================
# Deterministic grouping, time windows, default rules, duplicate reduction
# =====================================================================================================
def test_time_bucket_boundaries_utc_and_deterministic_identity():
    start, end = clustering.time_bucket(datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc), 1)
    assert start == datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 26, 11, 0, tzinfo=timezone.utc)
    assert clustering.time_bucket(datetime(2026, 12, 26, 10, 59, 59, 999999, tzinfo=timezone.utc), 1)[0] == start
    assert clustering.time_bucket(datetime(2026, 12, 26, 11, 0, 0, tzinfo=timezone.utc), 1)[0] == end
    # 24h buckets are aligned to UTC midnight; 6h aligned to 00/06/12/18 UTC.
    assert clustering.time_bucket(datetime(2026, 12, 26, 23, 59, tzinfo=timezone.utc), 24)[0] == datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)
    assert clustering.time_bucket(datetime(2026, 12, 26, 5, 59, tzinfo=timezone.utc), 6)[0] == datetime(2026, 12, 26, 0, 0, tzinfo=timezone.utc)
    assert clustering.time_bucket(datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc), 6)[0] == datetime(2026, 12, 26, 6, 0, tzinfo=timezone.utc)
    # 168h (7d) window is deterministic and epoch-aligned.
    s1, e1 = clustering.time_bucket(datetime(2026, 12, 26, 10, 0, tzinfo=timezone.utc), 168)
    s2, _ = clustering.time_bucket(datetime(2026, 12, 26, 23, 0, tzinfo=timezone.utc), 168)
    assert s1 == s2 and (e1 - s1) == timedelta(hours=168)
    # dedupe key is stable and depends on entity, rule, group values and bucket.
    k1 = clustering.dedupe_key_for("E", "r", ["event_id"], {"event_id": ["ev1"]}, s1)
    k2 = clustering.dedupe_key_for("E", "r", ["event_id"], {"event_id": ["ev1"]}, s1)
    k3 = clustering.dedupe_key_for("E2", "r", ["event_id"], {"event_id": ["ev1"]}, s1)
    k4 = clustering.dedupe_key_for("E", "r", ["event_id"], {"event_id": ["ev1"]}, e1)
    assert k1 == k2 and len(k1) == 64 and len({k1, k3, k4}) == 3


def test_default_rules_event_clustering_duplicate_reduction_and_explainability(client):
    _seed(events=["ev-c1", "ev-c2"])
    _save(
        _alert("a1", created_at=T0, linked_event_ids=["ev-c1"], severity="CRITICAL", priority="P1", status="NEW"),
        _alert("a2", created_at=T0 + 2 * H, linked_event_ids=["ev-c1"], severity="HIGH", priority="P2", status="ACKNOWLEDGED"),
        _alert("a3", created_at=T0, linked_event_ids=["ev-c2"], severity="MEDIUM", priority="P3"),
        _alert("a4", created_at=T0, linked_event_ids=[], severity="LOW", priority="P4"),  # no grouping value -> skipped
    )
    res = _evaluate(client)
    assert res["clusters_created"] == 2 and res["memberships_added"] == 3
    ev_rule = next(r for r in res["rules_evaluated"] if r["rule_id"] == "a6-crule-shared-event")
    assert ev_rule["matched_alerts"] == 3 and ev_rule["clusters_created"] == 2
    assert any(s["alert_id"] == "a4" and s["reason"] == "MISSING_GROUP_VALUE:event_id" for s in ev_rule["skipped"])
    cluster_id = next(a["cluster_id"] for a in ev_rule["actions"] if a["matched_fields"] == {"event_id": ["ev-c1"]})

    # Re-evaluation is idempotent: no duplicate clusters/memberships.
    before = _db_counts()
    res2 = _evaluate(client)
    assert res2["clusters_created"] == 0 and res2["memberships_added"] == 0
    assert _db_counts() == before
    assert any(s["reason"] == "ALREADY_CLUSTERED" for s in res2["skipped"])

    # Original alerts remain present, independent and unchanged by clustering.
    assert _db_counts()["alerts"] == 4
    detail_a1 = client.get("/api/agent6/alerts/a1")
    assert detail_a1.status_code == 200
    assert detail_a1.json()["status"] == "NEW" and detail_a1.json()["linked_event_ids"] == ["ev-c1"]

    detail = client.get(f"/api/agent6/clusters/{cluster_id}")
    assert detail.status_code == 200, detail.text
    d = detail.json()
    assert d["status"] == "ACTIVE" and d["member_count"] == 2
    assert d["rule"]["rule_id"] == "a6-crule-shared-event"
    assert d["group_by"] == ["event_id"] and d["matching_values"] == {"event_id": ["ev-c1"]}
    assert d["severity_distribution"]["CRITICAL"] == 1 and d["severity_distribution"]["HIGH"] == 1
    assert d["priority_summary"]["highest_priority"] == "P1"
    assert d["time_window"]["hours"] == 168 and d["time_window"]["timezone"] == "UTC"
    assert len(d["members"]) == 2
    m = next(x for x in d["members"] if x["alert_id"] == "a1")
    assert m["reason"]["matched_fields"] == {"event_id": ["ev-c1"]}
    assert m["reason"]["rule_id"] == "a6-crule-shared-event"
    assert m["matched_fields"] == {"event_id": ["ev-c1"]}
    assert d["explainability"]["causal_inference"] is False and d["explainability"]["llm_used"] is False
    assert d["explainability"]["matching_values"] == {"event_id": ["ev-c1"]}
    assert len(d["explainability"]["memberships"]) == 2
    # Graph nodes/edges reflect persisted membership only.
    g = d["graph"]
    assert g["node_count"] == 2 and g["edge_count"] == 1
    assert g["edges"][0]["signal"] == "CLUSTER_MEMBERSHIP"
    assert {n["alert_id"] for n in g["nodes"]} == {"a1", "a2"}
    assert [e["event_type"] for e in d["timeline"]][:1] == ["CLUSTER_CREATED"]
    assert sum(1 for e in d["timeline"] if e["event_type"] == "ALERT_JOINED") == 2
    assert d["case_association"]["escalated"] is False

    # Dedicated subresource endpoints agree with detail.
    mem = client.get(f"/api/agent6/clusters/{cluster_id}/members").json()
    assert mem["total"] == 2 and {x["alert_id"] for x in mem["items"]} == {"a1", "a2"}
    gr = client.get(f"/api/agent6/clusters/{cluster_id}/graph").json()
    assert gr["graph"]["node_count"] == 2 and gr["graph"]["edge_count"] == 1
    ex = client.get(f"/api/agent6/clusters/{cluster_id}/explainability").json()
    assert ex["shared_fields"]["event_id"]["values"] == ["ev-c1"]
    assert client.get("/api/agent6/clusters/a6cluster-nope").status_code == 404
    assert client.get("/api/agent6/clusters/a6cluster-nope/members").status_code == 404
    assert client.get("/api/agent6/clusters/a6cluster-nope/graph").status_code == 404
    assert client.get("/api/agent6/clusters/a6cluster-nope/explainability").status_code == 404


def test_time_window_boundaries_and_late_alerts(client):
    _seed(events=["ev-w"])
    _create_rule(client, rule_id="a6-crule-w1", name="1h event rule", group_by=["event_id"], time_window_hours=1)
    _save(
        _alert("w1", created_at=datetime(2026, 12, 26, 10, 0, 0, tzinfo=timezone.utc), linked_event_ids=["ev-w"]),
        _alert("w2", created_at=datetime(2026, 12, 26, 10, 59, 59, tzinfo=timezone.utc), linked_event_ids=["ev-w"]),
        _alert("w3", created_at=datetime(2026, 12, 26, 11, 0, 0, tzinfo=timezone.utc), linked_event_ids=["ev-w"]),
    )
    res = _evaluate(client, body={"rule_ids": ["a6-crule-w1"]})
    assert res["clusters_created"] == 2 and res["memberships_added"] == 3
    clusters = client.get("/api/agent6/clusters", params={"entity_id": DEFAULT_ENTITY, "rule_id": "a6-crule-w1"}).json()["items"]
    assert len(clusters) == 2
    by_start = {c["time_bucket_start"]: c for c in clusters}
    c10 = next(c for c in clusters if c["time_bucket_start"].startswith("2026-12-26T10:00:00"))
    c11 = next(c for c in clusters if c["time_bucket_start"].startswith("2026-12-26T11:00:00"))
    assert c10["member_count"] == 2 and c10["status"] == "ACTIVE"
    assert c11["member_count"] == 1 and c11["status"] == "OPEN"
    assert c10["time_bucket_end"].startswith("2026-12-26T11:00:00")
    # Member alert created slightly later in the same bucket joins the existing active cluster (late alert).
    _save(_alert("w4", created_at=datetime(2026, 12, 26, 10, 30, 0, tzinfo=timezone.utc), linked_event_ids=["ev-w"]))
    res2 = _evaluate(client, body={"rule_ids": ["a6-crule-w1"]})
    assert res2["clusters_created"] == 0 and res2["memberships_added"] == 1
    c10_detail = client.get(f"/api/agent6/clusters/{c10['cluster_id']}").json()
    assert c10_detail["member_count"] == 3 and "w4" in [m["alert_id"] for m in c10_detail["members"]]


def test_cross_enterprise_isolation_and_missing_reference_validation(client):
    _seed(events=["ev-x", "ev-only-e1"], entity="E-ISO1")
    _save(
        _alert("i1", entity_id="E-ISO1", linked_event_ids=["ev-x"]),
        _alert("i2", entity_id="E-ISO2", linked_event_ids=["ev-x"]),  # same string, different enterprise
        _alert("i3", entity_id="E-ISO1", linked_event_ids=["ev-ghost"]),  # no existing event row
        _alert("i4", entity_id="E-ISO1", linked_event_ids=["ev-ghost"]),
        _alert("i5", entity_id="E-ISO1", linked_event_ids=["ev-x"], trigger_rules=[{"rule_id": "rule-ghost", "rule_type": "IMPACT_LEVEL"}]),
    )
    _create_rule(client, rule_id="a6-crule-iso", name="ISO event", group_by=["event_id"], time_window_hours=24)
    res = _evaluate(client, entity_id="E-ISO1", body={"rule_ids": ["a6-crule-iso"]})
    assert res["clusters_created"] == 1 and res["memberships_added"] == 2
    cid = res["created_cluster_ids"][0]
    detail = client.get(f"/api/agent6/clusters/{cid}").json()
    assert {m["alert_id"] for m in detail["members"]} == {"i1", "i5"}
    assert all(m["entity_id"] == "E-ISO1" for m in detail["members"])
    # E-ISO2 alert referencing the same event string is not clustered and not exposed in E-ISO1 cluster data.
    res2 = _evaluate(client, entity_id="E-ISO2", body={"rule_ids": ["a6-crule-iso"]})
    assert res2["clusters_created"] == 0 and res2["memberships_added"] == 0
    assert any(s["alert_id"] == "i2" and s["reason"] == "MISSING_GROUP_VALUE:event_id" for s in res2["skipped"])
    # Ghost event references never create a relationship/cluster.
    skipped_i3 = [s for s in res["skipped"] if s["alert_id"] == "i3"]
    assert skipped_i3 and skipped_i3[0]["reason"] == "MISSING_GROUP_VALUE:event_id"
    # List/isolation: entity filter only shows its own clusters; no E-ISO2 cluster exists.
    assert client.get("/api/agent6/clusters", params={"entity_id": "E-ISO2"}).json()["total"] == 0
    assert client.get("/api/agent6/clusters", params={"entity_id": "E-ISO1"}).json()["total"] == 1


def test_multiple_rules_do_not_cross_merge_and_membership_uniqueness(client):
    _seed(events=["ev-m"])
    _create_rule(client, rule_id="a6-crule-m1", name="Rule M1", group_by=["event_id"], time_window_hours=24, priority=1)
    _create_rule(client, rule_id="a6-crule-m2", name="Rule M2", group_by=["event_id", "severity"], time_window_hours=24, priority=2,
                 severity_filter=["HIGH"])
    _save(
        _alert("m1", linked_event_ids=["ev-m"], severity="HIGH", priority="P1"),
        _alert("m2", linked_event_ids=["ev-m"], severity="HIGH", priority="P2"),
    )
    res = _evaluate(client, body={"rule_ids": ["a6-crule-m1", "a6-crule-m2"]})
    assert res["clusters_created"] == 2 and res["memberships_added"] == 4
    clusters = client.get("/api/agent6/clusters", params={"entity_id": DEFAULT_ENTITY}).json()["items"]
    assert len(clusters) == 2 and {c["rule_id"] for c in clusters} == {"a6-crule-m1", "a6-crule-m2"}
    assert all(c["member_count"] == 2 for c in clusters)
    # Each alert is in at most one cluster per rule; re-evaluation adds nothing.
    before = _db_counts()
    res2 = _evaluate(client, body={"rule_ids": ["a6-crule-m1", "a6-crule-m2"]})
    assert res2["clusters_created"] == 0 and res2["memberships_added"] == 0 and _db_counts() == before
    db = SessionLocal()
    try:
        for aid in ("m1", "m2"):
            rows = db.query(A6AlertClusterMembership).filter(A6AlertClusterMembership.alert_id == aid).all()
            assert len(rows) == 2 and len({r.rule_id for r in rows}) == 2
    finally:
        db.close()


# =====================================================================================================
# Lifecycle & list
# =====================================================================================================
def test_cluster_lifecycle_close_and_post_close_followon(client):
    _seed(events=["ev-l"])
    _create_rule(client, rule_id="a6-crule-l", name="Lifecycle rule", group_by=["event_id"], time_window_hours=24)
    _save(_alert("l1", created_at=T0, linked_event_ids=["ev-l"]), _alert("l2", created_at=T0 + H, linked_event_ids=["ev-l"]))
    res = _evaluate(client, body={"rule_ids": ["a6-crule-l"]})
    cid = res["created_cluster_ids"][0]
    assert client.get(f"/api/agent6/clusters/{cid}").json()["status"] == "ACTIVE"
    closed = client.post(f"/api/agent6/clusters/{cid}/close", json={"reason": "Duplicate noise resolved", "actor": "analyst@bank"})
    assert closed.status_code == 200, closed.text
    cjson = closed.json()
    assert cjson["status"] == "CLOSED" and cjson["cluster"]["closed_by"] == "analyst@bank" and cjson["cluster"]["closed_at"] is not None
    assert any(e["event_type"] == "CLUSTER_CLOSED" for e in cjson["timeline"])
    assert client.post(f"/api/agent6/clusters/{cid}/close", json={}).status_code == 409
    # A later alert in the same bucket does not mutate the closed cluster; a follow-on cluster is created.
    _save(_alert("l3", created_at=T0 + 2 * H, linked_event_ids=["ev-l"]))
    res2 = _evaluate(client, body={"rule_ids": ["a6-crule-l"]})
    assert res2["clusters_created"] == 1
    follow_id = res2["created_cluster_ids"][0]
    assert follow_id != cid
    follow = client.get(f"/api/agent6/clusters/{follow_id}").json()
    assert follow["status"] == "OPEN" and follow["previous_cluster_id"] == cid and follow["member_count"] == 1
    old = client.get(f"/api/agent6/clusters/{cid}").json()
    assert old["status"] == "CLOSED" and [m["alert_id"] for m in old["members"]] == ["l1", "l2"]


def test_cluster_list_filters_sort_pagination_and_rule_snapshot(client):
    _seed(events=["ev-s1", "ev-s2", "ev-s3"])
    _create_rule(client, rule_id="a6-crule-s", name="List rule", group_by=["event_id"], time_window_hours=24)
    _save(
        _alert("s1", created_at=T0, linked_event_ids=["ev-s1"], severity="CRITICAL", priority="P1"),
        _alert("s2", created_at=T0 + H, linked_event_ids=["ev-s1"], severity="LOW", priority="P4"),
        _alert("s3", created_at=T0 + D, linked_event_ids=["ev-s2"], severity="HIGH", priority="P2"),
        _alert("s4", created_at=T0 + D, linked_event_ids=["ev-s2"], severity="MEDIUM", priority="P3"),
        _alert("s5", created_at=T0 + 2 * D, linked_event_ids=["ev-s2"], severity="HIGH", priority="P2"),
        _alert("s6", created_at=T0 + 2 * D, linked_event_ids=["ev-s3"], severity="MEDIUM", priority="P3"),
    )
    _evaluate(client, body={"rule_ids": ["a6-crule-s"]})
    # Update rule after clustering -> existing cluster keeps its rule snapshot; new clusters use new snapshot.
    client.patch("/api/agent6/cluster-rules/a6-crule-s", json={"name": "List rule updated", "time_window_hours": 48})
    clusters = client.get("/api/agent6/clusters", params={"entity_id": DEFAULT_ENTITY, "rule_id": "a6-crule-s"}).json()
    assert clusters["total"] == 4
    assert clusters["status_counts"]["ACTIVE"] == 2 and clusters["status_counts"]["OPEN"] == 2
    c_ev1 = next(c for c in clusters["items"] if c["group_values"] == {"event_id": ["ev-s1"]})
    c_ev2 = next(c for c in clusters["items"] if c["group_values"] == {"event_id": ["ev-s2"]} and c["member_count"] == 2)
    c_ev2_next = next(c for c in clusters["items"] if c["group_values"] == {"event_id": ["ev-s2"]} and c["member_count"] == 1)
    c_ev3 = next(c for c in clusters["items"] if c["group_values"] == {"event_id": ["ev-s3"]})
    assert c_ev3["status"] == "OPEN" and c_ev3["member_count"] == 1
    assert c_ev2["status"] == "ACTIVE" and c_ev2_next["status"] == "OPEN"
    detail_old = client.get(f"/api/agent6/clusters/{c_ev1['cluster_id']}").json()
    assert detail_old["rule"]["rule_name"] == "List rule" and detail_old["rule"]["rule_snapshot"]["time_window_hours"] == 24
    assert detail_old["time_window"]["hours"] == 24

    assert client.get("/api/agent6/clusters", params={"status": "OPEN"}).json()["total"] == 2
    assert client.get("/api/agent6/clusters", params={"status": "BOGUS"}).status_code == 422
    assert client.get("/api/agent6/clusters", params={"severity": "CRITICAL"}).json()["total"] == 1
    assert client.get("/api/agent6/clusters", params={"severity": "BOGUS"}).status_code == 422
    assert client.get("/api/agent6/clusters", params={"q": "ev-s2"}).json()["total"] == 2
    assert client.get("/api/agent6/clusters", params={"q": "s6"}).json()["total"] == 1
    day = date(2026, 12, 20).isoformat()
    day2 = (date(2026, 12, 20) + D).isoformat()
    day3 = (date(2026, 12, 20) + 2 * D).isoformat()
    assert client.get("/api/agent6/clusters", params={"from_date": day, "to_date": day}).json()["total"] == 1
    assert client.get("/api/agent6/clusters", params={"from_date": day2, "to_date": day2}).json()["total"] == 1
    assert client.get("/api/agent6/clusters", params={"from_date": day3, "to_date": day3}).json()["total"] == 2
    assert client.get("/api/agent6/clusters", params={"from_date": day2, "to_date": day}).status_code == 422
    assert client.get("/api/agent6/clusters", params={"from_date": "bad-date"}).status_code == 422
    # Sorting & pagination.
    first_asc = client.get("/api/agent6/clusters", params={"sort": "first_asc"}).json()["items"]
    assert first_asc[0]["group_values"] == {"event_id": ["ev-s1"]}
    mc = client.get("/api/agent6/clusters", params={"sort": "member_count_desc"}).json()["items"]
    assert mc[0]["group_values"] == {"event_id": ["ev-s2"]} and mc[0]["member_count"] == 2
    sev = client.get("/api/agent6/clusters", params={"sort": "severity_desc"}).json()["items"]
    assert sev[0]["group_values"] == {"event_id": ["ev-s1"]}
    assert client.get("/api/agent6/clusters", params={"sort": "bogus"}).status_code == 422
    page1 = client.get("/api/agent6/clusters", params={"limit": 2, "offset": 0, "sort": "first_asc"}).json()
    page2 = client.get("/api/agent6/clusters", params={"limit": 2, "offset": 2, "sort": "first_asc"}).json()
    assert page1["total"] == 4 and len(page1["items"]) == 2 and page1["has_more"] is True
    assert len(page2["items"]) == 2 and page2["has_more"] is False
    assert page1["items"][0]["cluster_id"] != page2["items"][0]["cluster_id"]
    assert client.get("/api/agent6/clusters", params={"limit": 0}).status_code == 422
    assert client.get("/api/agent6/clusters", params={"limit": 201}).status_code == 422
    assert client.get("/api/agent6/clusters", params={"offset": -1}).status_code == 422
    # New cluster after rule update uses new snapshot; old cluster still also appears under rule filter (rule_id same).
    _save(_alert("s7", created_at=T0 + 5 * D, linked_event_ids=["ev-s3"]))
    res_new = _evaluate(client, body={"rule_ids": ["a6-crule-s"]})
    assert res_new["clusters_created"] == 1
    new_id = res_new["created_cluster_ids"][0]
    new_detail = client.get(f"/api/agent6/clusters/{new_id}").json()
    assert new_detail["rule"]["rule_snapshot"]["time_window_hours"] == 48


# =====================================================================================================
# Backfill
# =====================================================================================================
def test_backfill_idempotent_and_disabled_rule(client):
    _seed(events=["ev-b"])
    _create_rule(client, rule_id="a6-crule-b", name="Backfill rule", group_by=["event_id"], time_window_hours=1)
    _save(
        _alert("b1", created_at=T0, linked_event_ids=["ev-b"]),
        _alert("b2", created_at=T0 + 10 * timedelta(minutes=1), linked_event_ids=["ev-b"]),
        _alert("b3", created_at=T0 + H, linked_event_ids=["ev-b"]),
    )
    before = _db_counts()
    first = client.post("/api/agent6/cluster-rules/a6-crule-b/backfill", json={"entity_id": DEFAULT_ENTITY, "actor": "ops@bank"})
    assert first.status_code == 200, first.text
    b = first.json()
    assert b["clusters_created"] == 2 and b["attached"] == 3 and b["memberships_added"] == 3
    assert b["skipped_already_in_cluster"] == 0
    assert _db_counts()["clusters"] == before["clusters"] + 2
    second = client.post("/api/agent6/cluster-rules/a6-crule-b/backfill", json={"entity_id": DEFAULT_ENTITY}).json()
    assert second["clusters_created"] == 0 and second["attached"] == 0 and second["skipped_already_in_cluster"] == 3
    # Disabled rules are not backfilled.
    client.patch("/api/agent6/cluster-rules/a6-crule-b", json={"enabled": False})
    resp = client.post("/api/agent6/cluster-rules/a6-crule-b/backfill", json={"entity_id": DEFAULT_ENTITY})
    assert resp.status_code == 422
    assert client.post("/api/agent6/cluster-rules/nope/backfill", json={"entity_id": DEFAULT_ENTITY}).status_code == 404
    assert client.post("/api/agent6/cluster-rules/a6-crule-b/backfill", json={}).status_code == 422


# =====================================================================================================
# Escalation
# =====================================================================================================
def _setup_cluster(client, entity_id: str = DEFAULT_ENTITY, event_id: str = "ev-e", rule_id: str = "a6-crule-e",
                   alert_ids=("e1", "e2", "e3"), severities=("CRITICAL", "HIGH", "MEDIUM")):
    _seed(events=[event_id], entity=entity_id)
    _create_rule(client, rule_id=rule_id, name="Escalation rule", group_by=["event_id"], time_window_hours=24)
    rows = []
    for i, aid in enumerate(alert_ids):
        rows.append(_alert(aid, entity_id=entity_id, created_at=T0 + i * timedelta(minutes=10),
                           linked_event_ids=[event_id], severity=severities[i % len(severities)],
                           priority=["P1", "P2", "P3"][i % 3], status="NEW"))
    _save(*rows)
    res = _evaluate(client, entity_id=entity_id, body={"rule_ids": [rule_id]})
    assert res["clusters_created"] == 1 and res["memberships_added"] == len(alert_ids)
    return res["created_cluster_ids"][0]


def test_cluster_escalation_success_reuses_case_lifecycle_and_audit(client):
    cid = _setup_cluster(client)
    payload = {
        "reason": "Three related alerts indicate a material exposure requiring investigation.",
        "alert_ids": ["e2", "e1"],  # unsorted selection -> deterministic membership order [e1, e2]
        "idempotency_key": "esc-success-0001",
        "title": "Investigation: cluster escalation test",
        "assigned_to": "officer@bank",
        "actor": "head.credit",
        "sla_days": 5,
    }
    r = client.post(f"/api/agent6/clusters/{cid}/escalate", json=payload)
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["escalated"] is True and b["idempotent_replay"] is False and b["already_escalated"] is True
    assert b["cluster_status"] == "ESCALATED" and b["escalation_status"] == "ESCALATED"
    assert b["selected_alert_ids"] == ["e1", "e2"] and b["selected_alert_count"] == 2
    case = b["case"]
    case_id = b["case_id"]
    assert case["case_id"] == case_id and case["alert_id"] == "e1"  # earliest selected member is primary
    assert case["status"] == "OPEN" and case["entity_id"] == DEFAULT_ENTITY
    assert case["assigned_to"] == "officer@bank" and case["created_by"] == "head.credit"
    assert case["sla_days"] == 5 and len(case["checklist"]) == 5
    assert any("Escalated from alert cluster" in (n.get("text") or "") and "material exposure" in (n.get("text") or "") for n in case["notes"])
    # Association + audit
    assert b["escalation"]["case_id"] == case_id and b["escalation"]["selected_alert_ids"] == ["e1", "e2"]
    assert b["audit_attempt"]["outcome"] == "COMPLETED" and b["audit_attempt"]["case_id"] == case_id
    assert b["audit_attempt"]["actor"] == "head.credit" and b["audit_attempt"]["idempotency_key"] == "esc-success-0001"
    assert len(b["cluster_member_snapshot"]) == 3 and b["source_evidence_refs"]["event_ids"] == ["ev-e"]
    assert b["source_evidence_refs"]["alert_ids"] == ["e1", "e2"]

    # Existing case lifecycle works normally on the cluster-created case.
    detail = client.get(f"/api/agent6/clusters/{cid}").json()
    assert detail["status"] == "ESCALATED" and detail["case_association"]["escalated"] is True
    assert detail["case_association"]["case_id"] == case_id and detail["case_association"]["case_status"] == "OPEN"
    assert [m["alert_id"] for m in detail["members"]] == ["e1", "e2", "e3"]  # membership preserved
    assert client.patch(f"/api/agent6/cases/{case_id}", json={"status": "IN_PROGRESS", "actor": "officer@bank"}).status_code == 200
    assert client.post(f"/api/agent6/cases/{case_id}/checklist/chk-1", json={"done": True, "actor": "officer@bank"}).status_code == 200
    assert client.post(f"/api/agent6/cases/{case_id}/notes", json={"text": "Investigation started", "author": "officer@bank"}).status_code == 200
    out = client.post(f"/api/agent6/cases/{case_id}/outcome", json={"outcome": "CONFIRMED_IMPACT", "outcome_notes": "Impact confirmed", "completed_by": "credit.committee"})
    assert out.status_code == 200 and out.json()["status"] == "COMPLETED"
    detail2 = client.get(f"/api/agent6/clusters/{cid}").json()
    assert detail2["status"] == "ESCALATED" and detail2["case_association"]["case_status"] == "COMPLETED"
    # Escalated cluster can only be closed once linked case is COMPLETED/CANCELLED.
    closed = client.post(f"/api/agent6/clusters/{cid}/close", json={"reason": "Case completed", "actor": "head.credit"})
    assert closed.status_code == 200 and closed.json()["status"] == "CLOSED"

    # Alert lifecycle: primary alert moved to INVESTIGATION_IN_PROGRESS by existing case creation; other selected/remaining untouched.
    assert client.get("/api/agent6/alerts/e1").json()["status"] == "INVESTIGATION_IN_PROGRESS"
    assert client.get("/api/agent6/alerts/e2").json()["status"] == "NEW"
    assert client.get("/api/agent6/alerts/e3").json()["status"] == "NEW"

    # Escalation status / history / case / case-clusters endpoints
    st = client.get(f"/api/agent6/clusters/{cid}/escalation").json()
    assert st["escalation_status"] == "ESCALATED" and st["escalated"] is True and st["case"]["case_id"] == case_id
    hist = client.get(f"/api/agent6/clusters/{cid}/escalations").json()
    assert hist["total"] == 1 and hist["items"][0]["outcome"] == "COMPLETED"
    cc = client.get(f"/api/agent6/clusters/{cid}/case").json()
    assert cc["case"]["case_id"] == case_id
    by_case = client.get(f"/api/agent6/cases/{case_id}/clusters").json()
    assert by_case["total"] == 1
    item = by_case["items"][0]
    assert item["cluster_id"] == cid and item["selected_alert_ids"] == ["e1", "e2"]
    assert len(item["cluster_member_snapshot"]) == 3 and len(item["current_members"]) == 3
    assert {m["alert_id"] for m in item["selected_members"]} == {"e1", "e2"}
    assert item["attempt_history"][0]["outcome"] == "COMPLETED"
    assert client.get("/api/agent6/cases/a6case-nope/clusters").status_code == 404


def test_escalation_idempotency_duplicate_and_conflict(client):
    cid = _setup_cluster(client, alert_ids=("id1", "id2"), rule_id="a6-crule-idem", event_id="ev-idem")
    base = {"reason": "Duplicate submission test", "idempotency_key": "esc-idem-0001"}
    r1 = client.post(f"/api/agent6/clusters/{cid}/escalate", json=base)
    assert r1.status_code == 200, r1.text
    case_id = r1.json()["case_id"]
    counts = _db_counts()
    # Same idempotency key repeated (even with different selection/reason) returns existing success without new rows.
    r2 = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Retry after timeout", "idempotency_key": "esc-idem-0001", "alert_ids": ["id2"]})
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["idempotent_replay"] is True and b2["case_id"] == case_id
    assert b2["selected_alert_ids"] == ["id1", "id2"]  # original selection preserved
    assert _db_counts() == counts
    assert counts["cases"] == 1 and counts["escalations"] == 1 and counts["completed_attempts"] == 1
    # Different key or no key -> 409 conflict with existing case reference, no new rows.
    r3 = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Another escalation", "idempotency_key": "esc-idem-0002"})
    assert r3.status_code == 409 and case_id in r3.json()["detail"]
    r4 = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "No key"})
    assert r4.status_code == 409 and case_id in r4.json()["detail"]
    assert _db_counts() == counts


def test_escalation_validation_and_active_case_conflict(client):
    cid = _setup_cluster(client, alert_ids=("v1", "v2", "v3"), rule_id="a6-crule-val", event_id="ev-val")
    assert client.post("/api/agent6/clusters/nope/escalate", json={"reason": "x"}).status_code == 404
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "   "}).status_code == 422
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "x", "idempotency_key": "short"}).status_code == 422
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "x", "idempotency_key": "bad key with spaces"}).status_code == 422
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "x", "alert_ids": []}).status_code == 422
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "x", "alert_ids": ["v1", "not-a-member"]}).status_code == 422
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "x", "unknown": 1}).status_code == 422
    # Cross-enterprise alert ID is rejected without exposing data.
    _seed(events=["ev-other"], entity="E-OTHERCL")
    _save(_alert("other1", entity_id="E-OTHERCL", linked_event_ids=["ev-other"]))
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "x", "alert_ids": ["other1"]}).status_code == 422
    assert client.get(f"/api/agent6/clusters/{cid}/case").status_code == 404
    st = client.get(f"/api/agent6/clusters/{cid}/escalation").json()
    assert st["escalation_status"] == "NOT_ESCALATED" and st["attempt_count"] == 0

    # Existing single-alert case for one cluster member blocks selecting that alert (one active case per alert).
    single = client.post("/api/agent6/alerts/v1/cases", json={"title": "Single-alert case"})
    assert single.status_code == 201, single.text
    single_case_id = single.json()["case_id"]
    r = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Should conflict", "idempotency_key": "esc-conflict-0001", "alert_ids": ["v1", "v2"]})
    assert r.status_code == 409 and single_case_id in r.json()["detail"]
    counts = _db_counts()
    assert counts["cases"] == 1 and counts["escalations"] == 0
    # Selecting only the alert without an active case succeeds.
    ok = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Escalate v2 only", "idempotency_key": "esc-conflict-0002", "alert_ids": ["v2"]})
    assert ok.status_code == 200 and ok.json()["case"]["alert_id"] == "v2" and ok.json()["selected_alert_ids"] == ["v2"]


def test_escalation_partial_failure_rollback_audit_and_retry(client, monkeypatch):
    cid = _setup_cluster(client, alert_ids=("f1", "f2"), rule_id="a6-crule-fail", event_id="ev-fail")
    orig_create_case = cases_mod.create_case

    def fail_after_flush(db, alert_id, payload, actor=None, *, commit=True):
        orig_create_case(db, alert_id, payload, actor, commit=False)
        raise RuntimeError("simulated failure after case flush")

    monkeypatch.setattr(ce_mod.cases_mod, "create_case", fail_after_flush)
    r = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Failure test", "idempotency_key": "esc-fail-0001", "actor": "ops@bank"})
    assert r.status_code == 409, r.text
    # Structural changes were rolled back; only a FAILED audit attempt was persisted.
    counts = _db_counts()
    assert counts["cases"] == 0 and counts["escalations"] == 0 and counts["failed_attempts"] == 1
    assert client.get(f"/api/agent6/clusters/{cid}").json()["status"] == "ACTIVE"
    assert client.get("/api/agent6/alerts/f1").json()["status"] == "NEW"
    assert client.get("/api/agent6/alerts/f2").json()["status"] == "NEW"
    st = client.get(f"/api/agent6/clusters/{cid}/escalation").json()
    assert st["escalation_status"] == "FAILED" and st["escalated"] is False
    # Wave 1B (INT-02): failure audit stores a safe classification message instead of the raw exception text.
    assert st["last_failure"]["failure_code"] == "ESCALATION_FAILED"
    assert st["last_failure"]["failure_reason"] and "retry" in st["last_failure"]["failure_reason"].lower()
    assert "simulated failure after case flush" not in (st["last_failure"]["failure_reason"] or "")
    hist = client.get(f"/api/agent6/clusters/{cid}/escalations").json()
    assert hist["total"] == 1 and hist["items"][0]["outcome"] == "FAILED" and hist["items"][0]["case_id"] is None

    # Restore and retry with the same idempotency key -> succeeds safely; failure audit is preserved.
    monkeypatch.setattr(ce_mod.cases_mod, "create_case", orig_create_case)
    retry = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Failure test retry", "idempotency_key": "esc-fail-0001", "actor": "ops@bank"})
    assert retry.status_code == 200, retry.text
    b = retry.json()
    assert b["idempotent_replay"] is False and b["escalated"] is True
    counts2 = _db_counts()
    assert counts2["cases"] == 1 and counts2["escalations"] == 1 and counts2["completed_attempts"] == 1 and counts2["failed_attempts"] == 1
    hist2 = client.get(f"/api/agent6/clusters/{cid}/escalations").json()
    assert [i["outcome"] for i in hist2["items"]] == ["FAILED", "COMPLETED"]
    # Replay after success returns existing case, no new attempts.
    replay = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Duplicate after retry", "idempotency_key": "esc-fail-0001"})
    assert replay.status_code == 200 and replay.json()["idempotent_replay"] is True
    assert _db_counts()["attempts"] == 2


def test_escalation_concurrent_requests_create_single_case(client):
    cid = _setup_cluster(client, alert_ids=("cc1", "cc2"), rule_id="a6-crule-conc", event_id="ev-conc")
    results: list[tuple[int, dict]] = []
    lock = threading.Lock()
    barrier = threading.Barrier(2)

    def call():
        barrier.wait()
        resp = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Concurrent escalation", "idempotency_key": "esc-conc-0001"})
        with lock:
            try:
                body = resp.json()
            except Exception:
                body = {}
            results.append((resp.status_code, body))

    threads = [threading.Thread(target=call) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert len(results) == 2
    assert all(code in (200, 409, 503) for code, _ in results), results
    # Exactly one case and one association must exist regardless of concurrency outcome.
    counts = _db_counts()
    assert counts["cases"] == 1 and counts["escalations"] == 1 and counts["completed_attempts"] == 1
    # A retry with the same key must converge to the successful existing escalation (200 replay).
    retry = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Concurrent escalation retry", "idempotency_key": "esc-conc-0001"})
    assert retry.status_code == 200, retry.text
    b = retry.json()
    assert b["case_id"] and b["escalated"] is True
    assert _db_counts()["cases"] == 1 and _db_counts()["escalations"] == 1
    assert client.get(f"/api/agent6/clusters/{cid}").json()["status"] == "ESCALATED"


def test_escalation_escalated_cluster_followon_alert_and_close_rules(client):
    cid = _setup_cluster(client, alert_ids=("es1", "es2"), rule_id="a6-crule-es", event_id="ev-es")
    r = client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Escalate", "idempotency_key": "esc-followon-0001"})
    assert r.status_code == 200
    case_id = r.json()["case_id"]
    # Escalated cluster cannot be closed while linked case is active.
    resp = client.post(f"/api/agent6/clusters/{cid}/close", json={"reason": "Try close"})
    assert resp.status_code == 409 and case_id in resp.json()["detail"]
    # New alert in same bucket/rule does not mutate the escalated cluster; a follow-on cluster is created.
    _save(_alert("es3", created_at=T0 + 30 * timedelta(minutes=1), linked_event_ids=["ev-es"]))
    res = _evaluate(client, body={"rule_ids": ["a6-crule-es"]})
    assert res["clusters_created"] == 1 and res["memberships_added"] == 1
    follow_id = res["created_cluster_ids"][0]
    follow = client.get(f"/api/agent6/clusters/{follow_id}").json()
    assert follow["status"] == "OPEN" and follow["previous_cluster_id"] == cid
    escalated = client.get(f"/api/agent6/clusters/{cid}").json()
    assert escalated["status"] == "ESCALATED" and [m["alert_id"] for m in escalated["members"]] == ["es1", "es2"]
    # Cancel the escalated cluster's case -> then cluster can be closed.
    cancel = client.patch(f"/api/agent6/cases/{case_id}", json={"status": "CANCELLED", "actor": "head.credit"})
    assert cancel.status_code == 200 and cancel.json()["status"] == "CANCELLED"
    closed = client.post(f"/api/agent6/clusters/{cid}/close", json={"reason": "Case cancelled", "actor": "head.credit"})
    assert closed.status_code == 200 and closed.json()["status"] == "CLOSED"
    # Closed cluster cannot be escalated.
    assert client.post(f"/api/agent6/clusters/{cid}/escalate", json={"reason": "Late", "idempotency_key": "esc-followon-0002"}).status_code == 409


def test_empty_cluster_escalation_conflict_and_case_compat(client):
    # Directly create a cluster with no memberships (defensive edge case).
    db = SessionLocal()
    try:
        db.add(A6AlertCluster(
            cluster_id="a6cluster-empty", entity_id=DEFAULT_ENTITY, title="Empty", status="OPEN",
            rule_id="a6-crule-shared-event", rule_name="x", rule_snapshot={}, dedupe_key="k-empty",
            group_key="", group_by=["event_id"], group_values={}, time_window_hours=24,
            time_bucket_start=T0, time_bucket_end=T0 + H,
        ))
        db.commit()
    finally:
        db.close()
    assert client.post("/api/agent6/clusters/a6cluster-empty/escalate", json={"reason": "x"}).status_code == 409
    assert client.get("/api/agent6/clusters/a6cluster-empty/members").json()["total"] == 0
    ex = client.get("/api/agent6/clusters/a6cluster-empty/explainability").json()
    assert ex["memberships"] == []
    gr = client.get("/api/agent6/clusters/a6cluster-empty/graph").json()
    assert gr["graph"]["node_count"] == 0

    # Existing single-alert case endpoints unchanged; a normal case has no cluster associations.
    _seed(events=["ev-normal"])
    _save(_alert("normal1", linked_event_ids=["ev-normal"]))
    c = client.post("/api/agent6/alerts/normal1/cases", json={"title": "Normal case", "actor": "officer@bank"})
    assert c.status_code == 201, c.text
    case = c.json()
    assert case["status"] == "OPEN" and case["alert_id"] == "normal1"
    assert {"traceability", "checklist", "notes", "evidence_collected", "status_labels"} <= set(case.keys())
    assert client.get(f"/api/agent6/cases/{case['case_id']}/clusters").json()["total"] == 0
    assert client.get("/api/agent6/alerts/normal1").json()["status"] == "INVESTIGATION_IN_PROGRESS"
    # Existing list endpoints still work.
    assert client.get("/api/agent6/alerts", params={"entity_id": DEFAULT_ENTITY}).status_code == 200
    assert client.get("/api/agent6/cases", params={"entity_id": DEFAULT_ENTITY}).status_code == 200


# =====================================================================================================
# A6-04 Wave 1A — INT-01 rule version consistency & INT-07 dry-run accuracy
# =====================================================================================================
def test_rule_change_creates_new_version_cluster_and_keeps_old_snapshot(client):
    _seed(events=["ev-ver"])
    created = _create_rule(client, rule_id="a6-crule-ver", name="Version rule v1", group_by=["event_id"],
                           time_window_hours=24, severity_filter=[])
    fp_v1 = created["rule_fingerprint"]
    assert isinstance(fp_v1, str) and len(fp_v1) == 64
    _save(
        _alert("v1", created_at=T0, linked_event_ids=["ev-ver"], severity="MEDIUM"),
        _alert("v2", created_at=T0 + 10 * timedelta(minutes=1), linked_event_ids=["ev-ver"], severity="MEDIUM"),
        _alert("o1", entity_id="E-OTHER", created_at=T0, linked_event_ids=["ev-ver"], severity="HIGH"),
    )
    res = _evaluate(client, body={"rule_ids": ["a6-crule-ver"]})
    assert res["clusters_created"] == 1 and res["memberships_added"] == 2
    cid_v1 = res["created_cluster_ids"][0]
    old_before = client.get(f"/api/agent6/clusters/{cid_v1}").json()
    assert old_before["status"] == "ACTIVE"
    assert old_before["rule"]["rule_name"] == "Version rule v1"
    assert old_before["rule"]["rule_snapshot"]["severity_filter"] == []
    assert old_before["rule"]["rule_fingerprint"] == fp_v1
    assert old_before["rule"]["rule_changed_since_creation"] is False
    assert old_before["explainability"]["matched_rule"]["rule_fingerprint"] == fp_v1
    assert old_before["explainability"]["matched_rule"]["rule_changed_since_creation"] is False
    assert all(m["rule_fingerprint"] == fp_v1 and m["rule_version_matches_cluster"] is True
               for m in old_before["explainability"]["memberships"])
    old_members_before = [m["alert_id"] for m in old_before["members"]]
    old_snapshot_before = dict(old_before["rule"]["rule_snapshot"])

    patched = client.patch("/api/agent6/cluster-rules/a6-crule-ver",
                           json={"name": "Version rule v2", "severity_filter": ["HIGH"]})
    assert patched.status_code == 200, patched.text
    fp_v2 = patched.json()["rule_fingerprint"]
    assert fp_v2 != fp_v1

    _save(
        _alert("v3", created_at=T0 + 20 * timedelta(minutes=1), linked_event_ids=["ev-ver"], severity="HIGH"),
        _alert("v4", created_at=T0 + 30 * timedelta(minutes=1), linked_event_ids=["ev-ver"], severity="LOW"),
    )
    res2 = _evaluate(client, body={"rule_ids": ["a6-crule-ver"]})
    assert res2["clusters_created"] == 1 and res2["memberships_added"] == 1
    cid_v2 = res2["created_cluster_ids"][0]
    assert cid_v2 != cid_v1
    assert any(s["alert_id"] == "v4" and s["reason"] == "SEVERITY_FILTER" for s in res2["skipped"])
    new = client.get(f"/api/agent6/clusters/{cid_v2}").json()
    assert new["status"] == "OPEN" and [m["alert_id"] for m in new["members"]] == ["v3"]
    assert new["previous_cluster_id"] == cid_v1
    assert new["rule"]["rule_name"] == "Version rule v2"
    assert new["rule"]["rule_snapshot"]["name"] == "Version rule v2"
    assert new["rule"]["rule_snapshot"]["severity_filter"] == ["HIGH"]
    assert new["rule"]["rule_fingerprint"] == fp_v2
    assert new["rule"]["rule_changed_since_creation"] is False
    assert new["explainability"]["matched_rule"]["severity_filter"] == ["HIGH"]
    assert new["explainability"]["matched_rule"]["rule_fingerprint"] == fp_v2
    assert all(m["rule_fingerprint"] == fp_v2 and m["rule_version_matches_cluster"] is True
               for m in new["explainability"]["memberships"])

    # Old cluster is untouched: members, creation snapshot and explainability stay exactly as before.
    old_after = client.get(f"/api/agent6/clusters/{cid_v1}").json()
    assert old_after["status"] == "ACTIVE"
    assert [m["alert_id"] for m in old_after["members"]] == old_members_before
    assert old_after["rule"]["rule_name"] == "Version rule v1"
    assert old_after["rule"]["rule_snapshot"] == old_snapshot_before
    assert old_after["rule"]["rule_fingerprint"] == fp_v1
    assert old_after["explainability"]["matched_rule"]["rule_name"] == "Version rule v1"
    assert old_after["explainability"]["matched_rule"]["severity_filter"] == []
    assert old_after["explainability"]["matched_rule"]["rule_fingerprint"] == fp_v1
    assert old_after["explainability"]["matched_rule"]["rule_changed_since_creation"] is True
    assert old_after["explainability"]["matched_rule"]["current_rule_fingerprint"] == fp_v2
    assert old_after["explainability"]["matched_rule"]["current_rule_name"] == "Version rule v2"
    assert old_after["explainability"]["memberships"] == old_before["explainability"]["memberships"]

    # Same configuration re-evaluation remains idempotent.
    counts = _db_counts()
    res3 = _evaluate(client, body={"rule_ids": ["a6-crule-ver"]})
    assert res3["clusters_created"] == 0 and res3["memberships_added"] == 0 and _db_counts() == counts

    # Another enterprise is not affected by the rule change or the clusters.
    res_other = _evaluate(client, entity_id="E-OTHER", body={"rule_ids": ["a6-crule-ver"]})
    assert res_other["clusters_created"] == 0 and res_other["memberships_added"] == 0
    rule_clusters = [c for c in client.get("/api/agent6/clusters").json()["items"] if c["rule_id"] == "a6-crule-ver"]
    assert len(rule_clusters) == 2 and all(c["entity_id"] == DEFAULT_ENTITY for c in rule_clusters)

    # Dry-run is rule-version aware: a new HIGH alert previews joining the open v2 cluster, not the v1 cluster.
    _save(_alert("v5", created_at=T0 + 40 * timedelta(minutes=1), linked_event_ids=["ev-ver"], severity="HIGH"))
    dr = client.post("/api/agent6/cluster-rules/a6-crule-ver/dry-run", json={"entity_id": DEFAULT_ENTITY, "limit": 50}).json()
    assert dr["total_matched"] == 1 and dr["matched_alert_ids"] == ["v5"]
    assert dr["would_create_clusters"] == 0 and len(dr["groups"]) == 1
    assert dr["groups"][0]["would_create_cluster"] is False and dr["groups"][0]["existing_open_cluster_id"] == cid_v2


def test_rule_fingerprint_ignores_non_matching_fields_and_config_order(client):
    base = {
        "group_by": ["event_id", "severity"], "time_window_hours": 24,
        "severity_filter": ["HIGH", "CRITICAL"],
        "match_criteria": {"severities": ["HIGH", "MEDIUM"], "priorities": ["P2", "P1"]},
    }
    fp = clustering.rule_config_fingerprint(base)
    assert isinstance(fp, str) and len(fp) == 64
    # Field order and list order do not change the fingerprint.
    reordered = {
        "group_by": ["severity", "event_id"], "time_window_hours": 24,
        "severity_filter": ["CRITICAL", "HIGH"],
        "match_criteria": {"priorities": ["P1", "P2"], "severities": ["MEDIUM", "HIGH"]},
    }
    assert clustering.rule_config_fingerprint(reordered) == fp
    # Display-only / scheduling-only fields do not change the fingerprint.
    assert clustering.rule_config_fingerprint({**base, "name": "Other", "description": "x", "priority": 99, "enabled": False}) == fp
    # Behaviour-changing fields do change the fingerprint.
    assert clustering.rule_config_fingerprint({**base, "time_window_hours": 48}) != fp
    assert clustering.rule_config_fingerprint({**base, "group_by": ["event_id"]}) != fp
    assert clustering.rule_config_fingerprint({**base, "severity_filter": ["HIGH"]}) != fp
    assert clustering.rule_config_fingerprint({**base, "match_criteria": {"severities": ["HIGH"]}}) != fp

    _seed(events=["ev-n"])
    created = _create_rule(client, rule_id="a6-crule-n", name="Rename rule v1", group_by=["event_id"], time_window_hours=24)
    fp_api = created["rule_fingerprint"]
    _save(_alert("n1", created_at=T0, linked_event_ids=["ev-n"]))
    res = _evaluate(client, body={"rule_ids": ["a6-crule-n"]})
    cid = res["created_cluster_ids"][0]
    # Rename / description / priority changes are not clustering-configuration changes: a new matching alert still joins.
    patched = client.patch("/api/agent6/cluster-rules/a6-crule-n",
                           json={"name": "Rename rule v2", "description": "updated text", "priority": 42})
    assert patched.status_code == 200 and patched.json()["rule_fingerprint"] == fp_api
    _save(_alert("n2", created_at=T0 + 5 * timedelta(minutes=1), linked_event_ids=["ev-n"]))
    res2 = _evaluate(client, body={"rule_ids": ["a6-crule-n"]})
    assert res2["clusters_created"] == 0 and res2["memberships_added"] == 1
    detail = client.get(f"/api/agent6/clusters/{cid}").json()
    assert detail["status"] == "ACTIVE" and detail["member_count"] == 2
    assert detail["rule"]["rule_name"] == "Rename rule v1" and detail["rule"]["rule_snapshot"]["name"] == "Rename rule v1"
    assert detail["rule"]["rule_changed_since_creation"] is False
    assert detail["rule"]["current_rule"]["rule_name"] == "Rename rule v2"
    n2_member = next(m for m in detail["explainability"]["memberships"] if m["alert_id"] == "n2")
    assert n2_member["rule_fingerprint"] == fp_api and n2_member["rule_version_matches_cluster"] is True
    assert n2_member["reason"]["rule_name"] == "Rename rule v1"


def test_dry_run_reports_true_total_returned_truncated_and_full_skipped(client):
    _seed(events=["ev-dr-a", "ev-dr-b"])
    _create_rule(client, rule_id="a6-crule-dr", name="Dry run accuracy", group_by=["event_id"],
                 time_window_hours=24, severity_filter=["HIGH"])
    _save(
        _alert("dr-ok1", created_at=T0, linked_event_ids=["ev-dr-a"], severity="HIGH"),
        _alert("dr-ok2", created_at=T0 + 10 * timedelta(minutes=1), linked_event_ids=["ev-dr-a"], severity="HIGH"),
        _alert("dr-ok3", created_at=T0 + 20 * timedelta(minutes=1), linked_event_ids=["ev-dr-b"], severity="HIGH"),
        _alert("dr-ok4", created_at=T0 + 30 * timedelta(minutes=1), linked_event_ids=["ev-dr-b"], severity="HIGH"),
        _alert("dr-sev", created_at=T0 + 40 * timedelta(minutes=1), linked_event_ids=["ev-dr-a"], severity="LOW"),
        _alert("dr-none", created_at=T0 + 50 * timedelta(minutes=1), linked_event_ids=[], severity="HIGH"),
    )
    before = _db_counts()

    # Actual matches (4) > limit (2): total is complete, preview is limited and marked truncated.
    dr = client.post("/api/agent6/cluster-rules/a6-crule-dr/dry-run", json={"entity_id": DEFAULT_ENTITY, "limit": 2})
    assert dr.status_code == 200, dr.text
    body = dr.json()
    assert body["limit"] == 2
    assert body["total_matched"] == 4
    assert body["returned_count"] == 2
    assert body["truncated"] is True
    assert body["matched_alert_ids"] == ["dr-ok1", "dr-ok2"]
    assert body["skipped_count"] == 2
    assert sorted(s["alert_id"] for s in body["skipped"]) == ["dr-none", "dr-sev"]
    reasons = {s["alert_id"]: s["reason"] for s in body["skipped"]}
    assert reasons["dr-sev"] == "SEVERITY_FILTER" and reasons["dr-none"] == "MISSING_GROUP_VALUE:event_id"
    assert body["already_clustered_count"] == 0 and body["already_clustered_alert_ids"] == []
    # Totals cover all matched alerts even though the preview sample is limited.
    assert body["total_groups"] == 2 and body["would_create_clusters"] == 2
    assert len(body["groups"]) == 1 and sum(len(g["alert_ids"]) for g in body["groups"]) == 2
    assert _db_counts() == before  # dry-run made no writes

    # Actual matches == limit: not truncated, all groups included.
    eq = client.post("/api/agent6/cluster-rules/a6-crule-dr/dry-run", json={"entity_id": DEFAULT_ENTITY, "limit": 4}).json()
    assert eq["total_matched"] == 4 and eq["returned_count"] == 4 and eq["truncated"] is False
    assert eq["matched_alert_ids"] == ["dr-ok1", "dr-ok2", "dr-ok3", "dr-ok4"]
    assert len(eq["groups"]) == 2 and eq["would_create_clusters"] == 2 and eq["total_groups"] == 2

    # Actual matches < limit: not truncated.
    more = client.post("/api/agent6/cluster-rules/a6-crule-dr/dry-run", json={"entity_id": DEFAULT_ENTITY, "limit": 50}).json()
    assert more["total_matched"] == 4 and more["returned_count"] == 4 and more["truncated"] is False

    # No matching records: empty preview, complete skipped list.
    _create_rule(client, rule_id="a6-crule-dr-critical", name="Dry run no match", group_by=["event_id"],
                 time_window_hours=24, severity_filter=["CRITICAL"])
    none = client.post("/api/agent6/cluster-rules/a6-crule-dr-critical/dry-run", json={"entity_id": DEFAULT_ENTITY, "limit": 50}).json()
    assert none["total_matched"] == 0 and none["returned_count"] == 0 and none["truncated"] is False
    assert none["matched_alert_ids"] == [] and none["groups"] == []
    assert none["would_create_clusters"] == 0 and none["total_groups"] == 0
    assert none["skipped_count"] == 6 and len(none["skipped"]) == 6

    # Already clustered alerts are reported separately and excluded from total_matched/skipped.
    _evaluate(client, body={"rule_ids": ["a6-crule-dr"]})
    after_eval = _db_counts()
    again = client.post("/api/agent6/cluster-rules/a6-crule-dr/dry-run", json={"entity_id": DEFAULT_ENTITY, "limit": 50}).json()
    assert again["total_matched"] == 0 and again["returned_count"] == 0 and again["truncated"] is False
    assert again["already_clustered_count"] == 4
    assert again["already_clustered_alert_ids"] == ["dr-ok1", "dr-ok2", "dr-ok3", "dr-ok4"]
    assert again["skipped_count"] == 2 and sorted(s["alert_id"] for s in again["skipped"]) == ["dr-none", "dr-sev"]
    assert again["would_create_clusters"] == 0 and again["total_groups"] == 0
    assert _db_counts() == after_eval  # dry-run made no writes


# =====================================================================================================
# Wave 1B (INT-02) — Safe escalation failure audit & error classification
# =====================================================================================================
def test_escalation_failure_audit_never_exposes_raw_database_exception(client, monkeypatch):
    cid = _setup_cluster(client, alert_ids=("sec1", "sec2"), rule_id="a6-crule-sec", event_id="ev-sec")
    orig_create_case = cases_mod.create_case
    secret = "SECRET_TEST_VALUE_123"
    forbidden = ["INSERT INTO", "secret_column", secret, "parameters", "a6_investigation_cases", "IntegrityError", "SQL:"]

    def fail_with_integrity_error(db, alert_id, payload, actor=None, *, commit=True):
        raise IntegrityError(
            f"INSERT INTO a6_investigation_cases (secret_column) VALUES (?) -- {secret}",
            (secret,),
            Exception(f"db-orig {secret}"),
        )

    monkeypatch.setattr(ce_mod.cases_mod, "create_case", fail_with_integrity_error)
    r = client.post(f"/api/agent6/clusters/{cid}/escalate",
                    json={"reason": "Secret leakage test", "idempotency_key": "esc-sec-0001", "actor": "ops@bank"})
    assert r.status_code == 503, r.text
    for token in forbidden:
        assert token not in r.text, token

    # Transaction rolled back; a single FAILED audit attempt is retained.
    counts = _db_counts()
    assert counts["cases"] == 0 and counts["escalations"] == 0 and counts["failed_attempts"] == 1
    assert client.get(f"/api/agent6/clusters/{cid}").json()["status"] == "ACTIVE"
    assert client.get("/api/agent6/alerts/sec1").json()["status"] == "NEW"
    assert client.get("/api/agent6/alerts/sec2").json()["status"] == "NEW"

    # Stored audit row contains only the safe code + message (no SQL text, column names or bound parameters).
    db = SessionLocal()
    try:
        attempt = db.query(A6AlertClusterEscalationAttempt).filter(A6AlertClusterEscalationAttempt.cluster_id == cid).one()
        assert attempt.outcome == "FAILED"
        assert attempt.failure_reason and all(t not in attempt.failure_reason for t in forbidden)
        assert attempt.details.get("failure_code") == "DATA_CONFLICT"
        assert set(attempt.details.keys()) == {"failure_code"}
        assert all(t not in json.dumps(attempt.details) for t in ["INSERT", "secret_column", secret, "parameters", "IntegrityError"])
    finally:
        db.close()

    # Escalation Status API.
    st = client.get(f"/api/agent6/clusters/{cid}/escalation")
    assert st.status_code == 200
    stj = st.json()
    assert stj["escalation_status"] == "FAILED" and stj["escalated"] is False
    assert stj["last_failure"]["failure_code"] == "DATA_CONFLICT"
    assert stj["last_failure"]["failure_reason"] and "retry" in stj["last_failure"]["failure_reason"].lower()
    assert all(t not in st.text for t in forbidden)
    assert all(t not in json.dumps(stj.get("escalation") or {}) for t in forbidden)

    # Escalation History API.
    hist = client.get(f"/api/agent6/clusters/{cid}/escalations")
    assert hist.status_code == 200
    hj = hist.json()
    assert hj["total"] == 1 and hj["items"][0]["outcome"] == "FAILED"
    assert hj["items"][0]["failure_code"] == "DATA_CONFLICT"
    assert all(t not in hist.text for t in forbidden)

    # Retry with the same idempotency key succeeds; FAILED -> COMPLETED history is retained.
    monkeypatch.setattr(ce_mod.cases_mod, "create_case", orig_create_case)
    retry = client.post(f"/api/agent6/clusters/{cid}/escalate",
                        json={"reason": "Secret leakage test retry", "idempotency_key": "esc-sec-0001", "actor": "ops@bank"})
    assert retry.status_code == 200, retry.text
    retry_body = retry.json()
    case_id = retry_body["case_id"]
    assert retry_body["audit_attempt"]["outcome"] == "COMPLETED" and retry_body["audit_attempt"]["failure_code"] is None
    hist2 = client.get(f"/api/agent6/clusters/{cid}/escalations").json()
    assert [i["outcome"] for i in hist2["items"]] == ["FAILED", "COMPLETED"]
    assert hist2["items"][0]["failure_code"] == "DATA_CONFLICT"

    # Case-Cluster API and other Module 06 read APIs expose only safe failure audit fields.
    case_clusters = client.get(f"/api/agent6/cases/{case_id}/clusters")
    assert case_clusters.status_code == 200
    cc = case_clusters.json()
    assert cc["total"] == 1
    assert [a["outcome"] for a in cc["items"][0]["attempt_history"]] == ["FAILED", "COMPLETED"]
    assert cc["items"][0]["attempt_history"][0]["failure_code"] == "DATA_CONFLICT"
    assert cc["items"][0]["latest_attempt"]["outcome"] == "COMPLETED"
    assert all(t not in case_clusters.text for t in forbidden)
    cluster_case = client.get(f"/api/agent6/clusters/{cid}/case")
    assert cluster_case.status_code == 200 and all(t not in cluster_case.text for t in forbidden)
    detail = client.get(f"/api/agent6/clusters/{cid}")
    assert detail.status_code == 200 and all(t not in detail.text for t in forbidden)

    counts2 = _db_counts()
    assert counts2["cases"] == 1 and counts2["escalations"] == 1
    assert counts2["completed_attempts"] == 1 and counts2["failed_attempts"] == 1
    # Replay after success creates no new case or audit row.
    replay = client.post(f"/api/agent6/clusters/{cid}/escalate",
                         json={"reason": "Replay after success", "idempotency_key": "esc-sec-0001"})
    assert replay.status_code == 200 and replay.json()["idempotent_replay"] is True
    assert _db_counts()["attempts"] == 2


def test_escalation_generic_failure_uses_safe_code_and_logs_only_classification(client, monkeypatch, caplog):
    cid = _setup_cluster(client, alert_ids=("gen1", "gen2"), rule_id="a6-crule-gen", event_id="ev-gen")
    orig_create_case = cases_mod.create_case
    secret = "SECRET_TEST_VALUE_123"

    class SimulatedStorageFailure(Exception):
        pass

    def fail_generic(db, alert_id, payload, actor=None, *, commit=True):
        raise SimulatedStorageFailure(f"unexpected storage failure {secret}")

    monkeypatch.setattr(ce_mod.cases_mod, "create_case", fail_generic)
    with caplog.at_level(logging.ERROR, logger="app.agents.agent6.services.cluster_escalation"):
        r = client.post(f"/api/agent6/clusters/{cid}/escalate",
                        json={"reason": "Generic failure", "idempotency_key": "esc-gen-0001", "actor": "ops@bank"})
    assert r.status_code == 503
    assert secret not in r.text and "SimulatedStorageFailure" not in r.text
    st = client.get(f"/api/agent6/clusters/{cid}/escalation").json()
    assert st["escalation_status"] == "FAILED"
    assert st["last_failure"]["failure_code"] == "ESCALATION_FAILED"
    assert "simulated" not in (st["last_failure"]["failure_reason"] or "").lower()
    assert "unexpected storage failure" not in (st["last_failure"]["failure_reason"] or "")
    assert secret not in json.dumps(st["last_failure"])

    db = SessionLocal()
    try:
        attempt = db.query(A6AlertClusterEscalationAttempt).filter(A6AlertClusterEscalationAttempt.cluster_id == cid).one()
        assert attempt.details.get("failure_code") == "ESCALATION_FAILED"
        assert set(attempt.details.keys()) == {"failure_code"}
        assert attempt.failure_reason and secret not in attempt.failure_reason
        assert "unexpected storage failure" not in attempt.failure_reason
    finally:
        db.close()

    # Server-side diagnosis still records the failure classification and exception class, never the raw message/secret.
    log_text = caplog.text
    assert "SimulatedStorageFailure" in log_text and "ESCALATION_FAILED" in log_text
    assert secret not in log_text and "unexpected storage failure" not in log_text

    assert client.get(f"/api/agent6/clusters/{cid}").json()["status"] == "ACTIVE"
    assert client.get("/api/agent6/alerts/gen1").json()["status"] == "NEW"
    monkeypatch.setattr(ce_mod.cases_mod, "create_case", orig_create_case)
    retry = client.post(f"/api/agent6/clusters/{cid}/escalate",
                        json={"reason": "Generic failure retry", "idempotency_key": "esc-gen-0001", "actor": "ops@bank"})
    assert retry.status_code == 200, retry.text
    hist = client.get(f"/api/agent6/clusters/{cid}/escalations").json()
    assert [i["outcome"] for i in hist["items"]] == ["FAILED", "COMPLETED"]
    assert hist["items"][0]["failure_code"] == "ESCALATION_FAILED"
    assert secret not in json.dumps(hist)


def test_escalation_lookup_error_failure_is_safely_classified(client, monkeypatch):
    cid = _setup_cluster(client, alert_ids=("lk1", "lk2"), rule_id="a6-crule-lk", event_id="ev-lk")
    orig_create_case = cases_mod.create_case
    secret = "SECRET_TEST_VALUE_123"

    def fail_lookup(db, alert_id, payload, actor=None, *, commit=True):
        raise LookupError(f"related record {secret} not found")

    monkeypatch.setattr(ce_mod.cases_mod, "create_case", fail_lookup)
    r = client.post(f"/api/agent6/clusters/{cid}/escalate",
                    json={"reason": "Lookup failure", "idempotency_key": "esc-lk-0001", "actor": "ops@bank"})
    assert r.status_code == 404
    st = client.get(f"/api/agent6/clusters/{cid}/escalation").json()
    assert st["escalation_status"] == "FAILED"
    assert st["last_failure"]["failure_code"] == "RESOURCE_NOT_FOUND"
    assert secret not in json.dumps(st["last_failure"])
    hist = client.get(f"/api/agent6/clusters/{cid}/escalations").json()
    assert hist["items"][0]["failure_code"] == "RESOURCE_NOT_FOUND"
    assert secret not in json.dumps(hist)
    assert _db_counts()["failed_attempts"] == 1 and _db_counts()["cases"] == 0
    monkeypatch.setattr(ce_mod.cases_mod, "create_case", orig_create_case)
    retry = client.post(f"/api/agent6/clusters/{cid}/escalate",
                        json={"reason": "Lookup failure retry", "idempotency_key": "esc-lk-0001"})
    assert retry.status_code == 200, retry.text
    assert [i["outcome"] for i in client.get(f"/api/agent6/clusters/{cid}/escalations").json()["items"]] == ["FAILED", "COMPLETED"]


def test_escalation_legacy_raw_failure_reason_is_sanitized_on_module6_reads(client):
    cid = _setup_cluster(client, alert_ids=("lg1", "lg2"), rule_id="a6-crule-lg", event_id="ev-lg")
    secret = "SECRET_TEST_VALUE_123"
    raw = f"IntegrityError: [SQL: INSERT INTO secret_table (secret_column) VALUES (?)] [parameters: ('{secret}',)]"
    db = SessionLocal()
    try:
        db.add(A6AlertClusterEscalationAttempt(
            attempt_id="a6escat-legacy0001", cluster_id=cid, entity_id=DEFAULT_ENTITY,
            idempotency_key="legacy-key-0001", case_id=None, selected_alert_ids=["lg1"], reason="legacy failure",
            actor="ops@bank", outcome="FAILED", failure_reason=raw, details={"error_type": "IntegrityError"},
            created_at=T0,
        ))
        db.commit()
    finally:
        db.close()
    forbidden = ["INSERT INTO", "secret_column", secret, "parameters", "integrityerror", "secret_table"]
    st = client.get(f"/api/agent6/clusters/{cid}/escalation")
    assert st.status_code == 200 and st.json()["escalation_status"] == "FAILED"
    assert st.json()["last_failure"]["failure_code"] == "ESCALATION_FAILED"
    assert all(t not in st.text.lower() for t in forbidden)
    hist = client.get(f"/api/agent6/clusters/{cid}/escalations")
    assert hist.status_code == 200
    assert hist.json()["items"][0]["failure_code"] == "ESCALATION_FAILED"
    assert all(t not in hist.text.lower() for t in forbidden)
