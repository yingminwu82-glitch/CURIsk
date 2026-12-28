# Wave 2C — Module 03 Exposure Scenarios: Scenario Builder, Simulation, Stress, Sensitivity, Comparison

**Date:** 2026-12-27. **Scope:** Agent 6 Module 03 only (`services/scenarios.py`, new `services/scenario_network.py`, additive `a6_scenario_runs` table, Module 03 routes, `ScenarioAnalysisPage.tsx`, new `ScenarioStudio.tsx`, types/API/i18n, tests). Module 01 relationship network and Module 02 risk contribution are reused read-only via their services; existing `services/scenarios._compute` remains the single exposure-mapping engine.

## 1. What was built

| Requirement | Implementation |
| --- | --- |
| Scenario Builder | Extended create form and `ScenarioCreate` schema with: `network_depth` (0–3), `network_types`, `network_basis`, `network_min_confidence`, `affected_entities`, `exposure_change_pct` (−100..100), `duration_months` (0.25–120), `confidence_scale` (0–1.5), `severity` (LOW/MEDIUM/HIGH/CRITICAL → explicit dimension score shock mapping −10/0/+10/+20 when score_shock omitted), `event_types`, `event_window_days`, `user_assumptions` (list, labelled `USER_ASSUMPTION`). All user inputs stored in scenario `parameters` and `assumption_notes`. |
| Edit / copy / run / history / delete | `PATCH /scenarios/{id}` (edit name/description/parameters → re-runs and appends run), `POST /scenarios/{id}/duplicate` (new scenario + initial run), `POST /scenarios/{id}/run` (re-evaluates stored parameters, appends run, updates scenario latest result), `GET /scenarios/{id}/runs` (append-only history), `DELETE /scenarios/{id}` also removes its run history. Existing `POST/GET /entities/{id}/scenarios` and `DELETE /scenarios/{id}` preserved. |
| Scenario Simulation Engine | `compute_full_scenario`: reuses existing deterministic `scenarios._compute` for own-entity exposure mapping, adds exposure-change adjustment (`adjusted_potentially_affected_exposure`, `adjusted_estimated_loss`), duration-scaled estimated loss (linear user assumption, no discounting), severity-derived score shock when applicable, and network simulation. Network block: Module 01 graph (depth-limited/filtered) selects related enterprises (optionally limited by `affected_entities`); each enterprise evaluated with the same existing scenario rules; per-currency network totals (actual recorded exposure, scenario potentially affected, weighted potentially affected = adjusted × path_weight × confidence_scale, estimated loss, weighted estimated loss, duration-scaled weighted loss), entity table, top entities per currency; no cross-currency summing; missing values flagged partial, never zero-filled. |
| Module 02 reuse | Scenario network result embeds `risk_contribution_summary` produced by `risk_contribution.compute_risk_contribution` over the same relationship filters (concepts, per-currency totals, dimension decomposition, relationship-type breakdown, direct/indirect layers, top risk-weighted contributors). No duplicated risk-contribution math in Module 03. |
| Stress Testing | `POST /entities/{id}/scenarios/stress-test` (read-only, not persisted): Best Case (+10 threshold, affected fraction ×0.5, score shock −10 relative to base), Base Case (supplied base parameters), Worst Case (−10 threshold, affected fraction +0.25 capped at 1, score shock +10), plus up to 10 custom cases (`label`, parameter overrides validated against scenario parameter keys). Each case returns full scenario result + compact summary; deterministic and reproducible. |
| Sensitivity Analysis | `POST /entities/{id}/scenarios/sensitivity-analysis` (read-only): one-at-a-time sweeps over `dimension_threshold`, `affected_fraction`, `score_shock`, `loss_rate`, `exposure_change_pct`, `confidence_scale`, `duration_months`, `network_depth`; optional explicit `values` (≤20) or deterministic default sweeps; rows include values, summaries, per-currency network weighted totals, top entity, assumptions, gaps. Existing `POST /entities/{id}/scenarios/sensitivity` (threshold preview) preserved unchanged. |
| Scenario Comparison | `POST /entities/{id}/scenarios/compare` with 2–6 scenario ids of the same enterprise: baseline = first selected; per-scenario summary, deltas vs baseline (exposure/loss/adjusted/network weighted), parameter differences (`differs`), related-enterprise impact comparison per scenario/currency, risk contribution comparison (from stored scenario network summaries). Existing list `comparison` table preserved. |
| Persistence & isolation | New additive table `a6_scenario_runs` (`run_id`, `scenario_id`, `entity_id`, `run_number`, `parameters`, `result`, `data_nature`, `methodology_version`, `created_by`, `created_at`). Scenario results remain hypothetical simulations stored separately; no real exposure/Agent 5/Agent 6 assessment records are modified. Cross-entity compare/affected entity validation rejects foreign/unreachable ids. |
| Frontend | `ScenarioAnalysisPage.tsx`: create form extended with network/assumption fields; renders `ScenarioStudio.tsx` for selected scenario: adjusted/duration KPIs, assumption notes, network entity/currency/top tables, Module 02 risk-contribution summary tables, Edit/Duplicate/Run-again actions, edit form, run history table, Stress Testing table (run + results), Sensitivity Analysis controls/table/notes, Scenario Comparison Studio (multi-select 2–6, compare table, parameter differences, related-enterprise comparison, risk contribution comparison), separation/causation notes. |
| i18n | All new UI keys added to zh-CN and zh-TW (242 additive entries including shared relation-type/dimension labels); zh-CN rendering verified in E2E D1. |

## 2. Determinism / reproducibility

- All engines are deterministic arithmetic over stored records and supplied parameters; no randomness, no ML, no external calls.
- Same scenario parameters re-run → identical `result` (verified in backend test C4 run comparison and stress/sensitivity repeat comparisons; JSON response returns deterministic ordering).
- Every persisted run stores the exact input `parameters` and `result`, so results are traceable to inputs and `methodology_version`.

## 3. Verification

- New backend tests `tests/test_agent6_scenario_studio.py` (5 tests): network simulation with exposure change/duration/confidence scale and expected per-entity/network math; affected_entities/severity-derived shock/user assumptions/validation; stress cases/custom/read-only/determinism; sensitivity sweeps/monotonicity/validation; comparison/parameter diffs/entity & risk contribution comparison/isolation.
- Existing `tests/test_agent6.py` scenario tests pass unchanged (base result contract preserved: `labels` unchanged; new fields additive).
- Results: Module 03 new tests 5 passed; all Agent 6 backend tests **71 passed**; full backend **259 passed, 2 failed** (historical baseline only); `tsc --noEmit` clean; `npm run build` success; targeted Playwright `p22_wave2_modules_01_03_e2e.py` **23/23** (Module 03 checks C1–C8, D1 zh-CN).

## 4. Files changed (Module 03)

- Backend: `models.py` (additive `A6ScenarioRun`), `schemas.py` (`ScenarioCreate` additive fields, `ScenarioUpdate`, `ScenarioDuplicateRequest`, `ScenarioRunRequest`, `ScenarioCompareRequest`, `StressTestRequest`, `SensitivityAnalysisRequest`), new `services/scenario_network.py`, `services/scenarios.py` (create uses full engine and records initial run; delete removes runs; new helpers), `routes.py` (new endpoints), new `tests/test_agent6_scenario_studio.py`.
- Frontend: `ScenarioAnalysisPage.tsx`, new `ScenarioStudio.tsx`, `types/agent6.ts`, `services/agent6Api.ts`, i18n dictionaries.

## 5. Deployment / rollback

- New table `a6_scenario_runs` auto-created by existing `Base.metadata.create_all` at startup; existing `a6_exposure_scenarios` table/columns unchanged; no migration needed.
- Rollback: drop `a6_scenario_runs` (existing scenario rows remain); existing scenario result rows created before Wave 2C remain compatible (base fields unchanged; new fields absent until re-run).
- Existing stored scenarios without run history: first `/run` or edit creates run #1.

## 6. Limitations

- Severity mapping (−10/0/+10/+20) and linear duration scaling are explicit user assumptions, not Agent 5 probabilities or calibrated loss models.
- Network exposure simulation attributes related-enterprise exposure by enterprise path weight; it does not model ownership percentages, guarantees enforcement, or risk transmission probabilities.
- Stress/sensitivity endpoints are stateless/read-only previews; to persist a case, create/edit a scenario with those parameters.
- Custom stress cases accept scenario parameter keys only; arbitrary formula/DSL scenarios are not supported.
- No authentication/authorization (existing platform limitation); no production data altered.

## 7. Wave 2D-01 / 2D-04 / 2D-05 addendum (SV-01, SV-04, SV-05, SV-07)

- **`event_window_days` is now effective (SV-01):** scenario event contribution (`result.event_contribution`, plus the embedded Module 02 `network.risk_contribution_summary.by_event`) filters Agent 5 snapshot context events by all applicable conditions:
  1. **Scope:** origin enterprise + relationship-network enterprises included in the scenario (after depth/type/basis/min_confidence and `affected_entities` selection); unrelated/excluded enterprises are never included.
  2. **Event types:** `event_types` (normalized lowercase) when supplied.
  3. **Time window:** when `event_window_days` is supplied, `event_time` must fall in the **inclusive UTC window** `[reference_time − event_window_days days, reference_time]`, where `reference_time` is the origin enterprise's latest `AssessmentSnapshot.created_at` (deterministic, not wall-clock `now`). Missing/unparseable `event_time` is never treated as inside the window; such events are excluded and counted. Without `event_window_days`, no time filter is applied (old scenarios and stored results remain compatible).
  4. **Explanation:** `event_contribution.filter` reports `event_types`, `event_window_days`, `window_applied`, `time_basis`, `reference_time`, `window_start`, `window_end`, `timezone=UTC`, `boundary_policy`, `scoped_entity_ids`, totals/excluded counts (`events_total_before_filter`, `events_excluded_by_type`, `events_excluded_by_time_window`, `events_excluded_missing_time`, `events_included`); scenario `assumption_notes` explains the applied window or why it could not be anchored. Frontend create/edit forms expose event types and window days, and results display scoped rows/filter chips.
- **PATCH / run null semantics (SV-05):** `edit_scenario` / `run_scenario` distinguish omitted fields (keep stored value), supplied values (update), and explicit `null` via `model_fields_set`/`exclude_unset`: required fields (`name`, `scenario_type`, `dimension_threshold`, `affected_fraction`) reject `null` with 422; `network_depth: null` resets to default 0; nullable parameters and optional lists clear the stored override so defaults apply (e.g. `loss_rate`, `score_shock`, `severity`, `event_window_days`, `event_types`, `affected_entities`, `user_assumptions`, thresholds). PATCH and `/run` use the same helper and semantics.
- **Base result reuse (SV-07):** `_network_block` receives the already-computed base origin result from `compute_full_scenario` and no longer calls `scenarios._compute` a second time for the origin; related enterprises are still evaluated once each. API outputs/numbers unchanged.
- **Frontend result type (SV-04):** `A6StressCase.result` in `types/agent6.ts` is typed as `A6ScenarioResult` (the actual `compute_full_scenario` shape, without saving-only `scenario_id/name/created_at`), not `A6Scenario`.
