# Wave 1C — Test Report (INT-04)

**Date:** 2026-12-27. All tests run against the current working tree after implementation. No existing test was modified/deleted/skipped.

## 1. New regression tests (written first, confirmed failing before implementation)

File: `backend/tests/test_agent6_dashboard.py` (appended after existing MTTD tests; 12 existing tests untouched)

### `test_mttd_isolates_linked_events_to_alert_enterprise`
- Seeds same-enterprise events (E-DASH: `ev-ok` NOW-13h, `ev-old` NOW-15h), foreign events (E-OTHER: `ev-foreign` NOW-20h, `ev-foreign-late` NOW-2h).
- Alerts:
  - `n1` E-DASH → `ev-ok` → 3h valid;
  - `n2` E-DASH → `ev-ok` + `ev-old` → earliest same-enterprise → 5h valid;
  - `x1` E-DASH → `ev-foreign` only → **missing** (previously would be 10h valid);
  - `x2` E-DASH → `ev-ok` + `ev-foreign` → uses `ev-ok` only → 3h valid (never foreign 10h);
  - `x3` E-DASH → `ev-foreign-late` (time after alert creation) → **missing**, not invalid (previously cross-enterprise leak would make invalid);
  - `o1` E-OTHER → `ev-foreign` → 10h valid (other enterprise uses its own event normally).
- Asserts MTTD: valid 4, invalid 0, missing 2, eligible 6, value 5.25, coverage 66.67, `cross_enterprise_event_reference_count == 3`, `source_event_selection` startswith "earliest linked event_time".
- Directly calls `operations.load_linked_event_times`: asserts `("E-DASH","ev-foreign")` and `("E-DASH","ev-foreign-late")` absent, `("E-OTHER","ev-foreign")` and `("E-DASH","ev-ok")` present; per-alert `compute_mttd` results: `x1 None`, `x3 None`, `x2 3.0`, `n2 5.0`, `o1 10.0` (no duplicate counting).

### `test_mttd_cross_enterprise_and_missing_entity_reference_quality`
- Events for E-DASH and E-OTHER; alerts: empty link list, ghost event id, cross-enterprise event, alert with `entity_id=None` linking an existing same-named event, alert with `entity_id=""` linking existing event.
- Asserts all 5 are **missing** (valid 0, invalid 0, missing 5, eligible 5, status INSUFFICIENT_DATA, value None, coverage 0.0), `cross_enterprise_event_reference_count == 1` (only the cross-enterprise reference; missing/blank-enterprise alerts not counted).
- Pure helper assertions:
  - `compute_mttd` with alert `entity_id=None` or `""` and legacy `{"ev1": time}` → missing, never valid (enterprise missing cannot bypass isolation);
  - enterprise-keyed map `{("E-DASH","ev1"): t1, ("E-OTHER","ev2"): t2}` → alert E-DASH uses only `ev1` (1.0h, not earliest foreign);
  - map containing only `("E-OTHER","ev9")` → E-DASH alert linked `ev9` → missing.

**Red phase evidence (before implementation):** both new tests failed:
- isolation test: cross-enterprise event was used (`value` / valid counts wrong);
- quality test: `assert m["value"] is None` failed with `4.0 is None` (the cross-enterprise event leaked into MTTD).

**Green phase:** both pass after implementation.

## 2. Backend results

| Command | Result |
| --- | --- |
| `pytest tests/test_agent6_dashboard.py -q` (Module 07) | **14 passed** (12 existing + 2 new) |
| Focused Agent 6 (clusters + agent6 + similar + dashboard) | **61 passed** (59 Wave 1B baseline + 2 new) |
| Full backend `pytest -q` | **249 passed, 2 failed** (141.19s) |

Historical baseline failures unchanged and not attributed to this wave:
1. `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`
2. `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`

Other KPI regression is covered by the 12 existing Module 07 tests (all passing): MTTR, acknowledgement, FPR proxy, escalation rate, rolling 24h, daily volume, heatmap, distributions, insights, overview API range filtering/backward compatibility, direct dashboard call with fixed now/empty data. No formulas or inputs for those KPIs were changed.

## 3. Frontend checks

No frontend source was modified. Required baseline checks run:

| Command | Result |
| --- | --- |
| `npx tsc --noEmit -p tsconfig.json` | Clean (exit 0) |
| `npm run build` | Success (16.82s; existing chunk-size advisory only) |

Playwright suites were not re-run this wave because no frontend/UI code or API contract changed (additive metric field only; existing `/overview` tests pass). Wave 1B reference baselines remain: p19 73/73, p20 18/18, p21 9/9 from the preceding wave.

## 4. Data / environment

- Tests use the standard pytest isolated test DB (`conftest.py` fixture creates/drops schema); no production DB access in this wave.
- Production DB `backend/fraud_radar.db` hash prefix `017df9e695452062`, size 4,104,192 bytes — unchanged.
- No verify server/DB created in this wave; no dependency installed.
