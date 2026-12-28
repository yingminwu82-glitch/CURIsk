# A6-03 — Alert Clustering & Cluster-to-Case Escalation: Implementation Report

**Project:** CURisk / FraudRadar-Agent5
**Target Agent:** Agent 6 (Impact & Alert)
**Target Modules:** Module 04 — Risk Prioritisation & Early Warning; Module 06 — Investigation Cases
**Status:** Implemented and verified. Only Agent 6 Module 04/06 scope was developed.

---

## 1. Scope & isolation

Authorized scope used:
- `backend/app/agents/agent6/` (Module 04 clustering service/API, Module 06 escalation service/API, additive ORM models & schemas, optional `create_case(commit=...)` parameter).
- `frontend/src/agents/agent6/` (Module 04 Cluster Intelligence tab/components, Module 06 Case Detail cluster section, additive types/API/i18n/styles, optional reuse hook in A6-02 graph component).
- Agent 6 tests (`backend/tests/test_agent6_clusters.py`).
- Agent 6 documentation (`docs/agent6/alert_clustering_case_escalation/`).

**Not modified:** Agent 6 Modules 01 (Relationship & Exposure), 02 (Impact Assessment), 03 (Exposure Scenarios), 05 (Recommended Actions), 07 (Alert Lifecycle & Impact Dashboard) source files; Agents 1–5; Orchestrator; Main Dashboard; shared infrastructure outside Agent 6; `transaction_fraud_v1`; any `.env` file; production DB records.

**Necessary shared Agent 6 files modified (all additive & disclosed):**
- `backend/app/agents/agent6/models.py` — added 5 additive `a6_alert_cluster_*` ORM classes; no existing model/table altered.
- `backend/app/agents/agent6/schemas.py` — added strict request models; existing schemas untouched.
- `backend/app/agents/agent6/routes.py` — added Module 04/06 cluster endpoints and extended `_errors()` with retryable 503 mapping only; existing routes unchanged.
- `backend/app/agents/agent6/services/cases.py` — `create_case(..., *, commit: bool = True)` keyword-only parameter; default behavior identical, existing callers untouched.
- `frontend/src/agents/agent6/PrioritisationPage.tsx` — sub-tab wrapper; existing alerts UI default unchanged.
- `frontend/src/agents/agent6/CasesPage.tsx` — additive Source Alert Cluster section + loader; existing case UI unchanged.
- `frontend/src/agents/agent6/SimilarAlertGraph.tsx` / `similarityMeta.ts` — optional additive `roleCaption` prop and `CLUSTER_MEMBERSHIP` signal metadata; A6-02 behavior unchanged (p18 regression 64/64).
- `frontend/src/agents/agent6/types/agent6.ts` / `services/agent6Api.ts` / `i18n/zh-CN.ts` / `i18n/zh-TW.ts` — additive types/API methods/215 translation keys each.

---

## 2. Stage 1 — Baseline & inspection summary

- **A. Existing architecture:** FastAPI + SQLAlchemy 2.0 + SQLite; `Base.metadata.create_all` in `main.py` lifespan creates Agent 6 tables; existing inline additive SQLite migrations not needed for new tables. Module 04 had alerts/rules/similarity (A6-02); Module 06 had `A6InvestigationCase` single-alert case lifecycle (`OPEN/IN_PROGRESS/PENDING_REVIEW/ESCALATED/COMPLETED/CANCELLED`, checklist/notes/evidence/escalation/outcome).
- **B. Contracts:** existing Module 04/06 APIs and responses preserved; `cases.create_case` reused.
- **C. DB design:** additive tables only:
  `a6_alert_cluster_rules`, `a6_alert_clusters`, `a6_alert_cluster_memberships` (unique `(cluster_id, alert_id)` and `(alert_id, rule_id)`),
  `a6_alert_cluster_escalations` (unique `cluster_id`, unique `case_id`),
  `a6_alert_cluster_escalation_attempts` (append-only audit).
- **D. Open-source mapping:** IRIS `ClusterRule` / `cluster_rules.py` / `alert_clusters.py` concepts studied clean-room; OpenCTI CE relationship-exploration concept only; `durable_rules`/`openNPL`/`Riskfolio-Lib` skipped. Full mapping in `OPEN_SOURCE_ATTRIBUTION.md`.
- **E. Skills availability:** available and used in practice — `fastapi-rules` / `fastapi-architect` conventions; `superpowers:writing-plans` (plan captured in this report + docs); `superpowers:test-driven-development` (tests authored alongside backend logic); `superpowers:systematic-debugging` (for date/uppercase/time-dependent test issues); `superpowers:requesting-code-review` checklist (scope/regression/protection audit). Unavailable — `impact-alert-analysis` (does not exist in available skills; not created), React Architect, React Rules, Frontend Design, Backend Guide (not present in available skills list; not claimed as used).
- **F. Baseline results:** Agent 6 backend 36 passed; full backend 224 passed / 2 pre-existing failures; production DB `017df9e695452062`.
- **G. Scope protection plan:** only Module 04/06 + necessary Agent 6 shared additions; disposable DB copy for write-capable verification.
- **H. Risks:** SQLite concurrency (unique constraints + transaction + retryable 503); one-cluster-one-case invariant; one alert per rule membership; preserving original alerts; frozen escalated/closed clusters. No unresolved blocker requiring scope expansion.

---

## 3. Module 04 — implemented capabilities

1. **Alert Clustering Engine** (`services/clustering.py`):
   - Deterministic rule-driven clustering over whitelisted fields (`event_id`, `evidence_id`, `facility_id`, `impact_id`, `assessment_snapshot_id`, `trigger_rule_id`, `trigger_rule_type`, `severity`, `priority`, `impact_level`, `risk_dimension`).
   - Reference-backed fields validated read-only against existing same-enterprise records (reusing A6-02 `similarity.existing_reference_ids`); ghost/missing refs skipped.
   - Fixed UTC epoch-aligned half-open time windows `[start, end)` (1–720h; presets 1h/6h/24h/168h), derived from alert `created_at` for evaluation-time-independent determinism.
   - Stable SHA-256 dedupe key from entity + rule + group values + bucket; join existing OPEN/ACTIVE cluster or create new; frozen clusters never mutate.
   - Alert can belong to at most one cluster per rule (app check + DB unique constraint); re-evaluation idempotent.
   - Single transaction per evaluation; alerts never deleted/status-changed; clustering is organizational only (duplicate alert reduction is visual/triage only).
2. **Cluster Rules & configuration**:
   - Stored rules (`a6_alert_cluster_rules`) with strict whitelist validation: rule id/name/description/enabled/priority/group_by/match_criteria/severity_filter/time_window_hours.
   - 3 built-in default rules (shared event/evidence/facility, 168h) seeded idempotently.
   - CRUD endpoints list/create/update/enable-disable; unknown fields rejected (`extra="forbid"`); duplicate rule id 409.
   - Dry-run preview (read-only grouped preview, matched/skipped counts, would-create vs existing open cluster) and idempotent backfill (historical application per enabled rule; returns attached/skipped-already-clustered).
3. **Time-window grouping** — UTC boundaries documented in `CLUSTER_MODEL_AND_RULES.md`; late/historical alerts go to their own creation-time bucket; new alert in an escalated/closed bucket creates a follow-on cluster (`previous_cluster_id`).
4. **Cluster lifecycle** — `OPEN` (1 member) → `ACTIVE` (≥2 members) → `ESCALATED` (case linked, frozen) → `CLOSED` (terminal; escalated can close only after linked case COMPLETED/CANCELLED). Close records actor/reason/timestamp; no reactivation.
5. **Cluster Intelligence & explainability**:
   - Detail includes cluster overview, rule snapshot, matching/shared values, UTC time window, member list with per-alert matched fields/reason/joined/created timestamps, severity distribution, priority summary, timeline (created, joins, escalation, close), case association, explainability payload (`causal_inference: false`, `llm_used: false`).
   - Membership reasons persisted immutable; rule edits do not rewrite existing clusters' explanation.
6. **Cluster Relationship Graph**:
   - Backend `graph` nodes = real present member alerts, anchor = earliest joined; edges = persisted membership rows with `CLUSTER_MEMBERSHIP` and rule/group references.
   - Frontend reuses A6-02 `SimilarAlertGraph` via optional `roleCaption`; no duplicate graph implementation.
7. **Cluster-to-Case escalation initiation UI** — see Module 06 below.

---

## 4. Module 06 — implemented capabilities

1. **Cluster-to-Case Escalation workflow** (`services/cluster_escalation.py`):
   - Explicit human POST only; no automatic case creation path from clustering/evaluation.
   - Validates cluster status (OPEN/ACTIVE), selected alert IDs are cluster members (same enterprise), reason, idempotency key, and no selected alert has an active case.
   - Calls existing `cases.create_case(db, primary_alert_id, payload, actor, commit=False)` inside one transaction together with:
     - `A6AlertClusterEscalation` association (unique cluster_id + unique case_id),
     - `A6AlertClusterEscalationAttempt` COMPLETED audit,
     - cluster status → `ESCALATED`, `escalated_at` updated.
   - Primary alert = earliest-joined selected member; case title/assignment/SLA/due date/initial note/checklist pass through existing case logic; escalation reason recorded in case notes; source evidence references derived from actual selected alert fields; full cluster member snapshot stored.
2. **Investigation Case creation from cluster** — reuses existing `A6InvestigationCase` and lifecycle (no second case system, no new case columns). Case is visible in existing Module 06 Cases page and all lifecycle actions work (status, checklist, notes, evidence, escalation, outcome).
3. **Cluster-Case association** — one cluster ↔ at most one case (DB unique constraints), one case ↔ at most one cluster. Exposed in cluster detail, list, `/clusters/{id}/case`, `/cases/{case_id}/clusters`; Case Detail UI shows Source Alert Cluster section with selected/all member snapshot and audit trail.
4. **Cluster membership tracking within case** — snapshot at escalation (`selected_alert_ids` + `cluster_member_snapshot`) plus current immutable cluster members; selected members clearly marked; original alerts preserved.
5. **Idempotency & duplicate case prevention** — server-side idempotency key + DB unique constraints + active-case guard; repeat same key → 200 replay existing case; different/no key → 409 conflict; concurrent requests → exactly one case; documented in `CASE_ESCALATION.md`.
6. **Failure / retry / partial failure** — atomic single-transaction rollback for all structural changes; FAILED audit attempt appended separately; retry with same key safe; unexpected storage/concurrency errors return retryable 503 without exposing internals.
7. **Escalation audit trail** — append-only attempts (cluster, case if any, selected alerts, reason, actor only if provided, timestamp, idempotency reference, outcome, failure info, details) + association record; history/status/case endpoints; UI audit trail in cluster detail and case detail.

---

## 5. Business flow (end-to-end)

`Individual Alerts → A6-02 Similarity Detection → Rule-based deterministic Clustering (Module 04) → Cluster Intelligence / Explainability / Graph → Human confirmation & selected alert subset → Investigation Case creation through existing Module 06 lifecycle + association + audit → Case Lifecycle Tracking in Module 06`

1. Alert rules create alerts as before (unchanged).
2. User reviews cluster rules (Module 04 Cluster Intelligence tab), optionally dry-runs/backfills and clicks Evaluate Cluster Rules.
3. Engine deterministically creates/joins clusters; UI shows list/detail/explainability/graph/members/timeline.
4. User opens a cluster, selects member alerts, provides reason, optionally title/assignee/actor, confirms escalation dialog.
5. Backend atomically creates existing Module 06 case, links cluster, records snapshot/audit, sets ESCALATED.
6. User opens case in Module 06 and continues the existing lifecycle (status, checklist, notes, evidence, escalation, outcome). Cluster association/snapshot/audit remains visible.
7. Escalated/closed clusters are frozen; later matching alerts create follow-on clusters instead of mutating history or case scope.

---

## 6. Data model summary

Additive Agent 6 tables only:
- `a6_alert_cluster_rules` — cluster rule configuration.
- `a6_alert_clusters` — persisted cluster identity/status/time window/group values/rule snapshot/previous cluster.
- `a6_alert_cluster_memberships` — immutable membership rows with reason/matched fields; unique `(cluster_id, alert_id)` and `(alert_id, rule_id)`.
- `a6_alert_cluster_escalations` — cluster↔case association/snapshot/source refs/idempotency; unique `cluster_id`, unique `case_id`.
- `a6_alert_cluster_escalation_attempts` — append-only escalation audit (COMPLETED/FAILED).

No existing table/column renamed/dropped; no migration tool introduced (uses existing `Base.metadata.create_all` startup convention). Rollback strategy: additive tables can be dropped without touching existing data (not executed on production).

---

## 7. Files changed

### Backend
| File | Change |
| --- | --- |
| `backend/app/agents/agent6/models.py` | Modified (additive) — 5 new A6-03 ORM models + `UniqueConstraint` import |
| `backend/app/agents/agent6/schemas.py` | Modified (additive) — strict `ClusterRuleCreate/Update`, `ClusterMatchCriteria`, `ClusterEvaluateRequest`, `ClusterDryRunRequest`, `ClusterBackfillRequest`, `ClusterCloseRequest`, `ClusterEscalationRequest` |
| `backend/app/agents/agent6/services/clustering.py` | **New** — Module 04 rules, validation, evaluation, dry-run, backfill, cluster reads, explainability, graph, lifecycle/close |
| `backend/app/agents/agent6/services/cluster_escalation.py` | **New** — Module 06 cluster-to-case escalation, idempotency, transaction, audit, association/history endpoints logic |
| `backend/app/agents/agent6/services/cases.py` | Modified — optional keyword-only `commit: bool = True` on `create_case` (existing behavior preserved) |
| `backend/app/agents/agent6/routes.py` | Modified — added cluster rules/clusters/evaluate/dry-run/backfill/close/escalation/case-cluster routes; `_errors()` adds retryable 503 mapping |
| `backend/tests/test_agent6_clusters.py` | **New** — 16 focused tests |

### Frontend (Agent 6 only)
| File | Change |
| --- | --- |
| `frontend/src/agents/agent6/ClusterIntelligencePanel.tsx` | **New** — Module 04 Cluster Intelligence tab UI: list/filters/sort/pagination, detail, explainability, reused graph, members, timeline, case association, escalation dialog/states, close form |
| `frontend/src/agents/agent6/ClusterRulesPanel.tsx` | **New** — rule list/create/edit/toggle/dry-run/backfill UI |
| `frontend/src/agents/agent6/agent6-clusters.css` | **New** — dark-theme/responsive styles |
| `frontend/src/agents/agent6/PrioritisationPage.tsx` | Modified — `Alerts & Rules` / `Cluster Intelligence` sub-tabs within existing Module 04 page; existing alerts UI default unchanged |
| `frontend/src/agents/agent6/CasesPage.tsx` | Modified (additive) — Source Alert Cluster section + `/cases/{id}/clusters` loader, snapshot & audit display |
| `frontend/src/agents/agent6/SimilarAlertGraph.tsx` | Modified (additive) — optional `roleCaption` prop for cluster graph captions; default A6-02 behavior unchanged |
| `frontend/src/agents/agent6/similarityMeta.ts` | Modified (additive) — `CLUSTER_MEMBERSHIP` signal metadata + order constant |
| `frontend/src/agents/agent6/types/agent6.ts` | Modified (additive) — A6-03 TypeScript types |
| `frontend/src/agents/agent6/services/agent6Api.ts` | Modified (additive) — A6-03 API methods/query types |
| `frontend/src/agents/agent6/i18n/zh-CN.ts` | Modified — 215 new keys |
| `frontend/src/agents/agent6/i18n/zh-TW.ts` | Modified — 215 new keys |

### Documentation (new)
- `docs/agent6/alert_clustering_case_escalation/IMPLEMENTATION_REPORT.md`
- `docs/agent6/alert_clustering_case_escalation/CLUSTER_MODEL_AND_RULES.md`
- `docs/agent6/alert_clustering_case_escalation/CASE_ESCALATION.md`
- `docs/agent6/alert_clustering_case_escalation/API_CHANGES.md`
- `docs/agent6/alert_clustering_case_escalation/VISUALIZATION_REPORT.md`
- `docs/agent6/alert_clustering_case_escalation/TEST_REPORT.md`
- `docs/agent6/alert_clustering_case_escalation/OPEN_SOURCE_ATTRIBUTION.md`

### Verification-only temp changes (not in repo)
- `Temp/agent5_audit/seed_a6_03_verify.py`, `p19_agent6_clusters_test.py`, patched dynamic/timezone expectations in temp p15/p17 scripts (test harness only; product code unchanged).

---

## 8. Key implementation decisions

- **Deterministic alert-created-time buckets** instead of evaluation-wall-clock buckets: fixes boundary re-evaluation issue and makes late/historical alert grouping reproducible.
- **One cluster per rule per alert** enforced in DB; multiple rules may independently cluster the same alert (no cross-rule merging).
- **Frozen escalated/closed clusters + follow-on cluster**: protects case scope and historical explainability.
- **One cluster ↔ one case**, idempotent replay with key, conflict otherwise; DB unique constraints are the final guard.
- **Reuse existing Module 06 case lifecycle** via `create_case(commit=False)` in one transaction; only the anchor alert follows existing case transition; other selected alerts are tracked in snapshot.
- **No silent alert mutation**: clustering never deletes/modifies alerts; escalation only uses existing Module 06 behavior.
- **Audit attempts append-only**; failures logged after rollback; no fake actors.
- **Strict whitelist validation** no dynamic expressions/SQL; reference values validated existing/same-enterprise.
- **Graph reuse**: backend graph payload + A6-02 `SimilarAlertGraph` component with optional caption hook.
- **i18n via existing Agent 6 dictionaries**; 215 keys per Chinese locale; no new dependencies.

---

## 9. Known limitations & deferred work

- Groups with multiple IDs require identical sorted full value lists per configured field (see `CLUSTER_MODEL_AND_RULES.md` §8).
- Single-member clusters are created for a rule match even before another alert joins (OPEN state).
- No merge-cluster-into-existing-case, manual membership removal/merge, cluster reactivation, cross-cluster merge or automatic case creation.
- Selected non-anchor alerts are tracked in snapshot/association but do not receive individual alert lifecycle events.
- SQLite concurrent writers may get a retryable 503 instead of a clean replay in rare lock cases; unique constraints prevent duplicate cases/associations; documented in `CASE_ESCALATION.md` §5.
- Exclusion results are returned in evaluation/dry-run summaries (no separate persisted exclusion table).
- No Celery/background task introduced; evaluation/backfill are explicit synchronous API calls.

---

## 10. Protection confirmation

- Agent 1–5: not modified (Agent 5 only read-only existing models for reference validation; no risk scores/levels/confidence/events/DB records changed).
- Orchestrator, Main Dashboard: not modified.
- Shared infrastructure outside Agent 6: not modified.
- Agent 6 Module 01, 02, 03, 05, 07: not modified. Module 07/A6-01 and A6-02 behavior regression-tested.
- Module 04 and Module 06 are the only Agent 6 modules changed, with additive shared Agent 6 files disclosed in §1.
- `transaction_fraud_v1`: not modified.
- `.env`: not read, displayed, copied, moved or modified.
- Production `backend/fraud_radar.db` unchanged (`017df9e695452062`, 4,104,192 bytes); disposable verify DB deleted; verification server stopped.
- No new runtime dependencies added.
