# A6-04 — Cluster-to-Case Escalation Audit

Scope: A6-03 Module 06 escalation workflow (`backend/app/agents/agent6/services/cluster_escalation.py`, `services/cases.py::create_case`, `routes.py` L326-350, frontend `ClusterIntelligencePanel.tsx` dialog / `CasesPage.tsx`).

## 1. Highest-risk check matrix (15 requested points)

| # | Check | Result | Evidence |
| --- | --- | --- | --- |
| 1 | Is human confirmation truly required to create a case? | **Yes** | Only path creating a case from a cluster is `POST /api/agent6/clusters/{id}/escalate` (`routes.py` L326-331) → `escalate_cluster` L207. No cluster evaluation/backfill/dry-run/close code calls `create_case`; `_evaluate` L783-962 only writes cluster tables. Frontend dialog calls API only on `Confirm escalation` click with reason; backend test/E2E p19 verify. |
| 2 | Can one cluster create multiple cases? | **No** | DB `UNIQUE(cluster_id)` on `a6_alert_cluster_escalations` (`models.py` A6AlertClusterEscalation `__table_args__`; temp schema `uq_a6_cluster_escalation_cluster`) + fast path L215-219. Tests `test_escalation_idempotency_duplicate_and_conflict` (same key replay, different key 409, counts case=1), `test_escalation_concurrent_requests_create_single_case` (two threads → exactly one case/escalation), p19 F10-F12. |
| 3 | Can one case associate with multiple clusters? | **No** | DB `UNIQUE(case_id)` `uq_a6_cluster_escalation_case`; `get_case_clusters` L430-... filters by case_id; one association per case (new case created per escalation, no merge-to-existing-case endpoint). |
| 4 | Does same idempotency key replay return original case? | **Yes** | Fast path L215-218 returns `_escalation_result(replay=True)` with existing association/case, no writes; post-IntegrityError path L342-344 same. Tests `test_escalation_idempotency_duplicate_and_conflict` and `test_escalation_partial_failure_rollback_audit_and_retry`; p19 F10 verifies same case id and attempt count unchanged. |
| 5 | Is different key repeat rejected? | **Yes** | Existing escalation with different/missing key → RuntimeError → 409 with existing case id (L219; `_errors()` RuntimeError→409). Tests same + p19 F11. No new case/association/audit row (tested counts unchanged). |
| 6 | Is selected alert already in another Active Case rejected? | **Yes** | Pre-check L247-256 queries `A6InvestigationCase.alert_id IN selected_ids` and `status IN cases_mod.OPEN_CASE_STATUSES`; raises 409 listing cases. Tested `test_escalation_validation_and_active_case_conflict` (single-alert case blocks; selecting other member succeeds); p19 F14 case status. Race caveat: pre-check happens outside transaction; existing single-alert `create_case` re-checks only anchor alert; non-anchor concurrent case creation is theoretically possible under multi-writer DB (SQLite writes serialized; low risk, not observed). |
| 7 | Case created but association write fails → full rollback? | **Yes (structural)** | `cases.create_case(..., commit=False)` L290 only flushes (`cases.py` L135-140); association insert/attempt/cluster update/commit all in same SQLAlchemy transaction L289-336; `except Exception` rollback L350. Tested partial-failure simulation (`test_escalation_partial_failure_rollback_audit_and_retry`: monkeypatch flushes case then raises → cases count 0, alert status unchanged, cluster ACTIVE, no association, FAILED attempt). |
| 8 | Association success but audit insert fails → full rollback? | **Yes** | Audit attempt add/flush is before `db.commit()` L308-332; any exception → rollback L350; no API to commit association separately. Failure is logged in FAILED attempt after rollback (best effort). No separate test specifically patching audit insert, but same transaction boundary proven by partial-failure test; code evidence L308-350. |
| 9 | Cluster status update fails → full rollback? | **Yes** | `cluster.status = "ESCALATED"` L329-331 occurs before single commit L332; rollback L350 reverts status. No status change before transaction; validation pre-checks read-only. |
| 10 | Are failed audit records retained? | **Yes (transactional failures)** | `_record_failed_attempt` L142-164 appends `outcome=FAILED`, `failure_reason`, `case_id=null`, details; test partial-failure shows one FAILED; p19 retry history `[FAILED, COMPLETED]` (backend test). Exceptions during validation/conflict pre-checks are **not** audited (INT-12). |
| 11 | Can the same failed request retry safely? | **Yes** | Failed attempt does not insert escalation association (rollback), so retry passes pre-checks; same key allowed; tested partial-failure retry same key succeeds, history FAILED→COMPLETED, counts one case/escalation; replay after success returns replay. |
| 12 | Can concurrent requests create duplicate cases? | **No (DB constraint; retryable conflicts)** | `UNIQUE(cluster_id)` and `UNIQUE(case_id)` on escalation; `IntegrityError` path L337-348 rolls back loser and returns replay (same key) or 409 (different key) or retryable 503; tested `test_escalation_concurrent_requests_create_single_case` (2 threads barrier; final cases=1, escalations=1, completed_attempts=1; retry same key 200 same case). |
| 13 | Do SQLite write lock and unique constraints adequately protect current flow? | **Mostly yes; documented limitation** | SQLite serializes writers; unique constraints enforce final invariant; loser of race may receive `database is locked`/`IntegrityError` → rollback + FAILED attempt + 503 (retry with same key converges). No duplicate case observed; tests pass. Limitation: no row-level locks, no distributed lock; under heavy concurrent load clients must retry (documented CASE_ESCALATION.md §5). |
| 14 | Any external side effect in DB transaction that cannot be rolled back? | **No external side effects found** | Escalation calls no Agent 5 service, no LLM, no network/webhook/hook, no filesystem, no message queue; only SQLAlchemy DB writes (`create_case` writes `A6InvestigationCase`, `A6AlertEvent`, primary `A6Alert.status`; escalation writes cluster tables). All are in the same DB session/transaction. `cases.create_case` `commit=False` prevents intermediate commit. |
| 15 | Could success response differ from actual DB state? | **No in tested paths** | Response built after `db.commit()` + `db.refresh` L332-336 via `_escalation_result` querying persisted case/cluster/association/attempt; success notice in UI set only after awaited 200 response; p19 F5-F13 verified response case id/status vs API/DB counts. Exception audit failure after rollback doesn't produce success. |

## 2. Normal flow (verified)

1. Cluster `OPEN`/`ACTIVE` with memberships.
2. `POST /clusters/{id}/escalate` with `reason`, optional `alert_ids`, `idempotency_key`, title/assignee/actor.
3. Pre-checks: cluster exists, no existing escalation, status OPEN/ACTIVE, non-empty memberships, selected IDs in cluster/entity, reason nonblank, active case guard (L207-256).
4. `cases.create_case(commit=False)` (L290): existing Module 06 active-case check for primary alert, checklist/default SLA/notes, alert status transition (if eligible) + `A6AlertEvent`, flush.
5. Insert `A6AlertClusterEscalation` (unique cluster_id, case_id) L292-307.
6. Insert `A6AlertClusterEscalationAttempt` `COMPLETED` with escalation id/primary alert/selected count/member count/source evidence refs L308-328.
7. Set cluster `ESCALATED`, `escalated_at=now`, `updated_at=now` L329-331; commit L332.
8. Response includes full case detail, association, selected IDs, member snapshot, source refs, audit attempt, flags.
9. Verified: backend `test_cluster_escalation_success_reuses_case_lifecycle_and_audit`; E2E p19 F1-F15 and G1-G6 (case detail/cluster section/lifecycle update/note/checklist).

## 3. Duplicate / idempotency evidence

- `test_escalation_idempotency_duplicate_and_conflict`: same key replay `200`, `idempotent_replay=True`, same case; counts unchanged (`cases=1, escalations=1, completed_attempts=1`); different key `409` with case id; no key `409`; counts unchanged.
- `test_escalation_partial_failure_rollback_audit_and_retry`: FAILED attempt retained then COMPLETED attempt; replay after success no extra attempt (`attempts=2`).
- p19 F10/F11 via live API: same key 200 replay; different key 409; exactly one case.
- **INT-12 (LOW Design Limitation):** pre-transaction validation rejections (422), active-case conflicts (409), and already-escalated different-key conflicts (409 fast path) do not create audit attempts; only transaction attempts (COMPLETED/FAILED) are recorded. Confirmed by code L214-256 before `try` and p19 attempt count. If audit policy requires every rejected attempt, add append-only `REJECTED`/`CONFLICT` attempt logging with dedupe; otherwise document.
- **INT-02 (MEDIUM Confirmed Bug — information exposure):** `_record_failed_attempt` L157 stores `f"{type(exc).__name__}: {str(exc)[:1800]}"`; for SQLAlchemy `IntegrityError` `str(exc)` includes the SQL statement and bound parameters. `latest_attempt_dict` (clustering.py L705-722) and escalation status/history/case-cluster APIs return `failure_reason`; UI displays it (`ClusterIntelligencePanel` `a6-cluster-last-failure`, `CasesPage` audit trail). Confirmed via isolated `audit_repro3_temp.py`:

```
escalate raised: ClusterEscalationFailure cluster escalation conflicted with a concurrent update and was rolled ...
attempt outcome: FAILED
failure_reason exposed via service/API payload: IntegrityError: (builtins.Exception) db-orig
[SQL: INSERT INTO a6_investigation_cases (secret_column) VALUES (?)]
[parameters: ('secret-value-123',)]
(Background on this error at: https://sqlalche.me/e/21/gkpj)
```

  - Actual: raw SQL text, column names, bound parameter values (potentially sensitive) exposed through API audit payloads and UI.
  - Expected: audit/API exposes only a safe error classification/message; detailed exception logged server-side, not returned.
  - Suggested fix: sanitize `failure_reason` to e.g. `INTEGRITY_ERROR`/`INTERNAL_ERROR` + safe message, log full exception server-side; restrict detailed error to server logs; update tests p19 failure text expectations if needed; regression risk low (UI currently displays raw text; keep safe generic text).
  - Also: broad `except IntegrityError` L337 treats any integrity error as concurrency conflict/503 retryable message; scope it to expected uniqueness constraints or message generic "escalation failed; rolled back" to avoid misleading diagnosis.

## 4. Concurrency / SQLite limitations

- Unique constraints (`cluster_id`, `case_id`) + single transaction are the final protection; concurrency test passed (one case/association/completed attempt; retry converges).
- Under SQLite, simultaneous write transactions serialize at DB level; a losing request may observe lock timeout/IntegrityError, roll back, append best-effort FAILED attempt, return 503 retryable. Same key retry returns existing case (replay) or succeeds if winner had rolled back. This is explicitly documented; no hidden duplicate-case path found.
- In a future multi-writer DB (PostgreSQL), the same unique constraints apply; a conditional/row lock or serializable isolation could reduce 503/409 race responses, but is not required for current SQLite deployment.

## 5. Data consistency & external side effects

- On success: cluster `ESCALATED`, escalation association, COMPLETED attempt, case row, case notes/checklist, primary alert status/event commit together; response built after commit.
- On failure: rollback removes case row, case/alert side effects (same session; `create_case` commit=False), association, COMPLETED attempt, cluster status; FAILED attempt only persists in separate commit (best effort). Partial-failure test confirmed zero cases and unchanged alert/cluster status after failure.
- No Agent 5 calls/writes, no LLM, no hooks/queues/files in escalation path.
- Case anchor/selected semantics: only primary (earliest-joined selected) alert follows existing `create_case` status transition; other selected alerts tracked in snapshot/association; not auto-changed. Case lifecycle events (notes/checklist/outcome) do not update cluster (except manual close rule); see INT-10.
- **INT-15 (MEDIUM Potential Risk — existing platform):** all Agent 6 APIs (including escalation/close/create) have no authentication/authorization; any caller reachable over network could query/mutate by ID. Enterprise isolation is implemented as data scoping in queries, not access control. This is an existing project-wide architecture gap (not introduced by A6-03); must be addressed at platform level before multi-tenant deployment; not changed in audit.

## 6. Risk rating summary (escalation)

- Core workflow correctness/idempotency/transaction: **No Issue Found** in tested API paths (atomic, unique constraints enforced, retries safe).
- **INT-02 MEDIUM Confirmed Bug:** raw exception/SQL/parameters exposed in failure audit/UI.
- **INT-12 LOW Design Limitation:** rejected attempts not audited.
- **INT-15 MEDIUM Potential Risk:** no auth/authorization at API layer (platform-wide).
- **INT-10 LOW Design Limitation:** case/alert/cluster lifecycle not synchronized automatically beyond anchor alert status.
- Evidence files/functions: `routes.py` L326-350; `cluster_escalation.py` L142-164, L207-355, L358-467; `cases.py` L84-140 (create_case/commit); `models.py` A6AlertClusterEscalation/Attempt; tests `test_agent6_clusters.py` escalation tests; E2E `p19_agent6_clusters_test.py` 73/73; temp repro `audit_repro3_temp.py`.
