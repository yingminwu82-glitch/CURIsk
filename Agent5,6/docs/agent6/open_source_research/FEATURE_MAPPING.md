# Agent 6 — Feature Mapping (REUSE / ADAPT / REBUILD / SKIP)

> Mapping key: **REUSE** = independent code/component directly reusable; **ADAPT** = idea/design can be integrated with adaptation; **REBUILD** = concept worth re-implementing on Agent 6's architecture; **SKIP** = not valuable or not suitable.
> Every item lists: (1) external source path, (2) what the code actually does, (3) Agent 6 module/file, (4) technical compatibility, (5) license risk, (6) estimated effort (S ≤ 1 day, M = 1–3 days, L > 3 days), (7) impact on existing Agent 6 behaviour, (8) adoption decision.
> No code was copied or installed in this phase.

## 0. Summary

| Classification | Count | Items |
|---|---:|---|
| REUSE | 0 | None — no external component is drop-in compatible with Agent 6's FastAPI/SQLAlchemy/React stack and constraints |
| ADAPT | 9 | OC-4, OC-6, IR-1, IR-2, IR-3, IR-5, IR-6, IR-9, IR-10 |
| REBUILD | 11 | OC-1, OC-2, OC-3, OC-10, IR-4, IR-7, IR-8, IR-12, RF-1, RF-3, ON-1 |
| SKIP | 13 | OC-5, OC-7, OC-8, OC-9, IR-11, IR-13, RF-2, RF-4, RF-5, RF-6, DR-1, DR-2, ON-2 |

**Top 3 recommended for Agent 6** (detail in `INTEGRATION_PROPOSAL.md`): **IR-1 Cluster/stacking rules (with IR-2 cluster→case escalation)**, **IR-6 Named alert-operations metrics**, **IR-3/IR-4 Alert similarity & correlation graph**.

---

## 1. OpenCTI mappings

### OC-1 · Rule-based relation inference with explanation + hash — **REBUILD** (adopt later, optional)
1. **Source**: `opencti-platform/opencti-graphql/src/domain/rules.ts` (`RULES_DECLARATION`, `getRules`, `getActivatedRules`, `setRuleActivation`), `src/rules/rules-definition.ts` (31 rule definitions; `RULES_DECLARATION` in `domain/rules.ts` lists 30 + dev-only `RelatedToRelatedRule`), `src/rules/rules-utils.js` (`createRuleContent`), `src/rules/{containerWithRefsBuilder.ts,relationToRelationBuilder.ts,relationWithRelationBuilder.ts}`, per-rule dirs `src/rules/<rule-name>/`.
2. **Code role**: activated rules inspect an entity/relationship on write and create/update *inferred* relations; the inferred relation carries `explanation`, `dependencies`, `data` and a `hash = shortHash(explanation)` so re-running inference is idempotent; relations are indexed separately (`READ_INDEX_INFERRED_RELATIONSHIPS`) and counted alongside explicit relations (`stixCoreRelationshipsNumber`).
3. **Agent 6 module**: Module 1 (relationship processing — facility↔evidence↔event links), Module 4 (derived correlation links between alerts), Module 6 (traceability links).
4. **Compatibility**: TypeScript/GraphQL/Elasticsearch vs Python/FastAPI/SQLAlchemy — no code reuse; the concept (inferred link + explanation list + content hash + dedupe by hash) ports cleanly to Python/JSON columns.
5. **License risk**: files examined for this item have no EE header → Community Edition Apache-2.0 (`LICENSE`). Reimplementation in Python avoids code-copy obligations; if copying any CE code, keep Apache-2.0 notice/attribution.
6. **Effort**: M–L (rule catalogue + inference runner + tests; needs new persisted fields/table if stored).
7. **Impact on existing**: additive only if inferred links are stored in new columns/tables; risk of confusing authoritative recorded links with inferred ones → must be labelled `DERIVED`/`INFERRED` (existing tier vocabulary).
8. **Adopt?** Later/optional. Lower ROI than IRIS items because Agent 6's relationship set is small and already explicitly linked (`linked_event_ids`, `linked_evidence_ids`, `linked_facility_ids`).

### OC-2 · Rule attribute aggregation behaviour (MIN/MAX/SUM/AGG) — **REBUILD** (low priority)
1. **Source**: `opencti-platform/opencti-graphql/src/rules/rules-utils.js` (`RULES_ATTRIBUTES_BEHAVIOR`, `supportedAttributes`).
2. **Code role**: defines how attributes of multiple contributing relations are merged onto an inferred relation: `first_seen` MIN, `last_seen` MAX, `attribute_count` SUM, `objectMarking` AGG; enumerates supported attributes per entity type.
3. **Agent 6 module**: Module 4 (alert correlation group aggregation: earliest/latest event time, evidence count, max exposure), Module 7 (aggregations).
4. **Compatibility**: pure concept; Python `min/max/sum` over JSON lists.
5. **License risk**: Apache-2.0 (CE file); reimplement.
6. **Effort**: S when bundled with OC-1 or clustering work.
7. **Impact**: none unless used in aggregation responses; additive display fields only.
8. **Adopt?** Low priority; not needed now (Agent 6 exposes ids, not aggregated relation attributes).

### OC-3 · Notification triggers (knowledge/activity; live/digest) + read/unread state — **REBUILD** (later, optional)
1. **Source**: `opencti-platform/opencti-graphql/src/modules/notification/notification-domain.ts` (`addTrigger` L81, `checkTriggerScope` L217, `getTriggerRecipients` L182, `myNotificationsFind` L351, `myUnreadNotificationsCount` L356, `notificationEditRead` L375, `addNotification` L381).
2. **Code role**: user/trigger rules bound to either knowledge events or activity events; live vs digest trigger types; triggers validated against filter schemas (`validateFilterGroupForStixMatch`, `validateFilterGroupForActivityEventMatch`); single recipient constraint; notifications stored with read/unread flags and unread count.
3. **Agent 6 module**: Module 4/7 (alert notifications, digest, unread inbox count).
4. **Compatibility**: TypeScript domain service + GraphQL + Redis bus; Agent 6 has no notification subsystem; Python port needed, probably without live push (polling only).
5. **License risk**: CE file (no EE header in fetched file) → Apache-2.0; reimplement.
6. **Effort**: M (new table(s), user/actor concept does not exist in Agent 6 — actors are free text; would require deciding "recipient" semantics).
7. **Impact**: additive; requires new tables/API/UI; out of current scope (no user/auth model in CURisk).
8. **Adopt?** Later/optional; SKIP for now.

### OC-4 · Case templates instantiating tasks — **ADAPT** (later, small)
1. **Source**: `opencti-platform/opencti-graphql/src/modules/case/case-domain.ts` (`upsertTemplateForCase`), `src/modules/task/task-domain.ts` (`findAllByCaseTemplateId`, `taskAdd`, `caseTasksPaginated`), `src/modules/task/task-template/*`, `src/modules/case/case-template/*`.
2. **Code role**: reads `TaskTemplate` entities linked to a `CaseTemplate` and creates real tasks linked to the case through `RELATION_OBJECT`.
3. **Agent 6 module**: Module 6 (`services/cases.py::DEFAULT_CHECKLIST` static 5-item checklist; `create_case` accepts `checklist` labels).
4. **Compatibility**: high conceptually — Agent 6 already builds a checklist list per case at creation; a "checklist template" selected by alert rule/priority is a small extension.
5. **License risk**: Apache-2.0 (CE); reimplement.
6. **Effort**: S.
7. **Impact**: additive (optional template selection; default checklist remains for backward compatibility).
8. **Adopt?** Low-priority later; useful if the bank needs different investigation checklists per alert type (e.g. collateral vs legal).

### OC-5 · Case types (Incident / RFI / RFT) + feedback — **SKIP**
1. **Source**: `src/modules/case/{case-incident,case-rfi,case-rft,feedback}`, frontend `opencti-front/src/private/components/cases/{CaseIncidents.tsx,CaseRfis.tsx,CaseRfts.tsx,Feedbacks.tsx,case_incidents/,case_rfis/,case_rfts/,feedbacks/}`.
2. **Code role**: distinct STIX container types for incident, request-for-information, request-for-takedown; feedback opinions.
3. **Agent 6 module**: Module 6.
4. **Compatibility**: low; Agent 6 has one investigation case type and fixed lifecycle/outcomes.
5. **License risk**: CE Apache-2.0 (files examined have no EE header); reimplementation would still be large.
6. **Effort**: L.
7. **Impact**: would change case model/API/UI heavily → violates "no large architecture change".
8. **Adopt?** No.

### OC-6 · Ingestion deduplication: canonical hash + TTL + volatile-field exclusions — **ADAPT** (small; later)
1. **Source**: `opencti-platform/opencti-graphql/src/database/ingestionDeduplication.ts` (`INGESTION_DEDUPLICATION_TTL = 86400`, `INGESTION_DEDUPLICATION_DEFAULT_EXCLUDED_FIELDS = ['modified','x_opencti_modified_at']`, `NEVER_HASHED_FIELDS = ['clientMutationId']`, `prepareIngestionDeduplication`).
2. **Code role**: builds a canonical JSON hash of an incoming object (excluding volatile fields), combined with a standard id, cached in Redis with a TTL; skips ingestion when an identical payload was already processed; rule table by target type.
3. **Agent 6 module**: Module 4 (`services/alerts.py::evaluate_alerts` dedup via `dedup_key` against open alerts).
4. **Compatibility**: concept maps directly (Python `hashlib.sha256(json.dumps(..., sort_keys=True))`); Agent 6 stores JSON list columns; no Redis (TTL could be evaluated against `created_at`/`alert` age or status).
5. **License risk**: file has no EE header → Apache-2.0 (note: it imports `enterprise-edition/ee` and an enterprise feature flag at runtime; copy concept only).
6. **Effort**: S.
7. **Impact**: additive if used as an *additional* dedup safeguard; changing existing `dedup_key` semantics could alter alert creation → must keep existing dedup path and only add exclusions/time-window as configurable params.
8. **Adopt?** Consider as part of IR-1 cluster work (canonical group key), not standalone.

### OC-7 · Dashboard widget manifests & saved-filter references — **SKIP** (concept only)
1. **Source**: `opencti-platform/opencti-graphql/src/modules/dashboard/dashboard-utils.ts` (`checkDashboardConfigurationImport`, `readManifestWithValidWidgets`, `resolveSavedFiltersInDataSelection`, `exportDashboardWidget`, `importDashboardWidgetConfiguration`); frontend `private/components/workspaces/{Workspaces.tsx,dashboards/,investigations/}`, `custom_views/`, `widgets/`.
2. **Code role**: validates dashboard/widget JSON manifests, resolves saved-filter references, imports/exports widget configuration.
3. **Agent 6 module**: Module 7 (fixed dashboard tables/KPIs).
4. **Compatibility**: low; React frontend exists but Agent 6 has no widget framework or saved-filter subsystem; building one is a large feature.
5. **License risk**: CE file (no EE header) → Apache-2.0.
6. **Effort**: L.
7. **Impact**: architecture change; not justified.
8. **Adopt?** No.

### OC-8 · PIR (Priority Intelligence Requirements) weighted criteria score — **SKIP code / concept only** (EE)
1. **Source**: `opencti-platform/opencti-graphql/src/modules/pir/pir-utils.ts` (`computePirScore` L91: `round(Σ matched criterion weights / Σ all criterion weights × 100)`), `pir-domain.ts` (`pirAdd`, `pirFlagElement`, `pirUnflagElement`).
2. **Code role**: user-defined weighted criteria/filters; score 0–100 per entity measuring how many weighted intelligence requirements an entity covers; explanations diffed/stored.
3. **Agent 6 module**: Module 4 (priority scoring already has `classify_priority` weighted breakdown).
4. **Compatibility**: concept portable, but files are **OpenCTI Enterprise Edition** (EE header) — not open source; copying is prohibited without an enterprise agreement.
5. **License risk**: **High** — EE Supplemental License v1.0 (see `LICENSE_REVIEW.md`).
6. **Effort**: S–M to reimplement concept; not planned.
7. **Impact**: would add a second priority scoring concept competing with existing Agent 6 priority — avoid double scoring.
8. **Adopt?** No.

### OC-9 · Playbooks (automation DAG) — **SKIP** (EE + conflicts with advisory-only boundary)
1. **Source**: `opencti-platform/opencti-graphql/src/modules/playbook/playbook-components.ts` (EE header; `PLAYBOOK_COMPONENTS` L606: manual trigger, cron, matching/reducing/connector/rule components), `playbook-utils.ts`, frontend `playbook` references under components listing.
2. **Code role**: event-driven automation graph that executes connector/rule actions.
3. **Agent 6 module**: Module 5 (Recommended Actions).
4. **Compatibility**: none; Agent 6 explicitly forbids autonomous execution (`autonomy_note`, advisory-only design).
5. **License risk**: EE license (high). `playbook-utils.ts` has no EE header (CE) but the component framework is EE.
6. **Effort**: L.
7. **Impact**: violates core governance rule.
8. **Adopt?** No.

### OC-10 · STIX relationship statistics / time series / context helpers — **REBUILD** (low priority)
1. **Source**: `src/domain/stixCoreRelationship.js` (`stixCoreRelationshipsDistribution`, `stixCoreRelationshipsNumber`, `stixCoreRelationshipsMultiTimeSeries`, `stixCoreRelationshipEditContext`), `src/domain/stixCoreObject.js` (distribution/time-series helpers).
2. **Code role**: counts/distributions/time-series over relationships, including inferred ones; edit-context support.
3. **Agent 6 module**: Module 7 (time-bucketed alert/exposure series), Module 1.
4. **Compatibility**: concepts only; Agent 6 already has counts by severity/priority.
5. **License risk**: CE files (no EE header) → Apache-2.0.
6. **Effort**: S–M (time-bucket grouping in SQLAlchemy/Python).
7. **Impact**: additive dashboard fields; overlaps with IR-6 (recommended via IRIS implementation).
8. **Adopt?** Covered by IR-6/IR-7; no separate work.

---

## 2. IRIS mappings

### IR-1 · Alert clustering / stacking rules with `group_by`, time-window dedupe key, priority and scope — **ADAPT + REBUILD** ✅ **TOP 3**
1. **Source**: `iris-backend/source/app/models/cluster_rules.py` (`ClusterRule` L45; fields `rule_priority`, `rule_customer_scope`, `rule_conditions` JSONB, `rule_action_type = 'create_cluster'`, `rule_action_config`); `business/cluster_rules.py` (`_rule_matches_alert` L183 via `apply_custom_conditions` + `combine_conditions`, `_group_by_value` L239, `_dedupe_key` L262 = sha256(rule_id + group_by values + `int(now // time_window_seconds)` bucket), `_apply_create_cluster` L283, `evaluate_rules_for_alert` L324 ordered by priority, `rule_dry_run` L363, `backfill_rule` L399); `iris_engine/cluster_rules/tasks.py` (`evaluate_alert_rules` Celery task); `models/alert_clusters.py` (`AlertCluster` L50 with `cluster_dedupe_key`, `cluster_source_rule_id`, `cluster_case_id`); `business/alert_clusters.py` (`alert_cluster_open_matching` L653, `alert_cluster_open_for_rule_alert` L668 — re-evaluation guard across window boundaries; `alert_cluster_add_alerts` L352).
2. **Code role**: when an alert is created/updated, active rules matching the alert's attributes (DSL) stack it into an existing open cluster when the computed group key (rule + selected grouping fields + time bucket) matches, otherwise open a new cluster; re-ordering by rule priority and scope; duplicate-cluster guard on re-evaluation.
3. **Agent 6 module**: Module 4 `services/alerts.py` (`evaluate_alerts`, `_rule_candidates`, `correlation_group_id = f"corr-{entity_id}"`, `dedup_key`); Module 6 `services/cases.py`.
4. **Compatibility**: Python; Agent 6 already has JSON rule params (`a6_alert_rules.params`) and JSON columns on alerts; can be rebuilt without new dependencies. SQLite/SQLAlchemy-compatible. No new tables required for a Phase-A pure-function "cluster key" mode; a full cluster entity needs new additive tables.
5. **License risk**: backend LGPL-3.0 → reimplement clean-room (do not copy code; if adapting code, LGPL obligations incl. notice/licence and relinking apply). Concept is not copyrightable.
6. **Effort**: Phase A (rule-based cluster/correlation key + group metadata in existing APIs): S–M. Phase B (persistent cluster entity, cluster list/detail, cluster→case escalation, merge semantics): M–L.
7. **Impact on existing**: additive if implemented as an extra grouping layer; existing `dedup_key` and alert lifecycle must stay unchanged; `correlation_group_id` currently entity-wide — replacing it wholesale would change existing alert responses ⇒ introduce `cluster_key`/`cluster` objects as new fields and keep `correlation_group_id` for backward compatibility.
8. **Adopt?** **Yes — highest priority.**

### IR-2 · Cluster → case escalation / merge-to-existing-case — **ADAPT + REBUILD** ✅ **TOP 3 (bundled with IR-1)**
1. **Source**: `iris-backend/source/app/business/alert_clusters.py` (`alert_cluster_escalate_to_case` L406, `alert_cluster_merge_to_case` L475), `business/alerts.py` (`alerts_merge` L676, `alerts_unmerge` L711, `alerts_batch_merge` L727, `alerts_batch_escalate` L786), `models/alerts.py` (`AlertCaseAssociation` L40).
2. **Code role**: escalates all alerts of a cluster into one new case (`create_case_from_alerts`) or merges them into an existing case (`merge_alert_in_case`), with guards (`cluster_case_id` set → reject; no alerts → reject), member alerts marked `Escalated`/`Merged`, cluster linked to case, post-create hooks and history entries. Merge dedupes imported IOCs/assets.
3. **Agent 6 module**: Module 6 `services/cases.py` (`create_case`: currently one case per alert, 409 if active case exists; `A6InvestigationCase.alert_id` single FK); Module 4 alert lifecycle.
4. **Compatibility**: Python/SQLAlchemy port; requires additive schema change if one case should link multiple alerts (e.g. `cluster_id` on cases and/or an alert-case link table), plus API additions.
5. **License risk**: LGPL-3.0 backend → clean-room reimplementation.
6. **Effort**: M–L (model + API + UI + tests).
7. **Impact**: existing single-alert case creation must remain intact; only add cluster-case flow. Needs careful idempotency (IRIS guards are a good model).
8. **Adopt?** **Yes**, as Phase B of the clustering feature.

### IR-3 · Alert similarity detection (`title_match`, `asset_match`, `ioc_match`) — **ADAPT + REBUILD** ✅ **TOP 3**
1. **Source**: `iris-backend/source/app/models/alerts.py` (`SimilarAlertsCache` L124, `AlertSimilarity` L160), `datamgmt/alerts/alerts_db.py` (`cache_similar_alert` L1566, `register_related_alerts` L1594–1630), `business/alerts.py` (`alerts_get_related` L429), frontend `iris-frontend/src/routes/(app)/alerts/components/AlertRelatedGraph` (component directory), `alert-history-dialog.svelte`.
2. **Code role**: on alert creation, same-customer alerts sharing identical title, an asset name or an IOC value are linked via `AlertSimilarity` rows with explicit `similarity_type` and matching entity IDs; lookup accelerated by a denormalised `SimilarAlertsCache` indexed on asset name / IOC value.
3. **Agent 6 module**: Module 4 (`services/alerts.py` alert creation/correlation; `AlertDetailDrawer.tsx` related alerts section; `PrioritisationPage.tsx`).
4. **Compatibility**: Python/SQLAlchemy; Agent 6 alerts already store `linked_event_ids`, `linked_evidence_ids`, `linked_facility_ids`, `entity_id`, `impact_id`, `trigger_rules`, `assessment_snapshot_id` — these replace IRIS's assets/IOCs/title as matching dimensions. Can be computed on read (no schema change) or stored in a new additive table/JSON column for performance.
5. **License risk**: LGPL-3.0 backend → reimplement concept in Agent 6 code; no code copy.
6. **Effort**: M (similarity function + typed related alerts in API + drawer UI; optional persisted similarity table).
7. **Impact on existing**: keep `related_alert_ids` (all other open alerts of the entity) and add `similar_alerts` / `similarity` fields; purely additive; no lifecycle change.
8. **Adopt?** **Yes.**

### IR-4 · Correlation graph payload (alerts ↔ shared indicators) — **REBUILD** (bundled with IR-3)
1. **Source**: `iris-backend/source/app/business/alert_clusters.py` (`alert_cluster_correlation_graph` L556–651: nodes `alert`/`ioc`/`asset`, dedup by (value,type)/(name,type), edges alert→ioc/asset), `business/alerts.py` (`_build_related_alerts_graph` L348 with `_create_alert_node` L298, `_create_ioc_node` L314, `_create_asset_node` L325, `_create_case_node` L336); frontend `AlertClusterCorrelationGraph.svelte`, `AlertRelatedGraph`.
2. **Code role**: builds a nodes+edges payload showing alert relationships through shared indicators/assets (and related cases), suitable for VisNetwork graph rendering.
3. **Agent 6 module**: Module 4 (`AlertDetailDrawer.tsx`, optional `PrioritisationPage.tsx` visualization); Module 7 maybe.
4. **Compatibility**: React frontend; Agent 6 has no graph library, but a small SVG/HTML node-link rendering is sufficient (no new dependency), or a structured list/tree if visuals are not required. Backend payload shape is simple JSON.
5. **License risk**: LGPL backend / AGPL frontend → rebuild UI and payload; no copy.
6. **Effort**: S–M (backend payload S; frontend simple SVG/canvas M).
7. **Impact**: additive UI/detail; no existing data change.
8. **Adopt?** **Yes**, as visualisation layer of IR-3.

### IR-5 · Alert merge / unmerge / batch merge / case-association lifecycle — **ADAPT** (later)
1. **Source**: `iris-backend/source/app/models/alerts.py` (`AlertCaseAssociation` L40, `Alert` status/resolution FKs, `resolved_at` doc comment), `business/alerts.py` (`alerts_escalate` L633, `alerts_merge` L676, `alerts_unmerge` L711, `alerts_batch_merge` L727).
2. **Code role**: alerts can be attached to a case (many-to-many), merged into an existing case, marked `Merged`/`Escalated`, unmerged; resolution status + `resolved_at` track lifecycle for MTTR.
3. **Agent 6 module**: Module 4 `services/alerts.py` (`_TRANSITIONS`, statuses NEW/ACKNOWLEDGED/INVESTIGATION_IN_PROGRESS/ACTION_REQUIRED/RESOLVED/CLOSED), Module 6 cases.
4. **Compatibility**: medium — Agent 6 has strict lifecycle transition table; adding MERGED/ESCALATED statuses would change existing lifecycle API contract; safer to model "merged into case" as a link/event without changing status enum, or add new optional actions.
5. **License risk**: LGPL backend → reimplement.
6. **Effort**: M.
7. **Impact**: any change to status enums is API-visible; requires explicit approval.
8. **Adopt?** Later/optional; only cluster escalation guard logic is recommended now (IR-2).

### IR-6 · Dashboard named aggregations (MTTD, MTTR, false-positive rate, escalation rate, alerts window count) — **ADAPT** ✅ **TOP 3**
1. **Source**: `iris-backend/source/app/datamgmt/custom_dashboard/named_aggregations.py` (`_mttd_seconds` L104, `_mttr_seconds` L131, `_false_positive_rate` L169, `_escalation_rate` L188, `_alerts_window_count` L207, `_NAMED_AGGREGATIONS` mapping).
2. **Code role**: derives operational metrics directly from stored alert timestamps/statuses/resolution status: mean time to detect (`alert_creation_time − alert_source_event_time` where > 0), mean time to resolve (`resolved_at − alert_creation_time`), false-positive rate (share of alerts with resolution status "false positive"), escalation rate (share of alerts with status "escalated"), alert volume in 2h/24h/48h windows.
3. **Agent 6 module**: Module 7 `services/dashboard.py::dashboard` (`alerts` block has `avg_acknowledgement_hours`, `avg_resolution_hours`, counts; no MTTD/FPR/escalation-rate/window metrics) + `DashboardPage.tsx`.
4. **Compatibility**: high — pure SQLAlchemy/Python aggregates over existing `a6_alerts` columns (`created_at`, `acknowledged_at`, `resolved_at`, `resolution_outcome`, `escalation_level`). MTTD needs a source-event timestamp: Agent 6 has `linked_event_ids` → Agent 5 `CorporateRiskEvent.event_time` (read-only) or `assessment_snapshot_id`/snapshot created_at; define explicitly as "alert created − earliest linked Agent 5 event time" or fallback to impact assessment creation; label `DERIVED` and return null when unavailable.
5. **License risk**: LGPL-3.0 → reimplement aggregate formulas in Agent 6's `dashboard.py` (formulas themselves are simple; no code copied).
6. **Effort**: S (~0.5–1 day backend + KPI cards + tests).
7. **Impact**: additive keys only in dashboard response; existing keys untouched; no DB change; no new dependencies.
8. **Adopt?** **Yes.**

### IR-7 · Generic dashboard query engine (joins, time buckets, group-by, display formatting) — **REBUILD** (later, optional)
1. **Source**: `iris-backend/source/app/datamgmt/custom_dashboard/query_engine.py` (`_floor_datetime_to_bucket` L127, `_advance_datetime_by_bucket` L151, `_generate_time_bucket_range` L174, join helpers L242–303, formatting helpers L53–115).
2. **Code role**: executes configurable widget queries over alerts/cases/assets/IOCs with time bucketing and grouped metrics.
3. **Agent 6 module**: Module 7 (time series for alerts created/resolved, exposure trends).
4. **Compatibility**: Python/SQLAlchemy; rebuilding a mini time-bucket query helper is straightforward; a full widget engine is not.
5. **License risk**: LGPL backend → reimplement.
6. **Effort**: S for time buckets; L for widget engine.
7. **Impact**: additive.
8. **Adopt?** Only time-bucket counts as an optional extension of IR-6; skip the generic engine.

### IR-8 · Investigation flows (condition-matched, ordered investigation steps with per-alert progress) — **REBUILD/ADAPT** (later)
1. **Source**: `iris-backend/source/app/models/investigation_flows.py` (`InvestigationFlow` L47, `InvestigationFlowStep` L84, `AlertInvestigationProgress` L97, cluster progress model), `business/investigation_flows.py` (`_flow_matches` L310, `_candidate_flows_for` L337, `evaluate_flows_for_alert` L353, `_deploy_flow_to_model` L386), `iris_engine/cluster_rules/tasks.py` (`evaluate_alert_rules` also calls flow evaluators).
2. **Code role**: flows with conditions (same filter DSL), priority, customer scope and ordered steps (required flag); matched to alerts/clusters and deployed as a checklist with per-step completion records.
3. **Agent 6 module**: Module 6 `services/cases.py` (`DEFAULT_CHECKLIST` currently one static 5-step list for all cases; `create_case` accepts `checklist`).
4. **Compatibility**: high conceptually — Agent 6 already has checklist items with `done/done_at/done_by/note`; adding "flow/template with ordered steps + matching condition (priority/rule/trigger type)" is a moderate extension.
5. **License risk**: LGPL backend → clean-room reimplement.
6. **Effort**: M (templates/matching + selection in `create_case` + UI).
7. **Impact**: additive if default checklist retained as fallback.
8. **Adopt?** Useful later (priority-ranked investigation playbooks), after top-3 items.

### IR-9 · Case templates — **ADAPT** (later, small)
1. **Source**: `iris-backend/source/app/models/models.py` (`CaseTemplate` L52), `business/case_templates.py`, `blueprints` case create from template.
2. **Code role**: predefined case attributes/tasks applied when creating a case.
3. **Agent 6 module**: Module 6 (`services/cases.py::create_case` with optional `checklist`, `title`, `sla_days`).
4. **Compatibility**: high; could reuse Agent 6's existing `checklist` parameter; templates per alert rule/priority/trigger rule type.
5. **License risk**: LGPL → reimplement.
6. **Effort**: S.
7. **Impact**: additive; default fallback unchanged.
8. **Adopt?** Optional small follow-up to IR-1/IR-8.

### IR-10 · Case tasks with assignees/status/open-close dates, case timelines, comments — **ADAPT** (later)
1. **Source**: `iris-backend/source/app/models/models.py` (`CaseTasks` L394, `TaskStatus` L385, `TaskAssignee` L463), `models/cases.py` (`CasesEvent` L127, `CaseTimeline` L165, `CaseEventTimeline` L200, `CaseTags`), `business/cases.py`, `business/case_timelines.py`, `business/comments.py`; frontend `routes/(app)/cases`, `[case_id]`.
2. **Code role**: tasks belong to a case, can have multiple assignees, open/close timestamps/status, tags; case timeline of events; comments; case closures/reopen.
3. **Agent 6 module**: Module 6 (`A6InvestigationCase`: single `assigned_to`, checklist, notes with kinds, no due dates per task; case-level SLA exists).
4. **Compatibility**: medium; Agent 6 checklist could gain optional per-item status/owner/due dates; adding multi-assignee means model change.
5. **License risk**: LGPL backend/AGPL frontend → reimplement.
6. **Effort**: M.
7. **Impact**: additive fields; existing checklist format should remain readable.
8. **Adopt?** Later, optional (current case module already covers checklist + notes + evidence + escalation + outcome).

### IR-11 · Case trackers (user-defined tabs, steps, mirrored items, timeline sync) — **SKIP** (over-scoped)
1. **Source**: `iris-backend/source/app/models/case_trackers.py` (`CaseTrackerStep`, `CaseTracker`, `CaseTrackerRow`), `business/case_trackers.py`, `business/case_tracker_timelines.py`.
2. **Code role**: user-defined case tabs with workflow steps, extra columns, mirroring case assets/IOCs/tasks/evidences, optional timeline sync.
3. **Agent 6 module**: Module 6.
4. **Compatibility**: low–medium; large UI/model feature.
5. **License risk**: LGPL → reimplement.
6. **Effort**: L.
7. **Impact**: large new surface; not needed for banking investigation cases.
8. **Adopt?** No.

### IR-12 · Notification service (in-app/email settings, event types, mention/task/alert events) — **REBUILD** (later, optional)
1. **Source**: `iris-backend/source/app/iris_engine/notifications/service.py` (`notify`, `notify_many`, `_DEFAULT_CHANNEL_STATE` event types, per-user/admin channel settings, SocketIO emit, Celery email), `models/notifications.py`.
2. **Code role**: per-user notification preferences by event type; in-app rows + unread state; email off by default; fan-out to multiple users.
3. **Agent 6 module**: Module 4/7 (alert notifications/digests).
4. **Compatibility**: concept only; Agent 6 has no user/auth model.
5. **License risk**: LGPL → reimplement.
6. **Effort**: M–L.
7. **Impact**: new subsystem; not in current scope.
8. **Adopt?** No (now); revisit if CURisk adds authentication/users.

### IR-13 · Outbound webhooks with conditions/templates/retries — **SKIP** (scope)
1. **Source**: `iris-backend/source/app/models/webhooks.py` (`Webhook` L84, `WebhookDelivery` L134), webhook business/delivery code in `business/`.
2. **Code role**: configurable outbound HTTP webhooks with event filter, body templates, signing, retries.
3. **Agent 6 module**: Module 7 / integrations.
4. **Compatibility**: concept only; no outbound integration requested; security review needed.
5. **License risk**: LGPL → reimplement if ever needed.
6. **Effort**: M.
7. **Impact**: new external I/O surface; out of scope.
8. **Adopt?** No.

---

## 3. Riskfolio-Lib mappings

### RF-1 · Historical VaR / CVaR (expected shortfall) formulas — **REBUILD** (later, conditional; not now)
1. **Source**: `riskfolio/src/RiskFunctions.py` (`VaR_Hist` L359, `CVaR_Hist` L400, `WR` L449, `EVaR_Hist` L669).
2. **Code role**: empirical quantile VaR and CVaR = `VaR + (1/α)·Σ q_i·max(−X_i − VaR, 0)` for a return/loss sample with optional scenario probabilities.
3. **Agent 6 module**: Module 3 `services/scenarios.py` ("estimated loss only when loss_rate supplied; no unsupported loss").
4. **Compatibility**: formulas are simple Python; but Agent 6 has no return/loss distribution time series. Applying CVaR would require scenario outcome distributions that do not exist in recorded data — would risk inventing unsupported losses.
5. **License risk**: BSD-3-Clause (permissive; attribution/no-endorsement if code snippets reused).
6. **Effort**: S for function; L for meaningful calibrated inputs (out of scope).
7. **Impact**: none now; later could power a "scenario loss distribution" module only with explicit user-supplied distribution inputs.
8. **Adopt?** No for now; reference for future scenario analytics.

### RF-2 · Drawdown risk measures (MDD/CDaR/EDaR/UCI) — **SKIP**
1. **Source**: `RiskFunctions.py` (`MDD_Abs` L953, `CDaR_Abs` L1108, `EDaR_Abs` L1155, `UCI_Abs` L1259, `_uncompounded_drawdowns` L922).
2. **Code role**: drawdown metrics over cumulative return series.
3. **Agent 6 module**: none (no time-series exposure/return data).
4. **Compatibility**: not applicable to snapshot-based exposure.
5. **License risk**: BSD-3-Clause.
6. **Effort**: n/a.
7. **Impact**: none.
8. **Adopt?** No.

### RF-3 · Risk contribution / risk parity / risk budgeting — **REBUILD** (concept; later optional)
1. **Source**: `RiskFunctions.py` (`Risk_Contribution` L2627, `Risk_Margin` L2957, `Factors_Risk_Contribution` L3288), `Portfolio.py` (`rp_optimization` L3742 docstring: minimize risk subject to `b' log(w) ≥ c` with risk-contribution targets).
2. **Code role**: Euler/marginal decomposition of portfolio risk into per-holding contributions; risk-parity weights.
3. **Agent 6 module**: Module 3 (`_map_facility` exposure mapping, `concentration` top-facility share + HHI in `_compute`/`scenario_dict`).
4. **Compatibility**: Agent 6 has no covariance matrix; a simplified deterministic "risk-weighted exposure share" (facility outstanding × mapped max dimension score share) could be computed with plain arithmetic if desired; no library needed.
5. **License risk**: BSD-3-Clause.
6. **Effort**: S (if deterministic weighted share is wanted).
7. **Impact**: additive field; must be labelled DERIVED and avoid claiming marginal loss.
8. **Adopt?** Low priority later; not in top 3.

### RF-4 · Estimators / Black-Litterman / entropy pooling / covariance denoising — **SKIP**
1. **Source**: `ParamsEstimation.py` (`mean_vector` L44, `covar_matrix` L154, `black_litterman` L1104, `entropy_pooling` L1716, `bootstrapping` L1999, `normal_simulation` L2153), `AuxFunctions.py` (`denoiseCov` L1417, `cov_fix` L170), `ConstraintsFunctions.py` (`entropy_pooling_views` L992).
2. **Code role**: statistical estimation of expected returns/covariance and scenario-weight calibration.
3. **Agent 6 module**: none (no return series; Agent 5 dimensions are scores, not returns).
4. **Compatibility**: requires heavy scientific stack (`numpy/scipy/pandas/scikit-learn/statsmodels/arch/networkx/...`) and data Agent 6 does not have.
5. **License risk**: BSD-3-Clause.
6. **Effort**: L and out of scope.
7. **Impact**: would distort Agent 6's "no invented inputs" principle.
8. **Adopt?** No.

### RF-5 · Convex portfolio optimisation, constraints, efficient frontier — **SKIP**
1. **Source**: `Portfolio.py` (`optimization` L2031, `efficient_frontier` L6711, `frontier_limits` L6609, `wc_optimization` L5031), `ConstraintsFunctions.py` (`assets_constraints` L34, `integer_constraints` L392, `risk_constraint` L1730), dependencies `cvxpy`, `clarabel`, `SCS`, etc.
2. **Code role**: mean-risk portfolio optimisation with linear/integer/risk constraints and frontier computation.
3. **Agent 6 module**: none — Agent 6 does not allocate capital or recommend exposures; actions are advisory.
4. **Compatibility**: none; heavy solver dependency stack.
5. **License risk**: BSD-3-Clause (library), solver licences vary (open-source solvers).
6. **Effort**: L.
7. **Impact**: conflicts with Agent 6's scope and "no autonomous credit decisions".
8. **Adopt?** No.

### RF-6 · Plotting and report utilities — **SKIP**
1. **Source**: `riskfolio/src/PlotFunctions.py` (204 KB), `Reports.py` (29 KB).
2. **Code role**: matplotlib charts and report generation.
3. **Agent 6 module**: Module 3/7 (frontend renders tables/KPIs; no charts currently).
4. **Compatibility**: backend-side plotting not used by CURisk's React UI.
5. **License risk**: BSD-3.
6. **Effort**: n/a.
7. **Impact**: none.
8. **Adopt?** No.

---

## 4. durable_rules mappings

### DR-1 · Rete engine C core + bindings — **SKIP**
1. **Source**: `src/rules/{json.c,rete.c,state.c,events.c,regex.c}`, `src/rulespy/rules.c`, `libpy/durable/engine.py` (Host/Ruleset/Statechart/Flowchart), `libpy/durable/lang.py`, `setup.py`, `package.json`, `binding.gyp`.
2. **Code role**: C implementation of Rete forward-chaining + state machines with Python/Node/Ruby bindings, facts/events, state persistence.
3. **Agent 6 module**: could replace `services/alerts.py::_rule_candidates` / `_TRANSITIONS` (Module 4).
4. **Compatibility**: poor — native extension build (node-gyp / setup.py) on Windows with current Python; package metadata targets old Node/Python versions; Agent 6 has only six deterministic rules and a small transition table.
5. **License risk**: MIT (permissive).
6. **Effort**: L (integration, packaging, test harness, Windows build).
7. **Impact**: would introduce a native dependency and re-implementation risk; violating simplicity.
8. **Adopt?** No.

### DR-2 · Rule DSL / statechart concepts (when_all/when_any/count/pri/distinct/timeout) — **SKIP** (ideas only)
1. **Source**: `libpy/durable/lang.py` (`when_all` L338, `when_any` L344, `when_start` L374, `ruleset` L390, `statechart` L508, `flowchart` L591, `count` L622, `pri` L625, `distinct` L631, `timeout` L618), `testpy/*`.
2. **Code role**: declarative event-condition-action/statechart DSL, including priority, counting, distinct matching, timeouts.
3. **Agent 6 module**: Module 4 (rule concepts), alert lifecycle (state machine concepts).
4. **Compatibility**: only as inspiration; Agent 6's transitions are hard-coded and covered by tests.
5. **License risk**: MIT.
6. **Effort**: n/a.
7. **Impact**: none.
8. **Adopt?** No.

---

## 5. openNPL mappings

### ON-1 · EBA NPL loan-level data dictionary (forbearance, enforcement, historical repayment, collateral, days-past-due, accounting stages) — **REBUILD** (concept; optional, later)
1. **Source**: `npl_portfolio/loan.py`, `counterparty.py`, `property_collateral.py`, `non_property_collateral.py`, `forbearance.py`, `enforcement.py`, `historical_repayment.py`, `external_collection.py`, `mortgage.py`, `eba_field_helpers.py`; `sflp_portfolio/models/*`.
2. **Code role**: comprehensive loan-level data schema (EBA NPL templates / Fannie Mae SFLP) with mandatory/recommended field metadata; no analytics.
3. **Agent 6 module**: Module 1 (recorded exposure inputs currently facility-level: type, limit, outstanding, maturity, next payment, collateral/guarantee).
4. **Compatibility**: field ideas only (Django models → Agent 6 SQLAlchemy model would be a schema redesign; not justified now).
5. **License risk**: MIT.
6. **Effort**: L if adopting fields; n/a now.
7. **Impact**: schema change; not needed for the current Agent 6 prototype.
8. **Adopt?** No (optional future reference).

### ON-2 · Django/DRF platform & admin CRUD — **SKIP**
1. **Source**: `openNPL/urls.py`, `npl_portfolio/views.py` (DRF ViewSets), `npl_portfolio/admin.py`, `requirements.txt`.
2. **Code role**: CRUD REST API + Django admin + import commands for loan templates.
3. **Agent 6 module**: none (Agent 6 already has FastAPI CRUD for its banking inputs).
4. **Compatibility**: different framework/stack.
5. **License risk**: MIT.
6. **Effort**: n/a.
7. **Impact**: none.
8. **Adopt?** No.

---

## 6. Mapping to Agent 6 modules — which external ideas land where

| Agent 6 module | Candidate external features | Classification | Recommended |
|---|---|---|---|
| 01 Relationship & Exposure | OC-1 relation inference; ON-1 loan-level data dictionary | REBUILD / SKIP | none now |
| 02 Impact Assessment | none direct (OpenCTI/PIR concept overlaps priority scoring only) | SKIP | none |
| 03 Exposure Scenarios | RF-1 CVaR/ES, RF-3 risk contribution, RF-4/RF-5 | REBUILD/SKIP | none now (formula reference only) |
| 04 Alerts / Prioritisation | IR-1 cluster rules, IR-3 similarity, IR-4 correlation graph, IR-5 merge lifecycle, OC-6 dedup hash, OC-1/OC-2/OC-10 concepts, DR-1/DR-2 | ADAPT / REBUILD | **IR-1, IR-3, IR-4, OC-6 (as part of IR-1), IR-5 later** |
| 05 Recommended Actions | OC-9 playbooks (EE, autonomous → conflicts); OC-4/IR-8/IR-9 templates are case-side | SKIP | none |
| 06 Investigation Cases | IR-2 cluster→case, IR-8 investigation flows, IR-9 case templates, IR-10 tasks/timelines, OC-4 case templates | ADAPT / REBUILD | **IR-2 (with IR-1), IR-8/IR-9 later** |
| 07 Operations Dashboard | IR-6 named metrics, IR-7 time buckets, OC-10 time series, RF-6 plotting, OC-7 widgets | ADAPT / REBUILD | **IR-6 (+ optional IR-7 time buckets)** |
