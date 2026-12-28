"""Agent 6 — Alert Operations Dashboard (Module 7) and entity overview.

Every metric is computed from stored Agent 6 records (and recorded Agent 5 inputs where referenced).
Derived calculations (response times, exposure sums, overdue status) are explicitly labelled.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Session

from app.agents.agent6.models import (
    A6Alert,
    A6AlertEvent,
    A6AlertRule,
    A6ExposureScenario,
    A6ImpactAssessment,
    A6InvestigationCase,
    A6BankingRelationship,
    A6CreditFacility,
)
from app.agents.agent6.services import core
from app.agents.agent6.services import operations as operations_mod
from app.agents.agent6.services import alerts as alerts_mod
from app.agents.agent6.services import cases as cases_mod


def _mean(vals: list[float]) -> float | None:
    return round(sum(vals) / len(vals), 2) if vals else None


def entities_overview(db: Session) -> dict:
    items = []
    for eid in core.entity_ids(db):
        snap = core.latest_snapshot(db, eid)
        exp = core.exposure_context(db, eid)
        imp = db.query(A6ImpactAssessment).filter(A6ImpactAssessment.entity_id == eid).order_by(A6ImpactAssessment.id.desc()).first()
        alerts = db.query(A6Alert).filter(A6Alert.entity_id == eid).all()
        open_alerts = [a for a in alerts if a.status in alerts_mod.OPEN_STATUSES]
        cases = db.query(A6InvestigationCase).filter(A6InvestigationCase.entity_id == eid).all()
        open_cases = [c for c in cases if c.status in cases_mod.OPEN_CASE_STATUSES]
        overdue = sum(1 for c in open_cases if c.due_date is not None and c.due_date < core.now_utc().date())
        items.append({
            "entity_id": eid, "entity_label": core.entity_label(db, eid), "data_nature": core.data_nature(eid),
            "latest_agent5": {
                "snapshot_id": snap.snapshot_id if snap else None, "risk_score": snap.risk_score if snap else None,
                "risk_level": snap.risk_level if snap else None, "created_at": core.iso(snap.created_at) if snap else None,
            } if snap else None,
            "has_relationship_profile": exp["relationship"] is not None,
            "facilities": len(exp["facilities"]), "transaction_relationships": len(exp["transaction_relationships"]),
            "actual_outstanding_exposure": exp["exposure"].get("actual_outstanding_exposure"),
            "exposure_currency": (exp["exposure"].get("currencies") or [None])[0],
            "exposure_completeness_score": exp["completeness"].get("score"),
            "latest_impact": {
                "impact_id": imp.impact_id, "overall_impact_level": imp.overall_impact_level,
                "overall_confidence": imp.overall_confidence, "overall_time_horizon": imp.overall_time_horizon,
                "created_at": core.iso(imp.created_at),
            } if imp else None,
            "alerts_total": len(alerts), "alerts_open": len(open_alerts),
            "open_by_severity": {s: sum(1 for a in open_alerts if a.severity == s) for s in alerts_mod.SEVERITIES},
            "cases_open": len(open_cases), "cases_overdue": overdue, "cases_total": len(cases),
        })
    return {"items": items, "total": len(items),
            "note": "Entities known to Agent 5 (assessment snapshots) and/or Agent 6 banking records. Banking exposure values are None when not recorded."}


def dashboard(db: Session, entity_id: str | None = None, range_key: str | None = "30d", start_date: str | None = None, end_date: str | None = None, now: datetime | None = None) -> dict:
    alerts_mod.ensure_default_rules(db)
    aq = db.query(A6Alert)
    cq = db.query(A6InvestigationCase)
    iq = db.query(A6ImpactAssessment)
    sq = db.query(A6ExposureScenario)
    eq = db.query(A6AlertEvent)
    if entity_id:
        aq = aq.filter(A6Alert.entity_id == entity_id)
        cq = cq.filter(A6InvestigationCase.entity_id == entity_id)
        iq = iq.filter(A6ImpactAssessment.entity_id == entity_id)
        sq = sq.filter(A6ExposureScenario.entity_id == entity_id)
        eq = eq.filter(A6AlertEvent.entity_id == entity_id)
    alerts = aq.order_by(A6Alert.id.desc()).all()
    cases_rows = cq.all()
    impacts = iq.order_by(A6ImpactAssessment.id.desc()).all()
    scenarios = sq.all()
    now = alerts_mod.aware(now) if now is not None else core.now_utc()
    today = now.date()
    # A6-01 Alert Operations Intelligence: derived metrics for the selected UTC analysis period.
    # Validation errors (invalid range/date) raise ValueError and are mapped to HTTP 422 by the route.
    operations = operations_mod.build_operations(db, alerts, now=now, range_key=range_key, start_date=start_date, end_date=end_date)

    by_status = {s: 0 for s in alerts_mod.STATUSES}
    for a in alerts:
        by_status[a.status] = by_status.get(a.status, 0) + 1
    open_alerts = [a for a in alerts if a.status in alerts_mod.OPEN_STATUSES]
    open_by_severity = {s: 0 for s in alerts_mod.SEVERITIES}
    open_by_priority = {p: 0 for p in alerts_mod.PRIORITIES}
    for a in open_alerts:
        open_by_severity[a.severity] = open_by_severity.get(a.severity, 0) + 1
        open_by_priority[a.priority] = open_by_priority.get(a.priority, 0) + 1

    ack_hours = [alerts_mod.hours_between(a.created_at, a.acknowledged_at) for a in alerts if a.acknowledged_at is not None]
    res_hours = [alerts_mod.hours_between(a.created_at, a.resolved_at) for a in alerts if a.resolved_at is not None]
    ack_hours = [x for x in ack_hours if x is not None]
    res_hours = [x for x in res_hours if x is not None]

    escalation_required = 0
    for a in open_alerts:
        d = alerts_mod.alert_dict(db, a)
        if d["escalation_required"]:
            escalation_required += 1

    resolution_records = []
    for a in sorted([x for x in alerts if x.resolved_at is not None or x.status in ("RESOLVED", "CLOSED")], key=lambda x: x.id, reverse=True)[:25]:
        resolution_records.append({
            "alert_id": a.alert_id, "entity_id": a.entity_id, "entity_label": core.entity_label(db, a.entity_id),
            "title": a.title, "severity": a.severity, "priority": a.priority, "status": a.status,
            "resolution_summary": a.resolution_summary, "resolution_outcome": a.resolution_outcome,
            "resolved_by": a.resolved_by, "resolved_at": core.iso(a.resolved_at),
            "closed_by": a.closed_by, "closed_at": core.iso(a.closed_at),
            "resolution_hours": alerts_mod.hours_between(a.created_at, a.resolved_at),
            "reopened_count": a.reopened_count or 0,
        })

    # ---- exposure by customer / industry (recorded exposure + open-alert exposure at risk) ----
    entity_scope = [entity_id] if entity_id else core.entity_ids(db)
    customer_rows: list[dict] = []
    for eid in entity_scope:
        open_for = [a for a in open_alerts if a.entity_id == eid]
        exp_ctx = core.exposure_context(db, eid)
        rel = exp_ctx.get("relationship") or {}
        has_bank = exp_ctx["relationship"] is not None or len(exp_ctx["facilities"]) > 0 or len(exp_ctx["transaction_relationships"]) > 0
        if not open_for and not has_bank:
            continue
        actual = exp_ctx["exposure"].get("actual_outstanding_exposure")
        cur = (exp_ctx["exposure"].get("currencies") or [None])[0]
        with_exp = [a for a in open_for if a.exposure_at_risk is not None]
        alert_currencies = sorted({(a.exposure_currency or "UNSPECIFIED") for a in with_exp})
        # Customer-level exposure at risk = the largest recorded alert exposure_at_risk (not a sum: several
        # alerts of the same customer can reference the same recorded exposure). Counted once per customer.
        at_risk = None
        if with_exp and (len(alert_currencies) == 1) and (cur is None or alert_currencies[0] == cur):
            at_risk = round(max(float(a.exposure_at_risk) for a in with_exp), 2)
        customer_rows.append({
            "entity_id": eid, "customer_name": exp_ctx["entity_label"], "data_nature": exp_ctx["data_nature"],
            "industry": rel.get("industry"), "industry_basis": "recorded relationship profile" if rel.get("industry") else "not recorded — unclassified",
            "currency": cur, "open_alerts": len(open_for),
            "exposure_at_risk": at_risk, "alerts_with_exposure": len(with_exp), "alerts_without_exposure": len(open_for) - len(with_exp),
            "actual_outstanding_exposure": actual, "exposure_recorded": exp_ctx["exposure"]["basis"] == "RECORDED_FACILITY_DATA",
            "exposure_completeness_score": exp_ctx["completeness"].get("score"),
            "basis": "Actual outstanding exposure is recorded facility data (None if not recorded). Exposure at risk is DERIVED: the largest recorded alert exposure_at_risk for the customer (not summed across alerts).",
        })
    customer_rows.sort(key=lambda x: (-(x["exposure_at_risk"] or 0), -(x["actual_outstanding_exposure"] or 0), x["entity_id"]))

    # ---- exposure by priority: each customer's exposure at risk is counted once under its highest open-alert priority ----
    prio_index = {p: i for i, p in enumerate(alerts_mod.PRIORITIES)}
    highest_priority: dict[str, str] = {}
    for a in open_alerts:
        cur_p = highest_priority.get(a.entity_id)
        if cur_p is None or prio_index.get(a.priority, 99) < prio_index.get(cur_p, 99):
            highest_priority[a.entity_id] = a.priority
    by_priority: list[dict] = []
    for prio in alerts_mod.PRIORITIES:
        group = [a for a in open_alerts if a.priority == prio]
        if not group:
            continue
        assigned = [r for r in customer_rows if highest_priority.get(r["entity_id"]) == prio and r["exposure_at_risk"] is not None]
        group_currencies = sorted({(r["currency"] or "UNSPECIFIED") for r in assigned})
        base = {
            "priority": prio, "priority_label": alerts_mod.PRIORITY_LABELS[prio], "open_alerts": len(group),
            "alerts_with_exposure": sum(1 for a in group if a.exposure_at_risk is not None),
            "alerts_without_exposure": sum(1 for a in group if a.exposure_at_risk is None),
            "basis": "DERIVED: each customer's exposure at risk (largest recorded alert exposure_at_risk) is counted once under its highest open-alert priority; open_alerts counts every open alert at the priority.",
        }
        if not group_currencies:
            by_priority.append({**base, "currency": None, "customers_assigned": 0, "exposure_at_risk": None})
        for cur in group_currencies:
            rows = [r for r in assigned if (r["currency"] or "UNSPECIFIED") == cur]
            by_priority.append({**base, "currency": None if cur == "UNSPECIFIED" else cur, "customers_assigned": len(rows),
                                "exposure_at_risk": round(sum(float(r["exposure_at_risk"]) for r in rows), 2)})

    # by industry (group by industry + currency; never mix currencies)
    ind_groups: dict[tuple[str, str | None], dict] = {}
    for row in customer_rows:
        ind = row["industry"] or "UNCLASSIFIED"
        key = (ind, row["currency"])
        slot = ind_groups.setdefault(key, {"industry": ind, "industry_basis": "recorded relationship profile" if row["industry"] else "unclassified — industry not recorded",
                                           "currency": row["currency"], "customers": 0, "open_alerts": 0,
                                           "actual_outstanding_exposure": 0.0, "has_actual": False,
                                           "exposure_at_risk": 0.0, "has_at_risk": False})
        slot["customers"] += 1
        slot["open_alerts"] += row["open_alerts"]
        if row["actual_outstanding_exposure"] is not None:
            slot["actual_outstanding_exposure"] += float(row["actual_outstanding_exposure"]); slot["has_actual"] = True
        if row["exposure_at_risk"] is not None:
            slot["exposure_at_risk"] += float(row["exposure_at_risk"]); slot["has_at_risk"] = True
    exposure_by_industry = []
    for slot in sorted(ind_groups.values(), key=lambda x: (-(x["exposure_at_risk"] if x["has_at_risk"] else 0), x["industry"])):
        exposure_by_industry.append({
            "industry": slot["industry"], "industry_basis": slot["industry_basis"], "currency": slot["currency"],
            "customers": slot["customers"], "open_alerts": slot["open_alerts"],
            "actual_outstanding_exposure": round(slot["actual_outstanding_exposure"], 2) if slot["has_actual"] else None,
            "exposure_at_risk": round(slot["exposure_at_risk"], 2) if slot["has_at_risk"] else None,
        })

    # ---- investigations ----
    case_dicts = [cases_mod.case_dict(db, c) for c in cases_rows]
    case_by_status = {s: 0 for s in cases_mod.CASE_STATUSES}
    for c in case_dicts:
        case_by_status[c["status"]] = case_by_status.get(c["status"], 0) + 1
    overdue_cases = [c for c in case_dicts if c["is_overdue"]]
    overdue_cases.sort(key=lambda x: x["due_date"] or "")
    completion_hours = [c["completion_hours"] for c in case_dicts if c.get("completion_hours") is not None]

    # ---- impacts ----
    latest_by_entity: dict[str, str] = {}
    for imp in impacts:  # ordered newest first
        if imp.entity_id not in latest_by_entity:
            latest_by_entity[imp.entity_id] = imp.overall_impact_level
    latest_by_level = {l: 0 for l in impact_mod_levels()}
    for lvl in latest_by_entity.values():
        latest_by_level[lvl] = latest_by_level.get(lvl, 0) + 1

    event_rows = eq.order_by(A6AlertEvent.id.desc()).limit(25).all()
    recent_events = []
    for e in event_rows:
        d = alerts_mod.event_dict(e)
        d["entity_label"] = core.entity_label(db, e.entity_id)
        recent_events.append(d)

    empty = len(alerts) == 0 and len(cases_rows) == 0 and len(impacts) == 0
    return {
        "entity_id": entity_id, "empty": empty,
        "alerts": {
            "total": len(alerts), "open": len(open_alerts),
            "by_status": by_status,
            "open_by_severity": open_by_severity, "open_by_priority": open_by_priority,
            "escalation_required": escalation_required,
            "avg_acknowledgement_hours": _mean(ack_hours),
            "avg_resolution_hours": _mean(res_hours),
            "acknowledged_count": len(ack_hours), "resolved_count": len(res_hours),
            "response_time_basis": "DERIVED: mean (acknowledged_at − created_at) and (resolved_at − created_at) over stored alert timestamps; null when no such record exists.",
            "resolution_records": resolution_records,
        },
        "exposure": {
            "by_priority": by_priority,
            "by_customer": customer_rows,
            "by_industry": exposure_by_industry,
            "basis": "Customer exposure at risk is DERIVED from recorded alert exposure_at_risk (largest value per customer, not summed across alerts); actual outstanding exposure is recorded facility data. Nothing is fabricated; missing exposure is shown as null.",
        },
        "investigations": {
            "total_cases": len(case_dicts), "open_cases": sum(1 for c in case_dicts if c["status"] in cases_mod.OPEN_CASE_STATUSES),
            "completed_cases": case_by_status.get("COMPLETED", 0), "status_counts": case_by_status,
            "overdue_cases": len(overdue_cases),
            "overdue_tasks": [{
                "case_id": c["case_id"], "alert_id": c["alert_id"], "entity_id": c["entity_id"], "entity_label": c["entity_label"],
                "title": c["title"], "status": c["status"], "priority": c["priority"], "assigned_to": c["assigned_to"],
                "due_date": c["due_date"], "days_overdue": (today - core.parse_date(c["due_date"])).days if c["due_date"] else None,
            } for c in overdue_cases],
            "avg_completion_hours": _mean(completion_hours),
            "completion_time_basis": "DERIVED: mean (completed_at − created_at) over completed investigation cases; null when none are completed.",
        },
        "impact": {
            "impact_assessments": len(impacts), "latest_by_level": latest_by_level,
            "entities_with_impact": len(latest_by_entity), "scenarios": len(scenarios),
        },
        "operations": operations,
        "recent_events": recent_events,
        "rules_total": db.query(A6AlertRule).count(),
        "generated_at": core.iso(now),
        "data_basis": "All counts and averages are computed from stored Agent 6 records (a6_alerts, a6_alert_events, a6_investigation_cases, a6_impact_assessments, a6_exposure_scenarios) and recorded banking data. Exposure sums and response times are DERIVED and labelled; no KPI is fabricated.",
    }


def impact_mod_levels() -> list[str]:
    return ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"]
