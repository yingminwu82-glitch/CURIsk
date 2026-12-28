"""Agent 6 — Risk Prioritisation & Early Warning (Module 4) and Alert Lifecycle (Module 7, alert side).

Deterministic rule set ``AGENT6_ALERT_RULES_V1``. Alert severity, priority and urgency are Agent 6
assessments independent of Agent 5's authoritative risk score / risk level: the Agent 5 risk score is
used only as one weighted (read-only) priority input. No alert is fabricated; alerts exist only when
an enabled rule fires on a recorded Agent 6 impact assessment / recorded exposure.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.agents.agent6.models import (
    A6Alert,
    A6AlertEvent,
    A6AlertRule,
    A6ExposureScenario,
    A6ImpactAssessment,
    A6InvestigationCase,
)
from app.agents.agent6.services import core, impact as impact_mod

LEVELS = impact_mod.LEVELS
LEVEL_RANK = impact_mod.LEVEL_RANK
SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"]
PRIORITIES = ["P1", "P2", "P3", "P4"]
PRIORITY_LABELS = {"P1": "IMMEDIATE", "P2": "HIGH", "P3": "MEDIUM", "P4": "LOW"}
URGENCIES = ["IMMEDIATE", "URGENT", "SOON", "ROUTINE"]
STATUSES = ["NEW", "ACKNOWLEDGED", "INVESTIGATION_IN_PROGRESS", "ACTION_REQUIRED", "RESOLVED", "CLOSED"]
OPEN_STATUSES = ["NEW", "ACKNOWLEDGED", "INVESTIGATION_IN_PROGRESS", "ACTION_REQUIRED"]
RESOLUTION_OUTCOMES = ["CONFIRMED_IMPACT", "NO_MATERIAL_IMPACT", "PARTIALLY_CONFIRMED", "ESCALATED", "OTHER"]

CTX_THRESHOLD_DEFAULT = 70.0
EXPOSURE_THRESHOLD_DEFAULT = 1_000_000.0
EVIDENCE_CONFIDENCE_THRESHOLD_DEFAULT = 0.4
MATURITY_DAYS_THRESHOLD_DEFAULT = 30.0
EVIDENCE_CONFIDENCE_WEIGHT = 0.15
CRITICAL_ESCALATION_HOURS = 24
PRIORITY_ESCALATION_HOURS = 48

DEFAULT_RULES = [
    {"rule_id": "a6-rule-impact-level", "name": "Material banking impact", "rule_type": "IMPACT_LEVEL", "threshold": None,
     "params": {"levels": ["CRITICAL", "HIGH"]},
     "description": "Raises an alert when the latest Agent 6 banking impact assessment is rated CRITICAL or HIGH."},
    {"rule_id": "a6-rule-exposure", "name": "Exposure at risk threshold", "rule_type": "EXPOSURE_AT_RISK", "threshold": EXPOSURE_THRESHOLD_DEFAULT,
     "params": None,
     "description": "Raises an alert when the recorded / scenario-derived exposure at risk reaches the threshold amount."},
    {"rule_id": "a6-rule-dimension", "name": "High risk dimension warning", "rule_type": "DIMENSION_THRESHOLD", "threshold": CTX_THRESHOLD_DEFAULT,
     "params": None,
     "description": "Early warning: raises an alert for each Agent 5 dimension score at or above the threshold."},
    {"rule_id": "a6-rule-maturity", "name": "Near-term facility maturity", "rule_type": "MATURITY_SOON", "threshold": MATURITY_DAYS_THRESHOLD_DEFAULT,
     "params": {"min_impact_levels": ["CRITICAL", "HIGH", "MEDIUM"]},
     "description": "Raises an alert when an active facility with recorded outstanding exposure matures within the configured number of days and the banking impact level is at least MEDIUM."},
    {"rule_id": "a6-rule-evidence-gap", "name": "High impact with low evidence confidence", "rule_type": "EVIDENCE_CONFIDENCE_GAP",
     "threshold": EVIDENCE_CONFIDENCE_THRESHOLD_DEFAULT, "params": None,
     "description": "Early warning: raises an alert when the impact level is HIGH/CRITICAL while the recorded Agent 5 evidence confidence is below the threshold."},
    {"rule_id": "a6-rule-impact-increase", "name": "Impact level increased", "rule_type": "IMPACT_LEVEL_INCREASE", "threshold": None, "params": None,
     "description": "Raises an alert when the new Agent 6 impact assessment level is higher than the previous impact assessment for the same entity."},
]


def aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hours_between(a: datetime | None, b: datetime | None) -> float | None:
    if a is None or b is None:
        return None
    return round((aware(b) - aware(a)).total_seconds() / 3600.0, 2)


def ensure_default_rules(db: Session) -> None:
    existing = {r.rule_id for r in db.query(A6AlertRule).all()}
    changed = False
    for r in DEFAULT_RULES:
        if r["rule_id"] in existing:
            continue
        db.add(A6AlertRule(rule_id=r["rule_id"], name=r["name"], rule_type=r["rule_type"], description=r["description"],
                           threshold=r["threshold"], params=r["params"], enabled=True))
        changed = True
    if changed:
        db.commit()


def rule_dict(r: A6AlertRule) -> dict:
    return {
        "rule_id": r.rule_id, "name": r.name, "rule_type": r.rule_type, "description": r.description,
        "threshold": r.threshold, "enabled": bool(r.enabled), "params": r.params,
        "created_at": core.iso(r.created_at), "updated_at": core.iso(r.updated_at),
    }


def list_rules(db: Session) -> list[dict]:
    ensure_default_rules(db)
    return [rule_dict(r) for r in db.query(A6AlertRule).order_by(A6AlertRule.id).all()]


def update_rule(db: Session, rule_id: str, payload: dict) -> dict:
    ensure_default_rules(db)
    r = db.query(A6AlertRule).filter(A6AlertRule.rule_id == rule_id).first()
    if r is None:
        raise LookupError(f"alert rule not found: {rule_id}")
    if "enabled" in payload and payload["enabled"] is not None:
        r.enabled = bool(payload["enabled"])
    if "threshold" in payload:
        v = payload["threshold"]
        if v is not None and v != "":
            try:
                r.threshold = float(v)
            except (TypeError, ValueError) as exc:
                raise ValueError("threshold must be a number") from exc
        else:
            r.threshold = None
    if "name" in payload and payload["name"]:
        r.name = str(payload["name"])[:160]
    if "description" in payload and payload["description"] is not None:
        r.description = str(payload["description"])
    if "params" in payload:
        r.params = payload["params"] if isinstance(payload["params"], dict) else None
    r.updated_at = core.now_utc()
    db.commit()
    db.refresh(r)
    return rule_dict(r)


# ---------------------------------------------------------------------------------------------
# Priority / severity classification (AGENT6_ALERT_RULES_V1)
# ---------------------------------------------------------------------------------------------
def classify_priority(*, impact_level: str, agent5_risk_score: float | None, exposure_at_risk: float | None,
                      exposure_threshold: float | None, time_horizon: str, evidence_confidence_score: float | None) -> tuple[str, str, str, dict]:
    base_rank = LEVEL_RANK.get(impact_level, 0)
    sev_rank = base_rank
    modifiers: list[str] = []
    th = float(exposure_threshold) if exposure_threshold else EXPOSURE_THRESHOLD_DEFAULT
    if base_rank >= 2 and exposure_at_risk is not None and th > 0 and exposure_at_risk >= 2 * th:
        sev_rank = min(4, sev_rank + 1)
        modifiers.append(f"exposure_at_risk {exposure_at_risk} ≥ 2 × exposure threshold ({2 * th:.0f}) → severity +1")
    if base_rank >= 2 and time_horizon == "SHORT_TERM":
        sev_rank = min(4, sev_rank + 1)
        modifiers.append("SHORT_TERM time horizon with impact ≥ MEDIUM → severity +1")
    ordered = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    severity = ordered[max(1, sev_rank) - 1] if sev_rank >= 1 else "LOW"

    if severity == "CRITICAL" or (severity == "HIGH" and time_horizon == "SHORT_TERM"):
        urgency = "IMMEDIATE"
    elif severity == "HIGH" or time_horizon == "SHORT_TERM":
        urgency = "URGENT"
    elif severity == "MEDIUM" or time_horizon == "MEDIUM_TERM":
        urgency = "SOON"
    else:
        urgency = "ROUTINE"

    comps: list[tuple[str, str, float, float, str]] = [
        ("impact_level", "Agent 6 impact level", float({"CRITICAL": 100, "HIGH": 75, "MEDIUM": 50, "LOW": 25, "UNKNOWN": 10}.get(impact_level, 10)), 0.30, f"impact_level={impact_level}"),
    ]
    if agent5_risk_score is not None:
        comps.append(("corporate_risk", "Agent 5 risk score (read-only input)", round(max(0.0, min(100.0, float(agent5_risk_score))), 2), 0.20, f"Agent 5 snapshot risk_score={agent5_risk_score}"))
    if exposure_at_risk is not None and th > 0:
        pts = round(max(0.0, min(100.0, float(exposure_at_risk) / (2 * th) * 100.0)), 2)
        comps.append(("exposure", "Exposure at risk", pts, 0.20, f"exposure_at_risk {exposure_at_risk} / (2 × threshold {2 * th:.0f}) × 100"))
    comps.append(("urgency", "Urgency / time horizon", float({"SHORT_TERM": 100, "MEDIUM_TERM": 65, "LONG_TERM": 35, "UNKNOWN": 20}.get(time_horizon, 20)), 0.15, f"time_horizon={time_horizon}"))
    if evidence_confidence_score is not None:
        comps.append(("evidence_confidence", "Agent 5 evidence confidence", round(max(0.0, min(1.0, float(evidence_confidence_score))) * 100.0, 2), EVIDENCE_CONFIDENCE_WEIGHT, f"evidence_confidence_score={evidence_confidence_score}"))

    wsum = sum(c[3] for c in comps)
    score = round(sum(c[2] * c[3] for c in comps) / wsum, 1) if wsum else 0.0
    priority = "P1" if score >= 75 else "P2" if score >= 60 else "P3" if score >= 40 else "P4"
    breakdown = {
        "priority_score": score,
        "priority": priority,
        "priority_label": PRIORITY_LABELS[priority],
        "severity": severity,
        "urgency": urgency,
        "components": [
            {"key": k, "label": lbl, "points": pts, "weight_base": wb, "weight_effective": round(wb / wsum, 4) if wsum else 0, "basis": basis}
            for k, lbl, pts, wb, basis in comps
        ],
        "severity_modifiers": modifiers,
        "rules_version": core.METHODOLOGY_ALERTS,
        "independence_note": "Severity and priority are Agent 6 assessments independent of Agent 5's authoritative risk score and risk level; the Agent 5 risk score is only one weighted priority input (read-only).",
    }
    return severity, priority, urgency, breakdown


# ---------------------------------------------------------------------------------------------
# Early warning signals & alert rule evaluation
# ---------------------------------------------------------------------------------------------
def _dim_label(dim: str | None) -> str:
    from app.agents.agent5.services.dimensions import dimension_name
    try:
        return dimension_name(dim) if dim else "Unclassified"
    except KeyError:
        return dim or "Unclassified"


def build_early_warning_signals(db: Session, entity_id: str, inp: dict, impact_level: str, exp: dict, rules_by_type: dict) -> list[dict]:
    signals: list[dict] = []
    dims = inp.get("dimension_scores") or {}
    dim_rule = rules_by_type.get("DIMENSION_THRESHOLD")
    dim_th = float(dim_rule.threshold) if dim_rule is not None and dim_rule.threshold is not None else CTX_THRESHOLD_DEFAULT
    for dim, v in dims.items():
        if not isinstance(v, (int, float)):
            continue
        if v >= dim_th:
            signals.append({"signal": "DIMENSION_SCORE_HIGH", "dimension": dim, "score": float(v), "threshold": dim_th, "tier": "DERIVED",
                            "detail": f"Agent 5 {_dim_label(dim)} score {round(float(v), 1)}/100 ≥ threshold {dim_th}."})
        elif v >= dim_th - 10:
            signals.append({"signal": "DIMENSION_SCORE_APPROACHING", "dimension": dim, "score": float(v), "threshold": dim_th, "tier": "DERIVED",
                            "detail": f"Agent 5 {_dim_label(dim)} score {round(float(v), 1)}/100 is within 10 points of the early-warning threshold {dim_th}."})
    mat_rule = rules_by_type.get("MATURITY_SOON")
    mat_days = float(mat_rule.threshold) if mat_rule is not None and mat_rule.threshold is not None else MATURITY_DAYS_THRESHOLD_DEFAULT
    for m in exp["exposure"].get("upcoming_maturities") or []:
        d = m.get("days_until")
        if isinstance(d, int) and 0 <= d <= mat_days:
            signals.append({"signal": "FACILITY_MATURITY_SOON", "facility_id": m.get("facility_id"), "maturity_date": m.get("maturity_date"),
                            "days_until": d, "threshold_days": mat_days, "tier": "OBSERVED",
                            "detail": f"Facility {m.get('facility_id')} matures on {m.get('maturity_date')} (in {d} day(s)); recorded outstanding {m.get('outstanding_amount')} {m.get('currency')}."})
    ev_rule = rules_by_type.get("EVIDENCE_CONFIDENCE_GAP")
    ev_th = float(ev_rule.threshold) if ev_rule is not None and ev_rule.threshold is not None else EVIDENCE_CONFIDENCE_THRESHOLD_DEFAULT
    ec = inp.get("evidence_confidence_score")
    if impact_level in ("CRITICAL", "HIGH") and ec is not None and ec < ev_th:
        signals.append({"signal": "HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE", "evidence_confidence_score": ec, "threshold": ev_th, "impact_level": impact_level, "tier": "DERIVED",
                        "detail": f"Agent 6 impact level {impact_level} while recorded Agent 5 evidence confidence is {round(float(ec), 4)} (< {ev_th})."})
    # Agent 5 risk-score movement (read-only context signal)
    snapshot = core.latest_snapshot(db, entity_id, inp["snapshot_id"])
    if snapshot is not None:
        prev = core.previous_snapshot(db, snapshot)
        if prev is not None and prev.risk_score is not None and snapshot.risk_score is not None:
            delta = round(float(snapshot.risk_score) - float(prev.risk_score), 2)
            if delta >= 10:
                signals.append({"signal": "RISK_SCORE_INCREASE", "previous_risk_score": prev.risk_score, "current_risk_score": snapshot.risk_score, "delta": delta,
                                "previous_snapshot_id": prev.snapshot_id, "snapshot_id": snapshot.snapshot_id, "tier": "OBSERVED",
                                "detail": f"Agent 5 risk score increased by {delta} points ({prev.risk_score} → {snapshot.risk_score}) since snapshot {prev.snapshot_id}."})
    return signals


def _impact_links(imp: A6ImpactAssessment) -> tuple[list[str], list[str], list[str]]:
    event_ids: list[str] = []
    evidence_ids: list[str] = []
    facility_ids: list[str] = []
    for f in imp.findings or []:
        for r in f.get("linked_evidence") or []:
            rt, rid = r.get("ref_type"), r.get("ref_id")
            if rt == "EVENT" and rid and rid not in event_ids:
                event_ids.append(rid)
            elif rt == "EVIDENCE" and rid and rid not in evidence_ids:
                evidence_ids.append(rid)
            elif rt == "FACILITY" and rid and rid not in facility_ids:
                facility_ids.append(rid)
    return event_ids[:20], evidence_ids[:20], facility_ids[:20]


def alert_summary_dict(a: A6Alert, entity_label: str | None = None) -> dict:
    return {
        "alert_id": a.alert_id, "entity_id": a.entity_id, "entity_label": entity_label or a.entity_id,
        "title": a.title, "severity": a.severity, "priority": a.priority, "priority_label": PRIORITY_LABELS.get(a.priority, a.priority),
        "urgency": a.urgency, "status": a.status, "impact_level": a.impact_level,
        "created_at": core.iso(a.created_at), "updated_at": core.iso(a.updated_at),
    }


def alert_dict(db: Session, a: A6Alert, detail: bool = False) -> dict:
    now = core.now_utc()
    label = core.entity_label(db, a.entity_id)
    case_rows = db.query(A6InvestigationCase).filter(A6InvestigationCase.alert_id == a.alert_id).order_by(A6InvestigationCase.id.desc()).all()
    today = now.date()
    overdue_cases = [c for c in case_rows if c.due_date is not None and c.due_date < today and c.status not in ("COMPLETED", "CANCELLED")]
    age_hours = hours_between(a.created_at, now)
    escalation_reasons: list[dict] = []
    if a.status in OPEN_STATUSES:
        if a.severity == "CRITICAL" and age_hours is not None and age_hours >= CRITICAL_ESCALATION_HOURS:
            escalation_reasons.append({"rule": "CRITICAL_UNRESOLVED_24H", "detail": f"CRITICAL alert unresolved for {age_hours} hours (≥ {CRITICAL_ESCALATION_HOURS}h escalation rule)."})
        if a.priority in ("P1", "P2") and age_hours is not None and age_hours >= PRIORITY_ESCALATION_HOURS:
            escalation_reasons.append({"rule": "HIGH_PRIORITY_UNRESOLVED_48H", "detail": f"{a.priority} alert unresolved for {age_hours} hours (≥ {PRIORITY_ESCALATION_HOURS}h escalation rule)."})
        if overdue_cases:
            escalation_reasons.append({"rule": "CASE_OVERDUE", "detail": f"{len(overdue_cases)} linked investigation case(s) overdue: {', '.join(c.case_id for c in overdue_cases)}."})
    out = {
        "alert_id": a.alert_id, "entity_id": a.entity_id, "entity_label": label, "data_nature": core.data_nature(a.entity_id),
        "title": a.title, "summary": a.summary, "severity": a.severity, "priority": a.priority,
        "priority_label": PRIORITY_LABELS.get(a.priority, a.priority), "urgency": a.urgency, "status": a.status,
        "impact_id": a.impact_id, "assessment_snapshot_id": a.assessment_snapshot_id,
        "agent5_snapshot_id": a.agent5_snapshot_id, "agent5_risk_score": a.agent5_risk_score,
        "impact_level": a.impact_level, "confidence": a.confidence, "time_horizon": a.time_horizon,
        "exposure_at_risk": a.exposure_at_risk, "exposure_currency": a.exposure_currency, "exposure_basis": a.exposure_basis,
        "evidence_confidence_score": a.evidence_confidence_score,
        "trigger_rules": a.trigger_rules or [], "trigger_subject": a.trigger_subject,
        "early_warning_signals": a.early_warning_signals or [], "priority_breakdown": a.priority_breakdown or {},
        "linked_event_ids": a.linked_event_ids or [], "linked_evidence_ids": a.linked_evidence_ids or [],
        "linked_facility_ids": a.linked_facility_ids or [],
        "recommended_action_ids": a.recommended_action_ids or [], "recommended_actions": a.recommended_actions or [],
        "dedup_key": a.dedup_key, "correlation_group_id": a.correlation_group_id, "related_alert_ids": a.related_alert_ids or [],
        "escalation_level": a.escalation_level or 0, "escalation_reason": a.escalation_reason, "escalated_at": core.iso(a.escalated_at),
        "escalation_required": bool(escalation_reasons), "escalation_reasons": escalation_reasons,
        "reopened_count": a.reopened_count or 0, "created_by": a.created_by,
        "created_at": core.iso(a.created_at), "updated_at": core.iso(a.updated_at),
        "acknowledged_at": core.iso(a.acknowledged_at), "resolved_at": core.iso(a.resolved_at), "closed_at": core.iso(a.closed_at),
        "resolution_summary": a.resolution_summary, "resolution_outcome": a.resolution_outcome,
        "resolved_by": a.resolved_by, "closed_by": a.closed_by,
        "age_hours": age_hours,
        "acknowledgement_hours": hours_between(a.created_at, a.acknowledged_at),
        "resolution_hours": hours_between(a.created_at, a.resolved_at),
        "linked_case_ids": [c.case_id for c in case_rows],
        "case_count": len(case_rows), "overdue_case_count": len(overdue_cases),
        "status_labels": STATUSES,
    }
    if detail:
        events = db.query(A6AlertEvent).filter(A6AlertEvent.alert_id == a.alert_id).order_by(A6AlertEvent.id).all()
        out["history"] = [event_dict(e) for e in events]
        rel_ids = list(a.related_alert_ids or [])
        rel = db.query(A6Alert).filter(A6Alert.alert_id.in_(rel_ids)).all() if rel_ids else []
        out["related_alerts"] = [alert_summary_dict(r, core.entity_label(db, r.entity_id)) for r in rel]
        imp = db.query(A6ImpactAssessment).filter(A6ImpactAssessment.impact_id == a.impact_id).first() if a.impact_id else None
        out["impact_overview"] = {
            "impact_id": imp.impact_id, "overall_impact_level": imp.overall_impact_level,
            "overall_confidence": imp.overall_confidence, "overall_time_horizon": imp.overall_time_horizon,
            "created_at": core.iso(imp.created_at), "summary": imp.summary,
        } if imp else None
        out["cases"] = [{"case_id": c.case_id, "status": c.status, "assigned_to": c.assigned_to, "due_date": core.iso(c.due_date),
                         "is_overdue": bool(c.due_date is not None and c.due_date < today and c.status not in ("COMPLETED", "CANCELLED"))} for c in case_rows]
    return out


def event_dict(e: A6AlertEvent) -> dict:
    return {
        "event_id": e.event_id, "alert_id": e.alert_id, "entity_id": e.entity_id, "event_type": e.event_type,
        "from_status": e.from_status, "to_status": e.to_status, "note": e.note, "actor": e.actor,
        "created_at": core.iso(e.created_at),
    }


def _log_event(db: Session, alert: A6Alert, event_type: str, from_status: str | None, to_status: str | None, note: str | None, actor: str | None, now: datetime) -> A6AlertEvent:
    ev = A6AlertEvent(event_id="a6evt-" + uuid.uuid4().hex[:12], alert_id=alert.alert_id, entity_id=alert.entity_id,
                      event_type=event_type, from_status=from_status, to_status=to_status, note=note, actor=actor, created_at=now)
    db.add(ev)
    return ev


def _rule_candidates(rule: A6AlertRule, *, entity_id: str, label: str, imp: A6ImpactAssessment, inp: dict, exp: dict,
                     exposure_at_risk: float | None, exposure_currency: str | None, exposure_basis: str | None,
                     prev_imp: A6ImpactAssessment | None, signals: list[dict]) -> list[dict]:
    """Return alert candidates for one enabled rule (deterministic)."""
    dims = inp.get("dimension_scores") or {}
    ev_by_id = inp.get("evidence_ids_by_event") or {}
    cands: list[dict] = []
    impact_level = imp.overall_impact_level
    snapshot_id = inp["snapshot_id"]

    def events_for_dims(dims_list: list[str]) -> tuple[list[str], list[str]]:
        eids = [e["event_id"] for e in (inp.get("events") or []) if e.get("dimension_id") in dims_list][:10]
        evds: list[str] = []
        for e in eids:
            for x in ev_by_id.get(e, []):
                if x not in evds:
                    evds.append(x)
        return eids, evds[:15]

    if rule.rule_type == "IMPACT_LEVEL":
        levels = (rule.params or {}).get("levels") or ["CRITICAL", "HIGH"]
        if impact_level in levels:
            eids, evds, fids = _impact_links(imp)
            cands.append({
                "subject": f"impact:{imp.impact_id}",
                "trigger_subject": f"Agent 6 impact assessment {imp.impact_id} overall impact level {impact_level} (confidence {imp.overall_confidence}, horizon {imp.overall_time_horizon}).",
                "title": f"Banking impact {impact_level}: {label}",
                "summary": f"Agent 6 banking impact assessment {imp.impact_id} for {label} is rated {impact_level} (confidence {imp.overall_confidence}, time horizon {imp.overall_time_horizon}). "
                           f"Basis: {imp.summary[:400]}",
                "linked_event_ids": eids, "linked_evidence_ids": evds, "linked_facility_ids": fids,
                "signals": signals,
            })

    elif rule.rule_type == "EXPOSURE_AT_RISK":
        th = float(rule.threshold) if rule.threshold is not None else EXPOSURE_THRESHOLD_DEFAULT
        if exposure_at_risk is not None and exposure_at_risk >= th:
            eids, evds, fids = _impact_links(imp)
            cands.append({
                "subject": f"exposure:{imp.impact_id}:{exposure_basis}",
                "trigger_subject": f"Exposure at risk {exposure_at_risk} {exposure_currency or ''} ({exposure_basis}) ≥ threshold {th:.0f}.",
                "title": f"Exposure at risk {exposure_at_risk:,.2f} {exposure_currency or ''} ≥ threshold {th:,.0f}".strip(),
                "summary": f"Recorded / scenario-derived exposure at risk for {label} is {exposure_at_risk:,.2f} {exposure_currency or ''} (basis: {exposure_basis}; DERIVED from recorded facility exposure), "
                           f"at or above the Agent 6 alert threshold {th:,.0f}. Impact level {impact_level}.",
                "linked_event_ids": eids, "linked_evidence_ids": evds, "linked_facility_ids": fids or [f["facility_id"] for f in exp["facilities"] if (f.get("status") or "ACTIVE").upper() == "ACTIVE"][:20],
                "signals": [s for s in signals if s["signal"] in ("FACILITY_MATURITY_SOON", "HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE", "RISK_SCORE_INCREASE")],
            })

    elif rule.rule_type == "DIMENSION_THRESHOLD":
        th = float(rule.threshold) if rule.threshold is not None else CTX_THRESHOLD_DEFAULT
        for dim, v in dims.items():
            if not isinstance(v, (int, float)) or v < th:
                continue
            eids, evds = events_for_dims([dim])
            cands.append({
                "subject": f"dimension:{dim}:{snapshot_id}",
                "trigger_subject": f"Agent 5 dimension score {dim} = {round(float(v), 1)}/100 ≥ threshold {th} in snapshot {snapshot_id}.",
                "title": f"High {_dim_label(dim)} score {round(float(v))}/100 — {label}",
                "summary": f"Agent 5 snapshot {snapshot_id} records {_dim_label(dim)} at {round(float(v), 1)}/100 (early-warning threshold {th}). "
                           f"Agent 6 impact level for this entity is {impact_level}.",
                "linked_event_ids": eids, "linked_evidence_ids": evds, "linked_facility_ids": [f["facility_id"] for f in exp["facilities"] if (f.get("status") or "ACTIVE").upper() == "ACTIVE"][:10],
                "signals": [s for s in signals if (s["signal"] in ("DIMENSION_SCORE_HIGH", "DIMENSION_SCORE_APPROACHING") and s.get("dimension") == dim) or s["signal"] in ("RISK_SCORE_INCREASE", "HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE")],
            })

    elif rule.rule_type == "MATURITY_SOON":
        days_th = float(rule.threshold) if rule.threshold is not None else MATURITY_DAYS_THRESHOLD_DEFAULT
        allowed_levels = (rule.params or {}).get("min_impact_levels") or ["CRITICAL", "HIGH", "MEDIUM"]
        if impact_level in allowed_levels:
            for m in exp["exposure"].get("upcoming_maturities") or []:
                d = m.get("days_until")
                if not isinstance(d, int) or d > days_th:
                    continue
                if m.get("outstanding_amount") in (None, 0):
                    continue
                eids, evds, _ = _impact_links(imp)
                cands.append({
                    "subject": f"maturity:{m['facility_id']}:{m['maturity_date']}",
                    "trigger_subject": f"Facility {m['facility_id']} matures on {m['maturity_date']} ({d} day(s)) with recorded outstanding {m['outstanding_amount']} {m.get('currency')}; impact level {impact_level}.",
                    "title": f"Facility {m['facility_id']} matures in {d} day(s) — {label}",
                    "summary": f"Active facility {m['facility_id']} ({m.get('facility_type') or 'facility'}) matures on {m['maturity_date']} (in {d} day(s)) with recorded outstanding {m['outstanding_amount']} {m.get('currency') or ''}. "
                               f"Agent 6 banking impact level is {impact_level}; review repayment / refinancing exposure before maturity.",
                    "linked_event_ids": eids, "linked_evidence_ids": evds, "linked_facility_ids": [m["facility_id"]],
                    "signals": [s for s in signals if s["signal"] == "FACILITY_MATURITY_SOON" and s.get("facility_id") == m["facility_id"]] + [s for s in signals if s["signal"] in ("RISK_SCORE_INCREASE", "HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE")],
                })

    elif rule.rule_type == "EVIDENCE_CONFIDENCE_GAP":
        th = float(rule.threshold) if rule.threshold is not None else EVIDENCE_CONFIDENCE_THRESHOLD_DEFAULT
        ec = inp.get("evidence_confidence_score")
        if impact_level in ("CRITICAL", "HIGH") and ec is not None and ec < th:
            eids, evds, fids = _impact_links(imp)
            cands.append({
                "subject": f"evconf:{snapshot_id}",
                "trigger_subject": f"Impact level {impact_level} with Agent 5 evidence confidence {round(float(ec), 4)} < {th} (snapshot {snapshot_id}).",
                "title": f"High impact ({impact_level}) with low evidence confidence — {label}",
                "summary": f"Agent 6 impact level is {impact_level}, but the recorded Agent 5 evidence confidence for snapshot {snapshot_id} is only {round(float(ec), 4)} (< threshold {th}). "
                           "Treat as an early warning: verify supporting evidence before acting on exposure decisions.",
                "linked_event_ids": eids, "linked_evidence_ids": evds, "linked_facility_ids": fids,
                "signals": [s for s in signals if s["signal"] == "HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE"],
            })

    elif rule.rule_type == "IMPACT_LEVEL_INCREASE":
        if prev_imp is not None and impact_level in LEVEL_RANK and prev_imp.overall_impact_level in LEVEL_RANK and LEVEL_RANK[impact_level] > LEVEL_RANK[prev_imp.overall_impact_level]:
            eids, evds, fids = _impact_links(imp)
            cands.append({
                "subject": f"impact-increase:{imp.impact_id}",
                "trigger_subject": f"Impact level increased from {prev_imp.overall_impact_level} ({prev_imp.impact_id}) to {impact_level} ({imp.impact_id}).",
                "title": f"Banking impact level increased {prev_imp.overall_impact_level} → {impact_level} — {label}",
                "summary": f"Agent 6 banking impact level increased from {prev_imp.overall_impact_level} (assessment {prev_imp.impact_id}) to {impact_level} (assessment {imp.impact_id}). "
                           f"Confidence {imp.overall_confidence}, time horizon {imp.overall_time_horizon}.",
                "linked_event_ids": eids, "linked_evidence_ids": evds, "linked_facility_ids": fids,
                "signals": [s for s in signals if s["signal"] in ("RISK_SCORE_INCREASE", "HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE", "DIMENSION_SCORE_HIGH")],
            })
    return cands


def evaluate_alerts(db: Session, entity_id: str, impact_id: str | None = None, scenario_id: str | None = None, actor: str | None = None) -> dict:
    ensure_default_rules(db)
    if impact_id:
        imp = db.query(A6ImpactAssessment).filter(A6ImpactAssessment.impact_id == impact_id).first()
        if imp is None:
            raise LookupError(f"impact assessment not found: {impact_id}")
        if imp.entity_id != entity_id:
            raise ValueError("impact_id does not belong to this entity")
    else:
        imp = db.query(A6ImpactAssessment).filter(A6ImpactAssessment.entity_id == entity_id).order_by(A6ImpactAssessment.id.desc()).first()
        if imp is None:
            raise ValueError("No Agent 6 impact assessment exists for this entity — generate an impact assessment before evaluating alerts.")
    snapshot = core.latest_snapshot(db, entity_id, imp.assessment_snapshot_id)
    if snapshot is None:
        raise ValueError(f"Agent 5 snapshot referenced by the impact assessment was not found: {imp.assessment_snapshot_id}")
    inp = core.snapshot_inputs(db, snapshot)
    exp = core.exposure_context(db, entity_id)
    prev_imp = (
        db.query(A6ImpactAssessment)
        .filter(A6ImpactAssessment.entity_id == entity_id, A6ImpactAssessment.id < imp.id)
        .order_by(A6ImpactAssessment.id.desc()).first()
    )

    # Exposure at risk: explicit scenario > latest recorded scenario for the entity > recorded outstanding exposure.
    scenario = None
    if scenario_id:
        scenario = db.query(A6ExposureScenario).filter(A6ExposureScenario.scenario_id == scenario_id).first()
        if scenario is None:
            raise LookupError(f"scenario not found: {scenario_id}")
        if scenario.entity_id != entity_id:
            raise ValueError("scenario_id does not belong to this entity")
    else:
        scenario = db.query(A6ExposureScenario).filter(A6ExposureScenario.entity_id == entity_id).order_by(A6ExposureScenario.id.desc()).first()

    exposure_at_risk = None
    exposure_currency = None
    exposure_basis = None
    if scenario is not None:
        res = scenario.result or {}
        pa = res.get("potentially_affected_exposure")
        ao = res.get("actual_outstanding_exposure")
        if pa is not None:
            exposure_at_risk = float(pa); exposure_currency = res.get("currency"); exposure_basis = f"SCENARIO:{scenario.scenario_id}:potentially_affected_exposure"
        elif ao is not None:
            exposure_at_risk = float(ao); exposure_currency = res.get("currency"); exposure_basis = f"SCENARIO:{scenario.scenario_id}:actual_outstanding_exposure"
    if exposure_basis is None:
        ao = exp["exposure"].get("actual_outstanding_exposure")
        if ao is not None and not exp["exposure"].get("multi_currency"):
            exposure_at_risk = float(ao); exposure_currency = (exp["exposure"].get("currencies") or [None])[0]; exposure_basis = "RECORDED_OUTSTANDING_EXPOSURE"
        else:
            exposure_basis = "NOT_RECORDED"

    rules = db.query(A6AlertRule).filter(A6AlertRule.enabled == True).order_by(A6AlertRule.id).all()  # noqa: E712
    all_rules = {r.rule_type: r for r in db.query(A6AlertRule).all()}
    signals = build_early_warning_signals(db, entity_id, inp, imp.overall_impact_level, exp, all_rules)
    exposure_rule = all_rules.get("EXPOSURE_AT_RISK")
    exposure_threshold = float(exposure_rule.threshold) if exposure_rule is not None and exposure_rule.threshold is not None else EXPOSURE_THRESHOLD_DEFAULT

    label = core.entity_label(db, entity_id)
    created: list[dict] = []
    skipped: list[dict] = []
    rule_results: list[dict] = []
    for rule in rules:
        cands = _rule_candidates(rule, entity_id=entity_id, label=label, imp=imp, inp=inp, exp=exp,
                                 exposure_at_risk=exposure_at_risk, exposure_currency=exposure_currency, exposure_basis=exposure_basis,
                                 prev_imp=prev_imp, signals=signals)
        rule_results.append({"rule_id": rule.rule_id, "name": rule.name, "rule_type": rule.rule_type, "enabled": True, "fired": len(cands)})
        if rule.rule_type == "EXPOSURE_AT_RISK" and exposure_at_risk is None:
            rule_results[-1]["note"] = "Exposure at risk is not recorded — the rule cannot fire (no exposure is fabricated)."
        for c in cands:
            dedup_key = f"{rule.rule_id}:{c['subject']}"
            existing = (
                db.query(A6Alert)
                .filter(A6Alert.dedup_key == dedup_key, A6Alert.status.in_(OPEN_STATUSES))
                .order_by(A6Alert.id.desc()).first()
            )
            if existing is not None:
                skipped.append({"rule_id": rule.rule_id, "rule_name": rule.name, "dedup_key": dedup_key, "existing_alert_id": existing.alert_id, "reason": "DUPLICATE_ACTIVE_ALERT"})
                continue
            severity, priority, urgency, breakdown = classify_priority(
                impact_level=imp.overall_impact_level, agent5_risk_score=inp.get("risk_score"),
                exposure_at_risk=exposure_at_risk, exposure_threshold=exposure_threshold,
                time_horizon=imp.overall_time_horizon, evidence_confidence_score=inp.get("evidence_confidence_score"),
            )
            actions = list(imp.recommended_actions or [])
            now = core.now_utc()
            alert = A6Alert(
                alert_id="a6alert-" + uuid.uuid4().hex[:10], entity_id=entity_id, impact_id=imp.impact_id,
                assessment_snapshot_id=imp.assessment_snapshot_id, title=c["title"][:400], summary=c["summary"],
                severity=severity, priority=priority, urgency=urgency, status="NEW",
                dedup_key=dedup_key, correlation_group_id=f"corr-{entity_id}", related_alert_ids=[],
                trigger_rules=[{"rule_id": rule.rule_id, "name": rule.name, "rule_type": rule.rule_type}],
                trigger_subject=c.get("trigger_subject"), early_warning_signals=c.get("signals") or [],
                priority_breakdown=breakdown, impact_level=imp.overall_impact_level, confidence=imp.overall_confidence,
                time_horizon=imp.overall_time_horizon, exposure_at_risk=exposure_at_risk, exposure_currency=exposure_currency,
                exposure_basis=exposure_basis, evidence_confidence_score=inp.get("evidence_confidence_score"),
                agent5_risk_score=inp.get("risk_score"), agent5_snapshot_id=inp["snapshot_id"],
                linked_event_ids=c.get("linked_event_ids") or [], linked_evidence_ids=c.get("linked_evidence_ids") or [],
                linked_facility_ids=c.get("linked_facility_ids") or [],
                recommended_action_ids=[a.get("action_id") for a in actions], recommended_actions=actions,
                escalation_level=0, reopened_count=0, created_by=actor or "agent6",
                created_at=now, updated_at=now,
            )
            db.add(alert)
            db.flush()
            _log_event(db, alert, "ALERT_CREATED", None, "NEW",
                       f"Alert created by rule '{rule.name}' ({rule.rule_type}). {c.get('trigger_subject') or ''}".strip(), actor or "agent6", now)
            created.append(alert)
    db.commit()

    # correlation: active alerts of the same entity are correlated to each other (same correlation group).
    active = db.query(A6Alert).filter(A6Alert.entity_id == entity_id, A6Alert.status.in_(OPEN_STATUSES)).order_by(A6Alert.id).all()
    active_ids = {a.alert_id for a in active}
    for a in active:
        related = [x for x in [y.alert_id for y in active] if x != a.alert_id]
        a.correlation_group_id = f"corr-{entity_id}"
        if (a.related_alert_ids or []) != related:
            a.related_alert_ids = related
            a.updated_at = core.now_utc()
    # close-out correlation for non-active alerts that relate to still-active alerts: keep their recorded related ids but drop closed ids.
    if any(a.related_alert_ids for a in active):
        db.commit()
    else:
        db.commit()

    return {
        "entity_id": entity_id, "entity_label": label, "impact_id": imp.impact_id, "snapshot_id": inp["snapshot_id"],
        "exposure_at_risk": exposure_at_risk, "exposure_currency": exposure_currency, "exposure_basis": exposure_basis,
        "scenario_id": scenario.scenario_id if scenario else None,
        "rules_evaluated": [{"rule_id": r["rule_id"], "name": r["name"], "rule_type": r["rule_type"], "fired": r["fired"], "note": r.get("note")} for r in rule_results],
        "created": [alert_summary_dict(a, label) for a in created],
        "created_count": len(created), "skipped_duplicates": skipped,
        "early_warning_signals": signals,
        "rules_version": core.METHODOLOGY_ALERTS,
        "note": "Alerts are created only by enabled rules firing on a recorded Agent 6 impact assessment and recorded exposure. Duplicate active alerts for the same rule subject are skipped.",
    }


# ---------------------------------------------------------------------------------------------
# Reads, lifecycle transitions, escalation
# ---------------------------------------------------------------------------------------------
def list_alerts(db: Session, entity_id: str | None = None, status: str | None = None, severity: str | None = None,
                priority: str | None = None, q: str | None = None, limit: int = 200) -> dict:
    query = db.query(A6Alert)
    if entity_id:
        query = query.filter(A6Alert.entity_id == entity_id)
    if status:
        s = status.upper()
        if s not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        query = query.filter(A6Alert.status == s)
    if severity:
        s = severity.upper()
        if s not in SEVERITIES:
            raise ValueError(f"severity must be one of {SEVERITIES}")
        query = query.filter(A6Alert.severity == s)
    if priority:
        p = priority.upper()
        if p not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}")
        query = query.filter(A6Alert.priority == p)
    rows = query.order_by(A6Alert.id.desc()).limit(limit).all()
    if q:
        ql = q.strip().lower()
        rows = [r for r in rows if ql in (r.title or "").lower() or ql in r.entity_id.lower() or ql in (r.summary or "").lower() or ql in r.alert_id.lower()]
    items = [alert_dict(db, r) for r in rows]
    return {"items": items, "total": len(items), "statuses": STATUSES, "severities": SEVERITIES, "priorities": PRIORITIES,
            "note": "All alerts are stored Agent 6 records; no alerts are fabricated."}


def get_alert(db: Session, alert_id: str) -> dict:
    a = db.query(A6Alert).filter(A6Alert.alert_id == alert_id).first()
    if a is None:
        raise LookupError(f"alert not found: {alert_id}")
    return alert_dict(db, a, detail=True)


def alert_history(db: Session, alert_id: str) -> dict:
    a = db.query(A6Alert).filter(A6Alert.alert_id == alert_id).first()
    if a is None:
        raise LookupError(f"alert not found: {alert_id}")
    events = db.query(A6AlertEvent).filter(A6AlertEvent.alert_id == alert_id).order_by(A6AlertEvent.id).all()
    return {"alert_id": alert_id, "entity_id": a.entity_id, "status": a.status, "events": [event_dict(e) for e in events],
            "resolution": {"resolution_summary": a.resolution_summary, "resolution_outcome": a.resolution_outcome,
                           "resolved_by": a.resolved_by, "resolved_at": core.iso(a.resolved_at),
                           "closed_by": a.closed_by, "closed_at": core.iso(a.closed_at)}}


_TRANSITIONS = {
    "ACKNOWLEDGE": ({"NEW"}, "ACKNOWLEDGED", "ACKNOWLEDGED"),
    "START_INVESTIGATION": ({"NEW", "ACKNOWLEDGED", "ACTION_REQUIRED"}, "INVESTIGATION_IN_PROGRESS", "INVESTIGATION_STARTED"),
    "REQUIRE_ACTION": ({"INVESTIGATION_IN_PROGRESS"}, "ACTION_REQUIRED", "ACTION_REQUIRED"),
    "RESOLVE": ({"ACKNOWLEDGED", "INVESTIGATION_IN_PROGRESS", "ACTION_REQUIRED"}, "RESOLVED", "RESOLVED"),
    "CLOSE": ({"RESOLVED"}, "CLOSED", "CLOSED"),
    "REOPEN": ({"RESOLVED", "CLOSED"}, "INVESTIGATION_IN_PROGRESS", "REOPENED"),
}


def transition_alert(db: Session, alert_id: str, action: str, *, note: str | None = None, actor: str | None = None,
                     resolution_summary: str | None = None, resolution_outcome: str | None = None) -> dict:
    a = db.query(A6Alert).filter(A6Alert.alert_id == alert_id).first()
    if a is None:
        raise LookupError(f"alert not found: {alert_id}")
    act = str(action or "").strip().upper()
    if act not in _TRANSITIONS:
        raise ValueError(f"action must be one of {list(_TRANSITIONS)}")
    allowed, to_status, event_type = _TRANSITIONS[act]
    if a.status not in allowed:
        raise RuntimeError(f"invalid alert transition: {a.status} → {act} (allowed from {sorted(allowed)})")
    now = core.now_utc()
    note = (note or "").strip() or None
    if act == "RESOLVE":
        rs = (resolution_summary or "").strip()
        if not rs:
            raise ValueError("resolution_summary is required to resolve an alert")
        if resolution_outcome is not None:
            ro = str(resolution_outcome).upper()
            if ro not in RESOLUTION_OUTCOMES:
                raise ValueError(f"resolution_outcome must be one of {RESOLUTION_OUTCOMES}")
        else:
            ro = None
        a.resolution_summary = rs
        a.resolution_outcome = ro
        a.resolved_by = actor or "unknown"
        a.resolved_at = now
        note = note or rs
    elif act == "CLOSE":
        a.closed_by = actor or "unknown"
        a.closed_at = now
    elif act == "ACKNOWLEDGE":
        a.acknowledged_at = now
    elif act == "REOPEN":
        if not note:
            raise ValueError("a reason (note) is required to reopen an alert")
        a.reopened_count = (a.reopened_count or 0) + 1
        a.resolved_at = None
        a.closed_at = None
        a.resolution_summary = None
        a.resolution_outcome = None
        a.resolved_by = None
        a.closed_by = None
    from_status = a.status
    a.status = to_status
    a.updated_at = now
    _log_event(db, a, event_type, from_status, to_status, note, actor or "unknown", now)
    db.commit()
    db.refresh(a)
    return alert_dict(db, a, detail=True)


def escalate_alert(db: Session, alert_id: str, reason: str, actor: str | None = None) -> dict:
    a = db.query(A6Alert).filter(A6Alert.alert_id == alert_id).first()
    if a is None:
        raise LookupError(f"alert not found: {alert_id}")
    r = (reason or "").strip()
    if not r:
        raise ValueError("escalation reason is required")
    if a.status in ("RESOLVED", "CLOSED"):
        raise RuntimeError(f"cannot escalate an alert in status {a.status}")
    now = core.now_utc()
    a.escalation_level = (a.escalation_level or 0) + 1
    a.escalation_reason = r
    a.escalated_at = now
    a.updated_at = now
    _log_event(db, a, "ESCALATED", a.status, a.status, r, actor or "unknown", now)
    db.commit()
    db.refresh(a)
    return alert_dict(db, a, detail=True)
