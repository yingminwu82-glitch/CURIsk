# A6-04 — Recommended Fix Plan (Proposal Only — Not Executed)

Status: **Proposal for human approval. No code, tests, schema, config, or data have been changed.** The audit was read-only; the items below are recommended next steps to execute only after explicit approval and in separate change tasks.

## 1. Priority overview

| Wave | Issue | Severity | Category | Module | Effort | Suggested owner action |
| --- | --- | --- | --- | --- | --- | --- |
| 1 (before larger production use) | INT-01 | HIGH | Confirmed Bug | 04 Cluster | M | Approve fix task; version/hash rule snapshot in cluster join + membership reason; tests |
| 1 (security hygiene) | INT-02 | MEDIUM | Confirmed Bug | 04/06 | S | Sanitize failure_reason; log detail server-side; narrow IntegrityError classification; tests |
| 1 (A6-01 accuracy) | INT-04 | MEDIUM | Potential Risk | 07/A6-01 | S | Entity-scope event lookup in MTTD; regression test |
| 1 (UX navigation) | INT-05 | MEDIUM | Improvement Opportunity | 04 FE | M | Add read-only clusters-for-alert lookup + drawer chips/links; Playwright |
| 2 (scale) | INT-03 | MEDIUM | Potential Risk | 04 Cluster | M | Prefetch maps/counts to remove N+1; query-count tests |
| 2 (platform security) | INT-15 | MEDIUM | Potential Risk | platform/all | L | Separate platform auth/authz design; out of A6 scope |
| 2 (navigation) | INT-06 | MEDIUM | Design Limitation | FE workspace | M | URL-persist workspace/subtab/cluster/case/filters; refresh restore; regression |
| 2 | INT-07 | LOW | Confirmed Bug | 04 dry-run | S | Scan all matches for true total/skipped or return scanned/truncated; tests |
| 3 (documentation / decision) | INT-09, INT-10, INT-11, INT-12 | LOW | Design Limitation | 04/06/07 | S | Document definitions/limitations; product decisions on metric sync and audit policy |
| 3 (ops readiness) | INT-13 | LOW | Design Limitation | DB/deploy | S–M | Deployment runbook: backup before first start, verify 5 tables, rollback = restore file; document FKs/migration gap |
| 3 (frontend polish) | INT-14 | LOW | Improvement Opportunity | FE | S | UTC/local time consistency; concise status labels; link previous cluster |
| 3 (future) | INT-08 | LOW | Potential Risk | 04 | M | Move list filter/pagination to SQL; candidate prefilter if data grows; perf guard tests |

Effort key: S ≈ small, M ≈ medium, L ≈ large/cross-cutting.

## 2. Detailed fix recommendations

### Wave 1 — Correctness and security hygiene

#### INT-01 (HIGH, Confirmed Bug) — Rule changes allow mixed-criteria cluster membership
- **Files/functions:** `backend/app/agents/agent6/services/clustering.py` — `update_cluster_rule` L322-354, `_rule_snapshot` L356-368, `dedupe_key_for` L510-520, `_evaluate` L783-962 (specifically cluster lookup L848-857, membership reason L899-911), `_build_explainability` L1130-1177; docs `CLUSTER_MODEL_AND_RULES.md`/`API_CHANGES.md`.
- **Recommended approach (choose in design):**
  1. Compute a canonical rule-config fingerprint (rule_id + name/description/priority/group_by/match_criteria/severity_filter/time_window_hours, normalized JSON) and compare with the fingerprint embedded in `cluster.rule_snapshot` (add `rule_version`/hash if missing).
  2. If currents rule fingerprint differs from cluster snapshot: do not join the existing cluster; either create a follow-on cluster under the new snapshot (and set `previous_cluster_id` to prior cluster) or skip with reason `RULE_CHANGED` (product decision — recommend follow-on cluster so new alerts are still grouped).
  3. Persist full rule snapshot (or fingerprint + name + criteria) in each membership reason; make explainability explicitly report the cluster snapshot and any legacy members without matching versions.
  4. Ensure `ALREADY_CLUSTERED` semantics remain (alert already in a cluster for that rule_id).
- **Tests to add first (TDD):** rule edit then new matching alert → old cluster unchanged/explainable, new follow-on cluster correct; re-evaluation idempotent; rule edit with no matching new alerts leaves data untouched; historical clusters readable.
- **Regression risk:** Medium — cluster identity/join semantics change; existing 16 cluster tests + p19 must stay green; dedupe key stability for unedited rules must remain.
- **Do not change:** rule CRUD API contract; existing cluster rows (read-only migration/compat handling).

#### INT-02 (MEDIUM, Confirmed Bug) — Raw SQL/exception detail exposed in failure audit/UI
- **Files/functions:** `backend/app/agents/agent6/services/cluster_escalation.py` `_record_failed_attempt` L142-164 (L157 message), `except IntegrityError` L337-348, `except Exception` L349-355; payload readers `clustering.py` `latest_attempt_dict` L705-722; `routes.py` escalation status/history/case clusters; UI `ClusterIntelligencePanel.tsx` last-failure, `CasesPage.tsx` audit trail.
- **Fix:** map exceptions to safe codes/messages (e.g., `CONCURRENCY_CONFLICT`, `INTEGRATION_FAILURE`, `INTERNAL_ERROR`) for `failure_reason`/API; write full exception/stack to server logger only. Narrow `IntegrityError` handling to expected uniqueness violation (e.g., by inspecting constraint/message) and use generic retryable message otherwise. Keep `details` JSON free of SQL/bind params.
- **Tests:** monkeypatch `create_case` to raise IntegrityError with SQL/bind param → API/service failure_reason contains none of SQL text/parameter; FAILED attempt still recorded; retry still succeeds; concurrency test unchanged.
- **Regression risk:** Low; p19 failure text assertions may need updating only if they assert exact raw text (verify in the fix task).

#### INT-04 (MEDIUM, Potential Risk) — MTTD uses linked event without enterprise scoping
- **Files/functions:** `backend/app/agents/agent6/services/operations.py` `load_linked_event_times` L182-194, `compute_mttd` L197-229, `_mttd_metric` L296-308.
- **Fix:** scope event lookup to the alert's entity: query `(event_id, entity_id, event_time)` for linked IDs and use only events whose `entity_id == alert.entity_id` (or join with entity predicate); update helper signature as needed. Missing/cross-entity events become missing observations (no MTTD change from foreign events).
- **Tests:** existing dashboard tests + new test where alert links foreign-entity event → counted as missing not valid; same-entity event normal; duplicate/earliest event unchanged.
- **Regression risk:** Low; definitions/API unchanged; only malformed/cross-entity data behavior changes.

#### INT-05 (MEDIUM, Improvement Opportunity) — Alert ↔ Cluster cross-navigation
- **Files/functions:** backend `routes.py` (new `GET /api/agent6/alerts/{alert_id}/clusters` recommended), new service read helper in `clustering.py` (entity-scoped join alert entity → memberships → clusters/rules, summary fields); `frontend/src/agents/agent6/services/agent6Api.ts`, `types/agent6.ts`, `components/AlertDetailDrawer.tsx`, `pages/PrioritisationPage.tsx`, `components/ClusterIntelligencePanel.tsx`, i18n dictionaries.
- **Fix:** read-only endpoint returns clusters containing alert (cluster_id, rule name/status, joined_at, entity match enforced); drawer shows chips with link to Cluster Intelligence detail (navigate to subtab + selected cluster once INT-06 URL state or a workspace callback exists); pass `originClusterId` when opened from cluster member list to show context and allow back. If URL state not yet available, at minimum surface cluster ids and switch sub-tab with in-memory selection callback.
- **Tests:** backend membership lookup entity scoping (no cross-enterprise rows); Playwright: alert drawer shows chip; click opens cluster detail; member drawer from cluster shows origin; existing p18/p19 green.
- **Regression risk:** Low; additive read API and UI; no changes to existing endpoints.

### Wave 2 — Scale, platform security, navigation, preview accuracy

#### INT-03 (MEDIUM, Potential Risk) — N+1 in cluster evaluation/backfill/dry-run
- **Files/functions:** `clustering._evaluate` L783-962 (L824-834, L848-857, L860-869, L926-935), `backfill_rule` L1002, `dry_run_rule` L1044-1124, `dry_run_rule` loops L1077/L1099.
- **Fix:** at evaluation start, prefetch for entity + applicable rule ids: memberships map by `(alert_id, rule_id)`, active clusters by dedupe key / `(rule_id, entity_id)`, latest frozen cluster by dedupe key, membership counts per cluster; build membership rows in memory and bulk add; avoid per-alert flush where not needed (batch flush to get cluster ids). For dry-run, batch-query existing membership set and existing refs; count matches in memory.
- **Expected:** query count drops from ~5/alert-rule to O(rules + clusters + memberships) per call; measurable target e.g. < 100 queries for 500×4 (set test threshold).
- **Tests:** query-count regression test via SQLAlchemy before_cursor_execute counter; assert identical outcomes (created/added counts, statuses, dedupe) against existing cluster test suite; large synthetic dataset performance smoke test in Temp or marked slow.
- **Regression risk:** Medium — concurrency/unique constraint handling must remain; keep per-insert IntegrityError fallback.

#### INT-15 (MEDIUM, Potential Risk — existing platform) — No authentication/authorization
- **Scope:** project-wide (all Agent 6 endpoints, including new cluster/escalation routes and Agent 5 APIs).
- **Recommendation:** treat as separate platform-level security design task: authentication (session/token), role/authorization, enterprise-level access control, audit of user identity; enterprise isolation currently logical only. Do not bolt ad-hoc checks onto A6-03 as a one-off. Document as deployment prerequisite before internet/multi-tenant exposure. No change in A6 fix waves unless platform auth is approved.

#### INT-06 (MEDIUM, Design Limitation) — Deep link / refresh / state persistence
- **Files/functions:** `frontend/src/agents/agent6/Agent6Workspace.tsx` L33-55 (`initialEntity`, `writeUrl`), L67-76, L101-123 (`setModule`, `selectEntity`, `openCase`); `frontend/src/App.tsx` workspace/view state; `PrioritisationPage.tsx` sub-tab; `ClusterIntelligencePanel.tsx` selection/filter; `ClusterRulesPanel.tsx`; `CasesPage.tsx` focusCaseId.
- **Fix:** add URL params (e.g., `a6=a6&a6_view=...` or whichever `App.tsx` already supports) and read them on load; persist at least `a6_subtab` (`clusters`/`rules`), `a6_cluster`, `a6_case`, and optionally filters; restore selection on mount; persist agent-6 workspace open state in URL so refresh doesn't fall back to Main Dashboard (coordinate with App shell owner). Use `history.replaceState`/popstate for back-forward.
- **Tests:** Playwright refresh on case detail restores module+cases+case focus; refresh on cluster detail restores subtab+cluster; filters survive sub-tab round-trip (or documented non-persistence); existing p14-p19 green.
- **Regression risk:** Low–Medium (URL handling shared with other agents' navigation; cover all workspace tests).

#### INT-07 (LOW, Confirmed Bug) — Dry-run preview total not truthful
- **Files/functions:** `clustering.dry_run_rule` L1044-1124 (limit break L1106, `total_matched` L1116).
- **Fix (product choice):** (a) scan all matching alerts for true `total_matched`/`skipped` while only building preview groups up to `limit`; or (b) keep early stop but add `total_scanned` and `truncated: true` and label `total_matched` as "matched within first N" (rename would break API contract — prefer additive `truncated`/`total_scanned` without renaming existing field, or scan-all). Recommended: scan all for accurate totals; datasets are bounded by entity alerts; add `truncated` only if response group limit applied.
- **Tests:** 5 matching alerts, limit 2 → `total_matched == 5` (scan-all) and preview groups <= 2; existing dry-run test expectations updated only if behaviour change approved.
- **Regression risk:** Low; additive fields preferred; UI shows accurate preview.

### Wave 3 — Documentation, product decisions, operations, polish

- **INT-09 (LOW, Design Limitation):** document Escalation Rate = alert-level `escalation_level > 0` only; cluster-to-case escalations counted separately by cluster status/association and do not double count. If product wants a cluster escalation KPI, add a *new* additive metric in an approved A6-01 change; do not silently widen existing metric. Tests: existing escalation tests remain; metadata/docs update.
- **INT-10 (LOW, Design Limitation):** document alert resolution vs case outcome/cluster status divergence (FPR proxy uses alert resolution outcome; case outcome does not resolve alerts; cluster remains ESCALATED until case completed/cancelled and human closes). If automatic sync desired, separate approved product design (e.g., optionally resolve non-primary alerts / sync outcomes) with explicit audit and metric tests. No change now.
- **INT-11 (LOW, Design Limitation):** document Similarity (any shared validated reference) vs Cluster membership (exact sorted group-field values + window); explain "similar" ≠ "same cluster" and cluster graph edges = membership. Optional future rule match mode `ANY_SHARED_REFERENCE` — separate feature.
- **INT-12 (LOW, Design Limitation):** decide audit policy for rejected/conflict attempts (422 validation, 409 active case, 409 already escalated different key). If required, append `REJECTED`/`CONFLICT` attempt rows with sanitized reason and actor, or add structured audit log; otherwise explicitly document current scope (transactional COMPLETED/FAILED only). Tests for counts in p19/backend accordingly.
- **INT-13 (LOW, Design Limitation / Deployment):** add deployment runbook note: backup SQLite file before first A6-03 start; after start verify 5 cluster tables + indexes created; rollback = restore backup (additive tables can be dropped without touching existing data); note no FK/no migration framework and write-permission requirement. Consider Alembic/schema version later and optional FKs/cleanup script. No schema changes now.
- **INT-14 (LOW, Improvement Opportunity):** unify time display (`fmtUtc` vs `fmtDateTime` + UTC label) in CasesPage cluster section, use concise cluster status labels, make `previous_cluster_id` a link when present. Frontend-only; snapshot/Playwright update.
- **INT-08 (LOW, Potential Risk):** for `list_clusters` move entity/status/rule filters + sort + pagination into SQL and fetch page rows; for `similar_alerts` keep current with explicit truncation, add candidate cap / indexed prefilter when data grows; add perf guard. No immediate action needed.
- **Auto-close design note (from lifecycle audit):** no automatic close when all member alerts resolved (unlike IRIS); document as deliberate; optional future rule.

## 3. Suggested test additions (to be authored during the fix task, following TDD)

1. `tests/test_agent6_clusters.py`: rule-change mixed-criteria repro → expected consistent cluster/explainability; follow-on or skip behaviour.
2. `tests/test_agent6_clusters.py`: failure_reason sanitization (no SQL/bind params).
3. `tests/test_agent6_dashboard.py`: MTTD ignores foreign-entity linked event.
4. `tests/test_agent6_clusters.py`: dry-run total/truncated semantics.
5. `tests/test_agent6_clusters.py`: GET alerts/{id}/clusters entity scoping + membership; Playwright alert↔cluster navigation.
6. Optional query-count test for `_evaluate` (threshold) and perf smoke in Temp.
7. Frontend Playwright additions for URL refresh restore (if INT-06 approved).

## 4. Explicitly not recommended

- Do not change operations metric formulas or existing API response fields without product approval.
- Do not auto-resolve alerts or auto-close clusters/cases as part of these fixes.
- Do not copy IRIS code; keep independent implementation.
- Do not add database FKs or migrations in the same wave as INT-01/INT-02 without dedicated migration planning.
- Do not implement fixes during the audit; wait for approval as instructed.

## 5. Approval gates

Each wave/item requires explicit human approval before any product/test/schema change. Until then, status remains **audit-only, awaiting approval**.
