# Agent 5 / CURisk — Phase 12 Autonomous Orchestrator & Human-in-the-Loop

Goal: turn the existing Agents 1–6 (Phase 11 granular pipeline) into a goal-driven system with
task planning, dynamic scheduling, autonomous follow-up investigation, human review pause/resume,
risk case management, an execution trace and dashboard integration.

## 1. Open-source orchestrator research & decision (Stage 1)

| Candidate | License | Model | Fit / why not adopted |
|---|---|---|---|
| **LangGraph** (langchain-ai/langgraph) | MIT | Stateful graph, checkpointing, native human-in-the-loop interrupts | Strong fit conceptually; adds LangChain/LangGraph runtime + checkpointer stack, our agents are plain Python functions and state is already persisted in SQLAlchemy tables; heavy for one new agent |
| **CrewAI** | MIT | Role/task/crew abstraction | Fast to prototype but in-memory state by default, HITL needs custom code, no durable checkpointing |
| **AutoGen** (microsoft/autogen) | MIT | Conversational multi-agent | In maintenance mode; Microsoft points new users to Microsoft Agent Framework; conversational loop is not needed for deterministic agent calls |
| **Temporal** | MIT (server/SDK) | Durable workflow execution engine | Production-grade durability, but requires a separate server + worker infrastructure; complements rather than replaces an orchestrator |
| **Lightweight custom orchestrator (chosen)** | in-repo | Rule-based planner + deterministic executor + SQLAlchemy-persisted task/step/review/case state | No new dependency; reuses the existing FastAPI/SQLAlchemy stack and the granular `agent1_collect … agent6_alert` functions; human pause/resume is just a persisted task state; easy to audit |

Decision: custom orchestrator (`backend/app/services/orchestrator/`), deterministic code for
planning/execution/scoring; no LLM is required (and none is used in the Phase 12 flow).
No new Python or npm dependency was added in Phase 12. Licenses above were cross-checked against
2026 third-party comparisons (Kestra, AgDex, futureagi, Scrimba) — verify the LICENSE file in each
repo if exact legal wording is needed.

## 2. Orchestrator Agent (Stage 2)

`app/services/orchestrator/planner.py` — natural-language goal → task type → plan.

| Task type | Trigger keywords (examples) | Plan actions |
|---|---|---|
| Company Monitoring | default / "monitor" | collect → match → detect → verify → assess → alert |
| Corporate Risk Investigation | "investigate", "risk", 调查/风险 | collect → match → detect → verify → assess → alert |
| Regulatory & Legal Investigation | "regulatory", "legal", "lawsuit", 监管/法律/诉讼 | collect → match → detect → verify → assess → alert |
| Recent Risk Changes | "recent", "change", "trend", 最近/变化 | assess → alert |
| Evidence Verification | "evidence", "verify", 证据/核验 | verify_existing → assess → alert |
| Full Corporate Intelligence Report | "full", "report", "intelligence", 报告/全景 | collect → match → detect → verify → assess → alert (+ final report) |

Each plan step carries `agent`, `action`, `reason`. The executor (`executor.py`) does **not** run a
fixed sequence: after every step it evaluates the actual result (`_decide_followups`) and decides
whether to trigger a follow-up, pause for a human, or skip the rest:

| After | Condition | Decision |
|---|---|---|
| Agent 1 collect | some sources error | continues with the remaining sources (partial success); all failed → task `failed` |
| Agent 2 match | only `needs_review` matches | **pause** task → `waiting_review`, create `entity_match` review, skip remaining plan steps (recorded as `skipped`) |
| Agent 3 detect | 0 events | later steps still run (assessment reflects existing data) |
| Agent 4 verify | contradicted evidence | create `evidence_conflict` review (does not block) |
| Agent 4 verify | verified event in high-risk dimension (legal / financial / cyber) | create `important_event` review |
| Agent 5 assess | score increased vs previous snapshot | `triggered_next = true` (risk change) |
| Agent 6 alert | alerts created | `triggered_next = true`; HIGH-priority alerts → `high_risk_alert` review → **pause** |
| After plan (logical) | events exist but no verified/partially_supported evidence | autonomous remediation loop: re-collect from available sources and re-run match/detect/verify/assess, max 2 rounds and within the 12-call budget |

Task statuses: `planned` → `running` → `completed` | `waiting_review` → (resume) `completed` | `failed`.
Budget: `MAX_AGENT_CALLS = 12`, `MAX_ROUNDS = 2` (stored on the task row).

## 3. Autonomous investigation loop (Stage 3)

| Situation | Handling |
|---|---|
| uncertain entity | Agent 2 returns `needs_review` → task pauses, `entity_match` review; on resume the confirmed documents are fed to Agent 3 |
| insufficient evidence | contradicted/unsupported events → bounded remediation rounds re-collect from available sources (other RSS feeds are already tried in the same round) |
| contradiction | Agent 4 marks `contradicted`; `evidence_conflict` review is raised for a human |
| new events | Agent 3 events feed Agent 5 assessment (provisional dimension scores, engine unchanged) |
| major risk change | Agent 5 previous-vs-current snapshot delta sets `triggered_next`; Agent 6 rule `score_increase` evaluates thresholds |
| source failure | Agent 1 isolates per-source errors (`partial` / `failed`); remaining sources continue; `sources` list in trace/report shows status per source |
| human decision | `more_evidence_requested` → resume runs another collection cycle; `confirmed` on entity match → documents become `matched`; `confirmed` on high-risk alert → alert becomes `pending`, case is created; `rejected`/`irrelevant` → entity doc `unmatched`, alert `closed`, no case |
| pause / resume | persisted `OrchestrationTask.status = waiting_review`; `POST /tasks/{id}/resume` returns 409 while any review of the task is still `pending` |

Failure recovery: each agent call is wrapped in try/except; an exception rolls back the session,
records a `failed` `ExecutionStep` and the task continues/finishes without fabricating results.

## 4. Human Review Center (Stage 4)

`HumanReview` rows: `review_id, task_id, entity_id, review_type, ref_id, title, detail, status, notes, created_at, resolved_at`.
Types: `entity_match`, `evidence_conflict`, `important_event`, `high_risk_alert`.
Actions (PATCH `/api/orchestrator/reviews/{id}`): `confirmed`, `rejected`, `more_evidence_requested`, `irrelevant` (+ optional notes).
Decisions are recorded with reviewer notes and resolved time, and change later flow as described in §3.

Frontend: **Human Review Center** tab — pending counters per type, status/type filters,
4 action buttons, notes field, and a "Resume task" button when all reviews of a `waiting_review` task are resolved.

## 5. Case management (Stage 5)

`RiskCase`: `case_id, entity_id, title, risk_category, priority, status, owner, triggering_event_ids, evidence_ids, alert_ids, assessment_id, notes, resolution, created_at, updated_at`.
Statuses: `open`, `in_progress`, `pending_review`, `resolved`, `closed`.
Creation: from real Agent 6 alerts (`create_case_from_alerts`), linked to alert / event / evidence / assessment.
High-priority alerts are created only **after** the `high_risk_alert` review is confirmed (deferred while pending).
Frontend: **Risk Cases** tab — status filter, priority, links, notes timeline, and editing of status / owner / note / resolution.

## 6. Execution trace (Stage 6)

`ExecutionStep`: `task_id, step_index, agent, action, reason, input_summary, output_summary, status, duration_ms, data_sources, triggered_next, needs_human, created_at`.

- Every step is written **after the real agent call** with the measured duration and the actual output summary.
- Plan steps that were not executed (paused / budget) are stored explicitly with `status = skipped`.
- `reason` is deterministic planner/executor text; no AI narrative is mixed into the trace.
- The AI explanation module (Agent 5 `explain`) is separate and never writes to trace or scores.

## 7. Dashboard integration (Stage 7)

Main Dashboard (`src/pages/MainDashboard.tsx`) adds an **Investigation Control** section driven by `GET /api/orchestrator/overview`:
- Active Investigations, Pending Human Reviews, Open Risk Cases, Investigation Success Rate (KPI tiles)
- Agent Execution Status (latest recorded call per agent: action, status, time, duration)
- Recent Alerts, Recent Investigations
- "Open Orchestrator →" button

New `OrchestratorWorkspace` (`src/pages/orchestrator/OrchestratorWorkspace.tsx`) with 4 tabs:
1. **Orchestrator** — KPI cards, new investigation form (goal + existing target or new company name, example goals), investigation list, and task detail: plan checklist, agent call relation chain, real execution trace table, reviews for the task, final intelligence report (executive summary, key findings, evidence basis, risk assessment, alerts, cases, sources consulted, recommended actions, limitations), "Resume investigation" button.
2. **Human Review Center** — see §4.
3. **Risk Cases** — see §5.
4. **Execution Trace** — all recorded steps across tasks.

## 8. API (all additive; corporate risk contract v1.0.0 untouched)

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/orchestrator/tasks` | `{goal, company_name?, entity_id?}` → create target if needed, plan, execute |
| GET | `/api/orchestrator/tasks` | task list with summaries |
| GET | `/api/orchestrator/tasks/{task_id}` | plan + steps + reviews + result + report |
| POST | `/api/orchestrator/tasks/{task_id}/resume` | resume after human review (409 if pending reviews) |
| GET | `/api/orchestrator/trace?task_id=` | execution trace |
| GET | `/api/orchestrator/reviews?status=&task_id=&review_type=` | review list |
| PATCH | `/api/orchestrator/reviews/{review_id}` | `{status, notes?}` |
| GET | `/api/orchestrator/cases?status=` | case list |
| PATCH | `/api/orchestrator/cases/{case_id}` | `{status?, owner?, note?, resolution?}` |
| GET | `/api/orchestrator/overview` | dashboard KPIs, agent status, recent alerts/tasks |

Tables: `orchestration_tasks`, `orchestration_steps`, `orchestration_reviews`, `risk_cases` (`app/models/orchestrator_entities.py`, created by existing `Base.metadata.create_all`).

Supporting change in `monitoring/pipeline.py`: `agent2_match(..., include_unmatched=True)` also re-scans
previously `unmatched` documents (with `entity_id IS NULL`) so a target added later can pick up documents
Agent 1 already collected. Phase 11 pipeline behaviour for existing targets is unchanged (incremental re-runs still fetch/match 0 new items).

## 9. Live end-to-end demo (real feeds, 2026-12-25/26)

Feeds: CNBC Business (30), MarketWatch Top Stories (10), PR Newswire (20) — all live; no mock data.

| Task | Goal | Type | Result |
|---|---|---|---|
| `task-52f64df95d` | "Produce a full corporate intelligence report for Applied Aerospace & Defense" | Full Corporate Intelligence Report | 3/3 sources ok, 0 new docs (incremental), risk 15.0 (from existing evidence), no new alerts, completed |
| `task-ae5e0fffec` | "Investigate the corporate risk of LKQ" (new target `mon-lkq`) | Corporate Risk Investigation | collect + match → 1 document matched by short name "LKQ" → `needs_review` → **paused** (`waiting_review`), remaining steps `skipped`; resume → 409 while pending; analyst **confirmed** → doc `matched`; resume → Agent 3: 2 events (lawsuit, regulatory investigation) → Agent 4: 2 evidence `partially_supported` (PR Newswire) → Agent 5: legal_regulatory_risk 30 → risk_score **30.0**, PENDING_APPROVAL, PARTIAL → Agent 6: 1 alert MEDIUM (custom rule ≥10) → **case-bff45aa6ff** created → final report |
| `task-b488659b82` | "Produce a full corporate intelligence report for ServiceNow" (auto-created target `mon-servicenow-inc`) | Full Corporate Intelligence Report | auto-matched (0.92), 2 events (lawsuit → legal, fraudulent transaction → transaction), 2 evidence `partially_supported`, risk 15.0, 2 alerts MEDIUM, **case-514fdd00af**, completed without a pause |
| `task-52e97d0e99` | "What are the recent risk changes for LKQ?" | Recent Risk Changes | plan = assess → alert only; risk 30.0 vs previous 30.0; 0 new alerts |
| `task-763a1c7d75` | "Investigate the corporate risk of GOF" (`mon-gof`, short name) | Corporate Risk Investigation | `needs_review` → **paused** → analyst confirmed → resume → lawsuit + fraudulent transaction, risk 15.0, 2 alerts MEDIUM, **case-c361d39ac0**; report shows merged findings (no stale placeholder) |

Overview after the runs: 5 tasks completed, 0 failed, success rate 100%, 2 reviews recorded, 3 open cases, 6 agents with recorded last execution.
Screenshots (`C:\Users\yingm\AppData\Local\Temp\agent5_audit`): `p12_main.png`, `p12_orchestrator.png`, `p12_task_detail.png`, `p12_reviews.png`, `p12_cases.png`, `p12_trace.png`.

Notes from the live runs: the high-risk alert review, evidence-conflict review, important-event review and the
remediation loop require verified events / contradictions that the current live feeds did not produce for
the chosen companies; they are covered by the offline pipeline tests and the orchestrator tests below.

## 10. Tests

- `backend/tests/test_orchestrator.py` — **8 passed**
  (goal classification & plans; full investigation pause on high-risk alert → confirm → resume → case → report → overview; entity-match pause → confirm → resume; insufficient-evidence remediation round; all-sources-failed → failed task; recent-risk-changes & evidence-verification task types; new target matches unmatched backlog; validation errors).
- Phase 11 `tests/test_monitoring.py` — 9 passed after refactor.
- Full backend suite: **136 passed, 2 failed** — the 2 failures are the pre-existing `transaction_fraud_v1` tests (`test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`), untouched by Phase 12.
- Frontend `npm run build`: passed. `node --test tests/intel.test.mjs`: 8 passed.
- Playwright (Edge, headless) walkthrough of main dashboard + 4 orchestrator tabs: all rendered; console error only the pre-existing favicon 404.

## 11. Truthfulness & constraints

- No mock data in the Phase 12 flow: every step reads/writes real DB rows produced by Agents 1–6 from live RSS feeds.
- `risk_level` remains `PENDING_APPROVAL`; monitoring-derived dimension scores remain PROVISIONAL (report limitations state both).
- `transaction_fraud_v1`, the corporate risk contract v1.0.0, Pydantic schemas, scoring formula and evidence confidence rules are unchanged; `main.py` received one additive `include_router(orchestrator_router)` line.
- `.env` was never read or modified. `feedparser` was added to `backend/requirements.txt` (installed since Phase 11).
