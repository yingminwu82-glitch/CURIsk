"""Monitoring API routes (Phase 11) — Agents 1, 2, 3, 4, 6."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.shared.core.database import get_db
from app.schemas.monitoring import (
    AlertStatusUpdate,
    DocumentMatchUpdate,
    RuleCreate,
    RuleToggle,
    SchedulerStart,
    TargetCreate,
)
from app.services.monitoring import alerts as alerts_mod
from app.services.monitoring.pipeline import run_monitoring
from app.services.monitoring.scheduler import scheduler
from app.services.monitoring.service import (
    MonitoringService,
    alert_dict,
    document_dict,
    feed_dict,
    rule_dict,
    run_dict,
    target_dict,
)

router = APIRouter(prefix="/api/monitor", tags=["monitoring"])


def get_monitoring_service(db: Session = Depends(get_db)) -> MonitoringService:
    return MonitoringService(db)


@router.get("/status")
def status(service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    return service.status_overview()


# --- Agent 1: targets / feeds / documents ----------------------------------
@router.get("/targets")
def list_targets(service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return [target_dict(t) for t in service.list_targets()]


@router.post("/targets", status_code=201)
def create_target(payload: TargetCreate, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    try:
        t = service.create_target(payload.company_name, payload.aliases, payload.keywords, payload.industry, payload.entity_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return target_dict(t)


@router.delete("/targets/{entity_id}")
def delete_target(entity_id: str, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    if not service.delete_target(entity_id):
        raise HTTPException(status_code=404, detail="target not found")
    return {"deleted": entity_id}


@router.get("/feeds")
def list_feeds(service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return [feed_dict(f) for f in service.list_feeds()]


@router.get("/documents")
def list_documents(entity_id: str | None = None, service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return [document_dict(d) for d in service.list_documents(entity_id)]


@router.patch("/documents/{document_id}/match")
def update_document_match(document_id: str, payload: DocumentMatchUpdate, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    doc = service.update_document_match(document_id, payload.match_status)
    if doc is None:
        raise HTTPException(status_code=404, detail="document not found")
    return document_dict(doc)


@router.get("/targets/{entity_id}/entity-graph")
def entity_graph(entity_id: str, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    return service.entity_graph(entity_id)


# --- Agent 2/3/4 read models ------------------------------------------------
@router.get("/events")
def list_events(entity_id: str | None = None, service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return service.list_events(entity_id)


@router.get("/evidence")
def list_evidence(entity_id: str | None = None, service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return service.list_evidence(entity_id)


# --- pipeline run (Agent 1 → 2 → 3 → 4 → 5 → 6) ----------------------------
@router.post("/targets/{entity_id}/run")
def run_target(entity_id: str, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    target = service.get_target(entity_id)
    if target is None:
        raise HTTPException(status_code=404, detail="target not found")
    return run_monitoring(service.db, target)


@router.get("/runs")
def list_runs(entity_id: str | None = None, service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return [run_dict(r) for r in service.list_runs(entity_id)]


# --- Agent 6: alerts / rules ------------------------------------------------
@router.get("/alerts")
def list_alerts(status: str | None = None, service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return [alert_dict(a) for a in service.list_alerts(status)]


@router.patch("/alerts/{alert_id}")
def update_alert(alert_id: str, payload: AlertStatusUpdate, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    a = service.update_alert_status(alert_id, payload.status)
    if a is None:
        raise HTTPException(status_code=404, detail="alert not found")
    return alert_dict(a)


@router.get("/rules")
def list_rules(service: MonitoringService = Depends(get_monitoring_service)) -> list[dict]:
    return [rule_dict(r) for r in service.list_rules()]


@router.post("/rules", status_code=201)
def create_rule(payload: RuleCreate, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    return rule_dict(service.create_rule(payload.name, payload.rule_type, payload.threshold))


@router.patch("/rules/{rule_id}")
def toggle_rule(rule_id: str, payload: RuleToggle, service: MonitoringService = Depends(get_monitoring_service)) -> dict:
    r = service.toggle_rule(rule_id, payload.enabled)
    if r is None:
        raise HTTPException(status_code=404, detail="rule not found")
    return rule_dict(r)


# --- scheduler ---------------------------------------------------------------
@router.get("/scheduler")
def scheduler_info() -> dict:
    return scheduler.info()


@router.post("/scheduler/start")
def scheduler_start(payload: SchedulerStart) -> dict:
    return scheduler.start(payload.interval_seconds)


@router.post("/scheduler/stop")
def scheduler_stop() -> dict:
    return scheduler.stop()
