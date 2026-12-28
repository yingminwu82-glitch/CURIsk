# Wave 1B — Safe Escalation Audit & Error Handling: Implementation Report

**Date:** 2026-12-27
**Scope:** Agent 6 Module 06 — cluster-to-case escalation attempt audit, escalation status/history, case-cluster association (API + Module 06 UI + tests + docs).
**Issue fixed:** INT-02 (MEDIUM, Confirmed Bug — escalation failure audit information exposure) from `docs/agent6/integration_audit/`.
**Approval:** Wave 1B prompt explicitly approved implementing INT-02. No other audit findings were changed; no Module 04/07 code was modified.

## 1. Original problem and root cause

`_record_failed_attempt` in `backend/app/agents/agent6/services/cluster_escalation.py` stored:

```python
failure_reason=f"{type(exc).__name__}: {str(exc)[:1800]}",
details={"error_type": type(exc).__name__},
```

For SQLAlchemy `IntegrityError`, `str(exc)` contains the SQL statement, table/column names, bind parameters and driver details (proof: `audit_repro3_temp.py` output included `[SQL: INSERT INTO a6_investigation_cases (secret_column) VALUES (?)] [parameters: ('secret-value-123',)]`). That `failure_reason` was returned by Escalation Status (`GET /clusters/{id}/escalation`), Escalation History (`GET /clusters/{id}/escalations`), Case-Cluster (`GET /cases/{case_id}/clusters`), cluster-case (`GET /clusters/{id}/case`) and shown in UI (Cluster detail last-failure notice, Cases page Source Alert Cluster audit trail).

## 2. Fix implemented

### Backend — `backend/app/agents/agent6/services/cluster_escalation.py` (Module 06 only)

1. **Safe failure messages and codes** (`SAFE_FAILURE_MESSAGES`, `FAILURE_CODE_*`):
   - `DATA_CONFLICT`, `RESOURCE_NOT_FOUND`, `ESCALATION_FAILED` with short user-understandable English messages.
2. **Coarse classification** (`_failure_code_for_exception`):
   - `IntegrityError` → `DATA_CONFLICT` (unknown integrity errors are not guessed from SQL text);
   - `LookupError` → `RESOURCE_NOT_FOUND`;
   - anything else → `ESCALATION_FAILED`.
3. **`_record_failed_attempt(..., failure_code)`**:
   - persists `failure_reason = SAFE_FAILURE_MESSAGES[failure_code]` (never `str(exc)`);
   - persists `details = {"failure_code": failure_code}` only (no raw exception, no exception message, no SQL, no params, no exception class in user-queryable audit data);
   - logs server-side diagnostics via existing Python `logging`: `cluster_id`, `idempotency_key`, `failure_code`, exception class name and (for SQLAlchemy errors) `exc.orig` class name — never the raw exception message/SQL/parameters;
   - still appends the FAILED attempt in a fresh transaction after rollback, best-effort as before.
4. **Exception handlers in `escalate_cluster`**:
   - `IntegrityError` with no competing escalation after rollback → records FAILED with `DATA_CONFLICT`, raises safe 503 `ClusterEscalationFailure` message ("conflicted with the current data state ... refresh and retry safely with the same idempotency key");
   - competing escalation exists → unchanged replay (same key 200) or 409 conflict (different key), no FAILED attempt;
   - other exceptions → records FAILED with classified code, preserves existing re-raise for `LookupError`/`ValueError`/`RuntimeError`, otherwise safe 503.
5. **Read-side safety for Module 06 APIs** (`_stored_failure_code`, `_attempt_view`):
   - every Module 06 attempt view returns additive `failure_code` (null for COMPLETED) and, for FAILED rows, always derives `failure_reason` from the safe message map and reduces `details` to `{"failure_code": ...}`;
   - legacy FAILED rows written before this fix (raw text stored, no `failure_code`) are returned as generic `ESCALATION_FAILED` safe message — raw stored text is never returned by Module 06 APIs;
   - applied in `_escalation_result`, `get_cluster_escalation` (top-level `latest_attempt`, `last_failure`, nested `escalation.latest_attempt`), `get_cluster_escalation_history` (`items`, `escalation.latest_attempt`), `get_cluster_case` (`association.latest_attempt`), `get_case_clusters` (`latest_attempt`, `attempt_history`, `association.latest_attempt`).

### Frontend — Module 06 UI

- `frontend/src/agents/agent6/CasesPage.tsx` (Case Detail → Source Alert Cluster → Escalation audit trail):
  - FAILED attempts show a small failure code (`DATA_CONFLICT` / `RESOURCE_NOT_FOUND` / `ESCALATION_FAILED`) and a localized safe message mapped from `failure_code` (fallback: safe server message / generic "Escalation failed.");
  - never displays raw SQL, table/column names, parameters, tracebacks or secrets;
  - test ids added: `a6-case-cluster-audit-code-{attemptId}`, `a6-case-cluster-audit-reason-{attemptId}`.
- `frontend/src/agents/agent6/types/agent6.ts`: additive `failure_code?: string | null` on `A6ClusterEscalationAttempt`.
- `frontend/src/agents/agent6/i18n/zh-CN.ts`, `zh-TW.ts`: 4 new localized message keys.
- `ClusterIntelligencePanel.tsx` (Module 04 cluster intelligence component) was **not modified** per scope; it displays the backend `case_association.latest_attempt.failure_reason`, which is now a safe stored message (and Module 06 read paths additionally sanitize).

## 3. Preserved behaviour

- One cluster → at most one case; unique constraints unchanged.
- Same idempotency key replay returns existing escalation (200, `idempotent_replay: true`), no writes.
- Different/no key after success → 409 with existing case id.
- Active-case pre-check and cross-enterprise/selection validation unchanged.
- Transaction rollback on failure unchanged; FAILED attempt retained; retry with same key succeeds; FAILED → COMPLETED history preserved; replay after success adds no audit row.
- Successful escalation response and normal case/cluster lifecycle unchanged.
- Case/cluster association fields unchanged.
- No database table/column/index changes (reuses existing `failure_reason` and `details` JSON columns).
- No new dependencies; existing Python logging only.

## 4. What could leak before, and what is stored now

| Field | Before | After |
| --- | --- | --- |
| `failure_reason` (DB + APIs + UI) | `"IntegrityError: (builtins.Exception) ... [SQL: INSERT INTO ... VALUES (?)] [parameters: ('secret',)]"` | Fixed safe message per code, e.g. "The escalation conflicted with the current data state and was rolled back. Refresh the data and retry safely with the same idempotency reference." |
| `details` (DB + APIs) | `{"error_type": "IntegrityError"}` (plus any legacy keys) | Stored `{"failure_code": "..."}`; FAILED views expose only `{"failure_code": "..."}` |
| `failure_code` (APIs) | not present | additive: `DATA_CONFLICT` / `RESOURCE_NOT_FOUND` / `ESCALATION_FAILED` / null for COMPLETED |
| Server logs | no failure classification log | `cluster_id`, `idempotency_key`, `failure_code`, exception class, `orig` class — no message/SQL/params |
| API error detail (503) | generic conflict message | generic safe conflict/failure message; no exception text |

## 5. Known limitation

- **Legacy rows on Module 04 cluster detail**: `GET /clusters/{id}` builds `case_association.latest_attempt` via `clustering.case_association_dict`/`latest_attempt_dict` (Module 04, out of scope). For any FAILED attempt created *after* this fix the stored `failure_reason`/`details` are already safe, so that endpoint is safe too. A pre-existing legacy FAILED row (created before this fix) with raw text in an existing database would still be returned raw by the Module 04 cluster detail endpoint; Module 06 endpoints sanitize it on read. The production database contains no cluster tables/attempt rows (per A6-04 audit and re-verified hash), so no legacy rows exist in production.
