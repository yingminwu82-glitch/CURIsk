# Agent 6 — Source Code Analysis of Candidate Open Source Projects

> Research date: 2026-12-26. Every statement below is based on source files inspected in the snapshots described in `PROJECT_COMPARISON.md` §1. No project was modified; no code was copied into CURisk.

---

## 1. OpenCTI (`OpenCTI-Platform/opencti`, branch `master`)

### 1.1 Repository structure (observed)

- Root: `client-python/`, `opencti-platform/`, `opencti-worker/`, `scripts/`, `fds-migration/`, `patch/`, `LICENSE`, `package.json`, `yarn.lock`, `renovate.json5`.
- `opencti-platform/opencti-graphql/src/`: `modules/` (≈100 domain modules), `domain/`, `database/`, `rules/`, `schema/`, `resolvers/`, `graphql/`, `http/`, `manager/`, `listener/`, `parser/`, `migrations/`, `enterprise-edition/`, `initialization.ts`, `boot.ts`.
- `opencti-platform/opencti-front/src/private/components/`: `cases/`, `workspaces/` (`dashboards/`, `investigations/`), `pir/`, `widgets/`, `custom_views/`, `data/`, `events/`, `analyses/`, `settings/`, `integrations/` …
- `modules/` observed include: `case`, `task`, `notification`, `notifier`, `pir`, `playbook`, `rule`, `workflow`, `dashboard`, `customView`, `savedFilter`, `merge`, `ingestionDeduplication`, `ingestionHealth`, `exclusionList`, `retentionRules`, `decayRule`, `metrics`, `publicDashboard`, `requestAccess`, `entitySetting`, `settings`, `workspace` …

### 1.2 Backend architecture

- GraphQL API over a TypeScript service layer. Domain services live in `src/domain/*` and `src/modules/<module>/*-domain.ts` / `*-resolvers.ts` / `*-graphql.ts` / `*.graphql`.
- Persistence is not SQL: `src/database/engine.ts` (166 KB), `engine-query-builder.ts` (69 KB), `engine-indices.ts`, `engine-mapping-generator.ts` indicate an Elasticsearch/OpenSearch-style search engine, with `redis.ts`/`redis-stream.ts` for caching/streams and `rabbitmq.js` for messaging. `src/database/middleware.ts` and `middleware-loader.ts` are the central create/update/delete/load layer used by domain modules.
- Authentication/authorisation is woven through domain services (e.g. `AuthContext`/`AuthUser` parameters on every domain function in `case-domain.ts`, `task-domain.ts`, `notification-domain.ts`).
- `src/database/ingestionDeduplication.ts` imports `enterprise-edition/ee` and checks `isEnterpriseEdition()` / `INGESTION_DEDUPLICATION_FEATURE_FLAG` → an enterprise-gated feature inside the CE repository.

### 1.3 Relationship processing

- `src/domain/stixCoreRelationship.js` (12 KB inspected): `findStixCoreRelationshipsPaginated`, `buildStixCoreRelationshipTypes`, `addStixCoreRelationship` (line 106), `stixCoreRelationshipDelete`, `stixCoreRelationshipDeleteByFromAndTo`, `stixCoreRelationshipEditField`, `stixCoreRelationshipEditContext`, `stixCoreRelationshipCleanContext`; statistics `stixCoreRelationshipsDistribution` / `stixCoreRelationshipsNumber` read both `READ_INDEX_STIX_CORE_RELATIONSHIPS` and `READ_INDEX_INFERRED_RELATIONSHIPS`, and `stixCoreRelationshipsMultiTimeSeries` builds time-series per parameter. Relations are stored and queried through the search engine (`pageRelationsConnection`, `elCount`, `timeSeriesRelations` from `database/middleware`).
- `src/domain/stixCoreObject.js` (76 KB inspected): object queries, pagination helpers for containers/reports/cases/notes/opinions, relation add/delete (`stixCoreObjectAddRelation(s)`, `stixCoreObjectDeleteRelation`), export/enrichment/analysis hooks, connected-object distributions.
- The interesting algorithmic layer is the **inference rule engine** below.

### 1.4 Inference rules (`src/rules/`, `src/domain/rules.ts`)

- `src/rules/rules-definition.ts` statically registers 31 rule definitions (`attributed-to-attributed`, `attribution-indicator-indicates`, `belongs-to-attributed`, `indicate-sighted`, `observed-sighting`, `part-of-part`, `related-to-related`, `sighting-incident`, `sighting-indicator`, `sighting-observable`, vulnerability rules, …); `src/domain/rules.ts::RULES_DECLARATION` lists 30 of them (plus `RelatedToRelatedRule` when `DEV_MODE`). Each rule directory has its own `*Definition` / `*Rule` files.
- `src/domain/rules.ts` imports every rule and declares `RULES_DECLARATION: Array<RuleRuntime>`; `getRules` merges declaration with persisted activation records (`ENTITY_TYPE_RULE`, `active`); `setRuleActivation` toggles activation via `createEntity` + `createRuleTask` (background task) when the RULE_ENGINE module is active.
- `src/rules/rules-utils.js`: `RULES_ATTRIBUTES_BEHAVIOR` defines how inferred relations aggregate attributes:
  - sightings: `first_seen: MIN`, `last_seen: MAX`, `attribute_count: SUM`, `objectMarking: AGG`;
  - basic relationships: `start_time: MIN`, `stop_time: MAX`, `objectMarking: AGG`;
  - core objects: `objectMarking: AGG`.
  `createRuleContent(ruleId, dependencies, explanation, data)` requires dependencies/explanations to have internal IDs and stores `{ field: "rule-<id>", content: { explanation, dependencies, data, hash: shortHash(explanation) } }`.
- `src/rules/containerWithRefsBuilder.ts` (14.5 KB), `relationToRelationBuilder.ts` (5.9 KB), `relationWithRelationBuilder.ts` (4.2 KB) are shared builders that compose the per-type rule implementations (files present in `src/rules/`).
- What this does: when an object is created/updated, active rules inspect its relations and create/update inferred relations, recording an explanation, its dependency list and a hash of the explanation so repeated inference is idempotent and auditable. (We inspected the definitions/runtime wiring, not every rule's body.)

### 1.5 Alerting / notification (`src/modules/notification/notification-domain.ts`)

- Triggers: `addTrigger` (line 81) supports two scopes — `TRIGGER_SCOPE_KNOWLEDGE = 'knowledge'`, `TRIGGER_SCOPE_ACTIVITY = 'activity'` — and two types: `TriggerTypeValue.Live` and digest triggers; live triggers require at least one event type; filter groups are validated with `validateFilterGroupForStixMatch` / `validateFilterGroupForActivityEventMatch`.
- Recipients: `extractUniqRecipient` enforces a single recipient (enterprise/admin capability checks).
- Notifications: `addNotification` (line 381), `notificationGet`, `notificationsFind`, `myNotificationsFind`, `myUnreadNotificationsCount` (line 356), `notificationEditRead` (line 375), `notificationDelete`; edits go through `createEntity`/`patchAttribute` from `database/middleware` and publish Redis `notify(...)` bus events.
- This is a **notification/trigger system**, not an alert scoring engine; severity/priority scoring as in Agent 6 does not exist here.

### 1.6 Case / task management

- `src/modules/case/case-domain.ts`: `findById`, `findCasesPaginated`, `upsertTemplateForCase` (creates real tasks from `TaskTemplate` entities linked by `TEMPLATE_TASK_RELATION`, then calls `taskAdd`).
- `src/modules/case/case-incident/case-incident-domain.ts`: `addCaseIncident` (sanitizes `caseTemplates`, fills `createdBy` via `resolveUserIndividual`, `createEntity(..., ENTITY_TYPE_CONTAINER_CASE_INCIDENT)`, applies templates), `caseIncidentContainsStixObjectOrStixRelationship`.
- Modules `case/case-incident`, `case/case-rfi`, `case/case-rft`, `case/case-template`, `case/feedback`.
- `src/modules/task/task-domain.ts`: `taskAdd`, `taskDelete`, `taskEdit`, `caseTasksPaginated` (tasks attached to a case via `RELATION_OBJECT`), `taskParticipantsPaginated` (`RELATION_OBJECT_PARTICIPANT`), `findAllByCaseTemplateId`, relation add/delete.
- `src/modules/task/task-template/*`: templates (domain/converter/resolvers/graphql).
- Cases are STIX container objects related to other STIX objects; there is no SLA/due-date/overdue concept in these files (unlike Agent 6 cases).

### 1.7 Deduplication (`src/database/ingestionDeduplication.ts`)

- `INGESTION_DEDUPLICATION_TTL = 86400` seconds.
- `INGESTION_DEDUPLICATION_DEFAULT_EXCLUDED_FIELDS = ['modified', 'x_opencti_modified_at']` (volatile dates excluded from hashing); `NEVER_HASHED_FIELDS = ['clientMutationId']`.
- `INGESTION_DEDUPLICATION_ALLOWED_TYPES` lists SDO types whose standard id derives from plain fields; excludes uploads, upsert operations and replayed stream events (`getDraftContext`, `context.eventId` checks in `prepareIngestionDeduplication`).
- Uses `generateStandardId(type, input)` plus `createHash` + `jsonCanonicalize` (canonical JSON) and Redis get/set helpers to skip duplicate ingestion; rules are configured per `target_type` (`findIngestionDeduplicationRules`).
- Enterprise gating: imports `isEnterpriseEdition` from `enterprise-edition/ee` and `INGESTION_DEDUPLICATION_FEATURE_FLAG`.

### 1.8 Dashboard / workspaces

- `src/modules/dashboard/dashboard-utils.ts`: validates dashboard import manifests (`checkDashboardConfigurationImport`, `readManifestWithValidWidgets`), resolves saved filter references in widget data selections (`resolveSavedFilterReferences`/`resolveSavedFiltersInDataSelection`), exports/imports widget configurations (`exportDashboardWidget`, `importDashboardWidgetConfiguration`, `convertWidgetsIds`).
- Frontend `opencti-front/src/private/components/workspaces/`: `Workspaces.tsx`, `Root.tsx`, `WorkspaceCreation.tsx`, `WorkspaceDuplicationDialog.tsx`, `dashboards/`, `investigations/`. Components under `components/cases/`: `CaseIncidents.tsx`, `CaseRfis.tsx`, `CaseRfts.tsx`, `Tasks.tsx`, `Feedbacks.tsx`, `CaseUtils.tsx`, with sub-folders `case_incidents/`, `case_rfis/`, `case_rfts/`, `tasks/`, `feedbacks/`.

### 1.9 PIR (`modules/pir`) and Playbooks (`modules/playbook`) — EE licensed

- `modules/pir/pir-domain.ts` and `pir-utils.ts` carry the **Enterprise Edition** header ("This file is part of the OpenCTI Enterprise Edition ('EE') and is licensed under the OpenCTI Enterprise Edition License").
  - `pir-utils.ts::computePirScore` (line 91): collects explanation criteria, deduplicates criteria by their filter JSON, `maxScore = Σ pir_criteria.weight`, `criteriaCount = Σ matched criterion.weight`, returns `Math.round(criteriaCount / maxScore * 100)` (0 if maxScore ≤ 0). `constructFinalPirFilters` adds a type filter for `PirType.ThreatLandscape`; `updatePirInformationOnEntity`, `diffPirExplanations`, `updatePirExplanations`, `createPirRelation` maintain per-entity PIR scores/explanations.
  - Domain functions: `pirAdd`, `updatePir`, `deletePir`, `pirFlagElement`, `pirUnflagElement`, `findPirHistory`, relationships distribution/time-series for PIRs.
- `modules/playbook/playbook-components.ts` also carries the EE header. `PLAYBOOK_COMPONENTS` (line 606) registers components such as `PLAYBOOK_INTERNAL_MANUAL_TRIGGER`, `PLAYBOOK_INTERNAL_DATA_CRON`, `PLAYBOOK_MATCHING_COMPONENT`, `PLAYBOOK_REDUCING_COMPONENT`, `PLAYBOOK_CONNECTOR_COMPONENT`, `PLAYBOOK_RULE_COMPONENT`, logger/internal data stream; each component has `configuration_schema`/`schema` and an executor. `playbook-utils.ts` (no EE header) contains helpers: `filterBundleElements`, `assertNodeConfigurationIsComplete`, `parsePlaybookDefinition`, `checkPlaybookDefinitionFilters`, conversion helpers.
- Agent 6 recommendation actions are advisory-only and Python; playbooks are neither compatible nor license-compatible for copying.

### 1.10 Dependencies / maintenance (OpenCTI)

- Repository is a Yarn monorepo (`package.json`, `yarn.lock`, `nx.json`, `renovate.json5`), TypeScript (`language: TypeScript` via API metadata). Backend relies on a search engine and Redis/RabbitMQ (evidenced by `database/engine.ts`, `redis.ts`, `rabbitmq.js`). It is a platform-scale service, not an embeddable library; `client-python` exists only as an API client.
- Maintenance: very active; 10.7k stars; pushed 2026-12-26; 2,194 open issues; dual license (CE Apache-2.0 + EE licence).

---

## 2. IRIS (`dfir-iris/iris-web` meta + `iris-backend` + `iris-frontend`)

### 2.1 Repository structure

- `iris-web` meta repo (`master`, v3.0.0): `docker-compose.yml`, `docker-compose.build.yml`, `.gitmodules` (submodules `iris-backend` branch `develop`, `iris-frontend` branch `master`), `GPL-3.0.txt`, `LICENSE.txt` (LGPL-3.0), `scripts/`, `docs/`. It contains no business source itself.
- `iris-backend` (`develop`, §README: "v3.0.0", Flask REST API, Celery workers, PostgreSQL schema, alembic 92 migrations):
  - `source/app/blueprints/` HTTP surface (`rest/v2/` current REST API; authorisation decorators only here)
  - `source/app/business/` domain processing (one module per domain)
  - `source/app/datamgmt/` persistence (only layer touching the DB engine)
  - `source/app/models/` SQLAlchemy models; `source/app/schema/` marshmallow serialisation
  - `source/app/iris_engine/` cross-cutting engine (`modules`, `tasker` Celery, `notifications`, `collab`, `llm`, `mail`, `access_control`, `observability`, `backup`, `cluster_rules`, `ai_workflows`)
  - `source/app/alembic/`, `source/tests/` pytest
  - `pyproject.toml` contains import-linter contracts enforcing layer boundaries (e.g. "Do not import sqlalchemy from the business layer", "Do not import the persistence layer from the API layer").
- `iris-frontend` (`master`, AGPL-3.0, SvelteKit 2 / Svelte 5 / Tailwind / Vite): `src/routes/(app)/{alerts, alert-clusters, cases, dashboards, dim-tasks, war-rooms, settings, ...}`, `src/lib/{services,components,stores,types,...}`; component folders e.g. `routes/(app)/alerts/components/{AlertCard,AlertFilters,AlertRelatedGraph,AlertsBoard,alerts-merge-dialog.svelte,alert-detail-dialog.svelte,alert-history-dialog.svelte}`, `routes/(app)/alert-clusters/[cluster_id]/{AlertClusterCorrelationGraph.svelte, AlertClusterEscalateDialog.svelte, ...}`.

### 2.2 Alert model and lifecycle (`models/alerts.py`, `business/alerts.py`)

- `models/alerts.py::Alert` (line 47) fields include: `alert_title`, `alert_description`, `alert_source`, `alert_source_ref`, `alert_source_link`, `alert_source_content` (JSON), `alert_severity_id`, `alert_status_id`, `alert_context` (JSON), `alert_source_event_time`, `alert_creation_time`, `alert_note`, `alert_tags`, `alert_owner_id`, `modification_history`, `alert_customer_id`, `alert_classification_id`, `alert_resolution_status_id`, `alert_investigation_flow_id`, `date_update`, `resolved_at`.
  - Comment in source explains `resolved_at` is set the first time an analyst assigns a non-null `alert_resolution_status_id` and cleared if reverted — enabling `MTTR (resolved_at − alert_creation_time)` without walking `modification_history`.
- `AlertCaseAssociation` (line 40): many-to-many alert↔case; `AlertSeverity`, `AlertStatus`, `AlertResolutionStatus` lookup tables; `SimilarAlertsCache` (line 124) and `AlertSimilarity` (line 160), see §2.3.
- `business/alerts.py`: `alerts_search`/`alerts_search_grouped`, `alerts_create` (creates IOCs/assets and enqueues rule evaluation via `_enqueue_rule_evaluation`), `alerts_get_related` (line 429), `alerts_update`, `alerts_escalate` (line 633), `alerts_merge` (line 676), `alerts_unmerge` (line 711), `alerts_batch_merge` (line 727), `alerts_batch_escalate` (line 786). Merge/escalate mark alerts `Merged`/`Escalated`, create or link a case (`create_case_from_alerts`, `merge_alert_in_case`) and dedupe imported IOCs by (value, type) and assets by (name, type) (as documented in the cluster merge docstring).

### 2.3 Alert similarity and related-alert graph

- `datamgmt/alerts/alerts_db.py::cache_similar_alert` (line 1566) copies alert assets (name/type) and IOCs (value/type) into `SimilarAlertsCache` with indices on alert, asset name and IOC value.
- `register_related_alerts` (line 1594): queries same-customer alerts (excluding self) where title is equal OR any asset name matches OR any IOC value matches; writes `AlertSimilarity` rows with `similarity_type` ∈ `{title_match, asset_match, ioc_match}` and matching asset/IOC ids.
- `business/alerts.py::_build_related_alerts_graph` (line 348) builds a graph payload (`_create_alert_node`, `_create_ioc_node`, `_create_asset_node`, `_create_case_node`) across related alerts and open/closed cases; `alerts_get_related` (line 429) returns related alerts by customer and days-back window.
- Frontend: `AlertRelatedGraph` component under alerts components; `AlertClusterCorrelationGraph.svelte` under `alert-clusters/[cluster_id]`.

### 2.4 Cluster/stacking rules (`models/cluster_rules.py`, `business/cluster_rules.py`, `iris_engine/cluster_rules/tasks.py`)

- `ClusterRule` (line 45) fields: `rule_name`, `rule_description`, `rule_is_active`, `rule_priority` (default 100), `rule_customer_scope` (JSONB list or null = all customers), `rule_conditions` (JSONB), `rule_action_type` (constant `RULE_ACTION_CREATE_CLUSTER = 'create_cluster'`), `rule_action_config` (JSONB).
- `business/cluster_rules.py` (465 lines):
  - `_rule_matches_alert` (line 183): evaluates the rule's `conditions` + `logic` by delegating to `apply_custom_conditions(query, Alert, condition_list)` (the same DSL as alert search filtering) and `combine_conditions`, so rule DSL semantics equal search filter semantics.
  - `_group_by_attribute` (216), `_group_by_json` (225) (dotted path walking dicts/lists), `_group_by_value` (239): resolves `group_by` fields including related collections (e.g. `iocs.ioc_value`) as sorted distinct values; null when missing.
  - `_dedupe_key` (line 262): `sha256` of `rule_id` + `group_by` field/value pairs + optional wall-clock bucket `int(now.timestamp() // time_window_seconds)` from `rule_conditions.time_window_seconds`.
  - `_apply_create_cluster` (line 283): look up open cluster via `alert_cluster_open_matching(customer_id, dedupe_key)`; if none, also check `alert_cluster_open_for_rule_alert(rule_id, alert_id)` to avoid duplicate clusters across a time-window boundary on re-evaluation; otherwise create `AlertCluster` (title from `rule_action_config.title_template` with `{alert_title}`, severity/customer copied, `cluster_source_rule_id`, `cluster_dedupe_key`, open status) and append alert.
  - `evaluate_rules_for_alert` (line 324): load active rules ordered by `rule_priority ASC, rule_id ASC`, filter by customer scope, evaluate matches, apply action, return matched-rules summary. `rule_dry_run` (363) and `backfill_rule` (399) provide preview/backfill.
- `iris_engine/cluster_rules/tasks.py` (124 lines): Celery task `iris.cluster_rules.evaluate_alert` calls `evaluate_rules_for_alert(alert_id)`, then evaluates investigation flows for the alert, and also for any newly created cluster (`evaluate_flows_for_alert_cluster`); retries on `OperationalError` with backoff.
- `models/alert_clusters.py::AlertCluster` (line 50): `cluster_title`, `cluster_description`, `cluster_status_id`, `cluster_severity_id`, `cluster_customer_id`, `cluster_owner_id`, `cluster_source_rule_id`, `cluster_case_id`, `cluster_dedupe_key` (comment: "Stacking dedupe key computed from the rule that opened the cluster. Rows sharing this key inside the rule's time window are merged into the same open cluster"), `cluster_investigation_flow_id`, `modification_history`; association table `AlertClusterAssociation` (alert_id, cluster_id).
- `business/alert_clusters.py` (696 lines): `alert_clusters_create`, `_propagate_status_to_alerts`, `alert_clusters_close`, `alert_clusters_close_resolved`, `alert_cluster_add_alerts`, `alert_cluster_remove_alert`, `alert_cluster_escalate_to_case` (line 406: raises if `cluster_case_id` set or no alerts; calls `create_case_from_alerts` with all member alerts + selected IOCs/assets; sets cluster status escalated and marks member alerts `Escalated`), `alert_cluster_merge_to_case` (line 475: merges every member alert into an existing case via `merge_alert_in_case`, marks alerts `Merged`, cluster `Escalated`), `alert_cluster_correlation_graph` (line 556: nodes `alert`/`ioc`/`asset`, dedup by (value,type)/(name,type), edges alert→ioc/asset; VisNetwork-compatible payload), `alert_cluster_open_matching` (653) and `alert_cluster_open_for_rule_alert` (668).

### 2.5 Dashboard named aggregations (`datamgmt/custom_dashboard/named_aggregations.py`, `query_engine.py`)

- `named_aggregations.py` exposes five named metrics composed with SQLAlchemy:
  - `_mttd_seconds` (line 104): `avg(alert_creation_time − alert_source_event_time)` where timestamps differ and delta > 0, time-filtered on `alert_creation_time`.
  - `_mttr_seconds` (line 131): `avg(resolved_at − alert_creation_time)` where `resolved_at IS NOT NULL` and delta ≥ 0, time-filtered on `resolved_at`.
  - `_false_positive_rate` (line 169): `(count alerts with resolution status 'false positive' / total alerts) × 100`, `None` if total = 0 or no such status.
  - `_escalation_rate` (line 188): `(count alerts with status 'escalated' / total alerts) × 100`.
  - `_alerts_window_count` (line 207): count of alerts in last 2h / 24h / 48h depending on `filters.window`.
  - Registered in `_NAMED_AGGREGATIONS = {'mttd_seconds', 'mttr_seconds', 'false_positive_rate', 'escalation_rate', 'alerts_window_count'}`.
- `query_engine.py`: widget query execution with join helpers (`_join_cases`, `_join_alert_assets`, `_join_alert_iocs`, …), time bucketing (`_floor_datetime_to_bucket` line 127, `_advance_datetime_by_bucket`, `_generate_time_bucket_range`), number/percentage formatting.

### 2.6 Case management, tasks, templates, trackers, flows, notifications, webhooks

- `models/cases.py`: `Cases` (line 46: `name`, `description`, `open_date`, `close_date`, `initial_date`, `closing_note`, `user_id`, `owner_id`, `status_id`, `state_id`, `custom_attributes`, `classification_id`, `reviewer_id`, `review_status_id`, `severity_id`, `modification_history`), `CaseTags`, `CasesEvent` (case events with parent event, dates, tags, flags), `CaseTimeline`, `CaseEventTimeline`, `CaseState`, `CaseProtagonist`, `CaseClassification`.
- `models/models.py`: `CaseTemplate` (line 52), `TaskStatus` (385), `CaseTasks` (394: `task_title`, `task_description`, `task_tags`, `task_open_date`, `task_close_date`, `task_last_update`, open/close/update user FKs, `task_status_id`, `task_case_id`, `custom_attributes`, `modification_history`), `TaskAssignee` (463, unique user+task), `GlobalTasks`.
- `models/case_trackers.py`: `CaseTrackerStep`, `CaseTracker` (source `manual|assets|iocs|tasks|evidences`, step ids, extra columns, timeline sync), `CaseTrackerRow`, etc. — user-defined case tabs mirroring case items.
- `business/investigation_flows.py` + `models/investigation_flows.py`: `InvestigationFlow` (line 47: target, conditions JSONB, priority, customer scope, active), `InvestigationFlowStep` (84: ordered steps with `step_is_required`), `AlertInvestigationProgress` (97: per-alert step completion with user/note); `_flow_matches` (310), `_candidate_flows_for` (337), `evaluate_flows_for_alert` (353), `evaluate_flows_for_alert_cluster` (369), `_deploy_flow_to_model` (386). Flows attach a checklist of steps to matching alerts/clusters automatically.
- `iris_engine/notifications/service.py`: notification service design — `notify()` atomic write (resolve per-user/admin/default channel settings for (user, event_type), insert in-app notification, SocketIO emit, Celery email), `notify_many()` batch; `_DEFAULT_CHANNEL_STATE` lists event types (`mention`, `task_assigned`, `case_state_change`, `case_assigned`, `alert_assigned`, `alert_escalated`, `war_room_message`, …) with in_app/email defaults. Model `models/notifications.py` (`Notification`, `NotificationSetting`, `CHANNELS`, `EVENT_TYPES`, `NOTIFICATION_SEVERITIES`).
- `models/webhooks.py`: `Webhook` (line 84: events JSON, condition expression text, method/url/headers/auth/body template/content type/signing secret/TLS/timeout/max_retries), `WebhookDelivery` (134).

### 2.7 Dependencies and maintenance (IRIS)

- Backend: Flask, SQLAlchemy, marshmallow, Celery, PostgreSQL (psycopg2 in requirements), RabbitMQ (docker-compose services), pytest, alembic. `pyproject.toml` enforces layered architecture via import-linter contracts.
- Frontend: SvelteKit 2, Svelte 5, Tailwind, Vite, Playwright/Vitest configs present.
- Maintenance: active; 1,686 stars, 348 forks; backend/frontend pushed 2026-12-22; v3.0.0; meta-repo pushed 2026-12-24. License: backend LGPL-3.0, frontend AGPL-3.0.

---

## 3. Riskfolio-Lib (`dcajasn/Riskfolio-Lib`, PyPI 8.0.2)

### 3.1 Package structure (source inspected)

- `riskfolio/src/`: `Portfolio.py` (270 KB), `HCPortfolio.py` (50 KB), `RiskFunctions.py` (130 KB), `ParamsEstimation.py` (89 KB), `ConstraintsFunctions.py` (109 KB), `PlotFunctions.py` (205 KB listing), `AuxFunctions.py` (51 KB), `DBHT.py`, `GerberStatistic.py`, `OwaWeights.py`, `Reports.py`, `__init__.py`.
- No web frontend; `PlotFunctions.py`/`Reports.py` only produce matplotlib charts/reports (listing evidence).

### 3.2 Risk measures (`riskfolio/src/RiskFunctions.py`)

- `VaR_Hist(X, alpha, probs)` (line 359): empirical quantile of return distribution — sorts returns, cumulative probabilities, picks threshold where cumulative probability ≥ alpha, returns negative of that return. Formula in docstring: `VaR_α(X) = −inf{ X_i : F_X(X_i) > α }`.
- `CVaR_Hist` (line 400): `VaR + (1/α) Σ q_i max(−X_i − VaR, 0)` over the tail observations (historical expected shortfall), supports non-uniform scenario probabilities `probs`.
- `WR` (line 449, worst realization), `EVaR_Hist` (669), `RLVaR_Hist` (775), `MAD`, `SemiDeviation`, `LPM`, `Expectile`, `Entropic_RM`.
- Drawdown family: `_uncompounded_drawdowns` (922), `MDD_Abs` (953: max drawdown of uncompounded cumulative returns), `ADD_Abs`, `EDD_Abs`, `DaR_Abs`, `CDaR_Abs` (1108), `EDaR_Abs`, `UCI_Abs`, plus `*_Rel` variants for compounded returns.
- Portfolio risk attribution: `Sharpe_Risk` (2166), `Risk_Contribution` (2627: per-asset contribution to the chosen risk measure, `rm` supports dozens of measures incl. MV, MAD, CVaR, EVaR, MDD, CDaR, etc.), `Risk_Margin` (2957), `Factors_Risk_Contribution` (3288), `BrinsonAttribution`.

### 3.3 Portfolio optimisation and estimation (`Portfolio.py`, `ParamsEstimation.py`, `ConstraintsFunctions.py`)

- `Portfolio` class (line 83) with properties for assets/benchmark/factors, risk constraints, linear constraints, network/cluster inputs. `assets_stats` (1180) estimates mean/covariance/kurtosis using methods such as `hist`, `ewma1/2`, `JS`, `BS`, `BOP`, `ledoit`, `oas`, `gerber1/2`, denoising methods. `blacklitterman_stats` (1325), `factors_stats` (1446), `entropy_pooling_stats` (1792).
- `optimization(model, rm, obj, ...)` (2031) builds convex programs for many risk measures (`MV`, `MAD`, `MSV`, `CVaR`, `WR`, `MDD`, `ADD`, `CDaR`, `UCI`, `EVaR`, `EDaR`, `GMD`, `TG`, `RG`, `CVRG`, `RLVaR`, `RLDaR`, `EVRG`, … mapped around lines 3501–3625) with objective options, bounds, cardinality and linear constraints. `rp_optimization` (3742) solves risk-parity/risk-budgeting (`b' log(w) ≥ c` formulation with risk-contribution targets `b`), `rrp_optimization` (4797), `wc_optimization` (5031), `frc_optimization` (5459), `owa_optimization` (5842), `frontier_limits` (6609), `efficient_frontier` (6711).
- `ParamsEstimation.py`: `mean_vector` (44), `covar_matrix` (154), `cokurt_matrix` (279), regression/PCR factor models (352–868), `black_litterman` (1104), `augmented_black_litterman` (1257), `black_litterman_bayesian` (1530), `entropy_pooling` (1716: optimal scenario weights from views/priors), `bootstrapping` (1999), `normal_simulation` (2153).
- `ConstraintsFunctions.py`: `assets_constraints` (34), `factors_constraints` (284), `integer_constraints` (392: cardinality/bounds), `assets_views` (711), `entropy_pooling_views` (992), `assets_clusters` (1418), `hrp_constraints` (1583), `risk_constraint` (1730), clustering functions (`connection_matrix`, `centrality_vector`, `clusters_matrix`, …).
- `AuxFunctions.py`: positive-definiteness fixes (`is_pos_def`, `cov_fix`), correlation conversions, distance correlation, mutual information / variation of information matrices, PCA denoising (Marchenko-Pastur `mpPDF`, `denoisedCorr`, `shrinkCorr`, `denoiseCov`), round values/weights discretisation.

### 3.4 Dependencies and maintenance (Riskfolio-Lib)

- PyPI 8.0.2 `requires_dist`: `numpy>=1.26.4`, `scipy>=1.16.1`, `pandas>=2.2.2`, `matplotlib>=3.9.2`, `clarabel>=0.11.1`, `SCS>=3.2.7`, `cvxpy>=1.7.2`, `scikit-learn>=1.7.0`, `statsmodels>=0.14.5`, `arch>=7.2`, `xlsxwriter>=3.2.2`, `networkx>=3.4.2`, `astropy>=6.1.3`, `pybind11>=3.1.0`, `vectorbt>=0.28.0`. `requires_python >=3.11`.
- Maintenance: very active (4,710 stars, 759 forks, pushed 2026-12-26, 10 open issues). License BSD-3-Clause.
- Implications for Agent 6: adding any part of this to the FastAPI backend would pull an optimisation/scientific dependency stack far larger than the whole Agent 6 service; not appropriate for the advisory, deterministic, SQLite prototype.

---

## 4. durable_rules (`jruizgit/rules`)

### 4.1 Structure and implementation

- Top level: `src/` (C engine: `rules/{json.c,rete.c,state.c,events.c,regex.c}` per `setup.py`, plus `rulespy/rules.c`, `rulesjs`, `rulesrb`), `libpy/durable/{__init__.py,engine.py,lang.py}` (1,668 lines total), `libjs/{durable.js,durableEngine.js}`, `librb`, `docs/`, `testpy/`, `testjs/`, `testrb/`, `setup.py`, `binding.gyp`, `package.json`.
- README (not the only source read): "full forward chaining implementation (Rete) … core engine implemented in C". Verified in `setup.py`: Python extension `durable_rules_engine` sources `src/rulespy/rules.c` + C library `durable_rules_engine_py` from `src/rules/{json,rete,state,events,regex}.c`.
- Python DSL (`libpy/durable/lang.py`): classes `ruleset` (390), `when_all` (338), `when_any` (344), `when_start` (374), `statechart` (508), `flowchart` (591), `stage`, `to`, `state`, `avalue`, `rule`, helpers `timeout` (618), `count` (622), `pri` (625), `cap` (628), `distinct` (631), `select` (634); module functions `post` (669), `post_batch`, `assert_fact` (675), `assert_facts`, `retract_fact`, `retract_facts`, `update_state`, `get_state`, `delete_state`, `get_facts`, `get_pending_events`.
- Python engine (`libpy/durable/engine.py`): `Closure`, `Content`, `Promise`, `To`, `Ruleset` (307), `Statechart` (514), `Flowchart` (628), `Host` (743) with `post/post_batch/assert_fact(s)/retract_fact(s)/get_state`; delegates to `durable_rules_engine` extension.
- Python examples: `testpy/testdurable.py`, `testsamples.py`, `manners.py`, `waltzdb.py`, `testdynamic.py` (rule sets, statecharts, flows, dynamic rules).

### 4.2 Packaging / compatibility / maintenance

- `setup.py` version `2.0.28`; classifiers list Python 2.6, 2.7, 3.4; `package.json` version `2.0.35` with `engines.node: ">=12.11 <13.11"` and native build via `node-gyp rebuild` (`binding.gyp`, `nan ^1.9.0`), dependencies `bindings`, `escodegen`, `esprima`.
- Repository metadata: 1,303 stars, 214 forks, 206 open issues; last push 2025-07-15 (no push in ~17 months as of research date); MIT license.
- Agent 6 compatibility: Agent 6 runs on current Python (3.14 interpreter in this environment), Windows, no C toolchain requirement currently; integrating a C-extension Rete engine would add build risk on Windows/current Python and lifecycle risk. Agent 6's rule set is small (`alerts.py::DEFAULT_RULES`, `_rule_candidates`), deterministic and tightly coupled to SQLAlchemy transactions; replacing it with a generic Rete engine is not justified. No direct adoption recommended.

---

## 5. openNPL (`open-risk/openNPL`)

### 5.1 Structure and models

- Django project: `openNPL/` (settings/urls/views), `npl_portfolio/` (EBA NPL template models), `sflp_portfolio/` (Fannie Mae SFLP models: `models/{loan,counterparty,loan_state,counterparty_state,property_collateral,property_collateral_state,enforcement,forbearance,models}.py`), `start/` (landing app), `templates/`, `tests/` (pytest/pytest-bdd), `requirements.txt`.
- `npl_portfolio/models.py`: `Portfolio` (line 39) and `PortfolioSnapshot` (line 63, `cutoff_date`); imports models one per table: `CounterpartyGroup`, `Counterparty`, `Loan`, `NonPropertyCollateral`, `PropertyCollateral`, `ExternalCollection`, `Forbearance`, `Enforcement`, `HistoricalRepayment`, `Mortgage`.
- `npl_portfolio/loan.py` (line 29 `Loan`): dozens of EBA field columns (`loan_identifier`, `instrument_identifier`, counterparty/snapshot FKs, `accounting_stages_of_asset_quality`, `accrued_interest_balance_off_book`, `amortisation_type`, `balance_at_default`, `capitalised_pastdue_amount`, `channel_of_origination`, `chargeoff_date`, `current_external_credit_rating`, `current_internal_credit_rating`, `current_reversion_interest_rate`, `default_penalty_interest_margin`, `days_in_pastdue`, `date_of_default`, `loan_legal_status`, …; `admin.py` groups fields into sections such as "Default & Legal Status — EBA Mandatory").
- `npl_portfolio/eba_field_helpers.py`: `mandatory_help`/`recommended_help`/`legacy_help` annotate fields by EBA ITS 2023/2083 classification (MANDATORY ~76 fields, RECOMMENDED ~64 fields, LEGACY remaining) and link to EUR-Lex.
- DRF viewsets in `npl_portfolio/views.py`: `npl_counterparty_api`, `npl_counterpartygroup_api`, `npl_loan_api`, `npl_property_collateral_api`, `npl_enforcement_api`, `npl_forbearance_api`, `npl_nonproperty_collateral_api`, `npl_externalcollection_api`, `npl_historical_repayment_api`, `npl_mortgage_api`; routes under `/api/npl_data/`, `/api/sflp_data/`, Swagger/Redoc in `openNPL/urls.py`.

### 5.2 Algorithms / functionality

- No risk-analytics engines were found in source: searching all app modules for NPV/IRR/provision/expected loss/LGD/PD/EAD/impairment/cash-flow logic returns only model field definitions, choices, admin form layouts and CSV import commands (`sflp_portfolio/management/commands/load_*_sflp_csv.py`). It is a CRUD/data-management platform for EBA/Fannie Mae loan-level templates.
- README warns the release is a development version with no security features.

### 5.3 Dependencies / maintenance

- `requirements.txt`: Django 5.2.20, djangorestframework, drf-yasg, numpy, pandas, scipy, Markdown, Pillow, django-leaflet, django-jazzmin, django-json-widget, django-jsoneditor, django-markdownfield, django-treebeard, django-import-export, django-countries, django-guardian, django-extensions, django-debug-toolbar, psycopg2-binary, django-model-utils, Sphinx themes, behave-django, pytest, pytest-bdd, tablib.
- Metadata: 35 stars, 16 forks, 7 open issues, pushed 2026-12-13, MIT license. Niche/small community; no overlap with Agent 6 alerting/case/scenario logic.

---

## 6. Cross-cut source observations relevant to Agent 6

- None of the five projects provides a drop-in component matching Agent 6's banking-impact model, its Agent 5 read-only input contract, or its advisory-only action boundary. The most transferable decisions are **rule-based alert clustering/dedup** and **alert-operations metrics** from IRIS, plus its **similar-alert / correlation graph** concept.
- OpenCTI's rule inference adds **explanation + hash** per inferred relation, which aligns with Agent 6's existing traceability philosophy (`linked_evidence`, `assumptions`, `tier`), but its TypeScript/GraphQL implementation and EE licensing make it a design reference only.
- Riskfolio-Lib's optimisation algorithms assume return series/weights; applying them to Agent 6 without inventing distributions would conflict with Agent 6's rule "do not calculate unsupported financial losses". Any adoption would be limited to well-defined measures where inputs exist (e.g., deterministic risk weighting/concentration), and would not require the library.
