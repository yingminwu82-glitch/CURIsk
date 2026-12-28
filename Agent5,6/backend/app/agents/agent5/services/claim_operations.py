"""Phase 13D — Claim Lifecycle Operations & Management (Agent 5).

- Module A: automatic claim-observation synchronization (ClaimSyncTask, retries, idempotent, failure-isolated)
- Module B: resolution management helpers (delegated to ClaimIntelligenceService.record_resolution / resolutions)
- Module C: human review of POSSIBLE_MATCH / UNCERTAIN identity candidates (never a silent merge)
- Module D: operations queries (overview, queues, inactive claims, sync monitor)

All new tables are additive Agent 5 tables; existing tables are read-only except the additive
resolution columns (migrated lazily for existing SQLite databases via ALTER TABLE ADD COLUMN).
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone

from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.shared.core.database import Base
from app.agents.agent5.models.claim_intelligence_entities import (
    ClaimCanonicalLink,
    ClaimMatchReviewRecord,
    ClaimObservation,
    ClaimObservationEvidence,
    ClaimResolutionRecord,
    ClaimSyncTask,
    PersistentClaim,
)
from app.agents.agent5.models.corporate_entities import AssessmentSnapshot, CorporateRiskEvent
from app.agents.agent5.services import change_intelligence as chg
from app.agents.agent5.services import claim_intelligence as ci_mod

AUTO_RETRY_LIMIT = 2  # bounded automatic retries for a failed automatic sync (system setting)

_RESOLUTION_EXTRA_COLUMNS = {
    "resolution_type": "VARCHAR(40)", "resolution_reason": "TEXT", "resolution_description": "TEXT",
    "verification_notes": "TEXT", "resolution_date": "DATETIME", "basis": "VARCHAR(30)", "status": "VARCHAR(30)",
    "effective_from_assessment_id": "VARCHAR(120)", "effective_assessment_id": "VARCHAR(120)",
}
_SCHEMA_READY: set[str] = set()

_SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|access[_-]?key|token|secret|password|passwd|authorization)\s*[=:]\s*\S+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{6,}\b"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._-]+"),
]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def sanitize_error(exc: BaseException) -> str:
    """Short, secret-free error text (never a traceback, never env/config values)."""
    msg = f"{type(exc).__name__}: {exc}"
    for pat in _SECRET_PATTERNS:
        msg = pat.sub("[redacted]", msg)
    return msg.replace("\n", " ").replace("\r", " ")[:300]


def ensure_claim_ops_schema(db: Session) -> None:
    """Create missing Phase 13D tables and add the additive resolution columns on existing databases."""
    bind = db.get_bind()
    key = str(getattr(bind, "url", bind))
    if key in _SCHEMA_READY:
        return
    try:
        Base.metadata.create_all(bind=bind)
        insp = inspect(bind)
        if "corporate_claim_resolution_records" in insp.get_table_names():
            cols = {c["name"] for c in insp.get_columns("corporate_claim_resolution_records")}
            missing = {k: v for k, v in _RESOLUTION_EXTRA_COLUMNS.items() if k not in cols}
            if missing:
                with bind.begin() as conn:
                    for name, sql_type in missing.items():
                        conn.execute(text(f"ALTER TABLE corporate_claim_resolution_records ADD COLUMN {name} {sql_type}"))
    finally:
        _SCHEMA_READY.add(key)


# ============================================================ Module A — Sync
def sync_task_dict(t: ClaimSyncTask) -> dict:
    return {
        "task_id": t.task_id, "entity_id": t.entity_id, "assessment_id": t.assessment_id, "trigger": t.trigger,
        "status": t.status, "started_at": chg.iso(t.started_at), "completed_at": chg.iso(t.completed_at),
        "last_error": t.last_error, "retry_count": t.retry_count or 0, "observation_count": t.observation_count or 0,
        "created_at": chg.iso(t.created_at), "updated_at": chg.iso(t.updated_at),
    }


def register_sync_task(db: Session, entity_id: str, assessment_id: str, trigger: str = "AUTO") -> ClaimSyncTask:
    task = db.query(ClaimSyncTask).filter(ClaimSyncTask.assessment_id == assessment_id).first()
    if task is None:
        task = ClaimSyncTask(task_id="csync-" + uuid.uuid4().hex[:12], entity_id=entity_id, assessment_id=assessment_id, trigger=trigger, status="PENDING")
        db.add(task)
        db.commit()
        db.refresh(task)
    return task


def _reconcile_entity_tasks(db: Session, entity_id: str) -> None:
    """A task whose assessment now has observations is COMPLETED (e.g. after another sync processed it)."""
    tasks = db.query(ClaimSyncTask).filter(ClaimSyncTask.entity_id == entity_id, ClaimSyncTask.status != "COMPLETED").all()
    changed = False
    for t in tasks:
        n = db.query(ClaimObservation).filter(ClaimObservation.assessment_id == t.assessment_id).count()
        if n > 0:
            t.status = "COMPLETED"; t.observation_count = n; t.completed_at = _now(); t.last_error = None; t.updated_at = _now()
            changed = True
    if changed:
        db.commit()


def run_sync_task(db: Session, task: ClaimSyncTask, auto_retry: bool = True, trigger: str | None = None) -> ClaimSyncTask | None:
    """Run (or retry) a sync task. Idempotent: observations are never duplicated or rewritten."""
    ensure_claim_ops_schema(db)
    from app.agents.agent5.services.claim_intelligence import ClaimIntelligenceService

    task_id = task.task_id
    attempts = 1 + (AUTO_RETRY_LIMIT if auto_retry else 0)
    current = db.query(ClaimSyncTask).filter(ClaimSyncTask.task_id == task_id).first()
    for attempt in range(attempts):
        current = db.query(ClaimSyncTask).filter(ClaimSyncTask.task_id == task_id).first()
        if current is None:
            return None
        if current.status == "COMPLETED":
            return current
        if attempt > 0 or current.status == "FAILED" or trigger == "RETRY":
            current.retry_count = (current.retry_count or 0) + 1
        if trigger:
            current.trigger = trigger
        current.status = "PROCESSING"; current.started_at = _now(); current.last_error = None; current.updated_at = _now()
        db.commit()
        try:
            ClaimIntelligenceService(db).ensure_processed(current.entity_id)
            count = db.query(ClaimObservation).filter(ClaimObservation.assessment_id == current.assessment_id).count()
            current = db.query(ClaimSyncTask).filter(ClaimSyncTask.task_id == task_id).first()
            current.status = "COMPLETED"; current.completed_at = _now(); current.observation_count = count
            current.last_error = None; current.updated_at = _now()
            db.commit()
            _reconcile_entity_tasks(db, current.entity_id)
            try:
                ensure_match_reviews(db, current.entity_id)
            except Exception:
                db.rollback()
            return current
        except Exception as exc:  # sync failure is recorded on the task; it never propagates to the assessment
            try:
                db.rollback()
            except Exception:
                pass
            current = db.query(ClaimSyncTask).filter(ClaimSyncTask.task_id == task_id).first()
            if current is not None:
                current.status = "FAILED"; current.last_error = sanitize_error(exc); current.updated_at = _now()
                db.commit()
    return db.query(ClaimSyncTask).filter(ClaimSyncTask.task_id == task_id).first()


def on_assessment_created(db: Session, entity_id: str, assessment_id: str) -> ClaimSyncTask | None:
    """Hook called by CorporateRiskService.assess after the snapshot is committed (best-effort, isolated)."""
    ensure_claim_ops_schema(db)
    task = register_sync_task(db, entity_id, assessment_id, trigger="AUTO")
    if task.status == "COMPLETED":
        return task
    return run_sync_task(db, task, auto_retry=True, trigger="AUTO")


def ensure_sync_tasks(db: Session, entity_id: str | None = None, run_pending: bool = True) -> None:
    """Backfill sync tasks for snapshots that existed before Phase 13D (completed or lazily processed)."""
    ensure_claim_ops_schema(db)
    q = db.query(AssessmentSnapshot)
    if entity_id:
        q = q.filter(AssessmentSnapshot.entity_id == entity_id)
    for snap in q.order_by(AssessmentSnapshot.id).all():
        exists = db.query(ClaimSyncTask).filter(ClaimSyncTask.assessment_id == snap.snapshot_id).first()
        if exists is not None:
            continue
        n = db.query(ClaimObservation).filter(ClaimObservation.assessment_id == snap.snapshot_id).count()
        if n > 0:
            db.add(ClaimSyncTask(
                task_id="csync-" + uuid.uuid4().hex[:12], entity_id=snap.entity_id, assessment_id=snap.snapshot_id,
                trigger="BACKFILL", status="COMPLETED", started_at=_now(), completed_at=_now(), observation_count=n,
            ))
            db.commit()
        elif run_pending:
            task = register_sync_task(db, snap.entity_id, snap.snapshot_id, trigger="BACKFILL")
            run_sync_task(db, task, auto_retry=False)
        # if run_pending is False a PENDING task is still registered so the monitor can show it
        elif db.query(ClaimSyncTask).filter(ClaimSyncTask.assessment_id == snap.snapshot_id).first() is None:
            register_sync_task(db, snap.entity_id, snap.snapshot_id, trigger="BACKFILL")


def list_sync_tasks(db: Session, entity_id: str | None = None, status: str | None = None, limit: int = 100, offset: int = 0) -> dict:
    ensure_sync_tasks(db, entity_id)
    q = db.query(ClaimSyncTask)
    if entity_id:
        q = q.filter(ClaimSyncTask.entity_id == entity_id)
    if status:
        q = q.filter(ClaimSyncTask.status == status)
    rows = q.order_by(ClaimSyncTask.id.desc()).all()
    return {"items": [sync_task_dict(t) for t in rows[offset: offset + limit]], "total": len(rows), "limit": limit, "offset": offset}


def get_sync_task(db: Session, task_id: str) -> ClaimSyncTask:
    ensure_claim_ops_schema(db)
    task = db.query(ClaimSyncTask).filter(ClaimSyncTask.task_id == task_id).first()
    if task is None:
        raise LookupError(f"sync task not found: {task_id}")
    return task


def retry_sync_task(db: Session, task_id: str) -> ClaimSyncTask:
    ensure_claim_ops_schema(db)
    task = get_sync_task(db, task_id)
    if task.status == "COMPLETED":
        raise RuntimeError("sync task already completed; completed tasks are not re-run")
    if task.status == "PROCESSING":
        raise RuntimeError("sync task is already processing")
    result = run_sync_task(db, task, auto_retry=False, trigger="RETRY")
    assert result is not None
    return result


def sync_status(db: Session, entity_id: str | None = None) -> dict:
    ensure_sync_tasks(db, entity_id)
    q = db.query(ClaimSyncTask)
    if entity_id:
        q = q.filter(ClaimSyncTask.entity_id == entity_id)
    tasks = q.order_by(ClaimSyncTask.id.desc()).all()
    by = {"PENDING": 0, "PROCESSING": 0, "COMPLETED": 0, "FAILED": 0}
    for t in tasks:
        by[t.status] = by.get(t.status, 0) + 1
    last_success = next((t for t in tasks if t.status == "COMPLETED" and t.completed_at is not None), None)
    return {
        "entity_id": entity_id, "summary": {**by, "total": len(tasks)},
        "last_success": sync_task_dict(last_success) if last_success else None,
        "pending_tasks": [sync_task_dict(t) for t in tasks if t.status in ("PENDING", "PROCESSING")],
        "failed_tasks": [sync_task_dict(t) for t in tasks if t.status == "FAILED"],
        "recent_tasks": [sync_task_dict(t) for t in tasks[:25]],
        "auto_retry_limit": AUTO_RETRY_LIMIT,
        "note": "Automatic claim observation sync runs right after an assessment snapshot is committed. A sync failure never affects the assessment, risk score or evidence confidence; failed tasks can be retried.",
    }


# ============================================================ Module C — Match Review
def ensure_match_reviews(db: Session, entity_id: str | None = None) -> int:
    """Create review records for every POSSIBLE_MATCH / UNCERTAIN observation that has none yet."""
    ensure_claim_ops_schema(db)
    q = db.query(ClaimObservation).filter(
        ClaimObservation.observation_result == "OBSERVED",
        ClaimObservation.match_result.in_(["POSSIBLE_MATCH", "UNCERTAIN"]),
    )
    if entity_id:
        q = q.filter(ClaimObservation.entity_id == entity_id)
    created = 0
    for o in q.order_by(ClaimObservation.id).all():
        exists = db.query(ClaimMatchReviewRecord).filter(ClaimMatchReviewRecord.candidate_persistent_claim_id == o.persistent_claim_id).first()
        if exists is not None:
            continue
        basis = o.match_basis or {}
        cands = [c for c in (basis.get("candidate_persistent_claim_ids") or []) if c]
        if not cands:
            continue
        db.add(ClaimMatchReviewRecord(
            review_id="cmrev-" + uuid.uuid4().hex[:10], entity_id=o.entity_id,
            candidate_persistent_claim_id=o.persistent_claim_id, target_persistent_claim_id=cands[0],
            candidate_persistent_claim_ids=list(cands), observation_id=o.observation_id,
            match_result=o.match_result, match_certainty=o.match_certainty, match_basis=basis,
            status="PENDING_REVIEW",
        ))
        created += 1
    if created:
        db.commit()
    return created


def _review_dict(db: Session, r: ClaimMatchReviewRecord, detail: bool = False) -> dict:
    svc = ci_mod.ClaimIntelligenceService(db)
    cand_pc = db.query(PersistentClaim).filter(PersistentClaim.persistent_claim_id == r.candidate_persistent_claim_id).first()
    tgt_pc = db.query(PersistentClaim).filter(PersistentClaim.persistent_claim_id == r.target_persistent_claim_id).first()
    cand_obs = (
        db.query(ClaimObservation).filter(ClaimObservation.persistent_claim_id == r.candidate_persistent_claim_id).order_by(ClaimObservation.assessment_index).all()
    )
    cand_obs = [o for o in cand_obs if o.observation_result == "OBSERVED"]
    latest_obs = cand_obs[-1] if cand_obs else None
    basis = r.match_basis or {}
    features = basis.get("features") or []
    sim = None
    for f in features:
        if f.get("persistent_claim_id") == r.target_persistent_claim_id:
            sim = f.get("proposition_similarity")
            break
    if sim is None and cand_pc is not None and tgt_pc is not None:
        sim = ci_mod.proposition_similarity(tgt_pc.canonical_proposition, cand_pc.canonical_proposition)
    out = {
        "review_id": r.review_id, "entity_id": r.entity_id, "entity_label": svc._eis.label(r.entity_id),
        "data_nature": chg.classify_data_nature(r.entity_id),
        "candidate_persistent_claim_id": r.candidate_persistent_claim_id,
        "target_persistent_claim_id": r.target_persistent_claim_id,
        "candidate_persistent_claim_ids": r.candidate_persistent_claim_ids or [],
        "observation_id": r.observation_id, "match_result": r.match_result, "match_certainty": r.match_certainty,
        "proposition_similarity": sim, "match_basis": basis,
        "candidate_claim": cand_pc.canonical_proposition if cand_pc else None,
        "target_claim": tgt_pc.canonical_proposition if tgt_pc else None,
        "risk_dimension": cand_pc.risk_dimension if cand_pc else None,
        "event_type": cand_pc.event_type if cand_pc else None,
        "candidate_event_ids": (cand_pc.anchor_event_ids or []) if cand_pc else [],
        "candidate_evidence_ids": (cand_pc.anchor_evidence_ids or []) if cand_pc else [],
        "candidate_lifecycle": cand_pc.current_lifecycle_status if cand_pc else None,
        "target_lifecycle": tgt_pc.current_lifecycle_status if tgt_pc else None,
        "related_evidence": [e["evidence_id"] for e in (svc.observation_dict(latest_obs, include_evidence=True).get("evidence_snapshot") or [])] if latest_obs else [],
        "status": r.status, "decision_reason": r.decision_reason, "reviewed_by": r.reviewed_by,
        "reviewed_at": chg.iso(r.reviewed_at), "created_at": chg.iso(r.created_at),
        "canonical_link": None,
    }
    link = db.query(ClaimCanonicalLink).filter(ClaimCanonicalLink.linked_persistent_claim_id == r.candidate_persistent_claim_id).first()
    if link is not None:
        out["canonical_link"] = {
            "link_id": link.link_id, "canonical_persistent_claim_id": link.canonical_persistent_claim_id,
            "linked_persistent_claim_id": link.linked_persistent_claim_id, "review_id": link.review_id,
            "created_at": chg.iso(link.created_at), "created_by": link.created_by,
        }
    if detail:
        out["comparison"] = _comparison(db, r, cand_pc, tgt_pc)
    return out


def _comparison(db: Session, r: ClaimMatchReviewRecord, cand_pc: PersistentClaim | None, tgt_pc: PersistentClaim | None) -> dict:
    svc = ci_mod.ClaimIntelligenceService(db)
    svc.ensure_processed(r.entity_id)
    cand_detail = svc.persistent_detail(r.candidate_persistent_claim_id) if cand_pc is not None else None
    tgt_detail = svc.persistent_detail(r.target_persistent_claim_id) if tgt_pc is not None else None
    event_ids = set((cand_pc.anchor_event_ids or []) if cand_pc else []) | set((tgt_pc.anchor_event_ids or []) if tgt_pc else [])
    ev_rows = db.query(CorporateRiskEvent).filter(CorporateRiskEvent.event_id.in_(list(event_ids))).all() if event_ids else []
    time_by_event = {e.event_id: chg.iso(e.event_time) for e in ev_rows}
    cand_times = [time_by_event[i] for i in ((cand_pc.anchor_event_ids or []) if cand_pc else []) if time_by_event.get(i)]
    tgt_times = [time_by_event[i] for i in ((tgt_pc.anchor_event_ids or []) if tgt_pc else []) if time_by_event.get(i)]
    same_time = bool(set(cand_times) & set(tgt_times))
    within_2d = False
    for a in cand_times:
        for b in tgt_times:
            da, dbb = chg.as_utc(a), chg.as_utc(b)
            if da and dbb and abs((da - dbb).total_seconds()) <= 2 * 86400:
                within_2d = True
    cand_ev = set((cand_pc.anchor_evidence_ids or []) if cand_pc else [])
    tgt_ev = set((tgt_pc.anchor_evidence_ids or []) if tgt_pc else [])
    basis = r.match_basis or {}
    sim = None
    for f in basis.get("features") or []:
        if f.get("persistent_claim_id") == r.target_persistent_claim_id:
            sim = f.get("proposition_similarity")
            break
    if sim is None and cand_pc is not None and tgt_pc is not None:
        sim = ci_mod.proposition_similarity(tgt_pc.canonical_proposition, cand_pc.canonical_proposition)
    return {
        "candidate": cand_detail,
        "target": tgt_detail,
        "features": {
            "proposition_similarity": sim,
            "event_type_match": bool(cand_pc and tgt_pc and cand_pc.event_type == tgt_pc.event_type),
            "dimension_match": bool(cand_pc and tgt_pc and cand_pc.risk_dimension == tgt_pc.risk_dimension),
            "evidence_overlap": round(len(cand_ev & tgt_ev) / len(cand_ev | tgt_ev), 4) if (cand_ev | tgt_ev) else 0.0,
            "time_consistency": {
                "candidate_event_times": cand_times, "target_event_times": tgt_times,
                "same_event_time": same_time, "within_2_days": within_2d,
                "note": "Informational only: identity is decided by the stable event id or by human review; event time is supporting information, not a match rule outcome.",
            },
            "stable_event_id_match": False,
            "rules": basis.get("rules") or [], "note": basis.get("note"),
            "feature_rows": basis.get("features") or [],
        },
        "decision_options": ["CONFIRM_MATCH", "KEEP_SEPARATE"],
        "note": "CONFIRM_MATCH records a canonical relationship only — the candidate persistent claim keeps its own id, observations and evidence history (nothing is merged, deleted or rewritten).",
    }


def list_match_reviews(db: Session, status: str | None = None, entity_id: str | None = None, match_result: str | None = None,
                       limit: int = 100, offset: int = 0) -> dict:
    ensure_match_reviews(db, entity_id)
    q = db.query(ClaimMatchReviewRecord)
    if status:
        q = q.filter(ClaimMatchReviewRecord.status == status)
    if entity_id:
        q = q.filter(ClaimMatchReviewRecord.entity_id == entity_id)
    if match_result:
        q = q.filter(ClaimMatchReviewRecord.match_result == match_result)
    rows = q.order_by(ClaimMatchReviewRecord.id.desc()).all()
    return {"items": [_review_dict(db, r) for r in rows[offset: offset + limit]], "total": len(rows), "limit": limit, "offset": offset}


def match_review_detail(db: Session, review_id: str) -> dict:
    ensure_match_reviews(db)
    r = db.query(ClaimMatchReviewRecord).filter(ClaimMatchReviewRecord.review_id == review_id).first()
    if r is None:
        raise LookupError(f"match review not found: {review_id}")
    return _review_dict(db, r, detail=True)


def decide_match_review(db: Session, review_id: str, decision: str, reason: str, target_persistent_claim_id: str | None = None,
                        reviewed_by: str | None = None) -> dict:
    """Record a human decision. Idempotent for the same decision; a different decision on a decided review raises 409."""
    ensure_claim_ops_schema(db)
    decision = (decision or "").strip().upper()
    if decision not in ("CONFIRM_MATCH", "KEEP_SEPARATE"):
        raise ValueError("decision must be CONFIRM_MATCH or KEEP_SEPARATE")
    r = db.query(ClaimMatchReviewRecord).filter(ClaimMatchReviewRecord.review_id == review_id).first()
    if r is None:
        raise LookupError(f"match review not found: {review_id}")
    reason = (reason or "").strip()
    new_status = "CONFIRMED_MATCH" if decision == "CONFIRM_MATCH" else "KEPT_SEPARATE"
    if r.status != "PENDING_REVIEW":
        if r.status in (new_status, decision):
            return match_review_detail(db, review_id)  # idempotent repeat of the same decision
        raise RuntimeError(f"match review already decided as {r.status}; decisions are final")
    if not reason:
        raise ValueError("a decision reason is required")
    cands = list(r.candidate_persistent_claim_ids or [r.target_persistent_claim_id])
    target = r.target_persistent_claim_id
    if decision == "CONFIRM_MATCH":
        if target_persistent_claim_id:
            if target_persistent_claim_id not in cands:
                raise ValueError("target_persistent_claim_id is not one of the candidate persistent claims")
            if target_persistent_claim_id == r.candidate_persistent_claim_id:
                raise ValueError("a persistent claim cannot be linked to itself")
            target = target_persistent_claim_id
        r.target_persistent_claim_id = target
        link = db.query(ClaimCanonicalLink).filter(ClaimCanonicalLink.linked_persistent_claim_id == r.candidate_persistent_claim_id).first()
        if link is None:
            db.add(ClaimCanonicalLink(
                link_id="clink-" + uuid.uuid4().hex[:10], entity_id=r.entity_id,
                canonical_persistent_claim_id=target, linked_persistent_claim_id=r.candidate_persistent_claim_id,
                review_id=r.review_id, decision_reason=reason, created_by=reviewed_by,
            ))
    r.status = new_status
    r.decision_reason = reason
    r.reviewed_by = reviewed_by
    r.reviewed_at = _now()
    db.commit()
    return match_review_detail(db, review_id)


# ============================================================ Module D — Operations queries
def _latest_observations(db: Session, entity_id: str | None = None) -> dict[str, ClaimObservation]:
    q = db.query(ClaimObservation)
    if entity_id:
        q = q.filter(ClaimObservation.entity_id == entity_id)
    latest: dict[str, ClaimObservation] = {}
    for o in q.order_by(ClaimObservation.assessment_index, ClaimObservation.id).all():
        latest[o.persistent_claim_id] = o
    return latest


def _pcs(db: Session, entity_id: str | None = None) -> list[PersistentClaim]:
    q = db.query(PersistentClaim)
    if entity_id:
        q = q.filter(PersistentClaim.entity_id == entity_id)
    return q.order_by(PersistentClaim.id).all()


def _res_effective(r: ClaimResolutionRecord) -> bool:
    return bool(r.effective_assessment_id) or r.status == "EFFECTIVE"


def pending_verification(db: Session, entity_id: str | None = None, limit: int = 100, offset: int = 0) -> dict:
    ensure_sync_tasks(db, entity_id)
    svc = ci_mod.ClaimIntelligenceService(db)
    latest = _latest_observations(db, entity_id)
    pc_map = {p.persistent_claim_id: p for p in _pcs(db, entity_id)}
    items = []
    for pc_id, o in latest.items():
        if o.observation_result != "OBSERVED" or o.verification_status != "PENDING_VERIFICATION":
            continue
        pc = pc_map.get(pc_id)
        snap = {r.evidence_id: r for r in svc._obs_evidence_rows(o.observation_id)}
        pending_ids = [eid for eid, r in snap.items() if r.evidence_relationship == "PENDING"]
        items.append({
            "persistent_claim_id": pc_id, "claim": pc.canonical_proposition if pc else o.claim_text,
            "entity_id": o.entity_id, "entity_label": svc._eis.label(o.entity_id),
            "data_nature": chg.classify_data_nature(o.entity_id),
            "risk_dimension": pc.risk_dimension if pc else None, "event_type": pc.event_type if pc else None,
            "verification_status": o.verification_status, "lifecycle_status": o.lifecycle_status_after,
            "latest_assessment_id": o.assessment_id, "latest_observation_id": o.observation_id,
            "pending_evidence_ids": pending_ids or list((o.evidence_status_summary or {}).get("pending", [])),
            "evidence_ids": o.evidence_ids or [], "last_observed_at": chg.iso(o.observed_at),
            "observation_basis": o.observation_basis, "match_result": o.match_result,
        })
    total = len(items)
    return {"items": items[offset: offset + limit], "total": total, "limit": limit, "offset": offset,
            "note": "Persistent claims whose latest observation is OBSERVED with verification status PENDING_VERIFICATION (evidence exists but is pending only)."}


def inactive_claims(db: Session, entity_id: str | None = None, limit: int = 100, offset: int = 0) -> dict:
    ensure_sync_tasks(db, entity_id)
    svc = ci_mod.ClaimIntelligenceService(db)
    items = []
    for pc in _pcs(db, entity_id):
        if pc.current_lifecycle_status != "INACTIVE":
            continue
        obs = svc._observations(pc.persistent_claim_id)
        consecutive = 0
        for o in reversed(obs):
            if o.observation_result == "NOT_OBSERVED" and o.coverage_status == "COVERED":
                consecutive += 1
            else:
                break
        last_obs = obs[-1] if obs else None
        last_observed = next((o for o in reversed(obs) if o.observation_result == "OBSERVED"), None)
        hist_ev = []
        if last_observed is not None:
            hist_ev = [svc.evidence_snapshot_dict(r) for r in svc._obs_evidence_rows(last_observed.observation_id)]
        items.append({
            "persistent_claim_id": pc.persistent_claim_id, "claim": pc.canonical_proposition, "entity_id": pc.entity_id,
            "entity_label": svc._eis.label(pc.entity_id), "data_nature": pc.data_nature,
            "risk_dimension": pc.risk_dimension, "event_type": pc.event_type,
            "current_lifecycle_status": pc.current_lifecycle_status,
            "last_observed_at": chg.iso(pc.last_observed_at), "last_observed_assessment_id": last_observed.assessment_id if last_observed else None,
            "last_observed_verification_status": last_observed.verification_status if last_observed else None,
            "consecutive_covered_not_observed": consecutive,
            "coverage_status": last_obs.coverage_status if last_obs else None,
            "last_observation_assessment_id": last_obs.assessment_id if last_obs else None,
            "inactive_since_assessment_id": next((o.assessment_id for o in obs if o.lifecycle_transition == "INACTIVE" and o.lifecycle_status_after == "INACTIVE"), None),
            "rule": "SYSTEM_ANALYSIS_RULE",
            "inactive_rule": f"SYSTEM_ANALYSIS_RULE · CLAIM_LIFECYCLE_RULES_V1 · INACTIVE after {ci_mod.INACTIVE_AFTER_CONSECUTIVE_COVERED_NOT_OBSERVED} consecutive covered non-observations (recorded snapshot context + available dimension score)",
            "historical_evidence": hist_ev,
            "note": "INACTIVE is a system analysis rule about non-observation under sufficient coverage. It is NOT RESOLVED and does not mean the risk disappeared.",
        })
    total = len(items)
    return {"items": items[offset: offset + limit], "total": total, "limit": limit, "offset": offset,
            "note": "INACTIVE claims are shown with the SYSTEM_ANALYSIS_RULE and are never described as RESOLVED."}


def pending_resolution(db: Session, entity_id: str | None = None, limit: int = 100, offset: int = 0) -> dict:
    ensure_sync_tasks(db, entity_id)
    svc = ci_mod.ClaimIntelligenceService(db)
    q = db.query(ClaimResolutionRecord)
    if entity_id:
        q = q.filter(ClaimResolutionRecord.entity_id == entity_id)
    recs = q.order_by(ClaimResolutionRecord.id.desc()).all()
    pc_map = {p.persistent_claim_id: p for p in _pcs(db, entity_id)}
    pending, effective, manual = [], [], []
    for r in recs:
        d = svc.resolution_dict(r)
        pc = pc_map.get(r.persistent_claim_id)
        d["claim"] = pc.canonical_proposition if pc else None
        d["entity_label"] = svc._eis.label(r.entity_id)
        d["current_claim_lifecycle"] = pc.current_lifecycle_status if pc else None
        d["data_nature"] = chg.classify_data_nature(r.entity_id)
        if _res_effective(r):
            effective.append(d)
        else:
            pending.append(d)
        if (r.basis or "EVIDENCE_BACKED") == "MANUAL_VERIFICATION":
            manual.append(d)
    return {
        "pending": pending[offset: offset + limit], "effective": effective[:20],
        "manual_verification": manual[:50],
        "summary": {"pending": len(pending), "effective": len(effective), "manual_verification": len(manual)},
        "note": "PENDING_EFFECTIVE resolutions were recorded after the latest assessment was processed and apply from a later assessment. MANUAL_VERIFICATION resolutions have no supporting evidence row and rely on the recorded verification notes.",
    }


def operations_overview(db: Session, entity_id: str | None = None) -> dict:
    ensure_sync_tasks(db, entity_id)
    ensure_match_reviews(db, entity_id)
    svc = ci_mod.ClaimIntelligenceService(db)
    pcs = _pcs(db, entity_id)
    latest = _latest_observations(db, entity_id)
    pending_ver = [o for o in latest.values() if o.observation_result == "OBSERVED" and o.verification_status == "PENDING_VERIFICATION"]
    partially = [o for o in latest.values() if o.observation_result == "OBSERVED" and o.verification_status == "PARTIALLY_SUPPORTED"]
    reviews = db.query(ClaimMatchReviewRecord)
    if entity_id:
        reviews = reviews.filter(ClaimMatchReviewRecord.entity_id == entity_id)
    reviews = reviews.all()
    pending_reviews = [r for r in reviews if r.status == "PENDING_REVIEW"]
    res_q = db.query(ClaimResolutionRecord)
    if entity_id:
        res_q = res_q.filter(ClaimResolutionRecord.entity_id == entity_id)
    resolutions = res_q.all()
    tasks_q = db.query(ClaimSyncTask)
    if entity_id:
        tasks_q = tasks_q.filter(ClaimSyncTask.entity_id == entity_id)
    tasks = tasks_q.order_by(ClaimSyncTask.id.desc()).all()
    failed_tasks = [t for t in tasks if t.status == "FAILED"]
    last_success = next((t for t in tasks if t.status == "COMPLETED" and t.completed_at is not None), None)

    obs_q = db.query(ClaimObservation)  # includes NOT_OBSERVED rows: INACTIVE / NOT_OBSERVED are lifecycle changes too
    if entity_id:
        obs_q = obs_q.filter(ClaimObservation.entity_id == entity_id)
    recent_obs = obs_q.order_by(ClaimObservation.id.desc()).limit(60).all()
    pc_map = {p.persistent_claim_id: p for p in pcs}
    recent_changes = []
    for o in recent_obs:
        ct = [c for c in (o.change_types or []) if c != "CONTINUING_CLAIM"]
        if not ct:
            continue
        pc = pc_map.get(o.persistent_claim_id)
        recent_changes.append({
            "observation_id": o.observation_id, "persistent_claim_id": o.persistent_claim_id,
            "claim": pc.canonical_proposition if pc else o.claim_text, "entity_id": o.entity_id,
            "entity_label": svc._eis.label(o.entity_id), "assessment_id": o.assessment_id, "observed_at": chg.iso(o.observed_at),
            "verification_status": o.verification_status, "lifecycle_status_before": o.lifecycle_status_before,
            "lifecycle_status_after": o.lifecycle_status_after, "observation_result": o.observation_result,
            "lifecycle_transition": o.lifecycle_transition, "change_types": ct, "change_explanation": o.change_explanation,
        })
        if len(recent_changes) >= 10:
            break

    return {
        "entity_id": entity_id,
        "kpis": {
            "pending_verification": len(pending_ver),
            "partially_supported": len(partially),
            "possible_match_reviews": sum(1 for r in pending_reviews if r.match_result == "POSSIBLE_MATCH"),
            "uncertain_matches": sum(1 for r in pending_reviews if r.match_result == "UNCERTAIN"),
            "pending_match_reviews": len(pending_reviews),
            "pending_resolutions": sum(1 for r in resolutions if not _res_effective(r)),
            "effective_resolutions": sum(1 for r in resolutions if _res_effective(r)),
            "manual_verification_resolutions": sum(1 for r in resolutions if (r.basis or "EVIDENCE_BACKED") == "MANUAL_VERIFICATION"),
            "inactive_claims": sum(1 for p in pcs if p.current_lifecycle_status == "INACTIVE"),
            "failed_sync_tasks": len(failed_tasks),
            "pending_sync_tasks": sum(1 for t in tasks if t.status in ("PENDING", "PROCESSING")),
            "completed_sync_tasks": sum(1 for t in tasks if t.status == "COMPLETED"),
            "persistent_claims_total": len(pcs),
        },
        "last_successful_sync": sync_task_dict(last_success) if last_success else None,
        "recent_lifecycle_changes": recent_changes,
        "empty": len(pcs) == 0 and len(tasks) == 0,
        "rules_version": ci_mod.CLAIM_LIFECYCLE_RULES_VERSION,
        "note": "All numbers are computed from stored Claim Observations, resolution records, match review records and sync tasks. Operations never modify the Risk Score or Evidence Confidence.",
    }
