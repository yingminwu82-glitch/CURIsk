# A6-03 — Test Report

**Date:** 2026-12-26/27 (local CST; UTC 2026-12-26/27)
**Environment:** Windows 11, project `C:\Users\yingm\Desktop\FraudRadar-Agent5`,
Python `C:\Users\yingm\AppData\Local\Python\bin\python.exe`, headless Edge via Playwright.
Verification server ran against disposable `backend/verify_fraud_radar.db`
(`DATABASE_URL=sqlite:///./verify_fraud_radar.db`), deleted after testing. Production
`backend/fraud_radar.db` was not modified: SHA-256 prefix `017df9e695452062`, size 4,104,192 bytes
before and after.

---

## 1. Baseline (before A6-03 changes)

- Agent 6 backend suites (`test_agent6.py`, `test_agent6_dashboard.py`, `test_agent6_similar.py`):
  **36 passed**.
- Full backend suite before A6-03: **224 passed, 2 failed** (pre-existing failures listed §4).
- Production DB hash `017df9e695452062`; no cluster tables in production DB (new tables are
  created only by `Base.metadata.create_all` when the app runs against a DB).

---

## 2. Backend tests

### 2.1 New A6-03 tests — `backend/tests/test_agent6_clusters.py` (16 tests, all passing)

```
cd backend
python -m pytest tests/test_agent6_clusters.py -q
→ 16 passed in 13.52s
```

Coverage:

| Test | What is verified |
| --- | --- |
| `test_cluster_rules_defaults_validation_crud_and_dry_run` | 3 default rules; whitelist strict validation (entity-only group_by, unknown field, invalid window, invalid severity, unknown match_criteria key, unknown request field, bad rule_id → 422); create/update/duplicate (409)/enable-disable/not-found; dry-run is read-only (`_db_counts` unchanged), applies severity + trigger_rule criteria, returns groups |
| `test_time_bucket_boundaries_utc_and_deterministic_identity` | 1h/6h/24h/168h epoch-aligned UTC window boundaries; half-open boundary at 10:59:59/11:00; dedupe key determinism and dependency on entity/rule/values/bucket |
| `test_default_rules_event_clustering_duplicate_reduction_and_explainability` | Default shared-event rule creates deterministic clusters (2 clusters / 3 memberships; singleton OPEN + multi ACTIVE); no-op duplicate-reduction does not delete/modify original alerts; re-evaluation idempotent (`ALREADY_CLUSTERED`); detail/explainability/share values/time window/severity+priority summaries/graph (2 members, 1 `CLUSTER_MEMBERSHIP` edge)/timeline; members/graph/explainability subresources; 404 unknown cluster |
| `test_time_window_boundaries_and_late_alerts` | Alerts at 10:00/10:59:59 in one 1h cluster and 11:00 in another; late alert in existing bucket joins existing active cluster; window start/end correctness |
| `test_cross_enterprise_isolation_and_missing_reference_validation` | Same event string across two entities is not clustered/leaked; ghost/unknown event refs and missing refs skipped (`MISSING_GROUP_VALUE:event_id`); enterprise filter on list |
| `test_multiple_rules_do_not_cross_merge_and_membership_uniqueness` | Two rules create two separate clusters for the same alerts; no cross-rule merge combined cluster; DB memberships one per alert/rule; re-evaluation adds nothing |
| `test_cluster_lifecycle_close_and_post_close_followon` | ACTIVE → CLOSED via close endpoint with reason/actor; second close 409; new alert in same closed cluster bucket creates follow-on cluster with `previous_cluster_id`, old cluster membership unchanged |
| `test_cluster_list_filters_sort_pagination_and_rule_snapshot` | Entity/rule/status/severity/q/date filters; status_counts; all sort options + invalid sort 422; limit/offset/has_more; update rule after clustering keeps old cluster rule snapshot while new cluster uses new snapshot |
| `test_backfill_idempotent_and_disabled_rule` | Backfill creates clusters/memberships (attached=3, clusters=2); second run attached 0/skipped already 3; disabled rule → 422; unknown rule 404; missing entity 422 |
| `test_cluster_escalation_success_reuses_case_lifecycle_and_audit` | Selected subset with unsorted IDs → deterministic membership order + primary anchor earliest selected; case created through existing Module 06 (OPEN, checklist 5, notes include reason, assignment/SLA, alert id primary, actor); cluster ESCALATED; association/snapshot/source refs/COMPLETED audit attempt; existing case lifecycle update/checklist/note/outcome works; cluster remains ESCALATED with live case status; escalated cluster close allowed after case COMPLETED; primary alert INVESTIGATION_IN_PROGRESS, other member alerts untouched; escalation status/history/case/cluster and `/cases/{id}/clusters` endpoints |
| `test_escalation_idempotency_duplicate_and_conflict` | Same idempotency key repeat → 200 `idempotent_replay`, same case, no new rows (cases/escalation/attempts unchanged); different key → 409 with existing case id; no key → 409; one case/association/completed attempt |
| `test_escalation_validation_and_active_case_conflict` | 404 unknown cluster; blank reason / short or bad key / empty alert_ids / non-member / cross-enterprise alert / unknown field → 422; no writes on validation; existing single-alert active case blocks selecting that alert (409 + existing case id, no duplicate); selecting only other member succeeds |
| `test_escalation_partial_failure_rollback_audit_and_retry` | Monkeypatched `create_case` performs real case create (commit=False) then raises after flush → endpoint 409; case count 0, alert statuses unchanged, cluster ACTIVE, no association, one FAILED attempt persisted with failure reason; escalation status FAILED; restore + retry same key → 200 success, history `[FAILED, COMPLETED]`, exactly one case/association/COMPLETED attempt; replay after success no new attempt |
| `test_escalation_concurrent_requests_create_single_case` | Two threads with barrier POST same cluster+key → responses subset {200,409,503}; final counts exactly 1 case/1 escalation/1 completed attempt; retry same key returns 200 with same case and counts still 1; cluster ESCALATED |
| `test_escalation_escalated_cluster_followon_alert_and_close_rules` | ESCALATED cluster close rejected while linked case active (409 with case id); new alert in same bucket creates follow-on cluster, escalated cluster membership unchanged; after case CANCELLED cluster close succeeds; closed cluster cannot escalate (409) |
| `test_empty_cluster_escalation_conflict_and_case_compat` | Directly created empty cluster: escalate 409, members 0, explainability empty, graph empty; existing single-alert case flow unchanged (201 OPEN, traceability/checklist/notes/evidence/status_labels), `/cases/{id}/clusters` empty total 0, alert list/case list still work |

### 2.2 Agent 6 combined suite (after A6-03)

```
python -m pytest tests/test_agent6_clusters.py tests/test_agent6.py tests/test_agent6_similar.py tests/test_agent6_dashboard.py -q
→ 52 passed in 57.44s
```

(16 new A6-03 + 8 original Agent 6 + 16 A6-02 similarity + 12 A6-01 dashboard.)

### 2.3 Full backend regression suite

```
python -m pytest -q
→ 2 failed, 240 passed in 144.44s
```

- A6-03 added 16 passed tests (224 → 240 passed).
- Same 2 pre-existing failures as baseline (no new failures):

**Pre-existing failures (unrelated to A6-03; also present before A6-01/A6-02/A6-03):**
1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`
   (`Ip Reputation` vs expected `IP Reputation` in mock text).

---

## 3. Frontend checks

```
cd frontend
npx tsc --noEmit -p tsconfig.json      → clean (no errors)
npm run build                          → ✓ built in ~18s (tsc -b && vite build; only existing chunk-size notice)
node --test tests/intel.test.mjs       → 8 passed / 0 failed
```

Translation completeness extraction over `ClusterIntelligencePanel.tsx`, `ClusterRulesPanel.tsx`,
`CasesPage.tsx`, `PrioritisationPage.tsx`, `similarityMeta.ts` plus dynamic dictionary keys and
default rule texts:

```
total extracted 427   missing 0   tw missing same? True
```

215 new keys were added to both `zh-CN.ts` and `zh-TW.ts`.

---

## 4. Browser / E2E tests (Playwright, headless Edge)

Scripts and screenshots live in the temporary verification workspace
`C:\Users\yingm\AppData\Local\Temp\agent5_audit\` (not committed to the repo).

### 4.1 A6-03 dedicated E2E — `p19_agent6_clusters_test.py` → **73/73 passed**

Setup: disposable DB reset + demo cleanup; `POST /api/agent6/demo/hypothetical`; default alert
rules ensured; `seed_a6_03_verify.py` inserts 6 controlled alerts for `HYPOTHETICAL-IMPACT-DEMO`
(two event groups `hi-evt-1` ×3, `hi-evt-2` ×2, one unclustered alert). Evaluation/clusters are
created through the UI during the test.

Covered end-to-end:

- **A (3):** existing Module 04 `Alerts & Rules` tab preserved (6 alert rows, 6 alert rules);
  Cluster Intelligence tab opens within Module 04; empty cluster list before evaluation.
- **B (5):** rules table shows 3 defaults; dry-run preview read-only shows 5 matched alerts /
  2 groups; create disabled custom rule with severity filter via form; edit rule; disable/enable
  toggle round-trip.
- **C (6):** Evaluate creates 2 clusters / 5 memberships via real API; list shows rule/group/
  member/status/P1; status summary chips; re-evaluation idempotent (0/0, still 2); backfill from
  UI idempotent (`Attached 0`, `Already clustered 5`).
- **D (7):** search; status filter (OPEN empty / ACTIVE 2); severity filter CRITICAL; date range
  filter; sort by member count; pagination controls with single-page disabled state.
- **E (11):** cluster detail overview values/window UTC; explainability rule/fields/window/per-alert
  reasons/no-LLM/no-causal; 3 member nodes + 2 `CLUSTER_MEMBERSHIP` edges; anchor/member captions;
  click graph node shows details/inclusion fields; `Open alert detail` opens existing
  `AlertDetailDrawer`; close drawer returns to cluster detail; member table 3 rows; timeline
  created + 3 joins; not-escalated state + escalate button.
- **F (15):** dialog opens with all 3 selected + primary anchor clu-a1; reason required validation;
  deselect clu-a3 updates count/anchor; simulated route abort shows error, keeps dialog and same
  idempotency key; retry succeeds via real API; success notice with case id/status/time/selected
  count; detail reloads ESCALATED with association/reason/actor/snapshot (3 rows, selected flags
  clu-a1/a2); timeline escalation event; duplicate same key via API → 200 replay same case;
  different key → 409 with existing case; exactly 1 case; audit history 1 COMPLETED attempt; case
  primary alert INVESTIGATION_IN_PROGRESS, clu-a2/clu-a3 unchanged; `/cases/{id}/clusters` exposes
  selected members + full snapshot + audit.
- **G (6):** `Open case` navigates to Module 06 Cases page with case detail; Source Alert Cluster
  section shows cluster id, rule id, reason, actor, idempotency key, all snapshot rows/Completed
  audit; existing case lifecycle sections present; status update OPEN→IN_PROGRESS works; add note
  works; checklist chk-1 works and persists.
- **H (12):** back to Module 04 cluster list shows ESCALATED + associated case; cluster B detail;
  zh-CN detail labels/explainability/graph/members/timeline; zh-CN dialog labels; language key
  isolation; zh-CN list/status chips/rule names; zh-CN Module 06 case cluster section; zh-TW
  list/detail/dialog translations with no Simplified fallback; switching back to English restores
  English.
- **I (2):** mobile 390px cluster detail/graph no horizontal page overflow; escalation dialog fits
  viewport (width 362px).
- **J (2):** close cluster B via inline confirmation → CLOSED + timeline event + escalate button
  hidden; list shows Closed 1 / Escalated 1.
- **K (2):** switching back to Alerts & Rules preserves existing alert table/rules and existing
  alert drawer (including A6-02 Similar Alerts section).
- **L (2):** no browser console/page errors; no unexpected HTTP ≥ 400 responses.

Screenshots: `a6_03_cluster_escalated.png`, `a6_03_case_cluster_zh_cn.png`,
`a6_03_cluster_detail_mobile.png`, `a6_03_escalation_dialog_mobile.png` (visually inspected).

### 4.2 Regression suites (final build, clean disposable DB per run)

| Script | Result | Notes |
| --- | --- | --- |
| `p15_agent6_test.py` (Agent 6 all-module English) | **115/115 passed** | Initial run on the new local date failed 2 date-sensitive assertions because the temp harness used local `date.today()` while backend uses UTC date; the harness was corrected to UTC date (temp script only) and rerun 115/115. No product code issue. |
| `p16_agent6_i18n_test.py` (Agent 6 three-language) | **78/78 passed** | Clean demo scope. |
| `p17_agent6_ops_test.py` (A6-01 Operations Intelligence) | **109/109 passed** | Ran on the fresh p16 demo state + 5 verification alerts. Temp harness MTTD/hour expectations were made dynamic because wall-clock elapsed time and hour changed between the original A6-01 run and now; A6-01 product code was untouched and backend tests pass. |
| `p18_agent6_similar_test.py` (A6-02 Similar Alert Intelligence) | **64/64 passed** | Confirms additive `roleCaption`/`CLUSTER_MEMBERSHIP` metadata did not change A6-02 behavior. |
| `p14_module04_test.py` (Agent 5 Module 04) | **66/66 passed** | Pre-existing benign 404 resource console line in script output; totals 66/66. |

---

## 5. Database verification

- Production `backend/fraud_radar.db` hash unchanged: `017df9e695452062`, 4,104,192 bytes.
- Disposable `verify_fraud_radar.db` deleted after verification; server stopped.
- New tables are additive only; existing Agent 6/A1-A5 tables untouched. Test fixture
  `test_fraud_radar.db` is the normal pytest database.
- No `.env` read/modified.
- No new failures introduced; all new tests pass.

---

## 6. Summary

| Check | Result |
| --- | --- |
| A6-03 backend tests | **16 passed** |
| Agent 6 combined backend | **52 passed** |
| Full backend pytest | **240 passed, 2 failed (pre-existing baseline)** |
| `npx tsc --noEmit` | **clean** |
| `npm run build` | **success** |
| `node --test tests/intel.test.mjs` | **8/8 passed** |
| A6-03 dictionary completeness | **0 missing (zh-CN / zh-TW), 215 new keys each** |
| A6-03 E2E (`p19`) | **73/73 passed** |
| A6-01 regression (`p17`) | **109/109 passed** |
| A6-02 regression (`p18`) | **64/64 passed** |
| Agent 6 English regression (`p15`) | **115/115 passed** |
| Agent 6 i18n regression (`p16`) | **78/78 passed** |
| Agent 5 Module 04 regression (`p14`) | **66/66 passed** |
| Production DB | **unchanged (`017df9e695452062`, 4,104,192 bytes)** |
