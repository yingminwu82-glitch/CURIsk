# Dry-run Accuracy (INT-07)

## 1. Original bug

`dry_run_rule` stopped scanning when `len(matched_ids) >= limit`, then returned `total_matched = len(matched_ids)`, the partial `groups`, and `skipped` collected only up to that point, with no truncation indicator. With 5 matching alerts and `limit=2`, the response reported `total_matched: 2` and `skipped: []`, misleading users about how many alerts actually matched and why others were skipped.

## 2. Fixed behaviour

`dry_run_rule` now separates **full-counting** from **detailed preview construction**:

1. Load entity alerts once (existing ordered query) and validate reference-backed fields once (`_collect_existing_refs` + per-alert cached `alert_field_values`).
2. Prefetch existing state in two queries:
   - all memberships for `(entity_id, rule_id)` → set of already-clustered alert IDs;
   - all OPEN/ACTIVE clusters for `(entity_id, rule_id)` → map `(dedupe_key, snapshot_fingerprint) → cluster_id`.
3. Scan **every** candidate alert with lightweight matching:
   - basic skips → `skipped` (complete list) and `skipped_count`;
   - already clustered → `already_clustered_alert_ids` (sorted) and `already_clustered_count`;
   - not matched → `skipped` with reason (`SEVERITY_FILTER`, `MATCH_CRITERIA_*`, `MISSING_GROUP_VALUE:<field>`, etc.);
   - matched → increment `total_matched`, compute group key/dedupe key (cheap; no objects), add dedupe key to `matched_dedupe_keys`; only while `len(matched_ids) < limit` append preview alert ID and build detailed preview group object.
4. Compute full totals:
   - `returned_count = len(matched_alert_ids)`;
   - `truncated = total_matched > returned_count`;
   - `total_groups = len(matched_dedupe_keys)`;
   - `would_create_clusters = count of matched dedupe keys with no OPEN/ACTIVE cluster under the current rule fingerprint` (version-aware; an old-version open cluster is not a join target);
   - `groups` cover only the preview sample; each preview group's `would_create_cluster`/`existing_open_cluster_id` use the same `(dedupe_key, fingerprint)` map.
5. No writes occur (`read_only: true`); the function never creates clusters or memberships.

## 3. Response fields

| Field | Meaning |
| --- | --- |
| `limit` | Preview limit used (1..200). |
| `total_matched` | **True count** of all candidate alerts that match the rule and are not already clustered for this rule (never reduced by `limit`). |
| `returned_count` | Number of matched alerts included in the preview sample (`len(matched_alert_ids)`). |
| `truncated` | `true` when `total_matched > returned_count`. |
| `matched_alert_ids` | Preview sample of matched alert IDs (≤ `limit`). |
| `groups` | Detailed preview groups built from the preview sample only. |
| `total_groups` | Number of distinct matched group keys across **all** matched alerts. |
| `would_create_clusters` | Number of all matched groups that would create a new cluster under the current rule fingerprint. |
| `already_clustered_alert_ids` / `already_clustered_count` | Full list/count of entity alerts excluded because they already belong to a cluster for this rule. |
| `skipped` / `skipped_count` | Full list/count of candidate alerts skipped (basic rules, not matched) — complete scan, not a preview. |
| `read_only`, `basis` | Read-only flag and explanation text. |

Existing fields (`rule_id`, `rule_name`, `rule_enabled`, `entity_id`, `entity_label`, `dry_run_at`) are unchanged; all new fields are additive.

## 4. Boundary behaviour (covered by tests)

| Scenario | `total_matched` | `returned_count` | `truncated` | Other |
| --- | --- | --- | --- | --- |
| 4 matches, limit 2 | 4 | 2 | true | preview IDs first 2 (alert created_at/id order); `skipped` complete (2); `total_groups` 2; `would_create_clusters` 2; preview `groups` only for returned alerts |
| 4 matches, limit 4 | 4 | 4 | false | all 4 IDs and both groups |
| 4 matches, limit 50 | 4 | 4 | false | no truncation |
| 0 matches | 0 | 0 | false | `groups=[]`, `would_create_clusters=0`, `total_groups=0`, `skipped` complete (all candidates) |
| 4 already clustered after evaluation | 0 | 0 | false | `already_clustered_count=4`, `skipped` only non-matching (2); no writes |
| Rule v2 after v1 clusters exist | matched new-version alerts only | per limit | per limit | `would_create_cluster=true` for new-version group even though a v1 OPEN cluster shares the dedupe key (version-aware preview) |

## 5. Performance notes

- Removed the per-alert `A6AlertClusterMembership` query and per-group `A6AlertCluster` query inside the loop; dry-run now performs a constant number of prefetch queries (alert list, reference validation, membership set, open-cluster map) and in-memory matching, with detailed objects only for ≤ `limit` alerts. This does not attempt to solve the broader INT-03 N+1 in cluster evaluation/backfill.
- Reference validation is still collected once for the entity's alerts, as before.

## 6. UI presentation

- Chips: `Matched {n} alert(s)` (true total), `Preview truncated: showing {returned} of {total} matched alert(s)` (warning chip + test id `a6-crule-dryrun-truncated-{ruleId}` only when truncated), `Would create {n} cluster(s)` (full groups), `Total matched groups: {n}`, `Already clustered: {n}`, `Skipped: {n}`.
- When truncated, a muted footnote states that matched/skipped/group totals cover every candidate alert while alert IDs and groups below are limited to the preview limit.
- Default UI dry-run uses `limit: 50`; the truncation UI is exercised by API boundary tests and component logic; p19/p20 E2E confirm the non-truncated chips and counts remain correct.
