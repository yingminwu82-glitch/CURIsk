"""Corporate risk assessment API routes (corporate_risk_v1).

Thin route layer: no business logic, no direct scoring. All work is delegated
to ``CorporateRiskService`` via dependency injection, per the FastAPI rules.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.shared.core.database import get_db
from app.agents.agent5.schemas.change_intelligence import ChangeExplainRequest
from app.agents.agent5.schemas.claim_intelligence import ClaimEvolutionExplainRequest, ClaimSyncRequest, MatchReviewDecision, ResolutionCreate
from app.agents.agent5.schemas.corporate import (
    AssessRequest,
    AssessmentSnapshotRead,
    CorporateAssessmentResponse,
    CorporateExplanationResponse,
    EvidenceInput,
    RiskEventInput,
)
from app.agents.agent5.schemas.evidence_intelligence import EvidenceExplainRequest
from app.agents.agent5.services.change_demo import seed_hypothetical_change_scenario
from app.agents.agent5.services.change_service import RiskChangeService
from app.agents.agent5.services.claim_demo import seed_hypothetical_claim_scenarios, seed_hypothetical_operations_demo
from app.agents.agent5.services.claim_intelligence import ClaimIntelligenceService
from app.agents.agent5.services import claim_operations as claim_ops
from app.agents.agent5.services.deepseek_adapter import get_corporate_llm
from app.agents.agent5.services.evidence_intelligence import EvidenceIntelligenceService
from app.agents.agent5.services.service import CorporateRiskService

router = APIRouter(prefix="/api/corporate", tags=["corporate-risk"])


def get_corporate_risk_service(db: Session = Depends(get_db)) -> CorporateRiskService:
    return CorporateRiskService(db)


def get_risk_change_service(db: Session = Depends(get_db)) -> RiskChangeService:
    return RiskChangeService(db)


def get_evidence_intelligence_service(db: Session = Depends(get_db)) -> EvidenceIntelligenceService:
    return EvidenceIntelligenceService(db)


def get_claim_intelligence_service(db: Session = Depends(get_db)) -> ClaimIntelligenceService:
    return ClaimIntelligenceService(db)


@router.post("/events")
def ingest_events(
    payload: list[RiskEventInput],
    service: CorporateRiskService = Depends(get_corporate_risk_service),
) -> dict:
    return service.ingest_events([event.model_dump() for event in payload])


@router.post("/evidence")
def ingest_evidence(
    payload: list[EvidenceInput],
    service: CorporateRiskService = Depends(get_corporate_risk_service),
) -> dict:
    return service.ingest_evidence([evidence.model_dump() for evidence in payload])


@router.post("/entities/{entity_id}/assess", response_model=CorporateAssessmentResponse)
def assess_entity(
    entity_id: str,
    payload: AssessRequest,
    service: CorporateRiskService = Depends(get_corporate_risk_service),
) -> CorporateAssessmentResponse:
    try:
        return service.assess(entity_id, payload.weights, payload.dimension_scores)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/entities/{entity_id}/explain", response_model=CorporateExplanationResponse)
async def explain_entity(
    entity_id: str,
    payload: AssessRequest,
    service: CorporateRiskService = Depends(get_corporate_risk_service),
) -> CorporateExplanationResponse:
    try:
        return await service.explain(entity_id, payload.weights, payload.dimension_scores, llm=get_corporate_llm())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/demo", response_model=CorporateAssessmentResponse)
def run_demo(
    service: CorporateRiskService = Depends(get_corporate_risk_service),
) -> CorporateAssessmentResponse:
    return service.run_demo()


@router.get("/entities/{entity_id}/latest", response_model=CorporateAssessmentResponse)
def latest_entity(
    entity_id: str,
    service: CorporateRiskService = Depends(get_corporate_risk_service),
) -> CorporateAssessmentResponse:
    try:
        return service.latest(entity_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/history", response_model=list[AssessmentSnapshotRead])
def entity_history(
    entity_id: str,
    service: CorporateRiskService = Depends(get_corporate_risk_service),
) -> list[AssessmentSnapshotRead]:
    return service.history(entity_id)


# --- Phase 13A: Risk Change Intelligence (additive Agent 5 endpoints) ---------
@router.get("/entities")
def list_assessed_entities(service: RiskChangeService = Depends(get_risk_change_service)) -> list[dict]:
    """Entities that have at least one recorded assessment snapshot."""
    return service.list_entities()


@router.get("/entities/{entity_id}/risk-changes")
def list_risk_change_pairs(entity_id: str, service: RiskChangeService = Depends(get_risk_change_service)) -> dict:
    """Snapshots of the entity plus consecutive comparable snapshot pairs."""
    return service.list_pairs(entity_id)


@router.get("/entities/{entity_id}/risk-changes/compare")
def compare_risk_change(
    entity_id: str,
    previous_snapshot_id: str | None = None,
    current_snapshot_id: str | None = None,
    service: RiskChangeService = Depends(get_risk_change_service),
) -> dict:
    """Deterministic risk-change decomposition between two real snapshots (default: last two)."""
    try:
        return service.compare(entity_id, previous_snapshot_id, current_snapshot_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/entities/{entity_id}/risk-changes/explain")
async def explain_risk_change(
    entity_id: str,
    payload: ChangeExplainRequest,
    service: RiskChangeService = Depends(get_risk_change_service),
) -> dict:
    """Grounded narrative explanation of the risk change (LLM optional; deterministic fallback)."""
    try:
        return await service.explain(
            entity_id, payload.previous_snapshot_id, payload.current_snapshot_id, llm=get_corporate_llm()
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/demo/hypothetical-change")
def seed_hypothetical_change(
    db: Session = Depends(get_db),
) -> dict:
    """Create (idempotently) the clearly-labelled HYPOTHETICAL change demo scenario."""
    return seed_hypothetical_change_scenario(db)


# --- Phase 13B: Evidence-to-Risk Intelligence (additive Agent 5 endpoints) ---
@router.get("/entities/{entity_id}/evidence-graph")
def evidence_graph(
    entity_id: str,
    assessment_id: str | None = None,
    dimension: str | None = None,
    evidence_status: str | None = None,
    claim_id: str | None = None,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    """Evidence provenance graph: Assessment → Dimension → Driver → Event → Evidence → Source."""
    try:
        return service.build_graph(entity_id, assessment_id, dimension, evidence_status, claim_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/claims")
def evidence_claims(
    entity_id: str,
    assessment_id: str | None = None,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    """Risk claims generated from the events in the assessment scope, with deterministic verification status."""
    try:
        return service.claims(entity_id, assessment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/claims/{claim_id}")
def evidence_claim_detail(
    entity_id: str,
    claim_id: str,
    assessment_id: str | None = None,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    try:
        return service.claim_detail(entity_id, claim_id, assessment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/evidence-quality")
def evidence_quality(
    entity_id: str,
    assessment_id: str | None = None,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    """Evidence quality intelligence: traceability, independence, support, temporal relevance, conflict."""
    try:
        return service.build_quality(entity_id, assessment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/evidence-gaps")
def evidence_gaps(
    entity_id: str,
    assessment_id: str | None = None,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    """Evidence gap detection grouped by risk dimension."""
    try:
        return service.build_gaps(entity_id, assessment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/audit-trails")
def audit_trails(
    entity_id: str,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    """List of assessment snapshots with their evidence-context status (RECORDED_CONTEXT vs LEGACY_CONTEXT_UNAVAILABLE)."""
    trails = service.list_audit_trails(entity_id)
    return {
        "entity_id": entity_id,
        "label": service.label(entity_id),
        "trails": trails,
        "recorded_count": sum(1 for t in trails if t["context_status"] == "RECORDED_CONTEXT"),
        "legacy_count": sum(1 for t in trails if t["context_status"] == "LEGACY_CONTEXT_UNAVAILABLE"),
    }


@router.get("/entities/{entity_id}/audit-trail/{snapshot_id}")
def audit_trail(
    entity_id: str,
    snapshot_id: str,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    """Assessment evidence audit trail for one assessment snapshot."""
    try:
        return service.build_audit_trail(entity_id, snapshot_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/entities/{entity_id}/evidence-explain")
async def evidence_explain(
    entity_id: str,
    payload: EvidenceExplainRequest,
    service: EvidenceIntelligenceService = Depends(get_evidence_intelligence_service),
) -> dict:
    """Grounded AI evidence explanation (LLM optional; deterministic rule-based fallback; 6 grounding checks)."""
    try:
        return await service.explain(entity_id, payload.assessment_id, payload.claim_id, llm=get_corporate_llm())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# --- Phase 13C: Persistent Claim & Temporal Risk Intelligence (additive Agent 5 endpoints) ---
@router.post("/claims/persistent/sync")
def sync_persistent_claims(payload: ClaimSyncRequest, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    """Create immutable claim observations for every assessment of the entity that has none yet."""
    return service.ensure_processed(payload.entity_id)


@router.get("/claims/persistent")
def list_persistent_claims(
    entity_id: str | None = None,
    lifecycle_status: str | None = None,
    dimension: str | None = None,
    change_type: str | None = None,
    assessment_id: str | None = None,
    limit: int = 200,
    offset: int = 0,
    service: ClaimIntelligenceService = Depends(get_claim_intelligence_service),
) -> dict:
    """Persistent risk claims (optionally filtered). Observations for the entity are processed lazily."""
    try:
        return service.list_persistent(entity_id, lifecycle_status, dimension, change_type, assessment_id, limit, offset)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/claims/persistent/{persistent_claim_id}")
def persistent_claim_detail(persistent_claim_id: str, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    """Persistent claim detail: observations, evidence evolution, timeline, match explanation, limitations."""
    try:
        return service.persistent_detail(persistent_claim_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/claims/persistent/{persistent_claim_id}/observations")
def persistent_claim_observations(persistent_claim_id: str, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    try:
        return service.observations(persistent_claim_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/claims/persistent/{persistent_claim_id}/timeline")
def persistent_claim_timeline(persistent_claim_id: str, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    try:
        return service.timeline(persistent_claim_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/claims/persistent/{persistent_claim_id}/evidence-evolution")
def persistent_claim_evidence_evolution(persistent_claim_id: str, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    try:
        return service.evidence_evolution(persistent_claim_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/claims/persistent/{persistent_claim_id}/resolutions", status_code=201)
def record_claim_resolution(persistent_claim_id: str, payload: ResolutionCreate, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    """Record an explicit resolution result (the only path, with explicit resolution evidence, to lifecycle RESOLVED).

    Phase 13D: validated resolution management; evidence ids must exist for the same entity; MANUAL_VERIFICATION
    requires detailed verification notes; becomes effective from a later assessment (409 when targeting a processed one).
    """
    try:
        claim_ops.ensure_claim_ops_schema(service.db)
        return service.record_resolution(
            persistent_claim_id, payload.assessment_id, payload.resolution_note, payload.evidence_ids, payload.recorded_by,
            resolution_type=payload.resolution_type, resolution_reason=payload.resolution_reason,
            resolution_description=payload.resolution_description, verification_notes=payload.verification_notes,
            resolution_date=payload.resolution_date,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/claims/persistent/{persistent_claim_id}/resolutions")
def list_claim_resolutions(persistent_claim_id: str, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    """Resolution history for a persistent claim (types, reason, supporting evidence, status, effective assessment)."""
    try:
        claim_ops.ensure_claim_ops_schema(service.db)
        return service.resolutions(persistent_claim_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/claim-changes")
def entity_claim_changes(entity_id: str, assessment_id: str | None = None, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    """Claim changes of the given assessment (default: latest) against the previous chronological assessment."""
    try:
        return service.claim_changes_for_assessment(entity_id, assessment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/claim-compare")
def entity_claim_compare(
    entity_id: str,
    previous_assessment_id: str | None = None,
    current_assessment_id: str | None = None,
    service: ClaimIntelligenceService = Depends(get_claim_intelligence_service),
) -> dict:
    """Pairwise comparison of persistent claims and evidence between any two assessments (default: last two)."""
    try:
        return service.pairwise(entity_id, previous_assessment_id, current_assessment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/claim-lifecycle-overview")
def entity_claim_lifecycle_overview(entity_id: str, assessment_id: str | None = None, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    try:
        return service.lifecycle_overview(entity_id, assessment_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/entities/{entity_id}/claim-longitudinal")
def entity_claim_longitudinal(entity_id: str, persistent_claim_id: str | None = None, service: ClaimIntelligenceService = Depends(get_claim_intelligence_service)) -> dict:
    try:
        return service.longitudinal(entity_id, persistent_claim_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/entities/{entity_id}/claim-evolution-explain")
async def entity_claim_evolution_explain(
    entity_id: str,
    payload: ClaimEvolutionExplainRequest,
    service: ClaimIntelligenceService = Depends(get_claim_intelligence_service),
) -> dict:
    """Grounded AI explanation of claim lifecycle / evidence evolution (deterministic fallback; 9 grounding checks)."""
    try:
        return await service.explain(
            entity_id, payload.previous_assessment_id, payload.current_assessment_id,
            payload.persistent_claim_id, payload.assessment_id, llm=get_corporate_llm(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/demo/hypothetical-claims")
def seed_hypothetical_claims(db: Session = Depends(get_db)) -> dict:
    """Create (idempotently) the clearly-labelled HYPOTHETICAL persistent-claim demo scenarios."""
    return seed_hypothetical_claim_scenarios(db)


# --- Phase 13D: Claim Lifecycle Operations & Management (additive Agent 5 endpoints) ---
@router.get("/claims/sync/tasks")
def list_claim_sync_tasks(entity_id: str | None = None, status: str | None = None, limit: int = 100, offset: int = 0, db: Session = Depends(get_db)) -> dict:
    """Claim observation sync tasks (PENDING / PROCESSING / COMPLETED / FAILED), newest first."""
    try:
        claim_ops.ensure_sync_tasks(db, entity_id)
        return claim_ops.list_sync_tasks(db, entity_id, status, limit, offset)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/claims/sync/tasks/{task_id}")
def get_claim_sync_task(task_id: str, db: Session = Depends(get_db)) -> dict:
    try:
        return claim_ops.sync_task_dict(claim_ops.get_sync_task(db, task_id))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/claims/sync/tasks/{task_id}/retry")
def retry_claim_sync_task(task_id: str, db: Session = Depends(get_db)) -> dict:
    """Retry a failed sync task (idempotent observation processing; completed tasks are not re-run)."""
    try:
        return claim_ops.sync_task_dict(claim_ops.retry_sync_task(db, task_id))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/claims/match-reviews")
def list_claim_match_reviews(status: str | None = None, entity_id: str | None = None, match_result: str | None = None,
                             limit: int = 100, offset: int = 0, db: Session = Depends(get_db)) -> dict:
    """Human review queue for POSSIBLE_MATCH / UNCERTAIN identity candidates."""
    try:
        return claim_ops.list_match_reviews(db, status, entity_id, match_result, limit, offset)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/claims/match-reviews/{review_id}")
def get_claim_match_review(review_id: str, db: Session = Depends(get_db)) -> dict:
    """Match review detail with side-by-side comparison (candidate vs existing persistent claim) and match basis."""
    try:
        return claim_ops.match_review_detail(db, review_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/claims/match-reviews/{review_id}/decision")
def decide_claim_match_review(review_id: str, payload: MatchReviewDecision, db: Session = Depends(get_db)) -> dict:
    """Record CONFIRM_MATCH (canonical relationship; no merge, history preserved) or KEEP_SEPARATE."""
    try:
        return claim_ops.decide_match_review(db, review_id, payload.decision, payload.reason, payload.target_persistent_claim_id, payload.reviewed_by)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/claims/operations/overview")
def claim_operations_overview(entity_id: str | None = None, db: Session = Depends(get_db)) -> dict:
    return claim_ops.operations_overview(db, entity_id)


@router.get("/claims/operations/pending-verification")
def claim_operations_pending_verification(entity_id: str | None = None, limit: int = 100, offset: int = 0, db: Session = Depends(get_db)) -> dict:
    return claim_ops.pending_verification(db, entity_id, limit, offset)


@router.get("/claims/operations/pending-resolution")
def claim_operations_pending_resolution(entity_id: str | None = None, limit: int = 100, offset: int = 0, db: Session = Depends(get_db)) -> dict:
    return claim_ops.pending_resolution(db, entity_id, limit, offset)


@router.get("/claims/operations/inactive")
def claim_operations_inactive(entity_id: str | None = None, limit: int = 100, offset: int = 0, db: Session = Depends(get_db)) -> dict:
    return claim_ops.inactive_claims(db, entity_id, limit, offset)


@router.get("/claims/operations/sync-status")
def claim_operations_sync_status(entity_id: str | None = None, db: Session = Depends(get_db)) -> dict:
    return claim_ops.sync_status(db, entity_id)


@router.post("/demo/hypothetical-operations")
def seed_hypothetical_operations(db: Session = Depends(get_db)) -> dict:
    """Create (idempotently) the clearly-labelled HYPOTHETICAL match-review and resolution demo scenarios."""
    return seed_hypothetical_operations_demo(db)
