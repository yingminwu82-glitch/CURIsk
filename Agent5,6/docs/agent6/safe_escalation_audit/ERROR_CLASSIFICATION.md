# Escalation Failure Error Classification

## 1. Codes and user-visible messages

| Code | When used (actual current logic) | User-visible message stored/returned | Retry guidance |
| --- | --- | --- | --- |
| `DATA_CONFLICT` | `IntegrityError` during the escalation transaction **and** no competing escalation row exists for the cluster after rollback (i.e., not a replay/409 race). Includes unknown integrity errors — we do not guess a specific constraint from SQL text. | "The escalation conflicted with the current data state and was rolled back. Refresh the data and retry safely with the same idempotency reference." | Retryable with same idempotency key after refresh. |
| `RESOURCE_NOT_FOUND` | `LookupError` raised inside the escalation transaction (e.g., a related record disappeared). | "A related record no longer exists or is unavailable. Refresh the data and retry." | Refresh first. |
| `ESCALATION_FAILED` | Any other unexpected exception inside the escalation transaction (including `RuntimeError`/`ValueError` re-raised as business responses, and generic execution failures). Also used for legacy FAILED rows that have no stored `failure_code`. | "Creating the investigation case failed and the escalation was rolled back. Retry safely with the same idempotency reference." | Retry safely with same key. |

`COMPLETED` attempts return `failure_code: null` and `failure_reason: null`.

## 2. Decision flow in `escalate_cluster`

1. Pre-transaction validation (cluster exists, already escalated same/different key, status OPEN/ACTIVE, membership/selection/entity checks, reason validation, active-case guard) — unchanged; these are not recorded as failed attempts (existing INT-12 design). They return 404/409/422 with authored business messages (IDs/status only, no SQL).
2. Inside the transaction:
   - `IntegrityError` → rollback → re-read cluster/escalation:
     - competing escalation exists: same key → 200 replay; different key → 409 (no FAILED attempt, unchanged);
     - otherwise → append FAILED attempt with `DATA_CONFLICT`; raise safe `ClusterEscalationFailure` (HTTP 503).
   - Any other exception → rollback → classify via `_failure_code_for_exception` (LookupError → `RESOURCE_NOT_FOUND`; else `ESCALATION_FAILED`) → append FAILED attempt → re-raise `LookupError`/`ValueError`/`RuntimeError` unchanged, otherwise raise safe `ClusterEscalationFailure` (HTTP 503).

## 3. Why this classification is intentionally coarse

- The audit requirement explicitly warned against fragile detection based on SQL text. The handler already has a reliable post-rollback check for the only business race that matters (another escalation completed for the same cluster → replay/409). For any remaining `IntegrityError`, the safe answer is `DATA_CONFLICT` (a generic data conflict), not a guessed constraint name.
- No distinct `CONCURRENT_UPDATE` code is emitted: the known concurrency case (duplicate cluster escalation) resolves to replay or 409 *before* a FAILED row is written, so labelling residual integrity errors as a specific concurrency cause would be a guess. The `DATA_CONFLICT` message still tells the user the operation was rolled back and is safe to retry with the same idempotency reference.
- Exception class names are used only in server-side log lines (for diagnosis); they are not stored in the audit `details` and not returned by API.

## 4. Server-side diagnostics

Logged via existing Python `logging.getLogger("app.agents.agent6.services.cluster_escalation")` at ERROR level inside `_record_failed_attempt`:

```
cluster escalation failed: cluster_id=... idempotency_key=... failure_code=... exc_type=... orig_type=...
```

- Includes: cluster id, idempotency reference, failure code, exception class name, and (for SQLAlchemy exceptions) `exc.orig` class name.
- Excludes: exception message/`str(exc)`, SQL statement text, bound parameters, traceback body, business values. This satisfies "server-side diagnosability without leaking SQL parameters into logs".
- The best-effort failure handling of `_record_failed_attempt` still logs `logger.exception` only when the audit insert itself fails (existing code; operational error for the audit table, not the original business exception).
