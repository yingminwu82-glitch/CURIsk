"""Phase 13D — Claim Lifecycle Operations & Management tests."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.agents.agent5.services.dimensions import DIMENSION_KEYS

W_EQUAL = {k: 1 / 6 for k in DIMENSION_KEYS}
D_LEGAL = lambda v: {"financial_risk": None, "legal_regulatory_risk": v, "reputation_risk": None, "operational_risk": None, "transaction_risk": None, "cyber_network_risk": None}


def _event(client, event_id, entity_id, event_type="lawsuit", description=None, event_time="2026-02-01T00:00:00Z"):
    r = client.post("/api/corporate/events", json=[{
        "event_id": event_id, "entity_id": entity_id, "event_type": event_type, "event_time": event_time,
        "description": description if description is not None else f"Reported {event_type} for {entity_id}", "evidence_ids": [],
    }])
    assert r.status_code == 200, r.text


def _evidence(client, evidence_id, event_id, status, *, notes=None, url=None, published="2026-02-01T00:00:00Z", reliability=0.8):
    body = {"evidence_id": evidence_id, "event_id": event_id, "source_url": url or f"https://news.test/{evidence_id}",
            "verification_status": status, "source_reliability": reliability, "published_at": published, "verification_notes": notes}
    r = client.post("/api/corporate/evidence", json=[body])
    assert r.status_code == 200, r.text


def _assess(client, entity_id, dims=None):
    r = client.post(f"/api/corporate/entities/{entity_id}/assess", json={"weights": W_EQUAL, "dimension_scores": dims or D_LEGAL(15.0)})
    assert r.status_code == 200, r.text
    return r.json()


def _snaps(client, entity_id):
    return client.get(f"/api/corporate/entities/{entity_id}/risk-changes").json()["snapshots"]


def _claims(client, entity_id):
    r = client.get("/api/corporate/claims/persistent", params={"entity_id": entity_id})
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _delete_evidence_and_event(evidence_id, event_id):
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
    with SessionLocal() as db:
        db.query(Evidence).filter(Evidence.evidence_id == evidence_id).delete(synchronize_session=False)
        db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == event_id).delete(synchronize_session=False)
        db.commit()


# ============================================================ Module A — Automatic Sync
def test_auto_sync_creates_observations_after_assessment_idempotently(client):
    eid = "E-SYNC"
    _event(client, "evt-sync-1", eid)
    _evidence(client, "evid-sync-1", "evt-sync-1", "pending", notes="source=Wire A; independent_sources=Wire A; reprint=False")
    res1 = _assess(client, eid, D_LEGAL(5.0))
    assert res1["risk_score"] == 5.0
    # no manual sync call: the observation already exists right after the assessment
    items = _claims(client, eid)
    assert len(items) == 1 and items[0]["observation_count"] == 1
    obs = items[0]["latest_observation"]
    assert obs["observation_basis"] == "RECORDED_CONTEXT" and obs["verification_status"] == "PENDING_VERIFICATION"
    tasks = client.get("/api/corporate/claims/sync/tasks", params={"entity_id": eid}).json()
    assert tasks["total"] == 1
    t = tasks["items"][0]
    assert t["status"] == "COMPLETED" and t["trigger"] == "AUTO" and t["observation_count"] == 1
    assert t["assessment_id"] == _snaps(client, eid)[-1]["snapshot_id"] and t["completed_at"] and t["last_error"] is None
    assert t["task_id"].startswith("csync-")

    # second assessment -> second auto task + observation, history unchanged
    _evidence(client, "evid-sync-2", "evt-sync-1", "verified", notes="source=Wire B; independent_sources=Wire B,Wire C; reprint=False")
    res2 = _assess(client, eid, D_LEGAL(30.0))
    tasks2 = client.get("/api/corporate/claims/sync/tasks", params={"entity_id": eid}).json()
    assert tasks2["total"] == 2 and all(x["status"] == "COMPLETED" for x in tasks2["items"])
    detail = client.get(f"/api/corporate/claims/persistent/{items[0]['persistent_claim_id']}").json()
    assert len(detail["observations"]) == 2
    assert detail["observations"][1]["lifecycle_status_after"] == "SUPPORTED"
    assert detail["observations"][0]["verification_status"] == "PENDING_VERIFICATION"  # history unchanged

    # idempotent: explicit sync and retry on completed task do nothing
    sync = client.post("/api/corporate/claims/persistent/sync", json={"entity_id": eid}).json()
    assert sync["processed_now"] == [] and sync["already_processed"] == 2
    assert client.post(f"/api/corporate/claims/sync/tasks/{t['task_id']}/retry").status_code == 409
    detail_after = client.get(f"/api/corporate/claims/persistent/{items[0]['persistent_claim_id']}").json()
    assert [o["observation_id"] for o in detail_after["observations"]] == [o["observation_id"] for o in detail["observations"]]
    snaps = _snaps(client, eid)[-1]
    assert snaps["risk_score"] == res2["risk_score"] == 30.0
    # evidence snapshot rows are not duplicated by repeated sync
    n_ev = sum(len(o["evidence_snapshot"]) for o in detail_after["observations"])
    client.post("/api/corporate/claims/persistent/sync", json={"entity_id": eid})
    detail_again = client.get(f"/api/corporate/claims/persistent/{items[0]['persistent_claim_id']}").json()
    assert sum(len(o["evidence_snapshot"]) for o in detail_again["observations"]) == n_ev == 3


def test_sync_failure_does_not_affect_assessment_and_retry_recovers(client, monkeypatch):
    from app.shared.core.database import SessionLocal
    from app.agents.agent5.models.corporate_entities import AssessmentSnapshot
    from app.agents.agent5.services.claim_intelligence import ClaimIntelligenceService

    eid = "E-SYNC-FAIL"
    _event(client, "evt-sf-1", eid)
    _evidence(client, "evid-sf-1", "evt-sf-1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")

    original = ClaimIntelligenceService._process_snapshot

    def boom(self, entity_id, snap, index, rows):
        raise RuntimeError("observation store unavailable; api_key=sk-secret123456 token=abc")

    monkeypatch.setattr(ClaimIntelligenceService, "_process_snapshot", boom)
    res = _assess(client, eid, D_LEGAL(30.0))
    # assessment itself succeeded, risk score is the engine value, snapshot stored
    assert res["risk_score"] == 30.0
    with SessionLocal() as db:
        snap = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == eid).order_by(AssessmentSnapshot.id.desc()).first()
        assert snap is not None and snap.risk_score == 30.0
        conf_before = dict(snap.evidence_confidence_snapshot)
        snapshot_id = snap.snapshot_id
    # no observations were written for the failed sync
    assert client.get("/api/corporate/claims/persistent", params={"entity_id": eid}).json()["total"] == 0
    tasks = client.get("/api/corporate/claims/sync/tasks", params={"entity_id": eid}).json()
    assert tasks["total"] == 1
    t = tasks["items"][0]
    assert t["status"] == "FAILED" and t["assessment_id"] == snapshot_id
    assert t["retry_count"] == 2  # bounded automatic retries (AUTO_RETRY_LIMIT = 2)
    assert t["last_error"].startswith("RuntimeError: observation store unavailable")
    assert "sk-secret123456" not in t["last_error"] and "token=abc" not in t["last_error"]
    assert "[redacted]" in t["last_error"] and "Traceback" not in t["last_error"]
    # sync monitor + dashboard reflect the failure
    st = client.get("/api/corporate/claims/operations/sync-status", params={"entity_id": eid}).json()
    assert st["summary"]["FAILED"] == 1 and st["summary"]["COMPLETED"] == 0 and len(st["failed_tasks"]) == 1
    ov = client.get("/api/corporate/claims/operations/overview", params={"entity_id": eid}).json()
    assert ov["kpis"]["failed_sync_tasks"] == 1 and ov["kpis"]["completed_sync_tasks"] == 0
    assert client.get(f"/api/corporate/claims/sync/tasks/{t['task_id']}").json()["status"] == "FAILED"
    assert client.get("/api/corporate/claims/sync/tasks/csync-nope").status_code == 404

    # retry after the failure cause is gone
    monkeypatch.setattr(ClaimIntelligenceService, "_process_snapshot", original)
    retried = client.post(f"/api/corporate/claims/sync/tasks/{t['task_id']}/retry")
    assert retried.status_code == 200, retried.text
    rt = retried.json()
    assert rt["status"] == "COMPLETED" and rt["observation_count"] == 1 and rt["retry_count"] == 3 and rt["last_error"] is None
    assert rt["trigger"] == "RETRY" and rt["task_id"] == t["task_id"]
    # observations exist now; the assessment snapshot (risk score / confidence) was never modified
    items = _claims(client, eid)
    assert len(items) == 1 and items[0]["observation_count"] == 1
    with SessionLocal() as db:
        snap = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.snapshot_id == snapshot_id).first()
        assert snap.risk_score == 30.0 and dict(snap.evidence_confidence_snapshot) == conf_before
    st2 = client.get("/api/corporate/claims/operations/sync-status", params={"entity_id": eid}).json()
    assert st2["summary"]["FAILED"] == 0 and st2["summary"]["COMPLETED"] == 1
    assert st2["last_success"]["task_id"] == t["task_id"]
    # completed task cannot be re-run
    assert client.post(f"/api/corporate/claims/sync/tasks/{t['task_id']}/retry").status_code == 409


# ============================================================ Module B — Resolution Management
def test_resolution_validation_manual_verification_and_history(client):
    eid = "E-OPS-RES"
    _event(client, "evt-or-1", eid)
    _evidence(client, "evid-or-1", "evt-or-1", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B; reprint=False")
    _evidence(client, "evid-or-2", "evt-or-1", "partially_supported", notes="source=Wire C; independent_sources=Wire C; reprint=False")
    _assess(client, eid, D_LEGAL(45.0))
    # another entity's evidence must not be usable
    _event(client, "evt-other-1", "E-OPS-OTHER")
    _evidence(client, "evid-other-1", "evt-other-1", "verified", notes="source=Wire Z; independent_sources=Wire Z")
    _assess(client, "E-OPS-OTHER", D_LEGAL(30.0))

    pc = _claims(client, eid)[0]["persistent_claim_id"]
    other_pc = _claims(client, "E-OPS-OTHER")[0]["persistent_claim_id"]
    assert other_pc != pc
    url = f"/api/corporate/claims/persistent/{pc}/resolutions"
    base = {"resolution_type": "REGULATORY_MATTER_CLOSED", "resolution_reason": "Matter closed by the regulator", "resolution_date": "2026-12-20"}

    # unknown claim / unknown evidence / foreign evidence
    assert client.post("/api/corporate/claims/persistent/pclaim-nope/resolutions", json={**base, "evidence_ids": ["evid-or-1"]}).status_code == 404
    assert client.post(url, json={**base, "evidence_ids": ["evid-does-not-exist"]}).status_code == 422
    foreign = client.post(url, json={**base, "evidence_ids": ["evid-other-1"]})
    assert foreign.status_code == 422 and "not found for entity" in foreign.json()["detail"]
    # OTHER requires a description; reason required; manual verification requires detailed notes
    assert client.post(url, json={"resolution_type": "OTHER", "resolution_reason": "Something", "resolution_date": "2026-12-20"}).status_code == 422
    assert client.post(url, json={"resolution_type": "ISSUE_REMEDIATED", "resolution_reason": "   ", "evidence_ids": ["evid-or-1"], "resolution_date": "2026-12-20"}).status_code == 422
    manual_short = client.post(url, json={**base, "verification_notes": "looks fine"})
    assert manual_short.status_code == 422 and "MANUAL_VERIFICATION" in manual_short.json()["detail"]
    # implausible dates
    assert client.post(url, json={**base, "evidence_ids": ["evid-or-1"], "resolution_date": "2099-01-01"}).status_code == 422
    assert client.post(url, json={**base, "evidence_ids": ["evid-or-1"], "resolution_date": "2020-01-01"}).status_code == 422
    # unknown / already processed assessment cannot be targeted
    assert client.post(url, json={**base, "evidence_ids": ["evid-or-1"], "assessment_id": "snap-nope"}).status_code == 422
    processed = _snaps(client, eid)[-1]["snapshot_id"]
    assert client.post(url, json={**base, "evidence_ids": ["evid-or-1"], "assessment_id": processed}).status_code == 409

    # valid evidence-backed resolution -> PENDING_EFFECTIVE, history untouched
    obs_before = client.get(url).json()
    rec = client.post(url, json={**base, "evidence_ids": ["evid-or-1"], "verification_notes": "Closure notice verified against Wire A.", "recorded_by": "analyst-7"})
    assert rec.status_code == 201, rec.text
    rb = rec.json()
    assert rb["status"] == "PENDING_EFFECTIVE" and rb["basis"] == "EVIDENCE_BACKED" and rb["future_effective"] is True
    assert rb["resolution_type"] == "REGULATORY_MATTER_CLOSED" and rb["resolution_reason"] == "Matter closed by the regulator"
    assert rb["effective_from_assessment_id"] is None and rb["effective_assessment_id"] is None
    assert rb["lifecycle_result"] == "PENDING_EFFECTIVE"
    detail0 = client.get(f"/api/corporate/claims/persistent/{pc}").json()
    assert detail0["current_lifecycle_status"] == "NEW"  # first observation; not resolved yet
    hist = client.get(url).json()
    assert hist["total"] == 1
    h0 = hist["resolutions"][0]
    assert h0["record_id"] == rb["record_id"] and h0["recorded_by"] == "analyst-7"
    assert h0["supporting_evidence"] == [{"evidence_id": "evid-or-1", "exists": True, "verification_status": "verified", "source_url": "https://news.test/evid-or-1"}]
    assert h0["verification_notes"].startswith("Closure notice verified")
    # pending resolution queue shows it
    pr = client.get("/api/corporate/claims/operations/pending-resolution", params={"entity_id": eid}).json()
    assert pr["summary"]["pending"] == 1 and pr["pending"][0]["record_id"] == rb["record_id"]
    assert pr["summary"]["effective"] == 0

    # a manual-verification resolution (no evidence, detailed notes) is clearly labelled
    manual = client.post(url, json={"resolution_type": "FALSE_POSITIVE_CONFIRMED", "resolution_reason": "Analyst verified the alert as a false positive",
                                    "resolution_date": "2026-12-21", "verification_notes": "Reviewed the underlying filing and confirmed it does not name this entity; no evidence row is directly linked."})
    assert manual.status_code == 201, manual.text
    mb = manual.json()
    assert mb["basis"] == "MANUAL_VERIFICATION" and mb["evidence_ids"] == []
    assert client.get("/api/corporate/claims/operations/pending-resolution", params={"entity_id": eid}).json()["summary"]["manual_verification"] == 1

    # the next assessment triggers auto-sync; the latest pending resolution becomes EFFECTIVE from it
    _assess(client, eid, D_LEGAL(45.0))
    s_new = _snaps(client, eid)[-1]["snapshot_id"]
    detail1 = client.get(f"/api/corporate/claims/persistent/{pc}").json()
    assert detail1["current_lifecycle_status"] == "RESOLVED"
    assert [o["observation_id"] for o in detail1["observations"][:-1]] == [o["observation_id"] for o in detail0["observations"]]
    assert detail1["observations"][0]["lifecycle_status_after"] == "NEW"  # past observations unchanged
    obs_new = detail1["observations"][-1]
    assert obs_new["assessment_id"] == s_new and obs_new["resolution_applied"] is True and obs_new["lifecycle_transition"] == "RESOLVED"
    assert "L7_RESOLUTION_RECORDED" in obs_new["rules_applied"]
    hist2 = client.get(url).json()
    by_id = {r["record_id"]: r for r in hist2["resolutions"]}
    assert by_id[mb["record_id"]]["status"] == "EFFECTIVE" and by_id[mb["record_id"]]["effective_assessment_id"] == s_new
    assert by_id[rb["record_id"]]["status"] == "PENDING_EFFECTIVE"  # earlier record superseded by the later one
    pr2 = client.get("/api/corporate/claims/operations/pending-resolution", params={"entity_id": eid}).json()
    assert pr2["summary"]["pending"] == 1 and pr2["summary"]["effective"] == 1
    # detail resolution_records expose the effective history
    rr = detail1["resolution_records"]
    assert any(r["status"] == "EFFECTIVE" and r["effective_assessment_id"] == s_new and r["lifecycle_result"] == "RESOLVED" for r in rr)
    assert any(r["basis"] == "MANUAL_VERIFICATION" and r["resolution_type"] == "FALSE_POSITIVE_CONFIRMED" for r in rr)
    # the other entity is untouched by this resolution
    assert client.get(f"/api/corporate/claims/persistent/{other_pc}").json()["current_lifecycle_status"] == "NEW"
    # the claim still reports its real evidence snapshot at the assessment where the resolution applied
    ev_ids = [e["evidence_id"] for e in obs_new["evidence_snapshot"]]
    assert set(ev_ids) == {"evid-or-1", "evid-or-2"}


# ============================================================ Module C — Match Review
def test_match_review_queue_comparison_and_decisions(client):
    seed = client.post("/api/corporate/demo/hypothetical-operations")
    assert seed.status_code == 200, seed.text
    again = client.post("/api/corporate/demo/hypothetical-operations").json()
    assert [s["snapshot_id"] for s in again["entities"][0]["snapshots"]] == [s["snapshot_id"] for s in seed.json()["entities"][0]["snapshots"]]
    eid = "HYPOTHETICAL-MATCH-DEMO"
    pcs = {c["anchor_event_ids"][0]: c for c in _claims(client, eid)}
    assert set(pcs) == {"hyp5-evt-legal-1", "hyp5-evt-legal-2", "hyp5-evt-legal-3"}
    pc1, pc2, pc3 = pcs["hyp5-evt-legal-1"]["persistent_claim_id"], pcs["hyp5-evt-legal-2"]["persistent_claim_id"], pcs["hyp5-evt-legal-3"]["persistent_claim_id"]

    # the queue is populated lazily from the stored observations
    q = client.get("/api/corporate/claims/match-reviews", params={"entity_id": eid}).json()
    assert q["total"] == 2
    by_cand = {r["candidate_persistent_claim_id"]: r for r in q["items"]}
    r2 = by_cand[pc2]
    r3 = by_cand[pc3]
    assert r2["match_result"] == "POSSIBLE_MATCH" and r2["status"] == "PENDING_REVIEW"
    assert r2["target_persistent_claim_id"] == pc1 and r2["candidate_persistent_claim_ids"] == [pc1]
    assert r2["data_nature"] == "HYPOTHETICAL" and r2["risk_dimension"] == "legal_regulatory_risk" and r2["event_type"] == "lawsuit"
    assert r2["proposition_similarity"] == 1.0 and r2["match_certainty"] == pytest.approx(0.8, abs=1e-6)
    assert r2["review_id"].startswith("cmrev-")
    assert r3["match_result"] == "UNCERTAIN" and len(r3["candidate_persistent_claim_ids"]) == 2
    assert set(r3["candidate_persistent_claim_ids"]) == {pc1, pc2}

    # detail: side-by-side comparison + match basis
    detail = client.get(f"/api/corporate/claims/match-reviews/{r2['review_id']}").json()
    cmp = detail["comparison"]
    assert cmp["candidate"]["persistent_claim_id"] == pc2 and cmp["candidate"]["latest_observation"]["verification_status"] == "PARTIALLY_SUPPORTED"
    assert cmp["target"]["persistent_claim_id"] == pc1 and len(cmp["target"]["observations"]) == 3
    f = cmp["features"]
    assert f["proposition_similarity"] == 1.0 and f["event_type_match"] is True and f["dimension_match"] is True
    assert f["evidence_overlap"] == 0.0 and f["stable_event_id_match"] is False
    assert f["time_consistency"]["within_2_days"] is True and f["time_consistency"]["same_event_time"] is False
    assert "M3_EVENT_TYPE_AND_DIMENSION_MATCH" in f["rules"]
    assert cmp["decision_options"] == ["CONFIRM_MATCH", "KEEP_SEPARATE"]
    assert client.get("/api/corporate/claims/match-reviews/cmrev-nope").status_code == 404

    # --- KEEP_SEPARATE on the POSSIBLE_MATCH review
    obs_pc2_before = client.get(f"/api/corporate/claims/persistent/{pc2}").json()["observations"]
    d1 = client.post(f"/api/corporate/claims/match-reviews/{r2['review_id']}/decision", json={"decision": "KEEP_SEPARATE", "reason": "Different filings; not confirmed as the same matter.", "reviewed_by": "analyst-2"})
    assert d1.status_code == 200, d1.text
    db1 = d1.json()
    assert db1["status"] == "KEPT_SEPARATE" and db1["decision_reason"].startswith("Different filings") and db1["reviewed_by"] == "analyst-2" and db1["reviewed_at"]
    assert db1["canonical_link"] is None
    # idempotent repeat of the same decision; a different decision is rejected (decisions are final)
    assert client.post(f"/api/corporate/claims/match-reviews/{r2['review_id']}/decision", json={"decision": "KEEP_SEPARATE", "reason": "Confirmed again.", "reviewed_by": "analyst-2"}).json()["status"] == "KEPT_SEPARATE"
    assert client.post(f"/api/corporate/claims/match-reviews/{r2['review_id']}/decision", json={"decision": "CONFIRM_MATCH", "reason": "Changed my mind."}).status_code == 409
    # both persistent claims and their history are untouched by KEEP_SEPARATE
    assert client.get(f"/api/corporate/claims/persistent/{pc2}").json()["observations"] == obs_pc2_before
    assert client.get(f"/api/corporate/claims/persistent/{pc2}").json()["canonical"]["canonical_persistent_claim_id"] is None
    assert len(_claims(client, eid)) == 3

    # --- CONFIRM_MATCH on the UNCERTAIN review (choose the second candidate as canonical target)
    target = pc2
    assert client.post(f"/api/corporate/claims/match-reviews/{r3['review_id']}/decision", json={"decision": "CONFIRM_MATCH", "reason": "Same filing re-reported; confirmed same matter.", "target_persistent_claim_id": "pclaim-not-a-candidate"}).status_code == 422
    assert client.post(f"/api/corporate/claims/match-reviews/{r3['review_id']}/decision", json={"decision": "CONFIRM_MATCH", "reason": "Same filing re-reported; confirmed same matter.", "target_persistent_claim_id": pc3}).status_code == 422
    assert client.post(f"/api/corporate/claims/match-reviews/{r3['review_id']}/decision", json={"decision": "CONFIRM_MATCH", "reason": "  "}).status_code == 422
    # missing reason -> 422 from the request schema
    assert client.post(f"/api/corporate/claims/match-reviews/{r3['review_id']}/decision", json={"decision": "CONFIRM_MATCH"}).status_code == 422
    obs_pc3_before = client.get(f"/api/corporate/claims/persistent/{pc3}").json()["observations"]
    d2 = client.post(f"/api/corporate/claims/match-reviews/{r3['review_id']}/decision", json={"decision": "CONFIRM_MATCH", "reason": "Same filing re-reported; confirmed same matter.", "target_persistent_claim_id": target, "reviewed_by": "analyst-3"})
    assert d2.status_code == 200, d2.text
    db2 = d2.json()
    assert db2["status"] == "CONFIRMED_MATCH" and db2["target_persistent_claim_id"] == target and db2["reviewed_by"] == "analyst-3"
    link = db2["canonical_link"]
    assert link["canonical_persistent_claim_id"] == target and link["linked_persistent_claim_id"] == pc3 and link["review_id"] == r3["review_id"]
    assert link["link_id"].startswith("clink-")
    # nothing was merged or rewritten: both persistent claims still exist with their own ids and observations
    assert len(_claims(client, eid)) == 3
    assert client.get(f"/api/corporate/claims/persistent/{pc3}").json()["observations"] == obs_pc3_before
    cand_detail = client.get(f"/api/corporate/claims/persistent/{pc3}").json()
    assert cand_detail["canonical"]["canonical_persistent_claim_id"] == target
    assert cand_detail["persistent_claim_id"] == pc3 and cand_detail["current_lifecycle_status"] == "NEW"
    tgt_detail = client.get(f"/api/corporate/claims/persistent/{target}").json()
    assert tgt_detail["canonical"]["linked_persistent_claim_ids"] == [pc3]
    assert tgt_detail["canonical"]["linked_claims"][0]["persistent_claim_id"] == pc3
    assert len(tgt_detail["observations"]) == 2 and all(o["persistent_claim_id"] == target for o in tgt_detail["observations"])  # the canonical claim keeps its own history
    # idempotent repeat
    assert client.post(f"/api/corporate/claims/match-reviews/{r3['review_id']}/decision", json={"decision": "CONFIRM_MATCH", "reason": "Same filing re-reported; confirmed same matter.", "target_persistent_claim_id": target}).json()["status"] == "CONFIRMED_MATCH"

    # filters reflect the recorded decisions
    assert client.get("/api/corporate/claims/match-reviews", params={"entity_id": eid, "status": "PENDING_REVIEW"}).json()["total"] == 0
    assert client.get("/api/corporate/claims/match-reviews", params={"entity_id": eid, "status": "KEPT_SEPARATE"}).json()["total"] == 1
    assert client.get("/api/corporate/claims/match-reviews", params={"entity_id": eid, "status": "CONFIRMED_MATCH"}).json()["total"] == 1
    assert client.get("/api/corporate/claims/match-reviews", params={"entity_id": eid, "match_result": "UNCERTAIN"}).json()["total"] == 1

    # subsequent assessments keep tracking the linked claim under its own id, resolvable to its canonical claim
    _assess(client, eid, D_LEGAL(45.0))
    cand_after = client.get(f"/api/corporate/claims/persistent/{pc3}").json()
    assert len(cand_after["observations"]) == 2 and cand_after["observations"][1]["match_result"] == "MATCHED"
    assert cand_after["canonical"]["canonical_persistent_claim_id"] == target
    listed = {c["persistent_claim_id"]: c for c in _claims(client, eid)}
    assert listed[pc3]["canonical_persistent_claim_id"] == target and listed[target]["linked_persistent_claim_ids"] == [pc3]
    # no new review was created by the re-observation
    assert client.get("/api/corporate/claims/match-reviews", params={"entity_id": eid}).json()["total"] == 2


# ============================================================ Module D — Operations dashboard
def test_operations_overview_and_queues_consistent_with_api(client, monkeypatch):
    empty = client.get("/api/corporate/claims/operations/overview").json()
    assert empty["empty"] is True
    assert empty["kpis"]["pending_verification"] == 0 and empty["kpis"]["inactive_claims"] == 0 and empty["kpis"]["failed_sync_tasks"] == 0
    assert empty["recent_lifecycle_changes"] == []

    # --- pending verification entity
    _event(client, "evt-op-pv", "E-OPS-PV")
    _evidence(client, "evid-op-pv", "evt-op-pv", "pending", notes="source=Wire A; independent_sources=Wire A")
    _assess(client, "E-OPS-PV", D_LEGAL(5.0))
    pv = client.get("/api/corporate/claims/operations/pending-verification", params={"entity_id": "E-OPS-PV"}).json()
    assert pv["total"] == 1
    it = pv["items"][0]
    assert it["entity_id"] == "E-OPS-PV" and it["verification_status"] == "PENDING_VERIFICATION"
    assert it["pending_evidence_ids"] == ["evid-op-pv"] and it["evidence_ids"] == ["evid-op-pv"]
    assert it["latest_assessment_id"] == _snaps(client, "E-OPS-PV")[-1]["snapshot_id"]
    assert it["lifecycle_status"] == "NEW" and it["risk_dimension"] == "legal_regulatory_risk"
    # after a verified second assessment the claim leaves the queue
    _evidence(client, "evid-op-pv2", "evt-op-pv", "verified", notes="source=Wire B; independent_sources=Wire B,Wire C")
    _assess(client, "E-OPS-PV", D_LEGAL(30.0))
    assert client.get("/api/corporate/claims/operations/pending-verification", params={"entity_id": "E-OPS-PV"}).json()["total"] == 0

    # --- inactive entity (2 consecutive covered non-observations)
    _event(client, "evt-op-in", "E-OPS-INACT")
    _evidence(client, "evid-op-in", "evt-op-in", "verified", notes="source=Wire A; independent_sources=Wire A,Wire B")
    _assess(client, "E-OPS-INACT", D_LEGAL(30.0))
    _delete_evidence_and_event("evid-op-in", "evt-op-in")
    _assess(client, "E-OPS-INACT", D_LEGAL(15.0))
    _assess(client, "E-OPS-INACT", D_LEGAL(15.0))
    inact = client.get("/api/corporate/claims/operations/inactive", params={"entity_id": "E-OPS-INACT"}).json()
    assert inact["total"] == 1
    ia = inact["items"][0]
    assert ia["current_lifecycle_status"] == "INACTIVE" and ia["rule"] == "SYSTEM_ANALYSIS_RULE"
    assert ia["consecutive_covered_not_observed"] == 2 and ia["coverage_status"] == "COVERED"
    assert "NOT RESOLVED" in ia["note"] and "SYSTEM_ANALYSIS_RULE" in ia["inactive_rule"]
    assert ia["last_observed_verification_status"] == "SUPPORTED"
    assert [e["evidence_id"] for e in ia["historical_evidence"]] == ["evid-op-in"]

    # --- pending resolution (manual verification) on the verified pending-verification claim
    pc_pv = _claims(client, "E-OPS-PV")[0]["persistent_claim_id"]
    rec = client.post(f"/api/corporate/claims/persistent/{pc_pv}/resolutions", json={
        "resolution_type": "ISSUE_REMEDIATED", "resolution_reason": "Issue remediated per analyst review",
        "resolution_date": "2026-12-22",
        "verification_notes": "Analyst reviewed the latest filing and confirmed remediation; no evidence row is directly linked.",
    })
    assert rec.status_code == 201

    # --- a failed sync task
    from app.agents.agent5.services.claim_intelligence import ClaimIntelligenceService
    original = ClaimIntelligenceService._process_snapshot
    monkeypatch.setattr(ClaimIntelligenceService, "_process_snapshot", lambda self, e, s, i, r: (_ for _ in ()).throw(RuntimeError("transient claim store error")))
    _event(client, "evt-op-fail", "E-OPS-FAIL")
    _assess(client, "E-OPS-FAIL", D_LEGAL(10.0))
    monkeypatch.setattr(ClaimIntelligenceService, "_process_snapshot", original)

    # --- overview KPIs match the queue endpoints
    ov = client.get("/api/corporate/claims/operations/overview").json()
    k = ov["kpis"]
    assert k["pending_verification"] == client.get("/api/corporate/claims/operations/pending-verification").json()["total"] == 0
    assert k["inactive_claims"] == inact["total"] == 1
    pr = client.get("/api/corporate/claims/operations/pending-resolution").json()
    assert k["pending_resolutions"] == pr["summary"]["pending"] == 1
    assert k["manual_verification_resolutions"] == pr["summary"]["manual_verification"] == 1
    sync = client.get("/api/corporate/claims/operations/sync-status").json()
    assert k["failed_sync_tasks"] == sync["summary"]["FAILED"] == 1 and k["pending_sync_tasks"] == 0
    assert k["completed_sync_tasks"] == sync["summary"]["COMPLETED"] >= 5
    assert k["persistent_claims_total"] == client.get("/api/corporate/claims/persistent").json()["total"]
    assert k["pending_match_reviews"] == 0
    assert ov["last_successful_sync"]["status"] == "COMPLETED"
    assert ov["empty"] is False
    assert any("INACTIVE" in c["change_types"] or "NOT_OBSERVED" in c["change_types"] for c in ov["recent_lifecycle_changes"])
    # entity-scoped overview is consistent for one entity
    ov_in = client.get("/api/corporate/claims/operations/overview", params={"entity_id": "E-OPS-INACT"}).json()
    assert ov_in["kpis"]["inactive_claims"] == 1 and ov_in["kpis"]["pending_verification"] == 0 and ov_in["kpis"]["failed_sync_tasks"] == 0
    # pagination
    assert client.get("/api/corporate/claims/operations/pending-verification", params={"limit": 1, "offset": 1}).json()["items"] == []
    tasks = client.get("/api/corporate/claims/sync/tasks", params={"entity_id": "E-OPS-FAIL"}).json()
    assert tasks["total"] == 1 and tasks["items"][0]["status"] == "FAILED" and tasks["items"][0]["retry_count"] == 2
    # retry from the operations monitor recovers it
    ok = client.post(f"/api/corporate/claims/sync/tasks/{tasks['items'][0]['task_id']}/retry")
    assert ok.status_code == 200 and ok.json()["status"] == "COMPLETED" and ok.json()["observation_count"] == 1
    ov2 = client.get("/api/corporate/claims/operations/overview").json()
    assert ov2["kpis"]["failed_sync_tasks"] == 0
