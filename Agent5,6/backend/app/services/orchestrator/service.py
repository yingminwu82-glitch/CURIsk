"""Orchestrator service — task creation, review decisions, case management, overview."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.monitoring_entities import Alert, MonitorDocument
from app.models.orchestrator_entities import ExecutionStep, HumanReview, OrchestrationTask, RiskCase
from app.services.monitoring.service import MonitoringService, alert_dict
from app.services.orchestrator import executor
from app.services.orchestrator import external_agents
from app.services.orchestrator.planner import TASK_TYPE_LABELS, build_plan, classify_goal

OPEN_CASE_STATUSES = ("open", "in_progress", "pending_review")
ACTIVE_TASK_STATUSES = ("planned", "running", "waiting_review")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


# --- serializers ------------------------------------------------------------
def step_dict(s: ExecutionStep) -> dict:
    return {
        "task_id": s.task_id, "step_index": s.step_index, "agent": s.agent, "action": s.action, "reason": s.reason,
        "input_summary": s.input_summary or {}, "output_summary": s.output_summary or {},
        "status": s.status, "duration_ms": s.duration_ms, "data_sources": s.data_sources or [],
        "triggered_next": s.triggered_next, "needs_human": s.needs_human, "created_at": _iso(s.created_at),
    }


def review_dict(r: HumanReview) -> dict:
    return {
        "review_id": r.review_id, "task_id": r.task_id, "entity_id": r.entity_id,
        "review_type": r.review_type, "ref_id": r.ref_id, "title": r.title, "detail": r.detail,
        "status": r.status, "notes": r.notes, "created_at": _iso(r.created_at), "resolved_at": _iso(r.resolved_at),
    }


def case_dict(c: RiskCase) -> dict:
    return {
        "case_id": c.case_id, "entity_id": c.entity_id, "title": c.title, "risk_category": c.risk_category,
        "priority": c.priority, "status": c.status, "owner": c.owner,
        "triggering_event_ids": c.triggering_event_ids or [], "evidence_ids": c.evidence_ids or [],
        "alert_ids": c.alert_ids or [], "assessment_id": c.assessment_id, "notes": c.notes or [],
        "resolution": c.resolution, "created_at": _iso(c.created_at), "updated_at": _iso(c.updated_at),
    }


def task_dict(t: OrchestrationTask, detail: bool = False) -> dict:
    out = {
        "task_id": t.task_id, "entity_id": t.entity_id, "goal": t.goal, "task_type": t.task_type,
        "task_type_label": TASK_TYPE_LABELS.get(t.task_type, t.task_type),
        "status": t.status, "plan": t.plan or [], "rounds": t.rounds, "budget": t.budget,
        "created_at": _iso(t.created_at), "updated_at": _iso(t.updated_at),
    }
    result = t.result if isinstance(t.result, dict) else None
    if result:
        out["summary"] = {
            "risk_score": (result.get("assessment") or {}).get("risk_score"),
            "risk_level": (result.get("assessment") or {}).get("risk_level"),
            "events": len(result.get("events") or []), "evidence": len(result.get("evidence") or []),
            "alerts": len(result.get("alerts") or []), "case_ids": result.get("case_ids") or [],
            "rounds": result.get("rounds", 0), "budget_used": result.get("budget_used", 0),
        }
    if detail:
        out["result"] = result
    return out


class OrchestratorService:
    def __init__(self, db: Session):
        self.db = db

    # --- target resolution ---------------------------------------------------
    def resolve_target(self, company_name: str | None, entity_id: str | None):
        ms = MonitoringService(self.db)
        if entity_id:
            target = ms.get_target(entity_id)
            if target is None:
                raise ValueError(f"target not found: {entity_id}")
            return target
        name = (company_name or "").strip()
        if not name:
            raise ValueError("company_name or entity_id is required")
        for t in ms.list_targets():
            if t.company_name.lower() == name.lower():
                return t
        if external_agents.is_external_mode():
            try:
                entry = external_agents.find_entity_entry(name)
            except external_agents.GatewayError as exc:
                raise ValueError(f"external mode: cannot resolve target via integration gateway: {exc}") from exc
            if entry:
                existing = ms.get_target(entry["c_entity_id"])
                if existing is not None:
                    return existing
                return ms.create_target(
                    entry["company_name"],
                    aliases=entry.get("aliases"),
                    entity_id=entry["c_entity_id"],
                )
        return ms.create_target(name)

    # --- tasks -----------------------------------------------------------------
    def create_task(self, goal: str, company_name: str | None = None, entity_id: str | None = None, fetch_fn=None) -> OrchestrationTask:
        goal = (goal or "").strip()
        if len(goal) < 3:
            raise ValueError("goal is required (min 3 characters)")
        target = self.resolve_target(company_name, entity_id)
        task_type = classify_goal(goal)
        task = OrchestrationTask(
            task_id="task-" + uuid.uuid4().hex[:10], entity_id=target.entity_id, goal=goal,
            task_type=task_type, status="planned", plan=build_plan(task_type), budget=executor.MAX_AGENT_CALLS,
        )
        self.db.add(task)
        self.db.commit()
        self.db.refresh(task)
        executor.run_task(self.db, task, fetch_fn=fetch_fn)
        self.db.refresh(task)
        return task

    def list_tasks(self) -> list[OrchestrationTask]:
        return self.db.query(OrchestrationTask).order_by(OrchestrationTask.id.desc()).limit(100).all()

    def get_task(self, task_id: str) -> OrchestrationTask | None:
        return self.db.query(OrchestrationTask).filter(OrchestrationTask.task_id == task_id).first()

    def list_steps(self, task_id: str | None = None) -> list[ExecutionStep]:
        q = self.db.query(ExecutionStep)
        if task_id:
            q = q.filter(ExecutionStep.task_id == task_id)
        return q.order_by(ExecutionStep.id.desc() if not task_id else ExecutionStep.id.asc()).limit(300).all()

    def task_detail(self, task: OrchestrationTask) -> dict:
        out = task_dict(task, detail=True)
        out["steps"] = [step_dict(s) for s in self.list_steps(task.task_id)]
        reviews = self.db.query(HumanReview).filter(HumanReview.task_id == task.task_id).order_by(HumanReview.id).all()
        out["reviews"] = [review_dict(r) for r in reviews]
        return out

    def resume(self, task_id: str, fetch_fn=None) -> OrchestrationTask | None:
        task = self.get_task(task_id)
        if task is None:
            return None
        pending = self.db.query(HumanReview).filter(HumanReview.task_id == task_id, HumanReview.status == "pending").count()
        if pending:
            raise ValueError(f"{pending} pending human review(s) must be resolved before resuming")
        executor.resume_task(self.db, task, fetch_fn=fetch_fn)
        self.db.refresh(task)
        return task

    # --- human reviews -----------------------------------------------------------
    def list_reviews(self, status: str | None = None, task_id: str | None = None, review_type: str | None = None) -> list[HumanReview]:
        q = self.db.query(HumanReview)
        if status:
            q = q.filter(HumanReview.status == status)
        if task_id:
            q = q.filter(HumanReview.task_id == task_id)
        if review_type:
            q = q.filter(HumanReview.review_type == review_type)
        return q.order_by(HumanReview.id.desc()).limit(200).all()

    def update_review(self, review_id: str, status: str, notes: str | None = None) -> HumanReview | None:
        r = self.db.query(HumanReview).filter(HumanReview.review_id == review_id).first()
        if r is None:
            return None
        r.status = status
        if notes is not None:
            r.notes = notes
        r.resolved_at = None if status == "pending" else _now()
        # --- apply the decision so it affects later flow ---
        if r.review_type == "entity_match" and r.ref_id:
            doc = self.db.query(MonitorDocument).filter(MonitorDocument.document_id == r.ref_id).first()
            if doc:
                if status == "confirmed":
                    doc.match_status = "matched"
                elif status in ("rejected", "irrelevant"):
                    doc.match_status = "unmatched"
        elif r.review_type == "high_risk_alert" and r.ref_id:
            alert = self.db.query(Alert).filter(Alert.alert_id == r.ref_id).first()
            if alert:
                if status == "confirmed":
                    alert.status = "pending"
                elif status in ("rejected", "irrelevant"):
                    alert.status = "closed"
        self.db.commit()
        self.db.refresh(r)
        return r

    # --- risk cases ----------------------------------------------------------------
    def list_cases(self, status: str | None = None) -> list[RiskCase]:
        q = self.db.query(RiskCase)
        if status:
            q = q.filter(RiskCase.status == status)
        return q.order_by(RiskCase.id.desc()).limit(200).all()

    def get_case(self, case_id: str) -> RiskCase | None:
        return self.db.query(RiskCase).filter(RiskCase.case_id == case_id).first()

    def update_case(self, case_id: str, status: str | None = None, owner: str | None = None,
                    note: str | None = None, resolution: str | None = None) -> RiskCase | None:
        c = self.get_case(case_id)
        if c is None:
            return None
        if status:
            c.status = status
        if owner is not None:
            c.owner = owner
        if resolution is not None:
            c.resolution = resolution
        if note:
            c.notes = list(c.notes or []) + [{"text": note, "at": _now().isoformat()}]
        c.updated_at = _now()
        self.db.commit()
        self.db.refresh(c)
        return c

    # --- overview (Main Dashboard KPIs) -------------------------------------------
    def overview(self) -> dict:
        tasks = self.list_tasks()
        completed = sum(1 for t in tasks if t.status == "completed")
        failed = sum(1 for t in tasks if t.status == "failed")
        decided = completed + failed
        recent_steps = self.db.query(ExecutionStep).order_by(ExecutionStep.id.desc()).limit(500).all()
        latest_by_agent: dict[str, ExecutionStep] = {}
        for s in recent_steps:
            latest_by_agent.setdefault(s.agent, s)
        recent_alerts = self.db.query(Alert).order_by(Alert.id.desc()).limit(5).all()
        return {
            "active_investigations": sum(1 for t in tasks if t.status in ACTIVE_TASK_STATUSES),
            "tasks_total": len(tasks),
            "tasks_completed": completed,
            "tasks_failed": failed,
            "tasks_waiting_review": sum(1 for t in tasks if t.status == "waiting_review"),
            "pending_reviews": self.db.query(HumanReview).filter(HumanReview.status == "pending").count(),
            "reviews_total": self.db.query(HumanReview).count(),
            "open_cases": self.db.query(RiskCase).filter(RiskCase.status.in_(list(OPEN_CASE_STATUSES))).count(),
            "cases_total": self.db.query(RiskCase).count(),
            "success_rate": (round(completed / decided * 100, 1) if decided else None),
            "recent_alerts": [alert_dict(a) for a in recent_alerts],
            "recent_tasks": [task_dict(t) for t in tasks[:5]],
            "agent_status": [
                {"agent": s.agent, "last_action": s.action, "last_status": s.status, "last_run_at": _iso(s.created_at), "duration_ms": s.duration_ms}
                for s in latest_by_agent.values()
            ],
        }
