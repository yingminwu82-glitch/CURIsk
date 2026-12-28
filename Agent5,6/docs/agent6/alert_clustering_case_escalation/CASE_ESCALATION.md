# A6-03 — Cluster-to-Case Escalation

**Target:** Agent 6 → Module 06 (Investigation Cases), initiated from Module 04 Cluster Detail
**Service:** `backend/app/agents/agent6/services/cluster_escalation.py`
**Reused lifecycle:** `backend/app/agents/agent6/services/cases.py::create_case` (only an optional keyword-only `commit: bool = True` parameter was added; existing callers/behavior are unchanged)

Cluster escalation converts an alert cluster into a normal Investigation Case through the
**existing Module 06 case creation/lifecycle**. It never creates a second case system, never
creates a case without explicit human confirmation, and never modifies original alerts except the
existing Module 06 behavior for the case's anchor alert.

---

## 1. Business semantics decided for A6-03

| Question | Decision |
| --- | --- |
| Can one cluster be associated with multiple cases? | **No.** One cluster → at most one case. A database `UNIQUE(cluster_id)` constraint enforces this. |
| Can one case be associated with multiple clusters? | **No.** `UNIQUE(case_id)` on the escalation association; a cluster-created case links one cluster. |
| Can an escalated cluster be escalated again? | **No.** Repeating the same request with the same `idempotency_key` returns the existing success (`200`, `idempotent_replay: true`, `already_escalated: true`). A different/no key returns `409` with the existing case id. |
| Can new alerts join an escalated cluster? | **No.** Escalated clusters are frozen; new alerts matching the same rule/window bucket create a follow-on cluster (`previous_cluster_id` → old cluster). This protects the investigation scope from silent changes. |
| Can an escalated cluster receive new members through evaluate/backfill? | **No.** Evaluation only joins `OPEN`/`ACTIVE` clusters. |
| What happens when the linked case is completed/cancelled? | The case lifecycle owns its status. Cluster status stays `ESCALATED` with live `case_status` in `case_association`; after the case is `COMPLETED` or `CANCELLED`, the cluster can be manually closed via `POST /clusters/{id}/close`. |
| Can selected alerts already belong to an active case? | **No.** Every selected alert is checked against existing Module 06 `OPEN` statuses; any conflict returns `409` listing the existing case/alert and creates nothing. This preserves the existing one-active-case-per-alert rule. |
| How are multiple selected alerts represented? | Existing `A6InvestigationCase` remains anchored to **one primary alert**: the first selected member in membership join order (earliest joined). All selected alert IDs and the full cluster member snapshot are stored in the escalation association and audit trail. The primary alert follows existing `create_case` behavior (status → `INVESTIGATION_IN_PROGRESS` when it was NEW/ACKNOWLEDGED/ACTION_REQUIRED); other selected/member alerts are tracked in the snapshot and are **not** automatically status-changed by A6-03. |

---

## 2. Data model (additive)

### 2.1 `a6_alert_cluster_escalations` (`A6AlertClusterEscalation`)

| Column | Purpose |
| --- | --- |
| `id` | PK |
| `escalation_id` | unique (`a6esc-<hex12>`) |
| `cluster_id` | source cluster; **UNIQUE constraint** `uq_a6_cluster_escalation_cluster` |
| `case_id` | created Investigation Case; **UNIQUE constraint** `uq_a6_cluster_escalation_case` |
| `entity_id` | enterprise scope |
| `rule_id` | cluster rule snapshot reference at escalation |
| `idempotency_key` | request idempotency reference (`auto-<escalation_id>` when caller omitted one) |
| `selected_alert_ids` | deterministic ordered JSON list of selected member alert IDs |
| `cluster_member_snapshot` | JSON snapshot of all cluster members at escalation time (`alert_id`, title, severity, priority, status, created_at, joined_at, matched_fields, membership_id) |
| `reason` | escalation reason (required) |
| `actor` | only the real actor supplied by the caller; `null` when not supplied (never fabricated) |
| `source_evidence_refs` | JSON aggregated references from selected alerts: `alert_ids`, `event_ids`, `evidence_ids`, `facility_ids`, `impact_ids`, `assessment_snapshot_ids`, `trigger_rule_ids` |
| `created_at` | escalation timestamp (UTC) |

### 2.2 `a6_alert_cluster_escalation_attempts` (`A6AlertClusterEscalationAttempt`)

Append-only audit/operation record per escalation attempt:

`attempt_id` unique (`a6escat-<hex10>`), `cluster_id`, `entity_id`, `idempotency_key`, `case_id` (nullable for failed attempts), `selected_alert_ids`, `reason`, `actor`, `outcome` (`COMPLETED`/`FAILED`), `failure_reason` (nullable), `details` JSON (`escalation_id`, `primary_alert_id`, `selected_alert_count`, `cluster_member_count`, `source_evidence_refs` or error type), `created_at`.

- No rows are updated or silently overwritten.
- Idempotent replay of an existing successful escalation writes **no** new attempt/association/case rows.
- Failed attempts are appended after rollback in a separate transaction; they never block a retry.

---

## 3. Escalation workflow

Endpoint: `POST /api/agent6/clusters/{cluster_id}/escalate` (human confirmation; no automatic path exists).

### Pre-transaction validation (no writes)

1. Load cluster by id; missing → 404.
2. Validate `idempotency_key` if supplied: 8–120 chars, `[A-Za-z0-9._:-]+`; otherwise 422.
3. **Existing association fast path:** if an escalation already exists for the cluster:
   - same idempotency key → return existing success (`200`, `idempotent_replay: true`) without writes;
   - different/missing key → `409` with the existing case id.
4. Cluster status must be `OPEN` or `ACTIVE`; otherwise 409 (`CLOSED`/`ESCALATED` cannot escalate).
5. Load cluster memberships in join order (`joined_at asc, id asc`); empty cluster → 409.
6. Resolve selected alerts:
   - `alert_ids` omitted/null → all members;
   - provided list → must be non-empty, unique, and every ID must be an existing member of this cluster; non-members/cross-enterprise IDs → 422 without revealing other-enterprise existence;
   - selected alerts must still exist and belong to the cluster's enterprise;
   - deterministic order: membership order (earliest joined first). `primary_alert_id` = first selected ID.
7. `reason` required (non-blank, ≤2000 chars) → 422 otherwise.
8. **Active case guard:** any selected alert with an existing case in `OPEN`, `IN_PROGRESS`, `PENDING_REVIEW` or `ESCALATED` → `409` naming existing case/alert; no writes.
9. Build `source_evidence_refs` from actual selected alert fields, full `cluster_member_snapshot`, and case payload (title default `Investigation: alert cluster <id>`, assigned_to/assigned_by, sla_days, due_date, initial_note combining escalation reason + optional caller note, optional checklist).

### Atomic transaction

```
BEGIN (single SQLAlchemy session transaction)
  cases.create_case(db, primary_alert_id, case_payload, actor, commit=False)
      → existing Module 06 logic: active-case check, SLA/checklist/note creation,
        alert event + primary alert status transition, flush (no commit)
  INSERT A6AlertClusterEscalation (association, unique cluster_id/case_id)
  INSERT A6AlertClusterEscalationAttempt (outcome COMPLETED)
  UPDATE cluster: status = ESCALATED, escalated_at = now, updated_at = now
COMMIT
```

The case row, case/alert lifecycle side-effects, cluster status, cluster-case association and
COMPLETED audit attempt either all persist or none persist. No second commit exists inside the
transaction.

---

## 4. Idempotency & duplicate-case prevention

Layers:

1. **Application fast path:** existing escalation lookup before any write; same key returns the
   original result (`idempotent_replay: true`) with original `selected_alert_ids`, reason and
   case id; different/no key returns 409.
2. **Database unique constraints:** `a6_alert_cluster_escalations.cluster_id` UNIQUE and
   `case_id` UNIQUE. Even if two requests pass the fast path concurrently, only one association
   row can commit; the loser's transaction (including its newly created case) rolls back.
3. **Concurrency convergence:** on `IntegrityError` the service rolls back, re-reads the
   association: if it now exists with the same idempotency key, return the existing success
   (replay); if it exists with a different key, return 409; otherwise log a FAILED attempt and
   return a retryable 503 (`ClusterEscalationFailure`).
4. **Per-alert invariant:** selected alerts with active cases are rejected before the
   transaction, preventing duplicate case for the same alert through cluster escalation.
5. **Frontend:** the confirmation dialog disables the submit button while in flight, generates an
   idempotency key when opened, retains it across failed/retried submissions, and resets it only
   on success/cancel. Backend enforcement does not rely on the UI.

### Behaviour matrix

| Situation | Result |
| --- | --- |
| First valid escalation | 200; case created; cluster ESCALATED; association + COMPLETED attempt |
| Repeat with same `idempotency_key` after success | 200; `idempotent_replay: true`; same case; no new rows |
| Repeat with a different `idempotency_key` after success | 409 conflict with existing case id; no new rows |
| Repeat without an idempotency key after success | 409 conflict with existing case id; no new rows |
| Retry with same key after a failed attempt | Allowed; new attempt, success replaces nothing (history keeps FAILED then COMPLETED) |
| Two concurrent requests, same key | DB constraint lets only one succeed; loser either returns replay 200 (if association visible) or 409/retryable 503; retry converges to existing 200; exactly one case |
| Two concurrent requests, different keys | One succeeds; the other gets 409 (or retryable 503 then retry gets 409); exactly one case |
| Selected alert already in an active case | 409 with existing case reference; no new case |

---

## 5. Failure, rollback, retry

- Any exception inside the transaction triggers `db.rollback()` before anything else; the case
  row, primary-alert lifecycle change, association, COMPLETED attempt and cluster status update
  are all discarded.
- A FAILED audit attempt is then appended in a fresh transaction
  (`outcome: "FAILED"`, `failure_reason: "<ExceptionType>: <message>"`, `case_id: null`,
  `details.error_type`). If even that audit write fails, it is logged and swallowed so the
  original failure is preserved.
- Known domain errors propagate through the existing route error mapping: `LookupError → 404`,
  `ValueError → 422`, `RuntimeError → 409`. Unexpected storage/concurrency errors become
  `ClusterEscalationFailure → 503` with a generic safe message ("rolled back; retry safely with
  the same idempotency key") — no stack trace/internal details are returned.
- Retry safety: because failures leave no association and rollback is complete, retrying with the
  same idempotency key is safe. The list of attempts (`GET /clusters/{id}/escalations`) shows
  FAILED then COMPLETED; `GET /clusters/{id}/escalation` exposes
  `escalation_status = FAILED` + `last_failure` before the retry and `ESCALATED` afterwards.
- Timeout-after-commit: if the client loses the response after the server committed, retrying
  with the same idempotency key returns the existing case (replay) and does not create a second
  case.

### SQLite concurrency limitation (honest note)

The project uses SQLite without row-level locking. Concurrent write transactions are serialized
by SQLite's database write lock; the unique constraints above guarantee no duplicate association
or case can persist, but a concurrent loser can observe `database is locked`/`IntegrityError`
instead of a clean replay. In that case the transaction is rolled back, a FAILED attempt is
recorded best-effort, and the endpoint returns 503 (retryable). A retry with the same key
converges to the existing successful escalation. Under a multi-writer production database the
same unique constraints plus transaction isolation provide the same no-duplicate guarantee; the
retryable-conflict behaviour is documented rather than hidden.

---

## 6. Audit trail and case association APIs

- `POST /clusters/{id}/escalate` returns the escalation result: association, full case detail,
  selected IDs/count, member snapshot, source evidence references, audit attempt,
  `idempotent_replay` / `already_escalated` flags.
- `GET /clusters/{id}/escalation` returns current operation status (`ESCALATED` / `FAILED` /
  `NOT_ESCALATED`), association, live case summary, latest attempt and last failure.
- `GET /clusters/{id}/escalations` returns the append-only attempt history (timestamp, outcome,
  actor if provided, idempotency key, case id, selected alerts, reason, failure info) plus the
  current association.
- `GET /clusters/{id}/case` returns the linked Investigation Case (`case_dict`) and association
  (404 when not escalated).
- `GET /cases/{case_id}/clusters` returns the cluster association(s) for a case: cluster summary,
  escalation metadata, selected member snapshot, current (immutable) cluster membership,
  source evidence refs, latest attempt and full attempt history. It filters by the case's
  `entity_id`, so a cross-enterprise cluster association cannot be returned.
- Cluster detail/list surfaces `case_association` (escalated flag, case id, live case status,
  reason, actor, idempotency key, selected IDs, member snapshot, source refs, latest attempt).

No actor is invented: escalation `actor` is stored only when the caller supplies it; the case
creation audit fields follow existing Module 06 behavior (`actor` or its existing default
attribution). Existing case notes/checklist/evidence/escalation/outcome lifecycle remains the
single source of case progression; A6-03 does not duplicate or bypass it.

---

## 7. Known limitations

- One cluster ↔ one case by design; there is no "merge into an existing case" endpoint in
  A6-03 (IRIS `alert_cluster_merge_to_case` concept was evaluated and deferred).
- Selected non-anchor member alerts are recorded in the cluster-case association/snapshot but do
  not receive individual Alert Lifecycle events; only the anchor alert follows existing
  `create_case` behavior. This preserves the existing single-alert case model without altering
  Module 06's schema/contract.
- Cluster members at escalation time are captured as an immutable snapshot. Because escalated
  clusters are frozen, current membership equals the snapshot in A6-03.
- A failed attempt before any member selection validation is not logged as an audit attempt;
  validation errors (404/422) are returned without writes. Operational failures and conflicts
  that occur inside/after the attempt transaction are logged (FAILED), and successful attempts
  are logged (COMPLETED).
- Concurrent SQLite writers may receive a retryable 503; see §5.
