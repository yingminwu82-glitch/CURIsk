# Wave 1A — Test Report

**Date:** 2026-12-27. All tests were run against the current working tree after implementation. No existing test was edited, deleted or skipped.

## 1. New regression tests (written first, confirmed failing before implementation)

File: `backend/tests/test_agent6_clusters.py` (appended; existing 16 cluster tests untouched)

| Test | Covers |
| --- | --- |
| `test_rule_change_creates_new_version_cluster_and_keeps_old_snapshot` | INT-01: v1 cluster with 2 members; rename+severity filter rule to v2; new HIGH alert creates a new OPEN cluster with v2 snapshot/fingerprint and `previous_cluster_id` = v1 cluster; LOW alert skipped `SEVERITY_FILTER`; old cluster members/snapshot/explainability byte-identical and explainability reports `rule_changed_since_creation=true` + current rule v2; new cluster explainability matches current; re-evaluation idempotent; other enterprise unaffected; dry-run preview is version-aware (new alert joins open v2 cluster, not v1). |
| `test_rule_fingerprint_ignores_non_matching_fields_and_config_order` | Unit + API: group_by/severity_filter/match_criteria order insensitivity; display/scheduling fields (name, description, priority, enabled) excluded; behaviour fields (time_window_hours, group_by, severity_filter, match_criteria) change fingerprint; API rename/description/priority keeps fingerprint and new matching alert still joins the existing cluster; membership reason uses creation snapshot name and v1 fingerprint; current rule name exposed. |
| `test_dry_run_reports_true_total_returned_truncated_and_full_skipped` | INT-07: 4 matches limit 2 → `total_matched=4`, `returned_count=2`, `truncated=true`, full `skipped` (2) with reasons, `skipped_count=2`, `total_groups=2`, `would_create_clusters=2`, preview groups limited to returned alerts, no writes; matches==limit and matches<limit not truncated; zero-match rule → zeros + complete skipped (6); after evaluation already-clustered reported separately (4) and excluded from matched/skipped; no writes. |

**Red phase evidence (before implementation):** all 3 failed:
- version test: `KeyError/Assertion` on missing `rule_fingerprint` fields / old cluster join (assertion `second cluster created` failed).
- fingerprint test: `AttributeError: module ... has no attribute 'rule_config_fingerprint'`.
- dry-run test: `assert body["total_matched"] == 4` → `assert 2 == 4`.

**Green phase:** 3 passed after implementation.

## 2. Backend results

| Command | Result |
| --- | --- |
| `pytest tests/test_agent6_clusters.py -q` | **19 passed** (16 existing + 3 new) |
| `pytest tests/test_agent6_clusters.py tests/test_agent6.py tests/test_agent6_similar.py tests/test_agent6_dashboard.py -q` | **55 passed** (was 52 historical baseline; +3 new) |
| `pytest -q` (full backend) | **243 passed, 2 failed** (96.76s) |

Historical baseline failures (unchanged, not caused by this wave):
1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`

No existing assertion was modified; existing tests in the cluster file (rule CRUD/dry-run, time windows, lifecycle/follow-on, list/snapshot, backfill, escalation, concurrency, empty cluster) all pass unchanged.

## 3. Frontend checks

| Command | Result |
| --- | --- |
| `npx tsc --noEmit -p tsconfig.json` | Clean (exit 0) |
| `npm run build` | Success (11.12s; existing chunk-size advisory only) |
| `node --test tests/intel.test.mjs` | 8/8 passed |

## 4. Playwright / E2E (Temp scripts against disposable `backend/verify_fraud_radar.db` copy; production DB untouched)

| Suite | Result | Notes |
| --- | --- | --- |
| `p19_agent6_clusters_test.py` (A6-03 existing regression, 73 checks) | **73/73 passed** | Ran on fresh verify DB copy seeded with `seed_a6_03_verify.py`; confirms existing rules/list/detail/explainability/graph/escalation/close/i18n/mobile flows unaffected. |
| `p20_wave1a_rule_version_e2e.py` (new targeted Wave 1A E2E, 18 checks) | **18/18 passed** | Full required flow: create rule v1 via UI (version visible), dry-run v1 (matched 2 / skipped 2 / 1 group), evaluate v1, open old cluster (version KPI + explainability + per-member version), edit rule to v2 via UI (fingerprint changes + message), dry-run v2 version-aware (matched 1 / already clustered 2 / skipped 1 / would create 1), re-evaluate, follow-on cluster created, API checks old snapshot unchanged + old explainability reports change, new cluster snapshot v2/fp2/previous=v1, open new cluster (matches current/no warning/per-member v2), clickable previous-cluster link navigates to old cluster (members unchanged + warning + snapshot/current detail), old explainability unchanged, zh-CN localization of new labels, API dry-run totals/truncation, no console/page/HTTP errors. |
| `p18_agent6_similar_test.py` (A6-02 regression, 64 checks) | **64/64 passed** | Ran after resetting verify DB to A6-02 seed (`seed_a6_02_verify.py`); similarity module untouched by this wave. |
| Existing seed/helper flow | verified | `seed_a6_03_verify.py`, `seed_a6_02_verify.py`, new `seed_wave1a_e2e.py`, `reset_demo_a6_verify.py` used only in Temp against the disposable verify DB. |

### Not re-run in this wave (with reasons)
- `p17` A6-01 Operations (109 checks): Module 07 / operations code untouched by this wave; backend dashboard tests (12) passed. Verify DB fixture was reset for Wave 1A/A6-02 flows.
- `p16` Agent 6 i18n full suite (78 checks): requires original multi-module demo fixture state (Agent 5 demo re-seeded) not rebuilt in this wave; i18n dictionaries were extended additively and new zh-CN labels were verified in p20 A16 (zh-TW entries added symmetrically).
- `p15` English broad regression (115 checks) and `p14` Agent 5 Module 04 regression (66 checks): unchanged modules/flows; not impacted by Module 04 clustering changes. p19 K1/K2 verified existing alerts table/drawer still work.

## 5. Environment / cleanup

- Verify server (uvicorn on 127.0.0.1:8000 with `DATABASE_URL=sqlite:///./verify_fraud_radar.db`) stopped after runs; `backend/verify_fraud_radar.db` deleted.
- Production DB `backend/fraud_radar.db`: never opened for write; SHA-256 prefix `017df9e695452062`, size 4,104,192 bytes verified unchanged after tests.
- No dependency installed; `tmp`/verify scripts remain only under `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`.
