"""Agent 6 — Impact & Alert API routes (independent Agent 6 endpoints under /api/agent6).

Agent 6 consumes Agent 5's authoritative corporate risk results read-only. No route here modifies
Agent 5, monitoring pipeline, orchestrator or transaction_fraud_v1 records.
"""
from __future__ import annotations

from contextlib import contextmanager

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.shared.core.database import get_db
from app.agents.agent6.schemas import (
    AlertEscalateRequest,
    AlertEvaluateRequest,
    AlertTransitionRequest,
    CaseChecklistUpdate,
    CaseCreate,
    CaseEscalateRequest,
    CaseEvidenceCreate,
    CaseNoteCreate,
    CaseOutcomeRequest,
    CaseUpdate,
    ClusterBackfillRequest,
    ClusterCloseRequest,
    ClusterDryRunRequest,
    ClusterEscalationRequest,
    ClusterEvaluateRequest,
    ClusterRuleCreate,
    ClusterRuleUpdate,
    EntityRelationshipCreate,
    EntityRelationshipUpdate,
    FacilityCreate,
    FacilityUpdate,
    ImpactCreate,
    RelationshipUpsert,
    RuleUpdate,
    ScenarioCompareRequest,
    ScenarioCreate,
    ScenarioDuplicateRequest,
    ScenarioRunRequest,
    ScenarioUpdate,
    SensitivityAnalysisRequest,
    SensitivityRequest,
    StressTestRequest,
    TransactionCreate,
)
from app.agents.agent6.services import alerts as alerts_mod
from app.agents.agent6.services import cases as cases_mod
from app.agents.agent6.services import cluster_escalation as cluster_escalation_mod
from app.agents.agent6.services import clustering as clustering_mod
from app.agents.agent6.services import core, dashboard as dashboard_mod, demo as demo_mod, impact as impact_mod, relationships as relationships_mod, risk_contribution as risk_contribution_mod, scenario_network as scenario_network_mod, scenarios as scenarios_mod, similarity as similarity_mod

router = APIRouter(prefix="/api/agent6", tags=["agent6"])


@contextmanager
def _errors():
    try:
        yield
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except cluster_escalation_mod.ClusterEscalationFailure as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except IntegrityError as exc:
        # Last-resort DB-constraint conflict mapping (e.g. partial unique index race); never expose SQL/params.
        raise HTTPException(status_code=409, detail="data conflict: the request conflicts with existing records; refresh and retry") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ============================================================ Module 7 — dashboard & entity overview
@router.get("/overview")
def agent6_overview(entity_id: str | None = None, range: str = "30d", start_date: str | None = None, end_date: str | None = None, db: Session = Depends(get_db)) -> dict:
    # A6-01: optional range (24h|7d|30d|90d|all|custom) + custom start_date/end_date filter the derived operations block only;
    # all pre-existing response fields remain all-time and unchanged.
    with _errors():
        return dashboard_mod.dashboard(db, entity_id, range_key=range, start_date=start_date, end_date=end_date)


@router.get("/entities")
def agent6_entities(db: Session = Depends(get_db)) -> dict:
    return dashboard_mod.entities_overview(db)


# ============================================================ Module 1 — banking relationship & exposure
@router.get("/entities/{entity_id}/relationship")
def get_relationship(entity_id: str, db: Session = Depends(get_db)) -> dict:
    return core.exposure_context(db, entity_id)


@router.put("/entities/{entity_id}/relationship")
def put_relationship(entity_id: str, payload: RelationshipUpsert, db: Session = Depends(get_db)) -> dict:
    with _errors():
        core.upsert_relationship(db, entity_id, payload.model_dump(exclude_unset=True))
        return core.exposure_context(db, entity_id)


@router.post("/entities/{entity_id}/facilities", status_code=201)
def add_facility(entity_id: str, payload: FacilityCreate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        f = core.create_facility(db, entity_id, payload.model_dump(exclude_none=True))
        return core.facility_dict(f)


@router.patch("/facilities/{facility_id}")
def patch_facility(facility_id: str, payload: FacilityUpdate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        f = core.update_facility(db, facility_id, payload.model_dump(exclude_unset=True))
        if f is None:
            raise LookupError(f"facility not found: {facility_id}")
        return core.facility_dict(f)


@router.delete("/facilities/{facility_id}")
def remove_facility(facility_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        if not core.delete_facility(db, facility_id):
            raise LookupError(f"facility not found: {facility_id}")
        return {"deleted": facility_id}


@router.post("/entities/{entity_id}/transactions", status_code=201)
def add_transaction_relationship(entity_id: str, payload: TransactionCreate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        x = core.create_transaction_relationship(db, entity_id, payload.model_dump(exclude_none=True))
        return core.transaction_dict(x)


@router.delete("/transactions/{relationship_id}")
def remove_transaction_relationship(relationship_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        if not core.delete_transaction_relationship(db, relationship_id):
            raise LookupError(f"transaction relationship not found: {relationship_id}")
        return {"deleted": relationship_id}


# ============================================================ Module 1 — Wave 2A related-entity network
@router.get("/entities/{entity_id}/relationships")
def list_entity_relationships(entity_id: str, as_of: str | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return relationships_mod.list_relationships(db, entity_id, as_of=core.parse_date(as_of) if as_of else None)


@router.post("/entities/{entity_id}/relationships", status_code=201)
def create_entity_relationship(entity_id: str, payload: EntityRelationshipCreate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return relationships_mod.create_relationship(db, entity_id, payload.model_dump(exclude_none=True), payload.created_by)


@router.patch("/relationships/{relationship_id}")
def patch_entity_relationship(relationship_id: str, payload: EntityRelationshipUpdate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return relationships_mod.update_relationship(db, relationship_id, payload.model_dump(exclude_unset=True))


@router.delete("/relationships/{relationship_id}")
def remove_entity_relationship(relationship_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        if not relationships_mod.delete_relationship(db, relationship_id):
            raise LookupError(f"entity relationship not found: {relationship_id}")
        return {"deleted": relationship_id}


@router.get("/entities/{entity_id}/relationship-graph")
def get_relationship_graph(entity_id: str, depth: int = 2, types: str | None = None, basis: str | None = None,
                           min_confidence: str | None = None, as_of: str | None = None, max_nodes: int = 50,
                           db: Session = Depends(get_db)) -> dict:
    with _errors():
        return relationships_mod.build_relationship_graph(
            db, entity_id, depth=depth, types=types, bases=basis, min_confidence=min_confidence,
            as_of=as_of, max_nodes=max_nodes,
        )


@router.get("/entities/{entity_id}/exposure-network")
def get_exposure_network(entity_id: str, depth: int = 2, types: str | None = None, basis: str | None = None,
                         min_confidence: str | None = None, as_of: str | None = None, max_nodes: int = 50,
                         db: Session = Depends(get_db)) -> dict:
    with _errors():
        return relationships_mod.build_exposure_network(
            db, entity_id, depth=depth, types=types, bases=basis, min_confidence=min_confidence,
            as_of=as_of, max_nodes=max_nodes,
        )


# ============================================================ Module 2 — banking impact assessment
@router.post("/entities/{entity_id}/impact-assessments", status_code=201)
def create_impact_assessment(entity_id: str, payload: ImpactCreate | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        body = payload or ImpactCreate()
        return impact_mod.generate_impact_assessment(db, entity_id, body.assessment_snapshot_id, body.actor)


@router.get("/impact-assessments")
def list_impact_assessments(entity_id: str | None = None, db: Session = Depends(get_db)) -> dict:
    items = impact_mod.list_impact_assessments(db, entity_id)
    return {"items": items, "total": len(items)}


@router.get("/impact-assessments/{impact_id}")
def get_impact_assessment(impact_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return impact_mod.get_impact_assessment(db, impact_id)


# ============================================================ Module 2 — Wave 2B risk contribution & decomposition
@router.get("/entities/{entity_id}/risk-contribution")
def get_risk_contribution(entity_id: str, depth: int = 2, types: str | None = None, basis: str | None = None,
                          min_confidence: str | None = None, as_of: str | None = None, max_nodes: int = 50,
                          event_types: str | None = None, event_window_days: int | None = None,
                          db: Session = Depends(get_db)) -> dict:
    with _errors():
        ev_types = [x.strip() for x in event_types.split(",") if x.strip()] if event_types else None
        return risk_contribution_mod.compute_risk_contribution(
            db, entity_id, depth=depth, types=types, bases=basis, min_confidence=min_confidence,
            as_of=as_of, max_nodes=max_nodes, event_types=ev_types, event_window_days=event_window_days,
        )


# ============================================================ Module 3 — exposure & scenario analysis
@router.post("/entities/{entity_id}/scenarios", status_code=201)
def create_scenario(entity_id: str, payload: ScenarioCreate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenarios_mod.create_scenario(db, entity_id, payload.model_dump(exclude_none=True), payload.created_by)


@router.get("/entities/{entity_id}/scenarios")
def list_scenarios(entity_id: str, db: Session = Depends(get_db)) -> dict:
    return scenarios_mod.list_scenarios(db, entity_id)


@router.post("/entities/{entity_id}/scenarios/sensitivity")
def scenario_sensitivity(entity_id: str, payload: SensitivityRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenarios_mod.sensitivity_preview(db, entity_id, payload.model_dump(exclude_none=True))


# ============================================================ Module 3 — Wave 2C scenario builder / stress / sensitivity / comparison
@router.post("/entities/{entity_id}/scenarios/stress-test")
def scenario_stress_test(entity_id: str, payload: StressTestRequest | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenario_network_mod.stress_test(db, entity_id, payload.model_dump(exclude_none=True) if payload else {})


@router.post("/entities/{entity_id}/scenarios/sensitivity-analysis")
def scenario_sensitivity_analysis(entity_id: str, payload: SensitivityAnalysisRequest | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenario_network_mod.sensitivity_analysis(db, entity_id, payload.model_dump(exclude_none=True) if payload else {})


@router.post("/entities/{entity_id}/scenarios/compare")
def scenario_compare(entity_id: str, payload: ScenarioCompareRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenario_network_mod.compare_scenarios(db, entity_id, payload.scenario_ids)


@router.get("/scenarios/{scenario_id}")
def get_scenario(scenario_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenarios_mod.get_scenario(db, scenario_id)


@router.patch("/scenarios/{scenario_id}")
def patch_scenario(scenario_id: str, payload: ScenarioUpdate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenario_network_mod.edit_scenario(db, scenario_id, payload.model_dump(exclude_unset=True))


@router.post("/scenarios/{scenario_id}/duplicate", status_code=201)
def duplicate_scenario(scenario_id: str, payload: ScenarioDuplicateRequest | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenario_network_mod.duplicate_scenario(db, scenario_id, payload.model_dump(exclude_none=True) if payload else {})


@router.post("/scenarios/{scenario_id}/run")
def run_scenario(scenario_id: str, payload: ScenarioRunRequest | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenario_network_mod.run_scenario(db, scenario_id, payload.model_dump(exclude_none=True) if payload else {})


@router.get("/scenarios/{scenario_id}/runs")
def list_scenario_runs(scenario_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return scenario_network_mod.list_scenario_runs(db, scenario_id)


@router.delete("/scenarios/{scenario_id}")
def remove_scenario(scenario_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        if not scenarios_mod.delete_scenario(db, scenario_id):
            raise LookupError(f"scenario not found: {scenario_id}")
        return {"deleted": scenario_id}


# ============================================================ Module 4 — prioritisation & early warning
@router.get("/alert-rules")
def list_alert_rules(db: Session = Depends(get_db)) -> dict:
    rules = alerts_mod.list_rules(db)
    return {"items": rules, "total": len(rules)}


@router.patch("/alert-rules/{rule_id}")
def patch_alert_rule(rule_id: str, payload: RuleUpdate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return alerts_mod.update_rule(db, rule_id, payload.model_dump(exclude_unset=True))


@router.post("/entities/{entity_id}/alerts/evaluate")
def evaluate_alerts(entity_id: str, payload: AlertEvaluateRequest | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        body = payload or AlertEvaluateRequest()
        return alerts_mod.evaluate_alerts(db, entity_id, body.impact_id, body.scenario_id, body.actor)


@router.get("/alerts")
def list_alerts(entity_id: str | None = None, status: str | None = None, severity: str | None = None, priority: str | None = None,
                q: str | None = None, limit: int = 200, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return alerts_mod.list_alerts(db, entity_id, status, severity, priority, q, limit)


@router.get("/alerts/{alert_id}")
def get_alert(alert_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return alerts_mod.get_alert(db, alert_id)


@router.get("/alerts/{alert_id}/history")
def get_alert_history(alert_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return alerts_mod.alert_history(db, alert_id)


@router.get("/alerts/{alert_id}/similar")
def get_similar_alerts(alert_id: str, limit: int = 50, include_contextual_matches: bool = True, db: Session = Depends(get_db)) -> dict:
    # A6-02: deterministic, read-only similar-alert intelligence scoped to the source alert's enterprise.
    with _errors():
        return similarity_mod.similar_alerts(db, alert_id, limit=limit, include_contextual_matches=include_contextual_matches)


@router.post("/alerts/{alert_id}/transitions")
def transition_alert(alert_id: str, payload: AlertTransitionRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return alerts_mod.transition_alert(db, alert_id, payload.action, note=payload.note, actor=payload.actor,
                                           resolution_summary=payload.resolution_summary, resolution_outcome=payload.resolution_outcome)


@router.post("/alerts/{alert_id}/escalate")
def escalate_alert(alert_id: str, payload: AlertEscalateRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return alerts_mod.escalate_alert(db, alert_id, payload.reason, payload.actor)


# ============================================================ Module 4 — alert clustering (A6-03)
@router.get("/cluster-rules")
def list_cluster_rules(db: Session = Depends(get_db)) -> dict:
    rules = clustering_mod.list_cluster_rules(db)
    return {"items": rules, "total": len(rules),
            "group_by_fields": clustering_mod.GROUP_BY_FIELDS,
            "group_by_labels": clustering_mod.GROUP_BY_FIELD_LABELS,
            "match_criteria_keys": sorted(clustering_mod.MATCH_CRITERIA_KEYS),
            "time_window_hours_range": {"min": clustering_mod.MIN_TIME_WINDOW_HOURS, "max": clustering_mod.MAX_TIME_WINDOW_HOURS},
            "note": "Cluster rules are Agent 6 stored configuration. Evaluation is deterministic and clustered alerts remain independent; no alert is deleted or status-changed by clustering."}


@router.post("/cluster-rules", status_code=201)
def create_cluster_rule(payload: ClusterRuleCreate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.create_cluster_rule(db, payload.model_dump(exclude_none=True))


@router.patch("/cluster-rules/{rule_id}")
def patch_cluster_rule(rule_id: str, payload: ClusterRuleUpdate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.update_cluster_rule(db, rule_id, payload.model_dump(exclude_unset=True))


@router.post("/cluster-rules/{rule_id}/dry-run")
def dry_run_cluster_rule(rule_id: str, payload: ClusterDryRunRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.dry_run_rule(db, rule_id, payload.model_dump(exclude_none=True))


@router.post("/cluster-rules/{rule_id}/backfill")
def backfill_cluster_rule(rule_id: str, payload: ClusterBackfillRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.backfill_rule(db, rule_id, payload.model_dump(exclude_none=True))


@router.post("/entities/{entity_id}/clusters/evaluate")
def evaluate_alert_clusters(entity_id: str, payload: ClusterEvaluateRequest | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        body = payload.model_dump(exclude_none=True) if payload is not None else {}
        return clustering_mod.evaluate_clusters(db, entity_id, body)


@router.get("/clusters")
def list_alert_clusters(entity_id: str | None = None, status: str | None = None, rule_id: str | None = None,
                        severity: str | None = None, q: str | None = None, from_date: str | None = None,
                        to_date: str | None = None, sort: str = "latest_desc", limit: int = 50, offset: int = 0,
                        db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.list_clusters(db, entity_id=entity_id, status=status, rule_id=rule_id, severity=severity,
                                            q=q, from_date=from_date, to_date=to_date, sort=sort, limit=limit, offset=offset)


@router.get("/clusters/{cluster_id}")
def get_alert_cluster(cluster_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.get_cluster(db, cluster_id)


@router.get("/clusters/{cluster_id}/members")
def get_alert_cluster_members(cluster_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.cluster_members(db, cluster_id)


@router.get("/clusters/{cluster_id}/graph")
def get_alert_cluster_graph(cluster_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.cluster_graph(db, cluster_id)


@router.get("/clusters/{cluster_id}/explainability")
def get_alert_cluster_explainability(cluster_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return clustering_mod.cluster_explainability(db, cluster_id)


@router.post("/clusters/{cluster_id}/close")
def close_alert_cluster(cluster_id: str, payload: ClusterCloseRequest | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        body = payload.model_dump(exclude_none=True) if payload is not None else {}
        return clustering_mod.close_cluster(db, cluster_id, body)


# ============================================================ Module 6 — cluster-to-case escalation (A6-03)
@router.post("/clusters/{cluster_id}/escalate")
def escalate_alert_cluster(cluster_id: str, payload: ClusterEscalationRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        body = payload.model_dump(exclude_none=True)
        return cluster_escalation_mod.escalate_cluster(db, cluster_id, body, body.get("actor"))


@router.get("/clusters/{cluster_id}/escalation")
def get_alert_cluster_escalation(cluster_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cluster_escalation_mod.get_cluster_escalation(db, cluster_id)


@router.get("/clusters/{cluster_id}/escalations")
def get_alert_cluster_escalation_history(cluster_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cluster_escalation_mod.get_cluster_escalation_history(db, cluster_id)


@router.get("/clusters/{cluster_id}/case")
def get_alert_cluster_case(cluster_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cluster_escalation_mod.get_cluster_case(db, cluster_id)


# ============================================================ Module 6 — investigation & case management
@router.post("/alerts/{alert_id}/cases", status_code=201)
def create_case(alert_id: str, payload: CaseCreate | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        body = payload or CaseCreate()
        data = body.model_dump(exclude_none=True)
        return cases_mod.create_case(db, alert_id, data, body.actor)


@router.get("/cases")
def list_cases(entity_id: str | None = None, status: str | None = None, assigned_to: str | None = None,
               overdue: bool | None = None, alert_id: str | None = None, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cases_mod.list_cases(db, entity_id, status, assigned_to, overdue, alert_id)


@router.get("/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cases_mod.get_case(db, case_id)


@router.get("/cases/{case_id}/clusters")
def get_case_clusters(case_id: str, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cluster_escalation_mod.get_case_clusters(db, case_id)


@router.patch("/cases/{case_id}")
def patch_case(case_id: str, payload: CaseUpdate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        data = payload.model_dump(exclude_unset=True)
        actor = data.pop("actor", None)
        return cases_mod.update_case(db, case_id, data, actor)


@router.post("/cases/{case_id}/checklist/{item_id}")
def patch_case_checklist(case_id: str, item_id: str, payload: CaseChecklistUpdate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cases_mod.update_checklist_item(db, case_id, item_id, payload.model_dump(exclude_unset=True), payload.actor)


@router.post("/cases/{case_id}/notes")
def add_case_note(case_id: str, payload: CaseNoteCreate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cases_mod.add_note(db, case_id, payload.model_dump(exclude_none=True), payload.author)


@router.post("/cases/{case_id}/evidence")
def add_case_evidence(case_id: str, payload: CaseEvidenceCreate, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cases_mod.add_evidence(db, case_id, payload.model_dump(exclude_none=True), payload.added_by)


@router.post("/cases/{case_id}/escalate")
def escalate_case(case_id: str, payload: CaseEscalateRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cases_mod.escalate_case(db, case_id, payload.model_dump(exclude_none=True), payload.actor)


@router.post("/cases/{case_id}/outcome")
def case_outcome(case_id: str, payload: CaseOutcomeRequest, db: Session = Depends(get_db)) -> dict:
    with _errors():
        return cases_mod.record_outcome(db, case_id, payload.model_dump(exclude_none=True), payload.completed_by)


# ============================================================ Demo seeding (clearly HYPOTHETICAL)
@router.post("/demo/hypothetical")
def agent6_hypothetical_demo(db: Session = Depends(get_db)) -> dict:
    with _errors():
        return demo_mod.seed_hypothetical_impact_demo(db)
