# Wave 1A — Open-Source References (IRIS source re-check)

Date: 2026-12-27. Reviewed real source from the previously extracted DFIR-IRIS tree in Temp (`C:\Users\yingm\AppData\Local\Temp\a6_oss_research\iris-backend-src\source\app`), plus the prior research docs `docs/agent6/open_source_research/*`.

## 1. Files and functions reviewed

| IRIS file | Functions / areas | Relevant observation |
| --- | --- | --- |
| `models/cluster_rules.py` | `ClusterRule` model (`rule_conditions`, `rule_priority`, `rule_is_active`, `rule_updated_at`, JSONB, `rule_customer_scope`) | No rule version/fingerprint/snapshot column and no per-rule configuration version concept. |
| `business/cluster_rules.py` | `_group_by_value` (L242-260), `_dedupe_key` (L262-280), `_apply_create_cluster` (L283-321), `evaluate_rules_for_alert` (L324-360), `rule_dry_run` (L363-390), `backfill_rule` (L399-470) | `_dedupe_key` uses rule id + group_by values + **wall-clock UTC now** bucket (`datetime.utcnow()`), not alert creation time. `_apply_create_cluster` finds an open cluster by `(customer, dedupe_key)` — no rule-config comparison, so rule edits can reuse existing clusters. `rule_dry_run` applies filters and returns `[alert_id]` from `.limit(limit)` only; no total/truncated/skipped stats. `backfill_rule` returns `attached`, `skipped_already_in_cluster`, `errors`, `considered`. |
| `models/alert_clusters.py` | `AlertCluster`, `AlertClusterAssociation`, `cluster_source_rule_id`, `cluster_dedupe_key` | Cluster links to a source rule row, not to a rule snapshot/version. No snapshot JSON. |
| `business/alert_clusters.py` | `close` (L280-292), `alert_clusters_close_resolved` (L295-341), `delete`, `add/remove alerts` (L352-389), `escalate_to_case` (L406-472), `merge_to_case` | Lifecycle/status propagation logic; no rule-version handling. Existing A6-03 design deliberately diverges (documented in `alert_clustering_case_escalation/OPEN_SOURCE_ATTRIBUTION.md`). |
| `blueprints/rest/v2/cluster_rules.py` | Rule CRUD + dry-run + backfill endpoints | Update endpoint edits the rule row; nothing versions existing clusters or compares snapshots. |

## 2. Classification for Wave 1A

| Category | Item |
| --- | --- |
| **REUSE** | None. No IRIS/OpenCTI code, schema, templates or dependencies were copied, imported or adapted verbatim. IRIS is LGPL-3.0; our implementation remains independent (existing attribution/design doc). |
| **ADAPT** | Existing A6-03 architecture (rule CRUD, whitelisted `group_by`, deterministic UTC bucket from alert creation time, snapshot at cluster creation, open/frozen cluster lifecycle, dry-run/backfill endpoints) was kept unchanged; it was already an independent adaptation recorded in A6-03 docs. No new adaptation from upstream was needed for these fixes. |
| **REBUILD** | New independent implementations for this wave: (1) canonical rule-configuration fingerprint (`rule_config_fingerprint`, `rule_fingerprint_from_snapshot`) and version-aware cluster selection/predecessor linking in `_evaluate`; (2) full-scan lightweight dry-run counting with preview limit separation and version-aware `would_create_clusters` in `dry_run_rule`; (3) explainability version comparison fields and UI presentation. These designs are ours; IRIS has no direct counterpart (its dry-run is a simpler `.limit(limit)` ID list and its dedupe has no configuration fingerprint). |
| **SKIP** | IRIS `_dedupe_key` wall-clock bucketing (ours uses alert `created_at`, already a deliberate improvement), IRIS rule-condition DSL/compilation engine (ours uses whitelisted fields, no DSL), IRIS `rule_dry_run` semantics (limit-only ID list, no totals/truncated — ours is intentionally more accurate), IRIS no-snapshot/no-version rule updates, IRIS cluster→alert status propagation and merge-to-case flows (out of scope; existing A6-03 divergences). |

## 3. License / dependency notes

- No license conflict introduced: no source copied; no new libraries or services added (`requirements`/`package.json` untouched).
- OpenCTI CE / durable_rules / openNPL / Riskfolio were not revisited for this wave because the two fixes are local rule-consistency and preview-accuracy logic; prior research classification (CONCEPT / SKIP) remains unchanged.
- Existing `docs/agent6/open_source_research/` and `docs/agent6/alert_clustering_case_escalation/OPEN_SOURCE_ATTRIBUTION.md` remain the attribution record; this wave adds no new external code.
