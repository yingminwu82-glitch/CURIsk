# A6-01 — Test Report

Date of verification: 2026-12-26
Environment: Windows 11, project `C:\Users\yingm\Desktop\FraudRadar-Agent5`,
Python `C:\Users\yingm\AppData\Local\Python\bin\python.exe`, Node/npm from the existing frontend
toolchain. Verification server ran with `DATABASE_URL=sqlite:///./verify_fraud_radar.db` (a
disposable copy of `fraud_radar.db`) so the production database was never written; the copy was
deleted after verification. Original `fraud_radar.db` SHA-256 prefix `017df9e695452062` / size
4,104,192 bytes was unchanged before and after.

## 1. Backend tests

### 1.1 Baseline before A6-01 (recorded before changes)

```
cd backend
python -m pytest -q
→ 196 passed, 2 failed
```

Pre-existing failures (unrelated to Agent 6 / A6-01):

1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`
   (expects literal `"IP Reputation"` in the mock answer, actual text is `"Ip Reputation"`).

These two failures were present before any A6-01 change and were not caused or "fixed" by this
task (out of scope).

### 1.2 New A6-01 focused tests — `backend/tests/test_agent6_dashboard.py`

12 tests (all passing):

1. `test_mttd_selection_missing_invalid_coverage_and_future_exclusion` — earliest linked event
   selection; missing/invalid handling; coverage 50.0%; future-dated exclusion; no-event alert
   missing.
2. `test_mttd_no_observations_states` — `INSUFFICIENT_DATA` vs `NOT_AVAILABLE`, null values.
3. `test_mttr_and_acknowledgement_valid_invalid_missing` — MTTR / acknowledgement durations,
   negative invalid, missing, actual zero acknowledgement.
4. `test_false_positive_rate_proxy` — 50.0% proxy, numerator/denominator, invalid/missing
   outcomes, actual 0.0% zero, zero resolved alerts → `NOT_AVAILABLE`.
5. `test_escalation_rate_distinct_alerts_and_zero_population` — dedup by `alert_id`, rate
   calculation, zero population state.
6. `test_alerts_last_24h_rolling_window_excludes_future` — rolling window boundaries and
   exclusion.
7. `test_daily_volume_zero_fill_order_boundaries_and_custom_range` — zero-filled daily buckets,
   ordering, custom date span, `all` range start.
8. `test_heatmap_distributions_and_performance_groups` — weekday/hour matrix, duration
   distributions, by-severity fixed keys including zero rows, by-category.
9. `test_insights_volume_change_thresholds_and_grounding` — volume/MTTD/MTTR/ack/FPR/escalation
   change rules, no-baseline, insufficient comparison, time concentration, `all` no comparison.
10. `test_insights_low_coverage_and_unavailable_metrics` — low coverage (< 80%) and
    unavailable/insufficient metrics insights.
11. `test_overview_endpoint_range_filtering_and_backward_compatibility` — legacy keys/values
    preserved, default `30d`, `24h`/`7d`/`90d`/`all`/`custom` filtering, period MTTR vs legacy
    all-time MTTR, 422 validation (unknown range, custom missing dates, end < start, span > 366,
    dates without custom), entity scoping.
12. `test_dashboard_direct_call_with_fixed_now_and_empty_data` — direct service call with fixed
    `now`, zero-filled empty period, invalid range raises `ValueError`.

### 1.3 Agent 6 suite

```
python -m pytest tests/test_agent6_dashboard.py tests/test_agent6.py -q
→ 20 passed in 16.52s
```

(12 new A6-01 tests + 8 pre-existing Agent 6 tests.)

### 1.4 Full backend regression suite (after backend changes)

```
python -m pytest -q
→ 2 failed, 208 passed in 78.00s
```

- Added A6-01 tests: +12 (196 → 208 passed).
- Same 2 pre-existing failures as baseline, unchanged (listed in §1.1).
- No new backend failures introduced.

## 2. Frontend checks

### 2.1 TypeScript

```
cd frontend
npx tsc --noEmit -p tsconfig.json
→ no output (clean)
```

`npm run build` (`tsc -b && vite build`) also succeeded:

```
✓ 2587 modules transformed.
dist/index.html                   0.43 kB │ gzip:   0.30 kB
dist/assets/index-*.css         135.33 kB │ gzip:  25.11 kB
dist/assets/index-*.js        2,199.67 kB │ gzip: 625.43 kB
✓ built in ~15s
```

(Vite's >500 kB chunk-size notice is informational and pre-existing.)

### 2.2 Existing frontend unit tests

```
node --test tests/intel.test.mjs
→ tests 8, pass 8, fail 0
```

### 2.3 Translation completeness

Script extraction of all `t('…')` literals + metric metadata keys from
`OperationsIntelligence.tsx` (155 keys after excluding keys already present) against both
`zh-CN.ts` and `zh-TW.ts`:

```
total extracted 155
missing 0
tw missing same? True
```

144 new keys were added to each dictionary; all previously existing Agent 6 keys remain.

## 3. Browser (Playwright, headless Edge) verification

Verification workspace (outside repo): `C:\Users\yingm\AppData\Local\Temp\agent5_audit\`.
Scripts drive the real FastAPI app serving the built `frontend/dist` at `http://127.0.0.1:8000`.
Stateful Agent 6 demo tests require a clean demo scope; the disposable verify DB was reset from
`fraud_radar.db` and cleaned with `cleanup_agent6_demo.py` before each clean-state run.

### 3.1 A6-01 dedicated verification — `p17_agent6_ops_test.py`

Dataset: HYPOTHETICAL demo entity with 3 demo alerts + 5 disposable verification alerts seeded
into `verify_fraud_radar.db` only (varied dates: 3 days, 10 days, 20 days, 45 days ago; varied
severities/statuses/outcomes/escalation; varied weekdays/hours), giving 8 alerts in scope and
7 in the default 30-day period.

Result: **109/109 checks passed** (0 failures; no console/page errors; no unexpected HTTP ≥ 400).

Coverage groups:

- **A. 5.1 overview (17 checks):** section order above preserved legacy dashboard; all seven
  sections present; default 30d period + counts (7 in period / 8 in scope / 1 previous);
  comparison label; UTC + future-date basis; six KPI cards with exact values, statuses,
  sample/coverage counts; tooltip titles; MTTD/FPR/rolling-24h detail panels (formula, period,
  calculated at, data source, observation counts, `2 / 3 = 66.67%`, proxy note, rolling window);
  toggle-close.
- **B. 5.2 trend (9 checks):** Recharts SVG + stacked bars; severity legend; x-axis ticks;
  date chips limited to dates with actual alerts (4, none fabricated); click date bucket opens
  drilldown with 3 matching alerts and period filter; drilldown Open opens existing
  `AlertDetailDrawer`; clear filter; severity distribution chips 3/2/1/1; clicking CRITICAL
  filters 3 alerts in period.
- **C. 5.3 lifecycle (4 checks):** donut rendered; only six existing statuses; actual counts
  NEW 2 / ACK 1 / INVEST 1 / ACTION 0 / RESOLVED 2 / CLOSED 1 + total 7; clicking RESOLVED
  filters the exact 2 seeded resolved alerts.
- **D. 5.4 performance (6 checks):** acknowledgement + resolution distribution charts rendered;
  by-severity table with four rows and null-safe averages/sample counts (`— n=0` for CRITICAL);
  by-category table (6 rows) and category bars; clicking category filters 2 alerts.
- **E. 5.5 heatmap (6 checks):** 168 cells; Mon–Sun rows; top cell matches backend max; zero
  cell blank with `0 alert(s)` title; legend/period/total; click top cell filters 3 alerts;
  click zero cell returns empty drilldown (`0 matching alert(s)`).
- **F. 5.6 data quality (4 checks):** 6 metric rows; valid/invalid/missing/coverage match
  backend; FPR proxy explanation explicit; basis notes (missing ≠ zero, coverage formula,
  80% threshold, rolling 24h independence, no fabricated values).
- **G. 5.7 insights (7 checks):** deterministic insight codes for 30d; "Statistical rule · not
  AI-generated" label + no-LLM subtitle; volume change +600.00% (7 vs 1); time concentration
  grounded in backend weekday/hour totals; low coverage names MTTR (43%) and acknowledgement
  (71%) below 80%; threshold footer; insufficient-comparison insight uses localized metric
  names (no raw aliases).
- **H. range filtering / backend queries / states (23 checks):**
  - 24h: request URL contains `range=24h`; period label `Last 24 hours`; 3 alerts; MTTR
    `Insufficient Data` (0 valid of 3, 3 missing) and FPR `Not Available` (0 eligible) with
    matching status chips; escalation `0.00%` still `Available` (actual zero distinct from
    null); rolling 24h remains 3; 2 daily UTC buckets; `METRICS_NOT_AVAILABLE` insight text
    names MTTR/FPR states.
  - 7d: request `range=7d`; 4 alerts vs 2 previous; MTTD 371.54 h, ack 0.50 h, escalation
    25.00%, MTTR/FPR null states; comparison insights generated (VOLUME_CHANGE, MTTD_CHANGE,
    ACK_TIME_CHANGE, ESCALATION_RATE_CHANGE) with direction/%/samples/percentage-points text;
    8 daily buckets; lifecycle total 4.
  - loading: delayed route + MutationObserver confirmed `Updating…` rendered while the
    backend request was in flight.
  - 90d: 8 alerts, MTTD 296.73 h (6 valid / 1 invalid / 1 missing), MTTR 16.50 h, FPR 50.00%,
    escalation 37.50%.
  - error: aborted overview request shows `a6-error`; switching range after unroute recovers
    and restores data.
  - custom range: inputs appear; end < start rejected locally with message and no request;
    > 366 days rejected; missing date rejected; valid `2026-12-01..2026-12-10` request carries
    `range=custom&start_date=…&end_date=…`; 1 alert, 10 daily buckets, only `2026-12-06` chip,
    MTTR 6.00 h, FPR 100.00%, escalation 0.00%, MTTD `Insufficient Data`, lifecycle total 1.
- **I. scope empty state (5 checks):** selected entity with no alerts
  (`HYPOTHETICAL-IMPACT-DEMO-2`): five KPIs `Not Available`, rolling 24h `0`; trend/lifecycle/
  heatmap empty messages; distribution and category tables empty without fake values; empty
  insights are DATA_QUALITY only; switching back restores 7 alerts in period.
- **J. legacy dashboard preserved (3 checks):** all pre-existing section test ids present;
  legacy alerts-total KPI and legacy acknowledgement/resolution averages still present and
  separately labelled.
- **K. Simplified Chinese (13 checks):** all seven section titles; KPI labels/values/unit;
  weekday rows (周一…周日); heatmap legend/instructions; FPR detail formula/source/numerator/
  proxy note localized; insight sentences + low coverage labels + non-AI chip; no fallback
  English headings; performance/quality table localization; 24h `数据不足`/`不可用`/`0.00%`
  with `可用`; unavailable-metric insight localized; drilldown label/counts/clear localized
  (`状态: 已解决`, `匹配 2 条告警`); custom validation message localized; storage key
  `curisk_agent6_language=zh-CN` and Agent 5 key untouched (`zh-TW`).
- **L. Traditional Chinese (8 checks):** all seven section titles; KPI labels/unit/weekday
  (週六); no Simplified fallback headings; FPR detail formula; insight translations + non-AI
  label; storage/isolation; 24h `資料不足`/`不可用`/`0.00%`/`可用`; switching back to English
  restores English headings/values.
- **M. mobile 390×844 (2 checks):** no horizontal page overflow (`scrollWidth − innerWidth ≤ 1`);
  KPI card and heatmap grid still rendered; screenshot captured.
- **N. console/HTTP (2 checks):** no browser console/page errors; no unexpected HTTP ≥ 400.

Screenshots produced: `a6_01_ops_desktop_top.png`, `a6_01_ops_empty_scope.png`,
`a6_01_ops_zh_cn.png`, `a6_01_ops_zh_tw.png`, `a6_01_ops_mobile.png`, and per-section captures
`a6_01_ops_sec_a6-ops-{trend,lifecycle,performance,heatmap,quality,insights}.png` (visual
inspection confirmed clean dark-theme layout, heatmap grid, zero cells and insight list; UTC
labels matched server UTC timestamps).

### 3.2 Existing Agent 6 regressions (final build, clean demo state)

```
python p15_agent6_test.py  → 115/115 checks passed
python p16_agent6_i18n_test.py → 78/78 checks passed
```

Note: p15 and p16 are stateful Agent 6 demo workflows and were run against a clean demo scope
(reset from `fraud_radar.db` + `cleanup_agent6_demo.py` before each script). Running p16 after
p15 without cleanup fails on stale demo state (expected for those pre-existing scripts, unrelated
to A6-01; confirmed clean-state p16 is 78/78).

### 3.3 Existing Agent 5 regression (final build)

```
python p14_module04_test.py → 66/66 checks passed
```

(The script reports one pre-existing benign 404 resource console line; its own totals are
66 passed / 0 failed.)

### 3.4 Known stale Playwright checks from before A6-01 (not rerun as acceptance gates)

`p13e_i18n_test.py` (34/35) and `nav_test.py` (47/51) were already stale relative to the earlier
Phase 14 Agent 5 monitoring redesign (assertions on the removed `.mon-workspace` embedded
workspace); they are unrelated to Agent 6 / A6-01 and remain outside this task's scope.

## 4. Summary table

| Check | Result |
| --- | --- |
| Backend full pytest | **208 passed, 2 failed (pre-existing baseline failures)** |
| Agent 6 pytest (`test_agent6_dashboard.py` + `test_agent6.py`) | **20 passed** |
| A6-01 new backend tests | **12 passed** |
| `npx tsc --noEmit` | **clean** |
| `npm run build` | **success** |
| `node --test tests/intel.test.mjs` | **8/8 passed** |
| A6-01 Playwright (`p17_agent6_ops_test.py`) | **109/109 passed** |
| Agent 6 English regression (`p15`) | **115/115 passed** |
| Agent 6 i18n regression (`p16`) | **78/78 passed** |
| Agent 5 Module 04 regression (`p14`) | **66/66 passed** |
| i18n dictionary completeness (new keys) | **0 missing in zh-CN and zh-TW** |
| Production DB untouched | **hash `017df9e695452062`, 4,104,192 bytes unchanged** |
