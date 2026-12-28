"""Phase 13C — Persistent Claim & Temporal Risk Intelligence tests."""
from __future__ import annotations

import pytest

from app.agents.agent5.services.dimensions import DIMENSION_KEYS
from app.agents.agent5.services.claim_intelligence import proposition_similarity, _norm

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}
D_LEGAL_15 = {"financial_risk": None, "legal_regulatory_risk": 15.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None}


def _event(client, event_id, entity_id, event_type="lawsuit", description=None, event_time="2026-02-01T00:00:00Z"):
    r = client.post("/api/corporate/events", json=[{
        "event_id": event_id, "entity_id": entity_id, "event_type": event_type, "event_time": event_time,
        "description": description if description is not None else f"Reported {event_type} for {entity_id}", "evidence_ids": [],
    }])
    assert r.status_code == 200, r.text


def _evidence(client, evidence_id, event_id, status, *, notes=None, url=None, published="2026-02-01T00:00:00Z", reliability=0.8, contradiction_group_id=None):
    body = {
        "evidence_id": evidence_id, "event_id": event_id, "source_url": url or f"https://news.test/{evidence_id}",
        "verification_status": status, "source_reliability": reliability, "published_at": published, "verification_notes": notes,
    }
    if contradiction_group_id:
        body["contradiction_group_id"] = contradiction_group_id
    r = client.post("/api/corporate/evidence", json=[body])
    assert r.status_code == 200, r.text


def _assess(client, entity_id, dims=None):
    r = client.post(f"/api/corporate/entities/{entity_id}/assess", json={"weights": W_EQUAL, "dimension_scores": dims or D_LEGAL_15})
    assert r.status_code == 200, r.text
    return r.json()


def _snaps(client, entity_id):
    return client.get(f"/api/corporate/entities/{entity_id}/risk-changes").json()["snapshots"]


def _db_update_evidence(evidence_id, **fields):
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import Evidence
    with SessionLocal() as db:
        row = db.query(Evidence).filter(Evidence.evidence_id == evidence_id).first()
        for k, v in fields.items():
            setattr(row, k, v)
        db.commit()


def _db_delete_evidence(evidence_id):
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import Evidence
    with SessionLocal() as db:
        db.query(Evidence).filter(Evidence.evidence_id == evidence_id).delete(synchronize_session=False)
        db.commit()


def _make_legacy(snapshot_id):
    """Simulate a pre-13A legacy snapshot: no recorded context, no auto-created observations/sync task for it."""
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.claim_intelligence_entities import (
        ClaimObservation, ClaimObservationEvidence, ClaimMatchReviewRecord, ClaimSyncTask,
    )
    from app.agents.agent5.models.corporate_entities import AssessmentContextSnapshot
    with SessionLocal() as db:
        obs_ids = [o.observation_id for o in db.query(ClaimObservation).filter(ClaimObservation.assessment_id == snapshot_id).all()]
        if obs_ids:
            db.query(ClaimObservationEvidence).filter(ClaimObservationEvidence.observation_id.in_(obs_ids)).delete(synchronize_session=False)
        db.query(ClaimMatchReviewRecord).filter(ClaimMatchReviewRecord.observation_id.in_(obs_ids)).delete(synchronize_session=False) if obs_ids else None
        db.query(ClaimObservation).filter(ClaimObservation.assessment_id == snapshot_id).delete(synchronize_session=False)
        db.query(ClaimSyncTask).filter(ClaimSyncTask.assessment_id == snapshot_id).delete(synchronize_session=False)
        db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == snapshot_id).delete(synchronize_session=False)
        db.commit()


def _db_delete_context(snapshot_id):
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import AssessmentContextSnapshot
    with SessionLocal() as db:
        db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.snapshot_id == snapshot_id).delete(synchronize_session=False)
        db.commit()


def _claims(client, entity_id):
    r = client.get("/api/corporate/claims/persistent", params={"entity_id": entity_id})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _pc_by_event_type(client, entity_id, event_type):
    return next(c for c in _claims(client, entity_id) if c["event_type"] == event_type)


# --- small pure helpers -------------------------------------------------------------------
def test_proposition_similarity_is_deterministic():
    assert _norm("Acme  Corp. — Lawsuit!") == "acme corp lawsuit"
    assert proposition_similarity("Acme faces a lawsuit", "Acme faces a lawsuit") == 1.0
    assert proposition_similarity("Acme faces a lawsuit", "Acme reports a data breach") < 0.5


# --- Demo A: PENDING -> SUPPORTED, stable identity, immutable history --------------------------------
def test_pending_to_supported_matched_identity_and_immutable_history(client):
    eid = "E-LC-SUP"
    _event(client, "evt-lc-1", eid)
    _evidence(client, "evid-lc-1", "evt-lc-1", "pending", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid, {"financial_risk": None, "legal_regulatory_risk": 5.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    s1, s2 = None, None
    s1 = _snaps(client, eid)[-1]["snapshot_id"]
    first = client.get(f"/api/corporate/entities/{eid}/claim-changes").json()
    assert first["no_previous_assessment"] is True and first["changes"] == []

    _db_update_evidence("evid-lc-1", verification_status="verified",
                        verification_notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _evidence(client, "evid-lc-2", "evt-lc-1", "verified", notes="source=Wire C; independent_sources=Wire C,Wire D; reprint=False")
    _assess(client, eid, {"financial_risk": None, "legal_regulatory_risk": 60.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    s2 = _snaps(client, eid)[-1]["snapshot_id"]

    cmp = client.get(f"/api/corporate/entities/{eid}/claim-compare").json()
    assert cmp["previous_assessment"]["snapshot_id"] == s1 and cmp["current_assessment"]["snapshot_id"] == s2
    assert len(cmp["changes"]) == 1
    ch = cmp["changes"][0]
    assert ch["previous_status"] == "PENDING_VERIFICATION" and ch["current_status"] == "SUPPORTED"
    assert ch["change_type"] == "STATUS_UPGRADED" and "STATUS_UPGRADED" in ch["change_types"]
    assert ch["change_types"] == ["STATUS_UPGRADED"]
    assert ch["match_result"] == "MATCHED" and ch["match_certainty"] == 0.95
    assert "M1_STABLE_EVENT_ID_MATCH" in ch["match_basis"]["rules"]
    assert ch["evidence_changes"]["new"] == ["evid-lc-2"]
    assert ch["evidence_changes"]["status_changed"] == [{"evidence_id": "evid-lc-1", "from": "pending", "to": "verified"}]
    assert ch["new_evidence_ids"] == ["evid-lc-2"]
    assert cmp["claims_summary"]["new_claims"] == 0 and cmp["claims_summary"]["newly_supported"] == 1
    assert cmp["claims_summary"]["status_changed"] == 1
    assert "SUPPORTED" in ch["change_explanation"] and "evid-lc-2" in ch["change_explanation"]

    # explicit ids give the same comparison
    explicit = client.get(f"/api/corporate/entities/{eid}/claim-compare", params={"previous_assessment_id": s1, "current_assessment_id": s2}).json()
    assert explicit["changes"][0]["persistent_claim_id"] == ch["persistent_claim_id"]

    items = _claims(client, eid)
    assert len(items) == 1
    pc = items[0]
    assert pc["persistent_claim_id"] == ch["persistent_claim_id"]
    detail = client.get(f"/api/corporate/claims/persistent/{pc['persistent_claim_id']}").json()
    obs = detail["observations"]
    assert len(obs) == 2
    assert obs[0]["lifecycle_transition"] == "NEW_CLAIM" and obs[0]["lifecycle_status_after"] == "NEW"
    assert obs[0]["verification_status"] == "PENDING_VERIFICATION" and obs[0]["match_result"] == "NEW"
    assert obs[0]["observation_basis"] == "RECORDED_CONTEXT"
    assert obs[0]["evidence_snapshot"][0]["evidence_status_at_observation"] == "pending"
    assert obs[1]["match_result"] == "MATCHED" and obs[1]["lifecycle_status_before"] == "NEW" and obs[1]["lifecycle_status_after"] == "SUPPORTED"
    snap_by_ev = {e["evidence_id"]: e for e in obs[1]["evidence_snapshot"]}
    assert snap_by_ev["evid-lc-1"]["evidence_status_at_observation"] == "verified"
    assert snap_by_ev["evid-lc-2"]["evidence_relationship"] == "SUPPORTING"
    assert detail["current_lifecycle_status"] == "SUPPORTED" and detail["latest_verification_status"] == "SUPPORTED"
    assert detail["first_observed_at"] and detail["last_observed_at"]

    # history integrity: later DB changes do not rewrite stored observations / evidence snapshots
    _db_update_evidence("evid-lc-1", verification_status="contradicted")
    _db_update_evidence("evid-lc-2", verification_status="contradicted")
    cmp_again = client.get(f"/api/corporate/entities/{eid}/claim-compare").json()
    assert cmp_again["changes"][0]["current_status"] == "SUPPORTED"
    detail_again = client.get(f"/api/corporate/claims/persistent/{pc['persistent_claim_id']}").json()
    assert detail_again["observations"][1]["verification_status"] == "SUPPORTED"
    assert {e["evidence_id"]: e["evidence_status_at_observation"] for e in detail_again["observations"][1]["evidence_snapshot"]} == {"evid-lc-1": "verified", "evid-lc-2": "verified"}

    # a third assessment observes the contradicted state; earlier observations stay untouched
    _assess(client, eid, {"financial_risk": None, "legal_regulatory_risk": 30.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    s3 = _snaps(client, eid)[-1]["snapshot_id"]
    cmp23 = client.get(f"/api/corporate/entities/{eid}/claim-compare", params={"previous_assessment_id": s2, "current_assessment_id": s3}).json()
    ch23 = cmp23["changes"][0]
    assert ch23["previous_status"] == "SUPPORTED" and ch23["current_status"] == "CONTRADICTED"
    assert "CONTRADICTION_ADDED" in ch23["change_types"] and "STATUS_DOWNGRADED" in ch23["change_types"]
    assert ch23["change_type"] == "CONTRADICTION_ADDED"
    assert set(ch23["evidence_changes"]["contradiction_added"]) == {"evid-lc-1", "evid-lc-2"}
    detail3 = client.get(f"/api/corporate/claims/persistent/{pc['persistent_claim_id']}").json()
    assert [o["verification_status"] for o in detail3["observations"]] == ["PENDING_VERIFICATION", "SUPPORTED", "CONTRADICTED"]

    # sync is idempotent: observations are not re-created
    obs_ids_before = [o["observation_id"] for o in detail3["observations"]]
    sync = client.post("/api/corporate/claims/persistent/sync", json={"entity_id": eid}).json()
    assert sync["processed_now"] == [] and sync["already_processed"] == 3
    assert [o["observation_id"] for o in client.get(f"/api/corporate/claims/persistent/{pc['persistent_claim_id']}/observations").json()["observations"]] == obs_ids_before


# --- identity matching: entity isolation, POSSIBLE_MATCH, UNCERTAIN, never auto-merge -------------------
def test_identity_matching_entity_isolation_possible_and_uncertain(client):
    desc = "Class action lawsuit filed against Alpha Holdings"
    # entity A
    _event(client, "evt-a-1", "E-ID-A", "lawsuit", desc)
    _evidence(client, "evid-a-1", "evt-a-1", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, "E-ID-A")
    pc_a1 = _claims(client, "E-ID-A")[0]
    # entity B — same description/type, different entity: must never merge
    _event(client, "evt-b-1", "E-ID-B", "lawsuit", desc)
    _evidence(client, "evid-b-1", "evt-b-1", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, "E-ID-B")
    pc_b1 = _claims(client, "E-ID-B")[0]
    assert pc_b1["persistent_claim_id"] != pc_a1["persistent_claim_id"]
    assert pc_b1["entity_id"] == "E-ID-B" and pc_a1["entity_id"] == "E-ID-A"
    assert pc_b1["latest_observation"]["match_result"] == "NEW"

    # entity A, assessment 2: a SECOND distinct event (new event id) with an identical description
    _event(client, "evt-a-2", "E-ID-A", "lawsuit", desc)
    _evidence(client, "evid-a-2", "evt-a-2", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, "E-ID-A")
    snaps = _snaps(client, "E-ID-A")
    cmp = client.get("/api/corporate/entities/E-ID-A/claim-compare", params={"previous_assessment_id": snaps[0]["snapshot_id"], "current_assessment_id": snaps[1]["snapshot_id"]}).json()
    new_changes = [c for c in cmp["changes"] if "NEW_CLAIM" in c["change_types"]]
    assert len(new_changes) == 1
    # the earlier claim (same stable event id) is matched and reported as continuing (no status/evidence change)
    continuing = next(c for c in cmp["changes"] if c["persistent_claim_id"] == pc_a1["persistent_claim_id"])
    assert continuing["match_result"] == "MATCHED" and continuing["change_type"] == "CONTINUING_CLAIM"
    new_ch = new_changes[0]
    assert new_ch["match_result"] == "POSSIBLE_MATCH"
    assert set(new_ch["change_types"]) == {"UNCERTAIN_MATCH", "NEW_CLAIM"} and new_ch["change_type"] == "UNCERTAIN_MATCH"
    assert new_ch["match_basis"]["candidate_persistent_claim_ids"] == [pc_a1["persistent_claim_id"]]
    assert new_ch["persistent_claim_id"] != pc_a1["persistent_claim_id"]  # candidate retained, NOT merged
    assert cmp["claims_summary"]["uncertain_matches"] == 1
    items = _claims(client, "E-ID-A")
    assert len(items) == 2
    pc_a1_after = next(c for c in items if c["persistent_claim_id"] == pc_a1["persistent_claim_id"])
    assert set(pc_a1_after["anchor_event_ids"]) == {"evt-a-1"}  # not polluted by the candidate

    # entity A, assessment 3: a third identical-description event -> two equally plausible candidates -> UNCERTAIN
    _event(client, "evt-a-3", "E-ID-A", "lawsuit", desc)
    _evidence(client, "evid-a-3", "evt-a-3", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, "E-ID-A")
    snaps = _snaps(client, "E-ID-A")
    cmp2 = client.get("/api/corporate/entities/E-ID-A/claim-compare", params={"previous_assessment_id": snaps[1]["snapshot_id"], "current_assessment_id": snaps[2]["snapshot_id"]}).json()
    new2 = next(c for c in cmp2["changes"] if "NEW_CLAIM" in c["change_types"])
    assert new2["match_result"] == "UNCERTAIN"
    assert len(new2["match_basis"]["candidate_persistent_claim_ids"]) == 2
    assert "UNCERTAIN_MATCH" in new2["change_types"]
    # earlier persistent claims keep matching by stable event id
    matched = [c for c in cmp2["changes"] if c["match_result"] == "MATCHED"]
    assert len(matched) == 2
    assert len(_claims(client, "E-ID-A")) == 3

    # fully unrelated new event -> NEW
    _event(client, "evt-a-4", "E-ID-A", "data_breach", "Data breach disclosed by Alpha Holdings")
    _evidence(client, "evid-a-4", "evt-a-4", "partially_supported", notes="source=Wire Q; independent_sources=Wire Q")
    _assess(client, "E-ID-A")
    snaps = _snaps(client, "E-ID-A")
    cmp3 = client.get("/api/corporate/entities/E-ID-A/claim-compare", params={"previous_assessment_id": snaps[2]["snapshot_id"], "current_assessment_id": snaps[3]["snapshot_id"]}).json()
    fresh = next(c for c in cmp3["changes"] if c["event_type"] == "data_breach")
    assert fresh["match_result"] == "NEW" and fresh["change_type"] == "NEW_CLAIM"
    assert fresh["match_basis"]["rules"][0].startswith("M0")


# --- lifecycle: PENDING -> CONTRADICTED -> RESOLVED (recorded resolution) --------------------------------
def test_pending_to_contradicted_then_resolved_via_resolution_record(client):
    eid = "E-LC-RES"
    _event(client, "evt-lr-1", eid)
    _evidence(client, "evid-lr-1", "evt-lr-1", "pending", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid)
    s1 = _snaps(client, eid)[-1]["snapshot_id"]
    _evidence(client, "evid-lr-2", "evt-lr-1", "contradicted", notes="source=Wire K; independent_sources=Wire K; reprint=False", contradiction_group_id="grp-lr")
    _assess(client, eid, {"financial_risk": None, "legal_regulatory_risk": 30.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    s2 = _snaps(client, eid)[-1]["snapshot_id"]
    cmp12 = client.get(f"/api/corporate/entities/{eid}/claim-compare", params={"previous_assessment_id": s1, "current_assessment_id": s2}).json()
    ch = cmp12["changes"][0]
    assert ch["previous_status"] == "PENDING_VERIFICATION" and ch["current_status"] == "CONTRADICTED"
    assert "CONTRADICTION_ADDED" in ch["change_types"] and "STATUS_DOWNGRADED" in ch["change_types"]
    pc_id = ch["persistent_claim_id"]
    assert client.get(f"/api/corporate/claims/persistent/{pc_id}").json()["current_lifecycle_status"] == "CONTRADICTED"
    obs_before = client.get(f"/api/corporate/claims/persistent/{pc_id}/observations").json()["observations"]
    assert len(obs_before) == 2  # auto-sync created observations for s1 and s2 right after each assessment

    # resolution cannot be applied retroactively to an already processed assessment
    retro = client.post(f"/api/corporate/claims/persistent/{pc_id}/resolutions", json={"assessment_id": s2, "resolution_note": "Retroactive attempt"})
    assert retro.status_code == 409

    # Phase 13D: record the resolution AFTER s2 is processed; it is PENDING_EFFECTIVE and applies from the next assessment
    rec = client.post(f"/api/corporate/claims/persistent/{pc_id}/resolutions", json={
        "resolution_type": "REGULATORY_MATTER_CLOSED",
        "resolution_reason": "Regulator closed the case; claim resolved",
        "resolution_description": "Public closure notice issued by the regulator.",
        "verification_notes": "Closure confirmed against the regulator notice.",
        "resolution_date": "2026-12-20",
        "evidence_ids": ["evid-lr-1"],
        "recorded_by": "analyst-1",
    })
    assert rec.status_code == 201, rec.text
    rec_body = rec.json()
    assert rec_body["record_id"].startswith("resrec-")
    assert rec_body["status"] == "PENDING_EFFECTIVE" and rec_body["basis"] == "EVIDENCE_BACKED"
    assert rec_body["effective_from_assessment_id"] is None and rec_body["future_effective"] is True
    # history unchanged so far
    assert client.get(f"/api/corporate/claims/persistent/{pc_id}").json()["current_lifecycle_status"] == "CONTRADICTED"

    # the next assessment triggers auto-sync; the resolution becomes EFFECTIVE from it
    _assess(client, eid, {"financial_risk": None, "legal_regulatory_risk": 30.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    s3 = _snaps(client, eid)[-1]["snapshot_id"]
    cmp23 = client.get(f"/api/corporate/entities/{eid}/claim-compare", params={"previous_assessment_id": s2, "current_assessment_id": s3}).json()
    ch23 = cmp23["changes"][0]
    assert ch23["change_type"] == "RESOLVED" and "RESOLVED" in ch23["change_types"]
    assert ch23["current_lifecycle"] == "RESOLVED" and ch23["previous_lifecycle"] == "CONTRADICTED"
    assert cmp23["claims_summary"]["resolved"] == 1
    detail = client.get(f"/api/corporate/claims/persistent/{pc_id}").json()
    assert detail["current_lifecycle_status"] == "RESOLVED"
    assert [o["verification_status"] for o in detail["observations"]] == ["PENDING_VERIFICATION", "CONTRADICTED", "CONTRADICTED"]
    # past observations were not rewritten (same ids / statuses)
    assert [(o["observation_id"], o["verification_status"], o["lifecycle_status_after"]) for o in detail["observations"][:2]] == \
        [(o["observation_id"], o["verification_status"], o["lifecycle_status_after"]) for o in obs_before]
    obs3 = detail["observations"][-1]
    assert obs3["resolution_applied"] is True and obs3["lifecycle_transition"] == "RESOLVED"
    assert "L7_RESOLUTION_RECORDED" in obs3["rules_applied"]
    recs = client.get(f"/api/corporate/claims/persistent/{pc_id}/resolutions").json()
    assert recs["total"] == 1
    r0 = recs["resolutions"][0]
    assert r0["status"] == "EFFECTIVE" and r0["effective_assessment_id"] == s3 and r0["lifecycle_result"] == "RESOLVED"
    assert r0["resolution_type"] == "REGULATORY_MATTER_CLOSED" and r0["resolution_reason"].startswith("Regulator closed the case")
    assert r0["supporting_evidence"][0]["evidence_id"] == "evid-lr-1" and r0["supporting_evidence"][0]["exists"] is True

    # resolution persists: the next assessment keeps RESOLVED (not treated as a new resolution)
    _assess(client, eid, {"financial_risk": None, "legal_regulatory_risk": 30.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    s4 = _snaps(client, eid)[-1]["snapshot_id"]
    cmp34 = client.get(f"/api/corporate/entities/{eid}/claim-compare", params={"previous_assessment_id": s3, "current_assessment_id": s4}).json()
    ch34 = cmp34["changes"][0]
    assert ch34["current_lifecycle"] == "RESOLVED" and "RESOLVED" not in ch34["change_types"]
    timeline = client.get(f"/api/corporate/claims/persistent/{pc_id}/timeline").json()["events"]
    types = [e["type"] for e in timeline]
    for expected in ("CLAIM_CREATED", "VERIFICATION_PENDING", "NEW_EVIDENCE_ADDED", "EVIDENCE_CONTRADICTED", "CONTRADICTION_ADDED", "STATUS_DOWNGRADED", "RESOLVED"):
        assert expected in types, expected
    resolved_events = [e for e in timeline if e["type"] == "RESOLVED"]
    assert len(resolved_events) == 1 and resolved_events[0]["assessment_id"] == s3 and resolved_events[0]["observation_id"].startswith("cobs-")


def test_resolution_with_explicit_unprocessed_assessment_target(client):
    """A Phase 13C-style explicit effective-from assessment is still supported when that assessment is unprocessed."""
    eid = "E-LC-RES-EXPL"
    _event(client, "evt-rx-1", eid)
    _evidence(client, "evid-rx-1", "evt-rx-1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _assess(client, eid)
    pc_id = _claims(client, eid)[0]["persistent_claim_id"]
    # create a second snapshot that is not auto-processed (simulate a failed sync -> no observations)
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.claim_intelligence_entities import ClaimObservation, ClaimObservationEvidence, ClaimSyncTask
    _assess(client, eid)
    snaps = _snaps(client, eid)
    s2 = snaps[1]["snapshot_id"]
    with SessionLocal() as db:
        obs_ids = [o.observation_id for o in db.query(ClaimObservation).filter(ClaimObservation.assessment_id == s2).all()]
        if obs_ids:
            db.query(ClaimObservationEvidence).filter(ClaimObservationEvidence.observation_id.in_(obs_ids)).delete(synchronize_session=False)
        db.query(ClaimObservation).filter(ClaimObservation.assessment_id == s2).delete(synchronize_session=False)
        db.query(ClaimSyncTask).filter(ClaimSyncTask.assessment_id == s2).delete(synchronize_session=False)
        db.commit()
    rec = client.post(f"/api/corporate/claims/persistent/{pc_id}/resolutions", json={
        "assessment_id": s2, "resolution_type": "ISSUE_REMEDIATED", "resolution_reason": "Remediation completed",
        "resolution_date": "2026-12-20", "evidence_ids": ["evid-rx-1"],
    })
    assert rec.status_code == 201, rec.text
    assert rec.json()["effective_from_assessment_id"] == s2 and rec.json()["future_effective"] is False
    # lazily processing s2 applies the resolution at s2
    detail = client.get(f"/api/corporate/claims/persistent/{pc_id}").json()
    assert detail["current_lifecycle_status"] == "RESOLVED"
    assert detail["observations"][-1]["assessment_id"] == s2 and detail["observations"][-1]["resolution_applied"] is True


def test_explicit_resolution_evidence_marks_resolved_on_first_observation(client):
    eid = "E-LC-RESEV"
    _event(client, "evt-re-1", eid)
    _evidence(client, "evid-re-1", "evt-re-1", "verified",
              notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False; resolution=claim_resolved")
    _assess(client, eid)
    obs = _claims(client, eid)[0]["latest_observation"]
    assert obs["resolution_applied"] is True
    assert obs["lifecycle_status_after"] == "RESOLVED" and obs["lifecycle_transition"] == "RESOLVED"
    assert "NEW_CLAIM" in obs["change_types"] and "RESOLVED" in obs["change_types"]
    assert "L8_RESOLUTION_EVIDENCE_RECORDED" in obs["rules_applied"]
    assert client.get("/api/corporate/claims/persistent", params={"entity_id": eid, "lifecycle_status": "RESOLVED"}).json()["total"] == 1


# --- Demo B / Demo D: contradiction removed vs resolved; INACTIVE vs NOT_OBSERVED + insufficient coverage -----
def test_hypothetical_claim_demos_end_to_end(client):
    r = client.post("/api/corporate/demo/hypothetical-claims")
    assert r.status_code == 200, r.text
    seed = r.json()
    main = next(e for e in seed["entities"] if e["entity_id"] == "HYPOTHETICAL-CLAIM-DEMO")
    ind = next(e for e in seed["entities"] if e["entity_id"] == "HYPOTHETICAL-INDEPENDENCE-DEMO")
    assert [s["risk_score"] for s in main["snapshots"]] == [5.0, 37.5, 37.5, 35.0, 45.0]
    assert [s["risk_score"] for s in ind["snapshots"]] == [62.0, 62.0]
    again = client.post("/api/corporate/demo/hypothetical-claims").json()
    assert [s["snapshot_id"] for s in again["entities"][0]["snapshots"]] == [s["snapshot_id"] for s in main["snapshots"]]  # idempotent
    ids = [s["snapshot_id"] for s in main["snapshots"]]
    eid = "HYPOTHETICAL-CLAIM-DEMO"

    def compare(a, b):
        return client.get(f"/api/corporate/entities/{eid}/claim-compare", params={"previous_assessment_id": ids[a], "current_assessment_id": ids[b]}).json()

    def by_event(cmp, event_type):
        return next(c for c in cmp["changes"] if c["event_type"] == event_type)

    # Demo A: PENDING -> SUPPORTED (A1 -> A2)
    c12 = compare(0, 1)
    legal = by_event(c12, "lawsuit")
    assert legal["previous_status"] == "PENDING_VERIFICATION" and legal["current_status"] == "SUPPORTED"
    assert legal["change_type"] == "STATUS_UPGRADED" and legal["match_result"] == "MATCHED"
    assert legal["evidence_changes"]["new"] == ["hyp2-evid-legal-3"]
    assert legal["evidence_changes"]["status_changed"] == [{"evidence_id": "hyp2-evid-legal-1", "from": "pending", "to": "verified"}]
    assert c12["claims_summary"]["new_claims"] == 3 and c12["claims_summary"]["newly_supported"] == 4
    assert {by_event(c12, t)["change_type"] for t in ("data_breach", "operational_disruption", "negative_media")} == {"NEW_CLAIM"}
    assert c12["risk_change"]["change_direction"] == "INCREASED"

    # Demo B1: contradiction added (A2 -> A3)
    c23 = compare(1, 2)
    legal = by_event(c23, "lawsuit")
    assert legal["change_type"] == "CONTRADICTION_ADDED"
    assert "CONTRADICTION_ADDED" in legal["change_types"] and "STATUS_DOWNGRADED" in legal["change_types"]
    assert legal["evidence_changes"]["contradiction_added"] == ["hyp2-evid-legal-2"]
    assert c23["claims_summary"]["newly_contradicted"] == 1
    assert c23["claims_summary"]["continuing_claims"] == 4

    # Demo B2: CONTRADICTION_REMOVED, explicitly NOT CONFLICT_RESOLVED (A3 -> A4)
    c34 = compare(2, 3)
    legal = by_event(c34, "lawsuit")
    assert legal["change_type"] == "CONTRADICTION_REMOVED"
    assert "CONTRADICTION_REMOVED" in legal["change_types"] and "CONFLICT_RESOLVED" not in legal["change_types"]
    assert legal["evidence_changes"]["contradiction_removed"] == ["hyp2-evid-legal-2"]
    assert legal["evidence_changes"]["conflict_resolved"] == []
    assert legal["current_status"] == "SUPPORTED" and "CONFLICT_RESOLVED" in legal["change_explanation"]  # explanation clarifies the distinction
    assert c34["claims_summary"]["conflict_resolved"] == 0 and c34["claims_summary"]["contradiction_removed"] == 1
    ops = by_event(c34, "operational_disruption")
    assert "NOT_OBSERVED" in ops["change_types"] and ops["coverage_status"] == "COVERED" and "INACTIVE" not in ops["change_types"]
    assert ops["current_lifecycle"] == "SUPPORTED"  # not observed once with coverage -> lifecycle unchanged
    rep = by_event(c34, "negative_media")
    assert "NOT_OBSERVED" in rep["change_types"] and "INSUFFICIENT_COVERAGE" in rep["change_types"]
    assert rep["coverage_status"] == "INSUFFICIENT_COVERAGE" and rep["current_lifecycle"] == "SUPPORTED"
    assert c34["claims_summary"]["inactive"] == 0 and c34["claims_summary"]["insufficient_coverage"] == 1

    # Demo B3/D: CONFLICT_RESOLVED, INACTIVE (2 consecutive covered non-observations), NOT_OBSERVED + INSUFFICIENT_COVERAGE (A4 -> A5)
    c45 = compare(3, 4)
    legal = by_event(c45, "lawsuit")
    assert legal["change_type"] == "CONFLICT_RESOLVED" and "CONFLICT_RESOLVED" in legal["change_types"]
    assert legal["evidence_changes"]["conflict_resolved"] == ["hyp2-evid-legal-2"]
    # legal-2 was not part of the previous (A4) observation, so it re-enters as new evidence; it was
    # contradicted in an earlier observation (A3) and is now verified -> CONFLICT_RESOLVED
    assert legal["evidence_changes"]["new"] == ["hyp2-evid-legal-2"]
    assert legal["evidence_changes"]["status_changed"] == []
    assert c45["claims_summary"]["conflict_resolved"] == 1
    ops = by_event(c45, "operational_disruption")
    assert ops["change_type"] == "INACTIVE" and ops["current_lifecycle"] == "INACTIVE" and ops["coverage_status"] == "COVERED"
    rep = by_event(c45, "negative_media")
    assert "NOT_OBSERVED" in rep["change_types"] and "INSUFFICIENT_COVERAGE" in rep["change_types"]
    assert "INACTIVE" not in rep["change_types"] and rep["current_lifecycle"] == "SUPPORTED"  # insufficient coverage never becomes INACTIVE
    assert c45["claims_summary"]["inactive"] == 1
    cyber = by_event(c45, "data_breach")
    assert cyber["change_type"] == "CONTINUING_CLAIM" and cyber["current_status"] == "SUPPORTED"

    # overview at A5
    ov = client.get(f"/api/corporate/entities/{eid}/claim-lifecycle-overview").json()
    sm = ov["summary"]
    assert sm["total_persistent_claims"] == 4
    assert sm["inactive"] == 1 and sm["new_claims"] == 0
    assert sm["uncertain_or_insufficient_coverage"] == 1
    assert sm["by_lifecycle"].get("INACTIVE") == 1
    assert sm["by_verification"].get("SUPPORTED") == 2  # legal + cyber observed; reputation is NOT_OBSERVED (insufficient coverage)
    assert ov["assessment"]["snapshot_id"] == ids[4]

    # claim detail / evidence evolution / timeline for the legal claim
    legal_pc = legal["persistent_claim_id"]
    detail = client.get(f"/api/corporate/claims/persistent/{legal_pc}").json()
    assert [o["verification_status"] for o in detail["observations"]] == ["PENDING_VERIFICATION", "SUPPORTED", "CONTRADICTED", "SUPPORTED", "SUPPORTED"]
    assert [o["lifecycle_status_after"] for o in detail["observations"]] == ["NEW", "SUPPORTED", "CONTRADICTED", "SUPPORTED", "SUPPORTED"]
    assert detail["identity_confidence"] == 1.0
    ev_evo = client.get(f"/api/corporate/claims/persistent/{legal_pc}/evidence-evolution").json()
    ev_by_id = {e["evidence_id"]: e for e in ev_evo["evidence_timeline"]}
    assert [o["status"] for o in ev_by_id["hyp2-evid-legal-2"]["observations"]] == ["contradicted", "verified"]
    assert ev_by_id["hyp2-evid-legal-2"]["status_changes"] == [{"from": "contradicted", "to": "verified", "at_assessment_id": ids[4]}]
    assert set(ev_evo["summary"]["newly_added_evidence"]) == {"hyp2-evid-legal-3", "hyp2-evid-legal-2"}
    assert "hyp2-evid-legal-2" in ev_evo["summary"]["ever_contradicted_evidence"]
    tl = client.get(f"/api/corporate/claims/persistent/{legal_pc}/timeline").json()["events"]
    types = [e["type"] for e in tl]
    for expected in ("CLAIM_CREATED", "VERIFICATION_PENDING", "NEW_EVIDENCE_ADDED", "EVIDENCE_STATUS_CHANGED", "EVIDENCE_VERIFIED",
                     "STATUS_UPGRADED", "CONTRADICTION_ADDED", "EVIDENCE_CONTRADICTED", "CONTRADICTION_REMOVED", "CONFLICT_RESOLVED"):
        assert expected in types, expected
    assert all(e["observation_id"].startswith("cobs-") and e["assessment_id"] in ids for e in tl)

    # ops claim: INACTIVE timeline + evidence no longer referenced by later observations
    ops_pc = ops["persistent_claim_id"]
    tl_ops = client.get(f"/api/corporate/claims/persistent/{ops_pc}/timeline").json()["events"]
    assert [e["type"] for e in tl_ops].count("NOT_OBSERVED") == 2
    assert any(e["type"] == "INACTIVE" for e in tl_ops)

    # A1 -> A5 long-range comparison still matches the same persistent claim
    c15 = compare(0, 4)
    l15 = by_event(c15, "lawsuit")
    assert l15["previous_status"] == "PENDING_VERIFICATION" and l15["current_status"] == "SUPPORTED"
    assert "STATUS_UPGRADED" in l15["change_types"]
    # relative to A1 the operational/reputation claims did not exist yet -> NEW_CLAIM in the A1 -> A5 view
    assert by_event(c15, "operational_disruption")["change_type"] == "NEW_CLAIM"
    # relative to A2 (where they exist) the same claims are INACTIVE / NOT_OBSERVED + INSUFFICIENT_COVERAGE
    c25 = compare(1, 4)
    assert by_event(c25, "operational_disruption")["change_type"] == "INACTIVE"
    assert "INSUFFICIENT_COVERAGE" in by_event(c25, "negative_media")["change_types"]


# --- Demo C: risk score unchanged, claims/evidence changed; independence from confidence --------------------
def test_risk_score_unchanged_claims_changed_and_confidence_independence(client):
    client.post("/api/corporate/demo/hypothetical-claims")
    eid = "HYPOTHETICAL-INDEPENDENCE-DEMO"
    snaps = _snaps(client, eid)
    s1, s2 = snaps[0]["snapshot_id"], snaps[1]["snapshot_id"]
    assert snaps[0]["risk_score"] == 62.0 and snaps[1]["risk_score"] == 62.0

    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import AssessmentSnapshot
    with SessionLocal() as db:
        before = {r.snapshot_id: (r.risk_score, r.evidence_confidence_snapshot) for r in db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == eid).all()}

    cmp = client.get(f"/api/corporate/entities/{eid}/claim-compare").json()
    assert cmp["risk_change"]["previous_score"] == 62.0 and cmp["risk_change"]["current_score"] == 62.0
    assert cmp["risk_change"]["change_direction"] == "UNCHANGED" and cmp["risk_change"]["risk_score_changed"] is False
    assert cmp["risk_score_unchanged_but_claims_changed"] is True and cmp["substantive_intelligence_change"] is True
    ch = cmp["changes"][0]
    assert ch["previous_status"] == "PENDING_VERIFICATION" and ch["current_status"] == "SUPPORTED"
    assert ch["change_type"] == "STATUS_UPGRADED"
    assert ch["evidence_changes"]["new"] == ["hyp3-evid-legal-2"]
    assert ch["evidence_changes"]["status_changed"] == [{"evidence_id": "hyp3-evid-legal-1", "from": "pending", "to": "verified"}]
    assert cmp["claims_summary"]["newly_supported"] == 1

    # the claim lifecycle / observations never touch stored risk score or evidence confidence
    with SessionLocal() as db:
        after = {r.snapshot_id: (r.risk_score, r.evidence_confidence_snapshot) for r in db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == eid).all()}
    assert before == after

    ov = client.get(f"/api/corporate/entities/{eid}/claim-lifecycle-overview").json()
    assert ov["summary"]["newly_supported"] == 1 and ov["summary"]["status_changes"] == 1

    # controlled case: same dimension score, evidence upgraded -> claim changes but risk score stays identical
    eid2 = "E-LC-IND"
    _event(client, "evt-ind-1", eid2)
    _evidence(client, "evid-ind-1", "evt-ind-1", "partially_supported", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    _assess(client, eid2, {"financial_risk": None, "legal_regulatory_risk": 30.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    _db_update_evidence("evid-ind-1", verification_status="verified", verification_notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _evidence(client, "evid-ind-2", "evt-ind-1", "verified", notes="source=Wire C; independent_sources=Wire C,Wire D; reprint=False")
    _assess(client, eid2, {"financial_risk": None, "legal_regulatory_risk": 30.0, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None})
    cmp2 = client.get(f"/api/corporate/entities/{eid2}/claim-compare").json()
    assert cmp2["risk_change"]["change_direction"] == "UNCHANGED" and cmp2["risk_change"]["risk_score_changed"] is False
    assert cmp2["changes"][0]["previous_status"] == "PARTIALLY_SUPPORTED" and cmp2["changes"][0]["current_status"] == "SUPPORTED"
    assert cmp2["risk_score_unchanged_but_claims_changed"] is True


# --- legacy context + evidence no longer associated --------------------------------------------------------
def test_legacy_context_is_labelled_and_never_fabricated(client):
    eid = "E-LC-LEG"
    _event(client, "evt-leg-1", eid)
    _evidence(client, "evid-leg-1", "evt-leg-1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _assess(client, eid)
    s1 = _snaps(client, eid)[-1]["snapshot_id"]
    _make_legacy(s1)  # simulate a pre-13A legacy snapshot (no recorded context, no auto-created observations)
    _assess(client, eid)
    s2 = _snaps(client, eid)[-1]["snapshot_id"]

    detail = client.get(f"/api/corporate/claims/persistent/{_claims(client, eid)[0]['persistent_claim_id']}").json()
    obs1, obs2 = detail["observations"][0], detail["observations"][1]
    assert obs1["observation_basis"] == "CURRENT_RECORDED_STATE" and obs2["observation_basis"] == "RECORDED_CONTEXT"
    assert any("LEGACY assessment" in lim for lim in obs1["limitations"])
    assert obs1["evidence_snapshot"][0]["provenance_reference"]["status_basis"] == "CURRENT_RECORDED_STATE"
    assert obs2["evidence_snapshot"][0]["provenance_reference"]["status_basis"] == "RECORDED_CONTEXT"
    cmp = client.get(f"/api/corporate/entities/{eid}/claim-compare", params={"previous_assessment_id": s1, "current_assessment_id": s2}).json()
    assert cmp["previous_assessment"]["context_status"] == "LEGACY_CONTEXT_UNAVAILABLE"
    assert cmp["current_assessment"]["context_status"] == "RECORDED_CONTEXT"
    assert any("LEGACY" in lim for lim in cmp["limitations"])
    assert any("differs" in d for d in cmp["coverage"]["differences"])

    # legacy + absent evidence -> NOT_OBSERVED + INSUFFICIENT_COVERAGE, never INACTIVE
    eid2 = "E-LC-LEG2"
    _event(client, "evt-lg-1", eid2)
    _evidence(client, "evid-lg-1", "evt-lg-1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _assess(client, eid2)
    _db_delete_evidence("evid-lg-1")
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent
    with SessionLocal() as db:
        db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == "evt-lg-1").delete(synchronize_session=False)
        db.commit()
    _assess(client, eid2)
    _make_legacy(_snaps(client, eid2)[-1]["snapshot_id"])  # legacy snapshot, not auto-processed
    _assess(client, eid2)  # created while s2 had no observations yet -> auto-sync processes s2 (legacy) and s3
    _make_legacy(_snaps(client, eid2)[-1]["snapshot_id"])
    obs_list = client.get(f"/api/corporate/claims/persistent/{_claims(client, eid2)[0]['persistent_claim_id']}/observations").json()["observations"]
    assert obs_list[1]["observation_result"] == "NOT_OBSERVED" and obs_list[1]["coverage_status"] == "INSUFFICIENT_COVERAGE"
    assert obs_list[1]["lifecycle_status_after"] == "NEW"  # not INACTIVE
    assert "INSUFFICIENT_COVERAGE" in obs_list[1]["change_types"]
    assert all(o["observation_basis"] in ("NOT_OBSERVED", "CURRENT_RECORDED_STATE") for o in obs_list[1:])


def test_evidence_no_longer_associated_and_reappearing_claim(client):
    eid = "E-LC-EV"
    _event(client, "evt-ev-1", eid)
    _evidence(client, "evid-ev-1", "evt-ev-1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _evidence(client, "evid-ev-2", "evt-ev-1", "partially_supported", notes="source=Wire C; independent_sources=Wire C; reprint=False")
    _assess(client, eid)
    s1 = _snaps(client, eid)[-1]["snapshot_id"]
    _db_delete_evidence("evid-ev-2")
    _assess(client, eid)
    s2 = _snaps(client, eid)[-1]["snapshot_id"]
    cmp = client.get(f"/api/corporate/entities/{eid}/claim-compare").json()
    ch = cmp["changes"][0]
    assert ch["previous_status"] == "SUPPORTED" and ch["current_status"] == "SUPPORTED"
    assert ch["change_type"] == "EVIDENCE_CHANGED" and ch["removed_evidence_ids"] == ["evid-ev-2"]
    pc_id = ch["persistent_claim_id"]
    evo = client.get(f"/api/corporate/claims/persistent/{pc_id}/evidence-evolution").json()["evidence_timeline"]
    e2 = next(e for e in evo if e["evidence_id"] == "evid-ev-2")
    assert e2["no_longer_associated_at"] == s2
    assert [o["assessment_id"] for o in e2["observations"]] == [s1]
    tl = client.get(f"/api/corporate/claims/persistent/{pc_id}/timeline").json()["events"]
    assert any(e["type"] == "EVIDENCE_NO_LONGER_ASSOCIATED" and e["evidence_id"] == "evid-ev-2" for e in tl)
    # evidence evolution never claims revocation -> the explanation is explicit
    note = next(e for e in tl if e["type"] == "EVIDENCE_NO_LONGER_ASSOCIATED")
    assert "not evidence that the evidence item was revoked" in note["detail"].lower()


# --- lists, filters, longitudinal, errors ---------------------------------------------------------------------
def test_lists_filters_longitudinal_and_validation(client):
    client.post("/api/corporate/demo/hypothetical-claims")
    eid = "HYPOTHETICAL-CLAIM-DEMO"
    all_items = client.get("/api/corporate/claims/persistent", params={"entity_id": eid}).json()
    assert all_items["total"] == 4
    inactive = client.get("/api/corporate/claims/persistent", params={"entity_id": eid, "lifecycle_status": "INACTIVE"}).json()
    assert inactive["total"] == 1 and inactive["items"][0]["event_type"] == "operational_disruption"
    cyber = client.get("/api/corporate/claims/persistent", params={"entity_id": eid, "dimension": "cyber_network_risk"}).json()
    assert cyber["total"] == 1 and cyber["items"][0]["event_type"] == "data_breach"
    by_change = client.get("/api/corporate/claims/persistent", params={"entity_id": eid, "change_type": "INACTIVE"}).json()
    assert by_change["total"] == 1 and by_change["items"][0]["event_type"] == "operational_disruption"
    paged = client.get("/api/corporate/claims/persistent", params={"entity_id": eid, "limit": 1, "offset": 1}).json()
    assert len(paged["items"]) == 1 and paged["total"] == 4 and paged["offset"] == 1
    # entity isolation
    other = client.get("/api/corporate/claims/persistent", params={"entity_id": "HYPOTHETICAL-INDEPENDENCE-DEMO"}).json()
    assert other["total"] == 1 and other["items"][0]["entity_id"] == "HYPOTHETICAL-INDEPENDENCE-DEMO"

    # longitudinal
    long_all = client.get(f"/api/corporate/entities/{eid}/claim-longitudinal").json()
    assert len(long_all["assessments"]) == 5
    assert [a["index"] for a in long_all["assessments"]] == [1, 2, 3, 4, 5]
    assert all(a["context_status"] == "RECORDED_CONTEXT" for a in long_all["assessments"])
    ops_pc = inactive["items"][0]["persistent_claim_id"]
    long_ops = client.get(f"/api/corporate/entities/{eid}/claim-longitudinal", params={"persistent_claim_id": ops_pc}).json()
    assert len(long_ops["persistent_claims"]) == 1
    assert [a["observation_count"] for a in long_ops["assessments"]] == [0, 1, 1, 1, 1]
    obs_all = [o for a in long_ops["assessments"] for o in a["observations"]]
    assert [o["observation_result"] for o in obs_all] == ["OBSERVED", "OBSERVED", "NOT_OBSERVED", "NOT_OBSERVED"]
    assert obs_all[-1]["lifecycle_status_after"] == "INACTIVE"

    # validation errors
    assert client.get("/api/corporate/claims/persistent/pclaim-doesnotexist").status_code == 404
    assert client.get("/api/corporate/claims/persistent/pclaim-doesnotexist/timeline").status_code == 404
    assert client.get("/api/corporate/entities/NOPE/claim-compare").status_code == 404
    assert client.get("/api/corporate/entities/NOPE/claim-lifecycle-overview").status_code == 404
    e = "E-LC-VAL"
    _event(client, "evt-val-1", e, "lawsuit")
    _assess(client, e)
    assert client.get(f"/api/corporate/entities/{e}/claim-compare").status_code == 422  # only one assessment
    _assess(client, e)
    snaps = _snaps(client, e)
    a, b = snaps[0]["snapshot_id"], snaps[1]["snapshot_id"]
    assert client.get(f"/api/corporate/entities/{e}/claim-compare", params={"previous_assessment_id": a}).status_code == 422
    assert client.get(f"/api/corporate/entities/{e}/claim-compare", params={"previous_assessment_id": b, "current_assessment_id": a}).status_code == 422
    assert client.get(f"/api/corporate/entities/{e}/claim-compare", params={"previous_assessment_id": "snap-missing", "current_assessment_id": b}).status_code == 422
    assert client.get(f"/api/corporate/entities/{e}/claim-changes", params={"assessment_id": "snap-missing"}).status_code == 422
    pc = _claims(client, e)[0]["persistent_claim_id"]
    assert client.post(f"/api/corporate/claims/persistent/{pc}/resolutions", json={"assessment_id": "snap-missing", "resolution_note": "nope"}).status_code == 422
    assert client.post(f"/api/corporate/claims/persistent/{pc}/resolutions", json={"assessment_id": b, "resolution_note": ""}).status_code == 422
    assert client.post("/api/corporate/claims/persistent/pclaim-nope/resolutions", json={"assessment_id": b, "resolution_note": "nope nope"}).status_code == 404


# --- AI evolution explanation + grounding ----------------------------------------------------------------------
class _FakeEvoLLM:
    def __init__(self, summary=None, cite=None, extra=""):
        self.summary = summary
        self.cite = cite
        self.extra = extra

    async def generate_claim_evolution_explanation(self, context):
        from app.agents.agent5.schemas.claim_intelligence import ClaimEvolutionExplanation
        allowed = context.get("allowed_ids", {})
        pids = allowed.get("persistent_claim_ids", [])
        aids = allowed.get("assessment_ids", [])
        text = self.summary if self.summary is not None else f"Persistent claim {pids[0] if pids else 'none'} reviewed across assessments {aids[0] if aids else 'none'}."
        if self.cite:
            text = text + f" See {self.cite}."
        if self.extra:
            text = text + " " + self.extra
        return ClaimEvolutionExplanation(
            summary=text, claim_changes=[], evidence_evolution=[], risk_score_independence=["Risk score is reported independently."],
            unresolved_or_uncertain=[], open_questions=[], citations={k: [] for k in ("persistent_claim_ids", "claim_ids", "assessment_ids", "event_ids", "evidence_ids", "observation_ids", "source_ids")},
        )


def test_ai_evolution_explanation_rule_based_and_llm_grounding(client, monkeypatch):
    import app.agents.agent5.routes as corp_routes
    client.post("/api/corporate/demo/hypothetical-claims")
    seed = client.get("/api/corporate/entities/HYPOTHETICAL-CLAIM-DEMO/claim-compare", params={
        "previous_assessment_id": client.get("/api/corporate/entities/HYPOTHETICAL-CLAIM-DEMO/risk-changes").json()["snapshots"][0]["snapshot_id"],
        "current_assessment_id": client.get("/api/corporate/entities/HYPOTHETICAL-CLAIM-DEMO/risk-changes").json()["snapshots"][1]["snapshot_id"],
    }).json()
    eid = "HYPOTHETICAL-CLAIM-DEMO"
    a1, a2 = seed["previous_assessment"]["snapshot_id"], seed["current_assessment"]["snapshot_id"]

    res = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"previous_assessment_id": a1, "current_assessment_id": a2}).json()
    assert res["generation_mode"] == "RULE_BASED_GROUNDED" and res["grounding"]["valid"] is True
    checks = {c["name"]: c["passed"] for c in res["grounding"]["checks"]}
    assert set(checks) == {"CLAIM_IDS_EXIST", "ASSESSMENT_IDS_EXIST", "EVIDENCE_IDS_EXIST", "EVENT_IDS_EXIST", "ENTITY_OWNERSHIP", "BELONGS_TO_SCOPE", "NUMBERS_GROUNDED", "STATUS_VALUES_VALID", "HISTORICAL_CONTEXT_HONESTY"}
    assert all(checks.values())
    exp = res["explanation"]
    all_text = " ".join([exp["summary"]] + exp["claim_changes"] + exp["evidence_evolution"])
    assert "PENDING_VERIFICATION" in all_text and "SUPPORTED" in all_text
    assert "STATUS_UPGRADED" in exp["summary"]  # primary change types are part of the summary
    assert any("STATUS_UPGRADED" in x for x in exp["claim_changes"])
    assert any("hyp2-evid-legal-3" in x for x in exp["evidence_evolution"])
    assert res["citations"]["persistent_claim_ids"] and res["citations"]["assessment_ids"] == sorted([a1, a2])

    # Demo C (risk score unchanged but claims changed) — independence section
    ind = "HYPOTHETICAL-INDEPENDENCE-DEMO"
    c = client.post(f"/api/corporate/entities/{ind}/claim-evolution-explain", json={}).json()
    assert c["generation_mode"] == "RULE_BASED_GROUNDED" and c["grounding"]["valid"] is True
    indep_text = " ".join(c["explanation"]["risk_score_independence"])
    assert "UNCHANGED" in indep_text and "substantive intelligence change" in indep_text.lower()

    # persistent-claim scope
    pcs = client.get("/api/corporate/claims/persistent", params={"entity_id": eid}).json()["items"]
    legal_pc = next(p for p in pcs if p["event_type"] == "lawsuit")["persistent_claim_id"]
    cs = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"persistent_claim_id": legal_pc}).json()
    assert cs["scope"]["type"] == "PERSISTENT_CLAIM" and cs["grounding"]["valid"] is True
    assert legal_pc in cs["explanation"]["summary"]
    assert cs["citations"]["observation_ids"]

    # valid LLM output -> AI_GENERATED
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvoLLM())
    ok = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"previous_assessment_id": a1, "current_assessment_id": a2}).json()
    assert ok["generation_mode"] == "AI_GENERATED" and ok["grounding"]["valid"] is True

    # unknown persistent claim id -> rejected, deterministic fallback
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvoLLM(cite="pclaim-deadbeef0000"))
    bad = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"previous_assessment_id": a1, "current_assessment_id": a2}).json()
    assert bad["generation_mode"] == "RULE_BASED_FALLBACK" and "pclaim-deadbeef0000" in bad["rejected_citations"]

    # ungrounded number
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvoLLM(summary="Risk score moved by 777.7 points."))
    bad_num = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"previous_assessment_id": a1, "current_assessment_id": a2}).json()
    assert bad_num["generation_mode"] == "RULE_BASED_FALLBACK" and "777.7" in bad_num["rejected_numbers"]

    # status token not present in the analysis (RESOLVED is not part of the A1->A2 scope)
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvoLLM(summary="The claim is RESOLVED now."))
    bad_status = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"previous_assessment_id": a1, "current_assessment_id": a2}).json()
    assert bad_status["generation_mode"] == "RULE_BASED_FALLBACK" and "RESOLVED" in bad_status["rejected_statuses"]

    # identifier of another entity
    other = "E-LC-OTHER"
    _event(client, "evt-oth-1", other, "data_breach")
    _assess(client, other)
    other_pc = _claims(client, other)[0]["persistent_claim_id"]
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvoLLM(cite=other_pc))
    foreign = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"previous_assessment_id": a1, "current_assessment_id": a2}).json()
    assert foreign["generation_mode"] == "RULE_BASED_FALLBACK" and other_pc in foreign["rejected_citations"]

    # legacy context honesty: a legacy pair whose LLM text omits legacy must be rejected
    leg = "E-LC-EXPLEG"
    _event(client, "evt-el-1", leg)
    _evidence(client, "evid-el-1", "evt-el-1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B")
    _assess(client, leg)
    s1 = _snaps(client, leg)[-1]["snapshot_id"]
    _make_legacy(s1)
    _assess(client, leg)
    s2 = _snaps(client, leg)[-1]["snapshot_id"]
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: None)  # rule-based only
    rule = client.post(f"/api/corporate/entities/{leg}/claim-evolution-explain", json={"previous_assessment_id": s1, "current_assessment_id": s2}).json()
    assert rule["generation_mode"] == "RULE_BASED_GROUNDED" and rule["grounding"]["valid"] is True
    assert "LEGACY" in rule["explanation"]["summary"].upper()
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _FakeEvoLLM())
    dishonest = client.post(f"/api/corporate/entities/{leg}/claim-evolution-explain", json={"previous_assessment_id": s1, "current_assessment_id": s2}).json()
    assert dishonest["generation_mode"] == "RULE_BASED_FALLBACK"
    assert "HISTORICAL_CONTEXT_HONESTY" in dishonest["fallback_reason"]  # the failed grounding check is reported
    assert dishonest["grounding"]["valid"] is True  # the returned deterministic fallback is grounded

    # LLM exception -> fallback
    class _Boom:
        async def generate_claim_evolution_explanation(self, context):
            raise RuntimeError("timeout")
    monkeypatch.setattr(corp_routes, "get_corporate_llm", lambda: _Boom())
    failed = client.post(f"/api/corporate/entities/{eid}/claim-evolution-explain", json={"previous_assessment_id": a1, "current_assessment_id": a2}).json()
    assert failed["generation_mode"] == "RULE_BASED_FALLBACK" and failed["grounding"]["valid"] is True
