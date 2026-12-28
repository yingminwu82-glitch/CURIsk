# API & Data Changes — Wave 1B

No endpoints added/removed; no request schema changes; no database DDL/migrations; no new dependencies.

## 1. Additive response field

All Module 06 escalation attempt objects now include:

- `failure_code: "DATA_CONFLICT" | "RESOURCE_NOT_FOUND" | "ESCALATION_FAILED" | null`
  - `null` for `COMPLETED` attempts and for attempts with a non-FAILED outcome.
  - For FAILED attempts, always one of the safe codes (legacy FAILED rows without a stored code are reported as `ESCALATION_FAILED`).

Existing fields remain: `attempt_id`, `cluster_id`, `entity_id`, `idempotency_key`, `case_id`, `selected_alert_ids`, `selected_alert_count`, `reason`, `actor`, `outcome`, `failure_reason`, `details`, `created_at`.

## 2. Changed field semantics (security fix)

| Field | Before | After |
| --- | --- | --- |
| `failure_reason` | Raw `"{ExceptionClass}: {str(exc)[:1800]}"` (could contain SQL, table/column names, bind parameters, business values) | Safe mapped message for the `failure_code`; for FAILED attempts never raw exception text (including legacy rows on Module 06 reads). |
| `details` on FAILED attempts | `{"error_type": "<ExceptionClass>"}` | `{"failure_code": "<CODE>"}` in APIs (and in newly stored rows). Raw exception class/pg/SQL details are not exposed. `COMPLETED` attempts' details unchanged. |

## 3. Endpoints affected (all Module 06)

| Endpoint | Affected objects |
| --- | --- |
| `POST /api/agent6/clusters/{cluster_id}/escalate` | `audit_attempt` (and nested `escalation.latest_attempt`) on success/replay; 503 error detail uses safe message; on error no response body with raw exception. |
| `GET /api/agent6/clusters/{cluster_id}/escalation` | `latest_attempt`, `last_failure`, `escalation.latest_attempt` |
| `GET /api/agent6/clusters/{cluster_id}/escalations` | `items[*]`, `escalation.latest_attempt` |
| `GET /api/agent6/clusters/{cluster_id}/case` | `association.latest_attempt` |
| `GET /api/agent6/cases/{case_id}/clusters` | `items[*].latest_attempt`, `items[*].attempt_history[*]`, `items[*].association.latest_attempt` |

(Hint: HTTP error mapping in `routes.py::_errors` is unchanged — `ClusterEscalationFailure` continues to map to 503.)

## 4. Stored data

No schema change. Existing columns reused:
- `a6_alert_cluster_escalation_attempts.failure_reason`: now stores safe message (max under 200 chars).
- `a6_alert_cluster_escalation_attempts.details` JSON: now `{"failure_code": code}` for new FAILED rows; legacy rows unchanged on disk.

Legacy FAILED rows remain as stored (no migration/rewrite), but Module 06 API views sanitize them on read.

## 5. Compatibility

- Additive field only; existing clients reading `failure_reason`, `outcome`, `details`, etc. continue to work.
- `failure_reason` is non-null for FAILED attempts (safe text) and null for COMPLETED.
- Frontend `A6ClusterEscalationAttempt` type gains optional `failure_code`.
- Error semantics unchanged: 200 success/replay, 409 conflict/active case, 422 validation, 404 missing resource, 503 unexpected storage failure.
