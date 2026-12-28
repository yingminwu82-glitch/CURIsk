"""Agent 6 — Investigation & Case Management (Module 6).

Investigation cases are Agent 6 records linked to an alert, the Agent 5 assessment snapshot, the
Agent 6 impact assessment, the entity and the alert's linked events / evidence / facilities.
Agent 6 never executes credit decisions; outcomes are human-recorded.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agents.agent6.models import A6Alert, A6AlertEvent, A6CreditFacility, A6InvestigationCase
from app.agents.agent5.models.corporate_entities import AssessmentSnapshot, CorporateRiskEvent, Evidence
from app.agents.agent6.services import core
from app.agents.agent6.services.alerts import _log_event, alert_summary_dict

CASE_STATUSES = ["OPEN", "IN_PROGRESS", "PENDING_REVIEW", "ESCALATED", "COMPLETED", "CANCELLED"]
OPEN_CASE_STATUSES = ["OPEN", "IN_PROGRESS", "PENDING_REVIEW", "ESCALATED"]
PATCHABLE_STATUSES = ["OPEN", "IN_PROGRESS", "PENDING_REVIEW", "ESCALATED", "CANCELLED"]
OUTCOMES = ["CONFIRMED_IMPACT", "NO_MATERIAL_IMPACT", "PARTIALLY_CONFIRMED", "ESCALATED", "OTHER"]
SLA_DAYS_BY_PRIORITY = {"P1": 1, "P2": 3, "P3": 7, "P4": 14}
DEFAULT_CHECKLIST = [
    "Confirm the Agent 5 assessment snapshot and the risk events cited by the alert.",
    "Review the evidence verification status and source independence of the cited evidence.",
    "Confirm the recorded banking exposure (facilities, outstanding, collateral, guarantees).",
    "Assess the Agent 6 impact findings and the recommended actions.",
    "Document the investigation notes, collected evidence and final outcome.",
]
EVIDENCE_REF_TYPES = ["EVENT", "EVIDENCE", "SNAPSHOT", "FACILITY", "EXTERNAL"]


def case_dict(db: Session, c: A6InvestigationCase) -> dict:
    now = core.now_utc()
    today = now.date()
    alert = db.query(A6Alert).filter(A6Alert.alert_id == c.alert_id).first()
    is_overdue = bool(c.due_date is not None and c.due_date < today and c.status in OPEN_CASE_STATUSES)
    days_until_due = (c.due_date - today).days if c.due_date is not None else None
    if c.status in ("COMPLETED", "CANCELLED"):
        sla_status = "CLOSED"
    elif is_overdue:
        sla_status = "OVERDUE"
    elif days_until_due is not None and days_until_due <= 2:
        sla_status = "DUE_SOON"
    else:
        sla_status = "ON_TRACK"
    checklist = c.checklist or []
    return {
        "case_id": c.case_id, "alert_id": c.alert_id, "entity_id": c.entity_id, "entity_label": core.entity_label(db, c.entity_id),
        "data_nature": core.data_nature(c.entity_id), "impact_id": c.impact_id, "assessment_snapshot_id": c.assessment_snapshot_id,
        "title": c.title, "status": c.status, "priority": c.priority, "severity": c.severity,
        "assigned_to": c.assigned_to, "assigned_by": c.assigned_by,
        "due_date": core.iso(c.due_date), "sla_days": c.sla_days,
        "is_overdue": is_overdue, "days_until_due": days_until_due, "sla_status": sla_status,
        "checklist": checklist,
        "checklist_progress": {"done": sum(1 for i in checklist if i.get("done")), "total": len(checklist)},
        "notes": c.notes or [], "evidence_collected": c.evidence_collected or [],
        "outcome": c.outcome, "outcome_notes": c.outcome_notes,
        "escalation_level": c.escalation_level or 0, "escalation_reason": c.escalation_reason, "escalated_at": core.iso(c.escalated_at),
        "created_by": c.created_by, "created_at": core.iso(c.created_at), "updated_at": core.iso(c.updated_at),
        "completed_at": core.iso(c.completed_at), "completed_by": c.completed_by,
        "age_hours": round((now - _aware(c.created_at)).total_seconds() / 3600.0, 2) if c.created_at else None,
        "completion_hours": round((_aware(c.completed_at) - _aware(c.created_at)).total_seconds() / 3600.0, 2) if (c.created_at and c.completed_at) else None,
        "alert": alert_summary_dict(alert, core.entity_label(db, alert.entity_id)) if alert else None,
        "traceability": {
            "entity_id": c.entity_id, "alert_id": c.alert_id, "impact_id": c.impact_id, "assessment_snapshot_id": c.assessment_snapshot_id,
            "linked_event_ids": list(alert.linked_event_ids or []) if alert else [],
            "linked_evidence_ids": list(alert.linked_evidence_ids or []) if alert else [],
            "linked_facility_ids": list(alert.linked_facility_ids or []) if alert else [],
        },
        "status_labels": CASE_STATUSES, "outcome_labels": OUTCOMES,
    }


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _note(c: A6InvestigationCase, kind: str, text: str, author: str | None, now: datetime) -> dict:
    return {"note_id": "note-" + uuid.uuid4().hex[:8], "kind": kind, "text": text, "author": author or "unknown", "at": core.iso(now)}


def create_case(db: Session, alert_id: str, payload: dict, actor: str | None = None, *, commit: bool = True) -> dict:
    """Create an investigation case from an alert using the existing Module 6 lifecycle.

    ``commit=False`` is used by the A6-03 cluster-escalation workflow so case creation,
    cluster association, cluster status update and audit record commit atomically in one
    transaction; the default ``commit=True`` preserves the existing single-alert API behavior.
    """
    a = db.query(A6Alert).filter(A6Alert.alert_id == alert_id).first()
    if a is None:
        raise LookupError(f"alert not found: {alert_id}")
    active = (
        db.query(A6InvestigationCase)
        .filter(A6InvestigationCase.alert_id == alert_id, A6InvestigationCase.status.in_(OPEN_CASE_STATUSES))
        .order_by(A6InvestigationCase.id.desc()).first()
    )
    if active is not None:
        raise RuntimeError(f"an active investigation case already exists for this alert: {active.case_id}")
    now = core.now_utc()
    sla_days = payload.get("sla_days")
    if sla_days is not None:
        try:
            sla_days = int(sla_days)
        except (TypeError, ValueError) as exc:
            raise ValueError("sla_days must be an integer") from exc
        if not (1 <= sla_days <= 365):
            raise ValueError("sla_days must be between 1 and 365")
    else:
        sla_days = SLA_DAYS_BY_PRIORITY.get(a.priority, 7)
    if payload.get("due_date"):
        due = core.parse_date(payload.get("due_date"))
    else:
        due = now.date() + timedelta(days=sla_days)
    labels = payload.get("checklist") if isinstance(payload.get("checklist"), list) and payload.get("checklist") else DEFAULT_CHECKLIST
    items = [
        {"item_id": f"chk-{i + 1}", "label": str(lbl).strip()[:300], "done": False, "done_at": None, "done_by": None, "note": None}
        for i, lbl in enumerate([x for x in labels if str(x).strip()])
    ]
    notes: list[dict] = []
    if payload.get("initial_note"):
        notes.append(_note(None, "NOTE", str(payload["initial_note"]), actor or payload.get("assigned_by"), now))
    title = str(payload.get("title") or f"Investigation: {a.title}").strip()[:300]
    c = A6InvestigationCase(
        case_id="a6case-" + uuid.uuid4().hex[:10], alert_id=a.alert_id, entity_id=a.entity_id, impact_id=a.impact_id,
        assessment_snapshot_id=a.assessment_snapshot_id, title=title, status="OPEN", priority=a.priority, severity=a.severity,
        assigned_to=payload.get("assigned_to"), assigned_by=payload.get("assigned_by") or actor, due_date=due, sla_days=sla_days,
        checklist=items, notes=notes, evidence_collected=[], escalation_level=0,
        created_by=actor or payload.get("assigned_by") or "unknown", created_at=now, updated_at=now,
    )
    db.add(c)
    db.flush()
    if a.status in ("NEW", "ACKNOWLEDGED", "ACTION_REQUIRED"):
        from_status = a.status
        a.status = "INVESTIGATION_IN_PROGRESS"
        a.updated_at = now
        _log_event(db, a, "INVESTIGATION_STARTED", from_status, "INVESTIGATION_IN_PROGRESS", f"Investigation case {c.case_id} created.", actor or "unknown", now)
    else:
        _log_event(db, a, "CASE_CREATED", a.status, a.status, f"Investigation case {c.case_id} created.", actor or "unknown", now)
    if commit:
        db.commit()
        db.refresh(c)
    else:
        db.flush()
    return case_dict(db, c)


def get_case(db: Session, case_id: str) -> dict:
    c = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if c is None:
        raise LookupError(f"investigation case not found: {case_id}")
    return case_dict(db, c)


def list_cases(db: Session, entity_id: str | None = None, status: str | None = None, assigned_to: str | None = None,
               overdue: bool | None = None, alert_id: str | None = None) -> dict:
    q = db.query(A6InvestigationCase)
    if entity_id:
        q = q.filter(A6InvestigationCase.entity_id == entity_id)
    if alert_id:
        q = q.filter(A6InvestigationCase.alert_id == alert_id)
    if status:
        s = status.upper()
        if s not in CASE_STATUSES:
            raise ValueError(f"status must be one of {CASE_STATUSES}")
        q = q.filter(A6InvestigationCase.status == s)
    if assigned_to:
        q = q.filter(A6InvestigationCase.assigned_to == assigned_to)
    rows = q.all()
    items = [case_dict(db, c) for c in rows]
    if overdue is not None:
        items = [x for x in items if x["is_overdue"] is bool(overdue)]
    items.sort(key=lambda x: (x["due_date"] is None, x["due_date"] or "9999-12-31", x["case_id"]))

    def _created(c: A6InvestigationCase):
        return c.id or 0

    # keep deterministic: due date ascending (null last), then newest first
    rows_by_id = {c.case_id: c for c in rows}
    items.sort(key=lambda x: (x["due_date"] is None, x["due_date"] or "9999-12-31", -(rows_by_id[x["case_id"]].id or 0)))
    return {"items": items, "total": len(items), "statuses": CASE_STATUSES,
            "note": "Investigation cases are stored Agent 6 records. is_overdue / sla_status are derived from the recorded due_date and status; nothing is fabricated."}


def update_case(db: Session, case_id: str, payload: dict, actor: str | None = None) -> dict:
    c = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if c is None:
        raise LookupError(f"investigation case not found: {case_id}")
    now = core.now_utc()
    if payload.get("status"):
        s = str(payload["status"]).upper()
        if s == "COMPLETED":
            raise ValueError("use the outcome endpoint to complete a case (an investigation outcome is required)")
        if s not in PATCHABLE_STATUSES:
            raise ValueError(f"status must be one of {PATCHABLE_STATUSES}")
        if c.status in ("COMPLETED", "CANCELLED") and s != c.status:
            raise RuntimeError(f"case {case_id} is {c.status}; a completed or cancelled case cannot be reopened")
        if c.status != s:
            notes = list(c.notes or [])
            notes.append(_note(c, "STATUS", f"Status changed {c.status} → {s}" + (f": {payload.get('note')}" if payload.get("note") else ""), actor, now))
            c.notes = notes
            c.status = s
    if "assigned_to" in payload:
        c.assigned_to = payload.get("assigned_to")
    if payload.get("due_date"):
        c.due_date = core.parse_date(payload.get("due_date"))
    if payload.get("title"):
        c.title = str(payload["title"]).strip()[:300]
    c.updated_at = now
    db.commit()
    db.refresh(c)
    return case_dict(db, c)


def update_checklist_item(db: Session, case_id: str, item_id: str, payload: dict, actor: str | None = None) -> dict:
    c = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if c is None:
        raise LookupError(f"investigation case not found: {case_id}")
    items = [dict(x) for x in (c.checklist or [])]
    found = None
    for it in items:
        if it.get("item_id") == item_id:
            found = it
            break
    if found is None:
        raise LookupError(f"checklist item not found: {item_id}")
    if "done" in payload and payload["done"] is not None:
        done = bool(payload["done"])
        found["done"] = done
        if done:
            found["done_at"] = core.iso(core.now_utc())
            found["done_by"] = actor or "unknown"
        else:
            found["done_at"] = None
            found["done_by"] = None
    if "note" in payload:
        found["note"] = payload.get("note")
    c.checklist = items
    c.updated_at = core.now_utc()
    db.commit()
    db.refresh(c)
    return case_dict(db, c)


def add_note(db: Session, case_id: str, payload: dict, actor: str | None = None) -> dict:
    c = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if c is None:
        raise LookupError(f"investigation case not found: {case_id}")
    text = str(payload.get("text") or "").strip()
    if not text:
        raise ValueError("note text is required")
    now = core.now_utc()
    notes = list(c.notes or [])
    notes.append(_note(c, "NOTE", text[:4000], payload.get("author") or actor, now))
    c.notes = notes
    c.updated_at = now
    db.commit()
    db.refresh(c)
    return case_dict(db, c)


def add_evidence(db: Session, case_id: str, payload: dict, actor: str | None = None) -> dict:
    c = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if c is None:
        raise LookupError(f"investigation case not found: {case_id}")
    ref_type = str(payload.get("ref_type") or "").upper()
    if ref_type not in EVIDENCE_REF_TYPES:
        raise ValueError(f"ref_type must be one of {EVIDENCE_REF_TYPES}")
    ref_id = str(payload.get("ref_id") or "").strip()
    if not ref_id:
        raise ValueError("ref_id is required")
    note = payload.get("note")
    # Validate that the referenced record exists and belongs to the same entity (read-only checks of existing records).
    if ref_type == "EVENT":
        row = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == ref_id, CorporateRiskEvent.entity_id == c.entity_id).first()
        if row is None:
            raise ValueError(f"event {ref_id} not found for entity {c.entity_id}")
    elif ref_type == "EVIDENCE":
        ev = db.query(Evidence).filter(Evidence.evidence_id == ref_id).first()
        if ev is None:
            raise ValueError(f"evidence {ref_id} not found")
        evt = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id == ev.event_id).first()
        if evt is None or evt.entity_id != c.entity_id:
            raise ValueError(f"evidence {ref_id} does not belong to entity {c.entity_id}")
    elif ref_type == "SNAPSHOT":
        snap = db.query(AssessmentSnapshot).filter(AssessmentSnapshot.snapshot_id == ref_id, AssessmentSnapshot.entity_id == c.entity_id).first()
        if snap is None:
            raise ValueError(f"assessment snapshot {ref_id} not found for entity {c.entity_id}")
    elif ref_type == "FACILITY":
        fac = db.query(A6CreditFacility).filter(A6CreditFacility.facility_id == ref_id, A6CreditFacility.entity_id == c.entity_id).first()
        if fac is None:
            raise ValueError(f"facility {ref_id} not found for entity {c.entity_id}")
    elif ref_type == "EXTERNAL":
        if not (note or "").strip():
            raise ValueError("an EXTERNAL evidence reference requires a note describing the external source")
    collected = list(c.evidence_collected or [])
    if any(x.get("ref_type") == ref_type and x.get("ref_id") == ref_id for x in collected):
        raise RuntimeError(f"evidence reference already collected: {ref_type} {ref_id}")
    now = core.now_utc()
    collected.append({
        "collection_id": "col-" + uuid.uuid4().hex[:8], "ref_type": ref_type, "ref_id": ref_id, "note": note,
        "added_by": payload.get("added_by") or actor or "unknown", "added_at": core.iso(now),
        "tier": "EXTERNAL_REFERENCE" if ref_type == "EXTERNAL" else "OBSERVED",
    })
    c.evidence_collected = collected
    c.updated_at = now
    db.commit()
    db.refresh(c)
    return case_dict(db, c)


def escalate_case(db: Session, case_id: str, payload: dict, actor: str | None = None) -> dict:
    c = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if c is None:
        raise LookupError(f"investigation case not found: {case_id}")
    if c.status in ("COMPLETED", "CANCELLED"):
        raise RuntimeError(f"case {case_id} is {c.status} and cannot be escalated")
    reason = str(payload.get("reason") or "").strip()
    if not reason:
        raise ValueError("escalation reason is required")
    now = core.now_utc()
    c.escalation_level = (c.escalation_level or 0) + 1
    c.escalation_reason = reason
    c.escalated_at = now
    c.status = "ESCALATED"
    notes = list(c.notes or [])
    notes.append(_note(c, "ESCALATION", f"Escalated (level {c.escalation_level}): {reason}", payload.get("actor") or actor, now))
    c.notes = notes
    c.updated_at = now
    a = db.query(A6Alert).filter(A6Alert.alert_id == c.alert_id).first()
    if a is not None:
        _log_event(db, a, "CASE_ESCALATED", a.status, a.status, f"Investigation case {c.case_id} escalated (level {c.escalation_level}): {reason}", payload.get("actor") or actor or "unknown", now)
    db.commit()
    db.refresh(c)
    return case_dict(db, c)


def record_outcome(db: Session, case_id: str, payload: dict, actor: str | None = None) -> dict:
    c = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if c is None:
        raise LookupError(f"investigation case not found: {case_id}")
    if c.status == "CANCELLED":
        raise RuntimeError(f"case {case_id} is CANCELLED; an outcome cannot be recorded")
    outcome = str(payload.get("outcome") or "").upper()
    if outcome not in OUTCOMES:
        raise ValueError(f"outcome must be one of {OUTCOMES}")
    now = core.now_utc()
    notes = list(c.notes or [])
    c.outcome = outcome
    c.outcome_notes = payload.get("outcome_notes")
    c.completed_by = payload.get("completed_by") or actor or "unknown"
    c.updated_at = now
    if outcome == "ESCALATED":
        c.status = "ESCALATED"
        c.completed_at = None
        c.escalation_level = max(1, c.escalation_level or 0)
        c.escalated_at = c.escalated_at or now
        c.escalation_reason = c.escalation_reason or (payload.get("outcome_notes") or "Outcome: escalated")
    else:
        c.status = "COMPLETED"
        c.completed_at = now
    notes.append(_note(c, "OUTCOME", f"Outcome recorded: {outcome}" + (f" — {payload.get('outcome_notes')}" if payload.get("outcome_notes") else ""), c.completed_by, now))
    c.notes = notes
    a = db.query(A6Alert).filter(A6Alert.alert_id == c.alert_id).first()
    if a is not None:
        _log_event(db, a, "CASE_OUTCOME_RECORDED", a.status, a.status, f"Investigation case {c.case_id} outcome: {outcome}." + (f" {payload.get('outcome_notes')}" if payload.get("outcome_notes") else ""), c.completed_by, now)
    db.commit()
    db.refresh(c)
    return case_dict(db, c)
