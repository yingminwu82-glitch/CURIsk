"""Phase 13C — HYPOTHETICAL demo scenarios for Persistent Claim & Temporal Risk Intelligence.

Clearly-labelled synthetic data (entities ``HYPOTHETICAL-CLAIM-DEMO`` and
``HYPOTHETICAL-INDEPENDENCE-DEMO``; event/evidence ids prefixed ``hyp2-`` / ``hyp3-``;
descriptions start with ``[HYPOTHETICAL]``). Kept separate from every real entity.

Scenario HYPOTHETICAL-CLAIM-DEMO (5 assessments):
  A1  legal lawsuit claim, evidence pending            -> PENDING_VERIFICATION (lifecycle NEW)
  A2  evidence verified + new independent evidence      -> SUPPORTED (Demo A: PENDING -> SUPPORTED)
  A3  contradicting evidence added                      -> CONTRADICTED
  A4  contradicting evidence no longer observed         -> CONTRADICTION_REMOVED (not CONFLICT_RESOLVED)
      (operational claim not observed, coverage ok; reputation claim not observed, coverage insufficient)
  A5  same contradicting evidence now verified           -> CONFLICT_RESOLVED; operational claim INACTIVE; reputation NOT_OBSERVED + INSUFFICIENT_COVERAGE

Scenario HYPOTHETICAL-INDEPENDENCE-DEMO (2 assessments):
  C1  legal claim, evidence pending, dimension score 62 -> PENDING_VERIFICATION, risk score 62
  C2  evidence verified + new verified evidence, SAME dimension score 62 -> SUPPORTED, risk score still 62
      (Demo C: risk score unchanged, claim & evidence changed)
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.agents.agent5.models.claim_intelligence_entities import (
    ClaimObservation,
    ClaimObservationEvidence,
    ClaimResolutionRecord,
    PersistentClaim,
)
from app.agents.agent5.models.corporate_entities import (
    AssessmentContextSnapshot,
    AssessmentSnapshot,
    CorporateAssessment,
    CorporateRiskEvent,
    Evidence,
)
from app.agents.agent5.services.service import CorporateRiskService
from app.agents.agent5.services.weights import DEFAULT_WEIGHTS

HYPO_CLAIM_ENTITY = "HYPOTHETICAL-CLAIM-DEMO"
HYPO_INDEPENDENCE_ENTITY = "HYPOTHETICAL-INDEPENDENCE-DEMO"
HYPO_MATCH_ENTITY = "HYPOTHETICAL-MATCH-DEMO"
HYPO_RESOLUTION_ENTITY = "HYPOTHETICAL-RESOLUTION-DEMO"
HYPO_INACTIVE_ENTITY = "HYPOTHETICAL-INACTIVE-DEMO"

_EMPTY_DIMS = {k: None for k in DEFAULT_WEIGHTS}


def _dims(**kw) -> dict:
    d = dict(_EMPTY_DIMS)
    d.update(kw)
    return d


def _clear(db: Session, entity_id: str) -> None:
    obs_ids = [r.observation_id for r in db.query(ClaimObservation).filter(ClaimObservation.entity_id == entity_id).all()]
    if obs_ids:
        db.query(ClaimObservationEvidence).filter(ClaimObservationEvidence.observation_id.in_(obs_ids)).delete(synchronize_session=False)
    db.query(ClaimObservation).filter(ClaimObservation.entity_id == entity_id).delete(synchronize_session=False)
    db.query(ClaimResolutionRecord).filter(ClaimResolutionRecord.entity_id == entity_id).delete(synchronize_session=False)
    db.query(PersistentClaim).filter(PersistentClaim.entity_id == entity_id).delete(synchronize_session=False)
    ev_ids = [e.event_id for e in db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).all()]
    if ev_ids:
        db.query(Evidence).filter(Evidence.event_id.in_(ev_ids)).delete(synchronize_session=False)
    db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == entity_id).delete(synchronize_session=False)
    db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.entity_id == entity_id).delete(synchronize_session=False)
    db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == entity_id).delete(synchronize_session=False)
    db.query(CorporateAssessment).filter(CorporateAssessment.entity_id == entity_id).delete(synchronize_session=False)
    db.commit()


def _ev_row(eid: str, event_id: str, status: str, notes: str, url: str, published: str, verified_at: str | None = None,
            contradiction_group_id: str | None = None, reliability: float = 0.8) -> dict:
    return {
        "evidence_id": eid, "event_id": event_id, "source_url": url, "verification_status": status,
        "source_reliability": reliability, "published_at": published, "verified_at": verified_at,
        "contradiction_group_id": contradiction_group_id, "verification_notes": notes,
    }


def _summarize(rows_main: list[AssessmentSnapshot], rows_ind: list[AssessmentSnapshot]) -> dict:
    def snap(r: AssessmentSnapshot, i: int, label: str) -> dict:
        return {"index": i, "label": label, "snapshot_id": r.snapshot_id, "risk_score": r.risk_score,
                "created_at": r.created_at.isoformat() if r.created_at else None}

    labels_main = ["A1 · pending", "A2 · supported", "A3 · contradiction added", "A4 · contradiction removed", "A5 · conflict resolved"]
    labels_ind = ["C1 · pending, score 62", "C2 · supported, score 62"]
    return {
        "entities": [
            {"entity_id": HYPO_CLAIM_ENTITY, "label": "Hypothetical Claim Demo Co (scenario)", "data_nature": "HYPOTHETICAL",
             "snapshots": [snap(r, i + 1, labels_main[i] if i < len(labels_main) else f"A{i + 1}") for i, r in enumerate(rows_main)],
             "scenarios": [
                 {"key": "pending_to_supported", "title": "Demo A — PENDING → SUPPORTED (A1 → A2)",
                  "previous_assessment_id": rows_main[0].snapshot_id, "current_assessment_id": rows_main[1].snapshot_id},
                 {"key": "contradiction_added", "title": "Demo B1 — contradiction added (A2 → A3)",
                  "previous_assessment_id": rows_main[1].snapshot_id, "current_assessment_id": rows_main[2].snapshot_id},
                 {"key": "contradiction_removed_not_resolved", "title": "Demo B2 — CONTRADICTION_REMOVED, not CONFLICT_RESOLVED (A3 → A4)",
                  "previous_assessment_id": rows_main[2].snapshot_id, "current_assessment_id": rows_main[3].snapshot_id},
                 {"key": "conflict_resolved_inactive_not_observed", "title": "Demo B3/D — CONFLICT_RESOLVED, INACTIVE, NOT_OBSERVED + INSUFFICIENT_COVERAGE (A4 → A5)",
                  "previous_assessment_id": rows_main[3].snapshot_id, "current_assessment_id": rows_main[4].snapshot_id},
             ]},
            {"entity_id": HYPO_INDEPENDENCE_ENTITY, "label": "Hypothetical Independence Demo Co (scenario)", "data_nature": "HYPOTHETICAL",
             "snapshots": [snap(r, i + 1, labels_ind[i] if i < len(labels_ind) else f"C{i + 1}") for i, r in enumerate(rows_ind)],
             "scenarios": [
                 {"key": "risk_score_unchanged_claims_changed", "title": "Demo C — risk score unchanged (62 → 62), claim PENDING → SUPPORTED, evidence changed (C1 → C2)",
                  "previous_assessment_id": rows_ind[0].snapshot_id, "current_assessment_id": rows_ind[1].snapshot_id},
             ]},
        ],
        "note": (
            "HYPOTHETICAL demo scenarios — synthetic inputs clearly labelled and stored under entity ids prefixed "
            "HYPOTHETICAL-, separate from every real entity. Dimension scores are explicit illustrative inputs "
            "(the event-severity mapping remains PENDING_APPROVAL); nothing here is real company history."
        ),
    }


def seed_hypothetical_claim_scenarios(db: Session) -> dict:
    rows_main = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_CLAIM_ENTITY).order_by(AssessmentSnapshot.id).all()
    rows_ind = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_INDEPENDENCE_ENTITY).order_by(AssessmentSnapshot.id).all()
    if len(rows_main) == 5 and len(rows_ind) == 2:
        return _summarize(rows_main, rows_ind)
    _clear(db, HYPO_CLAIM_ENTITY)
    _clear(db, HYPO_INDEPENDENCE_ENTITY)
    svc = CorporateRiskService(db)

    # ---------------- HYPOTHETICAL-CLAIM-DEMO ----------------
    E = HYPO_CLAIM_ENTITY
    svc.ingest_events([{
        "event_id": "hyp2-evt-legal-1", "entity_id": E, "event_type": "lawsuit", "event_time": "2026-11-01T09:00:00Z",
        "description": "[HYPOTHETICAL] Class action lawsuit filed against Hyp Claim Demo Co.", "evidence_ids": ["hyp2-evid-legal-1"],
    }])
    svc.ingest_evidence([_ev_row(
        "hyp2-evid-legal-1", "hyp2-evt-legal-1", "pending",
        "HYPOTHETICAL scenario; source=HypoWire A; independent_sources=HypoWire A; reprint=False",
        "https://hypothetical.example/hyp2-legal-1", "2026-11-01T10:00:00Z", reliability=0.6,
    )])
    svc.assess(E, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=5.0))

    # A2: evidence verified + new evidence/events
    row = db.query(Evidence).filter(Evidence.evidence_id == "hyp2-evid-legal-1").first()
    row.verification_status = "verified"
    row.verified_at = datetime(2026, 11, 10, tzinfo=timezone.utc)
    row.verification_notes = "HYPOTHETICAL scenario; source=HypoWire A; independent_sources=HypoWire A,HypoWire B; reprint=False; re-verified 2026-11-10"
    db.commit()
    svc.ingest_events([
        {"event_id": "hyp2-evt-cyber-1", "entity_id": E, "event_type": "data_breach", "event_time": "2026-11-05T09:00:00Z",
         "description": "[HYPOTHETICAL] Data breach reported at Hyp Claim Demo Co.", "evidence_ids": ["hyp2-evid-cyber-1"]},
        {"event_id": "hyp2-evt-ops-1", "entity_id": E, "event_type": "operational_disruption", "event_time": "2026-11-06T09:00:00Z",
         "description": "[HYPOTHETICAL] Service outage reported at Hyp Claim Demo Co.", "evidence_ids": ["hyp2-evid-ops-1"]},
        {"event_id": "hyp2-evt-rep-1", "entity_id": E, "event_type": "negative_media", "event_time": "2026-11-07T09:00:00Z",
         "description": "[HYPOTHETICAL] Negative media coverage of Hyp Claim Demo Co.", "evidence_ids": ["hyp2-evid-rep-1"]},
    ])
    svc.ingest_evidence([
        _ev_row("hyp2-evid-legal-3", "hyp2-evt-legal-1", "verified",
                "HYPOTHETICAL scenario; source=HypoWire C; independent_sources=HypoWire C,HypoWire D; reprint=False",
                "https://hypothetical.example/hyp2-legal-3", "2026-11-10T10:00:00Z", verified_at="2026-11-11T10:00:00Z", reliability=0.85),
        _ev_row("hyp2-evid-cyber-1", "hyp2-evt-cyber-1", "verified",
                "HYPOTHETICAL scenario; source=HypoWire E; independent_sources=HypoWire E,HypoWire F; reprint=False",
                "https://hypothetical.example/hyp2-cyber-1", "2026-11-05T10:00:00Z", verified_at="2026-11-06T10:00:00Z"),
        _ev_row("hyp2-evid-ops-1", "hyp2-evt-ops-1", "verified",
                "HYPOTHETICAL scenario; source=HypoWire G; independent_sources=HypoWire G,HypoWire H; reprint=False",
                "https://hypothetical.example/hyp2-ops-1", "2026-11-06T10:00:00Z", verified_at="2026-11-07T10:00:00Z"),
        _ev_row("hyp2-evid-rep-1", "hyp2-evt-rep-1", "verified",
                "HYPOTHETICAL scenario; source=HypoWire I; independent_sources=HypoWire I,HypoWire J; reprint=False",
                "https://hypothetical.example/hyp2-rep-1", "2026-11-07T10:00:00Z", verified_at="2026-11-08T10:00:00Z"),
    ])
    svc.assess(E, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=60.0, cyber_network_risk=30.0, operational_risk=30.0, reputation_risk=30.0))

    # A3: contradicting evidence added
    svc.ingest_evidence([_ev_row(
        "hyp2-evid-legal-2", "hyp2-evt-legal-1", "contradicted",
        "HYPOTHETICAL scenario; source=HypoWire K; independent_sources=HypoWire K; reprint=False; contradicting report",
        "https://hypothetical.example/hyp2-legal-2", "2026-11-18T10:00:00Z", contradiction_group_id="hyp2-contra-1", reliability=0.6,
    )])
    svc.assess(E, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=60.0, cyber_network_risk=30.0, operational_risk=30.0, reputation_risk=30.0))

    # A4: contradicting evidence no longer observed; operational + reputation claims no longer observed
    db.query(Evidence).filter(Evidence.evidence_id == "hyp2-evid-legal-2").delete(synchronize_session=False)
    db.query(Evidence).filter(Evidence.event_id.in_(["hyp2-evt-ops-1", "hyp2-evt-rep-1"])).delete(synchronize_session=False)
    db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id.in_(["hyp2-evt-ops-1", "hyp2-evt-rep-1"])).delete(synchronize_session=False)
    db.commit()
    svc.assess(E, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=60.0, cyber_network_risk=30.0, operational_risk=15.0, reputation_risk=None))

    # A5: same evidence re-observed as verified (explicit re-verification) -> CONFLICT_RESOLVED
    svc.ingest_evidence([_ev_row(
        "hyp2-evid-legal-2", "hyp2-evt-legal-1", "verified",
        "HYPOTHETICAL scenario; source=HypoWire K; independent_sources=HypoWire K,HypoWire L; reprint=False; re-verified 2026-12-01",
        "https://hypothetical.example/hyp2-legal-2", "2026-11-18T10:00:00Z", verified_at="2026-12-01T10:00:00Z", reliability=0.7,
    )])
    svc.assess(E, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=90.0, cyber_network_risk=30.0, operational_risk=15.0, reputation_risk=None))

    # ---------------- HYPOTHETICAL-INDEPENDENCE-DEMO ----------------
    I = HYPO_INDEPENDENCE_ENTITY
    svc.ingest_events([{
        "event_id": "hyp3-evt-legal-1", "entity_id": I, "event_type": "lawsuit", "event_time": "2026-11-02T09:00:00Z",
        "description": "[HYPOTHETICAL] Securities lawsuit reported against Hyp Independence Demo Co.", "evidence_ids": ["hyp3-evid-legal-1"],
    }])
    svc.ingest_evidence([_ev_row(
        "hyp3-evid-legal-1", "hyp3-evt-legal-1", "pending",
        "HYPOTHETICAL scenario; source=HypoWire M; independent_sources=HypoWire M; reprint=False",
        "https://hypothetical.example/hyp3-legal-1", "2026-11-02T10:00:00Z", reliability=0.6,
    )])
    svc.assess(I, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=62.0))

    row = db.query(Evidence).filter(Evidence.evidence_id == "hyp3-evid-legal-1").first()
    row.verification_status = "verified"
    row.verified_at = datetime(2026, 11, 20, tzinfo=timezone.utc)
    row.verification_notes = "HYPOTHETICAL scenario; source=HypoWire M; independent_sources=HypoWire M,HypoWire N; reprint=False; re-verified 2026-11-20"
    db.commit()
    svc.ingest_evidence([_ev_row(
        "hyp3-evid-legal-2", "hyp3-evt-legal-1", "verified",
        "HYPOTHETICAL scenario; source=HypoWire O; independent_sources=HypoWire O,HypoWire P; reprint=False",
        "https://hypothetical.example/hyp3-legal-2", "2026-11-20T10:00:00Z", verified_at="2026-11-21T10:00:00Z",
    )])
    # identical dimension score -> identical risk score (62), while claim/evidence changed
    svc.assess(I, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=62.0))

    rows_main = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_CLAIM_ENTITY).order_by(AssessmentSnapshot.id).all()
    rows_ind = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_INDEPENDENCE_ENTITY).order_by(AssessmentSnapshot.id).all()
    return _summarize(rows_main, rows_ind)


# ---------------- Phase 13D — HYPOTHETICAL operations demos (match review + resolution) ----------------
def _ops_summary(rows_match: list[AssessmentSnapshot], rows_res: list[AssessmentSnapshot], rows_inact: list[AssessmentSnapshot] | None = None) -> dict:
    return {
        "entities": [
            {"entity_id": HYPO_MATCH_ENTITY, "label": "Hypothetical Match Demo Co (scenario)", "data_nature": "HYPOTHETICAL",
             "snapshots": [{"index": i + 1, "snapshot_id": r.snapshot_id, "risk_score": r.risk_score} for i, r in enumerate(rows_match)],
             "purpose": "Match Review demo: S2 adds an event with an IDENTICAL proposition but a NEW event id -> POSSIBLE_MATCH; S3 adds a third identical event -> UNCERTAIN with two candidate persistent claims."},
            {"entity_id": HYPO_RESOLUTION_ENTITY, "label": "Hypothetical Resolution Demo Co (scenario)", "data_nature": "HYPOTHETICAL",
             "snapshots": [{"index": i + 1, "snapshot_id": r.snapshot_id, "risk_score": r.risk_score} for i, r in enumerate(rows_res)],
             "purpose": "Resolution demo: record a resolution for the persistent claim, then create the next assessment -> automatic sync makes the resolution EFFECTIVE (lifecycle RESOLVED)."},
            {"entity_id": HYPO_INACTIVE_ENTITY, "label": "Hypothetical Inactive Demo Co (scenario)", "data_nature": "HYPOTHETICAL",
             "snapshots": [{"index": i + 1, "snapshot_id": r.snapshot_id, "risk_score": r.risk_score} for i, r in enumerate(rows_inact or [])],
             "purpose": "Inactive demo: one event is observed at S1; it is no longer reported at S2 and S3 while the dimension stays covered -> INACTIVE after 2 consecutive covered non-observations (SYSTEM_ANALYSIS_RULE, NOT RESOLVED)."},
        ],
        "note": "HYPOTHETICAL demo scenarios — synthetic inputs clearly labelled and stored under entity ids prefixed HYPOTHETICAL-, separate from every real entity. Nothing here is real company history.",
    }


def seed_hypothetical_operations_demo(db: Session) -> dict:
    """Seed the Phase 13D match-review and resolution demo entities (idempotent per entity)."""
    rows_match = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_MATCH_ENTITY).order_by(AssessmentSnapshot.id).all()
    rows_res = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_RESOLUTION_ENTITY).order_by(AssessmentSnapshot.id).all()
    rows_inact = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_INACTIVE_ENTITY).order_by(AssessmentSnapshot.id).all()
    if len(rows_match) == 3 and len(rows_res) >= 1 and len(rows_inact) == 3:
        return _ops_summary(rows_match, rows_res, rows_inact)
    svc = CorporateRiskService(db)

    if len(rows_match) != 3:
        _clear(db, HYPO_MATCH_ENTITY)
        M = HYPO_MATCH_ENTITY
        desc = "[HYPOTHETICAL] Securities class action filed against Hyp Match Demo Co."
        svc.ingest_events([{
            "event_id": "hyp5-evt-legal-1", "entity_id": M, "event_type": "lawsuit", "event_time": "2026-12-01T09:00:00Z",
            "description": desc, "evidence_ids": ["hyp5-evid-legal-1"],
        }])
        svc.ingest_evidence([_ev_row(
            "hyp5-evid-legal-1", "hyp5-evt-legal-1", "partially_supported",
            "HYPOTHETICAL scenario; source=HypoWire R; independent_sources=HypoWire R; reprint=False",
            "https://hypothetical.example/hyp5-legal-1", "2026-12-01T10:00:00Z",
        )])
        svc.assess(M, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=15.0))

        # S2: identical proposition, NEW event id -> POSSIBLE_MATCH candidate (not merged)
        svc.ingest_events([{
            "event_id": "hyp5-evt-legal-2", "entity_id": M, "event_type": "lawsuit", "event_time": "2026-12-03T09:00:00Z",
            "description": desc, "evidence_ids": ["hyp5-evid-legal-2"],
        }])
        svc.ingest_evidence([_ev_row(
            "hyp5-evid-legal-2", "hyp5-evt-legal-2", "partially_supported",
            "HYPOTHETICAL scenario; source=HypoWire S; independent_sources=HypoWire S; reprint=False",
            "https://hypothetical.example/hyp5-legal-2", "2026-12-03T10:00:00Z",
        )])
        svc.assess(M, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=30.0))

        # S3: third identical event -> two equally plausible candidates -> UNCERTAIN
        svc.ingest_events([{
            "event_id": "hyp5-evt-legal-3", "entity_id": M, "event_type": "lawsuit", "event_time": "2026-12-05T09:00:00Z",
            "description": desc, "evidence_ids": ["hyp5-evid-legal-3"],
        }])
        svc.ingest_evidence([_ev_row(
            "hyp5-evid-legal-3", "hyp5-evt-legal-3", "partially_supported",
            "HYPOTHETICAL scenario; source=HypoWire T; independent_sources=HypoWire T; reprint=False",
            "https://hypothetical.example/hyp5-legal-3", "2026-12-05T10:00:00Z",
        )])
        svc.assess(M, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=45.0))

    if len(rows_res) < 1:
        _clear(db, HYPO_RESOLUTION_ENTITY)
        R = HYPO_RESOLUTION_ENTITY
        svc.ingest_events([{
            "event_id": "hyp6-evt-legal-1", "entity_id": R, "event_type": "regulatory_investigation", "event_time": "2026-12-02T09:00:00Z",
            "description": "[HYPOTHETICAL] Regulatory inquiry opened into Hyp Resolution Demo Co.", "evidence_ids": ["hyp6-evid-legal-1"],
        }])
        svc.ingest_evidence([_ev_row(
            "hyp6-evid-legal-1", "hyp6-evt-legal-1", "verified",
            "HYPOTHETICAL scenario; source=HypoWire U; independent_sources=HypoWire U,HypoWire V; reprint=False",
            "https://hypothetical.example/hyp6-legal-1", "2026-12-02T10:00:00Z", verified_at="2026-12-02T12:00:00Z",
        )])
        svc.assess(R, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=30.0))

    if len(rows_inact) != 3:
        _clear(db, HYPO_INACTIVE_ENTITY)
        I = HYPO_INACTIVE_ENTITY
        svc.ingest_events([{
            "event_id": "hyp7-evt-legal-1", "entity_id": I, "event_type": "lawsuit", "event_time": "2026-12-02T09:00:00Z",
            "description": "[HYPOTHETICAL] Contract dispute claim filed against Hyp Inactive Demo Co.", "evidence_ids": ["hyp7-evid-legal-1"],
        }])
        svc.ingest_evidence([_ev_row(
            "hyp7-evid-legal-1", "hyp7-evt-legal-1", "verified",
            "HYPOTHETICAL scenario; source=HypoWire W; independent_sources=HypoWire W,HypoWire X; reprint=False",
            "https://hypothetical.example/hyp7-legal-1", "2026-12-02T10:00:00Z", verified_at="2026-12-02T12:00:00Z",
        )])
        svc.assess(I, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=30.0))
        # S2 and S3: the event is no longer reported (removed from the recorded scope) while the dimension stays covered
        db.query(Evidence).filter(Evidence.event_id == "hyp7-evt-legal-1").delete(synchronize_session=False)
        db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == "hyp7-evt-legal-1").delete(synchronize_session=False)
        db.commit()
        svc.assess(I, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=15.0))
        svc.assess(I, dict(DEFAULT_WEIGHTS), _dims(legal_regulatory_risk=15.0))

    rows_match = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_MATCH_ENTITY).order_by(AssessmentSnapshot.id).all()
    rows_res = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_RESOLUTION_ENTITY).order_by(AssessmentSnapshot.id).all()
    rows_inact = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_INACTIVE_ENTITY).order_by(AssessmentSnapshot.id).all()
    return _ops_summary(rows_match, rows_res, rows_inact)
