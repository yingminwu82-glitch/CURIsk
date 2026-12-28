"""Phase 13A — Risk Change Intelligence tests (deterministic analysis + API)."""
from __future__ import annotations

import pytest

from app.agents.agent5.services import change_explainer as ce
from app.agents.agent5.services.change_intelligence import (
    DIMENSION_KEYS,
    analyze_snapshot_change,
    classify_data_nature,
    weighted_score,
)
from app.agents.agent5.services.weights import DEFAULT_WEIGHTS

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}


def _weights(**kw):
    w = {k: 0.0 for k in DIMENSION_KEYS}
    w.update(kw)
    total = sum(w.values())
    return {k: w[k] / total for k in DIMENSION_KEYS}


def _dims(**kw):
    return {k: kw.get(k) for k in DIMENSION_KEYS}


def _events(*items):
    out = []
    for i, item in enumerate(items):
        out.append({
            "event_id": item.get("event_id", f"evt-{i + 1}"),
            "event_type": item.get("event_type", "lawsuit"),
            "dimension_id": item.get("dimension_id", "legal_regulatory_risk"),
            "event_time": item.get("event_time", "2026-01-01T00:00:00Z"),
            "description": item.get("description", "x"),
            "event_cluster_id": item.get("event_cluster_id"),
            "evidence_ids": item.get("evidence_ids", []),
        })
    return out


def _evidence_items(mapping: dict[str, str], event_id="evt-1", source_url="https://example.test/a", reliability=0.8):
    """mapping: evidence_id -> verification_status."""
    return [
        {
            "evidence_id": eid, "event_id": event_id, "verification_status": status,
            "source_url": source_url, "source_reliability": reliability,
            "published_at": "2026-01-01T00:00:00Z", "verified_at": None,
            "contradiction_group_id": None, "verification_notes": f"source=Src {eid}",
            "source": f"Src {eid}", "created_at": "2026-01-01T00:00:00Z",
        }
        for eid, status in mapping.items()
    ]


def _bundle(sid, dims, weights=None, *, score=None, created="2026-01-01T00:00:00Z", event_items=None,
            evidence_items=None, status_basis="RECORDED_CONTEXT", events_basis="RECORDED_CONTEXT",
            presence=None, entity_id="E1", ec=None):
    w = weights or W_EQUAL
    computed = weighted_score({k: dims.get(k) for k in DIMENSION_KEYS}, w)
    ev_items = evidence_items or []
    return {
        "snapshot": {
            "snapshot_id": sid, "entity_id": entity_id,
            "risk_score": score if score is not None else (round(computed, 2) if computed is not None else None),
            "risk_level": "PENDING_APPROVAL", "created_at": created,
            "weights_snapshot": w, "dimension_scores_snapshot": dims,
            "evidence_confidence_snapshot": ec or {"confidence_score": 0.5, "verified_count": 0, "unverified_count": 0, "contradictory_count": 0, "coverage_ratio": 0.0},
            "model_version": "corporate_risk_v1", "schema_version": "1.0", "snapshot_reason": "ASSESSMENT", "task_id": None,
        },
        "events": {"basis": events_basis, "items": event_items or []},
        "evidence": {
            "status_basis": status_basis,
            "items": ev_items,
            "presence": presence if presence is not None else [
                {"evidence_id": e["evidence_id"], "event_id": e["event_id"], "verification_status": e["verification_status"],
                 "source_url": e["source_url"], "source_reliability": e["source_reliability"], "published_at": e["published_at"],
                 "created_at": e["created_at"], "source": e["source"]}
                for e in ev_items
            ],
        },
    }


# --- decomposition -----------------------------------------------------------
def test_data_only_change_is_exact_and_additive():
    prev = _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20, operational_risk=15, cyber_network_risk=5))
    curr = _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=50, operational_risk=15, cyber_network_risk=60))
    a = analyze_snapshot_change(prev, curr)
    assert a["overall"]["previous_score"] == 13.33 and a["overall"]["current_score"] == 41.67
    assert a["overall"]["change_direction"] == "INCREASED"
    assert a["overall"]["weights_changed"] is False
    d = a["decomposition"]
    assert d["comparable"] and d["exact_consistency"]
    assert d["data_only"] == pytest.approx(28.3333, abs=1e-3)
    assert d["weight_only"] == pytest.approx(0.0, abs=1e-6)
    assert d["interaction"] == pytest.approx(0.0, abs=1e-6)
    assert d["data_attributed"] == pytest.approx(d["total_change"], abs=1e-6)
    by = {x["dimension_id"]: x for x in a["dimensions"]}
    assert by["legal_regulatory_risk"]["contribution_change"] == pytest.approx(10.0, abs=1e-3)
    assert by["legal_regulatory_risk"]["score_effect"] == pytest.approx(10.0, abs=1e-3)
    assert by["legal_regulatory_risk"]["weight_effect"] == pytest.approx(0.0, abs=1e-6)
    assert by["cyber_network_risk"]["contribution_change"] == pytest.approx(18.3333, abs=1e-3)
    assert by["operational_risk"]["score_change"] == 0
    # waterfall sums to the total change (rounding residual zero)
    wf = a["waterfall"]
    assert wf["sum_of_step_changes"] == pytest.approx(d["total_change"], abs=1e-4)
    assert abs(wf["rounding_residual"]) < 1e-4
    assert wf["engine_delta_vs_sum_of_steps"] == pytest.approx(28.34 - 28.3333, abs=1e-3)
    # unavailable dims never become zero contributions
    fin = by["financial_risk"]
    assert fin["previous"]["score"] is None and fin["previous"]["weighted_contribution"] is None
    assert fin["contribution_change"] is None and fin["availability_status"] == "unavailable_in_both"


def test_weight_only_change_is_not_a_data_change():
    dims = _dims(legal_regulatory_risk=60, cyber_network_risk=20, operational_risk=40)
    prev = _bundle("snap-aaaaaaaaaaaa", dims, W_EQUAL)
    curr = _bundle("snap-bbbbbbbbbbbb", dims, _weights(legal_regulatory_risk=0.5, cyber_network_risk=0.1, operational_risk=0.2, financial_risk=0.05, reputation_risk=0.075, transaction_risk=0.075))
    a = analyze_snapshot_change(prev, curr)
    assert a["overall"]["previous_score"] == 40.0 and a["overall"]["current_score"] == 50.0
    assert a["overall"]["weights_changed"] is True
    d = a["decomposition"]
    assert d["data_only"] == pytest.approx(0.0, abs=1e-6)
    assert d["weight_only"] == pytest.approx(10.0, abs=1e-3)
    assert d["interaction"] == pytest.approx(0.0, abs=1e-6)
    assert d["weight_attributed"] == pytest.approx(10.0, abs=1e-3)
    assert len(d["weights_changed"]) == 6
    by = {x["dimension_id"]: x for x in a["dimensions"]}
    assert by["legal_regulatory_risk"]["score_effect"] == 0.0
    assert by["legal_regulatory_risk"]["weight_effect"] == pytest.approx(17.5, abs=1e-3)
    assert by["cyber_network_risk"]["weight_effect"] == pytest.approx(-4.1667, abs=1e-3)
    assert by["operational_risk"]["weight_effect"] == pytest.approx(-3.3333, abs=1e-3)
    types = [x["driver_type"] for x in a["drivers"]]
    assert types.count("WEIGHT_CHANGE") == 6
    assert any("not an observed change" in x["attribution_explanation"] or "not a change in the company's observed risk" in x["attribution_explanation"] or "not an observed change in the company's risk" in x["attribution_explanation"] for x in a["drivers"] if x["driver_type"] == "WEIGHT_CHANGE")
    assert any("weights differ" in lim for lim in a["limitations"])


def test_data_and_weight_change_produces_exact_interaction():
    prev = _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20, cyber_network_risk=10), W_EQUAL)
    curr = _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=70, cyber_network_risk=20), _weights(legal_regulatory_risk=0.5, cyber_network_risk=0.2, financial_risk=0.075, reputation_risk=0.075, operational_risk=0.075, transaction_risk=0.075))
    a = analyze_snapshot_change(prev, curr)
    d = a["decomposition"]
    assert d["total_change"] == pytest.approx(55.7143 - 15.0, abs=1e-3)
    assert d["data_only"] == pytest.approx(30.0, abs=1e-3)
    assert d["weight_only"] == pytest.approx(2.1429, abs=1e-3)
    assert d["interaction"] == pytest.approx(8.5714, abs=1e-3)
    # the three components add up to the total change
    assert d["data_only"] + d["weight_only"] + d["interaction"] == pytest.approx(d["total_change"], abs=1e-3)
    assert d["data_attributed"] + d["weight_attributed"] == pytest.approx(d["total_change"], abs=1e-3)
    # per-dimension effects add up to the total change as well
    total_effects = sum((x["score_effect"] or 0) + (x["weight_effect"] or 0) + (x["availability_effect"] or 0) for x in a["dimensions"])
    assert total_effects == pytest.approx(d["total_change"], abs=1e-3)


def test_availability_added_and_removed_are_exact():
    # added dimension, renormalization of weights
    a = analyze_snapshot_change(
        _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20)),
        _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=20, cyber_network_risk=40)),
    )
    d = a["decomposition"]
    assert d["total_change"] == pytest.approx(10.0, abs=1e-6)
    assert d["data_only"] == pytest.approx(10.0, abs=1e-6) and d["weight_only"] == pytest.approx(0.0, abs=1e-6)
    by = {x["dimension_id"]: x for x in a["dimensions"]}
    assert by["cyber_network_risk"]["availability_status"] == "newly_available"
    assert by["cyber_network_risk"]["previous"]["available"] is False
    assert by["cyber_network_risk"]["previous"]["weighted_contribution"] is None  # missing, not zero
    assert by["cyber_network_risk"]["contribution_change"] == pytest.approx(20.0, abs=1e-6)
    assert by["cyber_network_risk"]["effect_type"] == "availability_added"
    assert by["legal_regulatory_risk"]["weight_effect"] == pytest.approx(-10.0, abs=1e-6)
    assert a["missing_information"]["newly_available_dimensions"] == ["cyber_network_risk"]
    assert a["missing_information"]["completeness_changed"] is False  # PARTIAL -> PARTIAL
    assert any(x["driver_type"] == "DATA_COMPLETENESS" for x in a["drivers"])

    # removed dimension
    b = analyze_snapshot_change(
        _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=40, cyber_network_risk=20)),
        _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=40)),
    )
    assert b["overall"]["previous_score"] == 30.0 and b["overall"]["current_score"] == 40.0
    byb = {x["dimension_id"]: x for x in b["dimensions"]}
    assert byb["cyber_network_risk"]["availability_status"] == "no_longer_available"
    assert byb["cyber_network_risk"]["current"]["weighted_contribution"] is None
    assert byb["cyber_network_risk"]["contribution_change"] == pytest.approx(-10.0, abs=1e-6)
    assert byb["cyber_network_risk"]["effect_type"] == "availability_removed"
    assert byb["legal_regulatory_risk"]["weight_effect"] == pytest.approx(20.0, abs=1e-6)
    assert b["decomposition"]["total_change"] == pytest.approx(10.0, abs=1e-6)
    assert b["missing_information"]["newly_missing_dimensions"] == ["cyber_network_risk"]


def test_empty_snapshot_is_not_comparable():
    a = analyze_snapshot_change(
        _bundle("snap-aaaaaaaaaaaa", _dims()),
        _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=30)),
    )
    assert a["overall"]["comparable"] is False
    assert a["overall"]["previous_score"] is None
    assert a["overall"]["change_direction"] == "NOT_COMPARABLE"
    assert a["decomposition"]["data_only"] is None
    assert a["waterfall"]["start_score"] is None
    assert any("no computable risk score" in lim for lim in a["limitations"])
    assert a["missing_information"]["previous_completeness"] == "EMPTY"


# --- events & evidence ----------------------------------------------------------
def test_evidence_status_transitions_are_classified():
    events = _events(
        {"event_id": "evt-a", "evidence_ids": ["ev-a"]},
        {"event_id": "evt-b"}, {"event_id": "evt-c"}, {"event_id": "evt-d"}, {"event_id": "evt-e"},
        {"event_id": "evt-f"}, {"event_id": "evt-g"}, {"event_id": "evt-h"},
    )
    prev_ev = (
        _evidence_items({"ev-a": "pending"}, "evt-a") + _evidence_items({"ev-b": "partially_supported"}, "evt-b")
        + _evidence_items({"ev-c": "verified"}, "evt-c") + _evidence_items({"ev-d": "verified"}, "evt-d")
        + _evidence_items({"ev-e": "contradicted"}, "evt-e") + _evidence_items({"ev-f": "verified"}, "evt-f", source_url="https://a.test/1")
        + _evidence_items({"ev-g": "verified"}, "evt-g")
    )
    curr_ev = (
        _evidence_items({"ev-a": "verified"}, "evt-a") + _evidence_items({"ev-b": "pending"}, "evt-b")
        + _evidence_items({"ev-c": "contradicted"}, "evt-c") + _evidence_items({"ev-d": "verified"}, "evt-d")
        + _evidence_items({"ev-e": "verified"}, "evt-e") + _evidence_items({"ev-f": "verified"}, "evt-f", source_url="https://a.test/2")
        + _evidence_items({"ev-h": "verified"}, "evt-h")
    )
    # drop ev-g from the current presence to model "no longer referenced"
    prev = _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20), event_items=events, evidence_items=prev_ev)
    curr = _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=20), event_items=events, evidence_items=curr_ev)
    curr["evidence"]["presence"] = [p for p in curr["evidence"]["presence"] if p["evidence_id"] != "ev-g"]
    a = analyze_snapshot_change(prev, curr)
    ev = a["evidence"]
    assert ev["status_comparison_available"] is True
    assert ev["historical_evidence_note"] is None
    assert [x["evidence_id"] for x in ev["status_upgraded"]] == ["ev-a"]
    assert [x["evidence_id"] for x in ev["status_downgraded"]] == ["ev-b"]
    assert [x["evidence_id"] for x in ev["newly_contradicted"]] == ["ev-c"]
    assert [x["evidence_id"] for x in ev["contradiction_resolved"]] == ["ev-e"]
    assert [x["evidence_id"] for x in ev["source_changed"]] == ["ev-f"]
    assert [x["evidence_id"] for x in ev["no_longer_referenced"]] == ["ev-g"]
    assert [x["evidence_id"] for x in ev["unchanged"]] == ["ev-d"]
    assert ev["unchanged_count"] == 1
    assert ev["newly_added"] and ev["newly_added"][0]["evidence_id"] == "ev-h"
    assert ev["newly_added"][0]["status_basis"] == "RECORDED_CONTEXT"
    # event status change derived from its evidence (evt-a: pending -> verified)
    sc = {x["event_id"]: x for x in a["events"]["status_changed"]}
    assert sc["evt-a"]["previous_status"] == "pending" and sc["evt-a"]["current_status"] == "verified"
    driver_types = {x["driver_type"] for x in a["drivers"]}
    assert {"EVIDENCE_STATUS_CHANGE", "EVIDENCE_CONTRADICTED", "EVIDENCE_CONTRADICTION_RESOLVED", "NEW_EVIDENCE", "EVENT_STATUS_CHANGE"} <= driver_types


def test_legacy_snapshots_report_historical_evidence_not_available():
    prev = _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20), status_basis="NOT_AVAILABLE", events_basis="TIME_WINDOW_RECONSTRUCTED",
                   presence=[{"evidence_id": "ev-old", "event_id": "evt-1", "verification_status": "verified", "source_url": "https://x", "source_reliability": 0.8, "published_at": None, "created_at": "2025-12-01T00:00:00Z", "source": "OldWire"}])
    curr = _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=20), status_basis="NOT_AVAILABLE", events_basis="TIME_WINDOW_RECONSTRUCTED",
                   presence=[
                       {"evidence_id": "ev-old", "event_id": "evt-1", "verification_status": "verified", "source_url": "https://x", "source_reliability": 0.8, "published_at": None, "created_at": "2025-12-01T00:00:00Z", "source": "OldWire"},
                       {"evidence_id": "ev-new", "event_id": "evt-1", "verification_status": "pending", "source_url": "https://y", "source_reliability": 0.5, "published_at": None, "created_at": "2026-01-05T00:00:00Z", "source": "NewWire"},
                   ])
    a = analyze_snapshot_change(prev, curr)
    ev = a["evidence"]
    assert ev["status_comparison_available"] is False
    assert "Historical Evidence Not Available" in ev["historical_evidence_note"]
    assert ev["status_upgraded"] == [] and ev["status_downgraded"] == [] and ev["newly_contradicted"] == []
    assert ev["unchanged_count"] is None
    assert [x["evidence_id"] for x in ev["newly_added"]] == ["ev-new"]
    assert ev["newly_added"][0]["status_basis"] == "CURRENT_ROW_STATE"
    assert any("Historical Evidence Not Available" in lim for lim in a["limitations"])
    assert any("time-window basis" in lim for lim in a["limitations"])


def test_event_added_removed_and_uncertain_cluster_match():
    prev = _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20), event_items=_events(
        {"event_id": "evt-old", "event_type": "lawsuit", "event_cluster_id": "cluster-1"},
        {"event_id": "evt-gone", "event_type": "lawsuit"},
    ))
    curr = _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=50), event_items=_events(
        {"event_id": "evt-new", "event_type": "lawsuit", "event_cluster_id": "cluster-1"},
    ))
    a = analyze_snapshot_change(prev, curr)
    ev = a["events"]
    assert [x["event_id"] for x in ev["added"]] == ["evt-new"]
    assert sorted(x["event_id"] for x in ev["removed"]) == ["evt-gone", "evt-old"]
    assert len(ev["uncertain_matches"]) == 1
    um = ev["uncertain_matches"][0]
    assert um["previous_event_id"] == "evt-old" and um["current_event_id"] == "evt-new"
    assert um["status"] == "UNCERTAIN_MATCH"
    removed_drivers = [x for x in a["drivers"] if x["driver_type"] == "EVENT_REMOVED"]
    assert {x["related_event_ids"][0] for x in removed_drivers} == {"evt-gone", "evt-old"}
    assert all("does not by itself mean the risk disappeared" in x["attribution_explanation"] for x in removed_drivers)
    added_driver = next(x for x in a["drivers"] if x["driver_type"] == "NEW_EVENT")
    assert added_driver["attribution_tier"] == "INFERRED"
    assert added_driver["observation_tier"] == "OBSERVED"
    assert added_driver["impact_direction"] == "INCREASE"


def test_drivers_are_sorted_with_tiers_and_required_fields():
    prev = _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20, cyber_network_risk=10), W_EQUAL,
                   ec={"confidence_score": 0.5, "verified_count": 1, "unverified_count": 0, "contradictory_count": 0, "coverage_ratio": 0.17})
    curr = _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=50), _weights(legal_regulatory_risk=0.5, cyber_network_risk=0.1, financial_risk=0.1, reputation_risk=0.1, operational_risk=0.1, transaction_risk=0.1),
                   ec={"confidence_score": 0.7, "verified_count": 2, "unverified_count": 0, "contradictory_count": 0, "coverage_ratio": 0.34})
    a = analyze_snapshot_change(prev, curr)
    drivers = a["drivers"]
    numeric = [d for d in drivers if d["impact_value"] is not None]
    assert [abs(d["impact_value"]) for d in numeric] == sorted((abs(d["impact_value"]) for d in numeric), reverse=True)
    assert [d["rank"] for d in drivers] == list(range(1, len(drivers) + 1))
    types = {d["driver_type"] for d in drivers}
    assert {"DIMENSION_CONTRIBUTION", "WEIGHT_CHANGE", "EVIDENCE_CONFIDENCE_CHANGE", "DATA_COMPLETENESS"} <= types
    required = {"driver_id", "driver_name", "driver_type", "related_dimension", "related_event_ids", "related_evidence_ids",
                "first_observed_at", "latest_observed_at", "previous_status", "current_status", "impact_direction",
                "impact_value", "attribution_explanation", "source_reference", "observation_tier", "attribution_tier", "evidence_tier"}
    for d in drivers:
        assert required <= set(d.keys())
        assert d["evidence_tier"] in {"OBSERVED", "INFERRED", "HYPOTHETICAL"}
        assert "_observation_tier" not in d
    conf = next(d for d in drivers if d["driver_type"] == "EVIDENCE_CONFIDENCE_CHANGE")
    assert conf["impact_value"] is None and conf["attribution_tier"] == "INDEPENDENT"
    # hypothetical entity → evidence_tier HYPOTHETICAL
    hp = analyze_snapshot_change(
        _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20), entity_id="HYPOTHETICAL-DEMO-CO"),
        _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=50), entity_id="HYPOTHETICAL-DEMO-CO"),
    )
    assert hp["data_nature"] == "HYPOTHETICAL"
    assert all(d["evidence_tier"] == "HYPOTHETICAL" for d in hp["drivers"])
    assert classify_data_nature("mon-lkq") == "REAL" and classify_data_nature("MOCK-CO") == "MOCK"


# --- grounded explanation ---------------------------------------------------------
def test_rule_based_explanation_is_grounded_and_cites_real_ids():
    prev = _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20), created="2026-01-01T00:00:00Z",
                   event_items=_events({"event_id": "evt-1", "evidence_ids": ["ev-1"]}),
                   evidence_items=_evidence_items({"ev-1": "pending"}, "evt-1"))
    curr = _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=50), created="2026-01-05T00:00:00Z",
                   event_items=_events({"event_id": "evt-1", "evidence_ids": ["ev-1"]}, {"event_id": "evt-2"}),
                   evidence_items=_evidence_items({"ev-1": "verified"}, "evt-1") + _evidence_items({"ev-2": "verified"}, "evt-2"))
    a = analyze_snapshot_change(prev, curr)
    fields = ce.build_rule_based_change_explanation(a)
    assert set(fields.keys()) == set(ce.SECTIONS)
    assert "snap-aaaaaaaaaaaa" in fields["executive_summary"] and "snap-bbbbbbbbbbbb" in fields["executive_summary"]
    text = ce._text_of(fields)
    assert "evt-2" in text and "ev-1" in text
    citations = ce._collect_citations(fields)
    allowed = ce.allowed_ids(a)
    assert set(citations["snapshot_ids"]) <= allowed["snapshot_ids"]
    assert set(citations["event_ids"]) <= allowed["event_ids"]
    assert set(citations["evidence_ids"]) <= allowed["evidence_ids"]
    g = ce.check_grounding({**fields, "citations": citations}, allowed)
    assert g["valid"] is True and g["invalid_citations"] == []


def test_unchanged_summary_wording_and_zero_delta_format():
    a = analyze_snapshot_change(
        _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=30)),
        _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=30)),
    )
    assert a["overall"]["change_direction"] == "UNCHANGED"
    fields = ce.build_rule_based_change_explanation(a)
    summary = fields["executive_summary"]
    assert "was unchanged" in summary and "a change of 0.00 points" in summary
    assert "no dimension contribution changed" in summary
    assert "Δ 0.00" in fields["what_changed"][0]


def test_grounding_rejects_invented_identifiers():
    a = analyze_snapshot_change(
        _bundle("snap-aaaaaaaaaaaa", _dims(legal_regulatory_risk=20)),
        _bundle("snap-bbbbbbbbbbbb", _dims(legal_regulatory_risk=50)),
    )
    allowed = ce.allowed_ids(a)
    bad = {"executive_summary": "Risk rose because of evid-fabricated-999 and evt-invented-1.", "citations": {"event_ids": ["evt-nope-1"]}}
    g = ce.check_grounding(bad, allowed)
    assert g["valid"] is False
    assert "evid-fabricated-999" in g["invalid_citations"]
    assert "evt-nope-1" in g["invalid_citations"]


# --- API: real flow ----------------------------------------------------------------
def _assess(client, entity_id, dims, weights=None):
    body = {"weights": weights or W_EQUAL, "dimension_scores": dims}
    r = client.post(f"/api/corporate/entities/{entity_id}/assess", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def _ingest_event(client, event_id, entity_id, event_type="lawsuit"):
    r = client.post("/api/corporate/events", json=[{
        "event_id": event_id, "entity_id": entity_id, "event_type": event_type,
        "event_time": "2026-02-01T00:00:00Z", "description": "test event", "evidence_ids": [],
    }])
    assert r.status_code == 200, r.text


def _ingest_evidence(client, evidence_id, event_id, status, url="https://news.test/a"):
    r = client.post("/api/corporate/evidence", json=[{
        "evidence_id": evidence_id, "event_id": event_id, "source_url": url, "verification_status": status,
        "source_reliability": 0.8, "published_at": "2026-02-01T00:00:00Z", "verification_notes": "source=TestWire",
    }])
    assert r.status_code == 200, r.text


def test_api_insufficient_history_and_entity_list(client):
    _assess(client, "E-SINGLE", _dims(legal_regulatory_risk=30))
    entities = client.get("/api/corporate/entities").json()
    row = next(e for e in entities if e["entity_id"] == "E-SINGLE")
    assert row["snapshot_count"] == 1 and row["has_comparison"] is False and row["data_nature"] == "REAL"

    pairs = client.get("/api/corporate/entities/E-SINGLE/risk-changes").json()
    assert pairs["has_comparison"] is False and len(pairs["snapshots"]) == 1 and pairs["pairs"] == []

    cmp = client.get("/api/corporate/entities/E-SINGLE/risk-changes/compare").json()
    assert cmp["status"] == "INSUFFICIENT_HISTORY" and cmp["insufficient_history"] is True
    assert cmp["snapshot_count"] == 1
    assert "at least 2" in cmp["message"]

    exp = client.post("/api/corporate/entities/E-SINGLE/risk-changes/explain", json={}).json()
    assert exp["status"] == "INSUFFICIENT_HISTORY" and exp["analysis"] is None
    assert exp["generation_mode"] == "RULE_BASED_GROUNDED"
    assert "No risk change analysis is generated" in exp["explanation"]["executive_summary"]
    assert exp["grounding"]["valid"] is True

    # unknown entity → insufficient (nothing fabricated)
    unknown = client.get("/api/corporate/entities/NOPE/risk-changes/compare").json()
    assert unknown["insufficient_history"] is True and unknown["snapshot_count"] == 0


def test_api_real_flow_compare_and_explain(client):
    eid = "mon-testco"
    _ingest_event(client, "evt-t1", eid)
    _ingest_evidence(client, "evid-t1", "evt-t1", "pending")
    s1 = _assess(client, eid, _dims(legal_regulatory_risk=20))

    _ingest_event(client, "evt-t2", eid)
    _ingest_evidence(client, "evid-t2", "evt-t2", "verified")
    # upgrade ev-1 pending -> verified (simulating a re-verification on a test entity)
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import Evidence
    with SessionLocal() as db:
        row = db.query(Evidence).filter(Evidence.evidence_id == "evid-t1").first()
        row.verification_status = "verified"
        db.commit()
    s2 = _assess(client, eid, _dims(legal_regulatory_risk=60, cyber_network_risk=20))

    pairs = client.get(f"/api/corporate/entities/{eid}/risk-changes").json()
    assert pairs["has_comparison"] is True and len(pairs["pairs"]) == 1
    pair = pairs["pairs"][0]
    assert pair["previous_score"] == s1["risk_score"] and pair["current_score"] == s2["risk_score"]
    assert pair["change_direction"] == "INCREASED"

    cmp = client.get(f"/api/corporate/entities/{eid}/risk-changes/compare").json()
    assert cmp["status"] == "COMPARED" and cmp["insufficient_history"] is False
    assert cmp["data_nature"] == "REAL"
    assert cmp["overall"]["previous_score"] == 20.0 and cmp["overall"]["current_score"] == 40.0
    assert cmp["overall"]["absolute_change"] == 20.0 and cmp["overall"]["change_direction"] == "INCREASED"
    d = cmp["decomposition"]
    assert d["data_only"] == pytest.approx(20.0, abs=1e-4) and d["weight_only"] == pytest.approx(0.0, abs=1e-6)
    by = {x["dimension_id"]: x for x in cmp["dimensions"]}
    assert by["legal_regulatory_risk"]["score_change"] == 40.0
    assert by["cyber_network_risk"]["availability_status"] == "newly_available"
    assert cmp["evidence"]["status_comparison_available"] is True  # both snapshots recorded context
    assert [x["evidence_id"] for x in cmp["evidence"]["status_upgraded"]] == ["evid-t1"]
    assert [x["evidence_id"] for x in cmp["evidence"]["newly_added"]] == ["evid-t2"]
    assert {x["event_id"] for x in cmp["events"]["added"]} == {"evt-t2"}
    assert any(x["driver_type"] == "NEW_EVENT" for x in cmp["drivers"])

    # explicit snapshot ids
    explicit = client.get(f"/api/corporate/entities/{eid}/risk-changes/compare", params={
        "previous_snapshot_id": pairs["pairs"][0]["previous_snapshot_id"],
        "current_snapshot_id": pairs["pairs"][0]["current_snapshot_id"],
    }).json()
    assert explicit["overall"]["absolute_change"] == 20.0

    exp = client.post(f"/api/corporate/entities/{eid}/risk-changes/explain", json={}).json()
    assert exp["status"] == "COMPARED" and exp["generation_mode"] == "RULE_BASED_GROUNDED"
    assert exp["grounding"]["valid"] is True
    text = ce._text_of(exp["explanation"])
    assert "evt-t2" in text and "evid-t1" in text and "evid-t2" in text
    assert set(exp["citations"]["evidence_ids"]) <= {"evid-t1", "evid-t2"}
    assert "PROVISIONAL" not in exp["explanation"]["executive_summary"]  # limitation lives in limitations section
    assert any("PENDING_APPROVAL" in x for x in exp["explanation"]["data_quality_and_limitations"])


def test_api_compare_validation_errors(client):
    _assess(client, "E-VAL", _dims(legal_regulatory_risk=10))
    _assess(client, "E-VAL", _dims(legal_regulatory_risk=20))
    snaps = client.get("/api/corporate/entities/E-VAL/risk-changes").json()["snapshots"]
    a, b = snaps[0]["snapshot_id"], snaps[1]["snapshot_id"]
    assert client.get("/api/corporate/entities/E-VAL/risk-changes/compare", params={"previous_snapshot_id": a}).status_code == 422
    assert client.get("/api/corporate/entities/E-VAL/risk-changes/compare", params={"previous_snapshot_id": "snap-missing", "current_snapshot_id": b}).status_code == 422
    assert client.get("/api/corporate/entities/E-VAL/risk-changes/compare", params={"previous_snapshot_id": b, "current_snapshot_id": a}).status_code == 422
    assert client.get("/api/corporate/entities/E-VAL/risk-changes/compare", params={"previous_snapshot_id": a, "current_snapshot_id": a}).status_code == 422
    assert client.post("/api/corporate/entities/E-VAL/risk-changes/explain", json={"previous_snapshot_id": "snap-missing", "current_snapshot_id": b}).status_code == 422


class _FakeChangeLLM:
    def __init__(self, citations=None, cite_in_text=None):
        self.citations = citations or {}
        self.cite_in_text = cite_in_text

    async def generate_change_explanation(self, context):
        from app.agents.agent5.schemas.change_intelligence import RiskChangeExplanation
        text = f"Risk changed per snapshot {context['previous_snapshot']['snapshot_id']} → {context['current_snapshot']['snapshot_id']}."
        if self.cite_in_text:
            text += f" See {self.cite_in_text}."
        return RiskChangeExplanation(
            executive_summary=text, what_changed=["a"], why_it_changed=["b"], key_risk_drivers=["c"],
            evidence_supporting_change=[], positive_developments=[], data_quality_and_limitations=[], recommended_investigation=[],
            citations=self.citations or {"snapshot_ids": [], "event_ids": [], "evidence_ids": []},
        )


def test_api_explain_llm_grounding_and_fallback(client, monkeypatch):
    import app.agents.agent5.routes as corp_routes
    eid = "E-LLM"
    _assess(client, eid, _dims(legal_regulatory_risk=10))
    _assess(client, eid, _dims(legal_regulatory_risk=30))
    snaps = client.get(f"/api/corporate/entities/{eid}/risk-changes").json()["snapshots"]

    # valid LLM output → AI_GENERATED
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeChangeLLM(citations={"snapshot_ids": [snaps[0]["snapshot_id"]], "event_ids": [], "evidence_ids": []}))
    ok = client.post(f"/api/corporate/entities/{eid}/risk-changes/explain", json={}).json()
    assert ok["generation_mode"] == "AI_GENERATED" and ok["grounding"]["valid"] is True

    # LLM cites an identifier that does not exist → rejected, deterministic fallback
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeChangeLLM(cite_in_text="evid-invented-999", citations={"evidence_ids": ["evid-invented-999"]}))
    bad = client.post(f"/api/corporate/entities/{eid}/risk-changes/explain", json={}).json()
    assert bad["generation_mode"] == "RULE_BASED_FALLBACK"
    assert "evid-invented-999" in bad["rejected_citations"]
    assert bad["grounding"]["valid"] is True  # the returned (fallback) explanation is grounded

    # LLM failure → fallback
    class _Boom:
        async def generate_change_explanation(self, context):
            raise RuntimeError("timeout")
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _Boom())
    failed = client.post(f"/api/corporate/entities/{eid}/risk-changes/explain", json={}).json()
    assert failed["generation_mode"] == "RULE_BASED_FALLBACK" and failed["grounding"]["valid"] is True


def test_api_hypothetical_scenario_is_labelled_separate_and_idempotent(client):
    r = client.post("/api/corporate/demo/hypothetical-change")
    assert r.status_code == 200, r.text
    sc = r.json()
    assert sc["entity_id"] == "HYPOTHETICAL-DEMO-CO" and sc["data_nature"] == "HYPOTHETICAL"
    assert [s["risk_score"] for s in sc["snapshots"]] == [13.33, 38.75, 26.67, 29.67]
    keys = [x["key"] for x in sc["scenarios"]]
    assert keys == ["risk_increased", "risk_decreased_evidence_changed", "weight_change_only"]

    # idempotent
    again = client.post("/api/corporate/demo/hypothetical-change").json()
    assert [s["snapshot_id"] for s in again["snapshots"]] == [s["snapshot_id"] for s in sc["snapshots"]]

    # real entities untouched
    entities = client.get("/api/corporate/entities").json()
    hypo = next(e for e in entities if e["entity_id"] == "HYPOTHETICAL-DEMO-CO")
    assert hypo["data_nature"] == "HYPOTHETICAL" and hypo["snapshot_count"] == 4

    # Demo 1 — risk increased
    inc = client.get("/api/corporate/entities/HYPOTHETICAL-DEMO-CO/risk-changes/compare", params={
        "previous_snapshot_id": sc["scenarios"][0]["previous_snapshot_id"], "current_snapshot_id": sc["scenarios"][0]["current_snapshot_id"]}).json()
    assert inc["overall"]["change_direction"] == "INCREASED" and inc["overall"]["absolute_change"] == 25.42
    assert inc["data_nature"] == "HYPOTHETICAL"
    assert inc["decomposition"]["data_only"] == pytest.approx(25.4167, abs=1e-3)
    assert {x["event_id"] for x in inc["events"]["added"]} == {"hyp-evt-cyber-2", "hyp-evt-rep-1"}
    assert {x["evidence_id"] for x in inc["evidence"]["newly_added"]} == {"hyp-evid-legal-1c", "hyp-evid-cyber-2", "hyp-evid-rep-1"}
    assert [x["evidence_id"] for x in inc["evidence"]["status_upgraded"]] == ["hyp-evid-cyber-1"]
    assert all(d["evidence_tier"] == "HYPOTHETICAL" for d in inc["drivers"])
    wf = inc["waterfall"]
    assert wf["sum_of_step_changes"] == pytest.approx(inc["decomposition"]["total_change"], abs=1e-4)

    # Demo 2 + 3 — risk decreased with evidence changes
    dec = client.get("/api/corporate/entities/HYPOTHETICAL-DEMO-CO/risk-changes/compare", params={
        "previous_snapshot_id": sc["scenarios"][1]["previous_snapshot_id"], "current_snapshot_id": sc["scenarios"][1]["current_snapshot_id"]}).json()
    assert dec["overall"]["change_direction"] == "DECREASED" and dec["overall"]["absolute_change"] == -12.08
    ev = dec["evidence"]
    assert {x["evidence_id"] for x in ev["newly_contradicted"]} == {"hyp-evid-cyber-1", "hyp-evid-rep-1"}
    assert [x["evidence_id"] for x in ev["status_downgraded"]] == ["hyp-evid-legal-1c"]
    assert [x["evidence_id"] for x in ev["newly_added"]] == ["hyp-evid-legal-1d"]
    assert dec["missing_information"]["newly_missing_dimensions"] == ["reputation_risk"]
    by = {x["dimension_id"]: x for x in dec["dimensions"]}
    assert by["reputation_risk"]["availability_status"] == "no_longer_available"
    assert by["cyber_network_risk"]["contribution_change"] == pytest.approx(-5.0, abs=1e-3)
    assert any(x["driver_type"] == "EVIDENCE_CONTRADICTED" for x in dec["drivers"])

    # weight change only
    wt = client.get("/api/corporate/entities/HYPOTHETICAL-DEMO-CO/risk-changes/compare", params={
        "previous_snapshot_id": sc["scenarios"][2]["previous_snapshot_id"], "current_snapshot_id": sc["scenarios"][2]["current_snapshot_id"]}).json()
    assert wt["overall"]["weights_changed"] is True
    assert wt["decomposition"]["data_only"] == pytest.approx(0.0, abs=1e-6)
    assert wt["decomposition"]["weight_only"] == pytest.approx(3.0, abs=1e-3)
    assert wt["decomposition"]["interaction"] == pytest.approx(0.0, abs=1e-6)
    assert {x["event_id"] for x in wt["events"]["added"]} == set()
    assert len(wt["evidence"]["newly_added"]) == 0

    # explanation is grounded and flags HYPOTHETICAL
    exp = client.post("/api/corporate/entities/HYPOTHETICAL-DEMO-CO/risk-changes/explain", json={
        "previous_snapshot_id": sc["scenarios"][0]["previous_snapshot_id"], "current_snapshot_id": sc["scenarios"][0]["current_snapshot_id"]}).json()
    assert exp["generation_mode"] == "RULE_BASED_GROUNDED" and exp["grounding"]["valid"] is True
    assert "HYPOTHETICAL" in exp["explanation"]["executive_summary"]
    assert any("HYPOTHETICAL" in x for x in exp["explanation"]["data_quality_and_limitations"])
