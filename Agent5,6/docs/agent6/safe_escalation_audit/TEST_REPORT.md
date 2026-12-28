# Wave 1B — Test Report

**Date:** 2026-12-27. All tests run against current working tree after implementation. No existing test was deleted or skipped.

## 1. New regression tests (written first, confirmed failing before implementation)

File: `backend/tests/test_agent6_clusters.py`

| Test | Covers |
| --- | --- |
| `test_escalation_failure_audit_never_exposes_raw_database_exception` | Monkeypatched `create_case` raises `IntegrityError` containing `INSERT INTO a6_investigation_cases (secret_column)`, bound parameter `SECRET_TEST_VALUE_123`, `Object` orig message. Asserts: HTTP 503 with no sensitive tokens; transaction rolled back (0 cases, 0 escalations, cluster ACTIVE, alerts NEW); one FAILED attempt whose DB `failure_reason`/`details` contain no SQL/params/secret/exception class (`details == {"failure_code": "DATA_CONFLICT"}`); Status API, History API, Case-Cluster API, cluster-case API and cluster detail response contain no sensitive tokens; same-key retry succeeds; history `FAILED → COMPLETED`; replay after success creates no new case/audit (attempts stay 2). |
| `test_escalation_generic_failure_uses_safe_code_and_logs_only_classification` | Generic non-Integrity exception with secret message → 503 safe response; FAILED attempt `failure_code=ESCALATION_FAILED`, stored failure_reason safe, details only `{failure_code}`; server log (caplog) includes exception class + `ESCALATION_FAILED` but not the raw message/secret; state rollback; same-key retry succeeds and history retained. |
| `test_escalation_lookup_error_failure_is_safely_classified` | `LookupError` inside transaction → 404 re-raised as before, FAILED attempt `RESOURCE_NOT_FOUND`, safe reason, no secret in Status/History APIs; rollback; same-key retry succeeds; history `FAILED → COMPLETED`. |
| `test_escalation_legacy_raw_failure_reason_is_sanitized_on_module6_reads` | Directly inserted legacy FAILED row with raw SQL/parameters/secret in `failure_reason` and `{"error_type": "IntegrityError"}` details → Status and History APIs return `failure_code=ESCALATION_FAILED` and generic safe message only; no raw tokens in responses. |

**Red phase evidence (before implementation):** all 4 new tests plus the updated existing partial-failure test failed:
- `KeyError: 'failure_code'` on Status API (`last_failure` lacked `failure_code`);
- raw SQL/secret present in responses and stored `failure_reason`;
- legacy read returned raw text;
- existing partial-failure test expected old raw message.

**Green phase:** all 5 pass after implementation.

### Existing test updated (expected-behaviour change, not weakened)

`test_escalation_partial_failure_rollback_audit_and_retry` previously asserted `"simulated failure after case flush" in st["last_failure"]["failure_reason"]` — i.e., it asserted the leaked raw exception text. Under INT-02 the raw exception must no longer appear. The assertion was replaced with:
- `failure_code == "ESCALATION_FAILED"`,
- safe reason contains "retry",
- `"simulated failure after case flush" not in failure_reason`.

All other assertions of that test (rollback counts, FAILED attempt, cluster/alert status, retry success, history order, replay attempts) are unchanged and still pass. Reason recorded here and in `IMPLEMENTATION_REPORT.md`.

## 2. Backend results

| Command | Result |
| --- | --- |
| `pytest tests/test_agent6_clusters.py -q` | **23 passed** (19 prior + 4 new) |
| Focused Agent 6 (clusters + agent6 + similar + dashboard) | **59 passed** (55 prior + 4 new) |
| Full backend `pytest -q` | **247 passed, 2 failed** (148.01s) |

Two historical baseline failures unchanged and not caused by this wave:
1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`

## 3. Frontend checks

| Command | Result |
| --- | --- |
| `npx tsc --noEmit -p tsconfig.json` | Clean (exit 0) |
| `npm run build` | Success (17.53s; existing chunk-size advisory only) |
| `node --test tests/intel.test.mjs` | 8 passed / 0 failed |

## 4. Playwright / E2E (Temp scripts against disposable verify DB; production DB never written)

| Suite | Result | Notes |
| --- | --- | --- |
| `p19_agent6_clusters_test.py` (A6-03 regression, 73 checks) | **73/73 passed** | Fresh verify DB copy seeded with `seed_a6_03_verify.py`; full cluster rules/evaluation/explainability/escalation/close/i18n/mobile flow unaffected. |
| `p21_wave1b_safe_audit_e2e.py` (new targeted Wave 1B E2E, 9 checks) | **9/9 passed** | Seed (`seed_wave1b_e2e.py`) creates a cluster with two FAILED attempts (one legacy raw SQL/secret row, one `DATA_CONFLICT` row) followed by successful escalation. UI Case Detail → Source Alert Cluster audit trail shows `ESCALATION_FAILED` + safe message for legacy row, `DATA_CONFLICT` + safe retryable message for conflict row and COMPLETED row; page text and DOM HTML contain no SQL/table/column/parameters/secret; zh-CN switch shows localized messages ("创建调查案件失败…", "升级与当前数据状态冲突…"); no console/page errors or HTTP ≥ 400. |
| Not re-run this wave | — | p18 (A6-02 similarity), p17 (A6-01 operations), p16 (i18n full), p15, p14: Modules unaffected by this Module 06 change; p19 covers cluster-to-case regression and p21 covers Module 06 Case Detail + i18n of new messages. |

## 5. Environment / cleanup

- Verify server started with explicit `DATABASE_URL=sqlite:///./verify_fraud_radar.db`; stopped after runs; `backend/verify_fraud_radar.db` deleted.
- Production DB `backend/fraud_radar.db` hash prefix `017df9e695452062`, size 4,104,192 bytes verified unchanged.
- No dependency installed; Temp scripts/logs under `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`.
