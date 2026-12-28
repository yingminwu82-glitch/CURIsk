# A6-04 — Actual Architecture & Dependency Map

**Audit date:** 2026-12-26/27
**Scope:** Agent 6 Module 04 (Risk Prioritisation & Early Warning), Module 06 (Investigation Cases), Module 07 (Alert Lifecycle & Impact Dashboard).
All edges below are taken from the current source code (not inferred from file names). Legend:
**[CALL]** direct runtime call/HTTP request; **[READ]** read-only DB data dependency; **[WRITE]** database write inside the same transaction; **[UI]** UI-only navigation/state relation (no backend dependency).

## 1. End-to-end call graph

```mermaid
flowchart LR
  subgraph FE[Agent 6 Frontend]
    W[Agent6Workspace.tsx]
    P[PrioritisationPage.tsx]
    D[AlertDetailDrawer.tsx]
    S[SimilarAlertIntelligence.tsx]
    SG[SimilarAlertGraph.tsx]
    CR[ClusterRulesPanel.tsx]
    CI[ClusterIntelligencePanel.tsx]
    CS[CasesPage.tsx]
    DP[DashboardPage.tsx]
    OI[OperationsIntelligence.tsx]
    API[services/agent6Api.ts]
  end
  subgraph BE[Agent 6 Backend routes.py]
    R1[GET /api/agent6/alerts/id/similar]
    R2[/api/agent6/cluster-rules*]
    R3[POST /entities/id/clusters/evaluate]
    R4[/api/agent6/clusters*]
    R5[POST /clusters/id/escalate]
    R6[POST /alerts/id/cases + /cases*]
    R7[GET /api/agent6/overview]
  end
  subgraph SVC[Agent 6 services]
    SIM[similarity.py]
    CL[clustering.py]
    CE[cluster_escalation.py]
    CASE[cases.py]
    AL[alerts.py]
    OP[operations.py]
    DASH[dashboard.py]
    CORE[core.py]
  end
  subgraph DB[SQLite]
    A6[(a6_alerts / a6_alert_events / a6_investigation_cases)]
    CLT[(a6_alert_cluster_rules / clusters / memberships / escalations / escalation_attempts)]
    A5[(corporate_risk_events / corporate_evidence / corporate_assessment_snapshots / a6_credit_facilities / a6_impact_assessments / a6_alert_rules)]
  end

  W -->|[UI] nav module/tab| P
  W -->|[UI] nav cases| CS
  W -->|[UI] nav dashboard| DP
  P -->|[CALL] overview?range| API
  P -->|[CALL] alerts/similar/clusters*| API
  D -->|[CALL] AlertDetailDrawer only when showSimilarAlerts| S
  S -->|[CALL] similarAlerts| API
  S -->|[UI] renders| SG
  CI -->|[CALL] clusterDetail/evaluate/rules/escalate/close| API
  CI -->|[UI] renders cluster graph via roleCaption| SG
  CR -->|[CALL] clusterRules create/update/dry-run/backfill| API
  CS -->|[CALL] cases + caseClusters| API
  DP -->|[CALL] overview?range| API
  DP -->|[UI] renders| OI
  API --> R1 & R2 & R3 & R4 & R5 & R6 & R7

  R1 -->|[CALL] similarity.similar_alerts L531| SIM
  R2 -->|[CALL] clustering.* rules L277-354, dry_run L1044, backfill L1002| CL
  R3 -->|[CALL] clustering.evaluate_clusters L964 -> _evaluate L783| CL
  R4 -->|[CALL] clustering.list/get/members/graph/explainability/close L1291-1540| CL
  R5 -->|[CALL] cluster_escalation.escalate_cluster L207| CE
  R4/R5/R6 -->|"[CALL] escalation status/history/case/case clusters L358-430"| CE
  R6 -->|[CALL] cases.*| CASE
  R7 -->|[CALL] dashboard.dashboard -> operations.build_operations L741| DASH --> OP

  SIM -->|[READ] same-enterprise A6Alert rows + reference validation| A6 & A5
  CL -->|[READ/WRITE] A6Alert read; cluster tables write in one commit| A6 & CLT
  CL -->|[READ] validated same-enterprise event/evidence/facility/impact/snapshot/rule refs via similarity.existing_reference_ids L166| A5
  CE -->|[READ] cluster/members/alert/case pre-checks| CLT & A6
  CE -->|[CALL] cases.create_case(..., commit=False) L84| CASE
  CE -->|[WRITE] escalation + COMPLETED attempt + cluster status in same transaction| CLT
  CE -->|[READ] existing cases for active-case guard; CREATE case anchor alert status/event| A6
  CASE -->|[READ/WRITE] A6InvestigationCase, A6Alert status/events| A6
  OP -->|[READ] A6Alert rows + CorporateRiskEvent.event_time via load_linked_event_times L182| A6 & A5
```

## 2. Connection-by-connection source evidence

| # | Connection | Kind | Exact source evidence |
| --- | --- | --- | --- |
| 1 | Similar Alert API → Similarity Service → DB | CALL/READ | Route `backend/app/agents/agent6/routes.py` L221-225 (`get_similar_alerts`) → `similarity.similar_alerts` (`services/similarity.py` L531-...); reads source alert and same-enterprise candidates (`A6Alert`), validation batches in `existing_reference_ids` L166-220 (CorporateRiskEvent, Evidence join event, A6CreditFacility, A6ImpactAssessment, AssessmentSnapshot, A6AlertRule); graph built in `build_relationship_graph` L446-506. |
| 2 | Similar Alert UI → API | CALL/UI | `PrioritisationPage.tsx` renders `AlertDetailDrawer` with `showSimilarAlerts`; `AlertDetailDrawer.tsx` conditionally renders `SimilarAlertIntelligence` (only when loaded alert id matches); `SimilarAlertIntelligence.tsx` calls `agent6Api.similarAlerts(alertId, { includeContextual })`; `SimilarAlertGraph.tsx` renders returned `graph`; `similarityMeta.ts` maps signals/labels. |
| 3 | Cluster Rules API → Clustering Service → DB | CALL/READ/WRITE | `routes.py` L242-275 (`/cluster-rules` list/create/patch/dry-run/backfill) → `clustering.list_cluster_rules` L277, `create_cluster_rule` L283, `update_cluster_rule` L322, `dry_run_rule` L1044, `backfill_rule` L1002; reads/writes `A6AlertClusterRule`; default rules ensured by `ensure_default_cluster_rules` L258 (writes on GET/list too). |
| 4 | Cluster Evaluation → Membership → Cluster Intelligence | CALL/WRITE/READ | `routes.py` L277-281 (`POST /entities/{entity_id}/clusters/evaluate`) → `clustering.evaluate_clusters` L964 → `_evaluate` L783-962; reads same-entity `A6Alert` L793, validates refs via `_collect_existing_refs` L452 → `similarity.existing_reference_ids`; writes `A6AlertCluster` L870-893, `A6AlertClusterMembership` L912-925, updates status/timestamps L929-935, one `db.commit()` L973 (or rollback); `get_cluster` L1463 → `_cluster_detail_bundle` L1412 builds member/summary/explainability/graph/timeline; `list_clusters` L1291. |
| 5 | Cluster Explainability → Membership Reason / Rule Snapshot | READ | `_build_explainability` L1130-1177 reads `memberships[0].reason` (legacy base) and `cluster.rule_snapshot` L1132-1145; membership reason persisted at `_evaluate` L899-911; `_rule_snapshot` L356-368 captured only when cluster is created L877 (for joins, reason uses current `rule.name/match_criteria/severity_filter` L899-910). `get_cluster`/`cluster_explainability` L1495 expose. |
| 6 | Cluster Escalation → Existing Case Service | CALL/WRITE | `routes.py` L326-331 (`POST /clusters/{id}/escalate`) → `cluster_escalation.escalate_cluster` L207-355; pre-checks L214-256; calls `cases.create_case(db, primary_alert_id, case_payload, actor, commit=False)` L290 (`services/cases.py` L84-...; `commit=False` flushes at L135-140 without commit); then writes `A6AlertClusterEscalation` L292-307, `A6AlertClusterEscalationAttempt` L308-328, sets cluster `ESCALATED` L329-331, single `db.commit()` L332; `cases.create_case` creates `A6InvestigationCase`, checklist/notes, updates primary `A6Alert.status` and logs `A6AlertEvent`. |
| 7 | Case Association → Cluster / Case / Audit Records | CALL/READ/WRITE | `routes.py` L333-350 (`GET /clusters/{id}/escalation|escalations|case`) and L373-376 (`GET /cases/{case_id}/clusters`) → `cluster_escalation.get_cluster_escalation` L358, `get_cluster_escalation_history` L391, `get_cluster_case` L410, `get_case_clusters` L430; reads `A6AlertCluster`, `A6AlertClusterEscalation`, `A6AlertClusterEscalationAttempt`, `A6InvestigationCase`, `A6AlertClusterMembership`, `A6Alert`; case association stored in `A6AlertClusterEscalation` unique cluster_id/case_id. Frontend `ClusterIntelligencePanel.tsx` (case association section/dialog) and `CasesPage.tsx` (Source Alert Cluster section) call these APIs. |
| 8 | Case Lifecycle → Cluster Lifecycle | READ/CONDITION | Existing `cases.update_case/update_checklist_item/add_note/add_evidence/escalate_case/record_outcome` (`services/cases.py`) do **not** update cluster tables. The only cross-read is `clustering.close_cluster` L1506-1540: when cluster is `ESCALATED`, it queries `A6AlertClusterEscalation` + `A6InvestigationCase` and permits close only if case status ∈ `{COMPLETED, CANCELLED}`. Case status shown in cluster detail is a live read in `case_association_dict` L653-703. No case outcome automatically resolves/closes alerts or clusters (see INT-10). |
| 9 | Alert Lifecycle → Operations Metrics | CALL/READ | `routes.py` L54-59 (`GET /overview?range=...`) → `dashboard.dashboard` (`services/dashboard.py`) → `operations.build_operations` L741-852; reads `A6Alert` rows (passed from dashboard) and `CorporateRiskEvent.event_time` via `load_linked_event_times` L182-194 (only external/Agent 5 read); status/timestamp loops `_durations` L158, `compute_mttd` L197, `compute_false_positive_proxy` L337, `compute_escalation` L365, `compute_last_24h` L386, `_lifecycle` L416. |
| 10 | Alert Lifecycle writes that affect metrics | WRITE (existing) | Existing alert transition route `POST /alerts/{id}/transitions` (`routes.py` L228) → `alerts.transition_alert` (`services/alerts.py` L656) writes `A6Alert.status`, `resolved_at`, `acknowledged_at`; existing `cases.create_case` updates primary alert status to `INVESTIGATION_IN_PROGRESS` (`services/cases.py` L128-134), which A6-01 `_lifecycle` reads. A6-03 cluster evaluation writes only cluster tables; escalation writes cluster tables + invokes existing `create_case` (no extra alert metric fields). |
| 11 | Cluster / Case status → Operations Intelligence | NO DIRECT DEPENDENCY | `operations.build_operations` receives only `alerts: list[A6Alert]` and `db` (for `CorporateRiskEvent` L182); it does not import or query `A6AlertCluster*` or `A6InvestigationCase`. Direct effect on operations metrics is therefore limited to primary-alert status change caused by existing `cases.create_case` (lifecycle counts) and any later existing alert lifecycle actions; see OPERATIONS_METRICS_AUDIT. |
| 12 | Frontend UI-only navigation | UI | `Agent6Workspace.tsx` L123 `openCase(caseId)` sets `focusCaseId`, switches module to `cases`, increments tick; `PrioritisationPage.tsx` passes `onOpenCase` to alerts/eval/cluster panel and renders `AlertDetailDrawer`; `ClusterIntelligencePanel.tsx` opens `AlertDetailDrawer` through `onOpenAlert` callback (`PrioritisationPage.openAlertFresh`); `CasesPage.tsx` consumes `focusCaseId` via `useEffect`; `Agent6Workspace.tsx` `setModule`/`selectEntity` call `writeUrl` with only `a6`/`a6_entity` (L33-55, 101-106). No direct link from Similar Alerts/Alert drawer to Cluster list/detail was found (see INT-05). |

## 3. Read vs write responsibilities by service

| Service | Reads | Writes | External side effects |
| --- | --- | --- | --- |
| `similarity.py` | `A6Alert` same-enterprise candidates; Agent 5 `CorporateRiskEvent`, `Evidence`, `AssessmentSnapshot`; Agent 6 `A6CreditFacility`, `A6ImpactAssessment`, `A6AlertRule` | none (read-only) | none (no LLM/network) |
| `clustering.py` | `A6Alert`; same reference tables via `similarity.existing_reference_ids`; existing `A6AlertCluster*` | `A6AlertCluster`, `A6AlertClusterMembership`, `A6AlertClusterRule` (rule CRUD), `A6AlertCluster` status/timestamps; cluster rule defaults | none; commits inside rule CRUD/evaluate/backfill/close |
| `cluster_escalation.py` | `A6AlertCluster*`, `A6Alert`, `A6InvestigationCase`; calls `cases.create_case` | `A6AlertClusterEscalation`, `A6AlertClusterEscalationAttempt`, cluster status `ESCALATED`; via `create_case`: `A6InvestigationCase`, `A6AlertEvent`, primary `A6Alert.status` | none (no external hooks/LLM/Agent 5 writes) |
| `cases.py` | `A6Alert`, `A6InvestigationCase`, Agent 5 `AssessmentSnapshot/CorporateRiskEvent/Evidence`, `A6CreditFacility` (existing evidence validation) | `A6InvestigationCase`, `A6AlertEvent`, `A6Alert.status` (existing lifecycle) | none |
| `operations.py` | `A6Alert` passed in; `CorporateRiskEvent.event_time` read-only | none | none |
| `dashboard.py` | existing Agent 6 entities/alerts/cases/impact/exposure | none | none |

## 4. File/function index used by the audit

- Backend routes: `backend/app/agents/agent6/routes.py` (overview L54-59; alerts/similar L202-225; cluster rules L242-275; cluster evaluate/list/detail/subresources/close L277-323; escalation/case-cluster L326-376; cases L352-414).
- Models: `backend/app/agents/agent6/models.py` (`A6Alert` L140-188; `A6InvestigationCase` L206-240; A6-03 additive models appended after class `A6AlertClusterRule`, `A6AlertCluster`, `A6AlertClusterMembership`, `A6AlertClusterEscalation`, `A6AlertClusterEscalationAttempt`).
- Schemas: `backend/app/agents/agent6/schemas.py` (A6-03 models appended; strict `ConfigDict(extra="forbid")`).
- Services: `similarity.py`, `clustering.py`, `cluster_escalation.py`, `cases.py`, `alerts.py`, `operations.py`, `dashboard.py`, `core.py`.
- Frontend: `Agent6Workspace.tsx`, `PrioritisationPage.tsx`, `AlertDetailDrawer.tsx`, `SimilarAlertIntelligence.tsx`, `SimilarAlertGraph.tsx`, `similarityMeta.ts`, `ClusterIntelligencePanel.tsx`, `ClusterRulesPanel.tsx`, `CasesPage.tsx`, `DashboardPage.tsx`, `OperationsIntelligence.tsx`, `services/agent6Api.ts`, `types/agent6.ts`, `i18n/{zh-CN,zh-TW}.ts`.
- Startup/DB: `backend/app/main.py` L18-35 (`Base.metadata.create_all` L20); `backend/app/shared/core/database.py` (engine/session), Agent 5 read-only models via `services.py` imports.

## 5. Frontend-only vs real dependencies summary

- **Real backend dependency:** every data display/mutation above goes through Agent 6 API routes; frontend does not compute MTTD/MTTR/FPR/escalation/cluster membership or mutate DB directly.
- **Read-only data dependency:** A6-01/A6-02/A6-03 read Agent 5 event/evidence/snapshot refs through existing SQLAlchemy models; no Agent 5 service is called by A6-03 cluster engine (reference validation uses SQLAlchemy queries in `similarity.existing_reference_ids`).
- **UI-only:** `Agent6Workspace` module switch/case focus; `PrioritisationPage` tab switch; `ClusterIntelligencePanel` opens `AlertDetailDrawer`/calls `onOpenCase`; `SimilarAlertGraph` visualization; `OperationsIntelligence` charts render backend payload; no UI relation creates backend state other than explicit API calls.
- **No hidden background jobs:** no Celery/scheduler; cluster evaluation/backfill are synchronous API requests; `ensure_default_cluster_rules` runs inside rule-list/evaluate/dry-run calls, not via startup.
