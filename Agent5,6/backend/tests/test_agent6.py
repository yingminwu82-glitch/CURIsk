"""Agent 6 — Impact & Alert tests (business flows across the seven modules)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.agents.agent5.services.dimensions import DIMENSION_KEYS

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}
TODAY = datetime.now(timezone.utc).date()


def dims(**kw):
    out = {k: None for k in DIMENSION_KEYS}
    out.update(kw)
    return out


def _event(client, event_id, entity_id, event_type="lawsuit", dimension_id=None, description=None, event_time="2026-12-10T09:00:00Z"):
    body = {"event_id": event_id, "entity_id": entity_id, "event_type": event_type, "event_time": event_time,
            "description": description or f"[TEST] {event_type} for {entity_id}", "evidence_ids": []}
    if dimension_id:
        body["dimension_id"] = dimension_id
    r = client.post("/api/corporate/events", json=[body])
    assert r.status_code == 200, r.text


def _evidence(client, evidence_id, event_id, status, notes=None, published="2026-12-10T10:00:00Z", reliability=0.8, verified_at=None, contradiction_group_id=None):
    body = {"evidence_id": evidence_id, "event_id": event_id, "source_url": f"https://hypothetical.example/{evidence_id}",
            "verification_status": status, "source_reliability": reliability, "published_at": published,
            "verified_at": verified_at, "contradiction_group_id": contradiction_group_id,
            "verification_notes": notes}
    r = client.post("/api/corporate/evidence", json=[body])
    assert r.status_code == 200, r.text


def _assess(client, entity_id, d):
    r = client.post(f"/api/corporate/entities/{entity_id}/assess", json={"weights": W_EQUAL, "dimension_scores": d})
    assert r.status_code == 200, r.text
    return r.json()


def _impact(client, entity_id, expect=201):
    r = client.post(f"/api/agent6/entities/{entity_id}/impact-assessments", json={})
    assert r.status_code == expect, r.text
    return r.json() if expect == 201 else r


def _relationship_full(client, entity_id):
    r = client.put(f"/api/agent6/entities/{entity_id}/relationship", json={
        "relationship_manager": "RM One", "segment": "Corporate Banking", "industry": "Aerospace & Defense",
        "monitoring_objective": "Monitor credit risk of the test relationship.",
        "business_context": "Test recorded relationship context.", "relationship_since": "2021-03-01",
        "related_parties": ["Related Party A", "Related Party B"], "notes": "test relationship",
    })
    assert r.status_code == 200, r.text
    return r.json()


def _facility(client, entity_id, **kw):
    r = client.post(f"/api/agent6/entities/{entity_id}/facilities", json=kw)
    assert r.status_code == 201, r.text
    return r.json()


def _tx(client, entity_id, **kw):
    r = client.post(f"/api/agent6/entities/{entity_id}/transactions", json=kw)
    assert r.status_code == 201, r.text
    return r.json()


def _seed_full(client, entity_id="E-A6-FULL", *, maturity_days=20, dims_map=None):
    """Event/evidence/assessment + recorded banking relationship, facilities and transaction relationships."""
    _event(client, "ev-1", entity_id, "lawsuit", "legal_regulatory_risk")
    _event(client, "ev-2", entity_id, "regulatory_investigation", "legal_regulatory_risk")
    _event(client, "ev-3", entity_id, "financial_distress", "financial_risk")
    _evidence(client, "evd-1", "ev-1", "verified", "source=Wire A; independent_sources=Wire A,Wire B; reprint=False", verified_at="2026-12-10T12:00:00Z")
    _evidence(client, "evd-2", "ev-2", "verified", "source=Wire C; independent_sources=Wire C,Wire D; reprint=False", verified_at="2026-12-12T12:00:00Z")
    _evidence(client, "evd-3", "ev-3", "partially_supported", "source=Wire E; independent_sources=Wire E; reprint=False", published="2026-12-15T10:00:00Z")
    a = _assess(client, entity_id, dims_map or dims(financial_risk=66.0, legal_regulatory_risk=78.0, reputation_risk=55.0, operational_risk=40.0, transaction_risk=30.0, cyber_network_risk=35.0))
    _relationship_full(client, entity_id)
    f1 = _facility(client, entity_id, facility_type="TERM_LOAN", limit_amount=10000, outstanding_amount=8000, currency="USD",
                   maturity_date=(TODAY + timedelta(days=maturity_days)).isoformat(), next_payment_date=(TODAY + timedelta(days=7)).isoformat(),
                   next_payment_amount=250, repayment_frequency="QUARTERLY", collateral_value=2000, collateral_description="property pledge",
                   guarantee_value=500, guarantor="Related Party A", status="ACTIVE")
    f2 = _facility(client, entity_id, facility_type="REVOLVING_CREDIT", limit_amount=3000, outstanding_amount=1500, currency="USD",
                   maturity_date=(TODAY + timedelta(days=300)).isoformat(), next_payment_date=(TODAY + timedelta(days=45)).isoformat(),
                   next_payment_amount=60, repayment_frequency="MONTHLY", status="ACTIVE")
    t1 = _tx(client, entity_id, relationship_type="PAYMENTS_AND_SETTLEMENTS", criticality="HIGH", monthly_volume=2000, currency="USD")
    t2 = _tx(client, entity_id, relationship_type="TRADE_FINANCE", criticality="MEDIUM", monthly_volume=500, currency="USD")
    return {"assessment": a, "facility_ids": [f1["facility_id"], f2["facility_id"]], "tx_ids": [t1["relationship_id"], t2["relationship_id"]]}


def _history(client, entity_id):
    r = client.get(f"/api/corporate/entities/{entity_id}/history")
    assert r.status_code == 200, r.text
    return r.json()


def _overview(client, entity_id=None):
    r = client.get("/api/agent6/overview", params=({"entity_id": entity_id} if entity_id else {}))
    assert r.status_code == 200, r.text
    return r.json()


# =====================================================================================================
# Module 1 — relationship & exposure context; missing data never invented
# =====================================================================================================
def test_missing_banking_data_is_reported_not_invented(client):
    eid = "E-A6-EMPTY"
    _event(client, "ee-1", eid, "lawsuit", "legal_regulatory_risk")
    _evidence(client, "eed-1", "ee-1", "verified", "source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _assess(client, eid, dims(legal_regulatory_risk=60.0))

    r = client.get(f"/api/agent6/entities/{eid}/relationship")
    assert r.status_code == 200
    ctx = r.json()
    assert ctx["relationship"] is None and ctx["facilities"] == [] and ctx["transaction_relationships"] == []
    exp = ctx["exposure"]
    assert exp["basis"] == "NOT_RECORDED" and exp["actual_outstanding_exposure"] is None and exp["total_credit_limit"] is None
    assert exp["total_collateral_value"] is None and exp["total_guarantee_value"] is None and exp["nearest_maturity_date"] is None
    assert ctx["completeness"]["score"] == 0.0 and ctx["completeness"]["not_recorded"] == len(ctx["completeness"]["checks"])
    assert len(ctx["data_gaps"]) >= 8 and any("relationship profile" in g.lower() for g in ctx["data_gaps"])
    assert any("No active credit facilities" in g for g in ctx["data_gaps"])

    # impact assessment requires Agent 5 assessment; for an entity without snapshot -> 422 (nothing fabricated)
    r = client.post("/api/agent6/entities/E-A6-NO-SNAPSHOT/impact-assessments", json={})
    assert r.status_code == 422 and "No Agent 5 assessment snapshot" in r.json()["detail"]

    # with an Agent 5 snapshot but no banking data: every bank-impact finding is UNKNOWN with explicit gaps
    imp = _impact(client, eid)
    assert imp["overall_impact_level"] == "UNKNOWN" and imp["overall_time_horizon"] == "UNKNOWN" and imp["overall_confidence"] == "UNKNOWN"
    assert {f["category"]: f["impact_level"] for f in imp["findings"]} == {
        "CREDIT_IMPACT": "UNKNOWN", "REPAYMENT_RISK": "UNKNOWN", "BANKING_RELATIONSHIP_IMPACT": "UNKNOWN", "TRANSACTION_IMPACT": "UNKNOWN",
        "COLLATERAL_AND_GUARANTEE_IMPACT": "UNKNOWN", "REGULATORY_COMPLIANCE_IMPACT": "UNKNOWN", "DIRECT_IMPACT": "UNKNOWN", "INDIRECT_IMPACT": "UNKNOWN",
    }
    assert len(imp["evidence_gaps"]) >= 5
    assert imp["agent5_reference"]["risk_score"] == 60.0 and imp["agent5_reference"]["snapshot_id"] == _history(client, eid)[-1]["snapshot_id"]
    # general data-gap recommendation only (no fabricated exposure actions)
    cats = {a["category"] for a in imp["recommended_actions"]}
    assert "GENERAL" in cats and not ({"CREDIT_REVIEW", "REPAYMENT_EXPOSURE_REVIEW", "COLLATERAL_REVIEW"} & cats)


def test_exposure_context_totals_completeness_and_recorded_data_crud(client):
    eid = "E-A6-EXPO"
    _assess(client, eid, dims(legal_regulatory_risk=40.0))
    ctx = client.get(f"/api/agent6/entities/{eid}/relationship").json()
    assert ctx["relationship"] is None and ctx["exposure"]["basis"] == "NOT_RECORDED"

    ctx = _relationship_full(client, eid)
    assert ctx["relationship"]["relationship_manager"] == "RM One" and ctx["relationship"]["related_parties"] == ["Related Party A", "Related Party B"]
    check = {c["key"]: c["status"] for c in ctx["completeness"]["checks"]}
    assert check["relationship_profile"] == "RECORDED" and check["credit_facilities"] == "NOT_RECORDED"

    f1 = _facility(client, eid, facility_type="TERM_LOAN", limit_amount=1000, outstanding_amount=600, currency="usd",
                   maturity_date=(TODAY + timedelta(days=90)).isoformat(), next_payment_date=(TODAY + timedelta(days=10)).isoformat(),
                   next_payment_amount=50, repayment_frequency="QUARTERLY", collateral_value=200, guarantee_value=100, guarantor="G")
    assert f1["facility_id"].startswith("a6fac-") and f1["currency"] == "USD" and f1["undrawn_amount"] == 400
    f2 = _facility(client, eid, facility_type="REVOLVING_CREDIT", limit_amount=500, outstanding_amount=400, currency="USD",
                   maturity_date=(TODAY + timedelta(days=200)).isoformat(), next_payment_date=(TODAY + timedelta(days=30)).isoformat())
    assert f2["undrawn_amount"] == 100

    ctx = client.get(f"/api/agent6/entities/{eid}/relationship").json()
    exp = ctx["exposure"]
    assert exp["actual_outstanding_exposure"] == 1000 and exp["total_credit_limit"] == 1500 and exp["total_undrawn"] == 500
    assert exp["total_collateral_value"] == 200 and exp["total_guarantee_value"] == 100
    assert exp["collateral_guarantee_coverage_ratio"] == 0.3 and exp["unsecured_outstanding_estimate"] == 700
    assert exp["nearest_maturity_date"] == (TODAY + timedelta(days=90)).isoformat() and exp["next_payment"]["facility_id"] == f1["facility_id"]
    assert exp["next_payment"]["amount"] == 50
    check = {c["key"]: c["status"] for c in ctx["completeness"]["checks"]}
    assert check["transaction_relationships"] == "NOT_RECORDED" and check["outstanding_amounts"] == "RECORDED" and ctx["completeness"]["score"] == pytest.approx(7 / 8, abs=0.01)

    # partial data -> PARTIAL check + explicit gap, never silently zero
    r = client.patch(f"/api/agent6/facilities/{f2['facility_id']}", json={"outstanding_amount": None})
    assert r.status_code == 200 and r.json()["outstanding_amount"] is None
    ctx = client.get(f"/api/agent6/entities/{eid}/relationship").json()
    check = {c["key"]: c["status"] for c in ctx["completeness"]["checks"]}
    assert check["outstanding_amounts"] == "PARTIAL" and ctx["exposure"]["actual_outstanding_exposure"] == 600
    assert any("outstanding" in g.lower() for g in ctx["data_gaps"])
    # invalid values / unknown ids
    assert client.patch(f"/api/agent6/facilities/{f2['facility_id']}", json={"status": "BOGUS"}).status_code == 422
    assert client.patch("/api/agent6/facilities/a6fac-nope", json={"status": "CLOSED"}).status_code == 404
    assert client.post(f"/api/agent6/entities/{eid}/facilities", json={"facility_type": "TERM_LOAN", "outstanding_amount": -5}).status_code == 422
    assert client.post(f"/api/agent6/entities/{eid}/facilities", json={"facility_type": "TERM_LOAN", "maturity_date": "not-a-date"}).status_code == 422

    # restore the recorded outstanding amount before the completeness check
    assert client.patch(f"/api/agent6/facilities/{f2['facility_id']}", json={"outstanding_amount": 400}).status_code == 200
    # transaction relationship recorded -> completeness complete
    t = _tx(client, eid, relationship_type="PAYMENTS_AND_SETTLEMENTS", criticality="HIGH", monthly_volume=1000, currency="USD")
    ctx = client.get(f"/api/agent6/entities/{eid}/relationship").json()
    assert ctx["completeness"]["score"] == 1.0 and ctx["data_gaps"] == []
    assert client.post(f"/api/agent6/entities/{eid}/transactions", json={"relationship_type": "CASH_MANAGEMENT", "criticality": "BOGUS"}).status_code == 422
    assert client.delete(f"/api/agent6/transactions/{t['relationship_id']}").status_code == 200
    assert client.delete(f"/api/agent6/transactions/{t['relationship_id']}").status_code == 404
    assert client.delete(f"/api/agent6/facilities/{f2['facility_id']}").status_code == 200
    ctx = client.get(f"/api/agent6/entities/{eid}/relationship").json()
    assert len(ctx["facilities"]) == 1 and ctx["exposure"]["actual_outstanding_exposure"] == 600


# =====================================================================================================
# Module 2 & 5 — impact assessment findings, evidence links, independence, recommended actions
# =====================================================================================================
def test_impact_assessment_findings_links_actions_and_agent5_independence(client):
    eid = "E-A6-IMPACT"
    _seed_full(client, eid, maturity_days=20)
    hist_before = _history(client, eid)
    snap = hist_before[-1]
    assert snap["risk_score"] == 50.67
    assert snap["risk_level"] == "PENDING_APPROVAL"

    imp = _impact(client, eid)
    assert imp["impact_id"].startswith("impact-") and imp["data_nature"] == "REAL"
    ref = imp["agent5_reference"]
    assert ref["snapshot_id"] == snap["snapshot_id"] and ref["risk_score"] == 50.67 and ref["risk_level"] == "PENDING_APPROVAL"
    assert ref["dimension_scores"]["legal_regulatory_risk"] == 78.0 and ref["evidence_confidence"]["confidence_score"] is not None
    assert imp["inputs_basis"]["confidence_basis"] and imp["inputs_basis"]["exposure_completeness_score"] == 1.0

    # Agent 6 overall assessment is its own (independent) assessment: CRITICAL despite Agent 5 risk score 50.67 / risk_level PENDING_APPROVAL
    assert imp["overall_impact_level"] == "CRITICAL" and imp["overall_time_horizon"] == "SHORT_TERM" and imp["overall_confidence"] == "HIGH"
    assert "independent of Agent 5" in imp["summary"] and "Agent 5 remains the authoritative" in imp["independence_note"]

    findings = {f["category"]: f for f in imp["findings"]}
    assert set(findings) == {"CREDIT_IMPACT", "REPAYMENT_RISK", "BANKING_RELATIONSHIP_IMPACT", "TRANSACTION_IMPACT",
                             "COLLATERAL_AND_GUARANTEE_IMPACT", "REGULATORY_COMPLIANCE_IMPACT", "DIRECT_IMPACT", "INDIRECT_IMPACT"}
    assert findings["CREDIT_IMPACT"]["impact_level"] == "CRITICAL" and findings["CREDIT_IMPACT"]["time_horizon"] == "SHORT_TERM"
    assert findings["REPAYMENT_RISK"]["impact_level"] == "HIGH" and findings["REPAYMENT_RISK"]["time_horizon"] == "SHORT_TERM"
    assert findings["BANKING_RELATIONSHIP_IMPACT"]["impact_level"] == "HIGH"
    assert findings["TRANSACTION_IMPACT"]["impact_level"] == "HIGH" and findings["TRANSACTION_IMPACT"]["time_horizon"] == "SHORT_TERM"
    assert findings["COLLATERAL_AND_GUARANTEE_IMPACT"]["impact_level"] == "CRITICAL"
    assert findings["REGULATORY_COMPLIANCE_IMPACT"]["impact_level"] == "CRITICAL"
    assert findings["DIRECT_IMPACT"]["impact_level"] == "CRITICAL" and findings["DIRECT_IMPACT"]["time_horizon"] == "SHORT_TERM"
    assert findings["INDIRECT_IMPACT"]["impact_level"] == "MEDIUM" and findings["INDIRECT_IMPACT"]["finding_tier"] == "INFERRED"
    assert findings["INDIRECT_IMPACT"]["assumptions"] and any("INFERRED" in a for a in findings["INDIRECT_IMPACT"]["assumptions"])

    # every finding is linked to evidence / events / snapshot / recorded exposure or lists explicit assumptions
    for f in imp["findings"]:
        assert f["rationale"] and f["linked_evidence"]
        refs = f["linked_evidence"]
        assert any(r["ref_type"] == "ASSESSMENT_SNAPSHOT" and r["ref_id"] == snap["snapshot_id"] and r["tier"] == "OBSERVED" for r in refs)
        assert any(r["tier"] in ("OBSERVED", "DERIVED", "INFERRED") for r in refs)
    legal_refs = findings["REGULATORY_COMPLIANCE_IMPACT"]["linked_evidence"]
    assert {"ref_type": "EVENT", "ref_id": "ev-1", "tier": "OBSERVED", "note": "lawsuit · dimension legal_regulatory_risk"} in legal_refs
    assert any(r["ref_type"] == "EVENT" and r["ref_id"] == "ev-2" for r in legal_refs)
    assert any(r["ref_type"] == "EVIDENCE" and r["ref_id"] == "evd-1" for r in legal_refs)
    assert any(r["ref_type"] == "FACILITY" and r["tier"] == "OBSERVED" for r in findings["CREDIT_IMPACT"]["linked_evidence"])
    assert any("not revalued" in a for a in findings["COLLATERAL_AND_GUARANTEE_IMPACT"]["assumptions"])
    assert findings["CREDIT_IMPACT"]["data_gaps"] == [] and imp["evidence_gaps"] == []

    # recommended actions (Module 5): advisory only, reasoned, linked, with deadlines
    actions = imp["recommended_actions"]
    cats = {a["category"] for a in actions}
    assert {"CREDIT_REVIEW", "REPAYMENT_EXPOSURE_REVIEW", "RELATIONSHIP_MANAGER_GUIDANCE", "ENHANCED_MONITORING", "COLLATERAL_REVIEW", "ESCALATION"} <= cats
    fids = {f["finding_id"] for f in imp["findings"]}
    for a in actions:
        assert a["action_id"].startswith("act-") and a["advisory_only"] is True and "does not execute credit decisions" in a["autonomy_note"]
        assert a["rationale"] and a["owner_role"] and a["priority"] in ("HIGH", "MEDIUM", "LOW")
        assert a["suggested_deadline_days"] >= 1 and a["suggested_deadline"] >= TODAY.isoformat()
        assert set(a["linked_finding_ids"]) <= fids
    credit_action = next(a for a in actions if a["category"] == "CREDIT_REVIEW")
    assert "CREDIT_IMPACT" in credit_action["rationale"] or "f-credit-impact" in credit_action["linked_finding_ids"]
    assert credit_action["suggested_deadline_days"] == 3 and credit_action["owner_role"] == "Credit Risk"
    esc = next(a for a in actions if a["category"] == "ESCALATION")
    assert esc["suggested_deadline_days"] == 1 and esc["priority"] == "HIGH"

    # list / get / cross-entity validation
    lst = client.get("/api/agent6/impact-assessments", params={"entity_id": eid}).json()
    assert lst["total"] == 1 and lst["items"][0]["impact_id"] == imp["impact_id"]
    assert client.get(f"/api/agent6/impact-assessments/{imp['impact_id']}").status_code == 200
    assert client.get("/api/agent6/impact-assessments/impact-nope").status_code == 404
    r = client.post(f"/api/agent6/entities/{eid}/impact-assessments", json={"assessment_snapshot_id": "snap-nope"})
    assert r.status_code == 404
    r = client.post(f"/api/agent6/entities/{eid}/impact-assessments", json={"assessment_snapshot_id": "snap-nope"})
    assert r.status_code == 404

    # Agent 5 records are untouched by Agent 6 (read-only boundary)
    assert _history(client, eid) == hist_before


# =====================================================================================================
# Module 3 — exposure & scenario analysis
# =====================================================================================================
def test_scenarios_actual_vs_potentially_affected_vs_estimated_loss_sensitivity(client):
    eid = "E-A6-SCEN"
    _seed_full(client, eid, maturity_days=20)
    hist_before = _history(client, eid)

    # no loss_rate -> estimated loss is NOT calculated
    r = client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "Base threshold 40", "scenario_type": "BASE", "dimension_threshold": 40, "affected_fraction": 1.0, "thresholds": [70, 80, 90]})
    assert r.status_code == 201, r.text
    s1 = r.json()
    assert s1["scenario_id"].startswith("scen-") and s1["data_nature"] == "REAL"
    assert s1["actual_outstanding_exposure"] == 9500 and s1["potentially_affected_exposure"] == 9500
    assert s1["estimated_loss"] is None and s1["estimated_loss_calculated"] is False and "NOT CALCULATED: no loss_rate" in s1["estimated_loss_basis"]
    assert s1["labels"] == {"actual_outstanding_exposure": "RECORDED", "potentially_affected_exposure": "DERIVED", "estimated_loss": "NOT_CALCULATED"}
    mapping = {m["facility_id"]: m for m in s1["exposure_mapping"]}
    assert len(mapping) == 2 and all(m["affected"] is True for m in mapping.values())
    m0 = next(iter(mapping.values()))
    assert m0["mapped_dimensions"] and m0["max_dimension_score"] == 78.0 and m0["dimension_scores"]["legal_regulatory_risk"] == 78.0
    assert s1["concentration"]["top_facility_share"] == round(8000 / 9500, 4)
    assert s1["concentration"]["hhi"] == round((8000 / 9500) ** 2 + (1500 / 9500) ** 2, 4)
    # sensitivity: threshold 70 -> both affected (78 >= 70); 80/90 -> none
    sens = {x["dimension_threshold"]: x for x in s1["sensitivity"]}
    assert sens[70]["potentially_affected_exposure"] == 9500 and sens[80]["potentially_affected_exposure"] == 0.0 and sens[90]["potentially_affected_exposure"] == 0.0
    assert sens[80]["affected_facilities"] == 0 and sens[80]["estimated_loss"] is None and s1["score_shock_comparison"] is None

    # explicit loss_rate (ASSUMPTION input) + affected_fraction 0.5
    r = client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "Downside", "scenario_type": "DOWNSIDE", "dimension_threshold": 40, "affected_fraction": 0.5, "loss_rate": 0.2, "thresholds": [70, 80, 90]})
    assert r.status_code == 201, r.text
    s2 = r.json()
    assert s2["potentially_affected_exposure"] == 4750 and s2["estimated_loss"] == 950.0 and s2["estimated_loss_calculated"] is True
    assert "ASSUMPTION" in s2["estimated_loss_basis"] and "loss_rate 0.2" in s2["estimated_loss_basis"]
    assert s2["labels"]["estimated_loss"] == "ASSUMPTION_BASED"
    sens2 = {x["dimension_threshold"]: x for x in s2["sensitivity"]}
    assert sens2[70]["potentially_affected_exposure"] == 4750 and sens2[70]["estimated_loss"] == 950.0
    assert sens2[80]["potentially_affected_exposure"] == 0.0 and sens2[80]["estimated_loss"] == 0.0

    # score shock: modifies only the scenario computation (HYPOTHETICAL sensitivity assumption), Agent 5 snapshot untouched
    r = client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "Shock +10", "scenario_type": "HYPOTHETICAL", "dimension_threshold": 80, "score_shock": 10})
    assert r.status_code == 201, r.text
    s3 = r.json()
    assert s3["dimension_scores_used"]["legal_regulatory_risk"] == 88.0 and s3["dimension_scores_used"]["financial_risk"] == 76.0
    assert s3["potentially_affected_exposure"] == 9500  # 88 >= 80 now
    assert s3["score_shock_comparison"]["potentially_affected_exposure_without_shock"] == 0.0 and s3["score_shock_comparison"]["delta"] == 9500
    assert s3["score_shock_comparison"]["tier"] == "HYPOTHETICAL_SENSITIVITY_ASSUMPTION"
    assert any("Score shock" in g for g in s3["data_gaps"])
    assert _history(client, eid) == hist_before

    # validation
    assert client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "", "scenario_type": "BASE"}).status_code == 422
    assert client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "x", "scenario_type": "NOPE"}).status_code == 422
    assert client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "x", "loss_rate": 1.5}).status_code == 422
    assert client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "x", "dimension_threshold": 101}).status_code == 422
    assert client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "x", "impact_id": "impact-nope"}).status_code == 404

    # stateless sensitivity preview
    r = client.post(f"/api/agent6/entities/{eid}/scenarios/sensitivity", json={"dimension_threshold": 40, "loss_rate": 0.1, "thresholds": [40, 80]})
    assert r.status_code == 200 and len(r.json()["sensitivity"]) == 2 and r.json()["sensitivity"][1]["potentially_affected_exposure"] == 0.0

    # scenario listing + comparison + delete
    lst = client.get(f"/api/agent6/entities/{eid}/scenarios").json()
    assert lst["total"] == 3 and len(lst["comparison"]) == 3
    comp = {c["name"]: c for c in lst["comparison"]}
    assert comp["Base threshold 40"]["estimated_loss"] is None and comp["Downside"]["estimated_loss"] == 950.0
    assert client.get(f"/api/agent6/scenarios/{s1['scenario_id']}").status_code == 200
    assert client.delete(f"/api/agent6/scenarios/{s3['scenario_id']}").status_code == 200 and client.get(f"/api/agent6/scenarios/{s3['scenario_id']}").status_code == 404


def test_scenarios_missing_and_multi_currency_exposure_are_unavailable_not_invented(client):
    # entity with no recorded facilities
    eid = "E-A6-NOFAC"
    _event(client, "nf-1", eid, "lawsuit", "legal_regulatory_risk")
    _assess(client, eid, dims(legal_regulatory_risk=55.0))
    s = client.post(f"/api/agent6/entities/{eid}/scenarios", json={"name": "No exposure", "scenario_type": "BASE", "loss_rate": 0.5}).json()
    assert s["actual_outstanding_exposure"] is None and s["potentially_affected_exposure"] is None and s["estimated_loss"] is None
    assert s["labels"]["estimated_loss"] == "NOT_CALCULATED" and any("No active credit facility" in g for g in s["data_gaps"])
    assert s["concentration"] is None and s["exposure_mapping"] == []

    # entity without any Agent 5 snapshot: exposure still shown, mapping unavailable with explicit gap
    eid2 = "E-A6-NOSNAP-SCEN"
    _relationship_full(client, eid2)
    _facility(client, eid2, facility_type="TERM_LOAN", limit_amount=100, outstanding_amount=80, currency="USD", maturity_date=(TODAY + timedelta(days=30)).isoformat())
    s2 = client.post(f"/api/agent6/entities/{eid2}/scenarios", json={"name": "No snapshot"}).json()
    assert s2["snapshot_id"] is None and s2["actual_outstanding_exposure"] == 80
    assert s2["potentially_affected_exposure"] is None and any("No Agent 5 assessment snapshot" in g for g in s2["data_gaps"])
    assert s2["exposure_mapping"][0]["affected"] is None

    # multi-currency facilities: no single total is summed without FX rates
    eid3 = "E-A6-FX"
    _assess(client, eid3, dims(legal_regulatory_risk=45.0))
    _facility(client, eid3, facility_type="TERM_LOAN", limit_amount=1000, outstanding_amount=600, currency="USD", maturity_date=(TODAY + timedelta(days=60)).isoformat())
    _facility(client, eid3, facility_type="TERM_LOAN", limit_amount=1000, outstanding_amount=600, currency="EUR", maturity_date=(TODAY + timedelta(days=60)).isoformat())
    ctx = client.get(f"/api/agent6/entities/{eid3}/relationship").json()
    assert ctx["exposure"]["multi_currency"] is True and ctx["exposure"]["currencies"] == ["EUR", "USD"]
    assert ctx["exposure"]["actual_outstanding_exposure"] is None and any("multiple currencies" in g for g in ctx["data_gaps"])
    s3 = client.post(f"/api/agent6/entities/{eid3}/scenarios", json={"name": "FX"}).json()
    assert s3["multi_currency"] is True and s3["actual_outstanding_exposure"] is None and s3["potentially_affected_exposure"] is None and s3["estimated_loss"] is None
    assert s3["by_currency"]["USD"]["actual_outstanding_exposure"] == 600 and s3["by_currency"]["EUR"]["actual_outstanding_exposure"] == 600


# =====================================================================================================
# Module 4 & 7 — alert prioritisation, rules, dedup, correlation, lifecycle, escalation
# =====================================================================================================
def _find_alert(client, entity_id, rule_type):
    items = client.get("/api/agent6/alerts", params={"entity_id": entity_id}).json()["items"]
    for a in items:
        if any(t.get("rule_type") == rule_type for t in a["trigger_rules"]):
            return a
    raise AssertionError(f"no alert for rule type {rule_type}")


def test_alert_evaluation_priority_dedup_correlation_and_lifecycle(client):
    eid = "E-A6-OPS"
    low_dims = dims(financial_risk=25.0, legal_regulatory_risk=35.0, reputation_risk=15.0, operational_risk=15.0, transaction_risk=10.0, cyber_network_risk=10.0)
    _seed_full(client, eid, maturity_days=20, dims_map=low_dims)
    # first impact assessment: lower level -> later increase is detectable
    imp1 = _impact(client, eid)
    assert imp1["overall_impact_level"] == "HIGH"
    # elevated dimensions (new Agent 5 assessment) -> second impact assessment CRITICAL
    _assess(client, eid, dims(financial_risk=66.0, legal_regulatory_risk=78.0, reputation_risk=55.0, operational_risk=40.0, transaction_risk=30.0, cyber_network_risk=35.0))
    imp2 = _impact(client, eid)
    assert imp2["overall_impact_level"] == "CRITICAL"

    rules = client.get("/api/agent6/alert-rules").json()
    assert rules["total"] == 6 and {r["rule_type"] for r in rules["items"]} == {"IMPACT_LEVEL", "EXPOSURE_AT_RISK", "DIMENSION_THRESHOLD", "MATURITY_SOON", "EVIDENCE_CONFIDENCE_GAP", "IMPACT_LEVEL_INCREASE"}
    # tune thresholds so recorded exposure / evidence confidence trigger (test setup only)
    assert client.patch("/api/agent6/alert-rules/a6-rule-exposure", json={"threshold": 5000}).json()["threshold"] == 5000
    assert client.patch("/api/agent6/alert-rules/a6-rule-evidence-gap", json={"threshold": 0.95}).json()["threshold"] == 0.95
    assert client.patch("/api/agent6/alert-rules/a6-rule-bogus", json={"enabled": False}).status_code == 404

    # an entity without an impact assessment cannot be evaluated (nothing fabricated)
    r = client.post("/api/agent6/entities/E-A6-NONE/alerts/evaluate", json={})
    assert r.status_code == 422 and "impact assessment" in r.json()["detail"].lower()

    ev = client.post(f"/api/agent6/entities/{eid}/alerts/evaluate", json={})
    assert ev.status_code == 200, ev.text
    res = ev.json()
    assert res["created_count"] == 6 and len(res["created"]) == 6 and res["skipped_duplicates"] == []
    assert res["exposure_at_risk"] == 9500 and res["exposure_currency"] == "USD" and res["exposure_basis"] == "RECORDED_OUTSTANDING_EXPOSURE"
    assert res["impact_id"] == imp2["impact_id"] and res["scenario_id"] is None
    created_alerts = [client.get(f"/api/agent6/alerts/{a['alert_id']}").json() for a in res["created"]]
    types = {a["trigger_rules"][0]["rule_type"] for a in created_alerts}
    assert types == {"IMPACT_LEVEL", "EXPOSURE_AT_RISK", "DIMENSION_THRESHOLD", "MATURITY_SOON", "EVIDENCE_CONFIDENCE_GAP", "IMPACT_LEVEL_INCREASE"}
    sig = {s["signal"] for s in res["early_warning_signals"]}
    assert {"DIMENSION_SCORE_HIGH", "FACILITY_MATURITY_SOON", "HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE"} <= sig

    # dedup: re-evaluating the same impact / snapshot creates no duplicate active alerts
    ev2 = client.post(f"/api/agent6/entities/{eid}/alerts/evaluate", json={}).json()
    assert ev2["created_count"] == 0 and len(ev2["skipped_duplicates"]) == 6
    assert all(s["reason"] == "DUPLICATE_ACTIVE_ALERT" for s in ev2["skipped_duplicates"])
    assert client.get("/api/agent6/alerts", params={"entity_id": eid}).json()["total"] == 6

    # priority / severity are Agent 6 assessments independent of Agent 5 risk level
    alerts = client.get("/api/agent6/alerts", params={"entity_id": eid}).json()["items"]
    assert len({a["correlation_group_id"] for a in alerts}) == 1 and all(a["correlation_group_id"] == f"corr-{eid}" for a in alerts)
    for a in alerts:
        assert len(a["related_alert_ids"]) == 5 and a["alert_id"] not in a["related_alert_ids"]
        bd = a["priority_breakdown"]
        assert bd["priority"] == a["priority"] and bd["severity"] == a["severity"] and bd["urgency"] == a["urgency"]
        assert {c["key"] for c in bd["components"]} == {"impact_level", "corporate_risk", "exposure", "urgency", "evidence_confidence"}
        assert "independent of Agent 5" in bd["independence_note"]
        assert a["agent5_risk_score"] == 50.67 and a["status"] == "NEW" and a["impact_level"] == "CRITICAL"
    impact_alert = _find_alert(client, eid, "IMPACT_LEVEL")
    assert impact_alert["severity"] == "CRITICAL" and impact_alert["urgency"] == "IMMEDIATE" and impact_alert["priority"] == "P1"
    assert impact_alert["priority_breakdown"]["priority_score"] >= 75
    assert impact_alert["trigger_subject"] and impact_alert["recommended_action_ids"] and impact_alert["recommended_actions"]
    assert "ev-1" in impact_alert["linked_event_ids"] + _find_alert(client, eid, "DIMENSION_THRESHOLD")["linked_event_ids"]
    dim_alert = _find_alert(client, eid, "DIMENSION_THRESHOLD")
    assert "legal_regulatory_risk" in dim_alert["title"].lower() or "legal" in dim_alert["title"].lower()
    assert any(s["signal"] == "DIMENSION_SCORE_HIGH" and s["dimension"] == "legal_regulatory_risk" for s in dim_alert["early_warning_signals"])
    detail = client.get(f"/api/agent6/alerts/{impact_alert['alert_id']}").json()
    assert len(detail["related_alerts"]) == 5 and detail["history"][0]["event_type"] == "ALERT_CREATED" and detail["history"][0]["to_status"] == "NEW"
    assert detail["impact_overview"]["impact_id"] == imp2["impact_id"] and detail["case_count"] == 0

    # ---- lifecycle ----
    aid = impact_alert["alert_id"]
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "RESOLVE", "resolution_summary": "x"}).status_code == 409
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "CLOSE"}).status_code == 409
    r = client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "ACKNOWLEDGE", "actor": "analyst-1"})
    assert r.status_code == 200 and r.json()["status"] == "ACKNOWLEDGED" and r.json()["acknowledged_at"] and r.json()["acknowledgement_hours"] is not None
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "ACKNOWLEDGE"}).status_code == 409  # already acknowledged
    r = client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "START_INVESTIGATION", "actor": "analyst-1", "note": "Opening review"})
    assert r.json()["status"] == "INVESTIGATION_IN_PROGRESS"
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "REQUIRE_ACTION", "actor": "analyst-1", "note": "Credit committee action required"}).json()["status"] == "ACTION_REQUIRED"
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "RESOLVE", "actor": "analyst-1"}).status_code == 422  # summary required
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "RESOLVE", "resolution_summary": "x", "resolution_outcome": "BOGUS"}).status_code == 422
    r = client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "RESOLVE", "actor": "credit-committee", "resolution_summary": "Exposure confirmed under close monitoring; no further action.", "resolution_outcome": "CONFIRMED_IMPACT"})
    assert r.status_code == 200
    rj = r.json()
    assert rj["status"] == "RESOLVED" and rj["resolved_at"] and rj["resolution_summary"].startswith("Exposure confirmed") and rj["resolution_outcome"] == "CONFIRMED_IMPACT" and rj["resolved_by"] == "credit-committee"
    assert rj["resolution_hours"] is not None
    r = client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "CLOSE", "actor": "credit-committee"})
    assert r.json()["status"] == "CLOSED" and r.json()["closed_at"] and r.json()["closed_by"] == "credit-committee"
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "REOPEN"}).status_code == 422  # reason required
    r = client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "REOPEN", "note": "New evidence requires re-investigation", "actor": "analyst-2"})
    rj = r.json()
    assert rj["status"] == "INVESTIGATION_IN_PROGRESS" and rj["reopened_count"] == 1 and rj["resolved_at"] is None and rj["resolution_summary"] is None
    r = client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "RESOLVE", "actor": "analyst-2", "resolution_summary": "Re-investigation completed.", "resolution_outcome": "NO_MATERIAL_IMPACT"})
    assert r.json()["status"] == "RESOLVED" and r.json()["resolution_outcome"] == "NO_MATERIAL_IMPACT"
    r = client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "CLOSE", "actor": "analyst-2"})
    assert r.json()["status"] == "CLOSED"
    hist = client.get(f"/api/agent6/alerts/{aid}/history").json()
    etypes = [e["event_type"] for e in hist["events"]]
    assert etypes == ["ALERT_CREATED", "ACKNOWLEDGED", "INVESTIGATION_STARTED", "ACTION_REQUIRED", "RESOLVED", "CLOSED", "REOPENED", "RESOLVED", "CLOSED"]
    assert hist["resolution"]["resolution_summary"] == "Re-investigation completed." and hist["resolution"]["resolved_by"] == "analyst-2"
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "ACKNOWLEDGE"}).status_code == 409
    assert client.post(f"/api/agent6/alerts/{aid}/transitions", json={"action": "BOGUS"}).status_code == 422
    assert client.post("/api/agent6/alerts/a6alert-nope/transitions", json={"action": "ACKNOWLEDGE"}).status_code == 404

    # ---- escalation ----
    other = _find_alert(client, eid, "EXPOSURE_AT_RISK")
    assert other["escalation_required"] is False and other["escalation_level"] == 0
    assert client.post(f"/api/agent6/alerts/{other['alert_id']}/escalate", json={"reason": "   "}).status_code == 422
    r = client.post(f"/api/agent6/alerts/{other['alert_id']}/escalate", json={"reason": "Exposure above delegated authority", "actor": "analyst-1"})
    assert r.status_code == 200
    ej = r.json()
    assert ej["escalation_level"] == 1 and ej["escalation_reason"].startswith("Exposure above") and ej["escalated_at"]
    assert any(e["event_type"] == "ESCALATED" for e in ej["history"])
    assert client.post(f"/api/agent6/alerts/{aid}/escalate", json={"reason": "late escalation"}).status_code == 409  # closed alert cannot be escalated
    assert client.post("/api/agent6/alerts/a6alert-nope/escalate", json={"reason": "x"}).status_code == 404

    # ---- rule toggling: disabled rules are not evaluated ----
    assert client.patch("/api/agent6/alert-rules/a6-rule-dimension", json={"enabled": False}).json()["enabled"] is False
    ev3 = client.post(f"/api/agent6/entities/{eid}/alerts/evaluate", json={}).json()
    assert "DIMENSION_THRESHOLD" not in {r["rule_type"] for r in ev3["rules_evaluated"]}
    assert client.patch("/api/agent6/alert-rules/a6-rule-dimension", json={"enabled": True}).json()["enabled"] is True
    # filter validation
    assert client.get("/api/agent6/alerts", params={"status": "BOGUS"}).status_code == 422
    assert client.get("/api/agent6/alerts", params={"severity": "BOGUS"}).status_code == 422
    assert client.get("/api/agent6/alerts", params={"priority": "P9"}).status_code == 422
    assert client.get("/api/agent6/alerts", params={"status": "RESOLVED"}).json()["total"] == 0
    assert client.get("/api/agent6/alerts", params={"status": "CLOSED"}).json()["total"] == 1


# =====================================================================================================
# Module 6 — investigation & case management
# =====================================================================================================
def test_investigation_cases_checklist_notes_evidence_escalation_outcome(client):
    eid = "E-A6-CASE"
    _seed_full(client, eid, maturity_days=20)
    imp = _impact(client, eid)
    assert imp["overall_impact_level"] == "CRITICAL"
    ev = client.post(f"/api/agent6/entities/{eid}/alerts/evaluate", json={}).json()
    assert ev["created_count"] == 3  # impact level, dimension, maturity (default thresholds)
    alert = _find_alert(client, eid, "IMPACT_LEVEL")
    aid = alert["alert_id"]
    assert client.post("/api/agent6/alerts/a6alert-nope/cases", json={}).status_code == 404

    r = client.post(f"/api/agent6/alerts/{aid}/cases", json={"assigned_to": "officer@bank", "assigned_by": "head.credit", "initial_note": "Please review the exposure before maturity.", "actor": "head.credit"})
    assert r.status_code == 201, r.text
    c = r.json()
    cid = c["case_id"]
    assert cid.startswith("a6case-") and c["status"] == "OPEN" and c["priority"] == alert["priority"] and c["severity"] == "CRITICAL"
    sla_by_priority = {"P1": 1, "P2": 3, "P3": 7, "P4": 14}
    assert c["assigned_to"] == "officer@bank" and c["assigned_by"] == "head.credit" and c["sla_days"] == sla_by_priority[alert["priority"]]
    assert c["due_date"] == (TODAY + timedelta(days=sla_by_priority[alert["priority"]])).isoformat() and c["is_overdue"] is False and c["sla_status"] == "ON_TRACK"
    assert len(c["checklist"]) == 5 and [i["item_id"] for i in c["checklist"]] == ["chk-1", "chk-2", "chk-3", "chk-4", "chk-5"]
    assert all(i["done"] is False for i in c["checklist"]) and c["checklist_progress"] == {"done": 0, "total": 5}
    assert len(c["notes"]) == 1 and c["notes"][0]["kind"] == "NOTE" and c["notes"][0]["author"] == "head.credit"
    assert c["traceability"] == {"entity_id": eid, "alert_id": aid, "impact_id": imp["impact_id"], "assessment_snapshot_id": alert["assessment_snapshot_id"],
                                 "linked_event_ids": alert["linked_event_ids"], "linked_evidence_ids": alert["linked_evidence_ids"], "linked_facility_ids": alert["linked_facility_ids"]}
    assert c["traceability"]["assessment_snapshot_id"] == _history(client, eid)[-1]["snapshot_id"]
    assert c["traceability"]["linked_event_ids"] and c["traceability"]["linked_facility_ids"]
    # creating the case moved the alert to INVESTIGATION_IN_PROGRESS and recorded the event
    ad = client.get(f"/api/agent6/alerts/{aid}").json()
    assert ad["status"] == "INVESTIGATION_IN_PROGRESS" and any(e["event_type"] == "INVESTIGATION_STARTED" for e in ad["history"])
    # only one active case per alert
    r = client.post(f"/api/agent6/alerts/{aid}/cases", json={"assigned_to": "other@bank"})
    assert r.status_code == 409 and cid in r.json()["detail"]

    # checklist item
    r = client.post(f"/api/agent6/cases/{cid}/checklist/chk-1", json={"done": True, "actor": "officer@bank", "note": "Snapshot and events confirmed"})
    assert r.status_code == 200
    it = r.json()["checklist"][0]
    assert it["done"] is True and it["done_by"] == "officer@bank" and it["done_at"] and it["note"] == "Snapshot and events confirmed"
    assert r.json()["checklist_progress"] == {"done": 1, "total": 5}
    assert client.post(f"/api/agent6/cases/{cid}/checklist/chk-99", json={"done": True}).status_code == 404

    # notes
    r = client.post(f"/api/agent6/cases/{cid}/notes", json={"text": "Reviewed the litigation filing and the recorded term loan maturity.", "author": "officer@bank"})
    assert r.status_code == 200 and len(r.json()["notes"]) == 2 and r.json()["notes"][-1]["text"].startswith("Reviewed the litigation")
    assert client.post(f"/api/agent6/cases/{cid}/notes", json={"text": "   "}).status_code == 422

    # evidence collection: same-entity references only, duplicates rejected, external requires note
    r = client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EVENT", "ref_id": "ev-1", "note": "primary event", "added_by": "officer@bank"})
    assert r.status_code == 200, r.text
    assert r.json()["evidence_collected"][0]["ref_type"] == "EVENT" and r.json()["evidence_collected"][0]["tier"] == "OBSERVED"
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EVENT", "ref_id": "ev-1"}).status_code == 409
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EVENT", "ref_id": "ev-does-not-exist"}).status_code == 422
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EVIDENCE", "ref_id": "evd-1"}).status_code == 200
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EVIDENCE", "ref_id": "evd-nope"}).status_code == 422
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "SNAPSHOT", "ref_id": alert["assessment_snapshot_id"]}).status_code == 200
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "FACILITY", "ref_id": alert["linked_facility_ids"][0]}).status_code == 200
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EXTERNAL", "ref_id": "external-1"}).status_code == 422  # note required
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EXTERNAL", "ref_id": "credit-committee-minutes-2026-12", "note": "Minutes of the credit committee review"}).status_code == 200
    assert client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "BOGUS", "ref_id": "x"}).status_code == 422
    # evidence of another entity is rejected
    other_eid = "E-A6-CASE-OTHER"
    _event(client, "other-ev-1", other_eid, "lawsuit", "legal_regulatory_risk")
    _assess(client, other_eid, dims(legal_regulatory_risk=20.0))
    r = client.post(f"/api/agent6/cases/{cid}/evidence", json={"ref_type": "EVENT", "ref_id": "other-ev-1"})
    assert r.status_code == 422 and "not found for entity" in r.json()["detail"]

    # overdue / SLA + assignment updates via PATCH
    assert client.patch(f"/api/agent6/cases/{cid}", json={"status": "IN_PROGRESS", "assigned_to": "senior.officer@bank", "due_date": (TODAY - timedelta(days=2)).isoformat()}).status_code == 200
    c2 = client.get(f"/api/agent6/cases/{cid}").json()
    assert c2["status"] == "IN_PROGRESS" and c2["assigned_to"] == "senior.officer@bank" and c2["is_overdue"] is True and c2["sla_status"] == "OVERDUE"
    assert c2["days_until_due"] == -2
    assert client.patch(f"/api/agent6/cases/{cid}", json={"status": "COMPLETED"}).status_code == 422  # outcome endpoint required
    assert client.get("/api/agent6/cases", params={"entity_id": eid, "overdue": True}).json()["total"] == 1
    assert client.get("/api/agent6/cases", params={"entity_id": eid, "overdue": False}).json()["total"] == 0
    assert client.get("/api/agent6/cases", params={"status": "BOGUS"}).status_code == 422

    # escalation
    assert client.post(f"/api/agent6/cases/{cid}/escalate", json={"reason": "   "}).status_code == 422
    r = client.post(f"/api/agent6/cases/{cid}/escalate", json={"reason": "Exposure exceeds delegated authority", "actor": "senior.officer@bank"})
    assert r.status_code == 200
    ej = r.json()
    assert ej["status"] == "ESCALATED" and ej["escalation_level"] == 1 and ej["escalation_reason"].startswith("Exposure exceeds") and ej["escalated_at"]
    assert any(n["kind"] == "ESCALATION" for n in ej["notes"])
    assert any(e["event_type"] == "CASE_ESCALATED" for e in client.get(f"/api/agent6/alerts/{aid}/history").json()["events"])

    # outcome
    assert client.post(f"/api/agent6/cases/{cid}/outcome", json={"outcome": "BOGUS"}).status_code == 422
    r = client.post(f"/api/agent6/cases/{cid}/outcome", json={"outcome": "CONFIRMED_IMPACT", "outcome_notes": "Credit review confirmed material impact.", "completed_by": "credit.committee"})
    assert r.status_code == 200
    cj = r.json()
    assert cj["status"] == "COMPLETED" and cj["outcome"] == "CONFIRMED_IMPACT" and cj["outcome_notes"].startswith("Credit review confirmed")
    assert cj["completed_by"] == "credit.committee" and cj["completed_at"] and cj["completion_hours"] is not None and cj["sla_status"] == "CLOSED"
    assert any(n["kind"] == "OUTCOME" for n in cj["notes"])
    assert any(e["event_type"] == "CASE_OUTCOME_RECORDED" for e in client.get(f"/api/agent6/alerts/{aid}/history").json()["events"])
    # completed case cannot be modified / escalated / reopened via patch
    assert client.patch(f"/api/agent6/cases/{cid}", json={"status": "OPEN"}).status_code == 409
    assert client.post(f"/api/agent6/cases/{cid}/escalate", json={"reason": "late"}).status_code == 409
    # outcome ESCALATED keeps the case escalated (not completed) ; CANCELLED case cannot receive outcome
    alert2 = _find_alert(client, eid, "DIMENSION_THRESHOLD")
    c_alt = client.post(f"/api/agent6/alerts/{alert2['alert_id']}/cases", json={"assigned_to": "officer2@bank", "sla_days": 5}).json()
    assert c_alt["sla_days"] == 5 and c_alt["due_date"] == (TODAY + timedelta(days=5)).isoformat()
    r = client.post(f"/api/agent6/cases/{c_alt['case_id']}/outcome", json={"outcome": "ESCALATED", "outcome_notes": "Further escalation required"})
    assert r.status_code == 200 and r.json()["status"] == "ESCALATED" and r.json()["completed_at"] is None and r.json()["escalation_level"] >= 1
    assert client.patch(f"/api/agent6/cases/{c_alt['case_id']}", json={"status": "CANCELLED"}).status_code == 200
    assert client.post(f"/api/agent6/cases/{c_alt['case_id']}/outcome", json={"outcome": "OTHER"}).status_code == 409
    # unknown case ids
    assert client.get("/api/agent6/cases/a6case-nope").status_code == 404
    assert client.post("/api/agent6/cases/a6case-nope/notes", json={"text": "x"}).status_code == 404
    assert client.patch("/api/agent6/cases/a6case-nope", json={"status": "IN_PROGRESS"}).status_code == 404


# =====================================================================================================
# Module 7 — dashboard metrics from stored records; demo seeding; no fabricated KPI
# =====================================================================================================
def test_operations_dashboard_metrics_from_stored_records_and_hypothetical_demo(client):
    # empty database: real zeros, empty flag, no fabricated KPI
    ov = _overview(client)
    assert ov["empty"] is True
    assert ov["alerts"] == {**ov["alerts"], "total": 0, "open": 0, "escalation_required": 0, "avg_acknowledgement_hours": None, "avg_resolution_hours": None,
                            "acknowledged_count": 0, "resolved_count": 0, "resolution_records": []}
    assert all(v == 0 for v in ov["alerts"]["by_status"].values()) and all(v == 0 for v in ov["alerts"]["open_by_severity"].values())
    assert all(v == 0 for v in ov["alerts"]["open_by_priority"].values())
    assert ov["exposure"]["by_priority"] == [] and ov["exposure"]["by_customer"] == [] and ov["exposure"]["by_industry"] == []
    assert ov["investigations"]["total_cases"] == 0 and ov["investigations"]["overdue_tasks"] == [] and ov["investigations"]["avg_completion_hours"] is None
    assert ov["impact"]["impact_assessments"] == 0 and ov["recent_events"] == [] and ov["data_basis"]

    # HYPOTHETICAL demo seeding: clearly labelled, idempotent, creates no alerts / impacts / cases by itself
    d1 = client.post("/api/agent6/demo/hypothetical")
    assert d1.status_code == 200, d1.text
    d = d1.json()
    assert [e["entity_id"] for e in d["entities"]] == ["HYPOTHETICAL-IMPACT-DEMO", "HYPOTHETICAL-IMPACT-DEMO-2"]
    assert all(e["data_nature"] == "HYPOTHETICAL" for e in d["entities"]) and "HYPOTHETICAL" in d["note"]
    ids1 = [(e["assessment_snapshot_id"], e["facilities"]) for e in d["entities"]]
    d2 = client.post("/api/agent6/demo/hypothetical").json()
    assert [(e["assessment_snapshot_id"], e["facilities"]) for e in d2["entities"]] == ids1  # idempotent
    ov = _overview(client)
    assert ov["alerts"]["total"] == 0 and ov["investigations"]["total_cases"] == 0 and ov["impact"]["impact_assessments"] == 0 and ov["empty"] is True
    ents = client.get("/api/agent6/entities").json()
    by_id = {e["entity_id"]: e for e in ents["items"]}
    hi, lo = by_id["HYPOTHETICAL-IMPACT-DEMO"], by_id["HYPOTHETICAL-IMPACT-DEMO-2"]
    assert hi["data_nature"] == "HYPOTHETICAL" and hi["has_relationship_profile"] is True and hi["facilities"] == 2 and hi["transaction_relationships"] == 2
    assert hi["actual_outstanding_exposure"] == 9500000 and hi["exposure_currency"] == "USD" and hi["exposure_completeness_score"] == 1.0
    assert lo["facilities"] == 1 and lo["actual_outstanding_exposure"] == 500000
    # each Agent 6 facility / relationship record is flagged HYPOTHETICAL data source
    rel_hi = client.get("/api/agent6/entities/HYPOTHETICAL-IMPACT-DEMO/relationship").json()
    assert rel_hi["relationship"]["data_source"] == "HYPOTHETICAL" and all(f["data_source"] == "HYPOTHETICAL" for f in rel_hi["facilities"])

    A, B = "HYPOTHETICAL-IMPACT-DEMO", "HYPOTHETICAL-IMPACT-DEMO-2"
    imp_a = _impact(client, A)
    assert imp_a["overall_impact_level"] == "CRITICAL" and imp_a["data_nature"] == "HYPOTHETICAL"
    imp_b = _impact(client, B)
    assert imp_b["overall_impact_level"] == "LOW" and imp_b["data_nature"] == "HYPOTHETICAL"
    # scenario on A (potentially affected exposure becomes the alert exposure-at-risk basis)
    sc = client.post(f"/api/agent6/entities/{A}/scenarios", json={"name": "Demo base scenario", "scenario_type": "BASE", "dimension_threshold": 40, "affected_fraction": 1.0}).json()
    assert sc["actual_outstanding_exposure"] == 9500000 and sc["potentially_affected_exposure"] == 9500000 and sc["estimated_loss"] is None

    ev_a = client.post(f"/api/agent6/entities/{A}/alerts/evaluate", json={}).json()
    assert ev_a["created_count"] == 3, ev_a
    assert ev_a["exposure_at_risk"] == 9500000 and ev_a["exposure_basis"] == f"SCENARIO:{sc['scenario_id']}:potentially_affected_exposure"
    ev_b = client.post(f"/api/agent6/entities/{B}/alerts/evaluate", json={}).json()
    assert ev_b["created_count"] == 0 and ev_b["rules_evaluated"]

    alerts_a = client.get("/api/agent6/alerts", params={"entity_id": A}).json()["items"]
    assert len(alerts_a) == 3 and {a["data_nature"] for a in alerts_a} == {"HYPOTHETICAL"}
    exposure_alert = _find_alert(client, A, "EXPOSURE_AT_RISK")
    impact_alert = _find_alert(client, A, "IMPACT_LEVEL")

    # lifecycle: acknowledge + resolve exposure alert
    assert client.post(f"/api/agent6/alerts/{exposure_alert['alert_id']}/transitions", json={"action": "ACKNOWLEDGE", "actor": "demo-analyst"}).status_code == 200
    r = client.post(f"/api/agent6/alerts/{exposure_alert['alert_id']}/transitions", json={"action": "RESOLVE", "actor": "demo-analyst", "resolution_summary": "HYPOTHETICAL demo: exposure reviewed, no further action.", "resolution_outcome": "CONFIRMED_IMPACT"})
    assert r.status_code == 200 and r.json()["status"] == "RESOLVED"
    # investigation case on the remaining impact alert, overdue (due date in the past)
    case = client.post(f"/api/agent6/alerts/{impact_alert['alert_id']}/cases", json={"assigned_to": "officer1@bank", "assigned_by": "demo-analyst", "due_date": (TODAY - timedelta(days=1)).isoformat()}).json()
    assert case["is_overdue"] is True

    # ---- dashboard derived from stored records ----
    ov = _overview(client)
    assert ov["empty"] is False
    al = ov["alerts"]
    assert al["total"] == 3 and al["open"] == 2
    assert al["by_status"]["NEW"] == 1 and al["by_status"]["INVESTIGATION_IN_PROGRESS"] == 1 and al["by_status"]["RESOLVED"] == 1 and al["by_status"]["CLOSED"] == 0
    assert sum(al["open_by_severity"].values()) == 2 and sum(al["open_by_priority"].values()) == 2
    assert al["acknowledged_count"] == 1 and al["avg_acknowledgement_hours"] is not None and al["avg_acknowledgement_hours"] >= 0
    assert al["resolved_count"] == 1 and al["avg_resolution_hours"] is not None
    assert len(al["resolution_records"]) == 1
    rr = al["resolution_records"][0]
    assert rr["alert_id"] == exposure_alert["alert_id"] and rr["resolution_outcome"] == "CONFIRMED_IMPACT" and rr["resolved_by"] == "demo-analyst" and rr["resolution_summary"].startswith("HYPOTHETICAL demo")
    assert "DERIVED" in al["response_time_basis"]

    inv = ov["investigations"]
    assert inv["total_cases"] == 1 and inv["open_cases"] == 1 and inv["overdue_cases"] == 1 and inv["completed_cases"] == 0
    assert inv["status_counts"]["OPEN"] == 1 and inv["avg_completion_hours"] is None
    assert inv["overdue_tasks"][0]["case_id"] == case["case_id"] and inv["overdue_tasks"][0]["days_overdue"] == 1 and inv["overdue_tasks"][0]["assigned_to"] == "officer1@bank"

    exp = ov["exposure"]
    cust = {c["entity_id"]: c for c in exp["by_customer"]}
    assert set(cust) == {A, B}
    assert cust[A]["open_alerts"] == 2 and cust[A]["actual_outstanding_exposure"] == 9500000 and cust[A]["exposure_at_risk"] == 9500000
    assert cust[A]["industry"] == "Aerospace & Defense" and cust[A]["currency"] == "USD" and cust[A]["exposure_recorded"] is True
    assert cust[B]["open_alerts"] == 0 and cust[B]["actual_outstanding_exposure"] == 500000 and cust[B]["exposure_at_risk"] is None and cust[B]["industry"] == "Retail & Consumer"
    # by priority: customer exposure counted once under its highest open-alert priority (no double counting across its alerts)
    bp = exp["by_priority"]
    assert sum(r["open_alerts"] for r in bp) == 2
    assert sum((r["exposure_at_risk"] or 0) for r in bp) == 9500000
    assert all(r["customers_assigned"] == 1 for r in bp if r["exposure_at_risk"] is not None)
    bi = {r["industry"]: r for r in exp["by_industry"]}
    assert bi["Aerospace & Defense"]["actual_outstanding_exposure"] == 9500000 and bi["Aerospace & Defense"]["exposure_at_risk"] == 9500000 and bi["Aerospace & Defense"]["customers"] == 1
    assert bi["Retail & Consumer"]["actual_outstanding_exposure"] == 500000 and bi["Retail & Consumer"]["exposure_at_risk"] is None
    assert "DERIVED" in exp["basis"]

    imp = ov["impact"]
    assert imp["impact_assessments"] == 2 and imp["latest_by_level"]["CRITICAL"] == 1 and imp["latest_by_level"]["LOW"] == 1 and imp["scenarios"] == 1 and imp["entities_with_impact"] == 2
    etypes = {e["event_type"] for e in ov["recent_events"]}
    assert {"ALERT_CREATED", "ACKNOWLEDGED", "RESOLVED", "INVESTIGATION_STARTED"} <= etypes
    assert all(e.get("entity_label") for e in ov["recent_events"]) and "DERIVED" not in etypes

    # entity-scoped overview
    ov_b = _overview(client, B)
    assert ov_b["alerts"]["total"] == 0 and ov_b["investigations"]["total_cases"] == 0 and ov_b["impact"]["impact_assessments"] == 1
    assert [c["entity_id"] for c in ov_b["exposure"]["by_customer"]] == [B]
    ov_a = _overview(client, A)
    assert ov_a["alerts"]["total"] == 3 and ov_a["investigations"]["total_cases"] == 1

    # Agent 5 data for the hypothetical demo entity is unchanged by all Agent 6 operations
    hist = _history(client, A)
    assert len(hist) == 1 and hist[0]["risk_score"] == imp_a["agent5_reference"]["risk_score"] and hist[0]["risk_level"] == "PENDING_APPROVAL"
