# A6-03 — API Changes

All changes are additive within Agent 6 (`backend/app/agents/agent6/routes.py`, `schemas.py`).
No existing endpoint, parameter, response field or database table was removed or renamed.
Existing Module 04/06/07 and Agent 5 APIs remain backward compatible.

Error mapping (existing `_errors()` context manager, extended only to add retryable 503):

| Exception | HTTP | Meaning |
| --- | --- | --- |
| `LookupError` | 404 | Cluster / rule / case / alert not found |
| `ValueError` | 422 | Validation / invalid selection / disabled rule for backfill |
| `RuntimeError` | 409 | Lifecycle conflict / already escalated / duplicate rule / active case conflict |
| `ClusterEscalationFailure` | 503 | Unexpected storage/concurrency failure; transaction rolled back; safe to retry with same idempotency key |
| Pydantic validation | 422 | Unknown fields (`extra="forbid"`), invalid enum/range/pattern |

---

## 1. Module 04 — Cluster Rules & Clustering APIs

### `GET /api/agent6/cluster-rules`
- Ensures default rules exist and returns all rules ordered by `priority asc, rule_id asc`.
- Response: `{items: A6ClusterRule[], total, group_by_fields[], group_by_labels{}, match_criteria_keys[], time_window_hours_range:{min:1,max:720}, note}`.
- Rule object: `rule_id, name, description, enabled, priority, group_by[], match_criteria{}, severity_filter[], time_window_hours, created_by, created_at, updated_at`.

### `POST /api/agent6/cluster-rules` (201)
- Body (`ClusterRuleCreate`, strict `extra="forbid"`):
  `rule_id?` (pattern `^[a-z0-9][a-z0-9_-]{2,79}$`, auto-generated if omitted), `name` (1–160), `description?` (≤4000), `enabled?=true`, `priority?=100` (1–1000), `group_by[]` (1–6, whitelisted fields), `match_criteria?` (`severities?, priorities?, impact_levels?, statuses?, trigger_rule_ids?`), `severity_filter?`, `time_window_hours?=24` (1–720).
- Errors: 409 duplicate `rule_id`; 422 invalid/unknown fields or group-by validation.

### `PATCH /api/agent6/cluster-rules/{rule_id}`
- Body (`ClusterRuleUpdate`, all optional, strict `extra="forbid"`): same fields as create except `rule_id`.
- 404 unknown rule; 409 not used here; 422 validation. Existing clusters keep their rule snapshot; changes apply to future evaluations.

### `POST /api/agent6/cluster-rules/{rule_id}/dry-run`
- Body (`ClusterDryRunRequest`): `entity_id` (required), `limit?=50` (1–200).
- Read-only preview; response includes `rule_id, rule_name, rule_enabled, entity_id, entity_label, dry_run_at, limit, total_matched, matched_alert_ids[], groups[{dedupe_key, group_key, group_values, time_bucket_start, time_bucket_end, alert_ids[], would_create_cluster, existing_open_cluster_id}], would_create_clusters, already_clustered_alert_ids[], skipped[{alert_id, reason}], read_only: true, basis`.
- No rows written. 404 rule; 422 invalid body/entity.

### `POST /api/agent6/cluster-rules/{rule_id}/backfill`
- Body (`ClusterBackfillRequest`): `entity_id` (required), `actor?`.
- Applies the enabled rule to all historical alerts of the entity idempotently.
- Response: `rule_id, rule_name, entity_id, entity_label, evaluated_at, attached, memberships_added, clusters_created, skipped_already_in_cluster, skipped[], actions[], actor, basis`.
- 404 rule; 422 disabled rule / invalid body. Re-running attaches 0 and reports already-clustered count.

### `POST /api/agent6/entities/{entity_id}/clusters/evaluate`
- Body optional (`ClusterEvaluateRequest`): `actor?`, `rule_ids?[]`, `alert_ids?[]`.
- Evaluates enabled rules (or selected enabled rule_ids) in priority order against same-enterprise alerts.
- Response: `entity_id, entity_label, evaluated_at, rules_evaluated[{rule_id, rule_name, enabled, priority, group_by, time_window_hours, alerts_evaluated, matched_alerts, clusters_created, joined_memberships, skipped[], actions[{action: CREATED|JOINED, alert_id, cluster_id, membership_id, matched_fields, dedupe_key, time_bucket_start, time_bucket_end}]}], clusters_created, memberships_added, clusters_updated, skipped[], created_cluster_ids[], membership_ids[], actor, basis`.
- 404 unknown rule id in `rule_ids`; 422 invalid body; 409 conflict with concurrent evaluation (retryable).

### `GET /api/agent6/clusters`
- Query: `entity_id?`, `status?` (`OPEN|ACTIVE|ESCALATED|CLOSED`), `rule_id?`, `severity?` (`CRITICAL|HIGH|MEDIUM|LOW`), `q?` (cluster id, entity, title, rule id/name, group key, dedupe key, member alert ids/titles), `from_date?`, `to_date?` (`YYYY-MM-DD`, UTC; cluster alert activity must overlap the date range), `sort?` (`latest_desc` default, `first_asc`, `severity_desc`, `member_count_desc`, `updated_desc`), `limit?=50` (1–200), `offset?=0`.
- Response: `items[A6AlertClusterSummary], total, limit, offset, returned, has_more, statuses[], status_counts{OPEN,ACTIVE,ESCALATED,CLOSED}, filters{}, basis`.
- Summary fields: cluster_id, entity_id, entity_label, title, status, rule_id, rule_name, group_by, group_key, group_values, dedupe_key, time_window_hours, time_bucket_start/end, previous_cluster_id, member_count, alerts_present_count, severity_distribution{}, priority_summary{counts, highest_priority}, first_alert_at, latest_alert_at, escalated_at, associated_case_id, associated_case_status, closed_at/by/reason, created_by/at, updated_at.
- 422 invalid filters/date formats/limit/offset.

### `GET /api/agent6/clusters/{cluster_id}`
- Returns complete cluster detail:
  `cluster{summary}, cluster_id, entity_id, entity_label, status, rule{rule_id, rule_name, rule_snapshot}, member_count, severity_distribution, priority_summary, shared_attributes{field:{field,values,display}}, matching_values{field:[values]}, time_window{hours,start,end,timezone,boundary_policy}, dedupe_key, group_key, group_by, previous_cluster_id, members[A6AlertClusterMember], explainability{}, graph{}, timeline[], case_association{}, basis`.
- `A6AlertClusterMember`: alert summary fields (title, severity, priority, urgency, status, impact_level, created_at, impact_id, assessment_snapshot_id, trigger_rules, linked_event/evidence/facility_ids, etc.) + `membership_id, joined_at, alert_created_at, rule_id, matched_fields, reason, source, alert_missing`; original alert data is read-only. Missing alert records are reported (`alert_missing: true`) rather than fabricated.
- 404 unknown cluster.

### `GET /api/agent6/clusters/{cluster_id}/members`
- `{cluster_id, entity_id, entity_label, items[A6AlertClusterMember], total, basis}`. 404 unknown cluster.

### `GET /api/agent6/clusters/{cluster_id}/graph`
- `{cluster_id, entity_id, graph:{nodes[], edges[], node_count, edge_count, signal_edge_counts{CLUSTER_MEMBERSHIP}, anchor_alert_id, rule_id, group_by, group_values, basis}}`.
- Nodes are present member alerts (anchor = `SOURCE`); edges are persisted membership edges from anchor to each other member with `signal: "CLUSTER_MEMBERSHIP"` and references to the rule/group fields. 404 unknown cluster.

### `GET /api/agent6/clusters/{cluster_id}/explainability`
- `{cluster_id, entity_id, entity_label, matched_rule{rule_id, rule_name, rule_snapshot, group_by, match_criteria, severity_filter}, group_by, shared_fields, matching_values, time_window, dedupe_key, group_key, memberships[{alert_id, alert_present, alert_created_at, joined_at, rule_id, matched_fields, reason, why}], causal_inference:false, llm_used:false, basis}`. 404 unknown cluster.

### `POST /api/agent6/clusters/{cluster_id}/close`
- Body optional (`ClusterCloseRequest`): `reason?` (≤2000), `actor?`.
- Allowed for `OPEN`/`ACTIVE`; for `ESCALATED` only after linked case is `COMPLETED`/`CANCELLED`. Returns cluster detail. 404 unknown; 409 already closed / active linked case / missing linked case; 422 invalid body.

---

## 2. Module 06 — Cluster-to-Case Escalation APIs

### `POST /api/agent6/clusters/{cluster_id}/escalate`
- Body (`ClusterEscalationRequest`, strict `extra="forbid"`):
  - `reason` (1–2000, required),
  - `alert_ids?` (list of member alert IDs; omitted = all members; non-empty; IDs must be cluster members),
  - `idempotency_key?` (8–120 chars, `[A-Za-z0-9._:-]+`; generated `auto-<escalation_id>` if omitted),
  - `title?` (≤300), `assigned_to?`, `assigned_by?`, `sla_days?` (1–365), `due_date?`, `initial_note?` (≤4000), `actor?`, `checklist?[]`.
- Returns `200` (`A6ClusterEscalationResult`):
  `cluster_id, cluster_status, entity_id, escalated:true, escalation_status:"ESCALATED", idempotent_replay:bool, already_escalated:true, idempotency_key, escalation{...case_association...}, case{full A6Case}, case_id, selected_alert_ids[], selected_alert_count, cluster_member_snapshot[], source_evidence_refs{}, audit_attempt{...}, basis`.
- Errors: 404 cluster; 409 closed/escalated-with-other-key/already active case for selected alert/empty cluster; 422 invalid selection/reason/key/fields; 503 unexpected rollback, retry with same key.
- Read/write: creates one `A6InvestigationCase` through existing Module 06 `create_case`, one escalation association, one COMPLETED audit attempt, updates cluster status in the same transaction.

### `GET /api/agent6/clusters/{cluster_id}/escalation`
- Operation status: `{cluster_id, entity_id, cluster_status, escalation_status: ESCALATED|FAILED|NOT_ESCALATED, escalated, escalation{case_association}, case{case or null}, latest_attempt, last_failure, attempt_count, basis}`. 404 unknown cluster.

### `GET /api/agent6/clusters/{cluster_id}/escalations`
- Escalation history: `{cluster_id, entity_id, escalation{case_association or null}, items[attempt{attempt_id, cluster_id, entity_id, idempotency_key, case_id, selected_alert_ids, selected_alert_count, reason, actor, outcome, failure_reason, details, created_at}], total, basis}` (chronological ascending). 404 unknown cluster.

### `GET /api/agent6/clusters/{cluster_id}/case`
- `{cluster_id, entity_id, case{existing A6 case payload}, association{case_association}}`.
- 404 unknown cluster / not escalated / case missing.

### `GET /api/agent6/cases/{case_id}/clusters`
- Existing case + cluster association(s) scoped by case `entity_id`:
  `{case_id, entity_id, items[{cluster{summary}, cluster_id, entity_id, entity_label, escalation_id, escalated_at, reason, actor, idempotency_key, rule_id, selected_alert_ids[], selected_alert_count, cluster_member_snapshot[], selected_members[], current_members[], source_evidence_refs{}, latest_attempt, attempt_history[], association{}}], total, basis}`.
- 404 unknown case. A normal single-alert case returns `items: [], total: 0`.

---

## 3. Schema / compatibility notes

- New Pydantic request models are strict (`extra="forbid"`) and additive; existing request models are untouched.
- Existing Agent 6 endpoints (`/alerts*`, `/alert-rules*`, `/cases*`, `/overview`, etc.) are unchanged. `cases.create_case` gained an optional keyword-only `commit: bool = True` parameter; existing callers behave identically.
- Existing `A6InvestigationCase` response shape is unchanged (new cluster association is exposed via the additive `/cases/{case_id}/clusters` endpoint and a new Case Detail UI section).
- New ORM models are additive tables; no existing table/column altered; no destructive migration. `Base.metadata.create_all` creates new tables on startup (test fixtures use create_all/drop_all).
- No Agent 5 endpoint/model/schema/contract was changed.
