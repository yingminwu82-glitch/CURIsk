# Agent 6 — Integration Proposal

> This is a technical proposal only. In this phase no Agent 6 business code, Agent 5 code, database schema, API contract or dependency was modified. All integrations below are designed as **additive** changes on Agent 6's own files (`backend/app/agents/agent6/**`, `frontend/src/agents/agent6/**`), using Agent 5 results strictly through the existing read-only helpers (`core.snapshot_inputs`, `core.latest_snapshot`), without changing Agent 5 risk score / risk level / evidence confidence.

## 1. Selection principles

- Only adopt concepts with a clear operational benefit for the "Corporate Risk → Banking Impact → Exposure Analysis → Prioritised Alert → Recommended Action → Human Investigation → Resolution Tracking" chain.
- No wholesale platform adoption; no new heavy dependencies (no scientific stack, no C rules engine, no graph library required).
- Reimplement IRIS/OpenCTI ideas clean-room in Python/React (LGPL/AGPL/EE licence constraints; see `LICENSE_REVIEW.md`).
- Preserve every existing Agent 6 field, endpoint and UI behaviour: new capabilities are new fields/endpoints/tables (or purely derived values), with existing semantics unchanged.
- Keep all conclusions evidence-linked and labelled (`DERIVED`, `ASSUMPTION`, etc.); never fabricate exposure, probabilities or losses.

## 2. Recommended top three features

| Rank | Feature | Primary source of inspiration (source paths) | Agent 6 target | Mode | Effort | License |
|---|---|---|---|---|---|---|
| 1 | Rule-based alert clustering/stacking + cluster→case escalation | IRIS backend: `business/cluster_rules.py`, `models/cluster_rules.py`, `models/alert_clusters.py`, `business/alert_clusters.py`, `iris_engine/cluster_rules/tasks.py` | Module 4 (`alerts.py`), Module 6 (`cases.py`), `PrioritisationPage.tsx`, `AlertDetailDrawer.tsx`, `CasesPage.tsx` | ADAPT + REBUILD (clean-room) | M (Phase A S–M; Phase B M–L) | LGPL-3.0 → reimplement |
| 2 | Alert operations metrics: MTTD, MTTR, false-positive rate, escalation rate, alert volume windows, time buckets | IRIS backend: `datamgmt/custom_dashboard/named_aggregations.py` (L104–231), `datamgmt/custom_dashboard/query_engine.py` (`_floor_datetime_to_bucket` L127) | Module 7 (`dashboard.py::dashboard`), `DashboardPage.tsx` | ADAPT | S | LGPL-3.0 → reimplement |
| 3 | Alert similarity + correlation graph (typed related alerts by shared evidence/events/facilities) | IRIS backend: `models/alerts.py` (`AlertSimilarity` L160, `SimilarAlertsCache` L124), `datamgmt/alerts/alerts_db.py` (`register_related_alerts` L1594), `business/alerts.py` (`_build_related_alerts_graph` L348, `alerts_get_related` L429), `business/alert_clusters.py` (`alert_cluster_correlation_graph` L556); frontend `alerts/components/AlertRelatedGraph`, `alert-clusters/[cluster_id]/AlertClusterCorrelationGraph.svelte` | Module 4 (`alerts.py::alert_dict`, `evaluate_alerts`), `AlertDetailDrawer.tsx`, `PrioritisationPage.tsx` | ADAPT + REBUILD | M | LGPL-3.0 / AGPL-3.0 → reimplement |

---

### 2.1 Feature #1 — Rule-based alert clustering/stacking and cluster→case escalation

#### External source evidence (what we borrow conceptually)
- `iris-backend/source/app/business/cluster_rules.py`
  - `_rule_matches_alert` (L183): conditions evaluated against the alert record (reusing the alert-search filter DSL via `apply_custom_conditions` + `combine_conditions`).
  - `_group_by_value` (L239) / `_group_by_json` (L225): reads dotted field paths and related-collection values (sorted distinct), null-safe.
  - `_dedupe_key` (L262): `sha256(rule_id | field=value ... | bucket=int(now // time_window_seconds))`.
  - `_apply_create_cluster` (L283): open-cluster lookup by dedupe key; fallback guard `alert_cluster_open_for_rule_alert` for window-boundary re-evaluation; create or append to cluster.
  - `evaluate_rules_for_alert` (L324): active rules ordered by `priority ASC`, customer scope filter, evaluate and apply; returns matched rules summary.
  - `rule_dry_run` (L363) / `backfill_rule` (L399): preview and backfill.
- `iris-backend/source/app/models/cluster_rules.py::ClusterRule` (L45) and `models/alert_clusters.py::AlertCluster` (L50) with `cluster_dedupe_key`, `cluster_source_rule_id`, `cluster_case_id`, status/severity/customer.
- `iris-backend/source/app/iris_engine/cluster_rules/tasks.py::evaluate_alert_rules`: asynchronous evaluation hook after alert create/update.
- `iris-backend/source/app/business/alert_clusters.py`: `alert_cluster_escalate_to_case` (L406), `alert_cluster_merge_to_case` (L475), `alert_cluster_correlation_graph` (L556), plus open-cluster finders (L653, L668).
- IRIS frontend: `routes/(app)/alert-clusters/[cluster_id]/{AlertClusterCorrelationGraph.svelte, AlertClusterEscalateDialog.svelte, ...}`; `alerts/components/alerts-merge-dialog.svelte`.

#### Agent 6 current state to preserve
- `services/alerts.py`:
  - `DEFAULT_RULES` (L43) and `evaluate_alerts` (L458) create alerts from impact assessment + scenario + exposure; `dedup_key` prevents duplicate **open** alerts per rule subject.
  - `correlation_group_id = f"corr-{entity_id}"` and `related_alert_ids` = other open alerts of the entity (entity-wide, not rule/group based).
  - Lifecycle `_TRANSITIONS` (L646): NEW → ACKNOWLEDGED → INVESTIGATION_IN_PROGRESS → ACTION_REQUIRED → RESOLVED → CLOSED, REOPEN.
- `services/cases.py::create_case` (L84): one **active** case per alert (409 on duplicate); case stores `alert_id`, `impact_id`, `assessment_snapshot_id`, traceability lists.
- `models.py`: `A6Alert`, `A6AlertRule`, `A6InvestigationCase`, plus `a6_alert_events`.

#### Proposed Agent 6 design (clean-room)
**Phase A — deterministic cluster/correlation key (no schema change, low risk)**
1. Extend `a6_alert_rules.params` (existing JSON column) for the existing rules (or introduce a new optional rule type `CLUSTER_GROUP` in `alerts.py` evaluated in `evaluate_alerts`) with optional config: `{"cluster_group_by": ["entity_id", "trigger_rule_type", "dimension", "facility_id", "priority"], "cluster_window_hours": 24}`. Defaults keep current behaviour (`corr-<entity_id>`).
2. In `evaluate_alerts`, compute for each new alert a deterministic `cluster_key = "clu-" + sha256(json.dumps({"entity_id", "group_values", "bucket"}))` using the selected group components (e.g. entity id, rule type, dimension from `trigger_subject`/rule, strongest linked facility/event when present) and `bucket = floor(epoch_seconds / (window_hours*3600))`.
3. Reuse the existing `correlation_group_id` column: set it to `cluster_key` for new alerts (existing alerts keep `corr-<entity_id>`; API consumers see a string either way). Optionally add `cluster` metadata to `alert_dict` as **new keys** (`cluster_rule_id`, `cluster_key`, `cluster_member_count`) without removing existing keys.
4. Idempotency rule (from IRIS): an alert already assigned to an open cluster for the same rule is never placed into a second cluster — check existing open alerts sharing the cluster key before assigning; because alerts are deduplicated per rule subject on creation, this mainly guards future re-evaluation endpoints.
5. No schema change; all existing endpoints/tests keep working (new keys additive; `correlation_group_id` values become finer-grained — consider keeping legacy `corr-<entity>` in a new key `entity_correlation_group_id` if strict backward compatibility of that string matters; decide with product owner).

**Phase B — persistent clusters and cluster→case escalation (additive schema + API)**
1. New tables (additive, `a6_` prefix, created by Agent 6's own metadata; no existing table altered):
   - `a6_alert_clusters`: `cluster_id`, `entity_id`, `cluster_key` (unique where open), `cluster_status` (`OPEN`, `INVESTIGATING`, `ESCALATED`, `CLOSED`), `cluster_rule_id`, `severity`, `priority`, `title`, `summary`, `window_start`, `window_end`, `case_id` (nullable), `created_at`, `updated_at`.
   - `a6_alert_cluster_members`: `cluster_id`, `alert_id`, `added_at` (unique pair).
2. Domain logic (`alerts.py` or a new `services/clusters.py` inside `backend/app/agents/agent6/services/`): `ensure_cluster_for_alert(db, alert_path…)` called from `evaluate_alerts` after alert creation (same transaction) — create or append to open cluster with matching `cluster_key`; on alert RESOLVED/CLOSED update cluster status when all members closed (optional).
3. Cluster→case escalation (IRIS `alert_cluster_escalate_to_case` concept):
   - New endpoint e.g. `POST /api/agent6/clusters/{cluster_id}/cases` creating **one** investigation case that references the cluster (`case.cluster_id` nullable new column on `a6_investigation_cases` or a link table `a6_case_alerts(case_id, alert_id)` to keep `alert_id` singular backward compatibility). Guard: reject when `cluster.case_id` is already set (409), reject when cluster has no alerts; set cluster status `ESCALATED`; log `a6_alert_events` entries for member alerts (`CLUSTER_ESCALATED`); default checklist can aggregate unique checklist items (Phase B without IR-8 keeps `DEFAULT_CHECKLIST`).
   - Existing `POST /api/agent6/alerts/{alert_id}/cases` remains unchanged (still one active case per alert). To avoid duplicate representation, if an alert's cluster already has a case, return a clear 409 or link to the cluster case only after explicit design decision; simplest: cluster case is a separate case record with `alert_id` = primary (highest-priority) member alert and `cluster_id` set; member alerts remain individually usable.
4. Frontend (`PrioritisationPage.tsx`, new `ClusterPanel` inside `AlertDetailDrawer.tsx` or a small cluster section): show cluster key/group members, "Create case from cluster" button (calls new endpoint, navigates to case), list clusters as group headers in the alert table; `DashboardPage.tsx` can show cluster counts in a new section.
5. Tests (pytest + Playwright): deterministic key/time bucket, window-boundary idempotency, rule priority/scope, cluster escalation guards (already escalated, empty cluster), compatibility with existing evaluate/dedup/lifecycle; backward compatibility of existing alerts list schema.

#### Effort / impact / risks
- Effort: Phase A S–M (≈1–2 days incl. tests); Phase B M–L (≈3–5 days incl. migration-like create_all additive tables, API, UI, tests).
- Impact: additive; existing dedup, priority, lifecycle unaffected. Risk: changing `correlation_group_id` semantics — mitigated by keeping legacy field/adding new keys; DB additions require explicit approval per project rules ("不修改数据库" unless approved in an implementation phase); concurrency on cluster open lookup (single-process SQLite prototype; wrap in transaction/unique index in Phase B).
- Why worth it: Agent 6 currently correlates all open alerts of an entity together (noisy) and creates cases per alert; IRIS's proven group-by/time-window clustering and cluster→case model directly strengthens Modules 4 and 6 while remaining deterministic and auditable.

---

### 2.2 Feature #2 — Alert operations metrics (MTTD, MTTR, false-positive rate, escalation rate, alert volume, time buckets)

#### External source evidence
- `iris-backend/source/app/datamgmt/custom_dashboard/named_aggregations.py`:
  - `_mttd_seconds` (L104): mean `alert_creation_time − alert_source_event_time` where delta > 0.
  - `_mttr_seconds` (L131): mean `resolved_at − alert_creation_time` where `resolved_at IS NOT NULL`.
  - `_false_positive_rate` (L169): `count(alerts with resolution status "false positive") / count(all alerts) × 100`.
  - `_escalation_rate` (L188): `count(alerts with status "escalated") / count(all alerts) × 100`.
  - `_alerts_window_count` (L207): alert count in last 2h/24h/48h.
  - Registry `_NAMED_AGGREGATIONS`.
- `iris-backend/source/app/datamgmt/custom_dashboard/query_engine.py`: `_floor_datetime_to_bucket` (L127), `_advance_datetime_by_bucket` (L151), `_generate_time_bucket_range` (L174).

#### Agent 6 current state
- `services/dashboard.py::dashboard` returns `alerts`: `total`, `open`, `by_status`, `open_by_severity`, `open_by_priority`, `escalation_required`, `avg_acknowledgement_hours`, `avg_resolution_hours`, `acknowledged_count`, `resolved_count`, `resolution_records` (last 25), plus `investigations` and `exposure`.
- `DashboardPage.tsx` shows 8 KPI cards, lifecycle tiles, inbox, resolution records, overdue tasks, exposure tables, recent events.
- Available timestamps/fields on `A6Alert`: `created_at`, `acknowledged_at`, `resolved_at`, `closed_at`, `updated_at`, `escalation_level`, `escalation_required` (derived), `resolution_outcome` (`CONFIRMED_IMPACT`, `NO_MATERIAL_IMPACT`, `PARTIALLY_CONFIRMED`, `ESCALATED`, `OTHER`), `linked_event_ids`, `impact_id`, `assessment_snapshot_id`, `status`.

#### Proposed Agent 6 design (no schema change, additive response keys)
1. Extend `dashboard.py::dashboard` `alerts` block (all **new** keys; existing keys untouched):
   - `mttd_hours` (DERIVED): mean over alerts in scope of `(alert.created_at − earliest linked Agent 5 event_time)`; earliest event time resolved read-only from Agent 5 `CorporateRiskEvent.event_time` for `alert.linked_event_ids` (or fallback `assessment_snapshot.created_at` if no linked events; if neither available the alert is excluded and `mttd_basis` explains). Only positive deltas; null when no samples. **Important**: Agent 5 data read via existing read-only `core` helpers / `CorporateRiskEvent` model only — no writes.
   - `mttr_hours` (DERIVED): mean `(resolved_at − created_at)` over alerts with `resolved_at` set (Agent 6 already computes `avg_resolution_hours` using the same timestamps; unify or keep both: `avg_resolution_hours` remains, new `mttr_hours` documented as alias — preferably avoid duplicate fields: document existing `avg_resolution_hours` as MTTR and only add the new metrics that are missing).
   - Preferred minimal new fields (avoid duplicate semantics): `mttd_hours`, `false_positive_rate`, `escalation_rate`, `alerts_last_24h`, `alerts_last_7d`, `resolved_last_30d` (or configurable window), `response_time_basis`/`metric_basis` explaining denominator and null conditions.
   - `false_positive_rate`: over **resolved** alerts in scope, share with `resolution_outcome == "NO_MATERIAL_IMPACT"` (Agent 6 does not have a dedicated "FALSE_POSITIVE" outcome; **do not** relabel enum values; UI should call it "No-material-impact rate (proxy for false positives)" or add `FALSE_POSITIVE_CONFIRMED` to outcomes only as an additive enum extension requiring product/API approval; Phase A uses the existing `NO_MATERIAL_IMPACT` mapping and labels it explicitly).
   - `escalation_rate`: share of alerts in scope with `escalation_level > 0` (manually escalated) — clearly labelled basis ("alerts escalated (escalation_level > 0) / all alerts in scope"). Note: Agent 6 has no `ESCALATED` alert status (unlike IRIS); the definition must be derived from `escalation_level`/escalation events, not invented statuses.
   - `alerts_by_day` / `alerts_by_week` (optional, IRIS time bucket idea): array of `{bucket_start, count, resolved_count}` over recent N days/weeks using SQLAlchemy/Python time flooring; UTC; deterministic.
2. Frontend `DashboardPage.tsx`: add KPI cards (MTTD, No-material-impact rate / false-positive proxy, Escalation rate, Alerts last 24h) with `DERIVED` hints and "—" when null; optionally a compact per-day table; keep existing layout/responsive classes (`.a6-kpi-grid`).
3. Tests: unit tests with seeded timestamps asserting exact means, null when no samples, outcome-rate denominators; API shape regression; Playwright checks for new KPI cards in three languages if i18n keys added (`frontend/src/agents/agent6/i18n/{zh-CN,zh-TW}.ts`).

#### Effort / impact / risks
- Effort: **S** (backend ~0.5 day + frontend/tests ~0.5 day).
- Impact: purely additive JSON keys and UI cards; no schema, no dependency, no change to existing metrics. Risk: semantic ambiguity of "false positive" — mitigated by explicit label/basis and reusing existing outcome `NO_MATERIAL_IMPACT`; MTTD depends on Agent 5 event-time availability — null-safe handling.
- Why worth it: turns Agent 6 Module 7 from descriptive counts into operational alert-performance intelligence (how fast risks are detected/resolved, quality of alerts, escalation load) — directly aligned with a mature Corporate Impact & Alert Intelligence Agent.

---

### 2.3 Feature #3 — Alert similarity and correlation graph (typed related alerts)

#### External source evidence
- `iris-backend/source/app/models/alerts.py`: `SimilarAlertsCache` (L124: per customer/alert asset_name/asset_type/ioc_value/ioc_type with hash indexes), `AlertSimilarity` (L160: `alert_id`, `similar_alert_id`, `similarity_type`, `matching_asset_id`, `matching_ioc_id`).
- `iris-backend/source/app/datamgmt/alerts/alerts_db.py`: `cache_similar_alert` (L1566), `register_related_alerts` (L1594): matches same-customer alerts by equal title, shared asset names or shared IOC values; records `similarity_type` ∈ `title_match`/`asset_match`/`ioc_match`.
- `iris-backend/source/app/business/alerts.py`: `_build_related_alerts_graph` (L348) with `_create_alert_node`/`_create_ioc_node`/`_create_asset_node`/`_create_case_node`, `alerts_get_related` (L429).
- `iris-backend/source/app/business/alert_clusters.py::alert_cluster_correlation_graph` (L556–651): dedup nodes by (value,type)/(name,type), edges alert→ioc/asset, VisNetwork payload.
- IRIS frontend: `iris-frontend-src/src/routes/(app)/alerts/components/AlertRelatedGraph` (component directory), `routes/(app)/alert-clusters/[cluster_id]/AlertClusterCorrelationGraph.svelte`.

#### Agent 6 current state
- `alerts.py::alert_dict` detail returns `related_alert_ids` (ids) and `related_alerts` (summary dicts of other open alerts in `correlation_group_id` = entity-wide).
- `AlertDetailDrawer.tsx` renders "Related Alerts (correlation group …)" list from `related_alerts`; `PrioritisationPage.tsx` shows alerts table.

#### Proposed Agent 6 design (derived on read; no schema change in Phase A)
1. Add deterministic similarity function in `alerts.py`, e.g. `similar_alerts(db, alert, candidates)` producing `similar_alerts: [{similar_alert_id, title, status, severity, priority, similarity_types: [...], matching: {"event_ids": [...], "evidence_ids": [...], "facility_ids": [...], "same_trigger_rule": bool, "same_impact_id": bool, "same_snapshot_id": bool}, score: int}]`:
   - Agent 6 equivalent of IRIS assets/IOCs/title: `linked_event_ids` intersection (`EVENT_MATCH`), `linked_evidence_ids` intersection (`EVIDENCE_MATCH`), `linked_facility_ids` intersection (`FACILITY_MATCH`), same `entity_id` + same trigger rule type (`SAME_TRIGGER_RULE`), same `impact_id`/`assessment_snapshot_id` (`SAME_IMPACT`). Candidate scope: same entity, other alerts (optionally last N days / all statuses flag).
   - Deterministic weighting (e.g. count/type score) or simply ordered type list; no random similarity.
2. Extend `alert_dict(detail=True)` with additive `similar_alerts` (computed from existing linked-id arrays); keep `related_alerts` / `related_alert_ids` unchanged for backward compatibility. Optionally add `GET /api/agent6/alerts/{id}/similar` endpoint.
3. Frontend `AlertDetailDrawer.tsx`: in the "Related Alerts" section show typed similarity chips (e.g. shared event `ev-1`, shared facility `a6fac-…`) and a lightweight correlation graph (React/SVG, no new dependency): alert nodes linked to shared event/evidence/facility nodes; fallback to list when only one alert. Optionally a compact "related alerts" column/graph on `PrioritisationPage.tsx`.
4. Optional Phase B persistence: new additive table `a6_alert_similarity` or JSON column if alert volume makes read-time computation expensive; not required for current scale (200-alert list limit).
5. Tests: similarity type detection with fixture alerts sharing subsets of linked ids; no false matches across entities; API additive keys; Playwright drawer rendering/detail list.

#### Effort / impact / risks
- Effort: **M** (≈1–2 days including UI graph/list and tests).
- Impact: additive; existing related-alerts behaviour untouched. Risk: performance on large entity alert sets → candidate scope limited to same entity and recent alerts/limit; display clearly "DERIVED similarity, not a merge".

---

## 3. Other ideas assessed — later or not recommended

| Idea | Source | Decision | Reason |
|---|---|---|---|
| Canonical payload hash + TTL dedup guard (OpenCTI `ingestionDeduplication.ts`) | OpenCTI CE | Later — fold into IR-1 group key or add as extra guard | Current dedup_key is per-rule-subject against open alerts; canonical hashing with excluded volatile fields + configurable TTL could refine it, but must not change existing dedup semantics |
| Inferred relation + explanation/hash (OpenCTI `rules-utils.js::createRuleContent`, `domain/rules.ts`) | OpenCTI CE | Later optional (REBUILD) | Good audit concept; Agent 6 already has explicit evidence links/tiers; medium-large effort |
| Rule attribute aggregation MIN/MAX/SUM/AGG (OpenCTI `rules-utils.js`) | OpenCTI CE | Low priority | Useful only with aggregation views |
| Case templates / investigation flows (OpenCTI `case-domain.ts::upsertTemplateForCase`; IRIS `investigation_flows.py`, `evaluate_flows_for_alert`) | OpenCTI CE / IRIS LGPL | Later (REBUILD) | Different investigation checklists per alert rule/priority; small-medium and additive; can follow Feature #1 |
| Alert merge/escalate lifecycle & case association (IRIS `alerts.py::alerts_merge`, `AlertCaseAssociation`) | IRIS LGPL | Later | Would change alert status/lifecycle semantics; needs API contract decision |
| Notification triggers/read-unread (OpenCTI CE `notification-domain.ts`) and IRIS notification service | OpenCTI CE / IRIS LGPL | Not now | No user/auth model in CURisk; requires new subsystem |
| PIR weighted criteria score (OpenCTI `pir-utils.ts::computePirScore`) | OpenCTI **EE** | No | EE licence prohibits production/derivative use; overlaps existing Agent 6 `classify_priority` |
| Playbooks (OpenCTI `playbook-components.ts`) | OpenCTI **EE** | No | EE licence + conflicts with Agent 6 advisory-only human-in-the-loop rule |
| Generic dashboard widget engine (OpenCTI `dashboard-utils.ts`; IRIS `query_engine.py`) | OpenCTI CE / IRIS LGPL | No | Large frontend/backend subsystem; not needed for seven fixed modules |
| CVaR/VaR/drawdown risk measures (Riskfolio-Lib `RiskFunctions.py`) | Riskfolio BSD-3 | No now; formula reference only | Agent 6 has no return/loss distribution time series; applying would risk unsupported loss estimates |
| Risk contribution / risk parity (Riskfolio `RiskFunctions.py::Risk_Contribution`, `Portfolio.py::rp_optimization`) | Riskfolio BSD-3 | Optional later | Could inform a DERIVED risk-weighted concentration share; no library needed |
| Optimisation/Black-Litterman/entropy pooling (Riskfolio `Portfolio.py`, `ParamsEstimation.py`) | Riskfolio BSD-3 | No | Portfolio allocation is outside Agent 6 scope; heavy dependency stack |
| durable_rules engine (Rete/statechart) | MIT | No | Native C extension, stale toolchain (Node <13.11, Python 3.4-era), no benefit over six deterministic Python rules |
| openNPL EBA field dictionary / Django platform | MIT | No | No analytics; different stack; optional data-dictionary reference only |

## 4. Suggested delivery sequence (future implementation phases, each separately approved)

1. **Step 1 — Feature #2 (dashboard metrics)**: smallest, no schema change, immediate value; backend `dashboard.py` + `DashboardPage.tsx` + tests (+ Agent 6 i18n keys for new labels).
2. **Step 2 — Feature #3 (alert similarity + correlation graph)**: derived on read; `alerts.py::alert_dict` new key + `AlertDetailDrawer.tsx` typed list/SVG graph + tests.
3. **Step 3 — Feature #1 Phase A (cluster key/grouping)**: extend `evaluate_alerts` with optional group configuration; keep legacy correlation fields; tests.
4. **Step 4 — Feature #1 Phase B (cluster persistence + cluster→case escalation)**: requires approval for additive Agent 6 tables (`a6_alert_clusters`, `a6_alert_cluster_members`, optional `cluster_id` on cases), new endpoints, UI, tests.
5. **Optional later steps**: investigation-flow checklists per alert rule/priority (IR-8/IR-9), alert merge lifecycle (IR-5), canonical dedup guard (OC-6), risk-weighted concentration share (RF-3).

## 5. Guardrails for implementation (must be checked in any future PR)

- Only `backend/app/agents/agent6/**`, `frontend/src/agents/agent6/**`, `backend/tests/test_agent6*.py` and Agent 6 docs are modified; `backend/app/agents/agent5/**` untouched; Agent 5 results read through existing read-only helpers only.
- No changes to Agent 5 Risk Score / Risk Level / Evidence Confidence or API contract (`/api/corporate/*`, `/api/agent6/*` existing fields keep their meaning; new fields are additive).
- No new npm/pip dependency for the top-3 features (graph rendered with plain SVG/HTML; metrics are SQL/Python aggregates; clustering is Python).
- Clean-room implementation (no copied code from IRIS/OpenCTI/Riskfolio); if any permissive snippet ever copied, add licence attribution (`LICENSE_REVIEW.md`).
- Every new metric/similarity labelled `DERIVED` with basis text, null-safe when data is missing; no fabricated exposure/loss/probability.
- Existing backend pytest suite and Playwright suites (`p15`, `p16`, Agent 5 regression) must stay green; add dedicated tests for each new feature; run `npx tsc --noEmit` and `npm run build`.
