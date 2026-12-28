"""Orchestrator executor — dynamic plan execution, autonomous remediation, human-in-the-loop pause/resume.

The executor is deterministic code: it calls the granular Agent 1..6 functions, records a real
ExecutionStep for every call, raises HumanReview rows when the flow needs a person, and builds a
final intelligence report from the actual assessment/events/evidence/alerts.
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.agents.agent5.models.corporate_entities import CorporateRiskEvent, Evidence
from app.models.monitoring_entities import MonitorDocument
from app.models.orchestrator_entities import ExecutionStep, HumanReview, OrchestrationTask, RiskCase
from app.services.monitoring import pipeline
from app.services.orchestrator import external_agents

MAX_ROUNDS = 2
MAX_AGENT_CALLS = 12
HIGH_RISK_DIMENSIONS = {"cyber_network_risk", "legal_regulatory_risk", "financial_risk"}
HIGH_RISK_ALERT_PRIORITIES = {"HIGH"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _short(d: dict | None, limit: int = 400) -> str:
    s = str(d)
    return s if len(s) <= limit else s[:limit] + "…"


# --- Agent 1-4 dispatch (internal legacy pipeline vs external gateway) ------
def _collect(db: Session, target, state: dict, fetch_fn=None):
    if external_agents.is_external_mode():
        return external_agents.collect(db, target, state)
    return pipeline.agent1_collect(db, target, fetch_fn)


def _match(db: Session, target, state: dict, docs):
    if external_agents.is_external_mode():
        return external_agents.match(db, target, state, docs)
    return pipeline.agent2_match(db, target, docs)


def _detect(db: Session, target, state: dict, docs, task_id: str | None = None):
    if external_agents.is_external_mode():
        return external_agents.detect(db, target, state, docs, task_id=task_id)
    return pipeline.agent3_detect(db, target, docs)


def _verify(db: Session, target, state: dict, rows, dicts):
    if external_agents.is_external_mode():
        return external_agents.verify(db, target, rows, dicts, stats=state)
    return pipeline.agent4_verify(db, target, rows, dicts)


# --- Human review helpers ---------------------------------------------------
def ensure_review(db: Session, *, task_id: str | None, entity_id: str | None, review_type: str,
                  ref_id: str | None, title: str, detail: str) -> HumanReview:
    """Create a pending review, or return the existing pending one for the same (type, ref)."""
    q = db.query(HumanReview).filter(HumanReview.review_type == review_type, HumanReview.status == "pending")
    existing = q.filter(HumanReview.ref_id == ref_id).first() if ref_id else None
    if existing:
        return existing
    r = HumanReview(
        review_id="rev-" + uuid.uuid4().hex[:10], task_id=task_id, entity_id=entity_id,
        review_type=review_type, ref_id=ref_id, title=title[:400], detail=detail, status="pending",
    )
    db.add(r)
    db.flush()
    return r


# --- Trace helpers ----------------------------------------------------------
def add_step(db: Session, *, task_id: str, idx: int, agent: str, action: str, reason: str,
             input_summary: dict | None, output_summary: dict | None, status: str, duration_ms: float,
             data_sources: list | None = None, triggered_next: bool = False, needs_human: bool = False) -> ExecutionStep:
    step = ExecutionStep(
        task_id=task_id, step_index=idx, agent=agent, action=action, reason=reason,
        input_summary=input_summary or {}, output_summary=output_summary or {},
        status=status, duration_ms=round(duration_ms, 2), data_sources=list(data_sources or []),
        triggered_next=triggered_next, needs_human=needs_human,
    )
    db.add(step)
    db.flush()
    return step


# --- Risk case helper -------------------------------------------------------
def create_case_from_alerts(db: Session, task: OrchestrationTask, target, assessment, state: dict) -> list[RiskCase]:
    alerts = state.get("alerts") or []
    if not alerts or assessment is None:
        return []
    existing_alert_ids = {a for c in db.query(RiskCase).all() for a in (c.alert_ids or [])}
    new_alerts = [a for a in alerts if a["alert_id"] not in existing_alert_ids]
    if not new_alerts:
        return []
    priority_rank = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    priority = max((a.get("priority", "LOW") for a in new_alerts), key=lambda p: priority_rank.get(p, 0))
    event_ids = []
    for a in new_alerts:
        for eid in a.get("related_event_ids") or []:
            if eid not in event_ids:
                event_ids.append(eid)
    evidence_ids = []
    for a in new_alerts:
        for eid in a.get("related_evidence_ids") or []:
            if eid not in evidence_ids:
                evidence_ids.append(eid)
    dim_of_event = {e["event_id"]: e.get("dimension_id") for e in state.get("new_event_dicts") or []}
    categories = [dim_of_event.get(e) for e in event_ids if dim_of_event.get(e)]
    # fall back to the highest-scoring dimension when the alert is score-based only
    if not categories:
        scored = [(d.score, d.dimension_id) for d in assessment.dimension_scores if d.score is not None]
        if scored:
            categories = [max(scored)[1]]
    case = RiskCase(
        case_id="case-" + uuid.uuid4().hex[:10], entity_id=target.entity_id,
        title=f"Risk case: {target.company_name} — {new_alerts[0]['title']}"[:400],
        risk_category=categories[0] if categories else None, priority=priority, status="open",
        triggering_event_ids=event_ids, evidence_ids=evidence_ids,
        alert_ids=[a["alert_id"] for a in new_alerts], assessment_id=getattr(assessment, "assessment_id", None),
        notes=[{"text": f"Auto-created by orchestrator task {task.task_id} from {len(new_alerts)} alert(s).", "at": _now().isoformat()}],
    )
    db.add(case)
    db.flush()
    return [case]


# --- Final intelligence report ---------------------------------------------
def synthesize_report(target, task: OrchestrationTask, state: dict, cases: list[RiskCase]) -> dict:
    assessment = state.get("assessment")
    events = state.get("new_event_dicts") or []
    evidence = state.get("new_evidence_dicts") or []
    alerts = state.get("alerts") or []
    sources = state.get("sources") or []
    assess_report = assessment.report if assessment is not None and isinstance(assessment.report, dict) else {}

    dim_rows = []
    if assessment is not None:
        dim_rows = [
            {"dimension_id": d.dimension_id, "dimension_name": d.dimension_name, "score": d.score,
             "weighted_contribution": d.weighted_contribution}
            for d in assessment.dimension_scores
        ]

    ok_sources = sum(1 for s in sources if s["status"] == "ok")
    score_txt = f"{assessment.risk_score}" if assessment is not None and assessment.risk_score is not None else "unavailable"
    docs_fetched = len(state.get("new_docs") or []) or state.get("prev_documents_fetched", 0)
    docs_matched = len(state.get("matched_docs") or []) or state.get("prev_documents_matched", 0)
    summary = (
        f"Investigation '{task.goal}' for {target.company_name} ({target.entity_id}) — task type "
        f"{task.task_type}. {ok_sources}/{len(sources)} sources responded; {docs_fetched} new documents, "
        f"{docs_matched} matched, {len(events)} events, {len(evidence)} evidence items, "
        f"{len(alerts)} alerts, {len(cases)} case(s). Corporate risk score: {score_txt} "
        f"(risk level {assessment.risk_level if assessment is not None else 'PENDING_APPROVAL'}, completeness "
        f"{assessment.completeness_status if assessment is not None else 'EMPTY'})."
    )
    key_findings = []
    for e in events:
        key_findings.append(
            f"{e['event_type'].replace('_', ' ')} → {e.get('dimension_id')} "
            f"[evidence: {e.get('verification_status', 'pending')}; source: {e.get('source_name', 'n/a')}]"
        )
    if not key_findings:
        key_findings.append("No new risk events were detected from the collected documents in this run.")
    evidence_basis = [
        f"{e['evidence_id']} · {e.get('source_name')} · {e.get('verification_status')} · independent sources: "
        f"{', '.join(e.get('independent_sources') or []) or 'none'}"
        for e in evidence
    ]
    recommended = list(assess_report.get("recommended_attention") or [])
    for a in alerts:
        recommended.append(f"Alert [{a.get('priority')}] {a.get('title')}")
    limitations = list(assess_report.get("evidence_limitations") or [])
    limitations.extend([
        "Risk level thresholds and severity mapping are PENDING_APPROVAL; risk_level is reported as PENDING_APPROVAL.",
        "Monitoring-derived dimension scores are PROVISIONAL (verification-state points), not the approved severity mapping.",
        "Only enabled RSS feeds were consulted; absence of an event is not evidence of absence.",
    ])
    return {
        "executive_summary": summary,
        "key_findings": key_findings,
        "evidence_basis": evidence_basis,
        "risk_assessment": {
            "risk_score": assessment.risk_score if assessment is not None else None,
            "risk_level": assessment.risk_level if assessment is not None else "PENDING_APPROVAL",
            "completeness": assessment.completeness_status if assessment is not None else "EMPTY",
            "previous_score": state.get("previous_score"),
            "dimension_scores": dim_rows,
            "evidence_confidence": assessment.evidence_confidence.model_dump() if assessment is not None else None,
        },
        "alerts": alerts,
        "case_ids": [c.case_id for c in cases],
        "recommended_actions": recommended,
        "limitations": limitations,
        "sources_consulted": sources,
    }


# --- Plan step execution ----------------------------------------------------
def _run_step(db: Session, target, state: dict, action: str, fetch_fn=None, task_id: str | None = None) -> tuple[dict, str]:
    """Execute one plan action using the real Agent functions. Returns (output_summary, status)."""
    if action == "collect":
        sources, docs, rstatus = _collect(db, target, state, fetch_fn)
        state["sources"] = sources
        state["new_docs"] = docs
        out = {"sources": sources, "documents_fetched": len(docs), "collection_status": rstatus}
        if external_agents.is_external_mode():
            out["via"] = "external"
        if rstatus == "partial":
            out["note"] = "At least one source failed; the remaining sources were processed instead."
        elif rstatus == "failed":
            out["note"] = "All sources failed; no alternative source is available."
        return out, ("failed" if rstatus == "failed" else "success")

    if action == "match":
        matched = _match(db, target, state, state.get("new_docs") or [])
        state["matched_docs"] = matched
        out = {
            "documents_matched": len(matched),
            "matched": sum(1 for d in matched if d.match_status == "matched"),
            "needs_review": sum(1 for d in matched if d.match_status == "needs_review"),
            "documents": [{"document_id": d.document_id, "title": d.title[:140], "match_status": d.match_status, "confidence": d.match_confidence, "matched_on": d.matched_on} for d in matched[:10]],
        }
        if external_agents.is_external_mode():
            out["via"] = "external"
        return out, "success"

    if action == "detect":
        rows, dicts = _detect(db, target, state, state.get("matched_docs") or [], task_id=task_id)
        state["new_event_rows"] = rows
        state["new_event_dicts"] = dicts
        out = {"events_created": len(dicts), "events": [{"event_id": d["event_id"], "event_type": d["event_type"], "dimension_id": d["dimension_id"]} for d in dicts]}
        if external_agents.is_external_mode():
            out["via"] = "external"
        return out, "success"

    if action == "verify":
        state.pop("evidence_skipped_existing", None)
        ev = _verify(db, target, state, state.get("new_event_rows") or [], state.get("new_event_dicts") or [])
        state["new_evidence_dicts"] = ev
        skipped_existing = list(state.get("evidence_skipped_existing") or [])
        out = {"evidence_created": len(ev), "verified": sum(1 for e in ev if e["verification_status"] == "verified"),
               "partially_supported": sum(1 for e in ev if e["verification_status"] == "partially_supported"),
               "contradicted": sum(1 for e in ev if e["verification_status"] == "contradicted"),
               "evidence_skipped_existing": len(skipped_existing),
               "evidence": [{"evidence_id": e["evidence_id"], "event_id": e["event_id"], "verification_status": e["verification_status"], "source_name": e["source_name"]} for e in ev]}
        if external_agents.is_external_mode():
            out["via"] = "external"
        return out, "success"

    if action == "verify_existing":
        if external_agents.is_external_mode():
            pending_dicts, ev, skipped_legacy = external_agents.verify_existing(db, target)
            state["new_event_dicts"] = pending_dicts
            state["new_evidence_dicts"] = ev
            out = {"events_without_evidence": len(pending_dicts) + len(skipped_legacy),
                   "evidence_created": len(ev),
                   "verified": sum(1 for e in ev if e["verification_status"] == "verified"),
                   "contradicted": sum(1 for e in ev if e["verification_status"] == "contradicted"),
                   "skipped_legacy_rows": len(skipped_legacy),
                   "skipped_legacy_event_ids": [item["event_id"] for item in skipped_legacy],
                   "skipped_reason": (skipped_legacy[0]["reason"] if skipped_legacy else None),
                   "via": "external"}
            return out, "success"
        rows = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.entity_id == target.entity_id).all()
        row_ids = {r.event_id for r in rows}
        existing_ev = {e.event_id for e in db.query(Evidence).filter(Evidence.event_id.in_(list(row_ids))).all()} if row_ids else set()
        pending_rows = [r for r in rows if r.event_id not in existing_ev]
        pending_dicts = [{
            "event_id": r.event_id, "event_type": r.event_type, "dimension_id": r.dimension_id,
            "event_time": r.event_time.isoformat() if r.event_time else None, "title": r.description,
            "is_duplicate_report": bool(((r.structured_attributes or {}).get("monitoring") or {}).get("is_duplicate_report")),
            "source_name": ((r.structured_attributes or {}).get("monitoring") or {}).get("source_name"),
        } for r in pending_rows]
        ev = pipeline.agent4_verify(db, target, pending_rows, pending_dicts) if pending_rows else []
        state["new_event_dicts"] = pending_dicts
        state["new_evidence_dicts"] = ev
        out = {"events_without_evidence": len(pending_rows), "evidence_created": len(ev),
               "verified": sum(1 for e in ev if e["verification_status"] == "verified"),
               "contradicted": sum(1 for e in ev if e["verification_status"] == "contradicted")}
        return out, "success"

    if action == "assess":
        assessment, prev = pipeline.agent5_assess(db, target)
        state["assessment"] = assessment
        state["previous_score"] = prev
        out = {
            "risk_score": assessment.risk_score, "risk_level": assessment.risk_level, "previous_score": prev,
            "completeness": assessment.completeness_status,
            "dimension_scores": {d.dimension_id: d.score for d in assessment.dimension_scores},
        }
        return out, "success"

    if action == "alert":
        assessment = state.get("assessment")
        if assessment is None:
            return {"alerts_created": 0, "note": "No assessment available; alert evaluation skipped."}, "skipped"
        alerts = pipeline.agent6_alert(db, target, assessment, state.get("new_event_dicts") or [], state.get("new_evidence_dicts") or [], state.get("previous_score"))
        state["alerts"] = alerts
        out = {"alerts_created": len(alerts), "alerts": [{"alert_id": a["alert_id"], "priority": a["priority"], "title": a["title"]} for a in alerts]}
        return out, "success"

    return {"note": f"unknown action: {action}"}, "skipped"


# --- Dynamic follow-up decisions after each step ---------------------------
def _decide_followups(db: Session, task: OrchestrationTask, target, state: dict, action: str, out: dict, step_status: str) -> tuple[bool, bool]:
    """Return (triggered_next, needs_human) and record HumanReview rows when needed."""
    triggered_next = False
    needs_human = False

    if action == "match":
        matched = state.get("matched_docs") or []
        uncertain = [d for d in matched if d.match_status == "needs_review"]
        confirmed = [d for d in matched if d.match_status == "matched"]
        if uncertain and not confirmed and step_status == "success":
            needs_human = True
            out["human_review_requested"] = "entity_match"
            for d in uncertain[:3]:
                ensure_review(
                    db, task_id=task.task_id, entity_id=target.entity_id, review_type="entity_match", ref_id=d.document_id,
                    title=f"Entity match review: {d.title[:120]}",
                    detail=f"Document matched '{d.matched_on}' with confidence {d.match_confidence} but needs human confirmation for {target.company_name}. Confirm to treat this document as about {target.company_name}; reject or mark irrelevant to exclude it.",
                )

    elif action in ("verify", "verify_existing"):
        ev = state.get("new_evidence_dicts") or []
        contradicted = [e for e in ev if e["verification_status"] == "contradicted"]
        if contradicted:
            out["human_review_requested"] = "evidence_conflict"
            for e in contradicted[:3]:
                ensure_review(
                    db, task_id=task.task_id, entity_id=target.entity_id, review_type="evidence_conflict", ref_id=e["evidence_id"],
                    title=f"Evidence conflict: {e['event_id']} ({e.get('source_name')})",
                    detail=f"Contradictory evidence detected for event {e['event_id']} from source {e.get('source_name')}. Review whether the contradiction is material or request more evidence.",
                )
        important = [d for d in (state.get("new_event_dicts") or []) if d.get("verification_status") == "verified" and d.get("dimension_id") in HIGH_RISK_DIMENSIONS]
        for d in important[:2]:
            ensure_review(
                db, task_id=task.task_id, entity_id=target.entity_id, review_type="important_event", ref_id=d["event_id"],
                title=f"Important event review: {d['event_type'].replace('_', ' ')} ({d.get('dimension_id')})",
                detail=f"Verified '{d['event_type'].replace('_', ' ')}' event in {d.get('dimension_id')} for {target.company_name}. Confirm relevance; reject or mark irrelevant if not material.",
            )
            out.setdefault("human_review_requested", "important_event")

    elif action == "assess":
        assessment = state.get("assessment")
        prev = state.get("previous_score")
        if assessment is not None and prev is not None and assessment.risk_score is not None and assessment.risk_score > prev:
            triggered_next = True
            out["risk_change"] = round(assessment.risk_score - prev, 2)

    elif action == "alert":
        alerts = state.get("alerts") or []
        if alerts:
            triggered_next = True
            for a in alerts:
                if a.get("priority") in HIGH_RISK_ALERT_PRIORITIES:
                    needs_human = True
                    ensure_review(
                        db, task_id=task.task_id, entity_id=target.entity_id, review_type="high_risk_alert", ref_id=a["alert_id"],
                        title=f"High-risk alert review: {a['title']}",
                        detail=f"Alert {a['alert_id']} has priority {a.get('priority')}. Confirm to proceed with case escalation; reject to dismiss; or request more evidence.",
                    )
                    out["human_review_requested"] = "high_risk_alert"

    return triggered_next, needs_human


# --- Full plan execution ----------------------------------------------------
def run_task(db: Session, task: OrchestrationTask, fetch_fn=None) -> dict:
    from app.services.monitoring.service import MonitoringService

    target = MonitoringService(db).get_target(task.entity_id)
    if target is None:
        task.status = "failed"
        task.result = {"error": f"target not found: {task.entity_id}"}
        task.updated_at = _now()
        db.commit()
        return task.result

    plan = task.plan or []
    budget = task.budget or MAX_AGENT_CALLS
    state: dict = {
        "sources": [], "new_docs": [], "matched_docs": [], "new_event_rows": [], "new_event_dicts": [],
        "new_evidence_dicts": [], "assessment": None, "previous_score": None, "alerts": [],
        "needs_human": False, "review_ids": [], "budget_used": 0, "rounds": 0,
    }
    task.status = "running"
    task.updated_at = _now()
    db.commit()

    idx = 0
    for step in plan:
        agent = step.get("agent", "Orchestrator")
        action = step.get("action", "")
        reason = step.get("reason", "")
        if state["needs_human"]:
            add_step(db, task_id=task.task_id, idx=idx, agent=agent, action=action, reason=reason,
                     input_summary={}, output_summary={"skipped": "paused awaiting human review"},
                     status="skipped", duration_ms=0.0)
            idx += 1
            continue
        if state["budget_used"] >= budget:
            add_step(db, task_id=task.task_id, idx=idx, agent=agent, action=action, reason=reason,
                     input_summary={}, output_summary={"skipped": "budget exhausted"},
                     status="skipped", duration_ms=0.0)
            idx += 1
            continue

        t0 = time.perf_counter()
        try:
            out, step_status = _run_step(db, target, state, action, fetch_fn, task_id=task.task_id)
        except Exception as exc:  # a failed agent must not crash the whole task
            db.rollback()
            out, step_status = {"error": str(exc)[:300]}, "failed"
        if step_status != "failed":
            state["budget_used"] += 1
        # refresh task/target references after a possible rollback
        target = MonitoringService(db).get_target(task.entity_id) or target
        try:
            triggered_next, needs_human = _decide_followups(db, task, target, state, action, out, step_status)
        except Exception as exc:
            db.rollback()
            out["followup_error"] = str(exc)[:200]
            triggered_next, needs_human = False, False
        if needs_human:
            out["human_review_requested"] = out.get("human_review_requested") or True
            state["needs_human"] = True
            state["review_ids"] = [r.review_id for r in db.query(HumanReview).filter(HumanReview.task_id == task.task_id, HumanReview.status == "pending").all()]
        dur = (time.perf_counter() - t0) * 1000
        data_sources = [s["source"] for s in state["sources"]] if action == "collect" else []
        add_step(db, task_id=task.task_id, idx=idx, agent=agent, action=action, reason=reason,
                 input_summary={"action": action}, output_summary=out, status=step_status,
                 duration_ms=dur, data_sources=data_sources, triggered_next=triggered_next, needs_human=needs_human)
        db.commit()
        idx += 1

    # --- Autonomous remediation loop (bounded by MAX_ROUNDS and budget) -----
    while not state["needs_human"] and state["rounds"] < MAX_ROUNDS and state["budget_used"] + 4 <= budget:
        events = state.get("new_event_dicts") or []
        evidence = state.get("new_evidence_dicts") or []
        if not events:
            break
        supported = any(e["verification_status"] in ("verified", "partially_supported") for e in evidence)
        if supported:
            break
        state["rounds"] += 1
        t0 = time.perf_counter()
        try:
            sources, docs, rstatus = _collect(db, target, state, fetch_fn)
            out = {"round": state["rounds"], "remediation": "evidence insufficient — collect additional documents from available sources",
                   "sources": sources, "new_documents": len(docs)}
            state["budget_used"] += 1
            if docs:
                matched = _match(db, target, state, docs)
                rows, dicts = _detect(db, target, state, matched, task_id=task.task_id)
                ev = _verify(db, target, state, rows, dicts)
                state["new_event_rows"].extend(rows)
                state["new_event_dicts"].extend(dicts)
                state["new_evidence_dicts"].extend(ev)
                state["sources"] = sources
                state["budget_used"] += 3
                out["new_events"] = len(dicts)
                out["new_evidence"] = len(ev)
                assessment, prev = pipeline.agent5_assess(db, target)
                state["assessment"] = assessment
                state["previous_score"] = prev
                state["budget_used"] += 1
                out["risk_score"] = assessment.risk_score
            step_status = "success"
        except Exception as exc:
            db.rollback()
            out, step_status = {"round": state["rounds"], "error": str(exc)[:300]}, "failed"
        dur = (time.perf_counter() - t0) * 1000
        add_step(db, task_id=task.task_id, idx=idx, agent="Orchestrator · Autonomous Investigation", action="remediate",
                 reason=f"Evidence for new events is insufficient (no verified/partially_supported evidence) — round {state['rounds']} of {MAX_ROUNDS}",
                 input_summary={"round": state["rounds"]}, output_summary=out, status=step_status, duration_ms=dur,
                 data_sources=[s["source"] for s in state.get("sources") or []], triggered_next=step_status == "success")
        db.commit()
        idx += 1

    # --- Risk case creation from alerts -------------------------------------
    # Defer case creation while a high-risk alert still awaits human confirmation.
    cases: list[RiskCase] = []
    pending_high = db.query(HumanReview).filter(
        HumanReview.task_id == task.task_id, HumanReview.review_type == "high_risk_alert", HumanReview.status == "pending"
    ).count()
    if pending_high:
        state["case_deferred"] = True
    else:
        try:
            cases = create_case_from_alerts(db, task, target, state.get("assessment"), state)
            db.commit()
        except Exception as exc:
            db.rollback()
            state.setdefault("case_error", str(exc)[:200])

    # --- Finalize -------------------------------------------------------------
    if state["needs_human"]:
        task.status = "waiting_review"
    else:
        all_failed = bool(state["sources"]) and all(s["status"] == "error" for s in state["sources"])
        task.status = "failed" if all_failed else "completed"
    task.rounds = state["rounds"]
    task.result = _build_result(task, target, state, cases, idx)
    task.updated_at = _now()
    db.commit()
    return task.result


def resume_task(db: Session, task: OrchestrationTask, fetch_fn=None) -> dict:
    """Resume a task paused for human review (all pending reviews of the task must be resolved)."""
    from app.services.monitoring.service import MonitoringService

    target = MonitoringService(db).get_target(task.entity_id)
    if target is None:
        task.status = "failed"
        task.result = {"error": f"target not found: {task.entity_id}"}
        task.updated_at = _now()
        db.commit()
        return task.result

    reviews = db.query(HumanReview).filter(HumanReview.task_id == task.task_id).all()
    decided = [r for r in reviews if r.status != "pending"]
    state: dict = {
        "sources": [], "new_docs": [], "matched_docs": [], "new_event_rows": [], "new_event_dicts": [],
        "new_evidence_dicts": [], "assessment": None, "previous_score": None, "alerts": [],
        "needs_human": False, "review_ids": [], "budget_used": 0, "rounds": task.rounds or 0,
    }
    last_idx = db.query(ExecutionStep).filter(ExecutionStep.task_id == task.task_id).count()
    idx = last_idx

    confirmed_entity_reviews = [r for r in decided if r.review_type == "entity_match" and r.status == "confirmed"]
    more_evidence = [r for r in decided if r.status == "more_evidence_requested"]

    task.status = "running"
    task.updated_at = _now()
    db.commit()

    # 1) Entity-match confirmations → re-run Agent 3 on the now-confirmed documents
    if confirmed_entity_reviews:
        t0 = time.perf_counter()
        ref_ids = [r.ref_id for r in confirmed_entity_reviews if r.ref_id]
        docs = db.query(MonitorDocument).filter(MonitorDocument.document_id.in_(ref_ids), MonitorDocument.match_status == "matched").all() if ref_ids else []
        rows, dicts = _detect(db, target, state, docs, task_id=task.task_id)
        out = {"confirmed_documents": len(docs), "events_created": len(dicts), "events": [{"event_id": d["event_id"], "event_type": d["event_type"], "dimension_id": d["dimension_id"]} for d in dicts]}
        state["new_event_rows"].extend(rows)
        state["new_event_dicts"].extend(dicts)
        state["matched_docs"] = docs
        state["budget_used"] += 1
        add_step(db, task_id=task.task_id, idx=idx, agent="Agent 3 · Event Detection", action="detect",
                 reason="Resume: human confirmed entity match for previously ambiguous documents; extract events.",
                 input_summary={"documents": len(docs)}, output_summary=out, status="success",
                 duration_ms=(time.perf_counter() - t0) * 1000, triggered_next=bool(dicts))
        db.commit(); idx += 1

    # 2) "More evidence requested" → collect again from available sources
    if more_evidence:
        t0 = time.perf_counter()
        try:
            sources, docs, rstatus = _collect(db, target, state, fetch_fn)
            matched = _match(db, target, state, docs) if docs else []
            rows, dicts = _detect(db, target, state, matched, task_id=task.task_id) if matched else ([], [])
            state["sources"] = sources
            state["new_docs"] = docs
            state["new_event_rows"].extend(rows)
            state["new_event_dicts"].extend(dicts)
            state["budget_used"] += 1
            out = {"sources": sources, "new_documents": len(docs), "matched": len(matched), "new_events": len(dicts)}
            status = "success"
        except Exception as exc:
            db.rollback()
            out, status = {"error": str(exc)[:300]}, "failed"
        add_step(db, task_id=task.task_id, idx=idx, agent="Orchestrator · Autonomous Investigation", action="remediate",
                 reason="Resume: human requested more evidence — collect additional documents from available sources.",
                 input_summary={}, output_summary=out, status=status,
                 duration_ms=(time.perf_counter() - t0) * 1000, data_sources=[s["source"] for s in state.get("sources") or []],
                 triggered_next=status == "success")
        db.commit(); idx += 1

    # 3) Verify any new events not yet verified
    unverified = [d for d in state["new_event_dicts"] if not d.get("verification_status")]
    if unverified:
        t0 = time.perf_counter()
        rows = [r for r in state["new_event_rows"] if r.event_id in {d["event_id"] for d in unverified}]
        ev = _verify(db, target, state, rows, state["new_event_dicts"])
        state["new_evidence_dicts"].extend(ev)
        state["budget_used"] += 1
        out = {"evidence_created": len(ev), "verified": sum(1 for e in ev if e["verification_status"] == "verified"),
               "contradicted": sum(1 for e in ev if e["verification_status"] == "contradicted")}
        add_step(db, task_id=task.task_id, idx=idx, agent="Agent 4 · Evidence Verification", action="verify",
                 reason="Resume: verify the evidence for newly extracted events.",
                 input_summary={"events": len(rows)}, output_summary=out, status="success",
                 duration_ms=(time.perf_counter() - t0) * 1000)
        db.commit(); idx += 1

    # 4) Re-assess with Agent 5
    t0 = time.perf_counter()
    assessment, prev = pipeline.agent5_assess(db, target)
    state["assessment"] = assessment
    state["previous_score"] = prev
    state["budget_used"] += 1
    add_step(db, task_id=task.task_id, idx=idx, agent="Agent 5 · Corporate Risk Assessment", action="assess",
             reason="Resume: recompute the corporate risk assessment after human decisions.",
             input_summary={"decided_reviews": [(r.review_type, r.status) for r in decided]},
             output_summary={"risk_score": assessment.risk_score, "risk_level": assessment.risk_level, "previous_score": prev,
                             "completeness": assessment.completeness_status,
                             "dimension_scores": {d.dimension_id: d.score for d in assessment.dimension_scores}},
             status="success", duration_ms=(time.perf_counter() - t0) * 1000, triggered_next=True)
    db.commit(); idx += 1

    # 5) Re-evaluate alerts with Agent 6
    t0 = time.perf_counter()
    alerts = pipeline.agent6_alert(db, target, assessment, state["new_event_dicts"], state["new_evidence_dicts"], prev)
    state["alerts"] = alerts
    state["budget_used"] += 1
    add_step(db, task_id=task.task_id, idx=idx, agent="Agent 6 · Impact & Alert", action="alert",
             reason="Resume: re-evaluate alert rules against the updated assessment.",
             input_summary={}, output_summary={"alerts_created": len(alerts), "alerts": [{"alert_id": a["alert_id"], "priority": a["priority"], "title": a["title"]} for a in alerts]},
             status="success", duration_ms=(time.perf_counter() - t0) * 1000, triggered_next=bool(alerts))
    db.commit(); idx += 1

    cases: list[RiskCase] = []
    try:
        prev_result = task.result if isinstance(task.result, dict) else {}
        # alerts confirmed by a human during the review pause become case triggers (unless dismissed)
        from app.models.monitoring_entities import Alert as AlertRow
        from app.services.monitoring.service import alert_dict

        case_alerts = list(state["alerts"])
        seen = {a["alert_id"] for a in case_alerts}
        for r in decided:
            if r.review_type == "high_risk_alert" and r.status == "confirmed" and r.ref_id and r.ref_id not in seen:
                row = db.query(AlertRow).filter(AlertRow.alert_id == r.ref_id).first()
                if row is not None:
                    case_alerts.append(alert_dict(row))
                    seen.add(r.ref_id)
        if case_alerts:
            merged_state = dict(state)
            merged_state["alerts"] = case_alerts
            merged_state["new_event_dicts"] = state["new_event_dicts"] or prev_result.get("events") or []
            cases = create_case_from_alerts(db, task, target, assessment, merged_state)
            db.commit()
    except Exception as exc:
        db.rollback()
        state.setdefault("case_error", str(exc)[:200])

    # keep previous result's cumulative info where useful
    state["sources"] = state["sources"] or prev_result.get("sources") or []
    state["new_docs"] = state["new_docs"] or []
    state["prev_documents_fetched"] = prev_result.get("documents_fetched", 0)
    state["prev_documents_matched"] = prev_result.get("documents_matched", 0)
    state["matched_docs"] = state["matched_docs"] or prev_result.get("matched_docs") or []
    task.status = "completed"
    task.result = _build_result(task, target, state, cases, idx, resumed=True, prev_result=prev_result)
    task.updated_at = _now()
    db.commit()
    return task.result


def _build_result(task: OrchestrationTask, target, state: dict, cases: list[RiskCase], step_count: int,
                  resumed: bool = False, prev_result: dict | None = None) -> dict:
    prev = prev_result or {}
    assessment = state.get("assessment")
    events = state.get("new_event_dicts") or prev.get("events") or []
    evidence = state.get("new_evidence_dicts") or prev.get("evidence") or []
    alerts = state.get("alerts") or prev.get("alerts") or []
    report = synthesize_report(target, task, state, cases)
    if resumed and prev.get("report"):
        # merge previous findings so the report covers the whole investigation
        no_event_placeholder = "No new risk events were detected from the collected documents in this run."
        old_findings = [f for f in (prev["report"].get("key_findings") or []) if f != no_event_placeholder]
        report["key_findings"] = list(dict.fromkeys(old_findings + report["key_findings"]))
        old_ev = prev["report"].get("evidence_basis") or []
        report["evidence_basis"] = list(dict.fromkeys(old_ev + report["evidence_basis"]))
    return {
        "task_id": task.task_id,
        "entity_id": target.entity_id,
        "company_name": target.company_name,
        "task_type": task.task_type,
        "status": task.status,
        "rounds": state.get("rounds", 0),
        "budget_used": state.get("budget_used", 0),
        "steps": step_count,
        "sources": state.get("sources") or [],
        "documents_fetched": len(state.get("new_docs") or []) or prev.get("documents_fetched", 0),
        "documents_matched": len(state.get("matched_docs") or []) or prev.get("documents_matched", 0),
        "events": events,
        "evidence": evidence,
        "assessment": ({
            "risk_score": assessment.risk_score, "risk_level": assessment.risk_level,
            "completeness": assessment.completeness_status, "previous_score": state.get("previous_score"),
            "dimension_scores": [{"dimension_id": d.dimension_id, "dimension_name": d.dimension_name, "score": d.score, "weighted_contribution": d.weighted_contribution} for d in assessment.dimension_scores],
            "evidence_confidence": assessment.evidence_confidence.model_dump(),
        } if assessment is not None else prev.get("assessment")),
        "alerts": alerts,
        "case_ids": list(dict.fromkeys((prev.get("case_ids") or []) + [c.case_id for c in cases])),
        "report": report,
    }
