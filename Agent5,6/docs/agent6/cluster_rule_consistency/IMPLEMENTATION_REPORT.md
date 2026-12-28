# Wave 1A — Cluster Rule Consistency & Dry-run Accuracy: Implementation Report

**Date:** 2026-12-27
**Scope:** Agent 6 Module 04 only — alert clustering, cluster rules, evaluation, cluster intelligence, explainability, dry-run.
**Issues fixed:** INT-01 (HIGH, Cluster Rule Version Consistency), INT-07 (LOW, Cluster Rule Dry-run Accuracy) from `docs/agent6/integration_audit/`.
**Approval:** Wave 1A implementation prompt explicitly approved fixing INT-01 and INT-07. No other audit findings were changed.

## 1. Summary of changes

| Area | File | Change |
| --- | --- | --- |
| Rule fingerprint / version-aware matching | `backend/app/agents/agent6/services/clustering.py` | Added `rule_config_fingerprint`, `rule_fingerprint_from_snapshot`, `_normalized_match_criteria`; rule snapshots now store `rule_fingerprint`; `cluster_rule_dict` returns `rule_fingerprint`; cluster lookup in `_evaluate` only joins OPEN/ACTIVE clusters whose creation-time configuration fingerprint equals the current rule configuration; otherwise a new cluster version is created with `previous_cluster_id` pointing to the latest predecessor (old configuration or frozen cluster); membership reasons store the fingerprint and are built from the cluster snapshot. |
| Explainability | `clustering.py` | `_build_explainability` compares stored snapshot fingerprint with current rule fingerprint; exposes `rule_fingerprint`, `rule_changed_since_creation`, `current_rule_fingerprint/name/updated_at`; each membership exposes `rule_fingerprint` and `rule_version_matches_cluster`; cluster detail `rule` block exposes fingerprint, changed flag and `current_rule`. |
| Dry-run accuracy | `clustering.py::dry_run_rule` | Replaced early-stop counting with a full lightweight matching pass: truthful `total_matched`, `skipped_count`, complete `skipped`, complete `already_clustered_alert_ids/count`, `returned_count`, `truncated`, `total_groups`, full `would_create_clusters`; detailed `groups`/preview IDs limited to `limit`; prefetched rule memberships and open clusters (2 queries instead of per-alert queries); preview is version-aware (old-version open clusters are not treated as join targets). |
| Group-by order normalisation | `clustering.py` | `validate_group_by` returns sorted fields; `dedupe_key_for` sorts fields in its payload, so field order does not change fingerprints, dedupe keys or grouping semantics. |
| Backend tests | `backend/tests/test_agent6_clusters.py` | Added 3 regression tests (INT-01 version consistency, fingerprint normalisation, INT-07 dry-run accuracy). Existing tests unchanged. |
| Frontend types | `frontend/src/agents/agent6/types/agent6.ts` | Additive fields for rule fingerprint, explainability version info, cluster detail `rule`, dry-run totals/truncation. |
| Frontend Cluster Rules UI | `frontend/src/agents/agent6/ClusterRulesPanel.tsx` | Shows rule config version (8-char fingerprint) + UTC updated time per rule; updated-save message explains new cluster versions; dry-run shows total matched, preview truncation chip/note when truncated, total matched groups, counts from full scan. |
| Frontend Cluster Intelligence UI | `frontend/src/agents/agent6/ClusterIntelligencePanel.tsx` | Cluster overview shows config version; explainability shows creation-time version, current-match/updated warning, creation snapshot vs current rule names when changed; per-alert reasons show rule version (and warning if mismatched); `previous_cluster_id` is clickable to open the predecessor cluster. |
| i18n | `frontend/src/agents/agent6/i18n/zh-CN.ts`, `zh-TW.ts` | Added 12 new keys (both languages) and updated the rule-updated message translation. |

## 2. Why this approach

- **Simple, additive, no schema migration:** the rule configuration fingerprint is stored inside the existing `rule_snapshot` JSON and membership `reason` JSON. No new tables, columns, dependencies or migration scripts were added.
- **Behaviour-preserving for unchanged rules:** fingerprint ignores rule id/name/description/priority/enabled; normalises `group_by` order, `severity_filter` order and `match_criteria` key/value order. Existing clusters/snapshots without stored fingerprints are supported by deriving the fingerprint from the snapshot content.
- **No over-engineering:** no generic version-management platform, no new engine, no event bus/cache, no new abstractions; existing lifecycle, dedupe key, escalation and similarity structures are reused untouched.
- **Full-scan but light dry-run:** matching is a cheap in-memory check over entity alerts with reference validation collected once; only `limit` detailed preview groups are constructed; existing totals/skipped are now truthful without re-introducing N+1 queries (per-alert membership/open-cluster queries removed).
- **Explainability stays grounded:** every member's reason is derived from the cluster's creation snapshot, so a display-only rename cannot make member reasons disagree with the cluster snapshot; the fingerprint proves config equivalence.

## 3. Before / after behaviour

### INT-01
- **Before:** rule v1 creates cluster; rule patched to v2 (e.g., severity filter); new matching alert joined the same cluster, leaving `rule_snapshot`/explainability at v1 while the new membership reason carried v2.
- **After:** new alert does not join the v1 cluster; a new cluster version is created with v2 snapshot/fingerprint and `previous_cluster_id = v1 cluster`; v1 cluster members, snapshot and explainability are unchanged (explainability reports current rule differs). Display-only edits (name/description/priority) keep the fingerprint and continue joining the same cluster; the snapshot name remains creation-time and the detail exposes the current rule name.
- **Dry-run preview** follows the same fingerprint rule (new-version alert previews a new cluster, not joining an old-version open cluster).

### INT-07
- **Before:** 5 matching alerts with `limit=2` returned `total_matched=2`, `skipped=[]`, no truncation indicator; loop broke at limit.
- **After:** `total_matched=5`, `returned_count=2`, `truncated=true`, `skipped_count` and `skipped` cover all candidates, `total_groups`/`would_create_clusters` cover all matched alerts, preview `matched_alert_ids`/`groups` limited to `limit`; no writes. Works for `>` / `==` / `<` limit and zero matches; already-clustered alerts reported separately and excluded from matched/skipped.

## 4. Regression impact

- Existing backend Agent 6 focused suite: **55 passed** (19 cluster [16 existing + 3 new], 8 baseline agent6, 16 similar, 12 dashboard).
- Full backend suite: **243 passed, 2 failed** (the two historical baseline failures: `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`; unchanged and not caused by this wave).
- Frontend: `tsc --noEmit` clean; production build successful (chunk-size advisory only, pre-existing); `node --test tests/intel.test.mjs` 8/8.
- Playwright: A6-03 suite p19 **73/73**; new Wave 1A E2E p20 **18/18**; A6-02 regression p18 **64/64**.
- Existing tests were not modified or weakened. No test was deleted or skipped.
- No Agent 6 Module 06/07 code paths were modified; escalation/association structs and lifecycle tests pass unchanged. A6-02 Similarity untouched.

## 5. Known/remaining items (not in this wave)

- Other A6-04 audit findings (INT-02, INT-03 N+1 in evaluate, INT-04, INT-05, INT-06, INT-08–INT-15) remain as recorded in the audit; not changed here.
- Legacy clusters created before this fix that may already contain mixed-version memberships (only possible in pre-fix data) cannot be retroactively corrected; new memberships/joins are consistent, and the UI flags a member whose stored version differs from the cluster snapshot.
- Dry-run `groups`/`matched_alert_ids` remain a preview sample when truncated; complete group totals are provided by `total_groups`/`would_create_clusters`.
- No production database was opened or modified; production DB hash remains `017df9e695452062` (4,104,192 bytes) and still has no cluster tables (they will be created on first start of the updated app).
