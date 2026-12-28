"""Agent 6 — Wave 2C Module 03 tests: scenario builder, network simulation, stress, sensitivity, comparison."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.agents.agent5.models.corporate_entities import AssessmentContextSnapshot
from app.agents.agent5.services.dimensions import DIMENSION_KEYS
from app.agents.agent6.models import A6ExposureScenario, A6ScenarioRun
from app.agents.agent6.services import core, risk_contribution as rc_mod
from app.shared.core.database import SessionLocal

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}


def dims(**kw):
    out = {k: None for k in DIMENSION_KEYS}
    out.update(kw)
    return out


def _event(client, event_id, entity_id, event_type="lawsuit", dimension_id=None, event_time="2026-12-10T09:00:00Z"):
    body = {"event_id": event_id, "entity_id": entity_id, "event_type": event_type,
            "event_time": event_time if isinstance(event_time, str) else event_time.isoformat(),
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


def _facility(client, entity_id, outstanding):
    r = client.post(f"/api/agent6/entities/{entity_id}/facilities", json={
        "facility_type": "TERM_LOAN", "status": "ACTIVE", "currency": "USD", "limit_amount": outstanding * 1.5,
        "outstanding_amount": outstanding,
        "maturity_date": (datetime.now(timezone.utc).date() + timedelta(days=90)).isoformat(),
    })
    assert r.status_code == 201, r.text
    return r.json()


def _rel(client, entity_id, target, rtype, basis, confidence, ref="Registry filing"):
    body = {"target_entity_id": target, "relationship_type": rtype, "direction": "OUTBOUND" if basis == "CONFIRMED" else "BIDIRECTIONAL",
            "relation_basis": basis, "confidence": confidence, "source_reference": ref if basis == "CONFIRMED" else None,
            "evidence_refs": [] if basis == "CONFIRMED" else [f"evd-{entity_id}"], "valid_from": "2025-01-01"}
    r = client.post(f"/api/agent6/entities/{entity_id}/relationships", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _setup(client):
    for eid, fin, legal in (("E-SC-ROOT", 80.0, 60.0), ("E-SC-CHILD", 55.0, 35.0), ("E-SC-GRAND", 45.0, 25.0),
                            ("E-SC-OTHER", 50.0, 30.0)):
        _event(client, f"ev-{eid}", eid, "lawsuit", "legal_regulatory_risk")
        _evidence(client, f"evd-{eid}", f"ev-{eid}")
        _assess(client, eid, dims(financial_risk=fin, legal_regulatory_risk=legal, reputation_risk=40.0))
    _facility(client, "E-SC-ROOT", 1000.0)
    _facility(client, "E-SC-CHILD", 500.0)
    _facility(client, "E-SC-GRAND", 200.0)
    _facility(client, "E-SC-OTHER", 700.0)
    _rel(client, "E-SC-ROOT", "E-SC-CHILD", "PARENT_SUBSIDIARY", "CONFIRMED", "HIGH")
    _rel(client, "E-SC-CHILD", "E-SC-GRAND", "SUPPLIER_BUYER", "INFERRED", "MEDIUM")


def _counts():
    db = SessionLocal()
    try:
        return db.query(A6ExposureScenario).count(), db.query(A6ScenarioRun).count()
    finally:
        db.close()


def _base_potential(client, entity_id, **kw):
    body = {"name": f"probe {entity_id}", "scenario_type": "CUSTOM", "dimension_threshold": 40, "affected_fraction": 1, "loss_rate": 0.2}
    body.update(kw)
    r = client.post(f"/api/agent6/entities/{entity_id}/scenarios", json=body)
    assert r.status_code == 201, r.text
    return r.json()["potentially_affected_exposure"]


def _create(client, entity_id, **kw):
    body = {"name": "Scenario", "scenario_type": "CUSTOM", "dimension_threshold": 40, "affected_fraction": 1}
    body.update(kw)
    r = client.post(f"/api/agent6/entities/{entity_id}/scenarios", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_scenario_builder_network_simulation_assumptions_and_history(client):
    _setup(client)
    p_root = _base_potential(client, "E-SC-ROOT")
    p_child = _base_potential(client, "E-SC-CHILD")
    p_grand = _base_potential(client, "E-SC-GRAND")
    root = _create(client, "E-SC-ROOT", name="Network base", loss_rate=0.2, network_depth=2,
                   exposure_change_pct=10, duration_months=3, confidence_scale=0.5)
    sid = root["scenario_id"]
    assert root["network_enabled"] is True
    net = root["network"]
    assert net["enabled"] is True and net["depth"] == 2 and net["included_entity_count"] == 3
    assert [e["entity_id"] for e in net["entities"]] == ["E-SC-ROOT", "E-SC-CHILD", "E-SC-GRAND"]
    assert net["confidence_scale"] == 0.5 and net["loss_rate_supplied"] == 0.2
    ents = {e["entity_id"]: e for e in net["entities"]}
    factor = 1.1
    weights = {"E-SC-ROOT": 1.0, "E-SC-CHILD": 0.5, "E-SC-GRAND": 0.1875}  # 0.75×0.5×0.5 for grand
    base_pots = {"E-SC-ROOT": p_root, "E-SC-CHILD": p_child, "E-SC-GRAND": p_grand}
    for eid, row in ents.items():
        assert row["path_weight"] == weights[eid]
        x = next(x for x in row["exposures"] if x["currency"] == "USD")
        adjusted = round(base_pots[eid] * factor, 2)
        weighted = round(adjusted * weights[eid], 2)
        est = round(adjusted * 0.2, 2)
        w_est = round(weighted * 0.2, 2)
        assert x["adjusted_potentially_affected_exposure"] == adjusted
        assert x["weighted_potentially_affected_exposure"] == weighted
        assert x["estimated_loss"] == est
        assert x["weighted_estimated_loss"] == w_est
        assert x["duration_scaled_estimated_loss"] == round(w_est * 3, 2)
    # Base result contract remains intact; new adjusted fields are additive and assumptions labelled.
    assert root["adjusted_potentially_affected_exposure"] == round(p_root * factor, 2)
    assert root["adjusted_estimated_loss"] == round(p_root * factor * 0.2, 2)
    assert root["duration_scaled_estimated_loss"] == round(p_root * factor * 0.2 * 3, 2)
    assert set(root["labels"].keys()) == {"actual_outstanding_exposure", "potentially_affected_exposure", "estimated_loss"}
    assert root["builder_labels"]["adjusted_potentially_affected_exposure"] == "ASSUMPTION_BASED"
    assert any("USER_ASSUMPTION" in n for n in root["assumption_notes"])
    assert root["user_assumptions"] == [] and root["scenario_builder"]["exposure_change_pct"] == 10
    # Network totals per currency equal sums of entity values.
    usd = {x["currency"]: x for x in net["by_currency"]}["USD"]
    assert usd["entities_in_currency"] == 3 and usd["partial"] is False
    assert usd["actual_outstanding_exposure"] == 1700.0
    assert usd["weighted_potentially_affected_exposure"] == round(sum(round(base_pots[e] * factor * weights[e], 2) for e in weights), 2)
    assert usd["weighted_estimated_loss"] == round(usd["weighted_potentially_affected_exposure"] * 0.2, 2)
    assert usd["duration_scaled_weighted_loss"] == round(usd["weighted_estimated_loss"] * 3, 2)
    top = {t["currency"]: t["top"] for t in net["top_entities_by_currency"]}["USD"]
    assert top[0]["entity_id"] in weights and len(top) == 3
    vals = [t["weighted_potentially_affected_exposure"] for t in top]
    assert vals == sorted(vals, reverse=True)
    # Module 02 risk contribution summary is reused in the scenario result.
    rc = net["risk_contribution_summary"]
    assert rc["methodology_version"] == "A6_RISK_CONTRIBUTION_V1" and rc["by_currency"]
    assert set(rc["concepts"].keys()) == {"risk_score", "impact", "exposure", "confidence"}
    # Initial run history.
    runs = client.get(f"/api/agent6/scenarios/{sid}/runs").json()
    assert runs["total"] == 1 and runs["items"][0]["run_number"] == 1
    assert runs["items"][0]["result"]["network"]["depth"] == 2
    # Edit scenario: re-run, history grows, network depth/parameters change.
    patched = client.patch(f"/api/agent6/scenarios/{sid}", json={"name": "Network base edited", "description": "edited",
                                                                 "loss_rate": 0.3, "network_depth": 1})
    assert patched.status_code == 200, patched.text
    pj = patched.json()
    assert pj["name"] == "Network base edited" and pj["description"] == "edited"
    assert pj["network"]["depth"] == 1 and pj["network"]["included_entity_count"] == 2 and pj["estimated_loss"] is not None
    assert pj["latest_run"]["run_number"] == 2
    runs2 = client.get(f"/api/agent6/scenarios/{sid}/runs").json()
    assert runs2["total"] == 2 and [r["run_number"] for r in runs2["items"]] == [2, 1]
    # Re-run the same scenario: deterministic identical result; history grows; no extra scenario row.
    run_resp = client.post(f"/api/agent6/scenarios/{sid}/run", json={})
    assert run_resp.status_code == 200, run_resp.text
    rj = run_resp.json()
    assert rj["run"]["run_number"] == 3
    assert rj["run"]["result"] == runs2["items"][0]["result"]
    assert rj["scenario"]["scenario_id"] == sid
    # Duplicate scenario: new id, name, independent run history.
    dup = client.post(f"/api/agent6/scenarios/{sid}/duplicate", json={"name": "Copied network"})
    assert dup.status_code == 201, dup.text
    dj = dup.json()
    assert dj["scenario_id"] != sid and dj["name"] == "Copied network"
    dup_runs = client.get(f"/api/agent6/scenarios/{dj['scenario_id']}/runs").json()
    assert dup_runs["total"] == 1 and dup_runs["items"][0]["run_number"] == 1
    # Delete removes scenario + its run history.
    assert client.delete(f"/api/agent6/scenarios/{sid}").status_code == 200
    assert client.get(f"/api/agent6/scenarios/{sid}/runs").status_code == 404
    db = SessionLocal()
    try:
        assert db.query(A6ScenarioRun).filter(A6ScenarioRun.scenario_id == sid).count() == 0
    finally:
        db.close()


def test_scenario_affected_entities_severity_and_assumptions(client):
    _setup(client)
    # severity CRITICAL with no explicit shock -> derived +20 shock clearly labelled; affected_entities limits network.
    r = _create(client, "E-SC-ROOT", name="Severe child only", loss_rate=0.1, network_depth=2,
                affected_entities=["E-SC-CHILD"], severity="CRITICAL",
                user_assumptions=["Assumes supplier disruption lasts one quarter"])
    assert r["parameters"]["score_shock"] == 20.0 and r["scenario_builder"]["severity"] == "CRITICAL"
    net = r["network"]
    assert [e["entity_id"] for e in net["entities"]] == ["E-SC-ROOT", "E-SC-CHILD"]
    assert net["excluded_entities"] == ["E-SC-GRAND"]
    assert any("USER_ASSUMPTION: severity" in n for n in r["assumption_notes"])
    assert any("Assumes supplier disruption lasts one quarter" in n for n in r["assumption_notes"])
    assert r["user_assumptions"] == ["Assumes supplier disruption lasts one quarter"]
    assert any("affected_entities selection" in g for g in net["gaps"])
    # Explicit score_shock wins over severity-derived shock.
    r2 = _create(client, "E-SC-ROOT", name="Severity label only", score_shock=5, severity="LOW", network_depth=0)
    assert r2["parameters"]["score_shock"] == 5.0
    assert any("explicit score_shock" in n for n in r2["assumption_notes"])
    assert r2["network"]["enabled"] is False and r2["network_enabled"] is False
    # Validation errors (422): unreachable affected entity, bad network depth/scale/pct/duration.
    base = {"name": "bad", "scenario_type": "CUSTOM", "dimension_threshold": 40, "affected_fraction": 1}
    for bad in (
        {**base, "network_depth": 2, "affected_entities": ["E-SC-NOPE"]},
        {**base, "network_depth": 4},
        {**base, "network_depth": 1, "confidence_scale": 2.0},
        {**base, "exposure_change_pct": 150},
        {**base, "duration_months": 0},
        {**base, "network_depth": 2, "network_types": ["BOGUS"]},
    ):
        assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios", json=bad).status_code == 422, bad


def test_stress_testing_cases_custom_deterministic_and_read_only(client):
    _setup(client)
    before = _counts()
    body = {"base_parameters": {"dimension_threshold": 40, "affected_fraction": 1, "loss_rate": 0.2, "network_depth": 1},
            "custom_cases": [{"label": "Supply shock severe", "parameters": {"score_shock": 30, "affected_fraction": 0.75}}]}
    r = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/stress-test", json=body)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["methodology_version"] == "AGENT6_SCENARIO_STRESS_TEST_V1" and data["read_only"] is True
    cases = {c["case_id"]: c for c in data["cases"]}
    assert list(cases) == ["best", "base", "worst", "custom-1"] and data["case_count"] == 4
    assert cases["best"]["case_type"] == "BEST_CASE" and cases["best"]["parameters"]["dimension_threshold"] == 50.0
    assert cases["best"]["parameters"]["affected_fraction"] == 0.5 and cases["best"]["parameters"]["score_shock"] == -10.0
    assert cases["base"]["case_type"] == "BASE_CASE" and cases["base"]["parameters"]["dimension_threshold"] == 40.0
    assert cases["worst"]["case_type"] == "WORST_CASE" and cases["worst"]["parameters"]["dimension_threshold"] == 30.0
    assert cases["worst"]["parameters"]["affected_fraction"] == 1.0 and cases["worst"]["parameters"]["score_shock"] == 10.0
    custom = cases["custom-1"]
    assert custom["label"] == "Supply shock severe" and custom["case_type"] == "CUSTOM_STRESS"
    assert custom["parameters"]["score_shock"] == 30.0 and custom["parameters"]["affected_fraction"] == 0.75
    for c in data["cases"]:
        s = c["summary"]
        assert s["network_enabled"] is True and s["network_by_currency"]
        assert {"potentially_affected_exposure", "adjusted_potentially_affected_exposure", "estimated_loss",
                "adjusted_estimated_loss", "duration_scaled_estimated_loss", "assumption_notes", "data_gaps"} <= set(s)
        assert c["result"]["network"]["enabled"] is True and c["result"]["scenario_separation_note"]
    # Deterministic repeat: identical summaries.
    r2 = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/stress-test", json=body).json()
    assert [c["summary"] for c in r2["cases"]] == [c["summary"] for c in data["cases"]]
    assert _counts() == before  # read-only: no scenarios/runs persisted
    # Validation: unknown custom parameter, too many custom cases.
    bad = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/stress-test",
                      json={"custom_cases": [{"label": "x", "parameters": {"bogus": 1}}]})
    assert bad.status_code == 422
    too_many = [{"label": f"c{i}"} for i in range(11)]
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/stress-test", json={"custom_cases": too_many}).status_code == 422


def test_sensitivity_analysis_parameter_sweeps_and_validation(client):
    _setup(client)
    before = _counts()
    base = {"dimension_threshold": 40, "affected_fraction": 1, "loss_rate": 0.2, "network_depth": 1}
    r = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                    json={"parameter": "dimension_threshold", "base_parameters": base})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["methodology_version"] == "AGENT6_SCENARIO_SENSITIVITY_V1" and d["read_only"] is True
    assert d["values"] == [20.0, 30.0, 40.0, 50.0, 60.0] and d["row_count"] == 5
    pots = [row["potentially_affected_exposure"] for row in d["rows"]]
    assert all(p is not None for p in pots) and pots == sorted(pots, reverse=True)  # lower threshold affects more exposure
    assert all(row["result_summary"]["network_by_currency"] for row in d["rows"])
    # exposure_change_pct sweep: adjusted potentially-affected exposure increases with pct.
    r2 = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                     json={"parameter": "exposure_change_pct", "values": [-20, 0, 20], "base_parameters": base}).json()
    assert [row["value"] for row in r2["rows"]] == [-20.0, 0.0, 20.0]
    adj = [row["adjusted_potentially_affected_exposure"] for row in r2["rows"]]
    assert adj[0] <= adj[1] <= adj[2] and adj[2] > adj[0]
    # confidence_scale sweep: higher scale increases network weighted exposure.
    r3 = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                     json={"parameter": "confidence_scale", "values": [0.25, 1.0], "base_parameters": base}).json()
    w = [row["network_by_currency"][0]["weighted_potentially_affected_exposure"] for row in r3["rows"]]
    assert w[0] <= w[1] and w[1] > w[0]
    # network_depth sweep includes depth 0 (network disabled) and depth 1/2.
    r4 = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                     json={"parameter": "network_depth", "values": [0, 1, 2], "base_parameters": base}).json()
    assert [row["value"] for row in r4["rows"]] == [0, 1, 2]
    assert r4["rows"][0]["result_summary"]["network_enabled"] is False and r4["rows"][1]["result_summary"]["network_enabled"] is True
    # Deterministic repeat of the threshold sweep.
    r_again = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                          json={"parameter": "dimension_threshold", "base_parameters": base}).json()
    assert r_again["rows"] == d["rows"]
    assert _counts() == before
    # Validation.
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                       json={"parameter": "bogus", "base_parameters": base}).status_code == 422
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                       json={"parameter": "dimension_threshold", "values": [], "base_parameters": base}).status_code == 422
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                       json={"parameter": "dimension_threshold", "values": list(range(1, 23)), "base_parameters": base}).status_code == 422
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/sensitivity-analysis",
                       json={"parameter": "network_depth", "values": [1.5], "base_parameters": base}).status_code == 422


def test_scenario_comparison_entity_dimension_diffs_and_isolation(client):
    _setup(client)
    s1 = _create(client, "E-SC-ROOT", name="Base own", loss_rate=0.2)
    s2 = _create(client, "E-SC-ROOT", name="Network depth 2", loss_rate=0.2, network_depth=2, exposure_change_pct=10)
    s3 = _create(client, "E-SC-ROOT", name="Child only", loss_rate=0.1, network_depth=1, affected_entities=["E-SC-CHILD"])
    other = _create(client, "E-SC-OTHER", name="Other entity scenario")
    before = _counts()
    r = client.post("/api/agent6/entities/E-SC-ROOT/scenarios/compare",
                    json={"scenario_ids": [s1["scenario_id"], s2["scenario_id"], s3["scenario_id"]]})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["methodology_version"] == "AGENT6_SCENARIO_COMPARISON_V1"
    assert d["scenario_ids"] == [s1["scenario_id"], s2["scenario_id"], s3["scenario_id"]]
    assert d["baseline_scenario_id"] == s1["scenario_id"]
    sc = {x["scenario_id"]: x for x in d["scenarios"]}
    assert len(sc) == 3 and sc[s1["scenario_id"]]["deltas_vs_baseline"]["adjusted_potentially_affected_exposure"] == 0.0
    assert sc[s2["scenario_id"]]["summary"]["network_enabled"] is True and sc[s2["scenario_id"]]["risk_contribution"]
    assert sc[s2["scenario_id"]]["deltas_vs_baseline"]["adjusted_potentially_affected_exposure"] == round(
        sc[s2["scenario_id"]]["summary"]["adjusted_potentially_affected_exposure"] - sc[s1["scenario_id"]]["summary"]["adjusted_potentially_affected_exposure"], 2)
    assert sc[s2["scenario_id"]]["network_deltas_vs_baseline"]
    # Parameter differences.
    pdiff = {x["parameter"]: x for x in d["parameter_diff"]}
    assert pdiff["network_depth"]["differs"] is True and pdiff["network_depth"]["values"] == {
        s1["scenario_id"]: 0, s2["scenario_id"]: 2, s3["scenario_id"]: 1}
    assert pdiff["loss_rate"]["differs"] is True and pdiff["loss_rate"]["baseline_value"] == 0.2
    assert pdiff["dimension_threshold"]["differs"] is False
    # Related-entity comparison: grand exists in depth-2 scenario only; child in both network scenarios.
    ents = {e["entity_id"]: e for e in d["entity_comparison"]}
    assert "E-SC-CHILD" in ents and s2["scenario_id"] in ents["E-SC-CHILD"]["scenarios"] and s3["scenario_id"] in ents["E-SC-CHILD"]["scenarios"]
    assert "E-SC-GRAND" in ents and s2["scenario_id"] in ents["E-SC-GRAND"]["scenarios"] and s3["scenario_id"] not in ents["E-SC-GRAND"]["scenarios"]
    assert s2["scenario_id"] in ents["E-SC-ROOT"]["scenarios"] and "E-SC-OTHER" not in ents  # isolation
    # Risk-contribution comparison for network-enabled scenarios includes per-currency dimension decomposition.
    rc2 = {x["currency"]: x for x in sc[s2["scenario_id"]]["risk_contribution"]}["USD"]
    assert rc2["by_dimension"] and rc2["by_relationship_type"] and rc2["direct_indirect"]
    assert _counts() == before
    # Validation: foreign-entity scenario rejected, missing scenario 404, duplicates/single rejected.
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/compare",
                       json={"scenario_ids": [s1["scenario_id"], other["scenario_id"]]}).status_code == 422
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/compare",
                       json={"scenario_ids": [s1["scenario_id"], "scen-nope"]}).status_code == 404
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/compare",
                       json={"scenario_ids": [s1["scenario_id"]]}).status_code == 422
    assert client.post("/api/agent6/entities/E-SC-ROOT/scenarios/compare",
                       json={"scenario_ids": [s1["scenario_id"], s1["scenario_id"]]}).status_code == 422


def _append_missing_time_event(entity_id: str, event_id: str, event_type: str = "lawsuit", dimension: str = "financial_risk"):
    """Add an events_snapshot entry without event_time to the latest Agent 5 context snapshot (isolated test DB)."""
    db = SessionLocal()
    try:
        snap = core.latest_snapshot(db, entity_id)
        assert snap is not None
        ctx = db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == snap.snapshot_id).first()
        assert ctx is not None
        events = list(ctx.events_snapshot or [])
        events.append({"event_id": event_id, "event_type": event_type, "dimension_id": dimension,
                       "description": "event without event_time", "evidence_ids": []})
        ctx.events_snapshot = events
        db.commit()
    finally:
        db.close()


def test_event_window_days_event_types_scope_and_backward_compatibility(client):
    base = datetime.now(timezone.utc)
    # Root events: in-window lawsuit, out-of-window lawsuit, in-window other type; child/grand in-window; unrelated in-window.
    _event(client, "ev-win-in", "E-EV-ROOT", "lawsuit", "financial_risk", base - timedelta(days=5))
    _event(client, "ev-win-old", "E-EV-ROOT", "lawsuit", "financial_risk", base - timedelta(days=40))
    _event(client, "ev-win-type", "E-EV-ROOT", "financial_distress", "legal_regulatory_risk", base - timedelta(days=5))
    _event(client, "ev-win-child", "E-EV-CHILD", "lawsuit", "legal_regulatory_risk", base - timedelta(days=5))
    _event(client, "ev-win-grand", "E-EV-GRAND", "lawsuit", "reputation_risk", base - timedelta(days=5))
    _event(client, "ev-win-other", "E-EV-OTHER", "lawsuit", "financial_risk", base - timedelta(days=5))
    _assess(client, "E-EV-ROOT", dims(financial_risk=80.0, legal_regulatory_risk=60.0, reputation_risk=40.0))
    _assess(client, "E-EV-CHILD", dims(legal_regulatory_risk=55.0))
    _assess(client, "E-EV-GRAND", dims(legal_regulatory_risk=45.0))
    _assess(client, "E-EV-OTHER", dims(financial_risk=50.0))
    _facility(client, "E-EV-ROOT", 1000.0)
    _facility(client, "E-EV-CHILD", 300.0)
    _rel(client, "E-EV-ROOT", "E-EV-CHILD", "PARENT_SUBSIDIARY", "CONFIRMED", "HIGH")
    _rel(client, "E-EV-CHILD", "E-EV-GRAND", "SUPPLIER_BUYER", "INFERRED", "MEDIUM")
    _append_missing_time_event("E-EV-ROOT", "ev-win-notime")

    # 1) Network scenario: event_types + event_window_days filter; scope = origin + included network enterprises.
    s = _create(client, "E-EV-ROOT", name="Event window network", loss_rate=0.2, network_depth=2,
                event_types=["lawsuit"], event_window_days=30)
    ec = s["event_contribution"]
    ef = ec["filter"]
    assert ef["event_types"] == ["lawsuit"] and ef["event_window_days"] == 30
    assert ef["window_applied"] is True and ef["window_start"] and ef["window_end"] and ef["reference_time"]
    ref = datetime.fromisoformat(ef["reference_time"].replace("Z", "+00:00"))
    start = datetime.fromisoformat(ef["window_start"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(ef["window_end"].replace("Z", "+00:00"))
    assert end == ref and start == ref - timedelta(days=30) and ef["boundary_policy"] == "inclusive [start, end]"
    assert set(ec["scoped_entity_ids"]) == {"E-EV-ROOT", "E-EV-CHILD", "E-EV-GRAND"}
    ids = {r["event_id"] for r in ec["rows"]}
    assert ids == {"ev-win-in", "ev-win-child", "ev-win-grand"}
    assert {"ev-win-old", "ev-win-type", "ev-win-notime", "ev-win-other"} & ids == set()
    assert {r["entity_id"] for r in ec["rows"]} == {"E-EV-ROOT", "E-EV-CHILD", "E-EV-GRAND"}
    assert "E-EV-OTHER" not in ec["scoped_entity_ids"]
    assert ef["events_excluded_by_type"] >= 1 and ef["events_excluded_by_time_window"] >= 2 and ef["events_excluded_missing_time"] >= 1
    assert ef["events_included"] == 3 and ef["events_total_before_filter"] >= 6
    assert round(sum(r["contribution_pct"] for r in ec["rows"]), 1) == 100.0
    assert all(r.get("event_time") for r in ec["rows"])
    # Scenario-level event contribution must be reflected in the embedded Module 02 risk-contribution summary (origin scope).
    rc_sum = s["network"]["risk_contribution_summary"]
    rc_ev_ids = {r["event_id"] for r in rc_sum["by_event"]}
    assert rc_ev_ids == {"ev-win-in"}
    assert rc_sum["event_filter"]["event_window_days"] == 30 and rc_sum["event_filter"]["window_applied"] is True
    assert rc_sum["event_filter"]["events_excluded_missing_time"] == 1
    assert any("event_window_days 30" in n and "USER_ASSUMPTION" in n for n in s["assumption_notes"])
    assert any("event_window_days 30" in n for n in s["scenario_builder"]["assumptions_applied"])

    # 2) affected_entities selection narrows event scope (excluded enterprise events are never included).
    s_child = _create(client, "E-EV-ROOT", name="Event window child only", network_depth=2,
                      affected_entities=["E-EV-CHILD"], event_types=["lawsuit"], event_window_days=30)
    assert set(s_child["event_contribution"]["scoped_entity_ids"]) == {"E-EV-ROOT", "E-EV-CHILD"}
    assert {r["event_id"] for r in s_child["event_contribution"]["rows"]} == {"ev-win-in", "ev-win-child"}

    # 3) network_depth=0: event filter still applies and is visible at top level (no network needed).
    s_no_net = _create(client, "E-EV-ROOT", name="Event window no network", network_depth=0,
                       event_types=["lawsuit"], event_window_days=30)
    assert s_no_net["network"]["enabled"] is False
    assert {r["event_id"] for r in s_no_net["event_contribution"]["rows"]} == {"ev-win-in"}
    assert s_no_net["event_contribution"]["filter"]["window_applied"] is True

    # 4) Different event_types: only financial_distress events within window are included.
    s_type = _create(client, "E-EV-ROOT", name="Event type filter", network_depth=0,
                     event_types=["financial_distress"], event_window_days=30)
    assert [r["event_id"] for r in s_type["event_contribution"]["rows"]] == ["ev-win-type"]

    # 5) Old scenario without event_window_days: no time/type filter (backward compatible); missing event_time is allowed.
    s_old = _create(client, "E-EV-ROOT", name="Old scenario no window", network_depth=0)
    of = s_old["event_contribution"]["filter"]
    assert of["event_window_days"] is None and of["window_applied"] is False and of["boundary_policy"] == "no window filter (all snapshot events)"
    old_ids = {r["event_id"] for r in s_old["event_contribution"]["rows"]}
    assert {"ev-win-in", "ev-win-old", "ev-win-type", "ev-win-notime"} <= old_ids
    assert of["events_excluded_by_time_window"] == 0 and of["events_excluded_missing_time"] == 0

    # 6) Validation: invalid window values rejected.
    for bad in (0, 3651):
        resp = client.post("/api/agent6/entities/E-EV-ROOT/scenarios", json={
            "name": "bad window", "scenario_type": "CUSTOM", "dimension_threshold": 40, "affected_fraction": 1,
            "event_window_days": bad,
        })
        assert resp.status_code == 422
    assert client.get("/api/agent6/entities/E-EV-ROOT/risk-contribution", params={"event_window_days": 0}).status_code == 422


def test_event_window_bounds_missing_time_and_boundary_direct_helper(client):
    ref = datetime(2026, 12, 20, 12, 0, 0, tzinfo=timezone.utc)
    _event(client, "ev-b-start", "E-EV-BOUND", "lawsuit", "financial_risk", ref - timedelta(days=30))
    _event(client, "ev-b-before", "E-EV-BOUND", "lawsuit", "financial_risk", ref - timedelta(days=30) - timedelta(seconds=1))
    _event(client, "ev-b-end", "E-EV-BOUND", "lawsuit", "financial_risk", ref)
    _event(client, "ev-b-after", "E-EV-BOUND", "lawsuit", "financial_risk", ref + timedelta(seconds=1))
    _assess(client, "E-EV-BOUND", dims(legal_regulatory_risk=50.0))
    _append_missing_time_event("E-EV-BOUND", "ev-b-notime")
    db = SessionLocal()
    try:
        rows, gaps, meta = rc_mod.compute_event_contributions(
            db, ["E-EV-BOUND"], event_types=["lawsuit"], event_window_days=30, reference_time=ref,
        )
    finally:
        db.close()
    assert {r["event_id"] for r in rows} == {"ev-b-start", "ev-b-end"}  # inclusive [start, end]
    assert meta["window_start"] and meta["window_end"] and meta["window_applied"] is True
    assert meta["events_excluded_by_time_window"] == 3  # before, after, missing-time
    assert meta["events_excluded_missing_time"] == 1 and meta["events_included"] == 2
    assert any("without a parseable event_time" in g for g in gaps)
    # Pure bounds helper: inclusive boundaries.
    start, end = rc_mod.event_window_bounds(ref, 30)
    assert start == ref - timedelta(days=30) and end == ref
    # Different event_types via direct helper: only requested types included.
    db = SessionLocal()
    try:
        rows2, _g, meta2 = rc_mod.compute_event_contributions(
            db, ["E-EV-BOUND"], event_types=["financial_distress"], event_window_days=30, reference_time=ref,
        )
    finally:
        db.close()
    assert rows2 == [] and meta2["events_excluded_by_type"] == 5 and meta2["events_excluded_by_time_window"] == 0


def test_scenario_patch_and_run_explicit_null_semantics(client):
    _setup(client)
    s = _create(client, "E-SC-ROOT", name="Patch semantics", loss_rate=0.2, score_shock=10, network_depth=2,
                exposure_change_pct=10, duration_months=3, confidence_scale=0.5, severity="HIGH",
                event_types=["lawsuit"], event_window_days=30, affected_entities=["E-SC-CHILD"],
                user_assumptions=["Assume X"], thresholds=[20, 40, 60])
    sid = s["scenario_id"]
    assert s["parameters"]["loss_rate"] == 0.2 and s["parameters"]["score_shock"] == 10.0
    assert s["parameters"]["network_depth"] == 2 and s["parameters"]["event_window_days"] == 30

    # Omitted fields retain old values.
    omitted = client.patch(f"/api/agent6/scenarios/{sid}", json={"description": "only description"})
    assert omitted.status_code == 200, omitted.text
    p1 = omitted.json()["parameters"]
    assert p1["loss_rate"] == 0.2 and p1["score_shock"] == 10.0 and p1["network_depth"] == 2
    assert p1["exposure_change_pct"] == 10.0 and p1["duration_months"] == 3 and p1["confidence_scale"] == 0.5
    assert p1["event_window_days"] == 30 and p1["event_types"] == ["lawsuit"] and p1["affected_entities"] == ["E-SC-CHILD"]

    # Supplied valid values update only those fields.
    updated = client.patch(f"/api/agent6/scenarios/{sid}", json={"loss_rate": 0.3, "score_shock": 15, "network_depth": 1})
    assert updated.status_code == 200, updated.text
    p2 = updated.json()["parameters"]
    assert p2["loss_rate"] == 0.3 and p2["score_shock"] == 15.0 and p2["network_depth"] == 1
    assert p2["exposure_change_pct"] == 10.0 and p2["duration_months"] == 3 and p2["event_window_days"] == 30

    # Explicit null clears optional fields / resets network_depth to default 0 (no silent ignore).
    cleared = client.patch(f"/api/agent6/scenarios/{sid}", json={
        "loss_rate": None, "score_shock": None, "exposure_change_pct": None, "duration_months": None,
        "confidence_scale": None, "severity": None, "network_depth": None, "event_window_days": None,
        "affected_entities": None, "event_types": None, "user_assumptions": None, "thresholds": None,
    })
    assert cleared.status_code == 200, cleared.text
    cj = cleared.json()
    pc = cj["parameters"]
    assert pc["loss_rate"] is None and pc["score_shock"] is None and pc["exposure_change_pct"] is None
    assert pc["duration_months"] is None and pc["confidence_scale"] is None and pc["severity"] is None
    assert pc["network_depth"] == 0 and pc["event_window_days"] is None
    assert pc["affected_entities"] == [] and pc["event_types"] == [] and pc["user_assumptions"] == []
    assert cj["adjusted_estimated_loss"] is None and cj["duration_scaled_estimated_loss"] is None
    assert cj["network"]["enabled"] is False and cj["event_contribution"]["filter"]["event_window_days"] is None
    assert cj["user_assumptions"] == [] and "Assume X" not in (cj.get("assumption_notes") or [])
    assert cj["parameters"].get("thresholds_used") != [20, 40, 60]  # explicit null restored default thresholds

    # Explicit null for required / non-clearable fields -> 422, scenario unchanged.
    before = client.get(f"/api/agent6/scenarios/{sid}").json()
    for bad in ({"name": None}, {"scenario_type": None}, {"dimension_threshold": None}, {"affected_fraction": None}):
        resp = client.patch(f"/api/agent6/scenarios/{sid}", json=bad)
        assert resp.status_code == 422, (bad, resp.status_code, resp.text)
    after = client.get(f"/api/agent6/scenarios/{sid}").json()
    assert after["parameters"] == before["parameters"] and after["name"] == before["name"] and after["scenario_type"] == before["scenario_type"]

    # run_scenario uses the same explicit-null semantics for parameters overrides.
    s2 = _create(client, "E-SC-ROOT", name="Run null semantics", loss_rate=0.2, score_shock=10, network_depth=2,
                 exposure_change_pct=10, duration_months=3, event_types=["lawsuit"], event_window_days=30)
    sid2 = s2["scenario_id"]
    run1 = client.post(f"/api/agent6/scenarios/{sid2}/run", json={"parameters": {"loss_rate": None, "score_shock": None, "network_depth": None, "duration_months": None}})
    assert run1.status_code == 200, run1.text
    p4 = run1.json()["scenario"]["parameters"]
    assert p4["loss_rate"] is None and p4["score_shock"] is None and p4["network_depth"] == 0 and p4["duration_months"] is None
    assert p4["exposure_change_pct"] == 10.0 and p4["event_window_days"] == 30 and p4["event_types"] == ["lawsuit"]  # omitted retain
    assert run1.json()["scenario"]["network"]["enabled"] is False
    # Valid override retains omitted fields.
    run2 = client.post(f"/api/agent6/scenarios/{sid2}/run", json={"parameters": {"loss_rate": 0.4, "network_depth": 1}})
    assert run2.status_code == 200, run2.text
    p5 = run2.json()["scenario"]["parameters"]
    assert p5["loss_rate"] == 0.4 and p5["network_depth"] == 1 and p5["event_window_days"] == 30 and p5["exposure_change_pct"] == 10.0
    # Rejected null in run parameters (required field) -> 422.
    assert client.post(f"/api/agent6/scenarios/{sid2}/run", json={"parameters": {"dimension_threshold": None}}).status_code == 422


def test_compute_full_scenario_reuses_base_origin_result_without_duplicate_computation(client, monkeypatch):
    """Wave 2D-05 (SV-07): the origin base scenario result is computed once and reused by the network block."""
    _setup(client)
    from app.agents.agent6.services import scenarios as base_scenarios
    calls: list[str] = []
    original = base_scenarios._compute

    def spy(db, entity_id, p):
        calls.append(entity_id)
        return original(db, entity_id, p)

    monkeypatch.setattr(base_scenarios, "_compute", spy)
    s = _create(client, "E-SC-ROOT", name="Reuse base result", loss_rate=0.2, network_depth=2)
    assert s["network"]["enabled"] is True and s["network"]["included_entity_count"] == 3
    # Origin computed exactly once; related entities computed once each (no duplicate origin computation).
    assert calls.count("E-SC-ROOT") == 1 and len(calls) == 3
    assert sorted(calls) == ["E-SC-CHILD", "E-SC-GRAND", "E-SC-ROOT"]
