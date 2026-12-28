# A6-04 — Cross-Module Integration Audit: Executive Summary

**Audit date:** 2026-12-26/27
**Scope:** Agent 6 Module 04 (Risk Prioritisation & Early Warning: Similar Alert, Clustering, Cluster Intelligence, Explainability, Lifecycle, upstream escalation), Module 06 (Investigation Cases: lifecycle, escalation, association, snapshot, audit, idempotency, rollback, retry/concurrency/lifecycle consistency), Module 07 (Alert Lifecycle & Impact Dashboard: A6-01 operations metrics after A6-03).
**Mode:** READ-ONLY audit. No product source, tests, business logic, DB structure/production data, API contract, config, or dependencies were modified. No fixes executed; all findings are recorded for human approval. No `.env`/env file was read or modified. Agent 5 / Orchestrator / Main Dashboard / Agent 6 Modules 01/02/03/05 / shared systems / `transaction_fraud_v1` were not modified. Temp-only audit scripts live in `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`.

## 1. Overall result

| Severity | Count |
| --- | --- |
| CRITICAL | 0 |
| HIGH | 1 (INT-01) |
| MEDIUM | 6 (INT-02, INT-03, INT-04, INT-05, INT-06, INT-15) |
| LOW | 8 (INT-07, INT-08, INT-09, INT-10, INT-11, INT-12, INT-13, INT-14) |
| **Total issues** | **15** |

By classification:

| Classification | Count | Issue IDs |
| --- | --- | --- |
| Confirmed Bug | 3 | INT-01 (HIGH), INT-02 (MEDIUM), INT-07 (LOW) |
| Potential Risk | 4 | INT-03 (MEDIUM), INT-04 (MEDIUM), INT-08 (LOW), INT-15 (MEDIUM) |
| Design Limitation | 6 | INT-06 (MEDIUM), INT-09 (LOW), INT-10 (LOW), INT-11 (LOW), INT-12 (LOW), INT-13 (LOW) |
| Improvement Opportunity | 2 | INT-05 (MEDIUM), INT-14 (LOW) |
| No Issue Found | — | Core cluster escalation atomicity/idempotency/unique constraints/concurrency; cluster lifecycle transitions (OPEN→ACTIVE, escalation, close rules, follow-on); operations metrics core formulas and A6-03 invariance (MTTD selection aside from INT-04); A6-02/A6-03 application-level cross-enterprise scoping; A6-02 similar alerts regression; UI core flows and i18n |

**Overall verdict:** The A6-03 Alert Clustering & Cluster-to-Case Escalation implementation is functionally integrable with A6-02 and A6-01: escalation is atomic/idempotent, cluster lifecycle transitions are sound, and **A6-03 does not alter A6-01 Operations metrics formulas, does not double count, and does not introduce regression in A6-02 similar alerts**. One HIGH confirmed bug (INT-01: rule edit after cluster creation allows mixed-criteria membership with stale cluster explainability) and one MEDIUM confirmed security-hygiene bug (INT-02: raw exception/SQL parameters exposed in escalation failure audit/UI) should be fixed before relying on cluster explainability in production or widening deployment. No critical issue; no data corruption found in normal API flows; production DB unchanged and does not yet contain the five A6-03 tables (will be created on first startup).

## 2. Module results

| Module | Result | Summary |
| --- | --- | --- |
| **Module 04** — Similar Alert / Graph / Cluster Rules / Cluster Intelligence / Explainability / Lifecycle | **Needs fix (1 HIGH, 1 LOW confirmed bugs; 2 medium/low risks; 2 medium/low improvements; 1 design note)** | INT-01 HIGH mixed rule criteria after rule edit; INT-07 dry-run total/skipped semantics; INT-03 N+1 in evaluate/backfill/dry-run; INT-08 list/detail in-memory paging; INT-05 no Alert↔Cluster cross-navigation; INT-14 UI polish; INT-11 similarity vs cluster semantics; INT-02 (escalation payload) shared with Module 06. Core lifecycle and escalation trigger verified. |
| **Module 06** — Case lifecycle / escalation / association / snapshot / audit / idempotency / rollback / concurrency | **Pass for core flow; 1 MEDIUM confirmed bug + low design notes** | All 15 escalation checks passed for atomicity, single case per cluster/case, idempotency replay, 409 conflicts, active-case guard, rollback on partial failures, FAILED audit retention, safe retry under concurrency (two threads → one case), no external side effects, response matches DB. INT-02 raw exception exposure in FAILED attempt `failure_reason` (medium). INT-12 rejected attempts not audited (low design). INT-10 alert/case resolution not synchronized (low design). INT-15 platform auth gap (medium, existing). |
| **Module 07** — A6-01 Operations Intelligence after A6-03 | **Pass with 1 MEDIUM potential risk (pre-existing A6-01) + 2 low design notes** | Metrics unchanged by cluster evaluation/escalation except expected primary-alert lifecycle status via existing case creation. No double counting: cluster/case rows never counted; cluster escalation not counted as resolution. INT-04 MTTD lacks entity filter on linked event lookup (medium potential risk; reproduces only with malformed/cross-entity links). INT-09 Escalation Rate covers alert-level escalation only (low design/decision). INT-10 alert vs case resolution divergence (low design). INT-06 deep-link/refresh (frontend). |

## 3. What was verified as No Issue Found (positive evidence)

- **Escalation transaction:** `cases.create_case(..., commit=False)` + association + COMPLETED attempt + cluster `ESCALATED` in one commit; rollback on any exception; FAILED attempt retained; partial-failure test shows zero cases and unchanged alert/cluster; retry same key succeeds; unique constraints `(cluster_id)` and `(case_id)` enforced; concurrent test two threads → exactly one case/escalation/completed attempt; no external side effects/LLM/Agent 5 calls.
- **Idempotency/conflict:** same key replay returns original case (200, no new rows); different/missing key → 409 with existing case id; no extra rows.
- **Lifecycle:** OPEN→ACTIVE on ≥2 members; OPEN/ACTIVE→ESCALATED on escalation; OPEN/ACTIVE→CLOSED; ESCALATED→CLOSED only when linked case COMPLETED/CANCELLED; CLOSED terminal; no ESCALATED→ACTIVE; frozen clusters not modified by later evaluation; new matching alert after ESCALATED/CLOSED creates follow-on cluster with correct `previous_cluster_id`; no duplicate memberships; unique `(alert_id, rule_id)` prevents cross-cluster membership within a rule.
- **Data consistency:** similarity and clustering use the same validated same-enterprise references (`similarity.existing_reference_ids`); clustering grouping is deterministic (UTC epoch-aligned bucket from alert created_at); cluster rule snapshot complete at creation; missing alerts reported rather than fabricated; no orphan through APIs.
- **Operations metrics:** MTTD uses earliest valid linked event time, missing/invalid/future/duplicate handling verified; MTTR/acknowledgement durations per alert; FPR proxy definition and missing/invalid classification; Escalation Rate distinct alerts; rolling 24h UTC window; lifecycle current status counts; data quality/coverage disjoint. Repro confirms cluster evaluation changes nothing; cluster escalation changes only primary alert lifecycle status via existing case creation.
- **Frontend:** p19 73/73, p18 64/64, p16 78/78, p17 109/109, p15 115/115, p14 66/66; tsc clean; build success; intel tests 8/8; core loading/error/empty states, double-click protection, stale-refresh, i18n, responsive verified. No frontend source modified.
- **Open source:** reference/adaptation only (IRIS concepts ADAPT, OpenCTI CONCEPT, durable_rules/openNPL/Riskfolio SKIP); no new dependency/integration; deliberate divergences documented.

## 4. Findings catalog (full fields)

Each issue lists: Issue ID, Severity, Category, Affected Module, Affected File, Function/API, Reproduction Steps, Actual Behaviour, Expected Behaviour, Evidence, Root Cause, Suggested Fix, Regression Risk.

---

### INT-01 — Rule change after cluster creation allows mixed-criteria membership and stale explainability

- **Issue ID:** INT-01
- **Severity:** HIGH
- **Category:** Confirmed Bug
- **Affected Module:** Module 04 — Alert Clustering / Cluster Intelligence / Explainability (`clustering.py`)
- **Affected File:** `backend/app/agents/agent6/services/clustering.py` (L322-354 `update_cluster_rule`; L356-368 `_rule_snapshot`; L510-520 `dedupe_key_for`; L783-962 `_evaluate`, esp. L848-857 cluster lookup and L899-911 membership reason; L1130-1177 `_build_explainability`). API: `PATCH /api/agent6/cluster-rules/{rule_id}`, `POST /api/agent6/entities/{entity_id}/clusters/evaluate`, `GET /api/agent6/clusters/{cluster_id}` (explainability).
- **Reproduction Steps:**
  1. Isolated temp DB: create rule v1 `group_by=["event_id"]`, `severity_filter=[]`; alerts r1, r2 (MEDIUM) with same event in same UTC window; run cluster evaluate → cluster C created with snapshot v1.
  2. `PATCH` rule: name v2, `severity_filter=["HIGH"]`.
  3. Add alert r3 (HIGH) same event/window; run evaluate again.
  4. Inspect cluster C, memberships, explainability.
- **Actual Behaviour:** r3 joins the **same** cluster C (`second_eval_created: []`, `second_added: 1`). Cluster `rule_name`/`rule_snapshot`/explainability still report v1/empty filter; r3 membership reason reports v2/`["HIGH"]`; explainability pulls cluster-level matched rule from first membership/snapshot while later member reason uses current rule.
- **Expected Behaviour:** A cluster created with snapshot v1 must either not accept alerts that match only the changed v2 criteria, or carry per-member/versioned rule snapshots so every member's inclusion is fully and consistently explained; cluster explainability must not mix versions silently. (Per documented semantics "Changes affect future evaluations; existing clusters keep their rule snapshot".)
- **Evidence:** `Temp/agent5_audit/audit_repro_temp.py` output:
  `first_eval_created: ['a6cluster-c177433c2d'] second_eval_created: [] second_added: 1`; `cluster.rule_name: Audit rule v1 | snapshot.name: Audit rule v1 | snapshot.severity_filter: []`; `members: [('r1','MEDIUM','Audit rule v1',[]), ('r2','MEDIUM','Audit rule v1',[]), ('r3','HIGH','Audit rule v2',['HIGH'])]`; `explainability.matched_rule.severity_filter: [] | explainability.memberships reasons: [('r1', [], 'Audit rule v1'), ('r2', [], 'Audit rule v1'), ('r3', ['HIGH'], 'Audit rule v2')]`.
- **Root Cause:** Cluster identity/lookup uses only entity/rule_id/group values/UTC bucket (`dedupe_key_for` L510-520; active-cluster query L848-857); no comparison of current rule config with `cluster.rule_snapshot`. Membership reason (L899-911) persists the current rule object; `_build_explainability` combines creation snapshot with `memberships[0].reason` (L1132-1145). Rule snapshot is captured only at cluster creation (L877).
- **Suggested Fix:** Include canonical rule-config fingerprint/version in cluster identity or compare against cluster snapshot before joining; on mismatch create follow-on cluster with new snapshot (and `previous_cluster_id`) or skip with reason `RULE_CHANGED`; persist per-membership full rule snapshot/version; make explainability explicitly expose per-member/cluster snapshot versions. Add tests first (rule edit + new match; idempotent re-evaluation; historical clusters). No destructive migration; optional additive version column.
- **Regression Risk:** Medium — changes cluster join identity semantics; must keep dedupe stability for unedited rules, existing 16 cluster tests and p19 73/73 green.

---

### INT-02 — Raw exception/SQL/bound parameters exposed in escalation failure audit and UI

- **Issue ID:** INT-02
- **Severity:** MEDIUM
- **Category:** Confirmed Bug (information exposure)
- **Affected Module:** Module 06 (cluster escalation) + Module 04 cluster intelligence display
- **Affected File:** `backend/app/agents/agent6/services/cluster_escalation.py` L142-164 (`_record_failed_attempt`, L157 message), L337-348 (`except IntegrityError`), L349-355; readers `clustering.py` L705-722 `latest_attempt_dict`; APIs `GET /api/agent6/clusters/{id}/escalation`, `/clusters/{id}/escalations`, `/clusters/{id}/case`, `/cases/{case_id}/clusters`; frontend `ClusterIntelligencePanel.tsx` (`a6-cluster-last-failure`), `CasesPage.tsx` audit trail.
- **Reproduction Steps:**
  1. In isolated temp DB monkeypatch `cases.create_case` to raise `IntegrityError("INSERT INTO a6_investigation_cases (secret_column) VALUES (?)", ("secret-value-123",), Exception("db-orig"))`.
  2. Call `cluster_escalation.escalate_cluster` (service/API) for an OPEN cluster.
  3. Read returned error and stored FAILED `A6AlertClusterEscalationAttempt.failure_reason` via escalation status/history API.
- **Actual Behaviour:** Escalation raises safe `ClusterEscalationFailure` (503), but FAILED attempt persists `IntegrityError: ... [SQL: INSERT INTO a6_investigation_cases (secret_column) VALUES (?)] [parameters: ('secret-value-123',)] ...`; returned/exposed audit payload and UI show raw SQL text, column names, and bound values. Broad `except IntegrityError` treats any integrity error as retryable concurrency conflict.
- **Expected Behaviour:** API/audit/UI expose only a safe failure code/message without SQL text, schema, or parameter values; full exception logged server-side; integrity errors classified as concurrency conflict only when expected uniqueness constraint is involved.
- **Evidence:** `Temp/agent5_audit/audit_repro3_temp.py` output:
  `escalate raised: ClusterEscalationFailure ...`; `attempt outcome: FAILED`; `failure_reason ...: IntegrityError: (builtins.Exception) db-orig [SQL: INSERT INTO a6_investigation_cases (secret_column) VALUES (?)] [parameters: ('secret-value-123',)] (Background on this error at: https://sqlalche.me/e/21/gkpj)`.
- **Root Cause:** `failure_reason=f"{type(exc).__name__}: {str(exc)[:1800]}"` (L157) stores raw `str(exc)`; payload readers pass it through; no sanitization layer; broad IntegrityError catch (L337).
- **Suggested Fix:** Map exceptions to safe codes/messages for `failure_reason`/API, log full traceback server-side only; sanitize `details`; narrow IntegrityError identification to expected unique constraints/generic retryable message; add test asserting no SQL/parameters in exposed payload; update any E2E text assertions only if exact text asserted.
- **Regression Risk:** Low — audit row shape unchanged, text becomes safe generic; sanitized retry/concurrency tests unchanged.

---

### INT-03 — N+1 query pattern and synchronous latency in cluster evaluation / backfill / dry-run

- **Issue ID:** INT-03
- **Severity:** MEDIUM
- **Category:** Potential Risk (performance/scalability)
- **Affected Module:** Module 04 — Cluster evaluation/backfill/dry-run
- **Affected File:** `backend/app/agents/agent6/services/clustering.py`: `_evaluate` L783-962 (membership query L824-834, active cluster L848-857, frozen L860-869, membership count L926-935), `backfill_rule` L1002, `dry_run_rule` L1044-1124 (L1077, L1099).
- **Reproduction Steps:** `python -I Temp/agent5_audit/audit_perf_temp.py` with 500 alerts × 4 rules (25 events) on isolated temp SQLite; count SQL statements via engine event hook and time `evaluate_clusters`, `backfill_rule`, `dry_run_rule`.
- **Actual Behaviour:** First evaluation 500×4 = **10,188 SQL statements**, **3602.6 ms**, 590 clusters/2000 memberships; re-evaluation 2,007 statements/1044.0 ms; backfill 500×1 = 2,188 statements/926.0 ms. Synchronous HTTP request; grows linearly with alerts × rules × clusters.
- **Expected Behaviour:** Query count should scale with rules/clusters/memberships, not per alert-rule (or evaluation/backfill should run in bounded batches/background with explicit limits). Current small data is acceptable, large volumes risk worker blocking.
- **Evidence:** `audit_perf_temp.py` output table (see PERFORMANCE_AUDIT.md §1.2); ~5.09 queries per alert-rule first run.
- **Root Cause:** Each `_evaluate` alert×rule loop performs separate ORM queries for existing membership, active cluster, prior cluster, membership count; cluster creation flushes per hit; dry-run/backfill reuse the same pattern.
- **Suggested Fix:** Prefetch maps for entity/rule set (membership by alert+rule, active/frozen clusters by dedupe key, counts per cluster), batch inserts/flushes, reuse in `dry_run_rule`; stagger large backfill / cap body; add query-count test and large-dataset smoke.
- **Regression Risk:** Medium — must preserve unique constraints, OPEN→ACTIVE transition, follow-on previous_cluster_id, idempotent skip, concurrency fallback; cover with existing tests + new query-count/bulk tests.

---

### INT-04 — MTTD includes linked events from another enterprise (missing entity filter)

- **Issue ID:** INT-04
- **Severity:** MEDIUM
- **Category:** Potential Risk (pre-existing A6-01 logic; data accuracy)
- **Affected Module:** Module 07 — Operations Intelligence (A6-01)
- **Affected File:** `backend/app/agents/agent6/services/operations.py` `load_linked_event_times` L182-194, `compute_mttd` L197-229, `_mttd_metric` L296-308; read by `GET /api/agent6/overview`.
- **Reproduction Steps:** Isolated temp DB: enterprise E-MINE alert `m-x` created at T, `linked_event_ids=["ev-foreign"]`; event `ev-foreign` belongs to E-OTHER with event_time T−6h; run `build_operations` / `/overview` for E-MINE (see `Temp/agent5_audit/audit_repro2_temp.py`).
- **Actual Behaviour:** MTTD metric reported `6.0` hours, status `OK`, valid=1, missing=0 — the foreign-enterprise event's timestamp was used.
- **Expected Behaviour:** Only events belonging to the alert's enterprise should contribute; cross-entity/missing references count as missing (or invalid) per A6-01 rules; consistent with A6-02/A6-03 entity-scoped reference validation.
- **Evidence:** `audit_repro2_temp.py` output: `mttd: 6.0 status: OK valid: 1 missing: 0`; `operations.py` L191 `CorporateRiskEvent.event_id.in_(ids)` with no `entity_id` filter.
- **Root Cause:** `load_linked_event_times` returns `{event_id: event_time}` keyed only by IDs from alerts across the query scope; no entity predicate or per-alert entity match; SQLAlchemy models don't carry a relationship constraint for this lookup.
- **Suggested Fix:** Query `(event_id, entity_id, event_time)` and filter by alert entity in `compute_mttd` (map event→(entity,time), ignore mismatched); update tests for foreign-entity link. No schema change. Do in an approved A6-01 change to avoid mixing audit with code modification.
- **Regression Risk:** Low — only behavior for malformed/cross-entity links changes; normal same-entity alerts unaffected; all dashboard tests must stay green.

---

### INT-05 — No Alert ↔ Cluster cross-navigation or membership indication in Alert Detail Drawer

- **Issue ID:** INT-05
- **Severity:** MEDIUM
- **Category:** Improvement Opportunity (confirmed UX navigation gap)
- **Affected Module:** Module 04 frontend (Alert Detail / Similar Alerts / Cluster Intelligence)
- **Affected File:** `frontend/src/agents/agent6/components/AlertDetailDrawer.tsx`, `pages/PrioritisationPage.tsx`, `components/ClusterIntelligencePanel.tsx`, `services/agent6Api.ts`, `types/agent6.ts`, i18n; backend: no `GET /alerts/{id}/clusters` exists in `routes.py`.
- **Reproduction Steps:** Browser audit `Temp/agent5_audit/audit_frontend_path.py` against isolated temp environment: A) on Alerts tab open an alert drawer containing Similar Alerts; B) in Cluster Intelligence open a cluster detail, click a member alert, inspect drawer; close drawer.
- **Actual Behaviour:** A: Similar section present (`True`), cluster elements in drawer = **0** (the word "cluster" present only from seeded alert title). B: member drawer contains cluster id = **False**, cluster elements = 0; closing returns to cluster detail (`True`). No link/indicator from alert to its cluster(s).
- **Expected Behaviour:** Alert drawer (and/or Similar area) shows cluster membership chips (cluster id, rule name, status) that navigate to cluster detail; when opened from cluster detail, shows origin cluster context/back navigation.
- **Evidence:** `audit_frontend_path.py` outputs A/B; `AlertDetailDrawer.tsx` has no cluster API/import.
- **Root Cause:** Cluster Intelligence added as a separate Prioritisation sub-tab; no read API from alert → clusters; `onOpenAlert` passes only alert id; drawer not extended in A6-03.
- **Suggested Fix:** Add read-only entity-scoped `GET /api/agent6/alerts/{alert_id}/clusters` (memberships join cluster/rule; summary fields) + `agent6Api` method; render chips/links in `AlertDetailDrawer`; pass `originClusterId` from cluster member clicks (or navigate via workspace callback/subtab state); i18n keys; backend + Playwright tests.
- **Regression Risk:** Low — additive read endpoint and UI; existing p18/p19 suites must remain green.

---

### INT-06 — Deep link / refresh / state persistence loses case, cluster, subtab, filters; refresh returns to Main Dashboard

- **Issue ID:** INT-06
- **Severity:** MEDIUM
- **Category:** Design Limitation
- **Affected Module:** Agent 6 Workspace / navigation shared by Modules 04, 06, 07
- **Affected File:** `frontend/src/agents/agent6/Agent6Workspace.tsx` L33-55 (`initialModule`, `initialEntity`, `writeUrl` only `a6`/`a6_entity`), L67-76, L101-123 (`setModule`, `selectEntity`, `openCase`); `frontend/src/App.tsx` (workspace view state not URL-persisted); `PrioritisationPage.tsx` sub-tabs; `ClusterIntelligencePanel.tsx` selected cluster/filters; `ClusterRulesPanel.tsx`; `CasesPage.tsx` `focusCaseId`.
- **Reproduction Steps:** Browser audit C/D/E against isolated temp environment: C) open/create case from cluster escalation → observe URL → reload → observe view → re-enter Agent 6 via bubble; D) open cluster detail → observe URL → reload → re-enter; E) in Cluster Intelligence set filter → switch to Rules sub-tab → switch back.
- **Actual Behaviour:** C: URL `/?a6=cases&a6_entity=HYPOTHETICAL-IMPACT-DEMO` (no case id); reload → workspace absent (`False`), Main Dashboard; re-enter → module `cases` restored, case detail focus `False`, cases table shown. D: cluster detail URL has no cluster id; reload → Main Dashboard; re-enter → `prioritisation` restored, cluster panel/detail `False`, alerts table. E: filtered rows 1 → after subtab round-trip rows 0, search `None` (state reset).
- **Expected Behaviour:** URL should represent view/subtab/selected cluster/case/filters (or at least workspace view + selected detail); refresh restores the view; back/forward works.
- **Evidence:** `audit_frontend_path.py` C/D/E outputs; source lines above; `Agent6Workspace` conditional page mount L209-215 unmounts inactive pages.
- **Root Cause:** Only module and entity are written to URL; view state lives in component-local state; workspace-open state in App shell not persisted; conditional mounting resets page state on module/subtab switch.
- **Suggested Fix:** URL-sync view params (`a6_view`, `a6_subtab`, `a6_cluster`, `a6_case`, optional filters) and restore on mount; persist Agent 6 workspace open state/deep link; keep pages mounted or lift state; handle popstate. Frontend + App shell coordination; no backend change.
- **Regression Risk:** Low–Medium — shared navigation logic; verify p14-p19 all green.

---

### INT-07 — Dry-run preview reports truncated `total_matched` as if total were complete; no truncated flag

- **Issue ID:** INT-07
- **Severity:** LOW
- **Category:** Confirmed Bug (preview semantics)
- **Affected Module:** Module 04 — Cluster Rules dry-run
- **Affected File:** `backend/app/agents/agent6/services/clustering.py` `dry_run_rule` L1044-1124 (early break L1106, `total_matched=len(matched_ids)` L1116); API `POST /api/agent6/cluster-rules/{rule_id}/dry-run`; frontend `ClusterRulesPanel.tsx`.
- **Reproduction Steps:** Isolated temp DB with 5 alerts matching a rule at a chosen `limit=2`; call `dry_run_rule` / dry-run API (`Temp/agent5_audit/audit_repro2_temp.py`).
- **Actual Behaviour:** Response `total_matched: 2`, matched IDs only first two (`dr-0`, `dr-1`), `skipped: []`, no `truncated` key — although 5 alerts match; the loop breaks after limit reached (L1106).
- **Expected Behaviour:** Preview should truthfully report total matches (5) and/or clearly mark output truncated with total scanned; skipped analysis should be complete or labeled partial.
- **Evidence:** `audit_repro2_temp.py` dry-run output `total_matched: 2`, matched ids `dr-0, dr-1`, skipped `[]`, no `truncated` key; source L1106/L1116.
- **Root Cause:** Early stop designed to bound preview groups, but same early-stopped count is returned as `total_matched` and no truncation metadata is included.
- **Suggested Fix:** Scan all matching alerts for true `total_matched`/`skipped` (bounded by entity alerts) while limiting preview groups; or keep early stop and add `truncated: true` + `total_scanned`, ensuring existing field names not silently misrepresented. Add tests with limit < matches.
- **Regression Risk:** Low — preview endpoint only; update backend test expectations as behavior change approved; UI displays accurate count.

---

### INT-08 — In-memory filtering/pagination in cluster list; full candidate scan in similar alerts

- **Issue ID:** INT-08
- **Severity:** LOW
- **Category:** Potential Risk (scalability)
- **Affected Module:** Module 04 — Cluster list / Similar alerts
- **Affected File:** `backend/app/agents/agent6/services/clustering.py` `list_clusters` L1291; `backend/app/agents/agent6/services/similarity.py` `similar_alerts` L531.
- **Reproduction Steps:** `audit_perf_temp.py`: 590 clusters list page 50; 500 same-entity candidate alerts similar limit 50.
- **Actual Behaviour:** List loads all clusters + memberships/alerts/escalations/cases then filters/sorts/paginates in Python (p50 86.23 / p95 141.93 / p99 146.83 ms, 6 queries). Similar alerts loads all same-entity candidates and evaluates each pair (p50 30.31 / p95 35.77 / p99 75.34 ms, 6 queries, truncated true, 51 nodes/119 edges).
- **Expected Behaviour:** Acceptable at current volumes; should scale via SQL filtering/pagination and candidate prefilter/cap as data grows.
- **Evidence:** `audit_perf_temp.py` timing table; source L1291-…, L531-….
- **Root Cause:** Python-side aggregation/pagination; full candidate scan for pairwise similarity.
- **Suggested Fix:** Move entity/status/rule/date filters + sort + count/limit to SQL for `list_clusters`, load only page rows; for similar alerts consider indexed prefilter by shared reference or explicit candidate cap (retain truncated indicator); add perf guard test.
- **Regression Risk:** Low–Medium (pagination semantics/list response accuracy); cover existing list tests + Playwright.

---

### INT-09 — Escalation Rate excludes cluster-to-case escalations (definition scope)

- **Issue ID:** INT-09
- **Severity:** LOW
- **Category:** Design Limitation / Product Decision
- **Affected Module:** Module 07 — Operations Intelligence (A6-01) / Module 04 escalation
- **Affected File:** `backend/app/agents/agent6/services/operations.py` `compute_escalation` L365-370, `_escalation_metric` L373-383; `A6Alert.escalation_level`; `cluster_escalation.py` L329-331.
- **Reproduction Steps:** `audit_repro_temp.py`: alert escalation_level 0 → cluster evaluate → cluster escalate (case created, cluster ESCALATED) → read `/overview` escalation_rate before/after.
- **Actual Behaviour:** Escalation Rate stays `0.0` before and after cluster escalation; only `A6Alert.escalation_level > 0` (set by existing alert escalation endpoint) counts. No duplicate counting (disjoint sets).
- **Expected Behaviour:** Existing metric definition must remain stable (alert-level escalation); cluster escalations are a distinct workflow and should either be documented as excluded or surfaced via a new additive metric if product requires.
- **Evidence:** `audit_repro_temp.py` metrics after escalation; `operations.py` L365-383; `cluster_escalation.py` never calls `alerts.escalate_alert`/doesn't increment escalation_level.
- **Root Cause:** A6-01 metric predates cluster escalation and is based solely on alert field; A6-03 deliberately reuses existing case creation without mass-mutating alert escalation fields.
- **Suggested Fix:** Document definition explicitly in A6-01 docs/UI ("Escalation Rate = alert-level escalation; cluster escalations tracked via cluster status/case association"). Optional additive metric `cluster_escalation_rate` in future approved change; no silent redefinition.
- **Regression Risk:** Low (documentation); additive metric later low.

---

### INT-10 — Alert resolution vs case outcome / cluster status not synchronized

- **Issue ID:** INT-10
- **Severity:** LOW
- **Category:** Design Limitation
- **Affected Module:** Module 06 + Module 07 (alert lifecycle, case outcome, cluster status)
- **Affected File:** `backend/app/agents/agent6/services/cases.py` (update/record_outcome do not update alerts); `alerts.py` `transition_alert`; `operations.py` FPR L337-345/MTTR L311-321; `clustering.close_cluster` L1506-1540.
- **Reproduction Steps:** `audit_repro_temp.py`: after cluster escalation to OPEN case, RESOLVE primary alert with `resolution_outcome="NO_MATERIAL_IMPACT"`; compare `/overview` and cluster/case.
- **Actual Behaviour:** Alert RESOLVED; MTTR `9.67` h, FPR `100.0`, lifecycle RESOLVED 1; cluster remains `ESCALATED`, case remains `OPEN` outcome None. Symmetrically completing/cancelling a case does not resolve alerts or close clusters (cluster close allowed only after case completed/cancelled, manual action).
- **Expected Behaviour:** Current design treats alert lifecycle and case/cluster lifecycle as separate records; metrics are alert-record based (FPR proxy explicitly uses alert resolution outcome). Product must decide whether/when cross-updates should occur; if not, behavior should be clearly documented.
- **Evidence:** `audit_repro_temp.py` output; `cases.py` record_outcome; `operations.py` FPR; `close_cluster`.
- **Root Cause:** Existing Module 06 semantics (case is a separate investigation record; only primary alert status transitions on case creation); A6-03 does not add automatic sync to avoid hidden metric changes and unauthorized mutation.
- **Suggested Fix:** Document the divergence and metric basis; if product wants synchronization, design a separate approved change (e.g., explicit option to resolve remaining selected alerts / derive alert outcome from case outcome; possibly cluster auto-close when case completed) with audit trail and tests for MTTD/MTTR/FPR/lifecycle. No auto-sync without approval.
- **Regression Risk:** Low for documentation; Medium if future sync implemented (metrics/state changes).

---

### INT-11 — Similarity (shared reference intersection) vs Clustering (exact full group-field list) semantic difference

- **Issue ID:** INT-11
- **Severity:** LOW
- **Category:** Design Limitation
- **Affected Module:** Module 04 — Similar Alerts vs Cluster Grouping
- **Affected File:** `backend/app/agents/agent6/services/similarity.py` `evaluate_pair` L255-389, `existing_reference_ids` L166-220; `clustering.py` `alert_field_values` L441, `group_key_for` L500, `dedupe_key_for` L510.
- **Reproduction Steps:** `audit_repro_temp.py` similarity vs cluster block: s1 linked events `["ev-sem1","ev-sem2"]`, s2 `["ev-sem1"]`, both events same entity, same trigger rule; call `similar_alerts(s1)` and evaluate a rule `group_by=["event_id"]`.
- **Actual Behaviour:** Similarity: s2 `STRONG` similar via `EVENT_MATCH`, `SAME_TRIGGER_RULE`, `SAME_ENTERPRISE`. Clusters: two separate singleton clusters (`event_id=ev-sem1` for s2, `event_id=ev-sem1,ev-sem2` for s1); 2 memberships. "Similar" does not imply "same cluster"; cluster graph edges are membership-only.
- **Expected Behaviour:** Both semantics are explicit design choices; users should understand their difference (documentation/help), or a future rule `match_mode` could support any-shared-reference grouping if product requires.
- **Evidence:** `audit_repro_temp.py` output above; source refs.
- **Root Cause:** Similarity matches intersection of validated reference sets; clustering groups by exact full sorted value list per configured field; trigger-rule equality is a similarity signal only, not a default cluster group field.
- **Suggested Fix:** Clarify in UI/help/docs; optional future `match_mode: ANY_SHARED_REFERENCE` for cluster rules (separate feature); no immediate code change required.
- **Regression Risk:** Low (docs); future match mode Medium if added.

---

### INT-12 — Rejected/conflict escalation attempts are not recorded in escalation audit

- **Issue ID:** INT-12
- **Severity:** LOW
- **Category:** Design Limitation
- **Affected Module:** Module 06 — Escalation audit
- **Affected File:** `backend/app/agents/agent6/services/cluster_escalation.py` pre-checks L214-256 (before `try` L289), attempts only in L308-328 (COMPLETED) / L142-164 (FAILED).
- **Reproduction Steps:** Live API/p19 F11: call escalate again with different idempotency key (already escalated, 409) or with invalid selection/blank reason (422) or active-case conflict (409); check `A6AlertClusterEscalationAttempt` count before/after.
- **Actual Behaviour:** 422 validation, 409 active-case conflict and 409 already-escalated different/missing-key fast-path do not add an attempt row; only transactional COMPLETED/FAILED attempts are logged (p19 F11 no extra row; code L214-256 precedes try).
- **Expected Behaviour:** If audit policy requires every rejected escalation request to be traceable, append a safe `REJECTED`/`CONFLICT` attempt (actor/reason/code); otherwise explicitly document that audit covers transactional attempts only.
- **Evidence:** Source lines above; p19 F11 attempt count unchanged; ESCALATION_AUDIT §3.
- **Root Cause:** Pre-transaction validation/conflict checks raise before the try block; `_record_failed_attempt` called only from exception handlers L337-355.
- **Suggested Fix:** Product/audit-policy decision; if required add append-only rejected/conflict attempt logging with sanitized reason (couple with INT-02 sanitization) and dedupe to avoid spam; otherwise document limitation. Tests for counts.
- **Regression Risk:** Low for docs; Low–Medium for new audit rows (p19 count assertions may need updates).

---

### INT-13 — New cluster tables lack foreign keys; no migration framework; first production start creates schema; rollback is file restore

- **Issue ID:** INT-13
- **Severity:** LOW
- **Category:** Design Limitation / Deployment Risk
- **Affected Module:** Database / deployment for Agent 6 A6-03 tables
- **Affected File:** `backend/app/agents/agent6/models.py` (5 cluster models), `backend/app/main.py` L18-35 (`Base.metadata.create_all` L20), `backend/app/shared/core/database.py`; production DB file.
- **Reproduction Steps:** `audit_db_temp.py`: fresh temp DB `create_all`; inspect `PRAGMA foreign_key_list` on 5 tables, `PRAGMA foreign_keys`, `journal_mode`; simulate pre-existing minimal `a6_alert_clusters` then `create_all`; read-only list `a6_%` tables from production SQLite + hash.
- **Actual Behaviour:** 5 tables created with columns/indexes/unique constraints; **no foreign keys** on any; `PRAGMA foreign_keys=0`; journal mode `delete`; second `create_all` idempotent; partial pre-existing `a6_alert_clusters` not altered (other 4 created). Production DB currently has 9 existing `a6_%` tables and **no cluster tables**; hash `017df9e695452062` (4,104,192 bytes) unchanged. First startup with new code will CREATE the 5 tables; requires write permission; rollback is restore backup (or manual drop of additive tables, losing cluster data).
- **Expected Behaviour:** Deployment runbook should state backup before first start, verify tables/indexes post-start, rollback steps, permission requirement, and known absence of FK/migration protections; long-term consider migration framework and FKs/cleanup.
- **Evidence:** `audit_db_temp.py` output; `main.py` L20; prod table list/hash.
- **Root Cause:** Project uses `create_all` without Alembic; models don't declare ForeignKey constraints; SQLite default FK off; additive tables auto-created at startup.
- **Suggested Fix:** Add deployment runbook/docs note (backup, verify script, rollback = restore backup; additive drop possible); future Alembic/schema version and optional FKs/cleanup; no schema change now. No production DB modification.
- **Regression Risk:** Low (docs/ops); future migration/FK work Medium.

---

### INT-14 — Frontend time-format/status-label/predecessor-link polish

- **Issue ID:** INT-14
- **Severity:** LOW
- **Category:** Improvement Opportunity
- **Affected Module:** Module 04/06 frontend (Cluster panels/Cases page)
- **Affected File:** `frontend/src/agents/agent6/pages/CasesPage.tsx`, `components/ClusterIntelligencePanel.tsx`, i18n dictionaries.
- **Reproduction Steps:** Source inspection / UI: compare timestamps shown in Cluster Detail vs Cases Page cluster section; view cluster status chip text; view `previous_cluster_id` on follow-on cluster.
- **Actual Behaviour:** Cluster Detail uses `fmtUtc` with UTC label; CasesPage cluster section uses `fmtDateTime` local without UTC label; status chips render verbose "Cluster status ACTIVE"-style keys; `previous_cluster_id` is plain text not clickable.
- **Expected Behaviour:** Consistent labelled time display/tooltip, concise status chips, clickable predecessor link.
- **Evidence:** Source grep/visual; p19 screenshots.
- **Root Cause:** Different helper reused (`fmtDateTime` vs `fmtUtc`); i18n key phrasing; no link handler for previous cluster.
- **Suggested Fix:** Use one labelled time formatter or add UTC/local label+tooltip; adjust i18n status label; make `previous_cluster_id` a link to open predecessor detail; update snapshots/tests.
- **Regression Risk:** Low (UI text/format only).

---

### INT-15 — No authentication/authorization on Agent 6 APIs (existing platform-wide gap)

- **Issue ID:** INT-15
- **Severity:** MEDIUM
- **Category:** Potential Risk (existing platform architecture, external dependency)
- **Affected Module:** Platform-wide; inherited by Agent 6 Modules 04/06/07 endpoints (incl. new A6-03 cluster/escalation/close routes)
- **Affected File:** `backend/app/main.py` router registration; `backend/app/agents/agent6/routes.py` (no auth dependency on any route); frontend calls APIs without credentials.
- **Reproduction Steps:** Source inspection of router dependencies / route signatures; call any `/api/agent6/...` endpoint directly (e.g., cluster detail/escalate/close) without any credentials — returns data/mutates if ID known.
- **Actual Behaviour:** All Agent 6 APIs are unauthenticated/unauthorized; enterprise isolation is implemented only as query scoping (`entity_id` filters), not access control; guessed IDs readable/mutable by any caller able to reach the server.
- **Expected Behaviour:** Per deployment security requirements, API should authenticate callers and authorize enterprise/role access (especially escalation/close/case mutations). Not introduced by A6-03; applies to all existing Agent 6 and Agent 5 endpoints.
- **Evidence:** Route definitions have no auth dependencies; no auth middleware in `main.py`; existing architecture; ESCALATION_AUDIT §5.
- **Root Cause:** Project runs as local single-user/internal demo without an identity layer; no auth framework configured.
- **Suggested Fix:** Separate platform-level security design: identity/authN, authZ per enterprise/role, audit of actor (existing actor fields can carry identity once auth exists), protect mutation routes; do not ad-hoc patch only A6-03. Document as prerequisite before multi-tenant/internet exposure. Out of A6-04 scope.
- **Regression Risk:** Not applicable now (no change); future auth integration High/cross-cutting if done globally.

---

## 5. Audit deliverables index (all under `docs/agent6/integration_audit/`)

| # | File | Content |
| --- | --- | --- |
| 1 | `AUDIT_EXECUTIVE_SUMMARY.md` | This document — overall result, findings catalog, answers |
| 2 | `ARCHITECTURE_MAP.md` | Actual call graph, 12 connection evidence rows, service read/write responsibilities |
| 3 | `DATA_CONSISTENCY_AUDIT.md` | 10 requested checks, constraints, INT-01 repro, INT-11 semantic diff, edge notes |
| 4 | `CLUSTER_LIFECYCLE_AUDIT.md` | State transition table, requested checks, evidence, INT-01/10/13/06 notes |
| 5 | `ESCALATION_AUDIT.md` | 15-point escalation matrix, idempotency/concurrency/rollback evidence, INT-02/12/15 |
| 6 | `OPERATIONS_METRICS_AUDIT.md` | Formula/source/boundary/impact/no-duplicate/recommendation per metric; INT-04/09/10; invariance repro |
| 7 | `FRONTEND_AUDIT.md` | UI integration paths, INT-05/06/14, state/i18n/responsive checks |
| 8 | `PERFORMANCE_AUDIT.md` | Benchmark environment/datasets/results, INT-03/08 |
| 9 | `DATABASE_DEPLOYMENT_AUDIT.md` | 5-table schema/constraints, PRAGMA/startup/prod state, INT-13 |
| 10 | `OPEN_SOURCE_REVIEW.md` | IRIS/OpenCTI source comparison, deliberate divergences, no new deps |
| 11 | `SKILLS_USAGE_REPORT.md` | Skills available/unavailable, honest invoked status |
| 12 | `TEST_REPORT.md` | Backend/frontend/Playwright commands and results, historical baseline failures |
| 13 | `RECOMMENDED_FIX_PLAN.md` | Prioritized proposal waves (not executed), tests, approval gates |

## 6. Tests run (summary)

- Backend Agent 6 focused: **52 passed** (49.29s).
- Backend full: **2 failed, 240 passed** — failures are historical baseline (`tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`), not caused by A6-03; not fixed/modified.
- Frontend: `tsc --noEmit` clean; `npm run build` success (~16.72s, existing chunk-size notice only); `node --test` intel 8/8.
- Playwright (Temp scripts, unmodified): p19 **73/73**, p18 **64/64**, p16 **78/78**, p17 **109/109**, p15 **115/115**, p14 **66/66**.
- Temp audit repro/benchmark/schema/frontend-path scripts executed with results recorded in respective docs.

## 7. Scope compliance statement

- READ-ONLY: no product source, existing tests, business logic, DB structure/production data, API contract, docs history, or config was modified; no files deleted/renamed; no dependencies installed; no `.env`/env files read or modified.
- Only new files created: 13 audit docs under `docs/agent6/integration_audit/` and temporary scripts/artifacts under `C:\Users\yingm\AppData\Local\Temp\agent5_audit\` (allowed Temp area). Frontend build/typecheck wrote build artifacts only (no source changes).
- Agent 1–5, Orchestrator, Main Dashboard, Agent 6 Modules 01/02/03/05, shared systems and `transaction_fraud_v1` untouched; Agent 5 sources read-only only; production DB hash verified unchanged `017df9e695452062`, temporary verify DB deleted, no server left running.
- No findings were fixed; awaiting human approval before any code/schema/test changes.
