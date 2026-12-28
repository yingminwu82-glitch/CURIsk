# A6-03 — Open-Source Attribution & Source-to-Feature Mapping

This document records the actual open-source material studied for A6-03, the concepts adapted,
the concepts rebuilt, what was skipped, and the clean-room/licence position. No third-party source
code was copied, imported, vendored or linked; no new runtime dependency was added.

---

## 1. Primary reference — DFIR-IRIS (concepts only)

- **Repository:** DFIR-IRIS (studied from the source snapshot in the earlier research workspace
  `Temp/a6_oss_research/iris-backend-src` and documented in `docs/agent6/open_source_research/`).
- **Licence:** Backend LGPL-3.0; Frontend AGPL-3.0. Treated as research-only/clean-room; no IRIS
  code copied into Agent 6, no IRIS runtime dependency, no IRIS branding.

### 1.1 Actual source locations studied

| IRIS source file | Functions / classes read | Concepts extracted |
| --- | --- | --- |
| `iris-backend/source/app/models/cluster_rules.py` | `ClusterRule`, `RULE_ACTION_CREATE_CLUSTER`, column layout (`rule_conditions`, `rule_action_config`, `rule_priority`, `rule_is_active`, customer scope) | Rule-driven clustering configuration, priority order, active flag, grouping/time-window config, rule action concept |
| `iris-backend/source/app/business/cluster_rules.py` | `_rule_matches_alert` (L183), `_group_by_attribute` (L216), `_group_by_json` (L225), `_group_by_value` (L239), `_dedupe_key` (L262), `_apply_create_cluster` (L283), `evaluate_rules_for_alert` (L324), `rule_dry_run` (L363), `backfill_rule` (L399) | Rule matching filters; group-by field value extraction; deterministic dedupe key from rule id + group values + time bucket; join existing open cluster vs create; one alert per rule guard (`alert_cluster_open_for_rule_alert`); ordered rule evaluation; read-only dry-run preview; idempotent historical backfill |
| `iris-backend/source/app/models/alert_clusters.py` | `AlertCluster`, association model concepts | Cluster status, rule reference, dedupe key, customer/tenant scope, membership association, case back-reference |
| `iris-backend/source/app/business/alert_clusters.py` | `alert_cluster_open_matching` (L653), `alert_cluster_open_for_rule_alert` (L668), `alert_cluster_escalate_to_case` (L406), `alert_cluster_merge_to_case` (L475), `alert_cluster_correlation_graph` (L556), `_propagate_status_to_alerts` (L121), cluster close helpers (L280/L295) | Open-cluster lookup by customer+dedupe key; one cluster per rule/alert invariant; escalation to case reusing existing case creation; duplicate-escalation guard; cluster status update; cluster correlation graph built from real links; cluster lifecycle/close semantics |
| `iris-backend/source/app/iris_engine/cluster_rules/tasks.py` | `evaluate_alert_rules` (background task concept referenced from `business/cluster_rules.py`) | Evaluation trigger concept; A6-03 implements synchronous explicit evaluation instead of introducing Celery/background workers |
| `iris-frontend-src/src/routes/(app)/alert-clusters/[cluster_id]/AlertClusterCorrelationGraph.svelte` and cluster UI routes | Concept only | Cluster correlation graph/investigation context UI; rebuilt in React/SVG, no Svelte/AGPL code used |

### 1.2 Feature mapping (IRIS → A6-03)

| Capability | Decision | How it was implemented / why |
| --- | --- | --- |
| `ClusterRule` rule configuration (conditions, group-by, time window, priority, active) | **ADAPT** | New `a6_alert_cluster_rules` table + strict Pydantic/service whitelist validation. No arbitrary condition DSL / SQL: only whitelisted group-by fields and match criteria. |
| `_rule_matches_alert` filtering | **ADAPT** | `rule_matches_alert`: validated severity/priority/impact/status/trigger-rule filters + non-empty group values; returns explicit skip reason. |
| `_group_by_value` collection handling (sorted distinct values) | **ADAPT** | `raw_alert_field_values` / `alert_field_values`: sorted, de-duplicated fields derived from actual `A6Alert` columns; reference-backed fields validated read-only against existing same-enterprise records (reusing A6-02 validation). |
| `_dedupe_key` (rule id + group values + time bucket) | **ADAPT (improved determinism)** | SHA-256 of `{entity_id, rule_id, group_by values, time_bucket_start}` where the bucket is derived from the **alert's own UTC `created_at`**, not wall-clock evaluation time. This removes IRIS's documented re-evaluation-boundary duplicate-cluster issue and makes late/historical alert grouping deterministic. |
| `_apply_create_cluster` join-existing-or-create | **ADAPT** | Finds `OPEN`/`ACTIVE` cluster by entity+rule+dedupe key; joins or creates; frozen `ESCALATED`/`CLOSED` clusters are not mutated — follow-on cluster gets `previous_cluster_id`. |
| `alert_cluster_open_for_rule_alert` one-cluster-per-alert-per-rule guard | **ADAPT** | Application pre-check + DB `UNIQUE(alert_id, rule_id)` on memberships; repeated evaluation reports `ALREADY_CLUSTERED`. |
| `evaluate_rules_for_alert` evaluation order / result summary | **ADAPT** | Synchronous `evaluate_clusters` ordered by `priority, rule_id`, deterministic alert order, transaction commit once, structured summary of created/joined/skipped/actions. No Celery/background task added. |
| `rule_dry_run` read-only preview | **ADAPT** | `POST /cluster-rules/{id}/dry-run` read-only groups/preview with `read_only: true`; UI panel. |
| `backfill_rule` historical idempotent application | **ADAPT** | `POST /cluster-rules/{id}/backfill` reuses evaluation for one enabled rule; unique membership gives idempotency (`attached`, `skipped_already_in_cluster`). |
| `AlertCluster` + membership model | **ADAPT** | Additive `a6_alert_clusters` + `a6_alert_cluster_memberships` with immutable membership reason snapshot (rule snapshot, matched fields, time window, dedupe key), entity isolation, first/latest alert timestamps, status lifecycle. |
| Cluster lifecycle (`OPEN`/`ACTIVE`/`ESCALATED`/`CLOSED`, close helpers) | **ADAPT** | Explicit lifecycle in A6-03: `OPEN→ACTIVE` at ≥2 members, `ESCALATED` on case escalation, `CLOSED` on manual close (escalated close only after case COMPLETED/CANCELLED). No reactivation (deliberate, documented). |
| `alert_cluster_escalate_to_case` (reuse existing case creation, duplicate guard, cluster status, history) | **ADAPT** | `escalate_cluster` reuses Module 06 `cases.create_case(..., commit=False)` in one transaction with association + audit + cluster status; explicit human API confirmation; one-cluster-one-case DB unique constraint + idempotency key (stronger than IRIS's check-then-raise); selected alerts/member snapshot/case anchor; no automatic alert status propagation beyond existing `create_case` behavior. |
| `alert_cluster_merge_to_case` (merge cluster into existing case) | **SKIP (deferred)** | Not required by A6-03 scope; risk of unintended case-scope mutation; documented as deferred. |
| `alert_cluster_correlation_graph` node/edge payload deduplication/real links | **ADAPT / REBUILD** | Backend graph nodes = real member alerts, edges = persisted membership with rule/group references; React/SVG graph rebuilt from A6-02 component. No VisNetwork or shared IOC/asset node model copied. |
| `_propagate_status_to_alerts` (IRIS mutates member alert statuses on cluster changes) | **SKIP** | A6-03 explicitly must not automatically change original alert lifecycle/status/risk score/evidence; only the existing Module 06 single-alert `create_case` behavior applies to the anchor alert. |
| IRIS permissions / user model / customer table / PostgreSQL JSONB / Celery / Redis / SQLAlchemy relationships | **SKIP** | Agent 6 has its own SQLite/SQLAlchemy JSON model and no user/auth subsystem; concepts only. |
| IRIS frontend Svelte components (`AlertClusterCorrelationGraph.svelte`, cluster pages, merge dialogs) | **SKIP (AGPL clean-room)** | Rebuilt from scratch in React + inline SVG (`ClusterIntelligencePanel`, `ClusterRulesPanel`, reuse of Agent 6 `SimilarAlertGraph`); no AGPL code copied. |

---

## 2. Secondary reference — OpenCTI Community Edition (Apache-2.0)

- **Studied:** Community Edition concepts for entity relationship exploration / investigation context
  and visual relationship review, plus research notes in `docs/agent6/open_source_research/`
  (`PROJECT_COMPARISON.md`, `SOURCE_CODE_ANALYSIS.md`, `INTEGRATION_PROPOSAL.md`,
  `LICENSE_REVIEW.md`). Actual CE files in the research workspace (`oc_files/`) were previously
  inspected for relationship/rules/explanation concepts (`stixCoreRelationship.js`,
  `stixCoreObject.js`, `rules-utils.js`, `domain-rules.ts`).
- **Used for A6-03:** UI/UX concept only — showing a cluster as an explainable investigation
  context with a relationship graph, member drill-down, and linked case association. No OpenCTI
  code, GraphQL/STIX model, platform architecture or Enterprise Edition code was used.
- **Not used:** EE-only PIR/playbook components, generic dashboard widget engine, OpenCTI's data
  model/persistence. Licence: Apache-2.0 for CE; no copied snippet requiring attribution.

| OpenCTI CE concept | Decision | A6-03 treatment |
| --- | --- | --- |
| Relationship exploration / graph-based investigation context | **REBUILD (concept)** | Cluster detail graph + members + linked case navigation in React/SVG; no copied code. |
| Inferred relation with explanation/hash | **SKIP for A6-03** | A6-03 explanations are deterministic rule/group/time-window facts; no inferred relations. |
| Case/task containers, PIR scoring, playbooks, dashboards | **SKIP** | Not applicable to A6-03; existing Agent 6 Module 06 case model reused. |

---

## 3. Other projects (evaluated and skipped)

| Project | Licence | Decision | Reason |
| --- | --- | --- | --- |
| `durable_rules` | MIT | **SKIP** | Concept of deterministic rule matching noted; C-core/stale dependency is not suitable; no dependency added; Python rule engine is simpler and testable in-repo. |
| `openNPL` | MIT (as noted in research) | **SKIP** | Loan/NPL domain mismatch with Agent 6 alert clustering/case escalation. |
| `Riskfolio-Lib` | BSD-3 | **SKIP** | Portfolio risk optimisation domain, heavy scientific dependencies; unrelated to A6-03. |

No new pip/npm packages or external services were introduced.

---

## 4. Clean-room & licence compliance statement

- All A6-03 Python, TypeScript, React and CSS code was independently written for CURisk using the
  researched concepts and the project's own existing patterns (`alerts.py`, `similarity.py`,
  `cases.py`, Agent 6 UI conventions).
- No IRIS/OpenCTI/durable_rules/openNPL/Riskfolio source code, templates, data models, SQL,
  comments or UI markup were copied. No third-party licence files/notices are required because no
  third-party code is distributed in this repository change.
- IRIS LGPL-3.0/AGPL-3.0 and OpenCTI EE restrictions were treated as a prohibition on code
  reuse; only public conceptual/architectural patterns documented in
  `docs/agent6/open_source_research/` were referenced.
- The existing Agent 6 code (including A6-01/A6-02) is CURisk's own implementation and remains
  unchanged except for the additive shared touches listed in `IMPLEMENTATION_REPORT.md`.

---

## 5. Source-to-feature summary for final reporting

- **IRIS functions actually referenced:** `ClusterRule`, `RULE_ACTION_CREATE_CLUSTER`,
  `_rule_matches_alert`, `_group_by_attribute`, `_group_by_json`, `_group_by_value`,
  `_dedupe_key`, `_apply_create_cluster`, `evaluate_rules_for_alert`, `rule_dry_run`,
  `backfill_rule`, `AlertCluster`, `alert_cluster_open_matching`,
  `alert_cluster_open_for_rule_alert`, `alert_cluster_escalate_to_case`,
  `alert_cluster_merge_to_case` (evaluated/skipped), `_propagate_status_to_alerts`
  (evaluated/skipped), `alert_cluster_correlation_graph`, and the cluster task concept
  `evaluate_alert_rules`.
- **OpenCTI CE concepts actually referenced:** relationship exploration / graph-based
  investigation context (concept only).
- **REUSE:** none (no third-party code reused).
- **ADAPT:** rule configuration/matching, whitelisted group-by values, deterministic time
  buckets, stable dedupe keys, join-or-create, one-alert-per-rule guard, dry-run, backfill,
  cluster/membership persistence, lifecycle, escalation-to-case reuse, duplicate-escalation
  guard, correlation graph payload.
- **REBUILD:** Agent 6 cluster services/API, React Cluster Intelligence UI, SVG cluster graph reuse
  binding, escalation confirmation/status UI, Module 06 case-cluster section.
- **SKIP:** IRIS merge-to-case, alert status propagation, permissions/customer/Celery/PostgreSQL
  architecture, all IRIS/OpenCTI frontend code, durable_rules/openNPL/Riskfolio integration.
