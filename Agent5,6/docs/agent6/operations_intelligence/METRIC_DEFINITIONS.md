# A6-01 — Operational Metric Definitions

Agent 6 → Module 07 (Alert Lifecycle & Impact Dashboard) → A6-01 Operations Intelligence.
Scope: `backend/app/agents/agent6/services/operations.py` (computation) and
`frontend/src/agents/agent6/OperationsIntelligence.tsx` (presentation only — the frontend
performs no metric calculation, only formatting and localized labels).

All metrics are computed **on read** from stored Agent 6 alert records plus a **read-only**
lookup of Agent 5 `CorporateRiskEvent.event_time` for MTTD. The dashboard never writes to the
database, never changes alert lifecycle states, and never alters Agent 5 risk scores, risk
levels, evidence confidence or any Agent 5 data.

The operational metric concepts (mean time to detect, mean time to resolve, false-positive
rate, escalation rate, rolling alert count, daily buckets) were **independently re-implemented**
after studying DFIR-IRIS `named_aggregations.py` / `query_engine.py` in the open-source research
(`docs/agent6/open_source_research/`). No IRIS source code is copied, imported or linked; IRIS
licences (backend LGPL-3.0 / frontend AGPL-3.0) were treated as research-only.

---

## 1. Time, periods and exclusions

### 1.1 Time base

- All timestamps, period boundaries, daily buckets (`YYYY-MM-DD`) and heatmap cells use **UTC**.
- Every request has one reference timestamp `now` (UTC) captured at the start of the calculation
  (`calculated_at`). All relative periods, rolling windows and cut-offs use this single `now`.
- ISO strings returned in the API are UTC. The frontend formats A6-01 period/window/created-at
  timestamps explicitly in UTC (`OperationsIntelligence.tsx::fmtUtc`), independent of the
  browser's local timezone.

### 1.2 Alert population rules (applies to every operational metric)

Before any metric is computed the scope alert list is normalised:

| Rule | Behaviour |
| --- | --- |
| Duplicate `alert_id` | First occurrence kept; subsequent ones counted in `excluded.duplicate_alert_ids` |
| Missing / invalid `created_at` | Excluded; counted in `excluded.invalid_created_at` |
| `created_at > now` (future-dated) | Excluded; counted in `excluded.future_dated` |
| Missing `alert_id` | Skipped |

The resulting list is `scope_alerts` (`alerts_in_scope`). Alerts created inside the selected
period form `period_alerts` (`alerts_in_period`). Alerts in the immediately preceding period of
equal length form `prev_alerts` (`alerts_in_previous_period`, `null` when the range has no
comparison period, e.g. `all`).

### 1.3 Range options

`GET /api/agent6/overview?range=...&start_date=...&end_date=...`

| `range` | Period boundaries (UTC) | Comparison period | Daily buckets |
| --- | --- | --- | --- |
| `24h` | rolling `[now − 24h, now]` | `[now − 48h, now − 24h)` | UTC dates covered (normally 2) |
| `7d` | rolling `[now − 168h, now]` | `[now − 336h, now − 168h)` | UTC dates covered (normally 8) |
| `30d` (default) | rolling `[now − 720h, now]` | `[now − 1440h, now − 720h)` | UTC dates covered (normally 31) |
| `90d` | rolling `[now − 2160h, now]` | `[now − 4320h, now − 2160h)` | UTC dates covered (normally 91) |
| `all` | `(−∞, now]` | none (`comparison: null`) | from earliest valid scope alert date to `now` date; empty if no alerts |
| `custom` | `[start_date 00:00:00 UTC, end_date 23:59:59.999999 UTC]` | immediately preceding span of equal length `[start − span, start)` | calendar days start→end inclusive |

Validation (HTTP 422 via the route's `ValueError` mapping):

- `range` must be one of `24h`, `7d`, `30d`, `90d`, `all`, `custom` (case-insensitive).
- `custom` requires both `start_date` and `end_date` in `YYYY-MM-DD`; `end_date >= start_date`;
  `(end − start).days + 1 <= 366`.
- `start_date` / `end_date` are only allowed with `range=custom`.
- Daily buckets are capped at `MAX_DAILY_BUCKETS = 366`; if an `all`/long range exceeds that,
  `daily_volume.truncated = true` and buckets start 365 days before `end_date`.

Period membership uses inclusive boundaries (`start <= created_at <= end`); the comparison
period is half-open (`start <= created_at < end`). A single alert can therefore never be counted
in both the current and comparison period.

### 1.4 Metric object shape (all six KPIs)

Every KPI in `operations.metrics` shares this transparency structure:

| Field | Meaning |
| --- | --- |
| `key` | Metric key (`mttd_hours`, `mttr_hours`, `avg_acknowledgement_hours`, `false_positive_rate_proxy`, `escalation_rate`, `alerts_last_24h`) |
| `value` | Number or `null` |
| `unit` | `hours`, `percent` or `count` |
| `status` | `OK` \| `INSUFFICIENT_DATA` \| `NOT_AVAILABLE` |
| `numerator`, `denominator` | For rates/counts; `null` otherwise |
| `valid_count` | Valid observations used |
| `invalid_count` | Observations present but invalid (e.g. negative duration / unknown outcome) |
| `missing_count` | Eligible records without the required field/timestamp |
| `eligible_count` | Denominator population (see per-metric notes) |
| `coverage_pct` | `valid_count ÷ eligible_count × 100` (2 dp), `null` when `eligible_count = 0` |
| `period` | Full period descriptor (`key`, `start`, `end`, `start_date`, `end_date`, `timezone`, `hours`, `rolling`, `comparison`) |
| `calculated_at` | UTC timestamp of the calculation |
| `basis` | Human-readable formula/basis (English, for audit); the UI renders localized formula text |
| `data_source` | Source table/field identifiers |
| extra fields | Metric-specific (e.g. `source_event_selection`, `legacy_field`, `proxy`, `proxy_outcome`, `window_start`, `window_end`) |

#### Status semantics

| Status | When | `value` |
| --- | --- | --- |
| `OK` | At least one valid observation (averages) / positive denominator (rates) / always for the rolling count | Number (may be **actual zero**) |
| `INSUFFICIENT_DATA` | Eligible population exists but no valid observation (or rate denominator is 0 while eligible > 0) | `null` |
| `NOT_AVAILABLE` | No eligible observations at all (average) / no eligible alerts (rate) | `null` |

`INSUFFICIENT_DATA` ≠ `0`; `NOT_AVAILABLE` ≠ `0`; an actual observed zero is returned as `0`
with status `OK` (displayed `0.00%` for rates, `0` for counts). Missing or invalid observations
are **never** converted to zero.

---

## 2. KPI metrics

### 2.1 MTTD — Mean Time to Detect (`mttd_hours`)

- **Formula:** `MTTD_alert = created_at − source_event_time` (UTC hours), where
  `source_event_time` is the **earliest** non-null `event_time` among the Agent 5
  `CorporateRiskEvent` records matching the alert's `linked_event_ids`
  (`source_event_selection: "earliest linked event_time among linked Agent 5 events"`,
  `source_event_field: "CorporateRiskEvent.event_time"`).
- **Value:** arithmetic mean of valid per-alert MTTD hours (2 dp), status `OK`.
- **Eligible population:** alerts in the selected period (`alerts_in_period`).
- **Missing:** no linked event id resolvable to a `CorporateRiskEvent` with a non-null
  `event_time`, or missing `created_at`.
- **Invalid:** `created_at < source_event_time` (negative duration).
- **Zero allowed:** a zero-hour MTTD is a valid observation.
- **Status:** `INSUFFICIENT_DATA` if eligible > 0 but all observations missing/invalid;
  `NOT_AVAILABLE` if there are no alerts in the period.
- **Agent 5 access:** read-only `SELECT` on `corporate_risk_events.event_time` for the linked
  event ids of current + comparison period alerts. No Agent 5 table is modified and no Agent 5
  risk score/level/evidence confidence is read or recalculated.
- **Legacy relationship:** none; the legacy dashboard has no MTTD field.

### 2.2 MTTR — Mean Time to Resolve (`mttr_hours`)

- **Formula:** `MTTR_alert = resolved_at − created_at` (UTC hours) for alerts in the selected
  period with a recorded `resolved_at`.
- **Value:** arithmetic mean of valid per-alert hours (2 dp).
- **Eligible population:** alerts in the selected period.
- **Missing:** `resolved_at` is `null` (unresolved alerts, including closed-without-resolution
  records that lack `resolved_at`).
- **Invalid:** `resolved_at < created_at` (negative).
- **Legacy preservation:** the legacy all-time `alerts.avg_resolution_hours` /
  `alerts.resolved_count` fields in the overview response are **unchanged** and remain all-time
  across the scope. The period-scoped MTTR is exposed separately with
  `legacy_field: "alerts.avg_resolution_hours"`.

### 2.3 Average Acknowledgement Time (`avg_acknowledgement_hours`)

- **Formula:** `acknowledged_at − created_at` (UTC hours) for alerts in the selected period.
- **Value:** arithmetic mean (2 dp).
- **Missing:** `acknowledged_at` is `null`.
- **Invalid:** negative duration.
- **Legacy preservation:** `legacy_field: "alerts.avg_acknowledgement_hours"`; the legacy
  all-time fields are unchanged.

### 2.4 False Positive Rate (Proxy) (`false_positive_rate_proxy`)

- **Formula:** `numerator ÷ denominator × 100`, where
  - `numerator` = resolved alerts in the selected period with
    `resolution_outcome = "NO_MATERIAL_IMPACT"`;
  - `denominator` = resolved alerts with a **valid** `resolution_outcome` (one of
    `alerts.RESOLUTION_OUTCOMES`: `CONFIRMED_IMPACT`, `NO_MATERIAL_IMPACT`,
    `PARTIALLY_CONFIRMED`, `ESCALATED`, `OTHER`).
- **Resolved definition:** `resolved_at IS NOT NULL OR status IN ('RESOLVED','CLOSED')`.
- **Eligible population:** resolved alerts in the period (`resolved_alerts` extra field =
  `eligible_count`).
- **Missing:** resolved alert with `resolution_outcome` null or empty string.
- **Invalid:** resolved alert with a non-empty outcome not in `RESOLUTION_OUTCOMES`.
- **Status:** `OK` when denominator > 0 (value may be `0.00%` — an actual zero);
  `INSUFFICIENT_DATA` when resolved alerts exist but none has a valid outcome;
  `NOT_AVAILABLE` when there are no resolved alerts in the period.
- **Proxy disclosure:** `proxy: true`, `proxy_outcome: "NO_MATERIAL_IMPACT"`. This is a
  **proxy indicator** derived from the existing resolution outcome enum. It is **not** a
  verified ground-truth false-positive label. The enum set is not altered and resolution
  outcomes are never modified by the dashboard.
- **Legacy relationship:** none.

### 2.5 Escalation Rate (`escalation_rate`)

- **Formula:** `distinct alerts with escalation_level > 0 ÷ distinct eligible alerts × 100`.
- **Deduplication:** by `alert_id` (first occurrence per id kept; duplicates excluded globally).
- **Eligible population:** distinct alerts in the selected period; valid = `escalation_level`
  is not null (the column defaults to 0, so normally all rows are valid).
- **Missing:** `escalation_level` null.
- **Status:** `OK` when denominator > 0 (0.00% is a real zero); `INSUFFICIENT_DATA` when
  eligible alerts exist but none has a non-null `escalation_level`; `NOT_AVAILABLE` when there
  are no alerts in the period.
- **Lifecycle safety:** read-only; does not alter alert statuses or escalation fields.

### 2.6 Alerts Last 24 Hours (`alerts_last_24h`)

- **Formula:** count of distinct scope alerts with `now − 24h <= created_at <= now` (rolling
  window from the calculation timestamp, inclusive of one endpoint; future-dated alerts already
  excluded).
- **Independent of the selected analysis period:** the selected `range`/custom dates do **not**
  affect this KPI; it filters only by entity scope. The metric's `period` object still echoes
  the request period for context, and the rolling window is additionally exposed in
  `alerts_last_24h.window_start` / `window_end` and metric extras
  `window_start`, `window_end`, `rolling_window_hours: 24`.
- **Status:** always `OK`; `value = 0` is an actual zero when the scope has no alerts in the
  last 24 hours.
- **Coverage:** `100.0` if there are alerts in scope, `null` if the scope has no alerts at all.
- `numerator = value`, `denominator = null`; `valid_count = eligible_count = alerts_in_scope`.

---

## 3. Aggregations and distributions

### 3.1 Daily Alert Volume (`daily_volume`)

- One bucket per UTC calendar date from `period.start_dt.date()` to `period.end_dt.date()`
  inclusive (for `range=all`, from the earliest valid `created_at` date in scope to `now` date;
  empty bucket list if the scope has no alerts).
- Each bucket: `{date, total, by_severity: {CRITICAL, HIGH, MEDIUM, LOW, ...}}`; every bucket is
  present and zero-filled (actual zeros) even when no alert was created that day.
- **No double counting:** each alert appears in exactly one bucket (its `created_at` UTC date,
  and only if it is a `period_alerts` record).
- `total` equals the sum of bucket totals = `alerts_in_period` for periods ≤ 366 days.
- Capped at 366 buckets (`truncated` flag, `days`, `max_buckets`).

### 3.2 Lifecycle Analytics (`lifecycle`)

- `by_status`: always includes the six existing Agent 6 statuses
  (`NEW`, `ACKNOWLEDGED`, `INVESTIGATION_IN_PROGRESS`, `ACTION_REQUIRED`, `RESOLVED`, `CLOSED`)
  with counts for alerts created in the selected period; any unknown stored status is also
  counted rather than dropped.
- `percentages`: count ÷ total × 100 (2 dp); `null` per status when total = 0.
- `total = alerts_in_period`, `open` = count of the four open statuses.
- No new lifecycle state is introduced and no status is changed by this calculation.

### 3.3 Trigger Rule / Category Distribution (`trigger_rule_distribution`)

- Each alert is counted once by `trigger_rules[0].rule_type` (the primary trigger rule);
  `"UNKNOWN"` if no rule type is stored.
- Rows sorted by count descending, then rule type; `share_pct = count ÷ total × 100` (2 dp);
  `total = alerts_in_period` (zero ⇒ empty items).

### 3.4 Duration Buckets (`performance.*_distribution`)

Valid per-alert durations (hours) are bucketed over half-open intervals:

| Label | Range (hours) |
| --- | --- |
| `0-1h` | `[0, 1)` |
| `1-4h` | `[1, 4)` |
| `4-12h` | `[4, 12)` |
| `12-24h` | `[12, 24)` |
| `24-72h` | `[24, 72)` |
| `72h+` | `[72, ∞)` |

`acknowledgement_distribution` uses `acknowledged_at − created_at`; `resolution_distribution`
uses `resolved_at − created_at`. Only valid (non-negative, both timestamps present) observations
for alerts in the selected period are counted; `total_valid` is their count. Missing/invalid
observations are excluded (never zero).

### 3.5 Processing Time by Severity / Alert Category

- `by_severity`: one row per existing severity (`CRITICAL`, `HIGH`, `MEDIUM`, `LOW`) **always
  present**, plus any unknown stored severity; sorted by alert count desc then key.
- `by_trigger_rule`: one row per primary rule type present, sorted by alert count desc then key.
- Each row: `alerts`, `mttd_hours` + `mttd_valid_count`, `acknowledgement_hours` +
  `acknowledgement_valid_count`, `resolution_hours` + `resolution_valid_count`. An average is
  `null` (UI `—`) when that group has no valid observation; it is never shown as `0`.
- Averages are descriptive only; **no causality** between severity/category and durations is
  implied or computed.

### 3.6 Alert Activity Heatmap (`heatmap`)

- `matrix[weekday][hour]` = number of alerts created in the selected period with UTC weekday
  `weekday` (Monday = 0 … Sunday = 6, Python `datetime.weekday()`) and UTC hour `hour` (0–23).
- `weekday_order = ["Mon"…"Sun"]`, `hours = [0…23]`, `max_count`, `total`.
- Zero cells are **actual zeros** within the selected period (no alert created at that
  weekday/hour). `sufficient_data` is `total > 0`; the UI shows an explicit empty-state message
  when total = 0 rather than rendering a fabricated heatmap.
- No smoothing, interpolation or privacy masking is applied.

---

## 4. Data quality block (`data_quality`)

- `metrics`: one row per KPI with `key`, `status`, `unit`, `valid_count`, `invalid_count`,
  `missing_count`, `eligible_count`, `coverage_pct`, `numerator`, `denominator`.
- `low_coverage_threshold_pct = 80.0` (fixed documented rule for insight warnings).
- `notes`: static basis strings (missing/invalid never zero; FPR proxy disclosure; MTTD source
  requirement; UTC time base).
- `timezone: "UTC"`.

---

## 5. Deterministic Operational Intelligence Insights

`operations.insights_meta`:
`{source: "STATISTICAL_RULE", ai_generated: false, llm_used: false, thresholds: {...}}`.
No LLM/provider is called; the insight layer reads already-computed metrics and never
calculates/overwrites a KPI or fabricates values. Each insight is
`{code, kind, source:"STATISTICAL_RULE", ai_generated:false, params, basis}` with
`kind ∈ {OBSERVATION, DATA_QUALITY}`.

### 5.1 Documented thresholds

| Threshold | Value | Meaning |
| --- | --- | --- |
| `material_relative_change_pct` | 25.0% | Minimum relative change for mean-based change observations |
| `material_rate_change_pp` | 10.0 percentage points | Minimum absolute change for rate-based change observations |
| `min_observations_per_period` | 2 | Minimum valid observations required in **both** periods for any change comparison |
| `low_coverage_pct` | 80.0% | Coverage below which a metric is flagged as low coverage |

### 5.2 Insight codes

| Code | Kind | Generated when | Key params |
| --- | --- | --- | --- |
| `VOLUME_CHANGE` | OBSERVATION | Period has a comparison period, previous alerts > 0 | `current`, `previous`, `change_pct`, `direction` |
| `VOLUME_NO_BASELINE` | OBSERVATION | Previous period has 0 alerts and current > 0 (percentage change undefined) | `current`, `previous: 0` |
| `MTTD_CHANGE` | OBSERVATION | Comparison exists; both periods ≥ 2 valid MTTD observations; previous mean ≠ 0 and abs change ≥ 25% (if previous mean = 0 and current > 0, an absolute-value observation with `change_pct: null` is emitted) | `current`, `previous`, `change_pct`, `direction`, `current_samples`, `previous_samples`, `threshold_pct` |
| `MTTR_CHANGE` | OBSERVATION | Same rule using mean resolution hours (`resolved_at − created_at`) | same as MTTD_CHANGE |
| `ACK_TIME_CHANGE` | OBSERVATION | Same rule using mean acknowledgement hours | same as MTTD_CHANGE |
| `ESCALATION_RATE_CHANGE` | OBSERVATION | Comparison exists; both periods ≥ 2 rate observations; abs difference ≥ 10 pp | `current_pct`, `previous_pct`, `change_pp`, `direction`, `current_samples`, `previous_samples`, `threshold_pp` |
| `FALSE_POSITIVE_RATE_CHANGE` | OBSERVATION | Same rule using FPR proxy (denominator = valid resolved outcomes) | same as ESCALATION_RATE_CHANGE |
| `INSUFFICIENT_COMPARISON_DATA` | DATA_QUALITY | One or more compared metrics lacked valid observations (or minimum sample) in either period | `metrics` (keys `mttd`, `mttr`, `ack`, `escalation_rate`, `false_positive_rate_proxy`), `min_observations_per_period` |
| `TIME_CONCENTRATION` | OBSERVATION | Heatmap total > 0 | `top_weekday`, `top_weekday_count`, `top_weekday_share_pct`, `top_hour`, `top_hour_count`, `top_hour_share_pct`, `total` (ties → earliest weekday / earliest hour) |
| `LOW_COVERAGE_METRICS` | DATA_QUALITY | Any metric with `eligible_count > 0` and `coverage_pct < 80` | `metrics` (`key`, `coverage_pct`, `valid_count`, `eligible_count`), `threshold_pct` |
| `METRICS_NOT_AVAILABLE` | DATA_QUALITY | Any metric with status ≠ `OK` | `metrics` (`key`, `status`, `eligible_count`) |

- Range `all` has no comparison period, so no change-comparison insights are generated.
- The frontend maps metric aliases (`mttd`→`mttd_hours`, `mttr`→`mttr_hours`,
  `ack`→`avg_acknowledgement_hours`) and renders every insight from its `code` + `params` in the
  active language; backend `basis` strings stay English for audit and are not displayed raw in
  the localized UI.

---

## 6. Known limitations of the metric layer

1. **MTTD depends on linked Agent 5 event timestamps.** Alerts without linked events (or whose
   events lack `event_time`) are missing observations, so MTTD coverage can be low. No event time
   is inferred from alert text or other fields.
2. **FPR proxy is not ground truth.** It measures the share of resolved alerts whose recorded
   outcome is `NO_MATERIAL_IMPACT`; it depends on analysts recording outcomes consistently. Open
   alerts are excluded, so the metric is subject to resolution bias.
3. **MTTR/acknowledgement durations** use stored `resolved_at` / `acknowledged_at`; alerts
   closed without a resolution timestamp count as missing for MTTR, even if status is `CLOSED`.
4. **Rolling ranges (`24h`/`7d`/`30d`/`90d`)** are anchored to calculation time, not calendar
   days; daily buckets therefore cover a partial first and last UTC day (e.g. `7d` produces 8
   UTC date buckets). Custom ranges use full UTC calendar days.
5. **Duration buckets** are fixed half-open intervals (`DURATION_BUCKET_EDGES`); no percentile
   (p50/p90) statistic is implemented.
6. **Heatmap** uses UTC weekday/hour; local-timezone views are not implemented.
7. **Comparisons** require ≥ 2 valid observations in **both** periods and fixed material-change
   thresholds (25% / 10 pp). These are descriptive rules, not statistical significance tests.
8. **Drilldown** fetches up to the existing alerts API limit (`limit=200`) and filters by the
   selected period client-side (UTC-aware); in datasets with more than 200 in-scope alerts the
   drilldown list can be truncated while the chart/KPI remain exact. This is documented as a
   known limitation for A6-01.
9. **No persistence**: metrics are recomputed on each request from the live stored records; no
   new tables, columns or migrations exist for A6-01.
