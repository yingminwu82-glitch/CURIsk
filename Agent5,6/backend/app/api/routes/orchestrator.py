"""Orchestrator API routes (Phase 12) — tasks, human reviews, risk cases, trace, overview."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.shared.core.database import get_db
from app.schemas.orchestrator import CaseUpdate, ReviewUpdate, TaskCreate
from app.services.orchestrator.service import (
    OrchestratorService,
    case_dict,
    review_dict,
    step_dict,
    task_dict,
)

router = APIRouter(prefix="/api/orchestrator", tags=["orchestrator"])


def get_orchestrator_service(db: Session = Depends(get_db)) -> OrchestratorService:
    return OrchestratorService(db)


@router.get("/overview")
def overview(service: OrchestratorService = Depends(get_orchestrator_service)) -> dict:
    return service.overview()


# --- tasks ---------------------------------------------------------------------
@router.post("/tasks", status_code=201)
def create_task(payload: TaskCreate, service: OrchestratorService = Depends(get_orchestrator_service)) -> dict:
    try:
        task = service.create_task(payload.goal, payload.company_name, payload.entity_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return service.task_detail(task)


@router.get("/tasks")
def list_tasks(service: OrchestratorService = Depends(get_orchestrator_service)) -> list[dict]:
    return [task_dict(t) for t in service.list_tasks()]


@router.get("/tasks/{task_id}")
def get_task(task_id: str, service: OrchestratorService = Depends(get_orchestrator_service)) -> dict:
    task = service.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return service.task_detail(task)


@router.post("/tasks/{task_id}/resume")
def resume_task(task_id: str, service: OrchestratorService = Depends(get_orchestrator_service)) -> dict:
    try:
        task = service.resume(task_id)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return service.task_detail(task)


# --- execution trace -----------------------------------------------------------
@router.get("/trace")
def list_trace(task_id: str | None = None, service: OrchestratorService = Depends(get_orchestrator_service)) -> list[dict]:
    return [step_dict(s) for s in service.list_steps(task_id)]


# --- human review center -------------------------------------------------------
@router.get("/reviews")
def list_reviews(status: str | None = None, task_id: str | None = None, review_type: str | None = None,
                 service: OrchestratorService = Depends(get_orchestrator_service)) -> list[dict]:
    return [review_dict(r) for r in service.list_reviews(status, task_id, review_type)]


@router.patch("/reviews/{review_id}")
def update_review(review_id: str, payload: ReviewUpdate, service: OrchestratorService = Depends(get_orchestrator_service)) -> dict:
    r = service.update_review(review_id, payload.status, payload.notes)
    if r is None:
        raise HTTPException(status_code=404, detail="review not found")
    return review_dict(r)


# --- risk cases ------------------------------------------------------------------
@router.get("/cases")
def list_cases(status: str | None = None, service: OrchestratorService = Depends(get_orchestrator_service)) -> list[dict]:
    return [case_dict(c) for c in service.list_cases(status)]


@router.patch("/cases/{case_id}")
def update_case(case_id: str, payload: CaseUpdate, service: OrchestratorService = Depends(get_orchestrator_service)) -> dict:
    c = service.update_case(case_id, payload.status, payload.owner, payload.note, payload.resolution)
    if c is None:
        raise HTTPException(status_code=404, detail="case not found")
    return case_dict(c)
