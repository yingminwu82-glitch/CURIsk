# Wave 2D — Agent 6 Modules 01–03 Fix Report

**Date:** 2026-12-27. **Scope:** Agent 6 Module 01 (relationships), Module 02 (risk contribution / dimension decomposition), Module 03 (scenarios / event contribution), plus additive Agent 6 schemas/routes/models/frontend types/API/i18n/tests/docs. No Agent 1–5, Module 04–07, Orchestrator, Main Dashboard, shared systems, `transaction_fraud_v1`, frozen Agent 5 Corporate Risk API, dependencies, `.env` or production database changes.

## 1. Fixes by issue

| ID | Issue | Fix |
| --- | --- | --- |
| 2D-01 / SV-01 | Module 03 `event_window_days` accepted/persisted but never effective | Implemented `risk_contribution.compute_event_contributions(db, entity_ids, *, event_types, event_window_days, reference_time)` and scenario-scoped `scenario_network._scenario_event_contribution`. Events must satisfy: allowed enterprise scope (origin + included relationship-network enterprises after depth/type/basis/min_confidence/`affected_entities`), `event_types` (when supplied), and time window (when supplied). **Time basis:** Agent 5 snapshot context `event_time`, parsed as UTC; **reference:** origin latest `AssessmentSnapshot.created_at` (deterministic, not wall-clock now); **window:** inclusive UTC `[reference_time − N days, reference_time]`; missing/unparseable `event_time` is excluded and counted when a window is requested, never treated as inside. Old scenarios without `event_window_days` keep legacy no-time-filter behaviour. Result includes top-level `event_contribution` (rows + `filter` + gaps + scope note), embedded Module 02 `network.risk_contribution_summary.by_event` with `event_filter`, stress/sensitivity/comparison summaries include `event_contribution_summary`, and scenario `assumption_notes` explain the applied/unanchored window. Frontend create/edit forms expose `event_types` + `event_window_days`; Scenario Studio shows filtered event rows, scope and filter chips; Module 02 RiskContributionPanel exposes optional event window days and filter chips. |
| 2D-02 / SV-02 | Module 02 `SCORE_ONLY_NO_EXPOSURE` fallback unreachable when no facility/currency exists | Top-level additive `dimension_decomposition` always returned. When no valid recorded exposure exists (`has_recorded_exposure=false`, `has_exposure_weighted_contribution=false`), `mode=SCORE_ONLY_NO_EXPOSURE`; if there is no exposure currency at all, rows are the origin enterprise's Agent 5 snapshot dimension-score shares; if a currency exists without valid outstanding, per-currency `by_dimension` and top-level flags report `SCORE_ONLY_NO_EXPOSURE` with no fabricated rows/currency. `is_expected_loss=false`, `is_actual_economic_loss=false`, basis/note explicitly state score-only, not exposure-weighted, not expected/actual economic loss. Existing valid-exposure output, multi-currency isolation, direct/indirect layers and relation/event decomposition unchanged; machine-readable flags added to `by_dimension` and top-level. Frontend shows fallback block/flags/note. |
| 2D-03 / SV-06 | Relationship active-duplicate race only application-level; no DB constraint; potential 500 on conflict | Added SQLite partial unique index `uq_a6_entity_relationships_active` on `(source_entity_id, target_entity_id, relationship_type) WHERE status = 'ACTIVE'` to `A6EntityRelationship` ORM (`create_all` creates it for new DBs). For existing deployments, explicit idempotent migration `relationships.ensure_relationship_active_unique_index(db)` runs before relationship reads/writes: if the index is missing, it deterministically keeps the lowest-id (oldest) ACTIVE row per triple, deactivates newer ACTIVE duplicates as `INACTIVE` (rows preserved, explanatory note appended, no deletion), leaves historical `INACTIVE` rows and reverse/BIDIRECTIONAL tuples untouched, then creates the partial unique index. App-level friendly 409 pre-check retained. `IntegrityError` on create/update mapped inside service to safe `RuntimeError` (409), and route `_errors()` also maps any stray `IntegrityError` to a safe generic 409 without SQL/parameters. |
| 2D-04 / SV-04 | `A6StressCase.result` TS type wrongly `A6Scenario` (requires scenario_id/name/created_at) | Added reusable `A6ScenarioResult` interface matching `compute_full_scenario` (base result + additive builder/network/event fields; saved metadata optional) and changed `A6StressCase.result: A6ScenarioResult`. Added supporting interfaces `A6EventContribution`, `A6EventContributionFilter`, `A6DimensionDecomposition`; existing UI usages type-check unchanged. |
| 2D-04 / SV-05 | `ScenarioUpdate` explicit `null` indistinguishable from omitted; PATCH null was no-op | `edit_scenario` / `run_scenario` use a shared `_apply_scenario_param_updates` with `exclude_unset`/`model_fields_set` semantics: omitted keeps old value; supplied value updates; explicit `null`: required fields (`name`, `scenario_type`, `dimension_threshold`, `affected_fraction`) → 422; `network_depth` resets to default 0; other nullable parameters and optional lists clear the stored override so defaults apply. PATCH and `/run` are consistent; old client payloads (omitted fields) unchanged. |
| 2D-05 / SV-03 | Misleading "Euler-style additive decomposition" wording | Rewrote `risk_contribution.py` module docstring, `WEIGHTED_IMPACT_BASIS`, `DIMENSION_BASIS`, `by_event.basis`, top-level `basis` and docs to state deterministic **linear weighted component contribution** `recorded_outstanding × (Agent 5 risk_score / 100) × path_weight`; explicitly not Euler/covariance marginal risk, not Riskfolio-Lib finite-difference derivative, not probability/expected loss/VaR/CVaR/causal. Formulas and numeric outputs unchanged. |
| 2D-05 / SV-07 | Base origin scenario computed twice in `compute_full_scenario` + `_network_block` | `_network_block` accepts `base_origin_result`; `compute_full_scenario` passes the already-computed base result; origin is computed once, related entities once each. API outputs/numbers unchanged. |

## 2. Files changed

**Backend**
- `backend/app/agents/agent6/models.py` — `A6EntityRelationship.__table_args__` partial unique index.
- `backend/app/agents/agent6/routes.py` — `IntegrityError` → 409 safe mapping; `risk-contribution` optional `event_window_days` query param.
- `backend/app/agents/agent6/services/relationships.py` — migration helper `ensure_relationship_active_unique_index`, calls from create/update/list, IntegrityError handling.
- `backend/app/agents/agent6/services/risk_contribution.py` — event window helpers/filtering, metadata/exclusions, top-level score-only dimension decomposition fallback + flags, terminology.
- `backend/app/agents/agent6/services/scenario_network.py` — scenario event contribution scope/filter, assumption notes/summary, explicit-null update helper, base result reuse.
- `backend/tests/test_agent6_relationships.py` — Wave 2D-03 tests (concurrency API 201/409, different type/source/target/reverse, inactive rows, DB constraint, safe 409 mapping, legacy migration + idempotency + create_all index).
- `backend/tests/test_agent6_risk_contribution.py` — fallback variants tests + terminology test + existing assertion updates.
- `backend/tests/test_agent6_scenario_studio.py` — event window/types/scope/backward compatibility, boundary/missing-time helper tests, PATCH/run null semantics, base reuse count test; `_event` helper accepts `datetime`.

**Frontend**
- `frontend/src/agents/agent6/types/agent6.ts` — `A6ScenarioResult`, event/fallback/decomposition types, additive response fields, `A6Scenario.event_contribution`.
- `frontend/src/agents/agent6/services/agent6Api.ts` — `riskContribution` optional `eventWindowDays`.
- `frontend/src/agents/agent6/RiskContributionPanel.tsx` — event window input, event filter chips, dimension fallback block/flags/table.
- `frontend/src/agents/agent6/ScenarioAnalysisPage.tsx` — create form event types/window days.
- `frontend/src/agents/agent6/ScenarioStudio.tsx` — edit form event types/window days with explicit-null clearing, event contribution result block.
- `frontend/src/agents/agent6/i18n/zh-CN.ts`, `zh-TW.ts` — 26 additive UI keys.

**Docs**
- `docs/agent6/modules_01_03_optimization/WAVE_2B_MODULE_02_REPORT.md` (addendum).
- `docs/agent6/modules_01_03_optimization/WAVE_2C_MODULE_03_REPORT.md` (addendum).
- `docs/agent6/modules_01_03_optimization/OPEN_SOURCE_INTEGRATION.md` (terminology correction).
- This file.

No changes to `requirements.txt`/`package.json`, Agent 5, Modules 04–07, Orchestrator, Main Dashboard, shared systems, `transaction_fraud_v1`, frozen Corporate Risk API contract.

## 3. API / Schema / TypeScript changes (all additive / compatibility-preserving)

- **Module 02** `GET /api/agent6/entities/{entity_id}/risk-contribution`: new optional query `event_window_days` (int 1..3650; 422 out of range); new top-level response keys `has_recorded_exposure`, `has_exposure_weighted_contribution`, `dimension_decomposition` (`mode`, flags, `rows`, `basis`, `note`); `by_dimension` adds `has_exposure_weighted_contribution`, `is_expected_loss`, `is_actual_economic_loss`; `by_event` adds `filter` and updated basis. Existing fields/semantics preserved.
- **Module 03** scenario result: new top-level `event_contribution` (`rows`, `filter`, `scope_note`, `gaps`, `basis`, `scoped_entity_ids`); `network.risk_contribution_summary` adds `event_filter`, `dimension_decomposition`; stress/sensitivity/comparison summaries add `event_contribution_summary`; assumption notes may include window explanation. `ScenarioUpdate` / `run` explicit-null semantics documented above (422 for required-field null; otherwise clear/reset). Existing stored scenarios without new fields remain readable and re-runnable.
- **Module 01** relationship responses unchanged. Duplicate active create/update → 409 (friendly message or safe DB conflict message). New index not exposed in API payload.
- **TypeScript:** `A6StressCase.result: A6ScenarioResult`; new optional result/contribution fields; `riskContribution` options `eventWindowDays`.

## 4. Database constraint and migration plan

- Constraint: SQLite partial unique index `uq_a6_entity_relationships_active` on `a6_entity_relationships (source_entity_id, target_entity_id, relationship_type)` `WHERE status = 'ACTIVE'`. Allows any number of `INACTIVE` historical rows; reverse tuples and different relationship types remain distinct; `BIDIRECTIONAL` direction remains a property of the stored row, not a second index key.
- New databases: SQLAlchemy `Base.metadata.create_all` creates the index from the ORM model.
- Existing databases: `create_all` does not alter existing tables, so `ensure_relationship_active_unique_index` performs an explicit, idempotent, in-place incremental migration on first Module 01 relationship operation (or direct call): detects missing index via SQLAlchemy inspector; groups duplicate ACTIVE triples; keeps `MIN(id)` (oldest) canonical; updates newer duplicates to `status='INACTIVE'` with appended migration note (no delete); creates the unique index if not exists; commits. Safe to re-run (returns `applied: false` once index exists). Verified in isolated temp SQLite DB in tests.
- Operations note: production DB was not migrated or touched in this task; the migration is applied at runtime on the deployment DB when Module 01 relationship endpoints/services are used. Back up the SQLite DB before first deployment run as standard practice. Rollback of code leaves the index in place (harmless); dropping the index is `DROP INDEX uq_a6_entity_relationships_active;` (not done automatically).

## 5. Tests and real results

- `python -m pytest tests/test_agent6_relationships.py -q` → **7 passed** (includes 3 new Wave 2D-03 tests).
- `python -m pytest tests/test_agent6_risk_contribution.py tests/test_agent6_scenario_studio.py tests/test_agent6_relationships.py tests/test_agent6.py -q` → **28 passed**.
- `python -m pytest tests/test_agent6*.py -q` → **81 passed**.
- `python -m pytest -q` (full backend, isolated test DB) → **269 passed, 2 failed**; the two failures are the pre-existing historical baseline failures unchanged: `tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`.
- Frontend: `npx tsc --noEmit` → exit 0; `npm run build` → success (`dist` built, Vite chunk-size warning only).
- Test coverage added: event inside/outside/boundary inclusive, missing `event_time` excluded/counted, different `event_types`, legacy scenario without window, cross-enterprise isolation, network scope/`affected_entities`/depth 0, filter metadata/assumption notes; no facility, facility without valid exposure, valid exposure, partial dimension scores, network node without exposure, multi-currency isolation, direct/indirect; relationship concurrent duplicate 201+409, sequential 409, different type/source/target/reverse, inactive historical rows, DB unique violation, API IntegrityError safe 409, legacy migration compatibility/idempotency, fresh `create_all` index; PATCH/run omitted/value/null semantics and required-null 422; base result reuse call count; terminology wording.

## 6. Unfinished / notes

- Wave 2D items 2D-01 through 2D-05 are implemented and covered by backend tests + tsc/build. Browser/Playwright verification for Wave 2D is planned together with the following Wave 2D-UI task (which revisits the same Module 01–03 pages); no separate audit round is started.
- Known historical backend failures remain as baseline (unrelated to Agent 6).
- No Git repository exists in this project, so no commit/diff was produced.

## 7. Compliance confirmation

- Agent 6 Module 01–03 scope respected; Agent 1–5, Agent 6 Modules 04–07, Orchestrator, Main Dashboard, shared systems, `transaction_fraud_v1`, Agent 5 frozen Corporate Risk API contract were not modified.
- No new dependencies added.
- No `.env` or environment/config file was read, printed, copied, moved or modified.
- Production database `backend/fraud_radar.db` was not modified (SHA-256 checked after work: `017df9e6954520628be0c4ace096056b1b0bf7865738ae3f24a3e4f26756f4ca`). Temporary `backend/verify_fraud_radar.db` from earlier preview work was removed. DB tests used the isolated pytest test DB / temp SQLite files only.
