"""Agent 6 — Impact & Alert: rule evaluation and alert creation (triggered by real pipeline results)."""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from app.models.monitoring_entities import Alert, AlertRule
from app.agents.agent5.services.dimensions import dimension_name

DEFAULT_RULES = [
    {"rule_id": "rule-new-verified", "name": "New verified event", "rule_type": "new_verified_event", "threshold": None},
    {"rule_id": "rule-score-up", "name": "Risk score increase", "rule_type": "score_increase", "threshold": 10.0},
    {"rule_id": "rule-dim-high", "name": "High dimension score", "rule_type": "dimension_threshold", "threshold": 70.0},
]
HIGH_RISK_DIMENSIONS = {"cyber_network_risk", "legal_regulatory_risk", "financial_risk"}


def ensure_default_rules(db: Session) -> None:
    if db.query(AlertRule).count() == 0:
        for r in DEFAULT_RULES:
            db.add(AlertRule(rule_id=r["rule_id"], name=r["name"], rule_type=r["rule_type"], threshold=r["threshold"], enabled=True))
        db.commit()


def _dim_label(dim_id: str | None) -> str:
    try:
        return dimension_name(dim_id) if dim_id else "Unclassified"
    except KeyError:
        return "Unclassified"


def _create(db: Session, *, entity_id: str, rule_id: str, priority: str, title: str, message: str,
            impact_analysis: str, recommended_actions: list, event_ids: list, evidence_ids: list) -> dict:
    alert = Alert(
        alert_id="alert-" + uuid.uuid4().hex[:12], entity_id=entity_id, rule_id=rule_id, priority=priority,
        title=title[:400], message=message, impact_analysis=impact_analysis,
        recommended_actions=recommended_actions, status="unread",
        related_event_ids=event_ids, related_evidence_ids=evidence_ids,
    )
    db.add(alert)
    return {
        "alert_id": alert.alert_id, "priority": priority, "title": alert.title, "status": "unread",
        "rule_id": rule_id, "related_event_ids": event_ids, "related_evidence_ids": evidence_ids,
    }


def evaluate_alerts(db: Session, entity_id: str, assessment, new_events: list[dict], new_evidence: list[dict], previous_score) -> list[dict]:
    ensure_default_rules(db)
    rules = db.query(AlertRule).filter(AlertRule.enabled == True).all()  # noqa: E712
    existing_titles = {a.title for a in db.query(Alert).filter(Alert.entity_id == entity_id).all()}
    evidence_by_event: dict[str, list[str]] = {}
    for e in new_evidence:
        evidence_by_event.setdefault(e["event_id"], []).append(e["evidence_id"])
    report = assessment.report if isinstance(assessment.report, dict) else {}
    created: list[dict] = []

    for rule in rules:
        if rule.rule_type == "new_verified_event":
            for ev in new_events:
                if ev.get("verification_status") != "verified":
                    continue
                dim = ev.get("dimension_id")
                label = _dim_label(dim)
                title = f"New verified event: {ev['event_type'].replace('_', ' ')} — {label}"
                if title in existing_titles:
                    continue
                priority = "HIGH" if dim in HIGH_RISK_DIMENSIONS else "MEDIUM"
                created.append(_create(
                    db, entity_id=entity_id, rule_id=rule.rule_id, priority=priority, title=title,
                    message=f"A verified '{ev['event_type'].replace('_', ' ')}' event was detected for {entity_id} and classified to {label}.",
                    impact_analysis=f"{label} risk is affected by a verified event corroborated by independent sources.",
                    recommended_actions=["Review the related evidence and confirm the event.", "Escalate to the risk committee if confirmed.", "Monitor for follow-up coverage."],
                    event_ids=[ev["event_id"]], evidence_ids=evidence_by_event.get(ev["event_id"], []),
                ))
                existing_titles.add(title)

        elif rule.rule_type == "score_increase":
            threshold = rule.threshold if rule.threshold is not None else 0.0
            if previous_score is not None and assessment.risk_score is not None and (assessment.risk_score - previous_score) >= threshold:
                delta = round(assessment.risk_score - previous_score, 2)
                title = f"Risk score increased by {delta}"
                if title in existing_titles:
                    continue
                priority = "HIGH" if delta >= 15 else "MEDIUM"
                actions = list(report.get("recommended_attention", [])) or ["Review the new risk drivers."]
                created.append(_create(
                    db, entity_id=entity_id, rule_id=rule.rule_id, priority=priority, title=title,
                    message=f"Corporate risk score moved from {previous_score} to {assessment.risk_score} (delta {delta}).",
                    impact_analysis="The monitored event/evidence update raised the assessed corporate risk score.",
                    recommended_actions=actions,
                    event_ids=[ev["event_id"] for ev in new_events], evidence_ids=[e["evidence_id"] for e in new_evidence],
                ))
                existing_titles.add(title)

        elif rule.rule_type == "dimension_threshold":
            threshold = rule.threshold if rule.threshold is not None else 70.0
            for d in assessment.dimension_scores:
                if d.score is not None and d.score >= threshold:
                    title = f"High dimension score: {d.dimension_name} ({round(d.score)}/100)"
                    if title in existing_titles:
                        continue
                    priority = "HIGH" if d.score >= 80 else "MEDIUM"
                    created.append(_create(
                        db, entity_id=entity_id, rule_id=rule.rule_id, priority=priority, title=title,
                        message=f"{d.dimension_name} reached {round(d.score)}/100 (threshold {threshold}).",
                        impact_analysis=f"Sustained {d.dimension_name} exposure may affect the bank's counterparty exposure.",
                        recommended_actions=["Review the events driving this dimension.", "Confirm exposure limits."],
                        event_ids=[ev["event_id"] for ev in new_events if ev.get("dimension_id") == d.dimension_id],
                        evidence_ids=[e["evidence_id"] for e in new_evidence],
                    ))
                    existing_titles.add(title)

    db.commit()
    return created
