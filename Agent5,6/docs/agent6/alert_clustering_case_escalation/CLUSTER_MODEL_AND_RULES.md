# A6-03 — Cluster Model, Rules & Explainability

**Target:** Agent 6 → Module 04 (Risk Prioritisation & Early Warning)
**Persistence:** additive Agent 6 tables created by the existing `Base.metadata.create_all` startup bootstrap (no existing table/column altered)
**Service:** `backend/app/agents/agent6/services/clustering.py`

---

## 1. Data model (additive)

### 1.1 `a6_alert_cluster_rules` (`A6AlertClusterRule`)

| Column | Type | Purpose |
| --- | --- | --- |
| `id` | integer PK | Surrogate key |
| `rule_id` | string(80) unique, indexed | Stable rule identifier (`^[a-z0-9][a-z0-9_-]{2,79}$`; auto-generated `a6-crule-<hex>` if omitted) |
| `name` | string(160) | Rule name |
| `description` | text | Rule description |
| `enabled` | boolean | Whether normal evaluation/backfill processes the rule |
| `priority` | integer (1–1000) | Evaluation order (lower first, then `rule_id`) |
| `group_by` | JSON list[str] | Whitelisted grouping fields (1–6, at least one non-entity field) |
| `match_criteria` | JSON object | Whitelisted optional filters: `severities`, `priorities`, `impact_levels`, `statuses`, `trigger_rule_ids` |
| `severity_filter` | JSON list[str] | Optional convenience severity filter (subset of `CRITICAL/HIGH/MEDIUM/LOW`) |
| `time_window_hours` | integer (1–720) | Fixed UTC window size; default 24 |
| `created_by` / `created_at` / `updated_at` | | Configuration metadata |

Three default rules are seeded idempotently by `ensure_default_cluster_rules`:
`a6-crule-shared-event` (priority 10, `group_by=["event_id"]`, 168h),
`a6-crule-shared-evidence` (priority 20, `group_by=["evidence_id"]`, 168h),
`a6-crule-shared-facility` (priority 30, `group_by=["facility_id"]`, 168h).

### 1.2 `a6_alert_clusters` (`A6AlertCluster`)

| Column | Purpose |
| --- | --- |
| `cluster_id` | stable ID (`a6cluster-<hex10>`), unique |
| `entity_id` | enterprise scope (every query/creation is scoped to one enterprise) |
| `title` | deterministic title from rule name + group key + entity |
| `status` | `OPEN` / `ACTIVE` / `ESCALATED` / `CLOSED` |
| `rule_id`, `rule_name`, `rule_snapshot` | source rule reference + immutable snapshot at cluster creation |
| `dedupe_key` | SHA-256 of `{entity_id, rule_id, group_by values, UTC bucket start}` |
| `group_key` | human-readable matched values (`event_id=hi-evt-1`) |
| `group_by`, `group_values` | matched fields and their sorted values |
| `time_window_hours`, `time_bucket_start`, `time_bucket_end` | fixed half-open UTC window `[start, end)` |
| `previous_cluster_id` | set when this cluster is a follow-on created after an existing same-key cluster was ESCALATED/CLOSED |
| `first_alert_at`, `latest_alert_at` | earliest/latest member alert `created_at` |
| `escalated_at`, `closed_at`, `closed_by`, `close_reason` | lifecycle metadata |
| `created_by`, `created_at`, `updated_at` | audit fields |

### 1.3 `a6_alert_cluster_memberships` (`A6AlertClusterMembership`)

Append-only membership record for each alert included in a cluster:

- Columns: `membership_id` unique, `cluster_id`, `alert_id`, `entity_id`, `rule_id`, `joined_at`, `alert_created_at`, `reason` (JSON: rule snapshot fields, matched fields, time window, dedupe key, filters, basis), `matched_fields` JSON, `source` (`RULE_EVALUATION`).
- **Unique constraints:** `(cluster_id, alert_id)` and `(alert_id, rule_id)`. The second enforces the IRIS-style invariant that a rule places an alert in at most one cluster, even across a time-window boundary or concurrent/repeated evaluation.
- Memberships are never rewritten or deleted by evaluation; original alerts remain untouched.

### 1.4 `a6_alert_cluster_escalations` and `a6_alert_cluster_escalation_attempts`

See `CASE_ESCALATION.md`. Additive tables; `A6InvestigationCase` is not altered.

---

## 2. Rule schema & validation

Strict Pydantic models (`ConfigDict(extra="forbid")`) plus service-level validation:

- `group_by` whitelist: `event_id`, `evidence_id`, `facility_id`, `impact_id`, `assessment_snapshot_id`, `trigger_rule_id`, `trigger_rule_type`, `severity`, `priority`, `impact_level`, `risk_dimension`. Unknown fields, non-string entries, empty lists, duplicates and more than 6 fields are rejected (422).
- **Enterprise alone is never a grouping criterion:** no rule can be created/updated with `entity_id` as the only grouping concept (in fact `entity_id` is not a configurable group field; all clusters are already enterprise-scoped).
- `time_window_hours`: integer 1–720 (1h, 6h, 24h, 168h presets in UI plus custom numeric input).
- `priority`: integer 1–1000.
- `severity_filter`: optional subset of existing Agent 6 severities.
- `match_criteria`: only keys `severities`, `priorities`, `impact_levels`, `statuses`, `trigger_rule_ids`; values must be lists within existing Agent 6 enums / non-empty strings. No dynamic expressions, SQL, or arbitrary attribute access.
- Unknown request fields are rejected (422). Rule CRUD: list, create (201; duplicate `rule_id` → 409), update/enable/disable (404 missing). Existing clusters keep their `rule_snapshot`; rule changes affect future evaluations/backfills only.

---

## 3. Alert field extraction and reference validation

Values are derived from actual `A6Alert` columns/JSON fields (deduplicated, sorted):

| Group-by field | Source on `A6Alert` | Validation before use |
| --- | --- | --- |
| `event_id` | `linked_event_ids` | `corporate_risk_events.event_id` exists and `entity_id == cluster entity` |
| `evidence_id` | `linked_evidence_ids` | `corporate_evidence.evidence_id` exists and its event belongs to the same entity |
| `facility_id` | `linked_facility_ids` | `a6_credit_facilities.facility_id` exists with same `entity_id` |
| `impact_id` | `impact_id` | `a6_impact_assessments.impact_id` exists with same `entity_id` |
| `assessment_snapshot_id` | `assessment_snapshot_id` | `corporate_assessment_snapshots.snapshot_id` exists with same `entity_id` |
| `trigger_rule_id` | `trigger_rules[*].rule_id` | `a6_alert_rules.rule_id` exists |
| `trigger_rule_type` | `trigger_rules[*].rule_type` | Stored value on alert |
| `severity`, `priority`, `impact_level` | alert columns | Stored value |
| `risk_dimension` | `early_warning_signals[*].dimension` | Stored value |

Validation is batched (one `IN` query per shared reference type) using the same read-only validation helper as A6-02 (`similarity.existing_reference_ids`). References that do not resolve to an existing same-enterprise record are ignored; if a configured `group_by` field ends up empty for an alert, the alert is skipped with `MISSING_GROUP_VALUE:<field>` and never clustered on that field. Missing/unresolved references never fabricate membership.

Alert eligibility: alert must exist, belong to the evaluated entity, have a valid `created_at`, and not be future-dated (`created_at > now` skipped `FUTURE_DATED`). All lifecycle statuses are eligible unless filtered by rule `match_criteria.statuses`.

`event_category` was considered as a candidate grouping field but is not stored on `A6Alert`; it was intentionally **not** added as a grouping field (linked event type is Agent 5 data and no alert-level category column exists). `entity_id` is enforced as an isolation boundary rather than a configurable group-by key.

---

## 4. Deterministic matching, time windows and dedupe key

1. Rules are processed by `priority asc, rule_id asc` (enabled rules only for normal evaluation/backfill; dry-run works for enabled or disabled rules).
2. Alerts are processed in deterministic `created_at asc, id asc` order within the enterprise.
3. For each alert + rule:
   - alert is skipped `ALREADY_CLUSTERED` if a membership row already exists for `(alert_id, rule_id)` (database unique constraint backs this);
   - rule filters (`severity_filter`, `match_criteria`) are applied; non-matching alerts are skipped with a specific reason;
   - all configured `group_by` fields must have at least one validated value;
   - `matched_values[field] = sorted(values)`; `group_key = " | ".join(f"{field}={','.join(values)}")`.
4. **Time window:** `seconds = time_window_hours × 3600`; `bucket = floor(alert.created_at_utc.timestamp() / seconds)`; `start = bucket × seconds` (UTC); `end = start + seconds`. The window is half-open `[start, end)`, aligned to Unix epoch UTC boundaries (1h → UTC hour, 6h → 00/06/12/18 UTC, 24h → UTC midnight, 168h → UTC Thursday-aligned 7-day windows). Because the bucket is derived from the alert's own `created_at`, cluster identity is deterministic and independent of when evaluation runs; late/historical alerts land in their own creation-time bucket. No local timezone/DST is involved.
5. **Dedupe key:** SHA-256 of canonical JSON `{"entity_id", "rule_id", "group_by": [[field, values]...], "time_bucket_start": ISO}`. Same rule + entity + group values + bucket ⇒ same key.
6. **Join vs create:**
   - first look for an `OPEN`/`ACTIVE` cluster with the same entity, rule and dedupe key (oldest first) → join it;
   - if none exists, create a new cluster. If an `ESCALATED`/`CLOSED` cluster already has the same dedupe key (frozen history), the new cluster records `previous_cluster_id` and starts `OPEN`; the frozen cluster is not modified.
7. Membership row + cluster timestamp updates happen in one transaction; `db.commit()` occurs once at the end of evaluation (rollback on error). Status becomes `ACTIVE` automatically when member count reaches ≥2; a 1-member cluster stays `OPEN`. Cluster first/latest alert timestamps track the members' `created_at` values.
8. Duplicate Alert Reduction is presentational/organizational only: alerts are never deleted, never status-changed, never stripped of evidence/references by clustering.

### Exclusions / late and historical events

- Future-dated alerts are skipped.
- Alerts already in a cluster for the same rule are skipped (idempotent re-evaluation).
- Alerts missing a configured group-by value or not satisfying rule filters are skipped with a deterministic reason in the evaluation/dry-run response. Exclusions are returned in evaluation/dry-run summaries (not persisted as a separate exclusion table).
- New alerts matching an ESCALATED/CLOSED cluster's key in the same bucket form a follow-on cluster; they never mutate the frozen cluster or its case scope.

---

## 5. Cluster lifecycle

| Status | Meaning | Transitions |
| --- | --- | --- |
| `OPEN` | Newly created cluster with 1 member; accepts new matching members | → `ACTIVE` on 2nd member; → `ESCALATED` via escalation; → `CLOSED` via close |
| `ACTIVE` | Cluster with ≥2 members; accepts new matching members | → `ESCALATED` via escalation; → `CLOSED` via close |
| `ESCALATED` | Successfully linked to one Investigation Case; frozen for automatic membership additions | → `CLOSED` only after linked case is `COMPLETED` or `CANCELLED` |
| `CLOSED` | Terminal; frozen, no new members, cannot be escalated | none (no reactivation; new matching alerts create a follow-on cluster) |

- `ACTIVE` was evaluated as a distinct state from `OPEN` and used for multi-member clusters; existing Module 06 case statuses are untouched and separate.
- Closing a cluster records `closed_at`, `closed_by` (only real actor value if provided; otherwise null), `close_reason`, and a `CLUSTER_CLOSED` timeline event. Closing never modifies any original alert.
- Closing an `ESCALATED` cluster is rejected (409) while its linked case is not `COMPLETED`/`CANCELLED`.
- No reactivation endpoint is provided in A6-03 (not needed; documented as a deliberate decision).

---

## 6. Explainability (`GET /clusters/{id}/explainability` and detail)

The cluster detail/explainability payload contains:

- matched rule (`rule_id`, `rule_name`, immutable `rule_snapshot`: group_by, match_criteria, severity_filter, time window);
- `group_by` and `matching_values` / `shared_fields` (field → values);
- time window (`hours`, `start`, `end`, `timezone: "UTC"`, half-open boundary policy);
- `dedupe_key` and readable `group_key`;
- one membership entry per alert: `alert_id`, `alert_present`, `alert_created_at`, `joined_at`, `matched_fields`, full `reason` snapshot and a deterministic `why` sentence;
- `causal_inference: false`, `llm_used: false`, basis note.

The UI additionally renders, per member, the rule id, number of matched group-by fields, the matched field values, alert timestamps (UTC), and the join/creation/escalation/close timeline. No LLM is called and no causal claims are generated. If a rule is edited after clustering, existing clusters still explain themselves with their stored `rule_snapshot`.

---

## 7. Relationship graph (reusing A6-02 graph component)

- Backend `_build_cluster_graph` builds nodes from the actual present member alerts of the cluster (source/anchor = earliest-joined present member; others related), and edges from the persisted membership rows: one `CLUSTER_MEMBERSHIP` edge per other member, carrying references to the cluster rule and each matched group field (`CLUSTER_RULE:<rule_id>`, `CLUSTER_GROUP_FIELD:<field>=<values>`). No inferred or decorative edges.
- The frontend reuses the A6-02 `SimilarAlertGraph.tsx` component (extended with an optional additive `roleCaption` prop; default behavior unchanged) and `similarityMeta.ts` (new additive `CLUSTER_MEMBERSHIP` signal metadata). Captions read "Cluster anchor alert" / "Cluster member"; node/edge test ids and keyboard/click interactions are the same graph implementation.
- Empty/single-member cluster graphs: single-member cluster shows the anchor node with 0 edges; a cluster with no present alerts returns an empty graph with an explicit UI empty state.

---

## 8. Known limitations

- Group-by values with multiple IDs are treated as a sorted value set; two alerts sharing only one of several events/evidence/facilities do not match unless their full validated value lists for every configured field are identical. Rules can be configured with a narrower field to group on a single attribute family.
- A cluster is created even for a single matching alert (`OPEN`, 1 member), since it may receive later alerts within the window; this mirrors IRIS-style rule-driven clustering and can produce small clusters.
- Reference-backed group-by values require the referenced record to exist and belong to the same enterprise; stale/ghost references never cluster.
- Candidate scan loads alerts of the evaluated enterprise; result lists are not paginated at the engine level (evaluation summary is bounded by alert/rule volume). Cluster list/detail reads are indexed and paginated.
- Rule match criteria are limited to the whitelisted fields; no arbitrary query DSL/SQL is supported (intentional security choice).
- No cluster reactivation, manual membership removal/merge, automatic case creation or cross-cluster merging is implemented in A6-03.
