# Agent 6 — Impact & Alert Agent

> Objective: **Corporate Risk → Banking Impact → Exposure Analysis → Prioritised Alert → Recommended Action → Human Investigation → Resolution Tracking.**

Agent 6 answers: *given that a company has a particular risk (Agent 5's authoritative corporate risk result), what does that risk mean for the bank, its credit exposure, customer relationships and business operations?*

Agent 6 is an independent agent. It **consumes Agent 5 read-only** (Risk Score, Risk Level, Dimension Scores, Evidence Confidence, Risk Events, Assessment Snapshot, Evidence References) and **never overwrites or recalculates** those results. Agent 6 maintains its own records: banking relationship / exposure inputs, impact assessments, exposure scenarios, alert rules, alerts & lifecycle history, recommended actions (stored on the impact assessment), and investigation cases.

---

## 1. Architecture

| Layer | Location |
|---|---|
| ORM models (9 tables) | `backend/app/agents/agent6/models.py` |
| Domain services | `backend/app/agents/agent6/services/` — `core.py` (Module 1 + Agent 5 input reader), `impact.py` (Modules 2 & 5), `scenarios.py` (Module 3), `alerts.py` (Module 4 + alert lifecycle), `cases.py` (Module 6), `dashboard.py` (Module 7), `demo.py` (HYPOTHETICAL demo seed) |
| Request schemas | `backend/app/agents/agent6/schemas.py` |
| REST API | `backend/app/agents/agent6/routes.py` — prefix `/api/agent6`, registered in `backend/app/main.py` |
| Tests | `backend/tests/test_agent6.py` (8 business-flow tests) |
| Frontend workspace | `frontend/src/agents/agent6/` (7 modules), `frontend/src/agents/agent6/services/agent6Api.ts`, `frontend/src/agents/agent6/types/agent6.ts` |
| Routing | `frontend/src/App.tsx` (`view === 'agent6'`), `frontend/src/data/agents.ts` (Agent 6 bubble → `agent6`) |

No existing Agent 5 tables, Agent 5 API contract, Agent 5 risk engine / evidence confidence logic, monitoring pipeline, orchestrator or `transaction_fraud_v1` records are modified. The only integration points touched are `main.py` (router include), `App.tsx` (workspace route) and `data/agents.ts` (Agent 6 bubble target).

### Tables

| Table | Model | Purpose |
|---|---|---|
| `a6_banking_relationships` | `A6BankingRelationship` | Banking relationship profile per entity (RM, segment, industry, monitoring objective, business context, related parties) |
| `a6_credit_facilities` | `A6CreditFacility` | Credit facilities / limits, outstanding, maturity, repayment schedule, collateral, guarantees |
| `a6_transaction_relationships` | `A6TransactionRelationship` | Payments / settlement / trade-finance relationships & criticality |
| `a6_impact_assessments` | `A6ImpactAssessment` | Agent 6 impact assessment: Agent 5 reference copy, inputs basis, findings, assumptions, gaps, recommended actions, exposure summary |
| `a6_exposure_scenarios` | `A6ExposureScenario` | Scenario parameters + result (exposure mapping, potentially affected exposure, estimated loss, sensitivity, concentration) |
| `a6_alert_rules` | `A6AlertRule` | Deterministic alert trigger rules (6 default rules, thresholds / enabled editable) |
| `a6_alerts` | `A6Alert` | Prioritised alerts: severity, priority, urgency, dedup key, correlation group, trigger rules, signals, exposure at risk, links, escalation, lifecycle timestamps, resolution fields |
| `a6_alert_events` | `A6AlertEvent` | Alert lifecycle history (created, acknowledged, investigation started, action required, resolved, closed, reopened, escalated, case escalated / outcome) |
| `a6_investigation_cases` | `A6InvestigationCase` | Investigation tasks: assignment, checklist, notes, evidence references, SLA / due date, escalation, outcome |

Recorded banking data (`a6_banking_relationships`, `a6_credit_facilities`, `a6_transaction_relationships`) is **Agent 6 recorded input** — there is no upstream core-banking feed. When data is not recorded, the UI and API report it as *Not recorded / Not available* with explicit data gaps; Agent 6 never invents credit limits, outstanding balances, guarantees, collateral values or customer relationships. Records created for `HYPOTHETICAL-*` entities are flagged `data_source = HYPOTHETICAL`.

---

## 2. Modules

### 01 Banking Relationship & Exposure Intelligence (`core.py`, `RelationshipExposurePage.tsx`)
- Relationship profile, credit facilities, transaction relationships (create / update / delete).
- Recorded exposure totals (single-currency only; multi-currency is reported per currency and **not summed** without FX rates).
- Derived: undrawn, collateral + guarantee coverage ratio, unsecured outstanding estimate, nearest maturity, next repayment — all labelled DERIVED.
- Exposure data availability & completeness: 8 checks (`relationship_profile`, `credit_facilities`, `outstanding_amounts`, `credit_limits`, `maturity_dates`, `repayment_schedule`, `collateral_or_guarantee`, `transaction_relationships`) with `RECORDED` / `PARTIAL` / `NOT_RECORDED` and a completeness score `(recorded + 0.5 × partial) / 8`, plus explicit data gaps.

### 02 Banking Impact Assessment (`impact.py`, `ImpactAssessmentPage.tsx`)
- Requires an Agent 5 assessment snapshot; without one the API returns **422** ("No Agent 5 assessment snapshot exists…") — nothing is fabricated.
- Eight findings, each with level, confidence, time horizon, tier, rationale, linked evidence/events/snapshot/facilities, assumptions and data gaps:
  `CREDIT_IMPACT`, `REPAYMENT_RISK`, `BANKING_RELATIONSHIP_IMPACT`, `TRANSACTION_IMPACT`, `COLLATERAL_AND_GUARANTEE_IMPACT`, `REGULATORY_COMPLIANCE_IMPACT`, `DIRECT_IMPACT`, `INDIRECT_IMPACT` (tier `INFERRED` with explicit assumptions).
- Rules (methodology `AGENT6_IMPACT_RULES_V1`): level from dimension score bands (≥70 CRITICAL, ≥50 HIGH, ≥30 MEDIUM, else LOW); collateral coverage ≥ 1.0 reduces one step, < 0.5 increases one step; HIGH transaction criticality bumps transaction impact; time horizon from nearest maturity / next repayment (≤90d / ≤365d) or horizon bands; confidence = `0.6 × Agent 5 evidence confidence + 0.4 × exposure data completeness` (HIGH ≥ 0.65, MEDIUM ≥ 0.4, else LOW).
- Banking-impact findings are `UNKNOWN` with explicit data gaps when banking / exposure data is unavailable.
- Overall level = highest applicable finding; horizon = shortest among top-level findings. Stored with the Agent 5 reference copy (`authority_note`: Agent 5 remains authoritative).
- Every finding references the Agent 5 snapshot and evidence tier (`OBSERVED` / `DERIVED` / `INFERRED`).

### 03 Exposure & Scenario Analysis (`scenarios.py`, `ScenarioAnalysisPage.tsx`)
- Exposure mapping per active facility: facility type → mapped dimensions (term loan / revolver / working capital → financial, legal, operational; trade finance / LC adds transaction; guarantee → financial, legal, reputation).
- Three clearly separated layers:
  - **Actual outstanding exposure** — `RECORDED` facility data.
  - **Potentially affected exposure** — `DERIVED`: outstanding × affected fraction for facilities whose max mapped dimension score ≥ threshold.
  - **Estimated loss** — `ASSUMPTION_BASED` and calculated **only** when a `loss_rate` input is supplied (`potentially affected exposure × loss_rate`); otherwise `NOT_CALCULATED`. Agent 6 never infers loss rates.
- Sensitivity analysis across dimension thresholds; score-shock comparison labelled `HYPOTHETICAL_SENSITIVITY_ASSUMPTION` (never alters Agent 5 snapshots); concentration (top facility share, HHI); multi-currency per-currency breakdown; data gaps; scenario comparison and delete.

### 04 Risk Prioritisation & Early Warning (`alerts.py`, `PrioritisationPage.tsx`, `AlertDetailDrawer.tsx`)
- Six default deterministic rules: `IMPACT_LEVEL`, `EXPOSURE_AT_RISK` (default threshold 1,000,000), `DIMENSION_THRESHOLD` (default 70), `MATURITY_SOON` (default 30 days), `EVIDENCE_CONFIDENCE_GAP` (default 0.4), `IMPACT_LEVEL_INCREASE`. Rules can be enabled / disabled and thresholds edited (affect future evaluations only).
- `POST /entities/{id}/alerts/evaluate`: uses the latest impact assessment (or `impact_id`), exposure at risk = explicit scenario → latest scenario → recorded outstanding exposure; deduplicates against **open** alerts by `dedup_key`; correlates open alerts of an entity in one correlation group (`corr-<entity_id>`); returns rules evaluated, created alerts, skipped duplicates, early-warning signals.
- Priority & severity are **Agent 6 classifications independent of Agent 5's Risk Score and Risk Level** (`AGENT6_ALERT_RULES_V1`): priority score = weighted average of impact level (0.30), Agent 5 risk score as one input (0.20), exposure at risk vs 2× threshold (0.20), urgency (0.15), evidence confidence (0.15) with weights renormalised over available components; P1 ≥ 75, P2 ≥ 60, P3 ≥ 40, else P4. Severity modifiers: exposure ≥ 2× threshold and/or SHORT_TERM horizon with impact ≥ MEDIUM (capped at CRITICAL). Full component breakdown stored on each alert.
- Early-warning signals: `DIMENSION_SCORE_HIGH`, `DIMENSION_SCORE_APPROACHING`, `FACILITY_MATURITY_SOON`, `HIGH_IMPACT_LOW_EVIDENCE_CONFIDENCE`, `RISK_SCORE_INCREASE`.
- Derived escalation requirements: `CRITICAL_UNRESOLVED_24H`, `HIGH_PRIORITY_UNRESOLVED_48H`, `CASE_OVERDUE`; manual escalation endpoint increments `escalation_level`.
- Alert lifecycle (`_TRANSITIONS`): `NEW → ACKNOWLEDGED → INVESTIGATION_IN_PROGRESS → ACTION_REQUIRED → RESOLVED → CLOSED`, `REOPEN` from RESOLVED/CLOSED (requires note; increments `reopened_count`), resolve requires resolution summary + optional outcome. Invalid transitions → 409; missing note/summary → 422. Every action recorded in `a6_alert_events`.
- Alert detail drawer shows trigger rules, early warning signals, priority breakdown, linked events / evidence / facilities, recommended actions, lifecycle actions, escalation, case creation, history and related alerts.

### 05 Action Intelligence & Recommendations (`impact.py: build_recommended_actions`, `ActionsPage.tsx`)
- Action categories: `CREDIT_REVIEW`, `REPAYMENT_EXPOSURE_REVIEW`, `RELATIONSHIP_MANAGER_GUIDANCE`, `ENHANCED_MONITORING`, `COLLATERAL_REVIEW`, `ESCALATION`, `GENERAL` (data gaps).
- Each action: priority, title, description, supporting rationale, owner role, suggested deadline in days + date, linked findings and evidence, `advisory_only = true` and explicit autonomy note.
- **Agent 6 never autonomously executes credit decisions, freezes funds or modifies lending facilities.** Recommendations are advisory inputs for a human officer.

### 06 Investigation & Case Management (`cases.py`, `CasesPage.tsx`)
- Case created from an alert (one active case per alert; duplicate active → 409). Auto-transitions the alert to `INVESTIGATION_IN_PROGRESS` when applicable.
- Assignment (responsible officer), SLA days by priority (P1 1d, P2 3d, P3 7d, P4 14d) or explicit due date; derived `is_overdue` / `sla_status` (`OVERDUE` / `DUE_SOON` / `ON_TRACK` / `CLOSED`).
- Checklist (5 default items), investigation notes (NOTE / STATUS / ESCALATION / OUTCOME), evidence collection: same-entity `EVENT` / `EVIDENCE` / `SNAPSHOT` / `FACILITY` references (`OBSERVED`) or `EXTERNAL` with mandatory note (`EXTERNAL_REFERENCE`); duplicates rejected (409), other-entity references rejected (422).
- Escalation and outcome recording (`CONFIRMED_IMPACT`, `NO_MATERIAL_IMPACT`, `PARTIALLY_CONFIRMED`, `ESCALATED`, `OTHER`). Outcome completes the case except `ESCALATED` (stays escalated/open). Completed / cancelled cases cannot be reopened.
- Traceability: company, alert, impact assessment, Agent 5 snapshot, linked event / evidence / facility IDs.

### 07 Alert Lifecycle & Impact Dashboard (`dashboard.py`, `DashboardPage.tsx`)
- Scope: all entities or the selected entity.
- KPIs from stored records: alerts total / open / escalation required, impact assessments, DERIVED average acknowledgement & resolution hours, open cases, overdue investigation tasks.
- Alert lifecycle counts by status; open alerts by severity & priority; Alert Inbox (opens alert detail drawer); Resolution Records; investigation status counts + Overdue Investigation Tasks; Exposure by Priority / Customer / Industry (customer exposure at risk = largest recorded alert exposure at risk — never summed across alerts; each customer counted once under its highest open-alert priority; industry grouped by recorded industry + currency, unclassified when not recorded); Impact Overview; recent lifecycle events; `data_basis` note.
- Empty state is explicit; all-zero KPIs come from the API and are not fabricated.

---

## 3. Data nature labels

| Label | Meaning |
|---|---|
| `OBSERVED` | Recorded data: Agent 5 snapshot/events/evidence, recorded facilities, relationships |
| `DERIVED` | Deterministic calculation from recorded data (coverage, undrawn, potentially affected exposure, priority score, response times, exposure at risk) |
| `INFERRED` | Indirect-impact finding with explicit assumptions |
| `HYPOTHETICAL` | Demo entities (`HYPOTHETICAL-IMPACT-DEMO*`) and score-shock sensitivity assumptions; clearly labelled in UI & API |
| `MOCK` | Entity prefix `MOCK` (data nature helper) |

---

## 4. REST API (`/api/agent6`)

| Method & path | Module |
|---|---|
| `GET /overview?entity_id=` | 07 Dashboard |
| `GET /entities` | Entity overview list |
| `GET /entities/{id}/relationship`, `PUT /entities/{id}/relationship` | 01 |
| `POST /entities/{id}/facilities`, `PATCH /facilities/{fid}`, `DELETE /facilities/{fid}` | 01 |
| `POST /entities/{id}/transactions`, `DELETE /transactions/{rid}` | 01 |
| `POST /entities/{id}/impact-assessments`, `GET /impact-assessments?entity_id=`, `GET /impact-assessments/{iid}` | 02 |
| `POST /entities/{id}/scenarios`, `GET /entities/{id}/scenarios`, `POST /entities/{id}/scenarios/sensitivity`, `GET /scenarios/{sid}`, `DELETE /scenarios/{sid}` | 03 |
| `GET /alert-rules`, `PATCH /alert-rules/{rid}`, `POST /entities/{id}/alerts/evaluate` | 04 |
| `GET /alerts`, `GET /alerts/{aid}`, `GET /alerts/{aid}/history`, `POST /alerts/{aid}/transitions`, `POST /alerts/{aid}/escalate` | 04 / 07 |
| `POST /alerts/{aid}/cases`, `GET /cases`, `GET /cases/{cid}`, `PATCH /cases/{cid}`, `POST /cases/{cid}/checklist/{item}`, `POST /cases/{cid}/notes`, `POST /cases/{cid}/evidence`, `POST /cases/{cid}/escalate`, `POST /cases/{cid}/outcome` | 06 |
| `POST /demo/hypothetical` | Idempotent HYPOTHETICAL demo seed |

Error mapping: `LookupError → 404`, `ValueError → 422`, `RuntimeError → 409`.

---

## 5. Frontend workspace

- Entry: Main Dashboard → Agent 6 “Impact & Alert” bubble (`view: 'agent6'`).
- `Agent6Workspace.tsx`: fixed sidebar with seven numbered modules (`a6-nav-relationship`, `a6-nav-impact`, `a6-nav-scenarios`, `a6-nav-prioritisation`, `a6-nav-actions`, `a6-nav-cases`, `a6-nav-dashboard`), selected-company card, sticky top bar with company selector, Refresh, “Seed HYPOTHETICAL demo” and Back. Deep links: `?a6=<module>&a6_entity=<entity_id>`; selected entity persisted in `localStorage` (`curisk.agent6.entity`).
- Alert detail drawer shared by Module 04 and Module 07.
- Responsive breakpoints at 1200 / 980 / 620 px; tables scroll inside `.rc-table-wrap`.

---

## 6. HYPOTHETICAL demo

`POST /api/agent6/demo/hypothetical` (idempotent) seeds two clearly labelled hypothetical entities:
- `HYPOTHETICAL-IMPACT-DEMO` — Aerospace & Defense; legal-regulatory events (lawsuit, regulatory investigation) + financial distress; dimension scores financial 66 / legal 78 / reputation 55 / operational 40 / transaction 30 / cyber 35 → Agent 5 risk score 50.67 `PENDING_APPROVAL`; recorded relationship, 2 facilities (term loan 10M limit / 8M outstanding maturing in 60d; revolver 3M / 1.5M) total outstanding 9.5M USD, collateral 2M, guarantee 0.5M; 2 transaction relationships.
- `HYPOTHETICAL-IMPACT-DEMO-2` — Retail & Consumer; operational disruption; low scores; 1 facility 0.5M outstanding → impact LOW.

Seeding creates only Agent 5 inputs + Agent 6 banking records — no impacts, alerts or cases; these appear when the user runs the workflow. All relationships/facilities/transaction rows carry `data_source = HYPOTHETICAL`.

Demo flow verified end-to-end (Playwright `p15_agent6_test.py`, **115/115 checks**): seed → Module 01 exposure (9.5M USD, 100 % completeness, add/delete facility, save profile) → Module 02 generate impact (CRITICAL, 8 findings, Agent 5 ref 50.67 `PENDING_APPROVAL` unchanged) → Module 03 base scenario (9.5M potentially affected, loss not calculated) + downside scenario with loss rate 0.2 (950,000 estimated loss) → Module 04 evaluate (3 alerts created; second evaluation deduplicates all 3; dimension alert full lifecycle NEW → ACKNOWLEDGED → INVESTIGATION_IN_PROGRESS → ACTION_REQUIRED → RESOLVED → CLOSED → REOPEN → RESOLVED with 8 history events; exposure alert escalated + case created) → Module 06 case checklist, notes, event + external evidence, duplicate rejection, outcome COMPLETED; second case with past due date derived OVERDUE → Module 05 advisory actions → Module 07 dashboard (alerts 3 / open 2, lifecycle counts, inbox, resolution records, overdue task, exposure by priority/customer/industry, impact overview, recent events) → deep link reload → 390 px responsive checks → Agent 5 snapshot unchanged; missing-data entity reports unavailable exposure.

Screenshots (in `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`): `a6_01_relationship.png`, `a6_02_impact.png`, `a6_03_scenarios.png`, `a6_04_drawer.png`, `a6_04_prioritisation.png`, `a6_05_actions.png`, `a6_06_cases.png`, `a6_06_case_overdue.png`, `a6_07_dashboard.png`, `a6_07_dashboard_mobile.png`.

---

## 7. Verification

| Check | Command | Result |
|---|---|---|
| Agent 6 backend tests | `python -m pytest tests/test_agent6.py -q` (from `backend`) | 8 passed |
| Full backend suite | `python -m pytest -q` | 196 passed, 2 pre-existing failures unrelated to Agent 6 (`tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score` — both in the legacy `transaction_fraud_v1` / mock-LLM area) |
| Frontend typecheck | `npx tsc --noEmit -p tsconfig.json` | clean |
| Frontend build | `npm run build` | built successfully |
| End-to-end Playwright | `python p15_agent6_test.py` | 115/115 checks passed |

Agent 6 backend test coverage (`tests/test_agent6.py`):
1. Missing banking data reported, never invented; impact without snapshot → 422; UNKNOWN findings + gaps; general-only action.
2. Exposure totals, undrawn, coverage, unsecured estimate, completeness PARTIAL/RECORDED transitions, validation 422/404, facility & transaction CRUD.
3. Impact findings levels/horizons/tiers/links/assumptions/gaps, recommended actions (advisory, deadlines, linked findings), Agent 5 reference, cross-entity validation, Agent 5 history unchanged.
4. Scenario three data layers, sensitivity, score-shock hypothetical comparison, loss only with supplied loss rate, validation, list/delete.
5. Scenarios with missing facilities, no Agent 5 snapshot, and multi-currency: exposure unavailable (not invented) + per-currency breakdown.
6. Alert rules seeding/patch, evaluation (6 rules incl. impact-level increase), dedup, correlation, priority breakdown independence, full lifecycle + validation, escalation, disabled rules skipped, filters.
7. Investigation cases: duplicate active 409, SLA defaults, checklist, notes, evidence validation (same-entity, duplicate 409, external note required), overdue derivation, escalation, outcomes (incl. ESCALATED keeps open), cancelled/completed restrictions, 404s.
8. Dashboard: empty database zeros + `empty` flag, demo seeding idempotency + HYPOTHETICAL labels, lifecycle/resolution derivatives, investigation overdue tasks, exposure by priority/customer/industry without double counting, entity-scoped overview, Agent 5 unchanged (read-only independence).

---

## 8. Honest limitations

- Banking relationship / facility / collateral / transaction data is **Agent 6 recorded input** (manually recorded via API / UI or the HYPOTHETICAL demo seed). No upstream core-banking or loan-system integration exists; when data is absent, analysis is unavailable by design.
- Impact levels, confidence and horizons are deterministic rule-based assessments (`AGENT6_IMPACT_RULES_V1`) — they are not statistical default-probability or EAD/LGD models; estimated loss is only a user-supplied loss-rate assumption applied to derived potentially affected exposure.
- Multi-currency exposure is never summed (no FX rates are recorded).
- Recommended actions are advisory; there is no workflow that executes credit decisions, freezes funds or modifies facilities.
- Alert deduplication is per `dedup_key` against open alerts only: once an alert is RESOLVED/CLOSED, a later evaluation with the same trigger subject can raise a new alert (intentional — a recurrence is a new signal).
- The Agent 6 workspace UI is English only (the Agent 5 global language switcher remains Agent 5-specific).
- Main Dashboard's Agent 6 runtime line still shows the legacy monitoring alert count from `/api/monitor/status`; it is not the Agent 6 alert inbox count.
- There is no authentication / role model in this project; `actor` / `assigned_to` fields are free-text operator labels recorded for traceability, not verified identities.
- Time-based derivatives (acknowledgement / resolution hours, overdue, escalation rules) use server UTC time at request time.
