# A6-04 — Test Report (Audit Verification Runs)

All commands below were executed on the current working tree after A6-03 completion and during A6-04; no product source, existing tests, config, or database structure was modified by the audit. Reproduction/benchmark scripts were created only in Temp (`C:\Users\yingm\AppData\Local\Temp\agent5_audit\`).

## 1. Backend tests

### 1.1 Agent 6 focused suite

Command (from `backend/`):
```
python -m pytest tests/test_agent6_clusters.py tests/test_agent6.py tests/test_agent6_similar.py tests/test_agent6_dashboard.py -q
```
Result: **52 passed in 49.29s** (A6-03 clusters 16, A6-02 similar 16, A6-01 dashboard 12, baseline test_agent6 8 — per file counts as written; total 52).

### 1.2 Full backend suite

Command (from `backend/`): `python -m pytest -q`
Result: **2 failed, 240 passed in 118.63s**.

Failures (historical baseline, NOT caused by A6-03/A6-04 — these test files/tests exist from earlier modules and were failing before A6-03; no changes made to them):
1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`

No new failures in Agent 6 tests; the Agent 6 focused suite is green.

### 1.3 Audit reproduction/verification scripts (Temp only)

| Script | Purpose | Result |
| --- | --- | --- |
| `audit_repro_temp.py` | Rule mutation INT-01, similarity vs cluster INT-11, operations metrics invariance INT-09/INT-10 | Reproduced all expected outputs (see DATA_CONSISTENCY_AUDIT/OPERATIONS_METRICS_AUDIT) |
| `audit_repro2_temp.py` | MTTD cross-enterprise event link INT-04; dry-run limit preview INT-07 | MTTD 6.0 OK with foreign entity event; dry-run total_matched=2, skipped=[], no truncated key |
| `audit_repro3_temp.py` | Raw exception exposure in FAILED attempt INT-02 | Exposed SQL/column/bound parameter in failure_reason |
| `audit_perf_temp.py` | Query counts/latency INT-03/INT-08 | 10,188 queries / 3602.6 ms (500×4); re-eval 2,007 / 1044 ms; backfill 2,188 / 926 ms; similar/list/detail/operations latencies recorded |
| `audit_db_temp.py` | Fresh schema inspection; partial init; read-only prod DB table list + post-check hash | 5 tables, no FKs, `PRAGMA foreign_keys=0`, journal delete; prod DB has 9 a6 tables, no cluster tables; hash `017df9e695452062` (size 4,104,192) unchanged |
| `audit_frontend_path.py` | Browser path checks A–E | A similarity present True / cluster elements 0; B member drawer cluster id False / return True; C case URL no case id / reload returns Main Dashboard; D cluster detail URL no id / reload Main Dashboard; E filters reset |

## 2. Frontend checks

| Command | Result |
| --- | --- |
| `npx tsc --noEmit -p tsconfig.json` (frontend) | Clean (no type errors) |
| `npm run build` (frontend) | Success (~16.72 s), existing chunk-size advisory only (not a regression; no source changes in audit) |
| `node --test tests/intel.test.mjs` | **8/8 passed** |

## 3. Playwright / E2E regression suites (re-run against current code, no test edits)

Scripts and logs live in `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`; results read from the final lines of each run log:

| Suite (script) | Scope | Result |
| --- | --- | --- |
| `p19_agent6_clusters_test.py` (`audit_p19_run.txt`) | A6-03 cluster rules/evaluation/backfill/escalation/close UI+API | **73/73 passed** |
| `p18_agent6_similar_test.py` (`audit_p18_run.txt`) | A6-02 Similar Alert drawer/list/graph | **64/64 passed** |
| `p16` i18n suite (`audit_p16_run.txt`) | Agent 6 language switching + key coverage | **78/78 passed** |
| `p17` A6-01 operations suite (`audit_p17_run.txt`) | Operations Intelligence dashboard sections, ranges, metrics UI | **109/109 passed** |
| `p15` English regression (`audit_p15_run.txt`) | Agent 6 broad English scenarios | **115/115 passed** |
| `p14` Agent 5 Module 04 regression (`audit_p14_run.txt`) | Historical Agent 5 regression (isolated baseline) | **66/66 passed** (console shows 1 expected 404 resource message in baseline log; all checks pass) |

No Playwright failures in the audit runs. Suites were not modified; they were executed from Temp.

## 4. Regression attribution / baseline failures statement

- The only backend failures observed are the two full-suite tests listed in §1.2. They are **historical baseline failures** (existed in the full suite before A6-03; they belong to generic API/LLM tests, not Agent 6 clusters/similarity/dashboard). They are not attributed to A6-03 integration, and were not fixed or modified during this audit.
- No test was deleted, skipped, renamed, or edited; no product code was edited to make tests pass.
- Agent 6 tests are fully green (52/52 focused; all Playwright suites green).
- After audit runs: no test server left running; `verify_fraud_radar.db` (temporary) deleted; production DB hash verified unchanged `017df9e695452062`; production DB schema still has no cluster tables (they will be created on first start of the updated app — see DATABASE_DEPLOYMENT_AUDIT).

## 5. Coverage notes / gaps observed during audit

- Existing tests cover cluster rule CRUD, time bucket, evaluation/idempotency, follow-on, close rules, escalation success/idempotency/concurrency/partial-failure rollback, case association, cross-enterprise isolation, similar alerts, and operations metrics.
- Not covered by existing tests (found during audit; new regression tests recommended when fixes are approved): rule edit after cluster creation → mixed membership criteria (INT-01); raw exception text in failure audit (INT-02); MTTD foreign-entity event link (INT-04); dry-run truncated/total semantics (INT-07); alert drawer ↔ cluster cross-navigation (INT-05); deep-link/refresh state (INT-06).
- Backend Agent 6 focused tests + Playwright runs took place on current code only; no new audit tests were added to the repository test folders (per read-only constraint; audit scripts live in Temp).
