"""Agent 6 — A6-02 Similar Alert Detection & Relationship Intelligence (Module 04) backend tests.

Covers deterministic matching signals, enterprise isolation, reference validation, explainability,
ordering/deduplication, limits/validation, read-only behaviour and API compatibility.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.agents.agent5.models.corporate_entities import (
    AssessmentSnapshot,
    CorporateAssessment,
    CorporateRiskEvent,
    Evidence,
)
from app.agents.agent6.models import (
    A6Alert,
    A6AlertEvent,
    A6AlertRule,
    A6CreditFacility,
    A6ImpactAssessment,
)
from app.agents.agent6.services import similarity
from app.shared.core.database import SessionLocal

T0 = datetime(2026, 12, 26, 12, 0, 0, tzinfo=timezone.utc)
H = timedelta(hours=1)
UNSET = object()
DEFAULT_ENTITY = "E-SIM"


def _alert(alert_id: str, *, entity_id: str = DEFAULT_ENTITY, created_at: datetime | None = None,
           impact_id=UNSET, assessment_snapshot_id=UNSET, trigger_rules=UNSET,
           linked_event_ids=None, linked_evidence_ids=None, linked_facility_ids=None, **kw) -> A6Alert:
    if impact_id is UNSET:
        impact_id = f"impact-{alert_id}"
    if assessment_snapshot_id is UNSET:
        assessment_snapshot_id = f"snap-{alert_id}"
    if trigger_rules is UNSET:
        trigger_rules = [{"rule_id": f"rule-{alert_id}", "rule_type": "IMPACT_LEVEL"}]
    ts = created_at or T0
    base = dict(
        alert_id=alert_id, entity_id=entity_id, title=f"Alert {alert_id}", summary="test",
        severity="HIGH", priority="P2", urgency="URGENT", status="NEW", impact_level="HIGH",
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
    """Insert existing referenced records used to validate shared references."""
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


def _get(client, alert_id: str, **params):
    return client.get(f"/api/agent6/alerts/{alert_id}/similar", params=params)


def _existing(**kw) -> dict[str, set[str]]:
    base = {key: set() for key in similarity.REF_KEYS}
    base.update({k: set(v) for k, v in kw.items()})
    return base


def _response_keys_ok(r: dict) -> bool:
    required = {
        "source_alert_id", "source_alert", "entity_id", "entity_label", "generated_at", "limit",
        "include_contextual_matches", "total", "returned", "truncated", "related_alerts", "graph",
        "signal_counts", "classification_counts", "cache", "basis",
    }
    return required <= set(r.keys())


# ---------------------------------------------------------------------------------------------
# Feature A — matching signals
# ---------------------------------------------------------------------------------------------
def test_event_match_and_response_structure(client):
    _seed(events=["ev-1"])
    _save(
        _alert("a1", linked_event_ids=["ev-1"]),
        _alert("a2", linked_event_ids=["ev-1"], created_at=T0 - 2 * H, severity="CRITICAL", status="ACKNOWLEDGED"),
    )
    r = _get(client, "a1")
    assert r.status_code == 200, r.text
    body = r.json()
    assert _response_keys_ok(body)
    assert body["source_alert_id"] == "a1" and body["source_alert"]["alert_id"] == "a1"
    assert body["source_alert"]["alert_reference"] == "a1" and body["source_alert"]["entity_id"] == DEFAULT_ENTITY
    assert body["entity_id"] == DEFAULT_ENTITY and body["entity_label"] == DEFAULT_ENTITY
    assert body["limit"] == 50 and body["include_contextual_matches"] is True
    assert body["total"] == 1 and body["returned"] == 1 and body["truncated"] is False
    assert body["cache"]["used"] is False and body["cache"]["strategy"] == "ON_DEMAND"
    item = body["related_alerts"][0]
    required_item = {
        "alert_id", "alert_reference", "entity_id", "enterprise_id", "title", "severity", "priority",
        "priority_label", "urgency", "status", "impact_level", "created_at", "matching_signals",
        "correlation_reasons", "shared_reference_count", "direct_signal_count", "matching_signal_count",
        "match_classification", "direct_match", "contextual_only", "shared_references",
    }
    assert required_item <= set(item.keys())
    assert item["alert_id"] == "a2" and item["alert_reference"] == "a2"
    assert item["entity_id"] == item["enterprise_id"] == DEFAULT_ENTITY
    assert item["title"] == "Alert a2" and item["severity"] == "CRITICAL" and item["status"] == "ACKNOWLEDGED"
    assert item["matching_signals"] == ["EVENT_MATCH", "SAME_ENTERPRISE"]
    assert item["match_classification"] == "STRONG" and item["direct_match"] is True and item["contextual_only"] is False
    assert item["shared_reference_count"] == 1 and item["direct_signal_count"] == 1 and item["matching_signal_count"] == 2
    assert item["shared_references"]["event_ids"] == ["ev-1"]
    event_reason = item["correlation_reasons"][0]
    assert event_reason["signal"] == "EVENT_MATCH" and event_reason["classification"] == "DIRECT"
    assert event_reason["references"] == [{"ref_type": "EVENT", "ref_id": "ev-1"}] and event_reason["reference_count"] == 1
    assert "shared risk event(s): ev-1" in event_reason["message"]
    assert item["correlation_reasons"][1]["signal"] == "SAME_ENTERPRISE"
    assert item["correlation_reasons"][1]["classification"] == "CONTEXTUAL"
    # graph
    g = body["graph"]
    assert g["node_count"] == 2 and len(g["nodes"]) == 2
    assert g["nodes"][0]["role"] == "SOURCE" and g["nodes"][0]["alert_id"] == "a1"
    assert g["nodes"][1]["role"] == "RELATED" and g["nodes"][1]["alert_id"] == "a2"
    assert g["edge_count"] == 2 and len(g["edges"]) == 2
    assert {e["signal"] for e in g["edges"]} == {"EVENT_MATCH", "SAME_ENTERPRISE"}
    ev_edge = next(e for e in g["edges"] if e["signal"] == "EVENT_MATCH")
    assert ev_edge["source"] == "alert:a1" and ev_edge["target"] == "alert:a2"
    assert ev_edge["is_contextual"] is False and ev_edge["references"] == [{"ref_type": "EVENT", "ref_id": "ev-1"}]
    ent_edge = next(e for e in g["edges"] if e["signal"] == "SAME_ENTERPRISE")
    assert ent_edge["is_contextual"] is True and ent_edge["classification"] == "CONTEXTUAL"
    assert body["signal_counts"] == {"EVENT_MATCH": 1, "SAME_ENTERPRISE": 1}
    assert body["classification_counts"] == {"STRONG": 1, "MODERATE": 0, "CONTEXTUAL": 0}


def test_evidence_match(client):
    _seed(evidence=["evd-1"])
    _save(_alert("e1", linked_evidence_ids=["evd-1"]), _alert("e2", linked_evidence_ids=["evd-1"]))
    body = _get(client, "e1").json()
    assert body["total"] == 1
    item = body["related_alerts"][0]
    assert item["matching_signals"] == ["EVIDENCE_MATCH", "SAME_ENTERPRISE"]
    assert item["match_classification"] == "STRONG"
    assert item["shared_references"]["evidence_ids"] == ["evd-1"]
    reason = item["correlation_reasons"][0]
    assert reason["signal"] == "EVIDENCE_MATCH" and reason["references"] == [{"ref_type": "EVIDENCE", "ref_id": "evd-1"}]
    assert "shared evidence record(s): evd-1" in reason["message"]


def test_facility_match(client):
    _seed(facilities=["fac-1"])
    _save(_alert("f1", linked_facility_ids=["fac-1"]), _alert("f2", linked_facility_ids=["fac-1"]))
    body = _get(client, "f1").json()
    assert body["total"] == 1
    item = body["related_alerts"][0]
    assert item["matching_signals"] == ["FACILITY_MATCH", "SAME_ENTERPRISE"]
    assert item["match_classification"] == "STRONG"
    assert item["shared_references"]["facility_ids"] == ["fac-1"]
    assert item["correlation_reasons"][0]["references"] == [{"ref_type": "FACILITY", "ref_id": "fac-1"}]
    assert "shared banking facility record(s): fac-1" in item["correlation_reasons"][0]["message"]


def test_same_impact_and_same_assessment_snapshot(client):
    _seed(impacts=["impact-shared"], snapshots=["snap-shared"])
    _seed(snapshots=["snap-only"], entity="E-SNAP")
    _save(
        _alert("i1", impact_id="impact-shared", assessment_snapshot_id="snap-shared"),
        _alert("i2", impact_id="impact-shared", assessment_snapshot_id="snap-shared"),
    )
    item = _get(client, "i1").json()["related_alerts"][0]
    assert item["matching_signals"] == ["SAME_IMPACT", "SAME_ENTERPRISE"]
    assert item["match_classification"] == "STRONG"
    assert item["shared_reference_count"] == 2
    assert item["shared_references"]["impact_ids"] == ["impact-shared"]
    assert item["shared_references"]["assessment_snapshot_ids"] == ["snap-shared"]
    reason = item["correlation_reasons"][0]
    assert reason["signal"] == "SAME_IMPACT" and reason["classification"] == "DIRECT"
    assert reason["references"] == [
        {"ref_type": "IMPACT", "ref_id": "impact-shared"},
        {"ref_type": "ASSESSMENT_SNAPSHOT", "ref_id": "snap-shared"},
    ]
    assert "same Agent 6 impact assessment: impact-shared" in reason["message"]
    assert "same assessment snapshot: snap-shared" in reason["message"]

    # Same assessment snapshot only (different impact records) is also SAME_IMPACT.
    _save(
        _alert("s1", entity_id="E-SNAP", impact_id="impact-s1", assessment_snapshot_id="snap-only"),
        _alert("s2", entity_id="E-SNAP", impact_id="impact-s2", assessment_snapshot_id="snap-only"),
    )
    body_s = _get(client, "s1").json()
    item_s = body_s["related_alerts"][0]
    assert item_s["matching_signals"] == ["SAME_IMPACT", "SAME_ENTERPRISE"]
    assert item_s["shared_references"]["assessment_snapshot_ids"] == ["snap-only"]
    assert item_s["shared_references"]["impact_ids"] == []
    assert item_s["correlation_reasons"][0]["references"] == [{"ref_type": "ASSESSMENT_SNAPSHOT", "ref_id": "snap-only"}]


def test_same_trigger_rule_is_moderate(client):
    _seed(rules=["rule-shared"])
    _save(
        _alert("r1", trigger_rules=[{"rule_id": "rule-shared", "rule_type": "IMPACT_LEVEL"}]),
        _alert("r2", trigger_rules=[{"rule_id": "rule-shared", "rule_type": "IMPACT_LEVEL"}]),
    )
    item = _get(client, "r1").json()["related_alerts"][0]
    assert item["matching_signals"] == ["SAME_TRIGGER_RULE", "SAME_ENTERPRISE"]
    assert item["match_classification"] == "MODERATE"
    assert item["direct_match"] is True and item["contextual_only"] is False
    assert item["shared_reference_count"] == 1 and item["direct_signal_count"] == 1
    assert item["shared_references"]["trigger_rule_ids"] == ["rule-shared"]
    reason = item["correlation_reasons"][0]
    assert reason["signal"] == "SAME_TRIGGER_RULE" and reason["classification"] == "DIRECT"
    assert reason["references"] == [{"ref_type": "TRIGGER_RULE", "ref_id": "rule-shared"}]
    assert "same alert trigger rule: rule-shared" in reason["message"]


def test_same_enterprise_only_is_contextual_and_can_be_excluded(client):
    _save(_alert("c1"), _alert("c2", created_at=T0 - H))
    body = _get(client, "c1").json()
    assert body["total"] == 1 and body["classification_counts"] == {"STRONG": 0, "MODERATE": 0, "CONTEXTUAL": 1}
    item = body["related_alerts"][0]
    assert item["matching_signals"] == ["SAME_ENTERPRISE"]
    assert item["match_classification"] == "CONTEXTUAL"
    assert item["direct_match"] is False and item["contextual_only"] is True
    assert item["shared_reference_count"] == 0 and item["direct_signal_count"] == 0 and item["matching_signal_count"] == 1
    assert all(v == [] for v in item["shared_references"].values())
    reason = item["correlation_reasons"][0]
    assert reason["signal"] == "SAME_ENTERPRISE" and reason["classification"] == "CONTEXTUAL"
    assert reason["references"] == [{"ref_type": "ENTERPRISE", "ref_id": DEFAULT_ENTITY}]
    assert "contextual information only" in reason["message"] and "not a direct shared-reference match" in reason["message"]
    assert body["graph"]["signal_edge_counts"] == {"SAME_ENTERPRISE": 1}

    # Contextual-only matches can be excluded; direct matches are unaffected by that flag.
    body_no_ctx = _get(client, "c1", include_contextual_matches="false").json()
    assert body_no_ctx["include_contextual_matches"] is False
    assert body_no_ctx["total"] == 0 and body_no_ctx["related_alerts"] == []
    assert body_no_ctx["graph"]["node_count"] == 1 and body_no_ctx["graph"]["edge_count"] == 0
    assert body_no_ctx["classification_counts"] == {"STRONG": 0, "MODERATE": 0, "CONTEXTUAL": 0}

    _seed(events=["ev-keep"])
    _save(_alert("k1", linked_event_ids=["ev-keep"]), _alert("k2", linked_event_ids=["ev-keep"]))
    body_keep = _get(client, "k1", include_contextual_matches="false").json()
    assert [x["alert_id"] for x in body_keep["related_alerts"]] == ["k2"]
    assert body_keep["related_alerts"][0]["matching_signals"] == ["EVENT_MATCH", "SAME_ENTERPRISE"]


def test_multiple_signals_ordering_dedupe_and_counts(client):
    _seed(events=["ev-x"], evidence=["evd-x"], facilities=["fac-x"], impacts=["impact-x"], rules=["rule-x"])
    _save(
        _alert(
            "m1",
            linked_event_ids=["ev-x", "ev-x", "", None],
            linked_evidence_ids=["evd-x", "evd-x"],
            linked_facility_ids=["fac-x", "fac-x"],
            impact_id="impact-x",
            assessment_snapshot_id="snap-m1",
            trigger_rules=[{"rule_id": "rule-x", "rule_type": "IMPACT_LEVEL"}, {"rule_id": "rule-x", "rule_type": "OTHER"}],
        ),
        _alert(
            "m2",
            linked_event_ids=["ev-x", "ev-x"],
            linked_evidence_ids=["evd-x"],
            linked_facility_ids=["fac-x", "fac-x"],
            impact_id="impact-x",
            assessment_snapshot_id="snap-m2",
            trigger_rules=[{"rule_id": "rule-x", "rule_type": "IMPACT_LEVEL"}],
        ),
    )
    body = _get(client, "m1").json()
    assert body["total"] == 1
    item = body["related_alerts"][0]
    assert item["matching_signals"] == [
        "EVENT_MATCH", "EVIDENCE_MATCH", "FACILITY_MATCH", "SAME_IMPACT", "SAME_TRIGGER_RULE", "SAME_ENTERPRISE",
    ]
    assert [r["signal"] for r in item["correlation_reasons"]] == item["matching_signals"]
    assert item["match_classification"] == "STRONG"
    assert item["direct_signal_count"] == 5 and item["matching_signal_count"] == 6
    # Deduplicated shared references: one each for event/evidence/facility/impact/rule = 5.
    assert item["shared_reference_count"] == 5
    assert item["shared_references"] == {
        "event_ids": ["ev-x"], "evidence_ids": ["evd-x"], "facility_ids": ["fac-x"],
        "impact_ids": ["impact-x"], "assessment_snapshot_ids": [], "trigger_rule_ids": ["rule-x"],
    }
    assert item["correlation_reasons"][0]["reference_count"] == 1
    assert item["correlation_reasons"][1]["reference_count"] == 1
    assert [r["classification"] for r in item["correlation_reasons"]] == ["DIRECT"] * 5 + ["CONTEXTUAL"]
    # Graph includes all six real signal edges plus source/related nodes.
    g = body["graph"]
    assert g["node_count"] == 2 and g["edge_count"] == 6
    assert {e["signal"] for e in g["edges"]} == set(item["matching_signals"])
    assert all(e["source"] == "alert:m1" and e["target"] == "alert:m2" for e in g["edges"])


def test_no_matching_signals_and_enterprise_isolation(client):
    _seed(events=["ev-cross"], evidence=["evd-cross"], facilities=["fac-cross"], impacts=["imp-cross"], rules=["rule-cross"])
    _save(
        _alert("x1", entity_id="E-ISO", linked_event_ids=["ev-cross"], linked_evidence_ids=["evd-cross"],
               linked_facility_ids=["fac-cross"], impact_id="imp-cross",
               trigger_rules=[{"rule_id": "rule-cross", "rule_type": "IMPACT_LEVEL"}]),
        _alert("x2", entity_id="E-OTHER", linked_event_ids=["ev-cross"], linked_evidence_ids=["evd-cross"],
               linked_facility_ids=["fac-cross"], impact_id="imp-cross", assessment_snapshot_id="snap-x1",
               trigger_rules=[{"rule_id": "rule-cross", "rule_type": "IMPACT_LEVEL"}]),
        _alert("x3", entity_id="E-ISO"),
    )
    body = _get(client, "x1").json()
    ids = [i["alert_id"] for i in body["related_alerts"]]
    assert ids == ["x3"] and "x2" not in ids  # cross-enterprise alert never returned
    assert body["total"] == 1
    assert body["related_alerts"][0]["match_classification"] == "CONTEXTUAL"
    assert all(n["alert_id"] != "x2" for n in body["graph"]["nodes"])

    body_none = _get(client, "x1", include_contextual_matches="false").json()
    assert body_none["total"] == 0 and body_none["related_alerts"] == []
    assert body_none["graph"]["node_count"] == 1 and body_none["graph"]["edge_count"] == 0

    # Pure pair evaluation also refuses cross-enterprise pairs even with matching validated refs.
    src = _alert("x1", entity_id="E-ISO", linked_event_ids=["ev-cross"])
    other = _alert("x2", entity_id="E-OTHER", linked_event_ids=["ev-cross"])
    assert similarity.evaluate_pair(src, other, _existing(event_ids=["ev-cross"])) is None


def test_self_excluded_and_empty_population(client):
    _seed(events=["ev-self"])
    _save(_alert("only", linked_event_ids=["ev-self"]))
    body = _get(client, "only").json()
    assert body["total"] == 0 and body["returned"] == 0 and body["related_alerts"] == []
    assert body["graph"]["node_count"] == 1 and body["graph"]["nodes"][0]["role"] == "SOURCE"
    assert body["graph"]["edge_count"] == 0
    assert all(i["alert_id"] != "only" for i in body["related_alerts"])
    assert body["signal_counts"] == {} and body["classification_counts"] == {"STRONG": 0, "MODERATE": 0, "CONTEXTUAL": 0}


def test_missing_referenced_records_do_not_create_relationships(client):
    # None of these IDs exist in their reference tables; both alerts reference the same ghost IDs.
    _save(
        _alert(
            "g1",
            linked_event_ids=["ev-ghost"], linked_evidence_ids=["evd-ghost"], linked_facility_ids=["fac-ghost"],
            impact_id="impact-ghost", assessment_snapshot_id="snap-ghost",
            trigger_rules=[{"rule_id": "rule-ghost", "rule_type": "IMPACT_LEVEL"}],
        ),
        _alert(
            "g2",
            linked_event_ids=["ev-ghost"], linked_evidence_ids=["evd-ghost"], linked_facility_ids=["fac-ghost"],
            impact_id="impact-ghost", assessment_snapshot_id="snap-ghost",
            trigger_rules=[{"rule_id": "rule-ghost", "rule_type": "IMPACT_LEVEL"}],
        ),
    )
    body = _get(client, "g1").json()
    assert body["total"] == 1
    item = body["related_alerts"][0]
    assert item["matching_signals"] == ["SAME_ENTERPRISE"]
    assert item["match_classification"] == "CONTEXTUAL"
    assert item["shared_reference_count"] == 0 and item["direct_signal_count"] == 0
    assert all(v == [] for v in item["shared_references"].values())
    assert [r["signal"] for r in item["correlation_reasons"]] == ["SAME_ENTERPRISE"]

    body_no_ctx = _get(client, "g1", include_contextual_matches="false").json()
    assert body_no_ctx["total"] == 0 and body_no_ctx["related_alerts"] == []

    # Missing reference fields on an alert are handled without crashing.
    bare = _alert("bare", linked_event_ids=None, linked_evidence_ids=None, linked_facility_ids=None,
                  impact_id=None, assessment_snapshot_id=None, trigger_rules=None)
    assert similarity.reference_sets(bare) == {k: [] for k in similarity.REF_KEYS}
    other = _alert("other")
    pair = similarity.evaluate_pair(bare, other, _existing())
    assert pair is not None and pair["matching_signals"] == ["SAME_ENTERPRISE"]
    assert pair["correlation_reasons"][0]["signal"] == "SAME_ENTERPRISE"


def test_cross_enterprise_reference_validation(client):
    # Event exists but belongs to another enterprise: cannot validate a reference for E-ONE.
    _seed(events=["ev-foreign"], entity="E-TWO")
    _save(
        _alert("v1", entity_id="E-ONE", linked_event_ids=["ev-foreign"]),
        _alert("v2", entity_id="E-ONE", linked_event_ids=["ev-foreign"]),
    )
    body = _get(client, "v1").json()
    item = body["related_alerts"][0]
    assert item["matching_signals"] == ["SAME_ENTERPRISE"] and item["shared_reference_count"] == 0


# ---------------------------------------------------------------------------------------------
# Deterministic ordering, pagination and limits
# ---------------------------------------------------------------------------------------------
def test_deterministic_ordering_limit_truncation_and_graph_subset(client):
    _seed(events=["ev-1", "ev-2"], evidence=["evd-1"], rules=["rule-1"])
    _save(
        _alert("s", linked_event_ids=["ev-1", "ev-2"], linked_evidence_ids=["evd-1"],
               trigger_rules=[{"rule_id": "rule-1", "rule_type": "IMPACT_LEVEL"}]),
        _alert("c-strong2", created_at=T0 - 5 * H, linked_event_ids=["ev-1", "ev-2"], linked_evidence_ids=["evd-1"]),
        _alert("c-newer", created_at=T0 - 0.5 * H, linked_event_ids=["ev-1"]),
        _alert("c-old-a", created_at=T0 - 3 * H, linked_event_ids=["ev-1"]),
        _alert("c-old-b", created_at=T0 - 3 * H, linked_event_ids=["ev-1"]),
        _alert("c-moderate", created_at=T0 - 4 * H, trigger_rules=[{"rule_id": "rule-1", "rule_type": "IMPACT_LEVEL"}]),
        _alert("c-context", created_at=T0 - 6 * H),
    )
    body = _get(client, "s").json()
    assert body["total"] == 6 and body["returned"] == 6 and body["truncated"] is False
    assert [i["alert_id"] for i in body["related_alerts"]] == [
        "c-strong2", "c-newer", "c-old-a", "c-old-b", "c-moderate", "c-context",
    ]
    assert [i["match_classification"] for i in body["related_alerts"]] == [
        "STRONG", "STRONG", "STRONG", "STRONG", "MODERATE", "CONTEXTUAL",
    ]
    assert body["classification_counts"] == {"STRONG": 4, "MODERATE": 1, "CONTEXTUAL": 1}
    assert body["signal_counts"]["EVENT_MATCH"] == 4 and body["signal_counts"]["EVIDENCE_MATCH"] == 1
    assert body["signal_counts"]["SAME_TRIGGER_RULE"] == 1 and body["signal_counts"]["SAME_ENTERPRISE"] == 6

    # Repeated call returns identical ordering (deterministic).
    body2 = _get(client, "s").json()
    assert [i["alert_id"] for i in body2["related_alerts"]] == [i["alert_id"] for i in body["related_alerts"]]
    assert [e["id"] for e in body2["graph"]["edges"]] == [e["id"] for e in body["graph"]["edges"]]

    # Limit truncates deterministically; graph/edges only describe returned related alerts.
    limited = _get(client, "s", limit=2).json()
    assert limited["limit"] == 2 and limited["total"] == 6 and limited["returned"] == 2 and limited["truncated"] is True
    assert [i["alert_id"] for i in limited["related_alerts"]] == ["c-strong2", "c-newer"]
    assert limited["graph"]["node_count"] == 3
    assert {n["alert_id"] for n in limited["graph"]["nodes"]} == {"s", "c-strong2", "c-newer"}
    assert {e["target_alert_id"] for e in limited["graph"]["edges"]} == {"c-strong2", "c-newer"}
    assert all(e["source_alert_id"] == "s" for e in limited["graph"]["edges"])
    # c-strong2: EVENT+EVIDENCE+ENTERPRISE (3), c-newer: EVENT+ENTERPRISE (2) = 5 real edges.
    assert limited["graph"]["edge_count"] == 5
    assert limited["classification_counts"] == {"STRONG": 2, "MODERATE": 0, "CONTEXTUAL": 0}

    # Pure helper: candidate input order does not change deterministic output.
    db = SessionLocal()
    try:
        src = db.query(A6Alert).filter(A6Alert.alert_id == "s").first()
        candidates = db.query(A6Alert).filter(A6Alert.entity_id == DEFAULT_ENTITY, A6Alert.alert_id != "s").all()
        existing = _existing(event_ids={"ev-1", "ev-2"}, evidence_ids={"evd-1"}, trigger_rule_ids={"rule-1"})
        forward = [i["alert_id"] for i in similarity.build_similarity_items(src, candidates, existing)]
        reverse = [i["alert_id"] for i in similarity.build_similarity_items(src, list(reversed(candidates)), existing)]
    finally:
        db.close()
    assert forward == reverse == ["c-strong2", "c-newer", "c-old-a", "c-old-b", "c-moderate", "c-context"]


# ---------------------------------------------------------------------------------------------
# Explainability / no causal claims
# ---------------------------------------------------------------------------------------------
def test_correlation_reasons_are_explainable_and_neutral(client):
    _seed(events=["ev-e"], evidence=["evd-e"], facilities=["fac-e"], impacts=["imp-e"], rules=["rule-e"])
    _save(
        _alert("n1", linked_event_ids=["ev-e"], linked_evidence_ids=["evd-e"], linked_facility_ids=["fac-e"],
               impact_id="imp-e", assessment_snapshot_id="snap-n1", trigger_rules=[{"rule_id": "rule-e", "rule_type": "IMPACT_LEVEL"}]),
        _alert("n2", linked_event_ids=["ev-e"], linked_evidence_ids=["evd-e"], linked_facility_ids=["fac-e"],
               impact_id="imp-e", assessment_snapshot_id="snap-n2", trigger_rules=[{"rule_id": "rule-e", "rule_type": "IMPACT_LEVEL"}]),
    )
    item = _get(client, "n1").json()["related_alerts"][0]
    signals = item["matching_signals"]
    reasons = item["correlation_reasons"]
    assert [r["signal"] for r in reasons] == signals
    for reason in reasons:
        assert reason["signal"] in signals
        assert len(reason["references"]) == reason["reference_count"] >= 1
        assert all(ref["ref_type"] and ref["ref_id"] for ref in reason["references"])
        assert isinstance(reason["message"], str) and reason["message"]
        msg = reason["message"].lower()
        for forbidden in ("caused", "causes", "cause of", "led to", "leads to", "resulted in", "because of", "due to"):
            assert forbidden not in msg, reason["message"]
        if reason["signal"] == "SAME_ENTERPRISE":
            assert reason["classification"] == "CONTEXTUAL"
        else:
            assert reason["classification"] == "DIRECT"
    # Every direct reason's references are traceable in shared_references.
    assert item["shared_references"]["event_ids"] == ["ev-e"]
    assert item["shared_references"]["evidence_ids"] == ["evd-e"]
    assert item["shared_references"]["facility_ids"] == ["fac-e"]
    assert item["shared_references"]["impact_ids"] == ["imp-e"]
    assert item["shared_references"]["trigger_rule_ids"] == ["rule-e"]
    assert item["shared_reference_count"] == 5


# ---------------------------------------------------------------------------------------------
# API errors, validation and read-only behaviour
# ---------------------------------------------------------------------------------------------
def test_missing_source_alert_and_invalid_query_parameters(client):
    r = _get(client, "does-not-exist")
    assert r.status_code == 404 and "alert not found" in r.json()["detail"].lower()

    _save(_alert("ok"))
    assert _get(client, "ok", limit=0).status_code == 422
    assert _get(client, "ok", limit=201).status_code == 422
    assert _get(client, "ok", limit=-5).status_code == 422
    assert _get(client, "ok", limit="abc").status_code == 422
    assert _get(client, "ok", limit=1).status_code == 200
    assert _get(client, "ok", limit=200).status_code == 200
    assert _get(client, "ok", include_contextual_matches="notabool").status_code == 422
    # Custom endpoint no longer conflicts with existing alert detail/history routes.
    assert client.get("/api/agent6/alerts/ok").status_code == 200
    assert client.get("/api/agent6/alerts/ok/history").status_code == 200


def test_read_only_behaviour_and_existing_alert_api_compatibility(client):
    _seed(events=["ev-ro"])
    _save(
        _alert("ro1", linked_event_ids=["ev-ro"], status="NEW"),
        _alert("ro2", linked_event_ids=["ev-ro"], status="RESOLVED", summary="resolved alert"),
    )

    def counts():
        db = SessionLocal()
        try:
            return (
                db.query(A6Alert).count(), db.query(A6AlertEvent).count(), db.query(A6AlertRule).count(),
                db.query(A6CreditFacility).count(), db.query(A6ImpactAssessment).count(),
                db.query(CorporateRiskEvent).count(), db.query(Evidence).count(),
            )
        finally:
            db.close()

    before = counts()
    detail_before = client.get("/api/agent6/alerts/ro1").json()
    body = _get(client, "ro1").json()
    assert body["total"] == 1 and body["related_alerts"][0]["alert_id"] == "ro2"
    assert body["related_alerts"][0]["status"] == "RESOLVED"
    assert counts() == before  # no rows inserted/updated/deleted by similarity requests

    detail_after = client.get("/api/agent6/alerts/ro1").json()
    assert detail_after == detail_before
    # Existing detail fields and legacy related alerts remain present and unchanged.
    assert "related_alerts" in detail_after and detail_after["related_alerts"] == []
    assert detail_after["related_alert_ids"] == []
    assert detail_after["alert_id"] == "ro1" and detail_after["status"] == "NEW"
    assert detail_after["linked_event_ids"] == ["ev-ro"]
    # Existing list endpoint unchanged.
    lst = client.get("/api/agent6/alerts", params={"entity_id": DEFAULT_ENTITY})
    assert lst.status_code == 200 and lst.json()["total"] == 2
    assert {a["alert_id"] for a in lst.json()["items"]} == {"ro1", "ro2"}


def test_evidence_validation_requires_entity_scoped_event(client):
    # Evidence ID exists but is attached to another enterprise's event -> not valid for E-ISO2.
    _seed(evidence=["evd-foreign"], entity="E-OTHER2")
    _save(
        _alert("w1", entity_id="E-ISO2", linked_evidence_ids=["evd-foreign"]),
        _alert("w2", entity_id="E-ISO2", linked_evidence_ids=["evd-foreign"]),
    )
    item = _get(client, "w1").json()["related_alerts"][0]
    assert item["matching_signals"] == ["SAME_ENTERPRISE"] and item["shared_reference_count"] == 0
