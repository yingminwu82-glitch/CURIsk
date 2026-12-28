# A6-04 — Cluster Lifecycle Audit

Scope: `A6AlertCluster.status` lifecycle (`OPEN`, `ACTIVE`, `ESCALATED`, `CLOSED`) and membership interaction in `backend/app/agents/agent6/services/clustering.py` / `cluster_escalation.py` / UI.

## 1. Legal transitions and verification

| Current State | Event | Expected State | Actual Behaviour | Result |
| --- | --- | --- | --- | --- |
| (none) | Rule evaluation matches alert, no OPEN/ACTIVE cluster for entity+rule+dedupe_key | `OPEN` (1 member) | `_evaluate` L870-894 creates `A6AlertCluster(status="OPEN")`, membership added; tested `test_time_window_boundaries_and_late_alerts` (w3/OPEN), `test_default_rules_event_clustering...` (a3/OPEN) | Pass |
| `OPEN` | Another matching alert joins same dedupe_key cluster | `ACTIVE` (≥2 members) | `_evaluate` L926-935 counts members; if status `OPEN` and count ≥2 → `ACTIVE`; tested `test_default_rules_event_clustering...`, `test_time_window_boundaries_and_late_alerts` (c10 ACTIVE), p19 C2/C3 | Pass |
| `ACTIVE` | Another matching alert joins | stays `ACTIVE` | member count increases; status remains `ACTIVE`; tested `test_time_window_boundaries_and_late_alerts` (w4 joins; c10 member_count 3) | Pass |
| `OPEN` / `ACTIVE` | Human confirms escalation (`POST /clusters/{id}/escalate`) | `ESCALATED` (atomic with case creation/association/audit) | `escalate_cluster` L289-336 validates, creates case via `cases.create_case(commit=False)` L290, writes escalation L292-307 + attempt L308-328, sets `status="ESCALATED"`, `escalated_at=now`, commits L332; tested `test_cluster_escalation_success_reuses_case_lifecycle_and_audit`, p19 F5/F7 | Pass |
| `OPEN` / `ACTIVE` | Human closes cluster (`POST /clusters/{id}/close`) | `CLOSED` | `close_cluster` L1506-1540 sets `CLOSED`, `closed_at/by`, `close_reason`, `updated_at`, commits; tested `test_cluster_lifecycle_close_and_post_close_followon`, p19 J1/J2 | Pass |
| `ESCALATED` | Another matching alert arrives in evaluation/backfill | existing cluster unchanged; new follow-on cluster created; old cluster stays `ESCALATED` | `_evaluate` looks only for `status IN ('OPEN','ACTIVE')` L848-857; if none, looks for latest frozen (`ESCALATED`,`CLOSED`) L860-869 and creates new `OPEN` cluster with `previous_cluster_id=prior.cluster_id` L885; tested `test_escalation_escalated_cluster_followon_alert_and_close_rules`, `test_cluster_lifecycle_close_and_post_close_followon` | Pass |
| `ESCALATED` | Escalate again | reject | `escalate_cluster` L215-219: existing escalation with same key → 200 replay; different/no key → RuntimeError 409; tested `test_escalation_idempotency_duplicate_and_conflict`, p19 F10/F11 | Pass |
| `ESCALATED` | Close cluster while linked case is `OPEN`/`IN_PROGRESS`/`PENDING_REVIEW`/`ESCALATED` | reject 409; cluster stays `ESCALATED` | `close_cluster` L1521-1527 checks linked case status; RuntimeError 409; tested `test_escalation_escalated_cluster_followon_alert_and_close_rules` (`close` 409 + case id), p19 J1 (case IN_PROGRESS not closed) | Pass |
| `ESCALATED` | Linked case `COMPLETED` or `CANCELLED` then close cluster | `CLOSED` | `close_cluster` allows when case.status in `{COMPLETED, CANCELLED}`; tested `test_cluster_escalation_success...` (case COMPLETED → close 200), `test_escalation_escalated_cluster_followon...` (case CANCELLED → close 200) | Pass |
| `CLOSED` | Close again | reject 409 | `close_cluster` L1511-1512 raises "already closed"; tested `test_cluster_lifecycle_close_and_post_close_followon` | Pass |
| `CLOSED` | Escalate | reject 409 | `escalate_cluster` L220-221 status not in OPEN_CLUSTER_STATUSES → RuntimeError; tested `test_escalation_escalated_cluster_followon...` | Pass |
| `CLOSED` | New matching alert in same bucket/rule | new follow-on cluster; old `CLOSED` unchanged | `_evaluate` frozen lookup L860-869 includes `CLOSED`; new cluster OPEN with `previous_cluster_id`; tested `test_cluster_lifecycle_close_and_post_close_followon` | Pass |
| `ESCALATED` | Any transition back to `ACTIVE`/`OPEN` | not defined | No code path sets ESCALATED→ACTIVE/OPEN; `_evaluate` only updates status `OPEN→ACTIVE` for selected OPEN/ACTIVE clusters (L933); escalation sets ESCALATED; close sets CLOSED; no reopen endpoint. Only direct DB edit could produce such state. | No transition exists (Pass by design) |
| `CLOSED` | Reopen/reactivate | not defined (terminal) | No API/code path; documented in CLUSTER_MODEL_AND_RULES.md; new alerts create follow-on cluster. | No transition exists (Design decision) |
| `CLOSED` | Membership write via evaluation | none | `_evaluate` selects only OPEN/ACTIVE clusters L848-857; closed cluster never selected; memberships are append-only with unique constraints; no membership delete/update endpoint. | Pass |
| `ESCALATED` | Membership write via evaluation | none | Same as above; p19 / test follow-on verifies old member list unchanged. | Pass |
| Any | Membership duplicate insert (concurrent evaluation) | one membership; DB conflict | Unique `(cluster_id, alert_id)` and `(alert_id, rule_id)`; `evaluate_clusters` catches `IntegrityError` L975-980 and rolls back with RuntimeError 409 retryable message; pre-check `ALREADY_CLUSTERED` L824-834. | Pass (with retry limitation under high concurrency) |

## 2. Requested checks

1. **Legal transitions:** enumerated above; all implemented transitions verified by backend tests and p19. No undefined transition accessible through API.
2. **Undefined transitions:** There is no API/function that sets arbitrary cluster status; only `_evaluate` (OPEN→ACTIVE), `escalate_cluster` (OPEN/ACTIVE→ESCALATED), `close_cluster` (OPEN/ACTIVE→CLOSED; ESCALATED→CLOSED under case condition). No PATCH status endpoint exists. `A6AlertCluster` is not exposed for direct mutation. ✅
3. **ESCALATED → ACTIVE?** Not possible via code: `_evaluate` lookups filter status IN OPEN_CLUSTER_STATUSES (`["OPEN","ACTIVE"]`), and status update only occurs inside that branch; escalation record fast path rejects; close sets CLOSED only. ✅ (No issue)
4. **CLOSED re-membered?** No: evaluation only selects OPEN/ACTIVE; membership uniqueness/immutability; no membership mutation endpoints. New alert gets follow-on cluster. ✅
5. **Escalated cluster modified by later evaluation?** No: `_evaluate` cannot select ESCALATED; p19/test verify member list unchanged after new alert; follow-on cluster created. ✅
6. **New alert matching ESCALATED/CLOSED creates new cluster?** Yes: `_evaluate` queries latest frozen cluster with same dedupe key and creates new cluster with `previous_cluster_id`; verified in tests (`l3`, `es3`). ✅
7. **previous_cluster_id correct?** Set to latest frozen cluster (`ORDER BY id DESC`) with same entity/rule/dedupe_key; if no frozen cluster, null; tested follow-on tests and p19 J2. ✅
8. **Cluster/membership state inconsistency?** In normal API flows: membership count derives actual membership rows; `OPEN`/`ACTIVE` auto-maintained at join; `member_count` in summary counts membership rows; `alerts_present_count` counts present alert records; missing alert reported `alert_missing`; no delete API → no orphaned membership via API. **Risk INT-13** direct DB deletion / lack of FKs can orphan memberships; **INT-01** rule-change join inconsistency affects explanation, not status. Status never reverts.
- Additional observation: cluster status is not automatically closed when all member alerts are resolved/closed (unlike IRIS `alert_clusters_close_resolved` L295-341). This is a **Design Limitation (Low)**, documented in CLUSTER_MODEL_AND_RULES.md; user must close manually (or escalated cluster after case completed/cancelled). No state corruption; list can contain ACTIVE clusters with all alerts RESOLVED until closed. Suggest documenting or future auto-close rule.

## 3. Evidence files/functions

- `backend/app/agents/agent6/services/clustering.py`: `_evaluate` L783-962 (cluster select L848-857; frozen/follow-on L860-885; create L870-894; membership L912-925; status OPEN→ACTIVE L933-934; commit L973/rollback L975-982); `close_cluster` L1506-1540; `get_cluster`/`_cluster_detail_bundle` L1412-1466.
- `backend/app/agents/agent6/services/cluster_escalation.py`: `escalate_cluster` L207-355 (existing escalation L215-219; status guard L220-221; atomic escalation L289-336; rollback L337-355).
- Models: `A6AlertCluster` / `A6AlertClusterMembership` constraints.
- Tests: `test_agent6_clusters.py` (lifecycle/follow-on/close/escalation/concurrency tests), E2E `p19_agent6_clusters_test.py` 73/73.
- Investigation results: backend Agent 6 combined 52 passed; p19 73/73.

## 4. Lifecycle findings

- No confirmed lifecycle state bug found in normal API operation.
- **INT-01 (HIGH)** affects explanation/membership rule-version consistency after rule edits, not status transition.
- **INT-13 (LOW)** lack of DB foreign keys/manual delete orphan risk; **INT-10 (LOW)** alert resolution does not auto-close cluster/case; **INT-06 (MEDIUM)** UI state/deep-link refresh loses selected cluster/subtab but no backend state loss.
