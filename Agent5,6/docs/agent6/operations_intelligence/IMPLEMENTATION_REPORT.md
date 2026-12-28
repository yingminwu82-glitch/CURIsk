# A6-01 — Alert Lifecycle & Impact Dashboard: Implementation Report

**Project:** CURisk / FraudRadar-Agent5
**Target:** Agent 6 (Impact & Alert) → Module 07 (Alert Lifecycle & Impact Dashboard)
**Task:** A6-01 Operations Intelligence Upgrade
**Status:** Implemented and verified (A6-02 and later work were **not** started)

---

## 1. Scope and boundaries

Authorized areas touched:

- Backend: `backend/app/agents/agent6/` (new `services/operations.py`; extended
  `services/dashboard.py` and `routes.py`), Agent 6 tests (`backend/tests/test_agent6_dashboard.py`).
- Frontend: `frontend/src/agents/agent6/` only (`DashboardPage.tsx` upgraded in place, new
  `OperationsIntelligence.tsx` + `agent6-dashboard.css`, additive types/API params, Agent 6
  i18n dictionaries).
- Documentation: `docs/agent6/operations_intelligence/` (this report + 4 companion docs).

Not touched: Agent 1–4, Agent 5 (backend, frontend, models, services, agent 5 i18n, corporate
risk API contract), Orchestrator, Main Dashboard, `transaction_fraud_v1`, shared infrastructure
outside Agent 6, Agent 6 database schema (no migrations/new tables), other Agent 6 modules'
business logic, and **no `.env` file was read, displayed, copied, moved or modified**.
No new dependencies were installed.

---

## 2. What was implemented

### 2.1 Backend — read-only operational analytics (`services/operations.py`)

New module `backend/app/agents/agent6/services/operations.py` computes an additive `operations`
block for `GET /api/agent6/overview` from existing stored Agent 6 alerts plus a read-only lookup
of Agent 5 `CorporateRiskEvent.event_time`:

- **Time range engine** (`parse_range`, `Period`): `24h`, `7d`, `30d` (default), `90d`, `all`,
  `custom` (YYYY-MM-DD, inclusive UTC calendar days, ≤ 366 days); rolling relative ranges with
  equal-length preceding comparison periods; UTC everywhere; single `now` reference per request.
- **Population safeguards**: dedupe by `alert_id`; exclude invalid/missing `created_at` and
  future-dated alerts; report exclusion counts.
- **KPIs** (all with value/unit/status/numerator/denominator/valid/invalid/missing/eligible/
  coverage/period/calculated_at/basis/data_source):
  - MTTD (`mttd_hours`): `created_at − earliest linked Agent 5 event_time`; deterministic
    earliest-event selection; missing when no linked timestamp; negative invalid; mean over
    valid observations.
  - MTTR (`mttr_hours`): `resolved_at − created_at` over valid resolved alerts.
  - Average acknowledgement time (`avg_acknowledgement_hours`).
  - False Positive Rate (Proxy) (`false_positive_rate_proxy`): resolved alerts with
    `NO_MATERIAL_IMPACT` ÷ resolved alerts with valid resolution outcomes; explicitly flagged
    `proxy: true`; enum unchanged.
  - Escalation Rate (`escalation_rate`): distinct alerts with `escalation_level > 0` ÷ distinct
    eligible alerts.
  - Alerts Last 24 Hours (`alerts_last_24h`): rolling `[now−24h, now]` count, independent of the
    selected analysis period, follows entity scope only.
  - Null vs zero semantics: `NOT_AVAILABLE`, `INSUFFICIENT_DATA`, actual `0`/`0.00%` with `OK`;
    missing/invalid observations are never turned into zero.
- **Lifecycle analytics**: existing six Agent 6 statuses only, counts/percentages/total/open.
- **Trigger rule (alert category) distribution**: primary `trigger_rules[0].rule_type`, count
  and share.
- **Daily alert volume**: chronological UTC calendar-day buckets over the selected period,
  zero-filled, no double counting, capped at 366 days with `truncated` flag.
- **Duration distributions** (acknowledgement / resolution) over six fixed half-open buckets
  and **processing time by severity / alert category** with valid sample counts and null-safe
  averages (no causality claims).
- **Heatmap**: 7 (UTC weekday, Mon=0) × 24 (UTC hour) matrix with zero counts, max count, total
  and `sufficient_data`.
- **Data quality block**: per-metric valid/invalid/missing/eligible/coverage/numerator/
  denominator, fixed 80% low-coverage threshold, explanatory notes.
- **Deterministic insight rules** (`_build_insights`): volume change / no-baseline, MTTD/MTTR/
  acknowledgement mean changes, escalation/FPR rate changes, insufficient-comparison data,
  time concentration, low coverage, unavailable metrics. All carry
  `source: "STATISTICAL_RULE"`, `ai_generated: false`; `insights_meta.llm_used: false`; fixed
  documented thresholds (≥ 2 valid observations per period in both periods; ≥ 25% mean change;
  ≥ 10 percentage-point rate change; < 80% coverage). No LLM/provider is used or added.

`services/dashboard.py` now accepts optional `range_key`, `start_date`, `end_date`, `now`
(default `range_key="30d"`), always computes `operations` with a single `now`, and adds it to
the existing dashboard response **without changing any pre-existing key or value** (legacy
all-time `alerts.avg_resolution_hours` / `alerts.avg_acknowledgement_hours` remain unchanged).

`routes.py`: `GET /api/agent6/overview` accepts `range`, `start_date`, `end_date`; validation
errors map to HTTP 422 through the existing `_errors()` context. No new route, no DB schema
change, no writes.

### 2.2 Frontend — Module 07 dashboard upgrade

`DashboardPage.tsx` upgraded in place (existing page, navigation and legacy sections preserved)
with `OperationsIntelligence.tsx` rendered above the legacy dashboard blocks:

- Period toolbar (24h / 7d / 30d / 90d / all / custom) calling the real backend query via
  `agent6Api.overview(entityId, { range, startDate, endDate })`; previous data remains visible
  with `Updating…` while loading; errors use the existing `ErrorBox`.
- 5.1 Alert Operations Overview — six KPI cards with values/units/statuses/coverage/sample
  breakdown and expandable formula/data-source/period/counts/numerator-denominator/rolling-window
  detail + FPR proxy disclosure.
- 5.2 Alert Trend Intelligence — Recharts stacked daily volume by severity (actual data only),
  severity distribution chips, clickable date buckets/bar.
- 5.3 Alert Lifecycle Analytics — Recharts donut over existing statuses only + counts/percentages
  legend rows.
- 5.4 Operational Performance — acknowledgement/resolution duration distributions, by-severity
  and by-category processing time tables with sample counts, category distribution bars.
- 5.5 Alert Activity Heatmap — 7×24 UTC grid, zero cells blank with explicit `0 alert(s)`
  tooltip, legend, period, empty state.
- 5.6 Data Quality & Coverage — full metric sample/coverage table, FPR proxy explanation, basis
  notes.
- 5.7 Operational Intelligence Insights — deterministic insight list with kind chips, localized
  text from `code` + `params`, explicit "Statistical rule · not AI-generated" label, thresholds
  footer.
- Interactive drilldown panel fed by the existing alerts endpoint + client-side period/date/
  heat/category filtering; rows open the existing `AlertDetailDrawer`.
- Three languages (English / 简体中文 / 繁體中文) for all new text via 144 new keys in each
  Agent 6 dictionary, preserving `curisk_agent6_language` isolation (Agent 5 language key
  untouched). UTC-aware formatting for A6-01 timestamps (`fmtUtc`/`parseUtc`) so `(UTC)` labels
  are accurate regardless of browser timezone.
- Dark design system preserved; CSS scoped to `.a6-ops-*` in `agent6-dashboard.css`; no new
  dependencies; responsive collapse and horizontal heatmap scroll; existing legacy dashboard
  test hooks preserved.

### 2.3 Open-source research adaptation (IRIS inspiration)

Metrics and presentation concepts were **inspired by** the DFIR-IRIS research documented in
`docs/agent6/open_source_research/` and **independently re-implemented in Agent 6's own Python /
TypeScript code** (no IRIS code copied, imported or linked; IRIS backend LGPL-3.0 / frontend
AGPL-3.0 treated as research-only):

- IRIS `named_aggregations.py` concepts: MTTD, MTTR, false-positive-rate proxy, escalation-rate
  and rolling-window alert count → adapted into transparent, coverage-aware Agent 6 metric
  objects with explicit `OK` / `INSUFFICIENT_DATA` / `NOT_AVAILABLE` states and Agent 5
  read-only event-time linking (`_mttd_seconds`, `_mttr_seconds`, `_false_positive_rate`,
  `_escalation_rate`, `_alerts_window_count` were studied as concept sources only).
- IRIS `query_engine.py::_floor_datetime_to_bucket` concept: fixed UTC time bucketing → adapted
  to Agent 6 daily volume buckets and the 7×24 UTC activity heatmap.
- IRIS alert-cluster rules / cluster→case and alert similarity graph (the other top-ranked
  proposals in the research) were **not** implemented in A6-01; they remain deferred (A6-02+
  scope), and no cluster/case mutation logic was added.

---

## 3. Files changed

### Backend (Agent 6 + Agent 6 tests)

| Path | Change |
| --- | --- |
| `backend/app/agents/agent6/services/operations.py` | **New** — A6-01 metric/aggregation/insight engine |
| `backend/app/agents/agent6/services/dashboard.py` | Modified — optional range args; additive `operations` block; legacy keys unchanged |
| `backend/app/agents/agent6/routes.py` | Modified — `/overview` accepts `range`, `start_date`, `end_date` |
| `backend/tests/test_agent6_dashboard.py` | **New** — 12 focused A6-01 backend tests |

### Frontend (Agent 6 only)

| Path | Change |
| --- | --- |
| `frontend/src/agents/agent6/OperationsIntelligence.tsx` | **New** — sections 5.1–5.7, toolbar, drilldown |
| `frontend/src/agents/agent6/agent6-dashboard.css` | **New** — `.a6-ops-*` dark theme + responsive styles |
| `frontend/src/agents/agent6/DashboardPage.tsx` | Modified — range state, loader params, renders A6-01 above preserved legacy dashboard |
| `frontend/src/agents/agent6/types/agent6.ts` | Modified — additive A6-01 types (`A6Operations`, `A6OpsMetric`, …) |
| `frontend/src/agents/agent6/services/agent6Api.ts` | Modified — `overview` query params |
| `frontend/src/agents/agent6/i18n/zh-CN.ts` | Modified — 144 new A6-01 keys |
| `frontend/src/agents/agent6/i18n/zh-TW.ts` | Modified — 144 new A6-01 keys |

### Documentation

| Path | Change |
| --- | --- |
| `docs/agent6/operations_intelligence/IMPLEMENTATION_REPORT.md` | **New** — this report |
| `docs/agent6/operations_intelligence/METRIC_DEFINITIONS.md` | **New** — metric formulas, periods, statuses, insight thresholds, limitations |
| `docs/agent6/operations_intelligence/API_CHANGES.md` | **New** — query/response changes, compatibility, data-access safeguards |
| `docs/agent6/operations_intelligence/VISUALIZATION_REPORT.md` | **New** — sections, charts, interactions, i18n, states, accessibility |
| `docs/agent6/operations_intelligence/TEST_REPORT.md` | **New** — test commands, counts, pre-existing failures |

No other files were modified. No `.env` file was read or changed.

---

## 4. Known limitations

- Metric-layer limitations are listed in `METRIC_DEFINITIONS.md` §6 (MTTD depends on linked
  Agent 5 event timestamps; FPR is a proxy; MTTR excludes CLOSED alerts without `resolved_at`;
  rolling ranges produce partial UTC boundary days; fixed duration buckets without percentiles;
  UTC-only heatmap; comparison thresholds are descriptive, not significance tests; drilldown is
  capped by the existing alerts API `limit=200`).
- Legacy dashboard blocks (inbox, resolution records, exposure, impact) remain all-time and are
  not filtered by the new A6-01 period selector; only the A6-01 operations block is
  period-scoped (plus the rolling 24h KPI which is intentionally independent of the period).
- The A6-01 period selector is component-level state (not persisted in URL/localStorage); it
  survives language switches and refreshes of the same page but resets on full reload.
- No LLM narrative was added (existing LLM providers were not invoked for Module 07).

## 5. Deferred features (not implemented, not claimed complete)

- A6-02 and any subsequent task (e.g. alert similarity/correlation graph, cluster→case workflow,
  saved views/exports, percentile metrics, per-analyst operational breakdowns, non-UTC timezone
  selection, CSV/PNG export, pagination beyond 200 drilldown alerts).
- Optional AI-assisted narrative over computed metrics (would require an explicit approved LLM
  integration; not added in A6-01).
- Real-time auto-refresh/websocket updates for the operations block (Refresh button remains).

## 6. Protection confirmation

- Agent 1, 2, 3, 4: **not modified**.
- Agent 5 (backend, frontend, models, services, i18n, monitoring/claim modules, Corporate Risk
  API Contract v1.0.0): **not modified**; Agent 5 risk scores, risk levels, dimension scores,
  evidence confidence, assessment logic and DB records were **not changed**; the only Agent 5
  access is a read-only `SELECT` of `corporate_risk_events.event_time` for MTTD.
- Orchestrator: **not modified**.
- Main Dashboard: **not modified**.
- Shared infrastructure outside Agent 6 (`backend/app/shared/`, `backend/app/main.py`,
  `backend/app/api/`, `backend/app/models/`, `backend/app/services/`, frontend `src/shared/`,
  `src/pages/`, `src/data/`, etc.): **not modified**.
- `transaction_fraud_v1`: **not modified**.
- `.env`: **not read, displayed, copied, moved or modified** (no `.env` contents were accessed).
- Other Agent 6 modules' internal logic (impact, scenarios, alerts, cases, actions,
  prioritisation pages, etc.): **not modified**. Only Module 07's dashboard backend/frontend
  files and shared Agent 6 types/API/i18n dictionaries were extended additively.
- Database: no schema change, no new table/column/migration; the production database file
  (`backend/fraud_radar.db`) was not modified (SHA-256 prefix `017df9e695452062`, size
  4,104,192 bytes before and after; write-capable Playwright verification used a disposable
  copy `verify_fraud_radar.db`, deleted after runs).
