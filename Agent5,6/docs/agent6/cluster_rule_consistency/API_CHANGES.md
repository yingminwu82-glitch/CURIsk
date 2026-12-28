# API & Data Model Changes — Wave 1A

No breaking changes; all changes are additive fields in existing JSON responses and existing JSON-stored snapshots/reasons. No new endpoints, no request schema changes, no database DDL/migration, no new dependencies.

## 1. Endpoints affected (response additions only)

### `GET /api/agent6/cluster-rules`, `POST /api/agent6/cluster-rules`, `PATCH /api/agent6/cluster-rules/{rule_id}`
Each rule object adds:
- `rule_fingerprint: string` — 64-char SHA-256 of the behaviour-affecting configuration (group_by, time_window_hours, severity_filter, match_criteria; order-normalised; excludes rule_id, name, description, priority, enabled).

### `POST /api/agent6/cluster-rules/{rule_id}/dry-run`
Adds:
- `returned_count: int`
- `truncated: bool`
- `total_groups: int`
- `already_clustered_count: int`
- `skipped_count: int`
Changed semantics (compatible names):
- `total_matched` is now the true full count (previously the count stopped by `limit`).
- `skipped` is now a complete full-scan list (previously partial when limited).
- `matched_alert_ids` / `groups` remain the preview limited by `limit`.
- `would_create_clusters` now counts all matched groups under the current rule configuration fingerprint (previously counted preview groups only).
- `already_clustered_alert_ids` sorted ascending (same set).

### `GET /api/agent6/clusters`, `GET /api/agent6/clusters/{cluster_id}`, `POST /api/agent6/clusters/{cluster_id}/close` (detail payloads)
Cluster summary adds:
- `rule_fingerprint: string | null` (derived from snapshot; null only for malformed/empty snapshots)

Cluster detail `rule` object adds:
- `rule_fingerprint: string | null`
- `rule_changed_since_creation: bool`
- `current_rule: { rule_id, rule_name, rule_fingerprint, updated_at } | null`

### `GET /api/agent6/clusters/{cluster_id}/explainability` (and detail `explainability`)
`matched_rule` adds:
- `rule_fingerprint: string | null`
- `rule_changed_since_creation: bool`
- `current_rule_fingerprint: string | null`
- `current_rule_name: string | null`
- `current_rule_updated_at: string | null`

Each `memberships[]` item adds:
- `rule_fingerprint: string | null` (null for legacy membership reasons without stored fingerprint)
- `rule_version_matches_cluster: bool | null` (null for legacy)

### `POST /api/agent6/entities/{entity_id}/clusters/evaluate` / `POST /api/agent6/cluster-rules/{rule_id}/backfill`
Response shape unchanged. Behaviour change:
- New alerts join an OPEN/ACTIVE cluster only when the cluster's snapshot configuration fingerprint equals the current rule configuration; otherwise a new cluster version (OPEN) is created with `previous_cluster_id` set to the latest predecessor (different-configuration or frozen cluster for the same entity/rule/dedupe key).
- Membership `reason` JSON now includes `rule_fingerprint` and uses the cluster's creation snapshot for rule name/group_by/match_criteria/severity_filter/time_window_hours.
- `rule_config_fingerprint` order normalization: `validate_group_by` returns sorted fields; `dedupe_key_for` sorts group_by fields in its payload. For existing rules with already-sorted `group_by`/single-field group_by, dedupe keys are unchanged.

## 2. Stored JSON additions (no DDL)

| Stored column (existing JSON) | New key | Notes |
| --- | --- | --- |
| `a6_alert_clusters.rule_snapshot` | `rule_fingerprint` | Written only for newly created clusters. Existing snapshots are not rewritten; their fingerprint is derived on read. |
| `a6_alert_cluster_memberships.reason` | `rule_fingerprint` | Written for new memberships only. Existing reasons remain valid and return null version fields. |

Database tables, columns, indexes and unique constraints are unchanged. SQLite schema requires no migration; production DB is untouched (`017df9e695452062`).

## 3. Compatibility notes

- Existing clients ignoring unknown fields continue to work.
- Existing tests pass unchanged (only additive assertions in new tests).
- Existing `dry_run` consumers that relied on early-stopped `total_matched` now receive the true total; this is the intended INT-07 fix. UI labels remain compatible (`Matched {n} alert(s)`, `Would create {n} cluster(s)`, `Already clustered: {n}`, `Skipped: {n}`).
- Frontend types in `frontend/src/agents/agent6/types/agent6.ts` updated with optional/new fields.
- No changes to Module 06 (escalation/case) or Module 07 (operations) APIs or data.
