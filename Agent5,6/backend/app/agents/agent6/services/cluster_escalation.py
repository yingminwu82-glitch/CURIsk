"""Agent 6 — Module 06 Cluster-to-Case Escalation workflow (A6-03).

A cluster is escalated into an Investigation Case by reusing the existing Module 6 case
creation/lifecycle logic (``cases.create_case(..., commit=False)``) inside a single database
transaction together with the cluster-Case association, cluster status update and audit record.

Safety properties:
- Human confirmation is required (the API only creates a case on an explicit POST; clustering
  itself never creates cases or changes alert status);
- one cluster -> at most one case, enforced by a database UNIQUE constraint on
  ``a6_alert_cluster_escalations.cluster_id`` and on ``case_id``;
- idempotency: providing the same ``idempotency_key`` for a repeated/retried request returns the
  existing successful escalation (``idempotent_replay: true``) without creating rows;
- a different idempotency key (or no key) after success returns a 409 conflict carrying the
  existing case reference;
- case creation, case-alert lifecycle transition, cluster status update, association and COMPLETED
  audit attempt commit atomically; any failure rolls everything back and appends a FAILED audit
  attempt in a separate transaction so retries are safe;
- selected alerts must be members of the cluster; alerts with an existing active case prevent
  duplicate case creation for the same alert (existing Module 6 invariant).
"""
from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents.agent6.models import (
    A6Alert,
    A6AlertCluster,
    A6AlertClusterEscalation,
    A6AlertClusterEscalationAttempt,
    A6AlertClusterMembership,
    A6InvestigationCase,
)
from app.agents.agent6.services import cases as cases_mod
from app.agents.agent6.services import clustering as clustering_mod
from app.agents.agent6.services import core

logger = logging.getLogger(__name__)

IDEMPOTENCY_KEY_RE = re.compile(r"^[A-Za-z0-9._:-]+$")
ESCALATION_STATUS_ESCALATED = "ESCALATED"
ESCALATION_STATUS_FAILED = "FAILED"
ESCALATION_STATUS_NOT_ESCALATED = "NOT_ESCALATED"
ATTEMPT_COMPLETED = "COMPLETED"
ATTEMPT_FAILED = "FAILED"


class ClusterEscalationFailure(RuntimeError):
    """Unexpected storage/runtime failure during escalation; the transaction was rolled back."""


FAILURE_CODE_DATA_CONFLICT = "DATA_CONFLICT"
FAILURE_CODE_RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
FAILURE_CODE_ESCALATION_FAILED = "ESCALATION_FAILED"

# User-visible failure audit messages. Raw exception text (SQL statements, parameters, table/column names,
# internal paths, business values) is never persisted to the audit trail or returned by Module 06 APIs.
SAFE_FAILURE_MESSAGES = {
    FAILURE_CODE_DATA_CONFLICT: "The escalation conflicted with the current data state and was rolled back. Refresh the data and retry safely with the same idempotency reference.",
    FAILURE_CODE_RESOURCE_NOT_FOUND: "A related record no longer exists or is unavailable. Refresh the data and retry.",
    FAILURE_CODE_ESCALATION_FAILED: "Creating the investigation case failed and the escalation was rolled back. Retry safely with the same idempotency reference.",
}


def _failure_code_for_exception(exc: Exception) -> str:
    """Coarse, safe classification. Unknown integrity errors are reported as a generic data conflict rather
    than guessing a specific constraint from SQL text."""
    if isinstance(exc, IntegrityError):
        return FAILURE_CODE_DATA_CONFLICT
    if isinstance(exc, LookupError):
        return FAILURE_CODE_RESOURCE_NOT_FOUND
    return FAILURE_CODE_ESCALATION_FAILED


def _stored_failure_code(attempt: A6AlertClusterEscalationAttempt) -> str | None:
    if attempt.outcome != ATTEMPT_FAILED:
        return None
    details = attempt.details if isinstance(attempt.details, dict) else {}
    code = details.get("failure_code")
    return code if code in SAFE_FAILURE_MESSAGES else FAILURE_CODE_ESCALATION_FAILED


def _attempt_view(attempt: A6AlertClusterEscalationAttempt | None) -> dict | None:
    """Safe user-facing view of an escalation audit attempt for Module 06 APIs.

    New FAILED rows already store only a safe message and failure_code. For legacy FAILED rows written before
    this fix, any stored raw failure_reason is replaced at read time by the generic safe message.
    """
    if attempt is None:
        return None
    view = clustering_mod.latest_attempt_dict(attempt)
    if view is None:
        return None
    code = _stored_failure_code(attempt)
    view["failure_code"] = code
    if code is not None:
        view["failure_reason"] = SAFE_FAILURE_MESSAGES[code]
        # Failed audit details are limited to the safe classification (no raw exception class/params).
        view["details"] = {"failure_code": code}
    return view


def _normalize_idempotency_key(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if len(s) < 8 or len(s) > 120:
        raise ValueError("idempotency_key must be between 8 and 120 characters")
    if not IDEMPOTENCY_KEY_RE.match(s):
        raise ValueError("idempotency_key may contain only letters, digits, '.', '_', ':', '-'")
    return s


def _normalize_selection(cluster_id: str, memberships: list[A6AlertClusterMembership], raw_alert_ids: Any) -> list[str]:
    member_order = [m.alert_id for m in memberships]
    member_set = set(member_order)
    if raw_alert_ids is None:
        return member_order
    if not isinstance(raw_alert_ids, (list, tuple)):
        raise ValueError("alert_ids must be a list of alert ids")
    requested: set[str] = set()
    for item in raw_alert_ids:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("alert_ids must contain non-empty string alert ids")
        requested.add(item.strip())
    if not requested:
        raise ValueError("at least one member alert must be selected for escalation")
    unknown = sorted(requested - member_set)
    if unknown:
        raise ValueError(f"selected alert(s) are not members of cluster {cluster_id}: {', '.join(unknown)}")
    # Deterministic order: cluster membership order (earliest joined member first).
    return [aid for aid in member_order if aid in requested]


def _build_member_snapshot(alerts_by_id: dict[str, A6Alert], memberships: list[A6AlertClusterMembership]) -> list[dict]:
    snapshot: list[dict] = []
    for m in memberships:
        a = alerts_by_id.get(m.alert_id)
        snapshot.append({
            "alert_id": m.alert_id,
            "title": a.title if a else None,
            "severity": a.severity if a else None,
            "priority": a.priority if a else None,
            "status": a.status if a else None,
            "created_at": core.iso(a.created_at) if a else None,
            "joined_at": core.iso(m.joined_at),
            "matched_fields": dict(m.matched_fields or {}),
            "membership_id": m.membership_id,
        })
    return snapshot


def _collect_source_evidence_refs(selected_alerts: list[A6Alert]) -> dict:
    def clean(values: Any) -> list[str]:
        if not isinstance(values, (list, tuple, set)):
            return []
        return sorted({str(v).strip() for v in values if v is not None and str(v).strip()})

    event_ids: set[str] = set()
    evidence_ids: set[str] = set()
    facility_ids: set[str] = set()
    impact_ids: set[str] = set()
    snapshot_ids: set[str] = set()
    rule_ids: set[str] = set()
    for a in selected_alerts:
        event_ids.update(clean(a.linked_event_ids))
        evidence_ids.update(clean(a.linked_evidence_ids))
        facility_ids.update(clean(a.linked_facility_ids))
        if a.impact_id and str(a.impact_id).strip():
            impact_ids.add(str(a.impact_id).strip())
        if a.assessment_snapshot_id and str(a.assessment_snapshot_id).strip():
            snapshot_ids.add(str(a.assessment_snapshot_id).strip())
        rule_ids.update(clustering_mod._alert_rule_ids(a))
    return {
        "alert_ids": sorted({a.alert_id for a in selected_alerts}),
        "event_ids": sorted(event_ids),
        "evidence_ids": sorted(evidence_ids),
        "facility_ids": sorted(facility_ids),
        "impact_ids": sorted(impact_ids),
        "assessment_snapshot_ids": sorted(snapshot_ids),
        "trigger_rule_ids": sorted(rule_ids),
    }


def _record_failed_attempt(db: Session, *, cluster_id: str, entity_id: str | None,
                           idempotency_key: str | None, selected_alert_ids: list[str],
                           reason: str | None, actor: str | None, exc: Exception, failure_code: str) -> None:
    """Append a FAILED escalation audit attempt in a fresh transaction after rollback.

    Only the safe failure code/message and the exception class name are persisted. Server-side diagnostics keep
    the classification and exception types (never raw SQL, bound parameters or exception messages).
    """
    orig = getattr(exc, "orig", None)
    logger.error(
        "cluster escalation failed: cluster_id=%s idempotency_key=%s failure_code=%s exc_type=%s orig_type=%s",
        cluster_id, idempotency_key, failure_code, type(exc).__name__,
        type(orig).__name__ if orig is not None else None,
    )
    safe_message = SAFE_FAILURE_MESSAGES.get(failure_code, SAFE_FAILURE_MESSAGES[FAILURE_CODE_ESCALATION_FAILED])
    try:
        db.add(A6AlertClusterEscalationAttempt(
            attempt_id="a6escat-" + uuid.uuid4().hex[:10],
            cluster_id=cluster_id,
            entity_id=entity_id,
            idempotency_key=idempotency_key,
            case_id=None,
            selected_alert_ids=list(selected_alert_ids or []),
            reason=reason,
            actor=actor,
            outcome=ATTEMPT_FAILED,
            failure_reason=safe_message,
            # Only the safe classification is persisted; exception classes/raw errors stay in server-side logs.
            details={"failure_code": failure_code},
            created_at=core.now_utc(),
        ))
        db.commit()
    except Exception:  # pragma: no cover - defensive; never mask the original failure
        db.rollback()
        logger.exception("failed to record failed cluster escalation attempt for %s", cluster_id)


def _attempt_history(db: Session, cluster_id: str) -> list[A6AlertClusterEscalationAttempt]:
    return (
        db.query(A6AlertClusterEscalationAttempt)
        .filter(A6AlertClusterEscalationAttempt.cluster_id == cluster_id)
        .order_by(A6AlertClusterEscalationAttempt.id.asc()).all()
    )


def _escalation_result(db: Session, cluster: A6AlertCluster, esc: A6AlertClusterEscalation,
                       *, replay: bool, attempt: A6AlertClusterEscalationAttempt | None = None) -> dict:
    case_row = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == esc.case_id).first()
    attempts = _attempt_history(db, cluster.cluster_id)
    latest_completed = None
    for a in reversed(attempts):
        if a.outcome == ATTEMPT_COMPLETED and a.case_id == esc.case_id:
            latest_completed = a
            break
    assoc = clustering_mod.case_association_dict(cluster, esc, case_row, attempt or latest_completed)
    assoc["latest_attempt"] = _attempt_view(attempt or latest_completed)
    case_detail = cases_mod.case_dict(db, case_row) if case_row is not None else None
    return {
        "cluster_id": cluster.cluster_id,
        "cluster_status": cluster.status,
        "entity_id": cluster.entity_id,
        "escalated": True,
        "escalation_status": ESCALATION_STATUS_ESCALATED,
        "idempotent_replay": bool(replay),
        "already_escalated": True,
        "idempotency_key": esc.idempotency_key,
        "escalation": assoc,
        "case": case_detail,
        "case_id": esc.case_id,
        "selected_alert_ids": list(esc.selected_alert_ids or []),
        "selected_alert_count": len(esc.selected_alert_ids or []),
        "cluster_member_snapshot": list(esc.cluster_member_snapshot or []),
        "source_evidence_refs": dict(esc.source_evidence_refs or {}),
        "audit_attempt": _attempt_view(attempt or latest_completed),
        "basis": "Cluster escalation reuses the existing Module 6 Investigation Case lifecycle. The case, cluster status update, cluster-case association and audit attempt commit atomically; repeat requests with the same idempotency key return the existing escalation without writes.",
    }


def escalate_cluster(db: Session, cluster_id: str, payload: dict | None = None, actor: str | None = None) -> dict:
    """Escalate an alert cluster into an Investigation Case (idempotent, transactional)."""
    data = payload or {}
    cluster = db.query(A6AlertCluster).filter(A6AlertCluster.cluster_id == cluster_id).first()
    if cluster is None:
        raise LookupError(f"alert cluster not found: {cluster_id}")

    idem_key = _normalize_idempotency_key(data.get("idempotency_key"))
    existing_esc = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id == cluster_id).first()
    if existing_esc is not None:
        if idem_key is not None and existing_esc.idempotency_key == idem_key:
            return _escalation_result(db, cluster, existing_esc, replay=True)
        raise RuntimeError(f"alert cluster {cluster_id} is already escalated to case {existing_esc.case_id}")
    if cluster.status not in clustering_mod.OPEN_CLUSTER_STATUSES:
        raise RuntimeError(f"alert cluster {cluster_id} is {cluster.status}; only OPEN or ACTIVE clusters can be escalated")

    memberships = (
        db.query(A6AlertClusterMembership)
        .filter(A6AlertClusterMembership.cluster_id == cluster_id)
        .order_by(A6AlertClusterMembership.joined_at.asc(), A6AlertClusterMembership.id.asc()).all()
    )
    if not memberships:
        raise RuntimeError(f"alert cluster {cluster_id} has no member alerts and cannot be escalated")
    selected_ids = _normalize_selection(cluster_id, memberships, data.get("alert_ids"))
    selected_alerts_rows = db.query(A6Alert).filter(A6Alert.alert_id.in_(selected_ids)).all()
    by_id = {a.alert_id: a for a in selected_alerts_rows}
    missing = [aid for aid in selected_ids if aid not in by_id]
    if missing:
        raise ValueError(f"selected alert(s) no longer exist: {', '.join(missing)}")
    selected_alerts = [by_id[aid] for aid in selected_ids]
    if any(a.entity_id != cluster.entity_id for a in selected_alerts):
        raise ValueError("selected alerts must belong to the cluster's enterprise")

    reason = data.get("reason")
    reason = str(reason).strip() if reason is not None else ""
    if not reason:
        raise ValueError("escalation reason is required")
    if len(reason) > 2000:
        raise ValueError("escalation reason must be at most 2000 characters")

    # Preserve the existing Module 6 invariant: one active case per alert.
    active_cases = (
        db.query(A6InvestigationCase)
        .filter(A6InvestigationCase.alert_id.in_(selected_ids),
                A6InvestigationCase.status.in_(cases_mod.OPEN_CASE_STATUSES))
        .order_by(A6InvestigationCase.id.asc()).all()
    )
    if active_cases:
        refs = ", ".join(f"{c.case_id} (alert {c.alert_id})" for c in active_cases)
        raise RuntimeError(f"selected alert(s) already have an active investigation case: {refs}")

    actor_clean = actor
    if actor_clean is None:
        actor_clean = data.get("actor")
    actor_clean = str(actor_clean).strip() if actor_clean is not None and str(actor_clean).strip() else None

    escalation_id = "a6esc-" + uuid.uuid4().hex[:12]
    operation_key = idem_key or f"auto-{escalation_id}"
    primary_alert_id = selected_ids[0]
    all_member_alerts = db.query(A6Alert).filter(
        A6Alert.alert_id.in_([m.alert_id for m in memberships])
    ).all()
    alerts_by_member = {a.alert_id: a for a in all_member_alerts}
    member_snapshot = _build_member_snapshot(alerts_by_member, memberships)
    source_refs = _collect_source_evidence_refs(selected_alerts)

    initial_note = f"Escalated from alert cluster {cluster_id} (rule {cluster.rule_id}). Reason: {reason}"
    if data.get("initial_note") and str(data["initial_note"]).strip():
        initial_note = f"{initial_note}\n{str(data['initial_note']).strip()}"
    case_payload: dict[str, Any] = {
        "title": data.get("title") or f"Investigation: alert cluster {cluster_id}",
        "assigned_to": data.get("assigned_to"),
        "assigned_by": data.get("assigned_by") or actor_clean,
        "sla_days": data.get("sla_days"),
        "due_date": data.get("due_date"),
        "initial_note": initial_note[:4000],
    }
    if data.get("checklist") is not None:
        case_payload["checklist"] = data.get("checklist")

    now = core.now_utc()
    entity_id = cluster.entity_id
    try:
        case_result = cases_mod.create_case(db, primary_alert_id, case_payload, actor_clean, commit=False)
        case_id = case_result["case_id"]
        esc = A6AlertClusterEscalation(
            escalation_id=escalation_id,
            cluster_id=cluster_id,
            case_id=case_id,
            entity_id=entity_id,
            rule_id=cluster.rule_id,
            idempotency_key=operation_key,
            selected_alert_ids=list(selected_ids),
            cluster_member_snapshot=member_snapshot,
            reason=reason,
            actor=actor_clean,
            source_evidence_refs=source_refs,
            created_at=now,
        )
        db.add(esc)
        db.flush()
        attempt = A6AlertClusterEscalationAttempt(
            attempt_id="a6escat-" + uuid.uuid4().hex[:10],
            cluster_id=cluster_id,
            entity_id=entity_id,
            idempotency_key=operation_key,
            case_id=case_id,
            selected_alert_ids=list(selected_ids),
            reason=reason,
            actor=actor_clean,
            outcome=ATTEMPT_COMPLETED,
            failure_reason=None,
            details={
                "escalation_id": escalation_id,
                "primary_alert_id": primary_alert_id,
                "selected_alert_count": len(selected_ids),
                "cluster_member_count": len(memberships),
                "source_evidence_refs": source_refs,
            },
            created_at=now,
        )
        db.add(attempt)
        cluster.status = "ESCALATED"
        cluster.escalated_at = now
        cluster.updated_at = now
        db.commit()
        db.refresh(esc)
        db.refresh(cluster)
        db.refresh(attempt)
        return _escalation_result(db, cluster, esc, replay=False, attempt=attempt)
    except IntegrityError as exc:
        db.rollback()
        # A concurrent request may have completed the escalation first.
        current = db.query(A6AlertCluster).filter(A6AlertCluster.cluster_id == cluster_id).first()
        existing = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id == cluster_id).first()
        if existing is not None and current is not None:
            if idem_key is not None and existing.idempotency_key == idem_key:
                return _escalation_result(db, current, existing, replay=True)
            raise RuntimeError(f"alert cluster {cluster_id} is already escalated to case {existing.case_id}") from exc
        _record_failed_attempt(db, cluster_id=cluster_id, entity_id=entity_id, idempotency_key=operation_key,
                               selected_alert_ids=selected_ids, reason=reason, actor=actor_clean, exc=exc,
                               failure_code=FAILURE_CODE_DATA_CONFLICT)
        raise ClusterEscalationFailure("cluster escalation conflicted with the current data state and was rolled back; refresh and retry safely with the same idempotency key") from exc
    except Exception as exc:
        db.rollback()
        failure_code = _failure_code_for_exception(exc)
        _record_failed_attempt(db, cluster_id=cluster_id, entity_id=entity_id, idempotency_key=operation_key,
                               selected_alert_ids=selected_ids, reason=reason, actor=actor_clean, exc=exc,
                               failure_code=failure_code)
        if isinstance(exc, (LookupError, ValueError, RuntimeError)):
            raise
        raise ClusterEscalationFailure("cluster escalation failed and was rolled back; retry safely with the same idempotency key") from exc


def get_cluster_escalation(db: Session, cluster_id: str) -> dict:
    cluster = db.query(A6AlertCluster).filter(A6AlertCluster.cluster_id == cluster_id).first()
    if cluster is None:
        raise LookupError(f"alert cluster not found: {cluster_id}")
    esc = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id == cluster_id).first()
    attempts = _attempt_history(db, cluster_id)
    latest = attempts[-1] if attempts else None
    case = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == esc.case_id).first() if esc else None
    assoc = clustering_mod.case_association_dict(cluster, esc, case, latest)
    assoc["latest_attempt"] = _attempt_view(latest)
    if esc is not None:
        status = ESCALATION_STATUS_ESCALATED
        last_failure = None
    elif latest is not None and latest.outcome == ATTEMPT_FAILED:
        status = ESCALATION_STATUS_FAILED
        last_failure = _attempt_view(latest)
    else:
        status = ESCALATION_STATUS_NOT_ESCALATED
        last_failure = None
    return {
        "cluster_id": cluster_id,
        "entity_id": cluster.entity_id,
        "cluster_status": cluster.status,
        "escalation_status": status,
        "escalated": esc is not None,
        "escalation": assoc,
        "case": cases_mod.case_dict(db, case) if case is not None else None,
        "latest_attempt": _attempt_view(latest) if latest else None,
        "last_failure": last_failure,
        "attempt_count": len(attempts),
        "basis": "Escalation status is derived from the persisted cluster-case association and append-only escalation attempt audit trail; no status is fabricated.",
    }


def get_cluster_escalation_history(db: Session, cluster_id: str) -> dict:
    cluster = db.query(A6AlertCluster).filter(A6AlertCluster.cluster_id == cluster_id).first()
    if cluster is None:
        raise LookupError(f"alert cluster not found: {cluster_id}")
    esc = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id == cluster_id).first()
    attempts = _attempt_history(db, cluster_id)
    esc_assoc = None
    if esc:
        esc_assoc = clustering_mod.case_association_dict(
            cluster, esc,
            db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == esc.case_id).first(),
        )
        esc_assoc["latest_attempt"] = _attempt_view(attempts[-1] if attempts else None)
    return {
        "cluster_id": cluster_id,
        "entity_id": cluster.entity_id,
        "escalation": esc_assoc,
        "items": [_attempt_view(a) for a in attempts],
        "total": len(attempts),
        "basis": "Append-only escalation audit trail: every successful or failed escalation operation is recorded with cluster, case (if any), selected alerts, reason, actor (when provided), timestamp, idempotency reference and outcome.",
    }


def get_cluster_case(db: Session, cluster_id: str) -> dict:
    cluster = db.query(A6AlertCluster).filter(A6AlertCluster.cluster_id == cluster_id).first()
    if cluster is None:
        raise LookupError(f"alert cluster not found: {cluster_id}")
    esc = db.query(A6AlertClusterEscalation).filter(A6AlertClusterEscalation.cluster_id == cluster_id).first()
    if esc is None:
        raise LookupError(f"alert cluster {cluster_id} has not been escalated to an investigation case")
    case = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == esc.case_id).first()
    if case is None:
        raise LookupError(f"investigation case not found for cluster {cluster_id}: {esc.case_id}")
    attempts = _attempt_history(db, cluster_id)
    latest = attempts[-1] if attempts else None
    assoc = clustering_mod.case_association_dict(cluster, esc, case, latest)
    assoc["latest_attempt"] = _attempt_view(latest)
    return {
        "cluster_id": cluster_id,
        "entity_id": cluster.entity_id,
        "case": cases_mod.case_dict(db, case),
        "association": assoc,
    }


def get_case_clusters(db: Session, case_id: str) -> dict:
    case = db.query(A6InvestigationCase).filter(A6InvestigationCase.case_id == case_id).first()
    if case is None:
        raise LookupError(f"investigation case not found: {case_id}")
    escalations = (
        db.query(A6AlertClusterEscalation)
        .filter(A6AlertClusterEscalation.case_id == case_id,
                A6AlertClusterEscalation.entity_id == case.entity_id)
        .order_by(A6AlertClusterEscalation.id.asc()).all()
    )
    items: list[dict] = []
    for esc in escalations:
        cluster = db.query(A6AlertCluster).filter(
            A6AlertCluster.cluster_id == esc.cluster_id,
            A6AlertCluster.entity_id == case.entity_id,
        ).first()
        if cluster is None:
            continue
        memberships = (
            db.query(A6AlertClusterMembership)
            .filter(A6AlertClusterMembership.cluster_id == cluster.cluster_id)
            .order_by(A6AlertClusterMembership.joined_at.asc(), A6AlertClusterMembership.id.asc()).all()
        )
        alerts_by = clustering_mod._load_cluster_alerts(db, {cluster.cluster_id: memberships})
        entity_label = core.entity_label(db, case.entity_id)
        summary = clustering_mod._cluster_summary(cluster, memberships, alerts_by, entity_label, esc, case)
        attempts = _attempt_history(db, cluster.cluster_id)
        latest = attempts[-1] if attempts else None
        selected_set = set(esc.selected_alert_ids or [])
        current_members = [clustering_mod._alert_summary(alerts_by.get(m.alert_id), m, entity_label) for m in memberships]
        assoc_item = clustering_mod.case_association_dict(cluster, esc, case, latest)
        assoc_item["latest_attempt"] = _attempt_view(latest)
        items.append({
            "cluster": summary,
            "cluster_id": cluster.cluster_id,
            "entity_id": cluster.entity_id,
            "entity_label": entity_label,
            "escalation_id": esc.escalation_id,
            "escalated_at": core.iso(esc.created_at),
            "reason": esc.reason,
            "actor": esc.actor,
            "idempotency_key": esc.idempotency_key,
            "rule_id": esc.rule_id,
            "selected_alert_ids": list(esc.selected_alert_ids or []),
            "selected_alert_count": len(esc.selected_alert_ids or []),
            "cluster_member_snapshot": list(esc.cluster_member_snapshot or []),
            "selected_members": [
                m for m in (esc.cluster_member_snapshot or []) if m.get("alert_id") in selected_set
            ],
            "current_members": current_members,
            "source_evidence_refs": dict(esc.source_evidence_refs or {}),
            "latest_attempt": _attempt_view(latest) if latest else None,
            "attempt_history": [_attempt_view(a) for a in attempts],
            "association": assoc_item,
        })
    return {
        "case_id": case_id,
        "entity_id": case.entity_id,
        "items": items,
        "total": len(items),
        "basis": "Cluster association is read from persisted A6-03 escalation records; selected member snapshot is the membership at escalation time while current_members reflects current persisted cluster membership (immutable after escalation). Existing case fields and lifecycle are unchanged.",
    }
