"""Phase 13A — HYPOTHETICAL demo scenario for Risk Change Intelligence.

This seeds a clearly-labelled HYPOTHETICAL entity (``HYPOTHETICAL-DEMO-CO``), separate
from all real entities, so the change-analysis features can be demonstrated when the
real data does not contain a score increase/decrease yet. Every event / evidence id is
prefixed ``hyp-``, every description starts with ``[HYPOTHETICAL]`` and every
dimension score uses the documented PROVISIONAL Phase 11 verification-state points
(verified 30 / partially_supported 15 / pending 5 / contradicted 0). Nothing here is
real company data and it is never mixed into a REAL entity's history.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import (
    AssessmentContextSnapshot,
    AssessmentSnapshot,
    CorporateAssessment,
    CorporateRiskEvent,
    Evidence,
)
from app.agents.agent5.services.service import CorporateRiskService
from app.agents.agent5.services.weights import DEFAULT_WEIGHTS

HYPO_ENTITY_ID = "HYPOTHETICAL-DEMO-CO"
HYPO_LABEL = "Hypothetical Demo Co (scenario)"
HYPO_SNAPSHOT_LABELS = {
    1: "S1 · baseline",
    2: "S2 · risk increased",
    3: "S3 · risk decreased (evidence changed)",
    4: "S4 · weight change only",
}
T0 = "2026-10-01T09:00:00Z"

_WEIGHTS_S4 = {
    "financial_risk": 0.10,
    "legal_regulatory_risk": 0.40,
    "reputation_risk": 0.05,
    "operational_risk": 0.15,
    "transaction_risk": 0.10,
    "cyber_network_risk": 0.20,
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clear(db: Session) -> None:
    """Remove any previous HYPOTHETICAL scenario rows (only this labelled entity)."""
    ev_ids = [r.evidence_id for r in db.query(Evidence).filter(Evidence.event_id.like("hyp-evt-%")).all()]
    if ev_ids:
        db.query(Evidence).filter(Evidence.evidence_id.in_(ev_ids)).delete(synchronize_session=False)
    db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == HYPO_ENTITY_ID).delete(synchronize_session=False)
    db.query(AssessmentContextSnapshot).filter(AssessmentContextSnapshot.entity_id == HYPO_ENTITY_ID).delete(synchronize_session=False)
    db.query(AssessmentSnapshot).filter(AssessmentSnapshot.entity_id == HYPO_ENTITY_ID).delete(synchronize_session=False)
    db.query(CorporateAssessment).filter(CorporateAssessment.entity_id == HYPO_ENTITY_ID).delete(synchronize_session=False)
    db.commit()


def seed_hypothetical_change_scenario(db: Session) -> dict:
    """(Re)create the 4-snapshot HYPOTHETICAL scenario. Idempotent while intact."""
    existing = (
        db.query(AssessmentSnapshot)
        .filter(AssessmentSnapshot.entity_id == HYPO_ENTITY_ID)
        .order_by(AssessmentSnapshot.id)
        .all()
    )
    if len(existing) == 4 and db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == HYPO_ENTITY_ID).count() >= 5:
        return _summary(existing)
    _clear(db)

    svc = CorporateRiskService(db)

    # --- S1: baseline -----------------------------------------------------------
    svc.ingest_events([
        {"event_id": "hyp-evt-legal-1", "entity_id": HYPO_ENTITY_ID, "event_type": "regulatory_investigation",
         "dimension_id": "legal_regulatory_risk", "event_time": T0,
         "description": "[HYPOTHETICAL] Regulator opens an investigation into Hypo Demo Co.",
         "evidence_ids": ["hyp-evid-legal-1a", "hyp-evid-legal-1b"]},
        {"event_id": "hyp-evt-ops-1", "entity_id": HYPO_ENTITY_ID, "event_type": "operational_disruption",
         "dimension_id": "operational_risk", "event_time": "2026-10-02T09:00:00Z",
         "description": "[HYPOTHETICAL] Service outage reported at Hypo Demo Co.",
         "evidence_ids": ["hyp-evid-ops-1"]},
        {"event_id": "hyp-evt-cyber-1", "entity_id": HYPO_ENTITY_ID, "event_type": "data_breach",
         "dimension_id": "cyber_network_risk", "event_time": "2026-10-03T09:00:00Z",
         "description": "[HYPOTHETICAL] Data breach reported at Hypo Demo Co.",
         "evidence_ids": ["hyp-evid-cyber-1"]},
    ])
    svc.ingest_evidence([
        {"evidence_id": "hyp-evid-legal-1a", "event_id": "hyp-evt-legal-1", "source_url": "https://hypothetical.example/legal-1a",
         "verification_status": "partially_supported", "source_reliability": 0.8, "published_at": "2026-10-01T10:00:00Z",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire A; independent_sources=HypoWire A"},
        {"evidence_id": "hyp-evid-legal-1b", "event_id": "hyp-evt-legal-1", "source_url": "https://hypothetical.example/legal-1b",
         "verification_status": "pending", "source_reliability": 0.5, "published_at": "2026-10-02T10:00:00Z",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire B; independent_sources=HypoWire B"},
        {"evidence_id": "hyp-evid-ops-1", "event_id": "hyp-evt-ops-1", "source_url": "https://hypothetical.example/ops-1",
         "verification_status": "partially_supported", "source_reliability": 0.7, "published_at": "2026-10-02T10:00:00Z",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire A; independent_sources=HypoWire A"},
        {"evidence_id": "hyp-evid-cyber-1", "event_id": "hyp-evt-cyber-1", "source_url": "https://hypothetical.example/cyber-1",
         "verification_status": "pending", "source_reliability": 0.5, "published_at": "2026-10-03T10:00:00Z",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire C; independent_sources=HypoWire C"},
    ])
    s1 = svc.assess(HYPO_ENTITY_ID, dict(DEFAULT_WEIGHTS), {
        "financial_risk": None, "legal_regulatory_risk": 20.0, "reputation_risk": None,
        "operational_risk": 15.0, "transaction_risk": None, "cyber_network_risk": 5.0,
    })

    # --- S2: risk increased (evidence upgraded + new events/evidence) --------------
    ev = db.query(Evidence).filter(Evidence.evidence_id == "hyp-evid-cyber-1").first()
    ev.verification_status = "verified"
    ev.verified_at = datetime(2026, 10, 9, tzinfo=timezone.utc)
    ev.verification_notes = "HYPOTHETICAL scenario; source=HypoWire C; independent_sources=HypoWire C,HypoWire D; re-verified 2026-10-09"
    db.commit()
    svc.ingest_evidence([
        {"evidence_id": "hyp-evid-legal-1c", "event_id": "hyp-evt-legal-1", "source_url": "https://hypothetical.example/legal-1c",
         "verification_status": "verified", "source_reliability": 0.8, "published_at": "2026-10-10T10:00:00Z", "verified_at": "2026-10-11T10:00:00Z",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire A; independent_sources=HypoWire A,HypoWire B"},
    ])
    svc.ingest_events([
        {"event_id": "hyp-evt-cyber-2", "entity_id": HYPO_ENTITY_ID, "event_type": "ransomware_attack",
         "dimension_id": "cyber_network_risk", "event_time": "2026-10-12T09:00:00Z",
         "description": "[HYPOTHETICAL] Ransomware attack claimed against Hypo Demo Co.",
         "evidence_ids": ["hyp-evid-cyber-2"]},
        {"event_id": "hyp-evt-rep-1", "entity_id": HYPO_ENTITY_ID, "event_type": "negative_media",
         "dimension_id": "reputation_risk", "event_time": "2026-10-14T09:00:00Z",
         "description": "[HYPOTHETICAL] Negative media coverage of Hypo Demo Co.",
         "evidence_ids": ["hyp-evid-rep-1"]},
    ])
    svc.ingest_evidence([
        {"evidence_id": "hyp-evid-cyber-2", "event_id": "hyp-evt-cyber-2", "source_url": "https://hypothetical.example/cyber-2",
         "verification_status": "verified", "source_reliability": 0.85, "published_at": "2026-10-12T10:00:00Z", "verified_at": "2026-10-13T10:00:00Z",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire D; independent_sources=HypoWire D,HypoWire E"},
        {"evidence_id": "hyp-evid-rep-1", "event_id": "hyp-evt-rep-1", "source_url": "https://hypothetical.example/rep-1",
         "verification_status": "verified", "source_reliability": 0.75, "published_at": "2026-10-14T10:00:00Z", "verified_at": "2026-10-15T10:00:00Z",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire E; independent_sources=HypoWire E,HypoWire F"},
    ])
    s2 = svc.assess(HYPO_ENTITY_ID, dict(DEFAULT_WEIGHTS), {
        "financial_risk": None, "legal_regulatory_risk": 50.0, "reputation_risk": 30.0,
        "operational_risk": 15.0, "transaction_risk": None, "cyber_network_risk": 60.0,
    })

    # --- S3: risk decreased (evidence downgraded / contradicted) -------------------
    ev = db.query(Evidence).filter(Evidence.evidence_id == "hyp-evid-cyber-1").first()
    ev.verification_status = "contradicted"
    ev.verified_at = None
    ev.contradiction_group_id = "hyp-contradiction-1"
    ev.verification_notes = "HYPOTHETICAL scenario; source=HypoWire C; contradicting report received 2026-10-19"
    ev = db.query(Evidence).filter(Evidence.evidence_id == "hyp-evid-legal-1c").first()
    ev.verification_status = "partially_supported"
    ev.verified_at = None
    ev.verification_notes = "HYPOTHETICAL scenario; source=HypoWire A; second independent source retracted 2026-10-19"
    ev = db.query(Evidence).filter(Evidence.evidence_id == "hyp-evid-rep-1").first()
    ev.verification_status = "contradicted"
    ev.verified_at = None
    ev.contradiction_group_id = "hyp-contradiction-1"
    ev.verification_notes = "HYPOTHETICAL scenario; source=HypoWire E; company denial received 2026-10-19"
    db.commit()
    svc.ingest_evidence([
        {"evidence_id": "hyp-evid-legal-1d", "event_id": "hyp-evt-legal-1", "source_url": "https://hypothetical.example/legal-1d",
         "verification_status": "contradicted", "source_reliability": 0.6, "published_at": "2026-10-20T10:00:00Z",
         "contradiction_group_id": "hyp-contradiction-2",
         "verification_notes": "HYPOTHETICAL scenario; source=HypoWire G; contradicting report 2026-10-20"},
    ])
    s3 = svc.assess(HYPO_ENTITY_ID, dict(DEFAULT_WEIGHTS), {
        "financial_risk": None, "legal_regulatory_risk": 35.0, "reputation_risk": None,
        "operational_risk": 15.0, "transaction_risk": None, "cyber_network_risk": 30.0,
    })

    # --- S4: weight change only (same data as S3) ---------------------------------
    s4 = svc.assess(HYPO_ENTITY_ID, dict(_WEIGHTS_S4), {
        "financial_risk": None, "legal_regulatory_risk": 35.0, "reputation_risk": None,
        "operational_risk": 15.0, "transaction_risk": None, "cyber_network_risk": 30.0,
    })

    rows = (
        db.query(AssessmentSnapshot)
        .filter(AssessmentSnapshot.entity_id == HYPO_ENTITY_ID)
        .order_by(AssessmentSnapshot.id)
        .all()
    )
    result = _summary(rows)
    result["assessments"] = [s1.risk_score, s2.risk_score, s3.risk_score, s4.risk_score]
    return result


def _summary(rows: list[AssessmentSnapshot]) -> dict:
    scenarios_meta = [
        ("risk_increased", "Risk increased (S1 → S2)"),
        ("risk_decreased_evidence_changed", "Risk decreased with evidence status changes (S2 → S3)"),
        ("weight_change_only", "Weight change only — no data change (S3 → S4)"),
    ]
    snapshots = []
    for i, r in enumerate(rows):
        snapshots.append({
            "snapshot_id": r.snapshot_id,
            "label": HYPO_SNAPSHOT_LABELS.get(i + 1, f"S{i + 1}"),
            "risk_score": r.risk_score,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        })
    scenarios = []
    for i, (key, title) in enumerate(scenarios_meta):
        if i + 1 >= len(rows):
            continue
        a, b = rows[i], rows[i + 1]
        delta = (b.risk_score - a.risk_score) if (a.risk_score is not None and b.risk_score is not None) else None
        scenarios.append({
            "key": key,
            "title": title,
            "previous_snapshot_id": a.snapshot_id,
            "current_snapshot_id": b.snapshot_id,
            "previous_score": a.risk_score,
            "current_score": b.risk_score,
            "absolute_change": round(delta, 2) if delta is not None else None,
        })
    return {
        "entity_id": HYPO_ENTITY_ID,
        "label": HYPO_LABEL,
        "data_nature": "HYPOTHETICAL",
        "snapshots": snapshots,
        "scenarios": scenarios,
        "note": (
            "HYPOTHETICAL demo scenario — synthetic inputs clearly labelled and stored under entity HYPOTHETICAL-DEMO-CO, "
            "separate from all real entities. Dimension scores use the PROVISIONAL Phase 11 verification-state points "
            "(verified 30 / partially_supported 15 / pending 5 / contradicted 0); severity mapping remains PENDING_APPROVAL."
        ),
    }
