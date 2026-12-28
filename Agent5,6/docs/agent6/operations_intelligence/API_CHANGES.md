# A6-01 — API Changes

Target: Agent 6 → Module 07 (Alert Lifecycle & Impact Dashboard). No existing endpoint was
removed, renamed or given a breaking change; no database table, column or migration was added;
no Agent 5 contract was modified.

## 1. `GET /api/agent6/overview` — extended query parameters

**Before A6-01** (route in `backend/app/agents/agent6/routes.py`):

```
GET /api/agent6/overview?entity_id=<optional>
```

**After A6-01:**

```
GET /api/agent6/overview
    ?entity_id=<optional>          # unchanged: filter alerts/cases/impact to one entity
    &range=30d                     # NEW: 24h | 7d | 30d | 90d | all | custom (default 30d)
    &start_date=YYYY-MM-DD         # NEW: required with range=custom, otherwise rejected
    &end_date=YYYY-MM-DD           # NEW: required with range=custom, otherwise rejected
```

- All new parameters are optional; existing callers sending only `entity_id` receive the same
  legacy response plus the additive `operations` block for the default `30d` period.
- `range` is case-insensitive and trimmed; omitted ⇒ `30d`.
- Service layer signature:
  `dashboard.dashboard(db, entity_id=None, range_key="30d", start_date=None, end_date=None, now=None)`.
  Existing direct calls `dashboard.dashboard(db)` / `dashboard(db, entity_id)` remain valid.
- Validation errors raise `ValueError` inside the existing `_errors()` context manager and map
  to **HTTP 422** with `{"detail": "<message>"}` (FastAPI convention handled by the route's
  existing error mapping):
  - unknown `range`;
  - `range=custom` missing either date, invalid date format, `end_date < start_date`, or span
    larger than 366 calendar days (inclusive);
  - `start_date`/`end_date` supplied without `range=custom`.
- No new endpoint was added. The existing `GET /api/agent6/alerts` endpoint is unchanged and is
  reused read-only for chart drilldowns (existing `entity_id`, `status`, `severity`, `priority`,
  `q`, `limit` query parameters).

## 2. `GET /api/agent6/overview` — additive response field `operations`

The existing response keys are **unchanged in name, type and meaning**, including legacy
all-time fields that must remain backwards compatible:

- `alerts.total`, `alerts.open`, `alerts.by_status`, `alerts.open_by_severity`,
  `alerts.open_by_priority`, `alerts.avg_acknowledgement_hours`,
  `alerts.avg_resolution_hours`, `alerts.resolved_count`, `alerts.acknowledged_count`,
  `alerts.resolution_records`, `alerts.escalation_required`, … (all unchanged);
- `impact`, `investigations`, `exposure`, `recent_events`, `data_basis`, `rules_total`,
  `generated_at`, `empty` (unchanged).

The legacy `alerts.avg_resolution_hours` and `alerts.avg_acknowledgement_hours` remain
**all-time** averages for the scope. The new period-scoped MTTR and acknowledgement time live
only under `operations.metrics.mttr_hours` / `operations.metrics.avg_acknowledgement_hours`
with `legacy_field` pointers; the dashboard shows both and labels them separately.

### `operations` object (new, additive)

Top-level fields:

| Field | Type | Description |
| --- | --- | --- |
| `period` | object | `{key, start, end, start_date, end_date, timezone:"UTC", hours, rolling, comparison}`; `comparison` is `{start, end, start_date, end_date, policy}` or `null` for `range=all` |
| `calculated_at` | ISO datetime (UTC) | Single calculation reference time |
| `alerts_in_period` | int | Distinct valid non-future alerts created in the selected period |
| `alerts_in_scope` | int | Distinct valid non-future alerts in the scope (all time) |
| `alerts_in_previous_period` | int \| null | Alerts in the preceding equal-length period; `null` when no comparison period |
| `excluded` | object | `{future_dated, invalid_created_at, duplicate_alert_ids}` |
| `empty` | bool | `alerts_in_period == 0` |
| `metrics` | object | Six KPI objects keyed `mttd_hours`, `mttr_hours`, `avg_acknowledgement_hours`, `false_positive_rate_proxy`, `escalation_rate`, `alerts_last_24h` (common shape documented in `METRIC_DEFINITIONS.md` §1.4) |
| `alerts_last_24h` | object | `{count, window_start, window_end}` (convenience duplicate of the rolling window; independent of `range`) |
| `lifecycle` | object | `{by_status, percentages, total, open, statuses, basis}` |
| `trigger_rule_distribution` | object | `{items:[{rule_type, count, share_pct}], total, basis}` |
| `daily_volume` | object | `{buckets:[{date, total, by_severity}], total, start_date, end_date, timezone:"UTC", truncated, days, max_buckets, basis}` |
| `performance` | object | `{acknowledgement_distribution, resolution_distribution, by_severity:[...], by_trigger_rule:[...], basis}`; distributions: `{buckets:[{key, min_hours, max_hours, count}], total_valid, unit:"hours", bucket_basis}`; group rows: `{key, alerts, mttd_hours, mttd_valid_count, acknowledgement_hours, acknowledgement_valid_count, resolution_hours, resolution_valid_count}` |
| `heatmap` | object | `{matrix: number[7][24], weekday_order, hours, max_count, total, timezone:"UTC", sufficient_data, period, basis}` |
| `insights` | array | Deterministic insight objects `{code, kind, source:"STATISTICAL_RULE", ai_generated:false, params, basis}`; codes and params in `METRIC_DEFINITIONS.md` §5 |
| `insights_meta` | object | `{source:"STATISTICAL_RULE", ai_generated:false, llm_used:false, note, thresholds:{material_relative_change_pct, min_observations_per_period, material_rate_change_pp, low_coverage_pct}}` |
| `data_quality` | object | `{metrics:[{key, status, unit, valid_count, invalid_count, missing_count, eligible_count, coverage_pct, numerator, denominator}], low_coverage_threshold_pct, notes[], timezone:"UTC"}` |
| `basis` | string | Scope/aggregation basis statement |

Example (abridged, seeded verification data, `range=30d`):

```json
{
  "generated_at": "2026-12-26T14:33:05+00:00",
  "alerts": { "total": 8, "avg_resolution_hours": 16.5, "...": "legacy fields unchanged" },
  "operations": {
    "period": { "key": "30d", "start": "2026-11-26T14:33:05+00:00", "end": "2026-12-26T14:33:05+00:00",
                "timezone": "UTC", "hours": 720, "rolling": true,
                "comparison": { "start": "2026-10-27T14:33:05+00:00", "end": "2026-11-26T14:33:05+00:00", "policy": "..." } },
    "calculated_at": "2026-12-26T14:33:05+00:00",
    "alerts_in_period": 7,
    "alerts_in_scope": 8,
    "alerts_in_previous_period": 1,
    "metrics": {
      "mttd_hours": { "key": "mttd_hours", "value": 296.73, "unit": "hours", "status": "OK",
                      "valid_count": 6, "invalid_count": 1, "missing_count": 0, "eligible_count": 7,
                      "coverage_pct": 85.71, "period": { "...": "..." }, "calculated_at": "...",
                      "basis": "MTTD = alert.created_at ...", "data_source": "a6_alerts.linked_event_ids, ...",
                      "source_event_selection": "earliest linked event_time among linked Agent 5 events",
                      "source_event_field": "CorporateRiskEvent.event_time" },
      "mttr_hours": { "key": "mttr_hours", "value": 12.0, "unit": "hours", "status": "OK",
                      "valid_count": 3, "invalid_count": 0, "missing_count": 4, "eligible_count": 7,
                      "coverage_pct": 42.86, "legacy_field": "alerts.avg_resolution_hours", "...": "..." },
      "false_positive_rate_proxy": { "key": "false_positive_rate_proxy", "value": 66.67, "unit": "percent",
                      "status": "OK", "numerator": 2, "denominator": 3, "valid_count": 3, "invalid_count": 0,
                      "missing_count": 0, "eligible_count": 3, "coverage_pct": 100.0,
                      "proxy": true, "proxy_outcome": "NO_MATERIAL_IMPACT", "resolved_alerts": 3, "...": "..." },
      "escalation_rate": { "value": 28.57, "status": "OK", "...": "..." },
      "alerts_last_24h": { "value": 3, "status": "OK", "window_start": "...", "window_end": "...",
                           "rolling_window_hours": 24, "...": "..." }
    },
    "lifecycle": { "by_status": { "NEW": 2, "ACKNOWLEDGED": 1, "INVESTIGATION_IN_PROGRESS": 1,
                                  "ACTION_REQUIRED": 0, "RESOLVED": 2, "CLOSED": 1 }, "total": 7, "open": 4, "...": "..." },
    "daily_volume": { "buckets": [{ "date": "2026-11-26", "total": 0, "by_severity": { "CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0 } }],
                      "total": 7, "start_date": "2026-11-26", "end_date": "2026-12-26", "timezone": "UTC",
                      "truncated": false, "days": 31, "max_buckets": 366 },
    "performance": { "acknowledgement_distribution": { "buckets": [ "..." ], "total_valid": 5, "unit": "hours" },
                     "resolution_distribution": { "buckets": [ "..." ], "total_valid": 3, "unit": "hours" },
                     "by_severity": [ "..." ], "by_trigger_rule": [ "..." ] },
    "heatmap": { "matrix": [["..."], "..."], "weekday_order": ["Mon","Tue","Wed","Thu","Fri","Sat","Sun"],
                 "hours": [0, "..."], "max_count": 3, "total": 7, "timezone": "UTC", "sufficient_data": true },
    "insights": [ { "code": "VOLUME_CHANGE", "kind": "OBSERVATION", "source": "STATISTICAL_RULE",
                    "ai_generated": false, "params": { "current": 7, "previous": 1, "change_pct": 600.0, "direction": "increased" }, "basis": "..." } ],
    "insights_meta": { "source": "STATISTICAL_RULE", "ai_generated": false, "llm_used": false,
                       "thresholds": { "material_relative_change_pct": 25.0, "min_observations_per_period": 2,
                                       "material_rate_change_pp": 10.0, "low_coverage_pct": 80.0 } },
    "data_quality": { "metrics": [ "..." ], "low_coverage_threshold_pct": 80.0, "notes": [ "..." ], "timezone": "UTC" }
  }
}
```

## 3. Data access and compatibility safeguards

- **No schema change:** no new tables, columns, indexes or migrations. All reads are from
  existing `a6_alerts` (and existing Agent 6 tables via the existing dashboard aggregation) plus
  a read-only `SELECT` on Agent 5 `corporate_risk_events.event_time` through
  `CorporateRiskEvent.event_id IN (...)` for the linked event ids of current/comparison period
  alerts.
- **No writes:** `operations.build_operations` performs no inserts/updates/deletes. Alert
  lifecycle statuses, timestamps, resolution outcomes, escalation levels and Agent 5 risk
  scores / risk levels / evidence confidence are untouched.
- **No duplicated alert lifecycle logic:** statuses, severities and resolution outcomes are
  imported from the existing Agent 6 `alerts` service constants (`STATUSES`, `OPEN_STATUSES`,
  `SEVERITIES`, `RESOLUTION_OUTCOMES`); no enum is extended or modified.
- **Backward compatibility:** every pre-A6-01 field of `/overview` keeps its value/type;
  `operations` is additive. `dashboard.dashboard()` keeps its previous positional behaviour and
  defaults to `range=30d` when called without new arguments.
- **Error handling:** 422 for invalid range/custom parameters; 404/409 behaviour of existing
  route helpers unchanged.
- **OpenAPI:** no schema component rename or removal. `/openapi.json` continues to expose the
  existing Agent 6 endpoints (the post-migration `CaseUpdate` compatibility shim is untouched).
- **Agent 5 contract:** untouched (no change to Agent 5 routes, models, services, schemas, DB
  records or the frozen Corporate Risk API Contract v1.0.0).
