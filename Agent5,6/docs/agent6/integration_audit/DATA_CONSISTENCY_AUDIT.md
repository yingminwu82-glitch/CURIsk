# A6-04 — Cross-Module Data Consistency Audit

Scope: Alert → A6-02 Similar Alert → A6-03 Cluster → A6-03 Cluster Intelligence/Membership → Module 06 Case association.
All findings are based on current source and isolated temp-DB reproductions (`Temp/agent5_audit/audit_repro_temp.py`, `audit_repro2_temp.py`); no production data/code was modified.

## 1. Checks requested vs result

| # | Check | Result | Evidence / notes |
| --- | --- | --- | --- |
| 1 | Can Similar Alert relationships be used correctly by clustering rules? | **Partial / semantic difference** | Both use the same validated same-enterprise reference fields (`similarity.existing_reference_ids` L166; `clustering._collect_existing_refs` L452), so reference validity is consistent. However Similarity matches **any shared reference** (set intersection, `evaluate_pair` L255-389), while clustering groups by **exact full sorted value list per configured field** (`alert_field_values` L441, `group_key_for` L500). See INT-11 and repro below. |
| 2 | Semantic inconsistency between Similarity Signals and Cluster Group-by Fields? | **Confirmed semantic difference** | `EVENT_MATCH` / `EVIDENCE_MATCH` / `FACILITY_MATCH` use intersection; `group_by=["event_id"]` uses full sorted event list. `SAME_TRIGGER_RULE` (MODERATE similarity) is not a default cluster grouping field. Not a data corruption, but two modules can give different grouping impressions for the same pair. INT-11. |
| 3 | Can two modules produce different explanations for the same relationship? | **Yes, by design + one defect** | Similarity explains pair-safe shared references (`matching_signals`/`correlation_reasons`, `similarity.py` L255-389); clustering explains rule+group-values+window (`_build_explainability` L1130). That is a different question (pair vs cluster), documented. Additionally, after a cluster rule edit, cluster-level snapshot and later membership reason can disagree — **INT-01 HIGH**. |
| 4 | Are Similar Alert DIRECT/CONTEXTUAL vs Cluster Membership easy to confuse? | **Potential confusion (Low)** | DIRECT signals = shared structured refs; CONTEXTUAL = same enterprise only (A6-02). Cluster membership is rule+exact-group-values+UTC-window; cluster graph edges are `CLUSTER_MEMBERSHIP`, not DIRECT/CONTEXTUAL. UI labels are distinct, but docs/help could state that cluster membership is stronger/structured differently than Similar Alert CONTEXTUAL. INT-11 / design note. |
| 5 | Same/different enterprise isolation complete? | **Application data scoping: yes for A6-02/A6-03** | Similarity candidate query filters `A6Alert.entity_id == source.entity_id`; `evaluate_pair` fails closed on entity mismatch (L255-269); clustering query filters entity (L786), group validation uses same entity, unique membership; escalation selected alerts must be cluster members and same entity (L230-238), `get_case_clusters` filters escalation/cluster entity == case entity (L430-...); tests `test_cross_enterprise_isolation_and_missing_reference_validation`, `test_escalation_validation_and_active_case_conflict`, p18/p19. **Platform-level gap:** no API authentication/authorization exists at all (existing Agent 6 architecture; see INT-15). **A6-01 MTTD** event lookup lacks entity filter (INT-04). |
| 6 | Missing/invalid/cross-enterprise references fail closed? | **Yes for A6-02/A6-03; gap in A6-01 MTTD** | Similarity `existing_reference_ids` requires existing same-entity records; missing/unresolved ignored; tests missing ghost refs. Clustering uses same helper; `MISSING_GROUP_VALUE:*` skips; tests pass. A6-01 `operations.load_linked_event_times` L182-194 queries event IDs without entity scope — repro below (INT-04). |
| 7 | Duplicate members or orphan membership? | **No duplicate member/orphan via API; DB orphan risk only via direct DB edits** | DB unique constraints `uq_a6_cluster_member_cluster_alert` (cluster_id, alert_id) and `uq_a6_cluster_member_alert_rule` (alert_id, rule_id) verified in temp schema (`audit_db_temp.py`). `_evaluate` pre-checks existing membership (L824-834) and unique constraint guards races; no membership delete/update API. New tables have no DB foreign keys (INT-13) so direct/manual deletion of alerts/clusters could orphan rows. |
| 8 | Alert already in a cluster for a rule: re-evaluation inconsistent? | **No functional duplicate; documented skip** | `_evaluate` queries `(alert_id, rule_id)` membership L824-834; if exists returns `ALREADY_CLUSTERED`; DB unique enforces. Re-evaluation test `test_default_rules_event_clustering_duplicate_reduction_and_explainability` and p19 C5 (0 created/0 added). However rule edits can create INT-01 mixed-criteria issue; rule `group_by` change changes dedupe key but existing memberships still cause `ALREADY_CLUSTERED`, so an alert stays in old-rule cluster and may not join new grouping (design limitation, see §4). |
| 9 | Does cluster explanation become inaccurate after rule changes? | **Yes — Confirmed Bug INT-01 (HIGH)** | Repro below; cluster.rule_snapshot/rule_name captured only at cluster creation (clustering.py L877-891), but joins use current rule object and persist current `rule_name`/`match_criteria`/`severity_filter` into each membership reason (L899-911), while `_build_explainability` L1132-1145 uses `memberships[0].reason` + creation `rule_snapshot`. |
| 10 | Is cluster rule snapshot sufficient to reconstruct matching logic? | **Partially; not after mixed joins** | `_rule_snapshot` L356-368 stores rule_id, name, description, priority, group_by, match_criteria, severity_filter, time_window_hours; membership reason stores group_by, matched_fields, time window, bucket, dedupe key, match_criteria, severity_filter, rule_name. For single-version clusters yes. After a rule edit, later membership rows carry new criteria/name while cluster-level snapshot/explainability remain old; neither one alone reconstructs both versions (INT-01). |

## 2. Key DB constraints and behavior verified

| Constraint/key | Evidence | Result |
| --- | --- | --- |
| `UNIQUE(alert_id, rule_id)` on memberships | `models.py` A6AlertClusterMembership `__table_args__`; temp DB inspection (`audit_db_temp.py`) shows `uq_a6_cluster_member_alert_rule`; tests `test_multiple_rules_do_not_cross_merge_and_membership_uniqueness` | Pass — prevents same alert in multiple clusters of same rule |
| `UNIQUE(cluster_id, alert_id)` on memberships | temp DB inspection shows `uq_a6_cluster_member_cluster_alert` | Pass — prevents duplicate member in a cluster |
| Cluster `dedupe_key` | `dedupe_key_for` L510-520 = SHA-256 of entity+rule+group_by values+UTC bucket start; temp schema index `ix_a6_alert_clusters_dedupe_key` (non-unique) | Deterministic; non-unique allows follow-on cluster after frozen cluster with same key by design |
| `rule_snapshot` | `_rule_snapshot` L356-368; saved at cluster creation L877; exposed L1141 | Complete for creation version; see INT-01 for post-edit joins |
| Membership `reason` / `matched_fields` | `_evaluate` L899-922; `_membership_reason_from_membership` L578-593 | Persisted immutable per member; later joins can carry different rule version (INT-01) |
| UTC time window | `time_bucket` L490-498 (epoch-aligned floor, half-open `[start,end)`); cluster stores start/end L883-884; tests `test_time_bucket_boundaries_utc_and_deterministic_identity`, `test_time_window_boundaries_and_late_alerts` | Pass; no local timezone/DST dependency |
| `previous_cluster_id` | `_evaluate` L860-885 selects latest frozen (ESCALATED/CLOSED) same dedupe key and stores as previous; follow-on new cluster starts OPEN | Pass; tested `test_cluster_lifecycle_close_and_post_close_followon`, p19 J1/J2 |

## 3. Confirmed reproduction: INT-01 (HIGH, Confirmed Bug)

**Command:** `python -I Temp/agent5_audit/audit_repro_temp.py` (isolated temp SQLite DB; no product changes).

Observed output:

```
=== RULE MUTATION REPRO ===
first_eval_created: ['a6cluster-c177433c2d'] second_eval_created: [] second_added: 1
cluster.rule_name: Audit rule v1 | snapshot.name: Audit rule v1 | snapshot.severity_filter: []
members: [('r1', 'MEDIUM', 'Audit rule v1', []), ('r2', 'MEDIUM', 'Audit rule v1', []), ('r3', 'HIGH', 'Audit rule v2', ['HIGH'])]
explainability.matched_rule.severity_filter: [] | explainability.memberships reasons: [('r1', [], 'Audit rule v1'), ('r2', [], 'Audit rule v1'), ('r3', ['HIGH'], 'Audit rule v2')]
```

- Steps: rule v1 `group_by=["event_id"]`, `severity_filter=[]`; evaluate r1/r2 (MEDIUM) → cluster created with snapshot v1; PATCH rule to name v2 + `severity_filter=["HIGH"]`; add r3 (HIGH) same event/window; evaluate → r3 joins the **same** cluster (`second_eval_created: []`, `second_added: 1`).
- Actual: cluster-level `rule_name`/`rule_snapshot`/explainability report v1 and empty filter; r3 membership reason reports v2 and `["HIGH"]`; cluster now contains members whose inclusion criteria are not represented by the cluster's rule snapshot/explainability.
- Expected (per documented "Changes affect future evaluations; existing clusters keep their rule snapshot" — `API_CHANGES.md`/rule UI): either a cluster with snapshot v1 must not accept alerts that only satisfy v2 criteria, or the cluster/membership must carry a versioned rule snapshot so every member's inclusion is fully and consistently explained.
- Root cause: `dedupe_key_for` L510 and existing-cluster lookup L848-857 use only entity/rule_id/group values/bucket; no rule-version/content-hash comparison against `cluster.rule_snapshot`; membership reason L899-911 uses current rule; `_build_explainability` L1132-1145 derives cluster-level criteria from `memberships[0].reason` while snapshot comes from creation.
- Suggested fix (do not implement in audit): include a canonical rule-config hash/version in cluster identity or compare canonicalized current rule config to `cluster.rule_snapshot`; if changed, do not join existing cluster (create follow-on cluster with new snapshot and `previous_cluster_id`, or skip with `RULE_CHANGED`); persist full rule snapshot in each membership reason; adjust explainability to expose per-member rule versions/cluster snapshot accurately. No schema change required if canonical JSON hash stored/compared; optional additive `rule_version` column. Regression risk: changes cluster identity/join semantics; requires tests for rule edit before/after evaluation, same key different rule version, historical clusters, re-evaluation idempotency.
- Affected: Module 04 `clustering.py` L322-354 (update), L356-368 (snapshot), L510-520 (dedupe), L783-945 (evaluate), L1130-1177 (explainability).

## 4. Similarity vs Cluster semantic difference: INT-11 (LOW, Design Limitation / Potential Risk)

Reproduction output from `audit_repro_temp.py`:

```
=== SIMILARITY vs CLUSTER SEMANTICS ===
similar s1->s2: {'signals': ['EVENT_MATCH', 'SAME_TRIGGER_RULE', 'SAME_ENTERPRISE'], 'class': 'STRONG'}
cluster eval created: ['a6cluster-7c8422e53c', 'a6cluster-ae699e82e7'] memberships: 2
clusters: [('a6cluster-ae699e82e7', 'event_id=ev-sem1', 1), ('a6cluster-7c8422e53c', 'event_id=ev-sem1,ev-sem2', 1)]
```

- Alert s1 linked events `["ev-sem1","ev-sem2"]`, s2 linked `["ev-sem1"]`; both events exist same entity; same trigger rule.
- Similarity: s2 is a `STRONG` similar alert via `EVENT_MATCH` (intersection non-empty).
- Cluster rule `group_by=["event_id"]`: s1 group key `event_id=ev-sem1,ev-sem2`, s2 group key `event_id=ev-sem1` → two separate singleton clusters.
- Assessment: **not a functional bug** (both semantics are explicit in docs/implementation); potential user confusion: "similar" does not imply "same cluster", and a cluster can contain alerts that pairwise similarity matches only through a subset or through a rule field not in default rules. Cluster graph edges are membership-only (`CLUSTER_MEMBERSHIP`), not pairwise similarity edges.
- Suggested: keep current behavior; clarify in UI/help/docs (and consider future optional rule `match_mode: ANY_SHARED_REFERENCE` if product needs it). No code change required by audit.

## 5. Other data-consistency observations

- **Rule `group_by`/window changes:** existing membership `ALREADY_CLUSTERED` pre-check is by `(alert_id, rule_id)` regardless of changed rule configuration. After changing group_by/window, old alerts remain in old clusters and will not be re-clustered under the new rule config; new alerts may form new clusters under new key alongside old clusters. This is a consequence of the one-alert-per-rule invariant and documented rule-change semantics; it is a **Design Limitation (Low)** closely related to INT-01 — product should decide whether rule edits are versioned or blocked while open clusters exist.
- **Re-evaluation after alert fields immutability:** alert `linked_event_ids`/etc. are set at alert creation and have no update API; re-evaluation sees same values; no inconsistency observed.
- **Cluster membership integrity:** `get_cluster` reports `alert_missing: true` for missing alert records rather than fabricating; `alerts_present_count` vs `member_count` reflects gaps; membership rows remain (no auto-repair) — design limitation.
- **Case association integrity:** `get_case_clusters` filters case/entity; returns empty for normal case; association unique; no orphan possible through API (no cluster delete/case delete endpoints). Direct DB deletion risk noted INT-13.
- **Cross-enterprise behavior tests:** backend tests `test_cross_enterprise_isolation_and_missing_reference_validation`, `test_escalation_validation_and_active_case_conflict`; E2E p18/p19 passed. No application-level cross-enterprise data leak found in A6-02/A6-03 queries; MTTD issue INT-04 and platform auth INT-15 are separate.
