"""Phase 13B — Evidence-to-Risk Intelligence tests (claims, graph, quality, gaps, audit trail, grounding)."""
from __future__ import annotations

import pytest

from app.agents.agent5.services.dimensions import DIMENSION_KEYS
from app.agents.agent5.services.evidence_intelligence import parse_verification_notes, classify_source_type

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}
D = {"financial_risk": None, "legal_regulatory_risk": 30.0, "reputation_risk": None,
     "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None}


def _event(client, event_id, entity_id, event_type="lawsuit"):
    r = client.post("/api/corporate/events", json=[{
        "event_id": event_id, "entity_id": entity_id, "event_type": event_type,
        "event_time": "2026-02-01T00:00:00Z", "description": f"Reported {event_type} for {entity_id}", "evidence_ids": [],
    }])
    assert r.status_code == 200, r.text


def _evidence(client, evidence_id, event_id, status, *, url="https://news.test/a", notes=None, published="2026-02-01T00:00:00Z", reliability=0.8, contradiction_group_id=None):
    body = {
        "evidence_id": evidence_id, "event_id": event_id, "source_url": url, "verification_status": status,
        "source_reliability": reliability, "published_at": published, "verification_notes": notes,
    }
    if contradiction_group_id:
        body["contradiction_group_id"] = contradiction_group_id
    r = client.post("/api/corporate/evidence", json=[body])
    assert r.status_code == 200, r.text


def _assess(client, entity_id, dims=None):
    r = client.post(f"/api/corporate/entities/{entity_id}/assess", json={"weights": W_EQUAL, "dimension_scores": dims or D})
    assert r.status_code == 200, r.text
    return r.json()


def _snapshots(client, entity_id):
    return client.get(f"/api/corporate/entities/{entity_id}/risk-changes").json()["snapshots"]


# --- helpers -------------------------------------------------------------------
def test_parse_verification_notes_and_source_type():
    p = parse_verification_notes("source=CNBC Business; independent_sources=CNBC Business,MarketWatch Top Stories; reprint=False; cluster=mon-cluster-abc")
    assert p["source"] == "CNBC Business"
    assert p["independent_sources"] == ["CNBC Business", "MarketWatch Top Stories"]
    assert p["reprint"] is False and p["cluster"] == "mon-cluster-abc"
    assert parse_verification_notes(None)["independent_sources"] is None
    assert classify_source_type("PR Newswire", "https://www.prnewswire.com/news/x.html", "REAL")[0] == "PRESS_RELEASE_WIRE"
    assert classify_source_type("CNBC Business", "https://www.cnbc.com/x", "REAL")[0] == "NEWS_OUTLET"
    assert classify_source_type("HypoWire A", "https://hypothetical.example/a", "HYPOTHETICAL")[0] == "HYPOTHETICAL_SCENARIO_SOURCE"
    assert classify_source_type("X", None, "REAL")[0] == "UNKNOWN"


# --- claim verification rules -----------------------------------------------------
def test_claim_verification_supported_requires_independent_corroboration(client):
    eid = "E-CLAIM-SUP"
    _event(client, "evt-sup", eid)
    _evidence(client, "evid-sup-1", "evt-sup", "verified", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _evidence(client, "evid-sup-2", "evt-sup", "verified", notes="source=Wire B; independent_sources=Wire B; reprint=False")
    _assess(client, eid)
    claims = client.get(f"/api/corporate/entities/{eid}/claims").json()["claims"]
    assert len(claims) == 1
    c = claims[0]
    assert c["verification_status"] == "SUPPORTED"
    assert c["supporting_evidence_ids"] == ["evid-sup-1", "evid-sup-2"]
    assert c["contradicting_evidence_ids"] == []
    assert c["independence"]["status"] == "CONFIRMED_MULTIPLE_INDEPENDENT_SOURCES"
    assert sorted(s.lower() for s in c["independence"]["verified_sources"]) == ["wire a", "wire b"]
    assert "R3_VERIFIED_EVIDENCE_PRESENT" in c["rules_applied"] and "R4_INDEPENDENT_CORROBORATION_CONFIRMED" in c["rules_applied"]
    assert c["claim_id"].startswith("claim-") and c["related_event_ids"] == ["evt-sup"]
    assert "involved in litigation" in c["claim_text"]


def test_claim_partially_supported_and_not_treating_partial_or_single_source_as_verified(client):
    eid = "E-CLAIM-PART"
    _event(client, "evt-part", eid)
    _evidence(client, "evid-part-1", "evt-part", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid)
    c = client.get(f"/api/corporate/entities/{eid}/claims").json()["claims"][0]
    assert c["verification_status"] == "PARTIALLY_SUPPORTED"
    assert "R6_PARTIALLY_SUPPORTED_EVIDENCE_ONLY" in c["rules_applied"]
    assert "not treated as verified" in c["verification_explanation"]

    # two verified evidence rows from the SAME independent source are not independent corroboration
    eid2 = "E-CLAIM-DUP"
    _event(client, "evt-dup", eid2)
    _evidence(client, "evid-dup-1", "evt-dup", "verified", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _evidence(client, "evid-dup-2", "evt-dup", "verified", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid2)
    c2 = client.get(f"/api/corporate/entities/{eid2}/claims").json()["claims"][0]
    assert c2["verification_status"] == "PARTIALLY_SUPPORTED"
    assert "R5_VERIFIED_BUT_SINGLE_INDEPENDENT_SOURCE" in c2["rules_applied"]
    assert c2["independence"]["status"] == "SINGLE_SOURCE"
    q = client.get(f"/api/corporate/entities/{eid2}/evidence-quality").json()
    assert q["summary"]["conflicts"]["duplicate_source_corroboration_risks"] == 1
    assert any(x["type"] == "DUPLICATE_SOURCE_CORROBORATION_RISK" for x in q["conflicts"])

    # verified evidence without independence metadata -> independence UNKNOWN -> Partially Supported
    eid3 = "E-CLAIM-UNK"
    _event(client, "evt-unk", eid3)
    _evidence(client, "evid-unk-1", "evt-unk", "verified", notes=None)
    _assess(client, eid3)
    c3 = client.get(f"/api/corporate/entities/{eid3}/claims").json()["claims"][0]
    assert c3["verification_status"] == "PARTIALLY_SUPPORTED"
    assert "R5_VERIFIED_BUT_INDEPENDENCE_UNKNOWN" in c3["rules_applied"]
    assert c3["independence"]["status"] == "UNKNOWN_OR_UNCONFIRMED"


def test_claim_pending_contradicted_insufficient(client):
    # pending only -> Pending Verification (not supported)
    eid = "E-CLAIM-PEND"
    _event(client, "evt-pend", eid)
    _evidence(client, "evid-pend-1", "evt-pend", "pending", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid)
    c = client.get(f"/api/corporate/entities/{eid}/claims").json()["claims"][0]
    assert c["verification_status"] == "PENDING_VERIFICATION"
    assert c["supporting_evidence_ids"] == [] and c["pending_evidence_ids"] == ["evid-pend-1"]
    assert "R2_EVIDENCE_NOT_YET_VERIFIED" in c["rules_applied"]

    # supporting + contradicting -> Contradicted
    eid2 = "E-CLAIM-CONTRA"
    _event(client, "evt-contra", eid2, "regulatory_investigation")
    _evidence(client, "evid-contra-1", "evt-contra", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _evidence(client, "evid-contra-2", "evt-contra", "contradicted", notes="source=Wire C; independent_sources=Wire C; reprint=False", contradiction_group_id="grp-1")
    _assess(client, eid2)
    c2 = client.get(f"/api/corporate/entities/{eid2}/claims").json()["claims"][0]
    assert c2["verification_status"] == "CONTRADICTED"
    assert c2["contradicting_evidence_ids"] == ["evid-contra-2"]
    assert c2["supporting_evidence_ids"] == ["evid-contra-1"]
    assert "R1_CONTRADICTING_EVIDENCE_PRESENT" in c2["rules_applied"] and "R1B_BOTH_SUPPORT_AND_CONTRADICTION" in c2["rules_applied"]

    # event without any evidence -> Insufficient Evidence
    eid3 = "E-CLAIM-INSUF"
    _event(client, "evt-insuf", eid3, "data_breach")
    _assess(client, eid3)
    c3 = client.get(f"/api/corporate/entities/{eid3}/claims").json()["claims"][0]
    assert c3["verification_status"] == "INSUFFICIENT_EVIDENCE"
    assert c3["supporting_evidence_ids"] == [] and c3["rules_applied"] == ["R0_NO_EVIDENCE_LINKED"]
    assert c3["related_dimension"] == "cyber_network_risk"


def test_claim_detail_endpoint(client):
    eid = "E-CLAIM-DETAIL"
    _event(client, "evt-detail", eid)
    _evidence(client, "evid-detail-1", "evt-detail", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid)
    claim = client.get(f"/api/corporate/entities/{eid}/claims").json()["claims"][0]
    detail = client.get(f"/api/corporate/entities/{eid}/claims/{claim['claim_id']}").json()
    assert detail["claim_id"] == claim["claim_id"]
    assert detail["evidence"][0]["evidence_id"] == "evid-detail-1"
    assert detail["source_details"][0]["source_name"] == "Wire A"
    assert detail["assessment"]["snapshot_id"] == _snapshots(client, eid)[-1]["snapshot_id"]
    assert client.get(f"/api/corporate/entities/{eid}/claims/claim-doesnotexist").status_code == 404
    assert client.get("/api/corporate/entities/NOPE/claims").status_code == 404


# --- provenance graph ----------------------------------------------------------------
def test_graph_nodes_edges_and_real_relations(client):
    eid = "E-GRAPH"
    _event(client, "evt-g1", eid)
    _evidence(client, "evid-g1", "evt-g1", "verified", url="https://www.prnewswire.com/news/g1.html", notes="source=PR Newswire; independent_sources=PR Newswire,Wire B; reprint=False")
    _event(client, "evt-g2", eid, "fraudulent_transaction")
    _evidence(client, "evid-g2", "evt-g2", "contradicted", url="https://www.cnbc.com/g2", notes="source=CNBC Business; independent_sources=CNBC Business; reprint=False")
    _event(client, "evt-g3", eid, "ransomware_attack")  # event without evidence
    _assess(client, eid, {**D, "transaction_risk": 15.0, "cyber_network_risk": 10.0})
    snap = _snapshots(client, eid)[-1]
    g = client.get(f"/api/corporate/entities/{eid}/evidence-graph").json()
    assert g["assessment"]["snapshot_id"] == snap["snapshot_id"]
    assert g["context_status"] == "RECORDED_CONTEXT" and g["evidence_state_basis"] == "RECORDED_CONTEXT"
    kinds = {}
    for n in g["nodes"]:
        kinds.setdefault(n["kind"], []).append(n)
    assert len(kinds["assessment"]) == 1 and kinds["assessment"][0]["data_id"] == snap["snapshot_id"]
    assert len(kinds["dimension"]) == 6
    assert all(n["data_id"] in DIMENSION_KEYS for n in kinds["dimension"])
    assert {n["data_id"] for n in kinds["event"]} == {"evt-g1", "evt-g2", "evt-g3"}
    assert {n["data_id"] for n in kinds["evidence"]} == {"evid-g1", "evid-g2"}
    assert len(kinds["source"]) == 2
    assert {n["data"]["source_type"] for n in kinds["source"]} == {"PRESS_RELEASE_WIRE", "NEWS_OUTLET"}
    assert len(kinds["driver"]) == 3  # legal, transaction, cyber (have score or events)
    node_ids = {n["id"] for n in g["nodes"]}
    for e in g["edges"]:
        assert e["source"] in node_ids and e["target"] in node_ids  # no dangling / fabricated edges
        assert e["data"]["basis"] and e["data"]["tier"] in ("OBSERVED", "INFERRED")
    rels = {}
    for e in g["edges"]:
        rels.setdefault(e["relation"], []).append(e)
    assert len(rels["ASSESSES_DIMENSION"]) == 6
    assert len(rels["HAS_RISK_DRIVER"]) == 3
    assert {e["target"].split(":", 1)[1] for e in rels["ATTRIBUTED_EVENT"]} == {"evt-g1", "evt-g2", "evt-g3"}
    assert all(e["data"]["tier"] == "INFERRED" for e in rels["ATTRIBUTED_EVENT"])
    assert rels["SUPPORTED_BY"][0]["target"] == "evidence:evid-g1" and rels["SUPPORTED_BY"][0]["data"]["evidence_status"] == "verified"
    assert rels["CONTRADICTED_BY"][0]["target"] == "evidence:evid-g2"
    assert len(rels["FROM_SOURCE"]) == 2
    # event without evidence has no evidence edge (no fabricated link)
    assert not any(e["source"] == "event:evt-g3" and e["relation"] in ("SUPPORTED_BY", "CONTRADICTED_BY", "PENDING_EVIDENCE") for e in g["edges"])
    # dimension data sanity: legal score 30 with effective weight 0.5 (2 available dims) -> contribution 15
    legal = next(n for n in kinds["dimension"] if n["data_id"] == "legal_regulatory_risk")["data"]
    assert legal["dimension_score"] == 30.0 and legal["weighted_contribution"] == 10.0 and legal["availability"] == "available"  # 3 available dims -> ew 1/3
    fin = next(n for n in kinds["dimension"] if n["data_id"] == "financial_risk")["data"]
    assert fin["availability"] == "unavailable" and fin["weighted_contribution"] is None
    # claims summary in graph
    assert len(g["claims"]) == 3
    assert {c["verification_status"] for c in g["claims"]} == {"SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"}


def test_graph_filters(client):
    eid = "E-GRAPH-F"
    _event(client, "evt-f1", eid)
    _evidence(client, "evid-f1", "evt-f1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B")
    _event(client, "evt-f2", eid, "fraudulent_transaction")
    _evidence(client, "evid-f2", "evt-f2", "partially_supported", notes="source=Wire A; independent_sources=Wire A")
    _assess(client, eid, {**D, "transaction_risk": 15.0})
    claims = client.get(f"/api/corporate/entities/{eid}/claims").json()["claims"]
    cid = claims[0]["claim_id"]

    # dimension filter
    g_dim = client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"dimension": "transaction_risk"}).json()
    assert {n["data_id"] for n in g_dim["nodes"] if n["kind"] == "dimension"} == {"transaction_risk"}
    assert {n["data_id"] for n in g_dim["nodes"] if n["kind"] == "event"} == {"evt-f2"}
    assert {n["data_id"] for n in g_dim["nodes"] if n["kind"] == "evidence"} == {"evid-f2"}
    assert g_dim["applied_filters"]["dimension"] == "transaction_risk"

    # evidence status filter: only verified evidence + its event remain
    g_ver = client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"evidence_status": "verified"}).json()
    ev_nodes = [n for n in g_ver["nodes"] if n["kind"] == "evidence"]
    assert [n["data_id"] for n in ev_nodes] == ["evid-f1"]
    assert {n["data_id"] for n in g_ver["nodes"] if n["kind"] == "event"} == {"evt-f1"}
    assert g_ver["counts"]["nodes"] == len(g_ver["nodes"])

    # contradicted filter yields no evidence/events but keeps assessment + dimensions
    g_con = client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"evidence_status": "contradicted"}).json()
    assert not [n for n in g_con["nodes"] if n["kind"] in ("evidence", "event", "source")]

    # claim focus: subgraph only for that claim's chain
    g_claim = client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"claim_id": cid}).json()
    claim = next(c for c in claims if c["claim_id"] == cid)
    assert {n["data_id"] for n in g_claim["nodes"] if n["kind"] == "event"} == set(claim["related_event_ids"])
    ev_ids = set(claim["supporting_evidence_ids"] + claim["contradicting_evidence_ids"] + claim["pending_evidence_ids"])
    assert {n["data_id"] for n in g_claim["nodes"] if n["kind"] == "evidence"} == ev_ids
    assert g_claim["applied_filters"]["claim_id"] == cid

    # validation
    assert client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"dimension": "nope"}).status_code == 422
    assert client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"evidence_status": "nope"}).status_code == 422
    assert client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"claim_id": "claim-nope"}).status_code == 422
    assert client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"assessment_id": "snap-nope"}).status_code == 422
    assert client.get("/api/corporate/entities/NOPE/evidence-graph").status_code == 404


def test_recorded_context_keeps_status_at_assessment_time(client):
    """Evidence status shown for an assessment is the status recorded at that assessment, not the current row."""
    eid = "E-REC-CTX"
    _event(client, "evt-ctx", eid)
    _evidence(client, "evid-ctx", "evt-ctx", "pending", notes="source=Wire A; independent_sources=Wire A")
    _assess(client, eid)
    s1 = _snapshots(client, eid)[-1]["snapshot_id"]
    # later, the evidence row is upgraded (simulated re-verification) and a new assessment is recorded
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import Evidence
    with SessionLocal() as db:
        row = db.query(Evidence).filter(Evidence.evidence_id == "evid-ctx").first()
        row.verification_status = "verified"
        db.commit()
    _assess(client, eid)
    s2 = _snapshots(client, eid)[-1]["snapshot_id"]

    g1 = client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"assessment_id": s1}).json()
    ev1 = next(n for n in g1["nodes"] if n["kind"] == "evidence")["data"]
    assert ev1["verification_status"] == "pending" and ev1["status_basis"] == "RECORDED_CONTEXT"
    g2 = client.get(f"/api/corporate/entities/{eid}/evidence-graph", params={"assessment_id": s2}).json()
    ev2 = next(n for n in g2["nodes"] if n["kind"] == "evidence")["data"]
    assert ev2["verification_status"] == "verified"

    # claims per assessment also reflect the recorded status
    c1 = client.get(f"/api/corporate/entities/{eid}/claims", params={"assessment_id": s1}).json()["claims"][0]
    c2 = client.get(f"/api/corporate/entities/{eid}/claims", params={"assessment_id": s2}).json()["claims"][0]
    assert c1["verification_status"] == "PENDING_VERIFICATION"
    assert c2["verification_status"] == "PARTIALLY_SUPPORTED"


# --- audit trail ------------------------------------------------------------------------
def test_audit_trail_recorded_context_and_not_included_events(client):
    eid = "E-AUDIT"
    _event(client, "evt-a1", eid)
    _evidence(client, "evid-a1", "evt-a1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B")
    _evidence(client, "evid-a2", "evt-a1", "contradicted", notes="source=Wire C; independent_sources=Wire C")
    a = _assess(client, eid)
    s1 = _snapshots(client, eid)[-1]["snapshot_id"]
    # a later event is not part of the earlier assessment's audit trail
    _event(client, "evt-a2", eid, "data_breach")
    _assess(client, eid, {**D, "cyber_network_risk": 5.0})

    trails = client.get(f"/api/corporate/entities/{eid}/audit-trails").json()
    assert trails["recorded_count"] == 2 and trails["legacy_count"] == 0
    trail = client.get(f"/api/corporate/entities/{eid}/audit-trail/{s1}").json()
    assert trail["context_status"] == "RECORDED_CONTEXT"
    assert trail["assessment"]["snapshot_id"] == s1
    assert [e["event_id"] for e in trail["events_included"]] == ["evt-a1"]
    assert [e["event_id"] for e in trail["events_not_included"]] == ["evt-a2"]
    ev = {e["evidence_id"]: e for e in trail["evidence_included"]}
    assert ev["evid-a1"]["status_at_assessment"] == "verified" and ev["evid-a1"]["role_at_assessment"] == "SUPPORTING"
    assert ev["evid-a2"]["status_at_assessment"] == "contradicted" and ev["evid-a2"]["role_at_assessment"] == "CONTRADICTING"
    assert trail["supporting_evidence_ids"] == ["evid-a1"] and trail["contradicting_evidence_ids"] == ["evid-a2"]
    assert trail["summary"]["events_included"] == 1 and trail["summary"]["supporting_evidence"] == 1
    assert any(d["relation"] == "EVENT_TO_DIMENSION" and d["tier"] == "INFERRED" for d in trail["derived_relations"])
    assert any("PENDING_APPROVAL" in u for u in trail["unavailable_information"])
    assert client.get(f"/api/corporate/entities/{eid}/audit-trail/snap-nope").status_code == 422
    assert client.get("/api/corporate/entities/NOPE/audit-trails").json()["trails"] == []


def test_legacy_snapshot_audit_trail_and_gap(client):
    """A snapshot without a recorded context is LEGACY: status at assessment time is NOT inferred from current rows."""
    eid = "E-LEGACY"
    _event(client, "evt-leg", eid)
    _evidence(client, "evid-leg", "evt-leg", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B")
    _assess(client, eid)
    s1 = _snapshots(client, eid)[-1]["snapshot_id"]
    # simulate a pre-Phase-13A snapshot by removing its recorded context row
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import AssessmentContextSnapshot
    with SessionLocal() as db:
        db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == s1).delete()
        db.commit()

    trails = client.get(f"/api/corporate/entities/{eid}/audit-trails").json()
    assert trails["recorded_count"] == 0 and trails["legacy_count"] == 1
    assert trails["trails"][0]["context_status"] == "LEGACY_CONTEXT_UNAVAILABLE"
    trail = client.get(f"/api/corporate/entities/{eid}/audit-trail/{s1}").json()
    assert trail["context_status"] == "LEGACY_CONTEXT_UNAVAILABLE"
    assert "LEGACY" in trail["context_status_label"] and "HISTORICAL CONTEXT UNAVAILABLE" in trail["context_status_label"]
    assert trail["supporting_evidence_ids"] is None and trail["contradicting_evidence_ids"] is None
    rec = trail["evidence_included"][0]
    assert rec["status_at_assessment"] is None and rec["role_at_assessment"] is None
    assert rec["status_basis"] == "NOT_RECORDED_LEGACY"
    assert rec["presence_basis"] == "CREATION_TIMESTAMP_RECONSTRUCTED_INFERRED"
    assert rec["current_recorded_status"] == "verified"  # separate reference column only
    assert "not the historical status" in rec["note"]
    assert trail["events_basis"] == "TIME_WINDOW_RECONSTRUCTED"
    assert any("LEGACY_CONTEXT_UNAVAILABLE" in u for u in trail["unavailable_information"])

    gaps = client.get(f"/api/corporate/entities/{eid}/evidence-gaps").json()
    assert any(g["gap_type"] == "LEGACY_SNAPSHOT_NO_CONTEXT" and s1 in g["related_snapshot_ids"] for g in gaps["gaps"])
    # scope for claims/graph on a legacy snapshot is explicitly labelled CURRENT_RECORDED_STATE
    claims = client.get(f"/api/corporate/entities/{eid}/claims").json()
    assert claims["context_status"] == "LEGACY_CONTEXT_UNAVAILABLE"
    assert claims["evidence_state_basis"] == "CURRENT_RECORDED_STATE"
    assert all(any("LEGACY snapshot" in lim for lim in c["limitations"]) for c in claims["claims"])


# --- evidence quality ------------------------------------------------------------------------
def test_evidence_quality_metrics_and_basis(client):
    eid = "E-QUAL"
    _event(client, "evt-q1", eid)
    _event(client, "evt-q2", eid, "negative_media")
    _evidence(client, "evid-q1", "evt-q1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False", published="2024-01-01T00:00:00Z")
    _evidence(client, "evid-q2", "evt-q2", "contradicted", notes="source=Wire C; independent_sources=Wire C; reprint=True", published="2026-01-15T00:00:00Z", contradiction_group_id="grp-q")
    _assess(client, eid)
    q = client.get(f"/api/corporate/entities/{eid}/evidence-quality").json()
    assert q["context_status"] == "RECORDED_CONTEXT"
    by = {e["evidence_id"]: e for e in q["evidence"]}
    e1, e2 = by["evid-q1"], by["evid-q2"]
    assert e1["traceability"]["status"] == "FULLY_TRACEABLE"
    assert e1["independence"]["status"] == "MULTIPLE_INDEPENDENT_SOURCES"
    assert e1["independence"]["independent_sources"] == ["Wire A", "Wire B"]
    assert e1["temporal"]["older_than_window_system_rule"] is True
    assert "OLDER_THAN_WINDOW_SYSTEM_RULE" in e1["temporal"]["flags"]
    assert e1["temporal"]["age_days_at_reference"] > 365
    assert e1["support"]["verification_status"] == "verified"
    assert e1["source_reliability"]["display"] == 0.8
    assert e2["independence"]["status"] == "REPRINT_DETECTED"
    assert e2["temporal"]["older_than_window_system_rule"] is False
    assert e2["conflict"]["is_contradicted"] is True and e2["conflict"]["contradiction_group_id"] == "grp-q"
    assert q["summary"]["evidence_count"] == 2
    assert q["summary"]["support"]["verified"] == 1 and q["summary"]["support"]["contradicted"] == 1
    assert q["summary"]["temporal"]["older_than_window_system_rule"] == 1
    assert q["summary"]["independence"]["multiple_independent_sources"] == 1
    assert q["summary"]["independence"]["reprint_detected"] == 1
    assert any(c["type"] == "REPRINT_DETECTED" for c in q["conflicts"])
    assert q["temporal_rule"]["label"] == "SYSTEM_ANALYSIS_RULE" and q["temporal_rule"]["window_days"] == 365
    assert any("does not change the evidence-confidence formula" in n for n in q["methodology_notes"])


def test_evidence_quality_missing_url_and_unknown_reliability(client, monkeypatch):
    eid = "E-QUAL-MISS"
    _event(client, "evt-qm", eid)
    _evidence(client, "evid-qm", "evt-qm", "partially_supported", url="https://news.test/x", notes=None)
    _assess(client, eid)
    # The ingest contract (EvidenceInput) requires a non-empty source_url, so an evidence view without URL
    # is exercised at the unit level by patching the scope returned to the quality/gap analysis.
    from app.agents.agent5.services.evidence_intelligence import EvidenceIntelligenceService as EIS
    orig_scope = EIS._scope

    def patched_scope(self, snapshot):
        scope = orig_scope(self, snapshot)
        for ev in scope["evidence"]:
            if ev["evidence_id"] == "evid-qm":
                ev["source_url"] = ""
                ev["source_name"] = None
                ev["source_id"] = None
        return scope

    monkeypatch.setattr(EIS, "_scope", patched_scope)
    q = client.get(f"/api/corporate/entities/{eid}/evidence-quality").json()
    e = q["evidence"][0]
    assert e["traceability"]["has_source_url"] is False
    assert e["traceability"]["has_source_name"] is False
    assert e["traceability"]["status"] == "NOT_TRACEABLE"  # only published_at is present
    assert e["independence"]["status"] == "UNKNOWN"
    assert e["independence"]["independent_sources"] is None
    assert e["source_reliability"]["display"] == 0.8  # recorded value still shown with basis
    gaps = client.get(f"/api/corporate/entities/{eid}/evidence-gaps").json()
    types = {g["gap_type"] for g in gaps["gaps"]}
    assert "EVIDENCE_MISSING_SOURCE_URL" in types and "INDEPENDENCE_UNKNOWN" in types


def test_evidence_quality_composite_index_is_labelled_system_index(client):
    eid = "E-QUAL-IDX"
    _event(client, "evt-qi1", eid)
    _evidence(client, "evid-qi1", "evt-qi1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False", published="2026-02-01T00:00:00Z")
    _evidence(client, "evid-qi2", "evt-qi1", "partially_supported", notes="source=Wire C; independent_sources=Wire C; reprint=False", published="2026-02-01T00:00:00Z")
    _assess(client, eid)
    q = client.get(f"/api/corporate/entities/{eid}/evidence-quality").json()
    by = {e["evidence_id"]: e for e in q["evidence"]}
    i1, i2 = by["evid-qi1"]["quality_index"], by["evid-qi2"]["quality_index"]
    assert i1["label"] == "SYSTEM_INDEX_NOT_APPROVED_METHODOLOGY" and i1["scale"] == "0-100"
    assert set(i1["components"]) == {"traceability", "independence", "temporal"}
    assert i1["components"]["traceability"]["score"] == 1.0 and i1["components"]["independence"]["score"] == 1.0
    assert i2["components"]["independence"]["score"] == 0.5
    assert 0 <= i2["value"] <= i1["value"] <= 100
    assert q["summary"]["quality_index"]["system_index"] is True
    assert q["summary"]["quality_index"]["weights"] == {"traceability": 0.40, "independence": 0.35, "temporal": 0.25}
    assert q["summary"]["quality_index"]["mean"] == round((i1["value"] + i2["value"]) / 2, 1)
    assert "SYSTEM_INDEX" in q["summary"]["quality_index"]["label"]
    # the composite index does not change the stored evidence confidence snapshot
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import AssessmentSnapshot
    with SessionLocal() as db:
        snap = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == eid).order_by(AssessmentSnapshot.id.desc()).first()
        conf_before = dict(snap.evidence_confidence_snapshot)
    client.get(f"/api/corporate/entities/{eid}/evidence-quality").json()
    with SessionLocal() as db:
        snap = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == eid).order_by(AssessmentSnapshot.id.desc()).first()
        assert dict(snap.evidence_confidence_snapshot) == conf_before


# --- gaps ------------------------------------------------------------------------------------
def test_gap_detection_types_grouping_and_severity(client):
    eid = "E-GAPS"
    _event(client, "evt-gap-1", eid)  # legal, partially supported single source
    _evidence(client, "evid-gap-1", "evt-gap-1", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _event(client, "evt-gap-2", eid, "data_breach")  # cyber, pending only
    _evidence(client, "evid-gap-2", "evt-gap-2", "pending", notes="source=Wire B; independent_sources=Wire B")
    _event(client, "evt-gap-3", eid, "negative_media")  # reputation, no evidence at all
    _assess(client, eid, {"financial_risk": None, "legal_regulatory_risk": 15.0, "reputation_risk": None,
                          "operational_risk": None, "transaction_risk": None, "cyber_network_risk": 5.0})
    data = client.get(f"/api/corporate/entities/{eid}/evidence-gaps").json()
    gaps = data["gaps"]
    types = [g["gap_type"] for g in gaps]
    assert "HIGH_RISK_DIMENSION_NO_SUPPORT" in types  # financial_risk: no score, no events
    assert "EVENT_WITHOUT_EVIDENCE" in types
    assert "CLAIM_NO_VERIFIED_SUPPORT" in types
    assert "KEY_RISK_EVIDENCE_UNCONFIRMED" in types
    assert "SINGLE_SOURCE_DEPENDENCE" in types
    assert "LEGACY_SNAPSHOT_NO_CONTEXT" not in types  # recorded context
    for g in gaps:
        assert g["gap_id"].startswith("gap-")
        assert g["severity"] in ("DESCRIPTIVE_HIGH", "DESCRIPTIVE_MEDIUM", "DESCRIPTIVE_LOW")
        assert g["detection_reason"] and g["missing_information"] and g["recommended_verification_action"]
    fin = [g for g in gaps if g["gap_type"] == "HIGH_RISK_DIMENSION_NO_SUPPORT" and g["related_dimension"] == "financial_risk"]
    assert fin and fin[0]["severity"] == "DESCRIPTIVE_HIGH"
    ev_wo = next(g for g in gaps if g["gap_type"] == "EVENT_WITHOUT_EVIDENCE")
    assert ev_wo["related_event_ids"] == ["evt-gap-3"] and ev_wo["related_dimension"] == "reputation_risk"
    assert "reputation_risk" in data["by_dimension"] and data["by_dimension"]["reputation_risk"]
    assert "financial_risk" in data["by_dimension"] and data["by_dimension"]["financial_risk"]
    assert "DESCRIPTIVE" in data["severity_note"] and "NOT a risk level" in data["severity_note"]
    assert data["summary"]["total"] == len(gaps)
    assert [g["rank"] for g in gaps] == list(range(1, len(gaps) + 1))


def test_gap_unresolved_contradiction_and_pending(client):
    eid = "E-GAPS-2"
    _event(client, "evt-c", eid)
    _evidence(client, "evid-c1", "evt-c", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B")
    _evidence(client, "evid-c2", "evt-c", "contradicted", notes="source=Wire C; independent_sources=Wire C")
    _assess(client, eid)
    gaps = client.get(f"/api/corporate/entities/{eid}/evidence-gaps").json()["gaps"]
    contra = next(g for g in gaps if g["gap_type"] == "UNRESOLVED_CONTRADICTION")
    assert contra["severity"] == "DESCRIPTIVE_HIGH"
    assert set(contra["related_evidence_ids"]) == {"evid-c1", "evid-c2"}
    assert contra["related_dimension"] == "legal_regulatory_risk"


# --- AI evidence explanation + grounding ---------------------------------------------------------
class _FakeEvidenceLLM:
    def __init__(self, *, summary="ok", cite=None, drop_citations=False):
        self.summary = summary
        self.cite = cite
        self.drop_citations = drop_citations

    async def generate_evidence_explanation(self, context):
        from app.agents.agent5.schemas.evidence_intelligence import EvidenceExplanation
        allowed = context["allowed_ids"]
        citations = {k: list(v)[:1] for k, v in allowed.items()} if self.drop_citations else {k: [] for k in allowed}
        return EvidenceExplanation(
            claim_summary=self.summary or f"Summary for assessment {context['assessment']['snapshot_id']} with {context['counts']['claims']} claim(s).",
            chain_of_evidence=[f"See {self.cite}"] if self.cite else [],
            evidence_interpretation=[], source_independence=[], evidence_gaps_summary=[], open_verification_questions=[],
            citations=citations,
        )


def test_explain_rule_based_grounded(client):
    eid = "E-EXPL"
    _event(client, "evt-ex1", eid)
    _evidence(client, "evid-ex1", "evt-ex1", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid)
    res = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={}).json()
    assert res["generation_mode"] == "RULE_BASED_GROUNDED"
    assert res["grounding"]["valid"] is True
    assert all(c["passed"] for c in res["grounding"]["checks"])
    exp = res["explanation"]
    text = " ".join([exp["claim_summary"]] + exp["chain_of_evidence"] + exp["evidence_interpretation"])
    assert "evid-ex1" in text and "evt-ex1" in text
    assert "Partially Supported" in exp["claim_summary"] or "partially supported" in exp["claim_summary"].lower()
    assert res["citations"]["evidence_ids"] == ["evid-ex1"]
    assert res["citations"]["assessment_ids"]
    assert res["citations"]["claim_ids"]
    # claim-scoped explain only contains that claim's identifiers
    claim = client.get(f"/api/corporate/entities/{eid}/claims").json()["claims"][0]
    scoped = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={"claim_id": claim["claim_id"]}).json()
    assert scoped["claim_id"] == claim["claim_id"] and scoped["grounding"]["valid"] is True
    assert scoped["citations"]["claim_ids"] == [claim["claim_id"]]
    assert client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={"claim_id": "claim-nope"}).status_code == 404


def test_explain_llm_grounding_checks_and_fallbacks(client, monkeypatch):
    import app.agents.agent5.routes as corp_routes
    eid = "E-EXPL-LLM"
    _event(client, "evt-l1", eid)
    _evidence(client, "evid-l1", "evt-l1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B")
    _event(client, "evt-l2", eid, "fraudulent_transaction")
    _evidence(client, "evid-l2", "evt-l2", "pending", notes="source=Wire C; independent_sources=Wire C")
    _assess(client, eid, {**D, "transaction_risk": 5.0})
    claims = client.get(f"/api/corporate/entities/{eid}/claims").json()["claims"]
    claim1 = next(c for c in claims if c["related_event_ids"] == ["evt-l1"])

    # valid LLM output → AI_GENERATED
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvidenceLLM(summary="Grounded summary for assessment.", cite="evt-l1"))
    ok = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={}).json()
    assert ok["generation_mode"] == "AI_GENERATED" and ok["grounding"]["valid"] is True

    # invented identifier → rejected, fallback
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvidenceLLM(summary="ok", cite="evid-invented-999"))
    bad_id = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={}).json()
    assert bad_id["generation_mode"] == "RULE_BASED_FALLBACK"
    assert "evid-invented-999" in bad_id["rejected_citations"]
    assert bad_id["grounding"]["valid"] is True  # the returned fallback is grounded

    # ungrounded number → rejected, fallback
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvidenceLLM(summary="The risk score is 99.99 and everything is fine."))
    bad_num = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={}).json()
    assert bad_num["generation_mode"] == "RULE_BASED_FALLBACK"
    assert "99.99" in bad_num["rejected_numbers"]

    # identifier of the same entity but outside the claim scope → rejected for claim-scoped explain
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvidenceLLM(summary="ok", cite="evid-l2"))
    out_scope = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={"claim_id": claim1["claim_id"]}).json()
    assert out_scope["generation_mode"] == "RULE_BASED_FALLBACK"
    assert "evid-l2" in out_scope["rejected_citations"]

    # identifier from another entity → rejected
    other = "E-EXPL-OTHER"
    _event(client, "evt-other", other)
    _evidence(client, "evid-other", "evt-other", "verified", notes="source=Wire Z; independent_sources=Wire Z")
    _assess(client, other)
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvidenceLLM(summary="ok", cite="evid-other"))
    bad_entity = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={}).json()
    assert bad_entity["generation_mode"] == "RULE_BASED_FALLBACK"
    assert "evid-other" in bad_entity["rejected_citations"]
    # entity-B explain with its own id is grounded
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvidenceLLM(summary="ok", cite="evid-other"))
    good_other = client.post(f"/api/corporate/entities/{other}/evidence-explain", json={}).json()
    assert good_other["generation_mode"] == "AI_GENERATED"

    # LLM exception → fallback
    class _Boom:
        async def generate_evidence_explanation(self, context):
            raise RuntimeError("timeout")
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _Boom())
    failed = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={}).json()
    assert failed["generation_mode"] == "RULE_BASED_FALLBACK" and failed["grounding"]["valid"] is True


def test_explain_legacy_scope_mentions_legacy(client):
    eid = "E-EXPL-LEG"
    _event(client, "evt-leg2", eid)
    _evidence(client, "evid-leg2", "evt-leg2", "partially_supported", notes="source=Wire A; independent_sources=Wire A")
    _assess(client, eid)
    s1 = _snapshots(client, eid)[-1]["snapshot_id"]
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import AssessmentContextSnapshot
    with SessionLocal() as db:
        db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == s1).delete()
        db.commit()
    res = client.post(f"/api/corporate/entities/{eid}/evidence-explain", json={}).json()
    assert res["context_status"] == "LEGACY_CONTEXT_UNAVAILABLE"
    assert res["evidence_state_basis"] == "CURRENT_RECORDED_STATE"
    assert res["generation_mode"] == "RULE_BASED_GROUNDED" and res["grounding"]["valid"] is True
    assert "legacy" in res["explanation"]["claim_summary"].lower()
