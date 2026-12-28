# Agent 5 / CURisk — Phase 13D Claim Lifecycle Operations & Management

Phase 13D turns the Phase 13C Persistent Claim & Temporal Risk Intelligence layer into an operable workflow:
automatic claim observation synchronisation after every new Assessment, validated human Resolution records,
human review of POSSIBLE_MATCH / UNCERTAIN identity candidates, and an Operations Dashboard inside the existing
**Claim Lifecycle** page. All manual operations, automatic syncs and status changes are stored and traceable.

Scope: **Agent 5 only**. Agents 1–4, Agent 6, the Orchestrator, the Main Dashboard, `transaction_fraud_v1`, the
Risk Engine scoring formula, the Evidence Confidence formula and the frozen Corporate Risk API Contract v1.0.0 were
not modified. No `.env` file was read, printed, copied, moved or modified. No new dependency was installed.

---

## 1. Files added / modified

### Backend (Agent 5)

| File | Change |
|---|---|
| `app/agents/agent5/models/claim_intelligence_entities.py` | `ClaimResolutionRecord` extended with nullable 13D columns (`resolution_type`, `resolution_reason`, `resolution_description`, `verification_notes`, `resolution_date`, `basis`, `status`, `effective_from_assessment_id`, `effective_assessment_id`); new tables `ClaimSyncTask` (`corporate_claim_sync_tasks`), `ClaimMatchReviewRecord` (`corporate_claim_match_reviews`), `ClaimCanonicalLink` (`corporate_claim_canonical_links`). Phase 13C tables unchanged. |
| `app/agents/agent5/services/claim_operations.py` | **New.** Sync task engine (`ensure_claim_ops_schema`, `sanitize_error`, `register_sync_task`, `run_sync_task`, `on_assessment_created`, `ensure_sync_tasks`, `list_sync_tasks`, `get_sync_task`, `retry_sync_task`, `sync_status`), match review engine (`ensure_match_reviews`, `list_match_reviews`, `match_review_detail`, `decide_match_review`, comparison), operations queries (`operations_overview`, `pending_verification`, `pending_resolution`, `inactive_claims`). |
| `app/agents/agent5/services/claim_intelligence.py` | Forward-effective resolution logic (`_resolution_for`, `_mark_resolution_effective`), `record_resolution` extended validation + resolution types + `MANUAL_VERIFICATION` handling, `resolution_dict` / `resolutions`, canonical-relationship fields in `pc_dict` / `persistent_detail`, `ensure_processed` skips snapshots whose sync task is `FAILED` (reads never retry a failed sync). |
| `app/agents/agent5/services/service.py` | `assess()`: best-effort Phase 13D hook `claim_operations.on_assessment_created(db, entity_id, snapshot_id)` after the snapshot + context snapshot are committed, wrapped in try/except with rollback so a sync failure never affects the assessment. |
| `app/agents/agent5/schemas/claim_intelligence.py` | `ResolutionCreate` extended (13D fields; legacy `assessment_id` / `resolution_note` still accepted), `MatchReviewDecision` (`decision` Literal, reason ≥ 3 chars, optional target + reviewer). |
| `app/agents/agent5/routes.py` | Additive Agent 5 routes (see §3). |
| `app/agents/agent5/services/claim_demo.py` | `seed_hypothetical_operations_demo(db)` + `HYPO_MATCH_ENTITY`, `HYPO_RESOLUTION_ENTITY`, `HYPO_INACTIVE_ENTITY` (all `HYPOTHETICAL-…`). |
| `tests/test_claim_operations.py` | **New.** 5 business-flow tests (auto sync, failure isolation + retry, resolution validation/history, match review, operations dashboard). |
| `tests/test_claim_lifecycle.py` | Updated for the auto-sync flow (see §11). |

### Frontend (Agent 5 workspace)

| File | Change |
|---|---|
| `src/agents/agent5/pages/lifecycle/OperationsTab.tsx` | **New.** Operations Dashboard (`OperationsTab`) and Match Review workbench (`MatchReviewTab`): KPI grid, pending verification queue, match review queue, resolution queue, inactive claims, synchronization monitor with Retry, side-by-side match comparison, decision form, recorded decision block. |
| `src/agents/agent5/pages/lifecycle/ClaimLifecyclePage.tsx` | Two new tabs (`Operations`, `Match Review`); deep links (`?lc_tab=…&lc_entity=…&lc_scope=entity&lc_review=…&lc_claim=…`); drawer refresh after mutations; seed button seeds both HYPOTHETICAL demo sets. |
| `src/agents/agent5/pages/lifecycle/shared.tsx` | `ResolutionPanel` (Record Resolution form + resolution history; evidence options from the Evidence Provenance graph of the same entity); canonical-relationship block in the claim drawer; `ResolutionStatusChip` / `BasisChip` / `RESOLUTION_TYPE_LABELS`. |
| `src/shared/services/api.ts`, `src/shared/types/index.ts` | Typed API wrappers and types for all 13D endpoints. |
| `src/index.css` | `.ops-*`, `.mr-*`, `.res-*`, `.lc-canonical*` styles + layout fix constraining `.lc-page` grid so wide tables scroll inside `.rc-table-wrap` instead of widening the page. |

### Documentation

`docs/agent5/phase13d_claim_lifecycle_operations.md` (this file).

---

## 2. Database

### New independent tables (old tables remain backward compatible)

| Table | Model | Purpose |
|---|---|---|
| `corporate_claim_sync_tasks` | `ClaimSyncTask` | One task per assessment snapshot (`task_id` `csync-…`, `assessment_id` unique, `entity_id`, `trigger` AUTO/RETRY/BACKFILL, `status` PENDING/PROCESSING/COMPLETED/FAILED, `started_at`, `completed_at`, `last_error`, `retry_count`, `observation_count`, `created_at`, `updated_at`). |
| `corporate_claim_match_reviews` | `ClaimMatchReviewRecord` | One review per candidate persistent claim (`review_id` `cmrev-…`, `candidate_persistent_claim_id` unique, `target_persistent_claim_id`, `candidate_persistent_claim_ids` JSON, `observation_id`, `match_result`, `match_certainty`, `match_basis` JSON snapshot, `status` PENDING_REVIEW/CONFIRMED_MATCH/KEPT_SEPARATE, `decision_reason`, `reviewed_by`, `reviewed_at`, `created_at`). |
| `corporate_claim_canonical_links` | `ClaimCanonicalLink` | Human-confirmed canonical relationship (`link_id` `clink-…`, `canonical_persistent_claim_id`, `linked_persistent_claim_id` unique, `review_id`, `decision_reason`, `created_by`, `created_at`). No merge, no deletion, no rewrite. |
| `corporate_claim_resolution_records` (existing Phase 13C table) | `ClaimResolutionRecord` | Additive nullable columns; `ensure_claim_ops_schema` runs `create_all` and, for an existing SQLite DB, `ALTER TABLE … ADD COLUMN` for each missing 13D column. Legacy rows still work through `resolution_dict` fallbacks. |

No Phase 13C table or column was removed or renamed.

---

## 3. New / extended API (additive, under `/api/corporate`)

| Method | Path | Notes |
|---|---|---|
| GET | `/claims/sync/tasks` | Filters `entity_id`, `status`; pagination `limit`/`offset`; backfills tasks for pre-13D snapshots (`BACKFILL`). |
| GET | `/claims/sync/tasks/{task_id}` | 404 unknown. |
| POST | `/claims/sync/tasks/{task_id}/retry` | 404 unknown; 409 when COMPLETED/PROCESSING; `trigger=RETRY`, `auto_retry=False` (single attempt), increments `retry_count`. |
| POST | `/claims/persistent/{claim_id}/resolutions` | Extended body (see §5); 201; 404 / 422 / 409. |
| GET | `/claims/persistent/{claim_id}/resolutions` | Resolution history + `supporting_evidence` (exists / status / url). |
| GET | `/claims/match-reviews` | Filters `status`, `entity_id`, `match_result`; pagination; lazily creates reviews for OBSERVED POSSIBLE_MATCH / UNCERTAIN observations. |
| GET | `/claims/match-reviews/{review_id}` | Adds `comparison` block. |
| POST | `/claims/match-reviews/{review_id}/decision` | `CONFIRM_MATCH` / `KEEP_SEPARATE`; 422 invalid target/short reason; 409 different decision after decided. |
| GET | `/claims/operations/overview` | KPIs, last successful sync, recent lifecycle changes (≤10), `empty`. |
| GET | `/claims/operations/pending-verification` | Latest observation OBSERVED + PENDING_VERIFICATION; pending evidence ids. |
| GET | `/claims/operations/pending-resolution` | `pending` (PENDING_EFFECTIVE), `effective`, `manual_verification`, `summary`. |
| GET | `/claims/operations/inactive` | INACTIVE claims with `rule=SYSTEM_ANALYSIS_RULE`, consecutive covered non-observations, historical evidence, "NOT RESOLVED" note. |
| GET | `/claims/operations/sync-status` | Summary counts, `last_success`, `pending_tasks`, `failed_tasks`, `recent_tasks`, `auto_retry_limit`. |
| POST | `/demo/hypothetical-operations` | Idempotent seeding of the clearly-labelled HYPOTHETICAL match-review, resolution and inactive demo entities. |

All responses are JSON with entity scoping, pagination where lists can grow, and no internal stack traces
(`sanitize_error` strips exception text patterns for keys/tokens and never stores a traceback).

---

## 4. Module A — Automatic Claim Observation Synchronization

**Trigger.** `CorporateRiskService.assess()` commits the assessment snapshot and its `AssessmentContextSnapshot`,
then calls `claim_operations.on_assessment_created(db, entity_id, snapshot_id)` inside a `try/except` (on any
exception the session is rolled back; the assessment result is already committed and is returned unchanged).
No other Agent or the Orchestrator is involved — the trigger lives entirely inside Agent 5's own service.

**Task lifecycle.** `register_sync_task` creates a `PENDING` task (unique per `assessment_id`); `run_sync_task`
sets `PROCESSING`, calls `ClaimIntelligenceService.ensure_processed(entity_id)` (which creates observations only
for assessments that have none — the Phase 13C processing rules are unchanged), then `COMPLETED` with
`observation_count` = observations of that assessment. Failures are caught inside `run_sync_task`: the task is
stored as `FAILED` with a sanitized `last_error`, and the exception never propagates to the assessment.

**Automatic retries.** `AUTO_RETRY_LIMIT = 2`: a new assessment is attempted once and, on failure, retried at
most twice within the same sync run (`retry_count` becomes 2). There is no background scheduler or loop.

**Idempotency.** `ensure_processed` skips any snapshot that already has observations, so re-running a task,
calling `POST /claims/persistent/sync`, or reading endpoints never creates duplicate observations or evidence
snapshots (verified in `test_auto_sync_creates_observations_after_assessment_idempotently`: observation ids and
evidence snapshot rows are identical after repeated sync). A `COMPLETED` task is never re-run (Retry → 409).

**Failed tasks and reads.** `ensure_processed` skips snapshots whose sync task is `FAILED`, so read endpoints
(dashboards, persistent claims, claim detail…) stay available while a sync failure is isolated and pending a
human Retry. `retry_sync_task` sets the task back to `PROCESSING` before processing, so the retry itself is
allowed to process the snapshot. `_reconcile_entity_tasks` marks a non-completed task `COMPLETED` when its
assessment has observations (e.g. created by another successful run).

**Backfill.** `ensure_sync_tasks` creates `BACKFILL` tasks for snapshots that predate Phase 13D: snapshots that
already have observations become `COMPLETED`; snapshots without observations are registered and processed once
using the same idempotent processing. It is called lazily by the list/status endpoints.

**Frontend.** Operations tab → Synchronization Monitor: summary chips (COMPLETED / PENDING / PROCESSING /
FAILED), last successful sync, failed tasks table with sanitized error and a **Retry** button, recent sync tasks
table with trigger, observation_count, retry_count, started/completed.

---

## 5. Module B — Resolution Management

`POST /api/corporate/claims/persistent/{claim_id}/resolutions`

Body: `resolution_type` (ISSUE_REMEDIATED / REGULATORY_MATTER_CLOSED / CONTRACTUAL_DISPUTE_SETTLED /
INCIDENT_CONTAINED / FALSE_POSITIVE_CONFIRMED / OTHER), `resolution_reason` (required), `resolution_description`
(required for OTHER), `verification_notes`, `resolution_date`, `evidence_ids`, `recorded_by`, optional
`assessment_id` (explicit effective-from assessment, only if that assessment is not yet processed). Legacy Phase
13C fields `assessment_id` and `resolution_note` are still accepted.

**Validation (order as implemented).**
1. Persistent claim must exist → 404.
2. Resolution type must be one of the six types → 422. Reason must be non-empty → 422. `OTHER` requires a
   description → 422.
3. Effective-assessment target: unknown snapshot → 422; already processed (has observations) → **409** ("claim
   observations are immutable; cannot be applied retroactively"). No record is created.
4. Supporting evidence: every evidence id must exist as an Evidence row of the **same entity** → 422
   ("supporting evidence not found for entity …"). Evidence of another entity is rejected.
5. Basis: evidence present → `EVIDENCE_BACKED`; no evidence → `MANUAL_VERIFICATION` with detailed
   `verification_notes` (≥ 20 characters) required → 422 otherwise. A manual-verification resolution is stored
   with `evidence_ids = []`, displayed with a distinct "Manual verification · no evidence row" chip and never
   presented as evidence-backed.
6. `resolution_date`: must parse, not be more than 1 day in the future, not be before the claim's first
   observed date → 422.

**Effective semantics (history is never rewritten).**
- With an explicit unprocessed `assessment_id`: `effective_from_assessment_id = assessment_id`, status
  `PENDING_EFFECTIVE`; the record becomes effective when that snapshot is processed (auto-sync at next
  assessment or lazy processing).
- Default (recorded after the latest assessment is already processed): status `PENDING_EFFECTIVE`,
  `effective_from_assessment_id = None` (`future_effective = true`). At the next assessment created after
  `recorded_at`, processing applies the latest pending record to that observation: the observation gets
  `resolution_applied = true`, `lifecycle_transition = RESOLVED`, `lifecycle_status_after = RESOLVED` (rule
  `L7_RESOLUTION_RECORDED`), the record becomes `EFFECTIVE` with `effective_assessment_id` set and
  `lifecycle_result = RESOLVED`. Earlier pending records remain `PENDING_EFFECTIVE` (superseded). Later
  assessments keep `RESOLVED` without creating new resolution events.
- Past observations are immutable: ids, statuses and lifecycle fields of earlier observations are unchanged.

**History.** `GET …/resolutions` returns every record with type, reason, description, verification notes,
resolution date, basis, evidence ids + supporting evidence state, status, effective-from / applied-at
assessment, lifecycle result, recorded_by, recorded_at. The claim drawer shows the full Resolution History and
the Record Resolution form (type, reason, description, same-entity evidence checkboxes loaded from the Evidence
Provenance graph + claim evidence history, verification notes, date, recorded by) and refreshes on submit.

---

## 6. Module C — Possible Match Review

**Queue.** `ensure_match_reviews` lazily creates one review per OBSERVED observation with
`match_result in (POSSIBLE_MATCH, UNCERTAIN)` that has candidate persistent claims. Filters: `status`
(PENDING_REVIEW / CONFIRMED_MATCH / KEPT_SEPARATE), `match_result` (POSSIBLE_MATCH / UNCERTAIN), `entity_id`.
The reviews are records of the deterministic Phase 13C identity matching result — the LLM never decides
matching.

**Side-by-side comparison** (`GET /claims/match-reviews/{review_id}`): candidate persistent claim detail
(proposition, lifecycle, latest verification, observations with status/lifecycle/match, latest evidence
snapshot, evidence history, event anchors) vs the existing target persistent claim detail, plus comparison
features: proposition similarity, event type match, dimension match, evidence overlap (anchor evidence
Jaccard), time consistency (event times, same event time, within 2 days — informational only), stable event id
match, rules and note recorded at observation time, and the per-candidate `feature_rows` (score,
proposition_similarity, event_type_match, dimension_match, evidence_overlap, event_time_match).

**Decisions** (`POST /claims/match-reviews/{review_id}/decision`):
- `reason` required (3–2000 chars), optional `reviewed_by`.
- `CONFIRM_MATCH`: optional `target_persistent_claim_id` must be one of the review's candidate persistent claims
  and must not be the candidate itself → 422 otherwise. Creates a `ClaimCanonicalLink` (canonical = target,
  linked = candidate) if none exists, and sets the review to `CONFIRMED_MATCH`.
- `KEEP_SEPARATE`: sets the review to `KEPT_SEPARATE`; no link; no more prompts for this candidate unless a new
  candidate observation produces a new review.
- Repeating the **same** decision returns the recorded review (idempotent, 200); a **different** decision after
  the review is decided → 409 ("decisions are final"). A missing reason field → 422 by the request schema.

**History preservation.** No persistent claim is merged, deleted or rewritten. The linked persistent claim keeps
its own id, observations, evidence snapshots and timeline; its detail gains `canonical.canonical_persistent_claim_id`
and list summaries expose `canonical_persistent_claim_id`; the canonical claim exposes
`linked_persistent_claim_ids` / `linked_claims`. Subsequent observations of the linked claim keep resolving to the
canonical claim through this recorded relationship (matched branch for its stable event id continues on its own
claim id — verified in `test_match_review_queue_comparison_and_decisions`). The review record keeps the match
basis, match certainty, decision, reason, reviewer and timestamp at review time.

**Frontend.** `Match Review` tab: filters, queue table, "Open review", side-by-side comparison panels, match
basis features, decision form (KEEP_SEPARATE / CONFIRM_MATCH with target select, reason, reviewer), and a
recorded-decision block (with canonical link, "no merge" notice, links to open candidate/target claim). The
claim drawer shows a "Canonical relationship (human-confirmed)" block with links to the related claims.

---

## 7. Module D — Operations Dashboard (inside Claim Lifecycle page)

`Operations` tab (existing `Claim Lifecycle` page). Scope toggle: **All entities** or **Only selected entity**.
All values come from the operations API; when there is no data the panels show their empty state (never
placeholder numbers).

- **Operations Overview KPIs:** Pending Verification, Possible Match Reviews, Uncertain Matches, Pending
  Resolutions, Inactive Claims, Failed Sync Tasks, Recent Lifecycle Changes, Completed Sync Tasks (+ footer with
  effective / manual-verification / partially-supported counts and scope).
- **Pending Verification Queue:** claim, entity, dimension, lifecycle, pending evidence chips (deep link to
  Evidence Provenance), latest assessment, last observed. Row click opens the claim drawer.
- **Match Review Queue:** pending reviews with result, candidate/target claims, similarity, certainty, "Review →"
  deep link into the Match Review tab with that review selected.
- **Resolution Queue:** pending (PENDING_EFFECTIVE), effective, and manual-verification resolutions with type,
  basis chip, status, effective-from → applied-at assessments, date, recorded by, supporting evidence chips.
- **Inactive Claims:** lifecycle INACTIVE, a `SYSTEM_ANALYSIS_RULE` chip with the rule text, consecutive covered
  non-observations + coverage status, last observed verification, historical evidence chips and the explicit
  "not RESOLVED · does not mean the risk disappeared" note.
- **Synchronization Monitor:** summary chips, last successful sync, failed task table (sanitized error, auto
  retry count, Retry button), recent sync tasks table.
- **Recent Lifecycle Changes:** latest recorded observation changes (including NOT_OBSERVED / INACTIVE
  transitions) with before → after lifecycle and change type chips.

---

## 8. Integration scenario coverage (Module E)

| Scenario | Where verified |
|---|---|
| New Assessment → automatic observation → lifecycle → dashboard / timeline | `test_auto_sync_creates_observations_after_assessment_idempotently`, Demo A, `test_claim_lifecycle.py` |
| New evidence → verification status change | `test_claim_lifecycle.py` (existing Phase 13C flows, now with auto-sync) |
| Record resolution → later Assessment → RESOLVED | `test_resolution_validation_manual_verification_and_history`, `test_pending_to_contradicted_then_resolved_via_resolution_record`, Demo B |
| Confirm match (canonical relationship, no merge) | `test_match_review_queue_comparison_and_decisions`, Demo C |
| Sync failure → FAILED → Retry → success | `test_sync_failure_does_not_affect_assessment_and_retry_recovers`, Demo D |
| Operations dashboard KPIs / queues | `test_operations_overview_and_queues_consistent_with_api`, Demo E |

---

## 9. Risk independence

The auto-sync hook runs after the assessment is committed and writes only claim observations / sync tasks.
Resolution records and match-review decisions never modify assessment snapshots, risk scores or evidence
confidence. Verified:
- `test_sync_failure_does_not_affect_assessment_and_retry_recovers`: risk score `30.0` and
  `evidence_confidence_snapshot` are identical before failure, after failure and after retry.
- Demo D: risk score `20.0` before and after Retry; Demo A/B: new assessments scored by the unchanged Risk
  Engine (`45.0`, `30.0`).
- `test_resolution_validation_manual_verification_and_history` asserts the other entity is untouched and the
  claim's evidence snapshot at the resolution assessment is unchanged.
- Operations KPIs are read-only projections; dashboard note states operations never modify risk score or
  evidence confidence.

---

## 10. Demos (real running app, SQLite real DB, HYPOTHETICAL scenarios only)

All demo entities are prefixed `HYPOTHETICAL-` and labelled HYPOTHETICAL in the UI. **No Resolution record or
human review decision was created for any real company.**

Seeded via `POST /api/corporate/demo/hypothetical-operations`:

| Entity | Scenario |
|---|---|
| `HYPOTHETICAL-MATCH-DEMO` | S1 lawsuit (hyp5-evt-legal-1, partially supported); S2 identical proposition with a new event id → `POSSIBLE_MATCH` candidate; S3 third identical event → `UNCERTAIN` (2 candidates). |
| `HYPOTHETICAL-RESOLUTION-DEMO` | S1 regulatory investigation, verified evidence (hyp6-evid-legal-1), claim SUPPORTED; for recording a resolution and the next assessment. |
| `HYPOTHETICAL-INACTIVE-DEMO` | S1 lawsuit observed (hyp7-evid-legal-1, verified); event no longer reported at S2 and S3 while the dimension stays covered → INACTIVE after 2 consecutive covered non-observations. |

### Demo A — Automatic Sync (HYPOTHETICAL-MATCH-DEMO)
`POST /api/corporate/entities/HYPOTHETICAL-MATCH-DEMO/assess` (legal 45.0) → `200`, risk score `45.0`.
Immediately (no manual sync): sync task `csync-8d9aa1d62b05` `COMPLETED`, trigger `AUTO`, matching the new
snapshot, `observation_count 3`, `retry_count 0`. Persistent claim observation counts went `3/2/1 → 4/3/2`.
Explicit `POST /claims/persistent/sync` → `processed_now: []`, `already_processed: 4`, counts unchanged. The UI
Operations tab (scoped to the entity) shows the completed task in Recent sync tasks.

### Demo B — Resolution Management (HYPOTHETICAL-RESOLUTION-DEMO)
In the claim drawer → **Record Resolution**: type `REGULATORY_MATTER_CLOSED`, reason, description, supporting
evidence `hyp6-evid-legal-1` (selected from same-entity evidence), verification notes, resolution date
`2026-12-26`, recorded by `demo-analyst` → `201` record `resrec-fa21232344`, `EVIDENCE_BACKED`,
`PENDING_EFFECTIVE` ("applies from the next assessment"). Claim lifecycle stayed `NEW` and the earlier
observation stayed `(SUPPORTED, NEW)`.
Next assessment (legal 30.0) → auto-sync → observation `snap-f51b6eac8fa9`: `SUPPORTED`, `RESOLVED`,
`resolution_applied true`, transition `RESOLVED`; record → `EFFECTIVE`, `effective_assessment_id =
snap-f51b6eac8fa9`, `lifecycle_result RESOLVED`; past observation unchanged; drawer shows `RESOLVED` +
`EFFECTIVE` history. `/operations/pending-resolution` → `{pending: 0, effective: 1, manual_verification: 0}`.

### Demo C — Possible Match Review (HYPOTHETICAL-MATCH-DEMO)
Queue: `cmrev-0def0f1817` `POSSIBLE_MATCH` (candidate `pclaim-db1dbd0e536b` → target `pclaim-371cfaba3f96`,
similarity 1.00, certainty 0.80); `cmrev-367666fa96` `UNCERTAIN` (candidate `pclaim-e0aebabe7433`, candidates
`pclaim-371cfaba3f96`, `pclaim-db1dbd0e536b`).
- `POSSIBLE_MATCH` → **KEEP_SEPARATE**, reason + reviewer `demo-analyst` → review `KEPT_SEPARATE`,
  `canonical_link null`; repeat same decision 200; different decision afterwards 409.
- `UNCERTAIN` → **CONFIRM_MATCH** with target `pclaim-db1dbd0e536b`, reason + reviewer → review
  `CONFIRMED_MATCH`; link `clink-efab90f20e`: canonical `pclaim-db1dbd0e536b` ← linked `pclaim-e0aebabe7433`.
  Candidate observations unchanged; target `linked_persistent_claim_ids = ['pclaim-e0aebabe7433']`; all 3
  persistent claims still exist; target drawer shows the canonical relationship block.
- Filters after decisions: pending queue 0 rows; status/result filters reflect the decisions.

### Demo D — Failed Sync Recovery (HYPOTHETICAL-SYNC-FAIL-DEMO)
A real failure was injected once, in-process, on a clearly-labelled HYPOTHETICAL entity (monkeypatch of
`ClaimIntelligenceService._process_snapshot` raising a transient error containing fake secret-like tokens while
`assess()` ran): the assessment still returned `200` with risk score `20.0`, a snapshot was stored and **no**
observations were created; the sync task `csync-e690871dafb3` was stored `FAILED` with `retry_count 2` and
sanitized error `RuntimeError: simulated transient claim store failure; [redacted] [redacted]` (no token
leaked). In the UI Synchronization Monitor (deep link to the entity scope) the failed task row showed the
sanitized error and Retry. Clicking **Retry** (normal server process, no monkeypatch) → task `COMPLETED`
(`trigger RETRY`, `retry_count 3`, `observation_count 1`), failed table disappeared, claim created with 1
observation, risk score still `20.0`. Repeating this flows also in
`test_sync_failure_does_not_affect_assessment_and_retry_recovers`.

### Demo E — Operations Dashboard
- Entity scope `HYPOTHETICAL-INACTIVE-DEMO`: KPI Inactive Claims `1`; Inactive Claims table shows
  `pclaim-209f12b4ea91` with `INACTIVE`, `SYSTEM_ANALYSIS_RULE` ("not RESOLVED · does not mean the risk
  disappeared"), `2 · coverage COVERED`, last observed verification `SUPPORTED`, historical evidence
  `hyp7-evid-legal-1`.
- All entities scope (after Demos A–D): Pending Verification `1`, Possible Match Reviews `0`, Uncertain Matches
  `0`, Pending Resolutions `0`, Inactive Claims `2`, Failed Sync Tasks `0`, Recent Lifecycle Changes `9`,
  Completed Sync Tasks `92`; Pending Verification Queue (1), Match Review Queue (0 / empty), Resolution Queue
  (0 pending · 1 effective · 0 manual verification — the Demo B resolution), Inactive Claims (2), Synchronization
  Monitor (COMPLETED 92 · PENDING 0 · PROCESSING 0 · FAILED 0), Recent Lifecycle Changes (9, includes the
  `RESOLVED` record and `NEW CLAIM` entries).

Playwright run: one browser console error — `GET /favicon.ico` 404 (pre-existing, not an API call). Page width
equals viewport after the grid constraint fix (no horizontal page overflow).

Screenshots (temp dir `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`): `p13d_01_operations_failed_scope.png`,
`p13d_02_sync_recovered.png`, `p13d_03_auto_sync_operations.png`, `p13d_04_match_review_queue.png`,
`p13d_05_match_review_possible_compare.png`, `p13d_06_keep_separate_recorded.png`,
`p13d_07a_match_review_uncertain_compare.png`, `p13d_07_confirm_match_recorded.png`,
`p13d_08_canonical_block_drawer.png`, `p13d_09_resolution_form.png`, `p13d_10_resolution_pending.png`,
`p13d_11_resolution_effective_resolved.png`, `p13d_12_operations_inactive_scope.png`,
`p13d_13_operations_all_entities.png`, plus recaptured full-page views after the layout fix:
`p13d_04b_match_review_queue_decided.png`, `p13d_14_match_review_decided.png`,
`p13d_11b_resolution_resolved_drawer.png`, `p13d_13b_operations_all_entities.png`, and the runner script
`p13d_demo.py`.

---

## 11. Tests

### Backend
- `tests/test_claim_operations.py` (**5 passed**):
  - `test_auto_sync_creates_observations_after_assessment_idempotently` — observation exists right after
    `assess` without a manual sync call; task fields; second assessment → second task + observation, history
    unchanged; explicit sync idempotent; retry on COMPLETED 409; evidence snapshot rows not duplicated.
  - `test_sync_failure_does_not_affect_assessment_and_retry_recovers` — failure isolated, task FAILED with
    `retry_count 2`, sanitized error (fake `sk-…`/`token=…` redacted, no traceback), no observations, sync
    monitor + overview reflect it, retry → COMPLETED (`retry_count 3`), snapshot risk score and evidence
    confidence unchanged, completed retry 409, unknown task 404.
  - `test_resolution_validation_manual_verification_and_history` — 404/422/409 validation (unknown claim,
    unknown/foreign evidence, OTHER without description, blank reason, short manual notes, future date, date
    before first observation, unknown assessment, processed assessment 409), valid EVIDENCE_BACKED record,
    manual-verification record clearly labelled, pending queue, next assessment applies it (RESOLVED), past
    observations unchanged, resolution history statuses/effective assessment/lifecycle result, other entity
    untouched.
  - `test_match_review_queue_comparison_and_decisions` — seeding idempotent, POSSIBLE_MATCH + UNCERTAIN
    reviews, comparison features, KEEP_SEPARATE (idempotent, different decision 409, history untouched),
    CONFIRM_MATCH (invalid target 422, self 422, blank reason 422, missing reason 422 by schema; canonical
    link; no merge; both claims keep ids/observations; canonical views; subsequent assessment tracks the linked
    claim under its own id; no new review), filters.
  - `test_operations_overview_and_queues_consistent_with_api` — empty state first; pending verification queue
    + leaving it; INACTIVE after 2 covered non-observations with SYSTEM_ANALYSIS_RULE and NOT RESOLVED note;
    pending resolution (manual verification); failed sync task from a monkeypatched `_process_snapshot`;
    overview KPIs equal queue totals; entity-scoped overview; pagination; retry from the monitor recovers it.
- `tests/test_claim_lifecycle.py` (**12 passed**, updated for auto-sync — see below).
- Agent 5 regression files (`test_claim_lifecycle`, `test_claim_operations`, `test_evidence_intelligence`,
  `test_change_intelligence`, `test_monitoring`): **61 passed** (earlier run before adding test_claim_operations
  was 61 too because 12 + 5 + 18 + 17 + 9 = 61).
- Full backend suite: **188 passed, 2 failed** — the two failures are pre-existing unrelated
  `transaction_fraud_v1` tests (`tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`,
  `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`), unchanged and
  outside Agent 5.

### Behavior change carried into Phase 13C tests
With Module A, observations are created at assessment time (auto-sync), so the Phase 13C tests that simulated
"unprocessed" or "legacy" snapshots now use a `_make_legacy(snapshot_id)` helper to delete the auto-created
observations / sync task / context snapshot for that snapshot. The resolution test was rewritten for the
forward-effective flow: recording after S2 is `PENDING_EFFECTIVE` (retroactive targeting of processed S2 → 409)
and becomes `EFFECTIVE`/`RESOLVED` at S3; a new test `test_resolution_with_explicit_unprocessed_assessment_target`
keeps the explicit-target path covered. No Phase 13C assertion about lifecycle semantics, history integrity or
risk independence was weakened.

### Frontend
- `npx tsc --noEmit` → exit 0; `npm run build` → built successfully; `node --test tests/intel.test.mjs` → 0 fail.
- Playwright (msedge headless) end-to-end Demos A–E completed; only console error is the pre-existing favicon
  404.

---

## 12. Remaining limitations

1. **Failed-sync demo needs injected failure.** There is no natural way to make observation processing fail
   through the public API (SQLite is local and always writable), so Demo D used a controlled, in-process
   monkeypatch on a HYPOTHETICAL entity. The failure path itself is real code (`run_sync_task` exception
   handling, sanitized error, FAILED task, Retry) and is covered by tests.
2. **Synchronous hook, no scheduler.** Auto-sync runs inside the `assess()` request (1 attempt + up to 2
   automatic retries). If the process dies after commit but before the hook, the snapshot has no task until the
   next read calls `ensure_sync_tasks` (BACKFILL). There is no background worker or queue.
3. **Single-actor audit fields.** `recorded_by` / `reviewed_by` are free-text labels from the request (Agent 5
   has no user authentication / SSO identity in this workspace). The records store what the client supplied.
4. **Decisions are final.** There is no endpoint to reopen or change a CONFIRMED_MATCH / KEPT_SEPARATE review or
   to revoke a resolution record; a different decision returns 409 by design. Correcting a mistake requires a
   new record in a later phase or a data-admin action.
5. **Resolution applies from a later assessment.** Because observations are immutable, a resolution recorded
   when the latest assessment is already processed cannot change that assessment's observation; it becomes
   effective at the next assessment (PENDING_EFFECTIVE until then). A resolution can target a specific
   unprocessed assessment only via explicit `assessment_id` (e.g. after a failed sync before retry).
6. **`OTHER` without description / manual verification** rely on the API validations and the form's hints; the
   UI re-validates only the most important cases (reason, OTHER description, manual notes ≥ 20 chars) and
   surfaces server 422/409 messages.
7. **Backfill side effect on the real DB.** Viewing the Operations tab / sync status backfills sync tasks for
   pre-13D snapshots and (idempotently) creates derived observations for snapshots that had none, exactly as
   the Phase 13C lazy processing did. No existing evidence/assessment data was modified.
8. **Inactive demo uses removed events.** The HYPOTHETICAL inactive scenario simulates "event no longer
   reported" by removing that event's evidence/event rows between S1 and S2 (clearly synthetic data only).
   Real inactive claims arise from recorded snapshot context when an event is not reported in later
   assessments.
9. **UI deep links are query parameters on the single-page app** (`lc_tab`, `lc_entity`, `lc_scope`,
   `lc_review`, `lc_claim`); they work after the Agent 5 workspace page is selected, not via a dedicated
   server-side route.
10. **No pagination in the Operations Dashboard UI.** API list endpoints support `limit`/`offset`; the UI loads
    the default first page (100–200 items) and shows counts; very large deployments would need paging controls.
11. **PROVISIONAL scoring items and PENDING_APPROVAL thresholds** were untouched; the Operations Dashboard does
    not present risk levels or methodology as approved.
12. **No changes to HYPOTHETICAL demo cleanup.** Seeded `HYPOTHETICAL-*` entities and the demo decisions stay
    in the local SQLite DB; they are labelled HYPOTHETICAL in every view and separated from real entities.
