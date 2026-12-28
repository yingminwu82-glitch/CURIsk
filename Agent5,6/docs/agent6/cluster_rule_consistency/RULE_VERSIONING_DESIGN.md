# Rule Versioning Design — Configuration Fingerprint & Version-aware Cluster Matching

## 1. Problem being solved

A cluster's rule snapshot was captured only when the cluster was created, but `_evaluate` joined any new matching alert to the existing OPEN/ACTIVE cluster found by `(entity_id, rule_id, dedupe_key)` without checking whether the rule configuration had changed. After a rule edit, later members could be admitted under new criteria while the cluster snapshot and explainability still described the creation-time rule (INT-01, HIGH).

## 2. Chosen design: configuration fingerprint

A deterministic SHA-256 fingerprint is computed over the rule configuration that actually affects clustering outcomes:

```python
payload = {
    "group_by": sorted(fields),
    "time_window_hours": int,
    "severity_filter": sorted(values),
    "match_criteria": {key: sorted(values), ...},   # keys sorted; empty values omitted
}
fingerprint = sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")))
```

**Included (behaviour-affecting):**
- `group_by` fields (order-normalised) — determines grouping and dedupe key.
- `time_window_hours` — determines the UTC bucket.
- `severity_filter` (order-normalised) — filters matching alerts.
- `match_criteria` (keys and value lists order-normalised, empty lists omitted) — filters matching alerts.

**Excluded (display/scheduling only, do not change matching or grouping):**
- `rule_id` (already part of cluster/dedupe identity)
- `name`, `description` (display text)
- `priority` (evaluation order only)
- `enabled` (whether the rule runs at all; a disabled rule is never evaluated and does not alter existing clusters)

**Guarantees:**
- Same effective configuration → same fingerprint, regardless of list/key order.
- Any behaviour-changing configuration edit → different fingerprint.
- Display-only edits (rename/description/priority) → same fingerprint; new alerts may still join an existing OPEN/ACTIVE cluster.
- Legacy snapshots without a stored `rule_fingerprint` are supported: `rule_fingerprint_from_snapshot` derives it from snapshot fields (`group_by`, `time_window_hours`, `severity_filter`, `match_criteria`), so an old cluster created with unchanged configuration continues to accept matching alerts.

## 3. Where the fingerprint is stored (no schema change)

| Location | Field | Purpose |
| --- | --- | --- |
| Rule API response (`cluster_rule_dict`) | `rule_fingerprint` | UI shows short version; clients can detect config changes. |
| Cluster `rule_snapshot` JSON | `rule_snapshot["rule_fingerprint"]` | Cluster creation-time configuration identity; old snapshots remain unchanged. |
| Membership `reason` JSON | `reason["rule_fingerprint"]` | Version each member joined under. |
| Explainability (`matched_rule`, each membership) | `rule_fingerprint`, `rule_changed_since_creation`, `rule_version_matches_cluster` | Answer which rule version this cluster uses and whether the current rule still matches. |

No new database tables or columns were added; no database migration is required. (`rule_snapshot` and `reason` are existing JSON columns.)

## 4. Evaluation algorithm (`_evaluate`, per rule)

1. Compute `rule_fp = rule_config_fingerprint(rule)`.
2. For each alert not already clustered for this rule:
   - Apply rule matching as before.
   - Compute `group_key`, UTC bucket and dedupe key (dedupe key still uses entity + rule_id + group values + UTC bucket start, with `group_by` sorted for canonical identity).
   - Find OPEN/ACTIVE clusters with the same entity, rule_id and dedupe key; select the one whose snapshot fingerprint equals `rule_fp`.
   - If found → join it (same configuration version).
   - If not found:
     - Find the latest predecessor among clusters with the same entity/rule/dedupe key whose fingerprint differs from `rule_fp` **or** whose status is ESCALATED/CLOSED (frozen). Use it as `previous_cluster_id` (or `None` when no predecessor exists).
     - Create a new OPEN cluster with the current rule snapshot (including `rule_fingerprint`), `rule_name`, group fields and window.
3. Membership row: `reason` derived from the cluster's creation snapshot (`rule_name`, `group_by`, `match_criteria`, `severity_filter`, `time_window_hours`) plus `rule_fingerprint = rule_fp`, so membership and cluster snapshot never disagree; frozen clusters are never modified; creation snapshots are never rewritten.
4. Existing behaviour preserved: `ALREADY_CLUSTERED` per `(alert_id, rule_id)`, OPEN→ACTIVE when member count ≥ 2, frozen clusters unchanged, idempotent re-evaluation.

### Consequence for multiple open versions
Two clusters for the same logical group can be OPEN/ACTIVE at the same time when a rule changes (old version still OPEN/ACTIVE with its members; new version OPEN/ACTIVE with newer members). Each is independently explainable; later alerts match only the cluster whose fingerprint equals the current rule. Both remain under the same `rule_id` and are listed separately (different cluster IDs, snapshots, `previous_cluster_id` link). Closing/escalating is per cluster as before.

## 5. Explainability answers

| Question | Answer source |
| --- | --- |
| Which rule version does this cluster use? | `cluster.rule_snapshot.rule_fingerprint`; `explainability.matched_rule.rule_fingerprint` |
| Does the current rule configuration still match the cluster's creation snapshot? | `rule_changed_since_creation` (true iff both fingerprints exist and differ); current name/version exposed as `current_rule_fingerprint`, `current_rule_name`, `current_rule_updated_at` |
| Which rule configuration did each member join under? | membership `rule_fingerprint`; `rule_version_matches_cluster` (true/false; null for legacy memberships without stored fingerprint) |
| Does an old cluster still use its original snapshot after a rule update? | Yes — `rule_snapshot` is not rewritten; `rule_changed_since_creation=true` signals the current rule differs; new alerts form a new version cluster |

The fingerprint is shown in UI as its first 8 hex characters (`Config version a1b2c3d4`) with full values available in API payloads; no complex internal hash is surfaced as primary UI content.

## 6. Alternatives considered and rejected

- **Full rule version table / history platform:** overkill for two issues; adds schema, APIs and UI with no immediate product need.
- **Blocking rule edits while OPEN/ACTIVE clusters exist:** restricts normal operations; users need to tune rules and expect future evaluations to follow the new configuration.
- **Rewriting existing cluster snapshots/memberships to the new version:** violates historical integrity and cluster immutability; explicitly forbidden.
- **Fingerprinting name/description/priority/enabled:** would create meaningless new cluster versions for display/scheduling edits.
- **Comparing raw JSON strings:** order-sensitive and prone to false mismatches; canonical normalised payload avoids that.

## 7. Backward compatibility

- Existing clusters created before this change lack stored `rule_fingerprint`; their fingerprint is derived from snapshot content. If the rule configuration is unchanged, new matching alerts continue to join them; if it changed, a new version cluster is created with `previous_cluster_id` pointing at the old cluster.
- Existing memberships lack `rule_fingerprint` in their JSON reason; explainability returns `rule_fingerprint: null`, `rule_version_matches_cluster: null`; the UI shows `rule version —`. No data is rewritten.
