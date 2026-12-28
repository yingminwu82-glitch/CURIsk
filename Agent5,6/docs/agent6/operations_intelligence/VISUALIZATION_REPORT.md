# A6-01 — Visualization & Interaction Report

Target: Agent 6 → Module 07 (Alert Lifecycle & Impact Dashboard). The **existing**
`frontend/src/agents/agent6/DashboardPage.tsx` was upgraded in place; no second dashboard page
was created and the Agent 6 navigation / overall structure are unchanged.

## 1. Files

| File | Role |
| --- | --- |
| `frontend/src/agents/agent6/OperationsIntelligence.tsx` (new) | Renders sections 5.1–5.7 + period toolbar + drilldown; presentation/formatting only |
| `frontend/src/agents/agent6/agent6-dashboard.css` (new) | `.a6-ops-*` dark-theme layout, KPI cards, chart wrappers, heatmap grid, insight list, responsive rules |
| `frontend/src/agents/agent6/DashboardPage.tsx` (modified) | Adds analysis-period state (`30d` default; presets + custom dates), passes the range to `agent6Api.overview`, renders `OperationsIntelligence` above the preserved legacy dashboard blocks, opens the existing `AlertDetailDrawer` from drilldown rows |
| `frontend/src/agents/agent6/services/agent6Api.ts` (modified) | `overview(entityId?, { range, startDate, endDate })` adds the new query parameters |
| `frontend/src/agents/agent6/types/agent6.ts` (modified) | Types for the additive `operations` payload (`A6Operations`, `A6OpsMetric`, …) |
| `frontend/src/agents/agent6/i18n/zh-CN.ts`, `zh-TW.ts` (modified) | 144 new keys in each dictionary for all A6-01 text (plus existing keys for enum values/statuses) |

**No new dependencies** were installed. Charts use the already-present Recharts (`BarChart`,
`PieChart`, `ResponsiveContainer`, `Tooltip`, `Legend`, `CartesianGrid`, `XAxis`, `YAxis`) and
icons from the existing `lucide-react` dependency. Styling reuses the existing dark design
tokens/classes (`.a6-page`, `.rc-chip`, `.rc-btn`, `.rc-table`, `.panel.module-panel`,
`.a6-kpi-hint`, `.a6-block-title`, `.a6-chip-row`, `.empty-note`, `.error-box`).

## 2. Layout of the upgraded Module 07

Order inside `[data-testid=a6-page-dashboard]`:

1. Existing page header, scope toggle (`All entities` / `Selected entity`), Refresh.
2. Existing scope label line.
3. **A6-01 Operations Intelligence** (`[data-testid=a6-ops-root]`) — sections 5.1 → 5.7 in
   order, preceded by the period toolbar.
4. Existing empty-data notice (preserved) and all pre-existing dashboard sections (KPI grid,
   Alert Lifecycle, Alert Inbox, Resolution Records, Investigation Status, Exposure Overview,
   Impact Overview, Recent Lifecycle Events, data-basis line) — **all test ids, labels and
   behaviour preserved**. The legacy KPI grid remains all-time/scope-wide; the A6-01 metrics are
   explicitly labelled as period-scoped and never overwrite legacy fields.
5. Existing `AlertDetailDrawer` (opened from the inbox as before, and now also from A6-01
   drilldown rows).

### 2.1 Period toolbar (`[data-testid=a6-ops-toolbar]`)

- Buttons: `Last 24 hours` (`a6-ops-range-24h`), `Last 7 days` (`a6-ops-range-7d`),
  `Last 30 days` (default, `a6-ops-range-30d`), `Last 90 days` (`a6-ops-range-90d`),
  `All recorded data` (`a6-ops-range-all`), `Custom range` (`a6-ops-range-custom`).
- Clicking a preset issues a real `GET /api/agent6/overview?...&range=...` request; all A6-01
  sections, KPIs, charts and insights recompute from the backend response. The legacy sections
  below are not affected by this period selector (they remain all-time, as documented).
- `Custom range` exposes `Start date (UTC)` (`a6-ops-custom-start`), `End date (UTC)`
  (`a6-ops-custom-end`) and `Apply range` (`a6-ops-custom-apply`). Client-side validation:
  both dates required, end ≥ start, span ≤ 366 days; errors in `a6-ops-custom-error`; valid
  input sends `range=custom&start_date=…&end_date=…`. Backend validation errors surface through
  the page's existing `ErrorBox` (`a6-error`).
- Period metadata: `a6-ops-period-label` (e.g. `Last 30 days · <start> → <end> (UTC)`),
  alerts in period / in scope / calculation time, comparison-period line
  (`a6-ops-comparison-label`) when a comparison exists, and UTC/future-dated exclusion note.
- While a new range request is in flight, the previous data stays visible and the meta line
  appends `Updating…` (verified via MutationObserver in Playwright).
- On request failure the existing `ErrorBox` appears; selecting a range again recovers.

## 3. Sections

### 5.1 Alert Operations Overview (`[data-testid=a6-ops-overview]`)

- Six KPI cards (`a6-ops-kpi-{mttd|mttr|ack|fpr|escalation|last24h}`), each showing:
  - label + short basis (`Detection time`, `Resolution time`, …; FPR card states
    `No-material-impact rate` and the proxy label);
  - value with unit (`296.73 h`, `66.67%`, `3`) or a localized null label
    (`Insufficient Data` / `Not Available`) when value is `null`; actual zero is shown as
    `0.00%` / `0`;
  - status chip `Available` / `Insufficient Data` / `Not Available` (colour-coded green /
    amber / muted) and a coverage chip (`Coverage 85.7%` or `Coverage n/a`);
  - sample breakdown line: `valid · invalid · missing · eligible` (`a6-ops-kpi-*-samples`);
  - an info button (`a6-ops-kpi-*-toggle`) with a native tooltip (`title` = formula) that
    toggles a detail panel (`a6-ops-kpi-*-detail`) containing: Formula, Calculation period,
    Calculated at (UTC), Data source (field names in monospace), Status explanation,
    Observation counts, Numerator / denominator for percentage KPIs with value calculation,
    Rolling window for Alerts Last 24 Hours, plus an explicit FPR proxy note and MTTD source
    event selection note.
- KPI cards are non-interactive except for the detail toggle (no fake click behaviours).

### 5.2 Alert Trend Intelligence (`[data-testid=a6-ops-trend]`)

- **Daily alert volume** stacked bar chart (Recharts) using only `operations.daily_volume`
  buckets: x = UTC date (`MM-DD` ticks), y = alert count (integer ticks), stacked series per
  actual severity with legend + tooltip (date + severity + count). No smoothed or fabricated
  points; zero days are real zero buckets (not drawn as fake activity).
- **Date bucket chips** (`a6-ops-trend-bucket-<YYYY-MM-DD>`) are rendered only for dates with
  `total > 0`; clicking a chip (or a chart bar via Recharts `onClick` active payload) sets the
  drilldown filter. Test id `a6-ops-trend-chart`.
- **Severity distribution** chips (`a6-ops-severity-chip-{CRITICAL|HIGH|MEDIUM|LOW}`) show
  actual counts for the selected period and act as severity drilldown filters.
- Empty period: explicit message `a6-ops-trend-empty` ("zero-filled actual zeros") — no empty
  axes with fabricated series.

### 5.3 Alert Lifecycle Analytics (`[data-testid=a6-ops-lifecycle]`)

- Donut chart (Recharts `PieChart`, inner radius 52 / outer 82) over **only the six existing
  Agent 6 statuses** (`NEW`, `ACKNOWLEDGED`, `INVESTIGATION_IN_PROGRESS`, `ACTION_REQUIRED`,
  `RESOLVED`, `CLOSED`); zero-count statuses appear in the legend with `0` and `—` percentage.
- Legend rows (`a6-ops-lifecycle-status-<STATUS>`) show colour dot, localized status, count and
  percentage; the chart slice `onClick` and row click apply a status drilldown filter.
- Header shows `Total eligible alerts in period: N`; empty period shows
  `a6-ops-lifecycle-empty`.

### 5.4 Operational Performance (`[data-testid=a6-ops-performance]`)

- Two duration-distribution bar charts (`a6-ops-ack-distribution`,
  `a6-ops-resolution-distribution`) over the six fixed buckets `0-1h`, `1-4h`, `4-12h`,
  `12-24h`, `24-72h`, `72h+` with legend-free single series (title names the measure), axis,
  tooltip and `n alert(s)` values. If `total_valid = 0`, the chart is replaced by an explicit
  empty message (`a6-ops-ack-dist-empty` / `a6-ops-res-dist-empty`).
- `Processing time by severity` table (`a6-ops-by-severity`, rows `a6-ops-sev-row-<KEY>`):
  always four existing severities; columns Alerts, Avg MTTD, Avg acknowledgement time, Avg
  resolution time (MTTR), each average with its valid sample count `n=…`; `—` when null.
- `Processing time by alert category (trigger rule type)` table (`a6-ops-by-rule`, rows
  `a6-ops-rule-row-<TYPE>`): one row per primary rule type.
- `Alert category distribution` bars (`a6-ops-rule-distribution`, buttons
  `a6-ops-rule-bar-<TYPE>`): count + share, clickable to drill down. Empty period shows
  "No alerts in the selected period."
- Subtitle explicitly states averages are shown only where valid samples exist and **no
  causality is implied**.

### 5.5 Alert Activity Heatmap (`[data-testid=a6-ops-heatmap]`)

- Plain CSS grid (no extra chart dependency): 7 UTC weekday rows (Mon first, matching the
  backend `weekday_order`) × 24 UTC hour columns = 168 cells (`a6-ops-heat-cell-<d>-<h>`),
  rendered from `operations.heatmap.matrix` only (no client-side bucketing).
- Sequential single-hue teal scale keyed to `max_count`; legend `Fewer` → `More · max N`,
  total alerts, period label; x-axis hour labels every 3 hours.
- Each cell has an accessible `aria-label` / `title` (`"{weekday} {hour} — {n} alert(s)"`),
  displays the count when > 0, and leaves zero cells blank with a `0 alert(s)` tooltip so zero
  is visually and semantically distinguished from missing. Hover uses the native title tooltip.
- Clicking a cell applies a weekday+hour drilldown filter (empty result shows the explicit
  `No alerts match the selected filter.` state). When `heatmap.total = 0` an explicit
  `a6-ops-heatmap-empty` message is shown instead of an all-zero grid.
- Grid scrolls horizontally inside `.a6-ops-heatmap-scroll` on narrow screens without breaking
  the page width.

### 5.6 Data Quality & Coverage (`[data-testid=a6-ops-quality]`)

- Table (`a6-ops-quality-table`, rows `a6-ops-quality-row-<metric_key>`) with Metric, Status,
  Eligible, Valid, Invalid, Missing, Coverage for all six KPIs (values straight from backend
  `data_quality.metrics`).
- Notice `a6-ops-fpr-note` explains the False Positive Rate (Proxy) definition (resolved alerts
  with `NO_MATERIAL_IMPACT` ÷ resolved alerts with a valid outcome; open/pending excluded;
  proxy not ground truth; outcomes never modified).
- Bullet notes: MTTD source/timestamp requirement, period-scoped vs legacy averages, rolling
  24h independence/future-date exclusion, coverage formula and fixed 80% low-coverage threshold,
  and no fabricated/estimated values.

### 5.7 Operational Intelligence Insights (`[data-testid=a6-ops-insights]`)

- Source chip `Statistical rule · not AI-generated` (`a6-ops-insights-source`), subtitle
  stating these are deterministic statistical observations, no LLM is used, and no metric is
  calculated/altered by the insight layer.
- List `a6-ops-insights-list`; each item `a6-ops-insight-<CODE>` carries `data-kind`
  (`OBSERVATION` or `DATA_QUALITY`), a kind chip and localized text built from `code` +
  `params` (never from raw backend English basis text). Supports all backend codes:
  `VOLUME_CHANGE`, `VOLUME_NO_BASELINE`, `MTTD_CHANGE`, `MTTR_CHANGE`, `ACK_TIME_CHANGE`,
  `ESCALATION_RATE_CHANGE`, `FALSE_POSITIVE_RATE_CHANGE`, `INSUFFICIENT_COMPARISON_DATA`,
  `TIME_CONCENTRATION`, `LOW_COVERAGE_METRICS`, `METRICS_NOT_AVAILABLE`.
- When the list is empty the UI shows `a6-ops-insights-empty` (`Insufficient Data` for an empty
  period).
- Footer restates the fixed rules/thresholds (≥ 2 valid observations per period; ≥ 25% mean
  change; ≥ 10 percentage-point rate change) and references `METRIC_DEFINITIONS.md`.

### Drilldown panel (`[data-testid=a6-ops-drilldown]`)

- Triggered by trend date bucket/bar, lifecycle slice/row, severity chip, category bar, or
  heatmap cell. Header shows the localized filter label (`a6-ops-drill-label`, e.g.
  `Created date (UTC): 2026-12-26`, `Status: RESOLVED`, `Severity: CRITICAL`,
  `Time of day (UTC): Sat 14:00–15:00 UTC`, `Alert category (trigger rule type): …`) and
  `N matching alert(s)`; `Clear filter` (`a6-ops-drill-clear`) closes the panel.
- Data comes from the existing `GET /api/agent6/alerts` endpoint (with `entity_id`, `status` or
  `severity` query params where applicable) then is filtered client-side by the selected
  period (UTC-aware parsing) and by date / heatmap weekday+hour / primary rule type so the
  list matches the chart's period-scoped counts. Rows (`a6-ops-drill-row-<alert_id>`) show
  title, id, severity, priority, status, created date (UTC) and an `Open` button
  (`a6-ops-drill-open-<alert_id>`) that opens the existing `AlertDetailDrawer`
  (`a6-alert-drawer`).
- Zero-match filters show `a6-ops-drill-empty` ("No alerts match the selected filter.") — e.g.
  clicking a zero heatmap cell never fabricates a row.
- Loading state: `Loading alerts…`; API error is shown in the standard `ErrorBox`.
- Known limitation: the alerts endpoint returns up to 200 records (`limit=200`), so drilldown
  lists can be truncated in very large datasets while aggregate metrics remain exact.

## 4. States

| State | Behaviour |
| --- | --- |
| Initial loading | Existing dashboard loader shows `Loading impact dashboard…` until first response |
| Range change loading | Previous data stays visible; `Updating…` appended in the period meta line (verified via MutationObserver) |
| Request error | `a6-error` ErrorBox from the existing loader; choosing a range again reloads and clears the error |
| Empty period (0 alerts in period) | KPIs show `Not Available` (or `0` / `0.00%` for the rolling count) with status chips; trend/lifecycle/heatmap/distribution/insights render explicit empty messages; no fake data |
| Entity scope with no alerts | Verified with `HYPOTHETICAL-IMPACT-DEMO-2`: zero states + `alerts_last_24h = 0` |
| Insufficient observations | `Insufficient Data` value + status; insight `INSUFFICIENT_COMPARISON_DATA` / `METRICS_NOT_AVAILABLE` explain which metrics lack valid samples |
| Invalid custom range | Localized inline message; no request sent to backend |

## 5. Internationalization

- All A6-01 text uses `useA6().t/e` — no hardcoded English labels in JSX; 144 new keys were
  added to both `zh-CN.ts` and `zh-TW.ts` (English serves as the source key language).
- Language switch is instant without reload and preserves the selected period, scope, drilldown
  filter and all data (state is React state; language only re-renders text).
- Persistence remains **Agent 6 only**: `localStorage['curisk_agent6_language']`; the Agent 5
  key (`curisk.agent5.language`) is untouched (verified in Playwright).
- Enum/status labels (severity, alert status, weekday keys, resolution outcomes such as
  `NO_MATERIAL_IMPACT`) go through the existing `e()` enum translator; codes stay visible for
  audit in English (`e` returns raw code in English) and are translated in zh-CN / zh-TW.
- Backend `basis`/`notes` strings remain English for audit; the UI displays localized formula
  and disclosure text keyed by metric/insight code.
- Period/window/created-at timestamps are formatted explicitly in UTC for all three languages
  (`OperationsIntelligence.tsx::fmtUtc`), so the `(UTC)` labels are accurate regardless of the
  browser timezone.
- Translations verified for: section titles, KPI labels/units, status/null labels, formulas,
  tooltips, weekday names, heatmap instructions, insight sentences, rate change texts,
  drilldown labels/empty states, custom-range validation messages, insight threshold footer.
- ZERO missing-key check: all keys extracted from `OperationsIntelligence.tsx` exist in both
  dictionaries (0 missing at verification time).

## 6. Accessibility & visual notes

- Dark theme consistent with Agent 6 palette (`#0b1927` cards, `#203144` borders, teal accent
  `#55d7b9`, severity colours already used in Agent 6 chips/charts).
- Charts: Recharts SVG with axis labels, legend for multi-series (trend severity), tooltips on
  hover for bars/slices; text uses text palette, colour is secondary (counts/labels always
  present).
- Heatmap: native buttons with `aria-label` and `title`; counts rendered as text as well as
  colour; zero cells blank + explicit `0 alert(s)` tooltip; focusable/clickable keyboard buttons.
- KPI info toggles are real `<button>` with `aria-expanded`, `aria-label` and `title`.
- Drilldown and period controls use real buttons; filter label is text, not colour-only.
- Responsive rules: KPI grid 3 → 2 → 1 columns; two-chart/performance grids collapse to one
  column at ≤ 760px; heatmap scrolls horizontally inside its own wrapper; no page-level
  horizontal overflow at 390px (verified).
- Screenshots captured during Playwright verification (temp workspace
  `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`):
  `a6_01_ops_desktop_top.png`, `a6_01_ops_empty_scope.png`,
  `a6_01_ops_zh_cn.png`, `a6_01_ops_zh_tw.png`, `a6_01_ops_mobile.png`, plus per-section
  captures `a6_01_ops_sec_a6-ops-*.png`. Screenshots are verification artefacts only and are
  not committed to the repository.

## 7. Explicit non-goals / not implemented in the UI

- No AI-generated narrative, LLM summary or chat panel for Module 07 (no LLM/provider
  dependency was added; insights are deterministic only).
- No export (CSV/PNG), no saved views, no per-user preferences beyond the existing Agent 6
  language setting.
- No percentile (p50/p90) charts, no non-UTC timezone selector, no alert similarity graph or
  cluster→case workflow (those belong to later A6-02+ work and were not implemented).
- No client-side computation of KPIs; every displayed number comes from the backend
  `operations` block (or existing legacy overview fields).
