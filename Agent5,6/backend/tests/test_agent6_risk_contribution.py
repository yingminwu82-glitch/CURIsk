"""Agent 6 — Wave 2B Module 02 tests: risk contribution & decomposition engine."""
from __future__ import annotations

import copy
from datetime import datetime, timedelta, timezone

from app.agents.agent5.services.dimensions import DIMENSION_KEYS
from app.agents.agent6.models import A6CreditFacility, A6EntityRelationship, A6ImpactAssessment
from app.shared.core.database import SessionLocal

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}


def dims(**kw):
    out = {k: None for k in DIMENSION_KEYS}
    out.update(kw)
    return out


def _event(client, event_id, entity_id, event_type="lawsuit", dimension_id=None, event_time="2026-12-10T09:00:00Z"):
    body = {"event_id": event_id, "entity_id": entity_id, "event_type": event_type, "event_time": event_time,
            "description": f"[TEST] {event_type} for {entity_id}", "evidence_ids": []}
    if dimension_id:
        body["dimension_id"] = dimension_id
    r = client.post("/api/corporate/events", json=[body])
    assert r.status_code == 200, r.text


def _evidence(client, evidence_id, event_id):
    r = client.post("/api/corporate/evidence", json=[{
        "evidence_id": evidence_id, "event_id": event_id, "source_url": f"https://hypothetical.example/{evidence_id}",
        "verification_status": "verified", "source_reliability": 0.8, "published_at": "2026-12-10T10:00:00Z",
        "verified_at": "2026-12-10T12:00:00Z", "verification_notes": "source=Wire A; independent_sources=Wire A,Wire B; reprint=False",
    }])
    assert r.status_code == 200, r.text


def _assess(client, entity_id, d):
    r = client.post(f"/api/corporate/entities/{entity_id}/assess", json={"weights": W_EQUAL, "dimension_scores": d})
    assert r.status_code == 200, r.text
    return r.json()


def _facility(client, entity_id, **kw):
    body = {"facility_type": "TERM_LOAN", "status": "ACTIVE", "currency": "USD", "limit_amount": 1500.0,
            "outstanding_amount": 1000.0, "maturity_date": (datetime.now(timezone.utc).date() + timedelta(days=90)).isoformat()}
    body.update(kw)
    r = client.post(f"/api/agent6/entities/{entity_id}/facilities", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _rel(client, entity_id, **kw):
    body = {"target_entity_id": "E-RC-CHILD", "relationship_type": "PARENT_SUBSIDIARY", "confidence": "HIGH",
            "source_reference": "Registry filing", "valid_from": "2025-01-01", **kw}
    r = client.post(f"/api/agent6/entities/{entity_id}/relationships", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _setup_network(client):
    for eid, fin, legal, rep in (("E-RC-ROOT", 80.0, 60.0, 40.0), ("E-RC-CHILD", 55.0, 35.0, 25.0),
                                 ("E-RC-GRAND", 45.0, 25.0, 15.0), ("E-RC-OTHER", 30.0, 20.0, 10.0)):
        _event(client, f"ev-{eid}", eid, "lawsuit", "legal_regulatory_risk")
        _evidence(client, f"evd-{eid}", f"ev-{eid}")
        _assess(client, eid, dims(financial_risk=fin, legal_regulatory_risk=legal, reputation_risk=rep))
    # Two distinct root events/dimensions for event contribution.
    _event(client, "ev-rc-fin", "E-RC-ROOT", "financial_distress", "financial_risk", "2026-12-11T09:00:00Z")
    _evidence(client, "evd-rc-fin", "ev-rc-fin")
    _assess(client, "E-RC-ROOT", dims(financial_risk=80.0, legal_regulatory_risk=60.0, reputation_risk=40.0))
    _facility(client, "E-RC-ROOT", outstanding_amount=1000.0, limit_amount=1500.0)
    _facility(client, "E-RC-CHILD", outstanding_amount=500.0, limit_amount=700.0)
    _facility(client, "E-RC-GRAND", outstanding_amount=200.0, limit_amount=300.0)
    _facility(client, "E-RC-OTHER", outstanding_amount=900.0, limit_amount=1000.0)
    r1 = _rel(client, "E-RC-ROOT", target_entity_id="E-RC-CHILD", relationship_type="PARENT_SUBSIDIARY",
              direction="OUTBOUND", relation_basis="CONFIRMED", confidence="HIGH", source_reference="Registry filing 2025")
    r2 = _rel(client, "E-RC-CHILD", target_entity_id="E-RC-GRAND", relationship_type="SUPPLIER_BUYER",
              direction="BIDIRECTIONAL", relation_basis="INFERRED", confidence="MEDIUM", source_reference=None,
              evidence_refs=["evd-E-RC-CHILD"])
    r3 = _rel(client, "E-RC-OTHER", target_entity_id="E-RC-OTHER-X", relationship_type="RELATED_PARTY",
              relation_basis="CONFIRMED", confidence="HIGH", source_reference="Other filing")
    return r1, r2, r3


def test_risk_contribution_entity_dimension_relationship_and_event_decomposition(client):
    r1, r2, _ = _setup_network(client)
    graph = client.get("/api/agent6/entities/E-RC-ROOT/relationship-graph", params={"depth": 2}).json()
    nodes = {n["entity_id"]: n for n in graph["nodes"]}
    score = {eid: float(nodes[eid]["agent5_risk"]["risk_score"]) for eid in ("E-RC-ROOT", "E-RC-CHILD", "E-RC-GRAND")}
    dims_by = {eid: nodes[eid]["agent5_risk"]["dimension_scores"] for eid in ("E-RC-ROOT", "E-RC-CHILD", "E-RC-GRAND")}

    r = client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution", params={"depth": 2})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["methodology_version"] == "A6_RISK_CONTRIBUTION_V1"
    assert set(out["concepts"].keys()) == {"risk_score", "impact", "exposure", "confidence"}
    assert "not causation" in out["causation_note"].lower()
    ents = {e["entity_id"]: e for e in out["entity_contributions"]}
    assert set(ents) == {"E-RC-ROOT", "E-RC-CHILD", "E-RC-GRAND"}  # unrelated enterprise excluded
    assert ents["E-RC-ROOT"]["depth"] == 0 and ents["E-RC-ROOT"]["impact_layer"] == "ORIGIN"
    assert ents["E-RC-CHILD"]["depth"] == 1 and ents["E-RC-CHILD"]["impact_layer"] == "DIRECT"
    assert ents["E-RC-GRAND"]["depth"] == 2 and ents["E-RC-GRAND"]["impact_layer"] == "INDIRECT"
    assert ents["E-RC-ROOT"]["path_weight"] == 1.0
    assert ents["E-RC-CHILD"]["path_weight"] == 1.0  # HIGH 1.0 × CONFIRMED 1.0
    assert ents["E-RC-GRAND"]["path_weight"] == 0.375  # MEDIUM 0.75 × INFERRED 0.5
    assert ents["E-RC-GRAND"]["path"]["entity_ids"] == ["E-RC-ROOT", "E-RC-CHILD", "E-RC-GRAND"]
    assert ents["E-RC-GRAND"]["relationship_types_on_path"] == ["PARENT_SUBSIDIARY", "SUPPLIER_BUYER"]
    assert ents["E-RC-GRAND"]["relation_bases_on_path"] == ["CONFIRMED", "INFERRED"]

    usd = {b["currency"]: b for b in out["by_currency"]}["USD"]
    assert usd["totals"]["recorded_outstanding_exposure"] == 1700.0
    expected = {
        "E-RC-ROOT": 1000.0 * (score["E-RC-ROOT"] / 100.0) * 1.0,
        "E-RC-CHILD": 500.0 * (score["E-RC-CHILD"] / 100.0) * 1.0,
        "E-RC-GRAND": 200.0 * (score["E-RC-GRAND"] / 100.0) * 0.375,
    }
    total_w = sum(expected.values())
    assert usd["totals"]["risk_weighted_impact"] == round(total_w, 2)
    wr = {x["entity_id"]: x for x in usd["risk_weighted_contribution"]}
    for eid, val in expected.items():
        assert wr[eid]["risk_weighted_impact"] == round(val, 2)
        assert wr[eid]["risk_weighted_share"] == round(val / total_w, 4)
    assert round(sum(x["risk_weighted_share"] for x in usd["risk_weighted_contribution"]), 4) == 1.0

    e_exp = {x["entity_id"]: x for x in usd["exposure_contribution"]}
    assert e_exp["E-RC-ROOT"]["exposure_share"] == round(1000 / 1700, 4)
    assert e_exp["E-RC-CHILD"]["exposure_share"] == round(500 / 1700, 4)
    assert e_exp["E-RC-GRAND"]["exposure_share"] == round(200 / 1700, 4)
    assert abs(sum(x["exposure_share"] for x in usd["exposure_contribution"]) - 1.0) < 0.001

    # Dimension decomposition (exposure-weighted across the network).
    assert usd["by_dimension"]["mode"] == "EXPOSURE_WEIGHTED"
    dim_rows = {x["dimension"]: x for x in usd["by_dimension"]["rows"]}
    weights_out = (1000.0, 500.0, 200.0)
    eids = ("E-RC-ROOT", "E-RC-CHILD", "E-RC-GRAND")
    exact_dims = {}
    for d in dim_rows:
        exact_dims[d] = sum(w * float(dims_by[eid][d]) for eid, w in zip(eids, weights_out))
    total_dim = sum(exact_dims.values())
    for d, row in dim_rows.items():
        assert row["weighted_score"] == round(exact_dims[d], 2)
        assert row["contribution_pct"] == round(exact_dims[d] / total_dim * 100.0, 2)
    assert round(sum(row["contribution_pct"] for row in dim_rows.values()), 1) == 100.0

    # Relationship-type decomposition (related entities only, by first-hop type) and per-relationship attribution.
    rel_types = {x["relationship_type"]: x for x in usd["by_relationship_type"]}
    related_total = expected["E-RC-CHILD"] + expected["E-RC-GRAND"]
    assert rel_types["PARENT_SUBSIDIARY"]["risk_weighted_impact"] == round(expected["E-RC-CHILD"], 2)
    assert rel_types["SUPPLIER_BUYER"]["risk_weighted_impact"] == round(expected["E-RC-GRAND"], 2)
    assert rel_types["PARENT_SUBSIDIARY"]["contribution_pct"] == round(expected["E-RC-CHILD"] / related_total * 100.0, 2)
    assert rel_types["SUPPLIER_BUYER"]["contribution_pct"] == round(expected["E-RC-GRAND"] / related_total * 100.0, 2)
    by_rel = {x["entity_id"]: x for x in usd["by_relationship"]}
    assert by_rel["E-RC-CHILD"]["relationship_id"] == r1["relationship_id"]
    assert by_rel["E-RC-GRAND"]["relationship_id"] == r2["relationship_id"]
    assert by_rel["E-RC-GRAND"]["relationship_type"] == "SUPPLIER_BUYER"  # attributed to the edge that directly connects it
    assert by_rel["E-RC-GRAND"]["contribution_pct"] == round(expected["E-RC-GRAND"] / related_total * 100.0, 2)

    # Direct vs indirect decomposition (direct = origin + depth 1; indirect = depth >= 2).
    di = usd["direct_indirect"]
    assert di["direct_layer"]["recorded_outstanding_exposure"] == 1500.0
    assert di["direct_layer"]["origin_recorded_outstanding_exposure"] == 1000.0
    assert di["indirect_layer"]["recorded_outstanding_exposure"] == 200.0
    assert di["direct_layer"]["risk_weighted_impact"] == round(expected["E-RC-ROOT"] + expected["E-RC-CHILD"], 2)
    assert di["indirect_layer"]["risk_weighted_impact"] == round(expected["E-RC-GRAND"], 2)

    # Event contribution: dimension-score-weighted share of the origin's Agent 5 snapshot events.
    ev = {x["event_id"]: x for x in out["by_event"]["rows"]}
    assert set(ev) == {"ev-rc-fin", "ev-E-RC-ROOT", "ev-rc-fin"}
    assert ev["ev-rc-fin"]["dimension"] == "financial_risk"
    assert ev["ev-rc-fin"]["dimension_weight"] == float(dims_by["E-RC-ROOT"]["financial_risk"])
    assert ev["ev-rc-fin"]["verified_evidence_count"] >= 1
    ev_total = sum(x["dimension_weight"] for x in ev.values() if x["dimension_weight"] is not None)
    assert ev["ev-rc-fin"]["contribution_pct"] == round(ev["ev-rc-fin"]["dimension_weight"] / ev_total * 100.0, 2)
    assert round(sum(x["contribution_pct"] for x in ev.values() if x["contribution_pct"] is not None), 1) == 100.0

    # Deterministic repeatability (ignoring generated_at) and no writes.
    db = SessionLocal()
    try:
        before = (db.query(A6CreditFacility).count(), db.query(A6EntityRelationship).count(), db.query(A6ImpactAssessment).count())
    finally:
        db.close()
    out2 = client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution", params={"depth": 2}).json()
    a = copy.deepcopy(out); b = copy.deepcopy(out2)
    a.pop("generated_at"); b.pop("generated_at")
    assert a == b
    db = SessionLocal()
    try:
        after = (db.query(A6CreditFacility).count(), db.query(A6EntityRelationship).count(), db.query(A6ImpactAssessment).count())
    finally:
        db.close()
    assert before == after


def test_risk_contribution_missing_data_filters_and_isolation(client):
    _setup_network(client)
    # Filters: depth 1 excludes grand; type filter; event_types filter.
    d1 = client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution", params={"depth": 1}).json()
    assert {e["entity_id"] for e in d1["entity_contributions"]} == {"E-RC-ROOT", "E-RC-CHILD"}
    typed = client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution",
                       params={"depth": 2, "types": "PARENT_SUBSIDIARY"}).json()
    assert {e["entity_id"] for e in typed["entity_contributions"]} == {"E-RC-ROOT", "E-RC-CHILD"}
    only_fin = client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution",
                          params={"depth": 1, "event_types": "financial_distress"}).json()
    assert [x["event_id"] for x in only_fin["by_event"]["rows"]] == ["ev-rc-fin"]
    assert client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution", params={"depth": 0}).status_code == 422
    assert client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution", params={"depth": 5}).status_code == 422
    assert client.get("/api/agent6/entities/E-RC-ROOT/risk-contribution", params={"types": "BOGUS"}).status_code == 422

    # Isolation: unrelated enterprise sees only itself.
    other = client.get("/api/agent6/entities/E-RC-OTHER/risk-contribution", params={"depth": 2}).json()
    assert {e["entity_id"] for e in other["entity_contributions"]} == {"E-RC-OTHER", "E-RC-OTHER-X"}
    assert not ({"E-RC-ROOT", "E-RC-CHILD", "E-RC-GRAND"} & {e["entity_id"] for e in other["entity_contributions"]})

    # No facilities, no snapshot, no relationships: nothing is invented.
    _assess(client, "E-RC-EMPTY", dims(financial_risk=40.0))
    empty = client.get("/api/agent6/entities/E-RC-EMPTY/risk-contribution", params={"depth": 2}).json()
    assert empty["by_currency"] == [] and empty["currencies"] == []
    assert len(empty["entity_contributions"]) == 1 and empty["entity_contributions"][0]["exposure_by_currency"] == []
    # Wave 2D-02 (SV-02): no exposure currency at all -> score-only dimension decomposition must still be returned.
    dd = empty["dimension_decomposition"]
    assert dd["mode"] == "SCORE_ONLY_NO_EXPOSURE"
    assert dd["has_recorded_exposure"] is False and dd["has_exposure_weighted_contribution"] is False
    assert dd["is_expected_loss"] is False and dd["is_actual_economic_loss"] is False
    assert [(r["dimension"], r["weighted_score"]) for r in dd["rows"]] == [("financial_risk", 40.0)]
    assert dd["rows"][0]["contribution_pct"] == 100.0 and "SCORE_ONLY_NO_EXPOSURE" in dd["basis"]
    assert empty["has_recorded_exposure"] is False and empty["has_exposure_weighted_contribution"] is False
    assert any("SCORE_ONLY_NO_EXPOSURE" in g for g in empty["gaps"])
    assert any("No active credit facility" in g for g in empty["gaps"])
    assert any("No related enterprises" in g for g in empty["gaps"])
    # A related enterprise with exposure but no Agent 5 snapshot: exposure contribution available, risk-weighted unavailable.
    _facility(client, "E-RC-NOSNAP", outstanding_amount=300.0, limit_amount=400.0)
    rn = _rel(client, "E-RC-EMPTY", target_entity_id="E-RC-NOSNAP", relationship_type="CUSTOM",
              relation_basis="INFERRED", confidence="LOW", source_reference=None, evidence_refs=[])
    mixed = client.get("/api/agent6/entities/E-RC-EMPTY/risk-contribution", params={"depth": 1}).json()
    usd = {b["currency"]: b for b in mixed["by_currency"]}["USD"]
    assert usd["totals"]["recorded_outstanding_exposure"] == 300.0
    assert usd["totals"]["risk_weighted_impact"] is None
    wr = {x["entity_id"]: x for x in usd["risk_weighted_contribution"]}
    assert wr["E-RC-NOSNAP"]["risk_weighted_impact"] is None and wr["E-RC-NOSNAP"]["risk_weighted_share"] is None
    ex = {x["entity_id"]: x for x in usd["exposure_contribution"]}
    assert ex["E-RC-NOSNAP"]["exposure_share"] == 1.0 and "E-RC-EMPTY" not in ex
    origin_row = next(e for e in mixed["entity_contributions"] if e["entity_id"] == "E-RC-EMPTY")
    assert origin_row["exposure_by_currency"] == [] and origin_row["missing"]
    assert any("Agent 5 risk score is unavailable" in g for g in mixed["gaps"])
    # No-event entity: by_event rows empty with gap, no fabricated events.
    assert empty["by_event"]["rows"] == []
    assert any("No Agent 5 risk events" in g for g in empty["gaps"])
    # Origin without facilities has no currency bucket; related facility-only enterprise still produces a currency breakdown.
    assert mixed["currencies"] == ["USD"]


def test_risk_contribution_score_only_fallback_and_exposure_variants(client):
    # 1) No facilities, no relationships, Agent 5 scores present -> score-only top-level fallback, no fabricated currency/exposure.
    _assess(client, "E-RC-SONLY", dims(financial_risk=60.0, legal_regulatory_risk=30.0))
    r = client.get("/api/agent6/entities/E-RC-SONLY/risk-contribution", params={"depth": 2}).json()
    assert r["currencies"] == [] and r["by_currency"] == []
    dd = r["dimension_decomposition"]
    assert dd["mode"] == "SCORE_ONLY_NO_EXPOSURE"
    assert dd["has_recorded_exposure"] is False and dd["has_exposure_weighted_contribution"] is False
    assert dd["is_expected_loss"] is False and dd["is_actual_economic_loss"] is False
    rows = {x["dimension"]: x for x in dd["rows"]}
    assert set(rows) == {"financial_risk", "legal_regulatory_risk"}
    assert rows["financial_risk"]["weighted_score"] == 60.0 and rows["financial_risk"]["contribution_pct"] == round(60 / 90 * 100, 2)
    assert rows["legal_regulatory_risk"]["weighted_score"] == 30.0 and rows["legal_regulatory_risk"]["contribution_pct"] == round(30 / 90 * 100, 2)
    assert "not exposure-weighted" in dd["basis"].lower() or "SCORE_ONLY_NO_EXPOSURE" in dd["basis"]
    assert all(e["exposure_by_currency"] == [] for e in r["entity_contributions"])

    # 2) Facility exists but no valid outstanding -> currency bucket exists, by_dimension uses SCORE_ONLY_NO_EXPOSURE; no zero-filled exposure.
    _assess(client, "E-RC-NOOUT", dims(financial_risk=60.0, legal_regulatory_risk=30.0))
    _facility(client, "E-RC-NOOUT", limit_amount=500.0, outstanding_amount=None)
    r2 = client.get("/api/agent6/entities/E-RC-NOOUT/risk-contribution", params={"depth": 1}).json()
    assert r2["currencies"] == ["USD"] and r2["has_recorded_exposure"] is False and r2["has_exposure_weighted_contribution"] is False
    usd = {b["currency"]: b for b in r2["by_currency"]}["USD"]
    assert usd["totals"]["recorded_outstanding_exposure"] is None and usd["totals"]["entities_with_recorded_outstanding"] == 0
    assert usd["by_dimension"]["mode"] == "SCORE_ONLY_NO_EXPOSURE" and usd["by_dimension"]["has_exposure_weighted_contribution"] is False
    drows = {x["dimension"]: x for x in usd["by_dimension"]["rows"]}
    assert drows["financial_risk"]["contribution_pct"] == round(60 / 90 * 100, 2) and drows["legal_regulatory_risk"]["contribution_pct"] == round(30 / 90 * 100, 2)
    assert r2["dimension_decomposition"]["mode"] == "SCORE_ONLY_NO_EXPOSURE" and r2["dimension_decomposition"]["rows"] == []
    assert r2["dimension_decomposition"]["is_expected_loss"] is False and r2["dimension_decomposition"]["is_actual_economic_loss"] is False
    assert all(x["outstanding"] is None for b in r2["by_currency"] for x in b["exposure_contribution"])
    assert all(x["risk_weighted_impact"] is None for b in r2["by_currency"] for x in b["risk_weighted_contribution"])
    assert all("not expected" in x.lower() or "not an expected" in x.lower() or "no exposure" in x.lower() for x in [r2["dimension_decomposition"]["note"]])

    # 3) Valid exposure -> per-currency exposure-weighted dimension decomposition unchanged; top-level fallback not applied.
    _assess(client, "E-RC-VALID", dims(financial_risk=80.0, legal_regulatory_risk=60.0, reputation_risk=40.0))
    _facility(client, "E-RC-VALID", outstanding_amount=1000.0, limit_amount=1500.0)
    r3 = client.get("/api/agent6/entities/E-RC-VALID/risk-contribution", params={"depth": 1}).json()
    assert r3["has_recorded_exposure"] is True and r3["has_exposure_weighted_contribution"] is True
    assert r3["dimension_decomposition"]["mode"] == "PER_CURRENCY_EXPOSURE_WEIGHTED" and r3["dimension_decomposition"]["rows"] == []
    usd3 = {b["currency"]: b for b in r3["by_currency"]}["USD"]
    assert usd3["totals"]["recorded_outstanding_exposure"] == 1000.0
    assert usd3["by_dimension"]["mode"] == "EXPOSURE_WEIGHTED" and usd3["by_dimension"]["has_exposure_weighted_contribution"] is True
    dr3 = {x["dimension"]: x for x in usd3["by_dimension"]["rows"]}
    for d in ("financial_risk", "legal_regulatory_risk", "reputation_risk"):
        assert dr3[d]["weighted_score"] == round(1000.0 * float(r3["entity_contributions"][0]["agent5_dimension_scores"][d]), 2)

    # 4) Partial Agent 5 dimension scores: missing scores are omitted, never zero-filled; shares use available scores only.
    _assess(client, "E-RC-PARTIAL", dims(financial_risk=80.0))
    _facility(client, "E-RC-PARTIAL", outstanding_amount=100.0, limit_amount=200.0)
    r4 = client.get("/api/agent6/entities/E-RC-PARTIAL/risk-contribution", params={"depth": 1}).json()
    dims4 = {x["dimension"]: x for x in {b["currency"]: b for b in r4["by_currency"]}["USD"]["by_dimension"]["rows"]}
    assert set(dims4) == {"financial_risk"} and dims4["financial_risk"]["contribution_pct"] == 100.0

    # 5) Network node without recorded exposure: excluded from exposure shares/weights, no fabricated exposure; root remains sole contributor.
    _assess(client, "E-RC-NETROOT", dims(financial_risk=70.0, legal_regulatory_risk=50.0))
    _assess(client, "E-RC-NETLEAF", dims(legal_regulatory_risk=55.0))
    _facility(client, "E-RC-NETROOT", outstanding_amount=400.0, limit_amount=500.0)
    _rel(client, "E-RC-NETROOT", target_entity_id="E-RC-NETLEAF", relationship_type="RELATED_PARTY",
         relation_basis="INFERRED", confidence="MEDIUM", source_reference=None, evidence_refs=[])
    r5 = client.get("/api/agent6/entities/E-RC-NETROOT/risk-contribution", params={"depth": 1}).json()
    ents5 = {e["entity_id"]: e for e in r5["entity_contributions"]}
    assert set(ents5) == {"E-RC-NETROOT", "E-RC-NETLEAF"}
    assert ents5["E-RC-NETLEAF"]["exposure_by_currency"] == [] and ents5["E-RC-NETLEAF"]["agent5_risk_score"] is not None
    usd5 = {b["currency"]: b for b in r5["by_currency"]}["USD"]
    exp5 = {x["entity_id"]: x for x in usd5["exposure_contribution"]}
    assert set(exp5) == {"E-RC-NETROOT"} and exp5["E-RC-NETROOT"]["exposure_share"] == 1.0
    wr5 = {x["entity_id"]: x for x in usd5["risk_weighted_contribution"]}
    # Network leaf without recorded exposure is never zero-filled into exposure/weighted contribution rows.
    assert "E-RC-NETLEAF" not in exp5 and "E-RC-NETLEAF" not in wr5
    assert set(wr5) == {"E-RC-NETROOT"} and wr5["E-RC-NETROOT"]["risk_weighted_share"] == 1.0
    # Dimension weights only include entities with recorded exposure in that currency (leaf has no outstanding).
    dims5 = {x["dimension"]: x for x in usd5["by_dimension"]["rows"]}
    assert set(dims5) == {"financial_risk", "legal_regulatory_risk"}
    assert dims5["financial_risk"]["weighted_score"] == round(400.0 * 70.0, 2)
    assert dims5["legal_regulatory_risk"]["weighted_score"] == round(400.0 * 50.0, 2)  # leaf's legal score not added without exposure

    # 6) Multi-currency: each currency is isolated (no cross-currency sum); exposure decomposition remains per currency.
    _assess(client, "E-RC-MULTI", dims(financial_risk=70.0, legal_regulatory_risk=30.0))
    _facility(client, "E-RC-MULTI", currency="USD", outstanding_amount=1000.0, limit_amount=1200.0)
    _facility(client, "E-RC-MULTI", currency="EUR", outstanding_amount=500.0, limit_amount=600.0)
    r6 = client.get("/api/agent6/entities/E-RC-MULTI/risk-contribution", params={"depth": 1}).json()
    assert sorted(b["currency"] for b in r6["by_currency"]) == ["EUR", "USD"]
    totals6 = {b["currency"]: b["totals"]["recorded_outstanding_exposure"] for b in r6["by_currency"]}
    assert totals6 == {"USD": 1000.0, "EUR": 500.0}
    assert r6["has_recorded_exposure"] is True and r6["dimension_decomposition"]["mode"] == "PER_CURRENCY_EXPOSURE_WEIGHTED"
    for b in r6["by_currency"]:
        d = {x["dimension"]: x for x in b["by_dimension"]["rows"]}
        assert d["financial_risk"]["contribution_pct"] == 70.0 and d["legal_regulatory_risk"]["contribution_pct"] == 30.0

    # 7) Direct and indirect layer still computed with fallback flags present.
    assert r6["dimension_decomposition"]["is_expected_loss"] is False and r6["dimension_decomposition"]["is_actual_economic_loss"] is False
    assert "direct_indirect" in usd5 and usd5["direct_indirect"]["direct_layer"]["recorded_outstanding_exposure"] == 400.0


def test_risk_contribution_terminology_is_linear_weighted_not_euler_style(client):
    """Wave 2D-05 (SV-03): wording accurately describes deterministic linear weighted component contribution."""
    import json
    import re
    _event(client, "ev-term", "E-RC-TERM", "lawsuit", "legal_regulatory_risk")
    _assess(client, "E-RC-TERM", dims(financial_risk=70.0, legal_regulatory_risk=50.0))
    _facility(client, "E-RC-TERM", outstanding_amount=500.0, limit_amount=700.0)
    r = client.get("/api/agent6/entities/E-RC-TERM/risk-contribution", params={"depth": 1}).json()
    text = json.dumps(r).lower()
    assert "euler-style" not in text and "euler additive" not in text and "euler decomposition" not in text
    # Any mention of Euler must sit in an explicit negation clause ("not ... Euler/covariance ...").
    for m in re.finditer("euler", text):
        assert "not " in text[max(0, m.start() - 80):m.start()], text[max(0, m.start() - 80):m.start() + 40]
    usd = {b["currency"]: b for b in r["by_currency"]}["USD"]
    assert "linear weighted component contribution" in usd["risk_weighted_contribution"][0]["basis"].lower()
    assert "not riskfolio" in usd["risk_weighted_contribution"][0]["basis"].lower()
    assert "linear-weighted" in r["basis"].lower()
    assert "riskfolio" in r["by_event"]["basis"].lower() or "linear" in r["by_event"]["basis"].lower()
