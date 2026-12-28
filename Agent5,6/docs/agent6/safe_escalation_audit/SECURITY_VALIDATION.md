# Wave 1B — Security Validation (INT-02)

## 1. Threat addressed

Escalation failure audit could expose database internals and potentially sensitive business values to any user who can read escalation status/history or the case-cluster panel:

- raw SQL statements,
- table and column names,
- bound parameters (could contain business values),
- exception class/implementation details.

## 2. Reproduction before fix (audit evidence)

From `docs/agent6/integration_audit/ESCALATION_AUDIT.md` / `audit_repro3_temp.py`:
`failure_reason` exposed `IntegrityError: ... [SQL: INSERT INTO a6_investigation_cases (secret_column) VALUES (?)] [parameters: ('secret-value-123',)] ...` via escalation status/history/case-cluster payloads and UI.

## 3. Verification after fix

### 3.1 Stored audit row (database)

Test `test_escalation_failure_audit_never_exposes_raw_database_exception` monkeypatches `create_case` to raise `IntegrityError` containing `INSERT INTO a6_investigation_cases (secret_column)`, bound parameter `SECRET_TEST_VALUE_123`, and a secret-bearing orig exception. Verified:
- `attempt.failure_reason` equals the fixed safe `DATA_CONFLICT` message; contains none of: `INSERT INTO`, `secret_column`, `SECRET_TEST_VALUE_123`, `parameters`, `a6_investigation_cases`, `IntegrityError`, `SQL:`.
- `attempt.details == {"failure_code": "DATA_CONFLICT"}` (no exception class, no raw error).
- Transaction rolled back (0 cases, 0 escalations; cluster still ACTIVE; alerts still NEW); exactly one FAILED attempt.

### 3.2 Module 06 API surfaces

Checked response bodies (raw text and JSON dumps) for forbidden tokens:
- `GET /clusters/{id}/escalation` (Status): `last_failure`, `latest_attempt`, nested `escalation.latest_attempt` — safe code + safe reason only; no secrets.
- `GET /clusters/{id}/escalations` (History): `items[*]` and nested escalation — safe.
- `GET /cases/{case_id}/clusters` (Case-Cluster): `attempt_history` `[FAILED, COMPLETED]`, `latest_attempt`, nested association — safe.
- `GET /clusters/{id}/case` (cluster case) — safe.
- `GET /clusters/{id}` (detail, via existing stored safe data) — safe for new failures.
- `POST /clusters/{id}/escalate` failure response (503) — generic safe message only; no exception text.

### 3.3 Legacy data

`test_escalation_legacy_raw_failure_reason_is_sanitized_on_module6_reads` inserts a pre-fix style FAILED row containing raw SQL/secret and asserts Module 06 Status/History APIs return `failure_code=ESCALATION_FAILED` with the generic safe message and no forbidden tokens. Read-side sanitization (`_attempt_view`) also reduces `details` to `{"failure_code": ...}`.

### 3.4 Generic failures & lookup failures

- Generic exception with secret message → `ESCALATION_FAILED`, safe message; API/log checks show no secret/raw message.
- `LookupError` with secret message → `RESOURCE_NOT_FOUND` in audit; Status/History APIs contain no secret. (Existing behaviour of returning the authored business exception to the HTTP layer is preserved; failure audit itself is safe.)

### 3.5 Server-side logging

`test_escalation_generic_failure_uses_safe_code_and_logs_only_classification` asserts the application log contains the failure code (`ESCALATION_FAILED`) and exception class (`SimulatedStorageFailure`) for diagnosis, and does **not** contain the exception message or secret value. Failure logs intentionally omit SQL statements and bound parameters.

### 3.6 Frontend rendering / DOM

`p21_wave1b_safe_audit_e2e.py` (9/9 passed) against real verify DB + built frontend:
- Case Detail → Source Alert Cluster → Escalation audit trail renders `ESCALATION_FAILED` + safe message for the legacy raw row and `DATA_CONFLICT` + safe retryable message for the conflict row; COMPLETED row unaffected.
- Full page text and HTML contain none of: `INSERT INTO`, `secret_column`, `secret_table`, `SECRET_TEST_VALUE_123`, `parameters`, `IntegrityError`, `SQL:`.
- zh-CN switch renders localized safe messages ("创建调查案件失败，升级已回滚。请使用相同的幂等参照安全重试。" / "升级与当前数据状态冲突，已回滚。请刷新数据后使用相同的幂等参照安全重试。"), no raw data.
- No browser console errors, page errors, or unexpected HTTP ≥ 400.

## 4. Residual risk / limits

- **Legacy rows on Module 04 cluster detail:** `GET /clusters/{id}` returns `case_association.latest_attempt` built by Module 04 code (`clustering.case_association_dict` / `latest_attempt_dict`), which was not modified due to Module 06-only scope. Newly written rows store safe `failure_reason`/`details`, so this endpoint is safe for all post-fix data. A pre-fix legacy FAILED row with raw text would still be returned raw by that Module 04 endpoint; Module 06 endpoints sanitize it. Production DB has no cluster tables/attempt rows (hash `017df9e695452062` unchanged, no `a6_alert_cluster_*` tables), so no legacy rows exist in production. Recommended follow-up (separate approval): sanitize in `latest_attempt_dict` or add Module 04 read-side safety.
- **AuthN/AuthZ (INT-15)** remains a platform-level gap outside this wave; fix protects data at rest and in API payloads but does not restrict who can call Module 06 APIs.
- Business validation messages for pre-transaction errors (404/409/422) still come from authored messages (IDs/status only, no SQL); not changed.
- No secrets/credentials handling was introduced; logging intentionally excludes raw exception strings.
