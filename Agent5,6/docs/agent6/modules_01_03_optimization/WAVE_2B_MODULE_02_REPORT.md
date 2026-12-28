# Wave 2B — Module 02 Impact Assessment: Risk Contribution & Decomposition

**Date:** 2026-12-27. **Scope:** Agent 6 Module 02 only (`services/risk_contribution.py`, Module 02 route, frontend `RiskContributionPanel.tsx` integrated into `ImpactAssessmentPage.tsx`, types/API/i18n, tests). Module 01 relationship data is consumed read-only through `services/relationships.py`; no duplicate relationship storage or graph code was added.

## 1. What was built

| Area | Implementation |
| --- | --- |
| Risk contribution engine | New `compute_risk_contribution(db, entity_id, depth, types, bases, min_confidence, as_of, max_nodes, event_types)` — deterministic additive decomposition over (a) recorded Agent 6 active-facility exposure, (b) read-only Agent 5 risk scores/dimension scores/events, (c) the Module 01 relationship network (shortest-path traversal, path weight = minimum confidence weight × minimum relation-basis weight along the path). |
| Concept separation | Explicit `concepts` object returned and displayed: **Risk Score** (Agent 5 authoritative, read-only), **Impact** (Agent 6 interpretation distinct from score/exposure), **Exposure** (recorded facility amounts, never invented), **Confidence** (relationship confidence/basis annotations, not probabilities). |
| Per-entity contributions | `entity_contributions` + per-currency `exposure_contribution` (recorded outstanding share; sum = 100% when valid values exist) and `risk_weighted_contribution` (`risk_weighted_impact = outstanding × (risk_score/100) × path_weight`; share; sum = 100%). Missing exposure/risk flagged; unrelated enterprises excluded. |
| Dimension decomposition | Per currency: `weighted_score_i = Σ_entity (recorded outstanding_currency × Agent 5 dimension score_i)` across origin + related entities with recorded exposure and snapshot dimensions; `contribution_pct = weighted_score_i / Σ weight`; fallback `SCORE_ONLY_NO_EXPOSURE` uses origin snapshot score shares when no exposure exists; mode and basis returned. |
| Relationship and direct/indirect decomposition | `by_relationship_type` and `by_relationship` attribute each related enterprise's weighted impact to the relationship edge that directly connects it on its shortest path (last hop), per currency; `direct_indirect` splits origin + depth-1 layer vs depth ≥ 2 layer; `relationship_concentration` HHI over related weighted-impact shares. |
| Event contribution | `by_event`: latest Agent 5 snapshot context events weighted by their dimension's Agent 5 dimension score (excluded when unavailable), with evidence/verified counts; labelled dimension-score-weighted share, not causal attribution. |
| API | `GET /api/agent6/entities/{entity_id}/risk-contribution?depth=1..4&types=&basis=&min_confidence=&as_of=&max_nodes=&event_types=` — read-only, deterministic, no writes. |
| Frontend | `RiskContributionPanel.tsx` inside Module 02 `ImpactAssessmentPage.tsx` (rendered independently of whether an impact assessment exists yet): depth/basis selectors, concept-separation legend, deterministic decomposition description, per-currency KPI row, exposure contribution table, risk-weighted contribution table, dimension decomposition table with horizontal contribution bars, relationship-type and per-relationship contribution tables, direct/indirect layer summary, risk-event contribution table, gaps and causation note. |
| i18n | Additive zh-CN / zh-TW translations for all new Module 02 UI strings (plus shared relation-type/dimension labels). |

## 2. Mathematical definitions (implemented, deterministic)

Let `w_e` = recorded outstanding amount of entity `e` in currency `c`; `s_e` = Agent 5 risk score (0–100) of `e`; `p_e` = path weight (origin `1.0`; related = min confidence weight × min relation-basis weight along shortest recorded path; confidence HIGH 1.0 / MEDIUM 0.75 / LOW 0.5 / UNKNOWN 0.25; basis CONFIRMED 1.0 / INFERRED 0.5).

- Exposure contribution: `exposure_share_e = w_e / Σ_j w_j` (valid recorded amounts only, same currency).
- Risk-weighted impact (DERIVED prioritisation score): `I_e = w_e × (s_e / 100) × p_e`; `share_e = I_e / Σ_j I_j`.
- Dimension weighted score: `W_d = Σ_e w_e × d_e,d`; `share_d = W_d / Σ_k W_k` (per currency, entities with exposure + dimension score; fallback origin score-only).
- Event weight: `E_v = dimension_score(event_dimension)`; `share_v = E_v / Σ E`.
- Direct/indirect: direct layer = origin + depth 1; indirect layer = depth ≥ 2; each per currency.
- HHI (related weighted impact or exposure concentration) = `Σ share²`.

**What is NOT claimed:** not a covariance/Euler variance decomposition, not a probability, expected loss, VaR/CVaR or causal transmission model. Agent 6 has no return series/covariance matrix; the Riskfolio-Lib covariance/optimisation stack is intentionally not used/depended on.

## 3. Source attribution (Riskfolio-Lib)

- `riskfolio/src/RiskFunctions.py` `Risk_Contribution` (L2627), `Risk_Margin` (L2957), `Factors_Risk_Contribution` (L3288); `Portfolio.py` `rp_optimization` docstring (L3742) — reviewed in research phase; BSD-3-Clause.
- Adopted only the **additive component-contribution concept** (share of a total risk measure decomposable into parts) and rebuilt it independently in Python using Agent 6 data; no code copied, no Riskfolio-Lib or numpy/scipy dependency added. `REBUILD (concept)`.

## 4. Baseline impact / regression

- Existing Module 02 impact assessment generation/findings/actions unchanged (API/DB shapes untouched).
- `tests/test_agent6.py` (8 baseline tests) pass unchanged; `tests/test_agent6_risk_contribution.py` 2 new tests pass; full backend 259 passed / 2 historical failures.
- Frontend `tsc --noEmit` clean; build success; p22 E2E **23/23** (Module 02 B1–B3 included).

## 5. Files changed (Module 02)

- Backend: new `backend/app/agents/agent6/services/risk_contribution.py`; `backend/app/agents/agent6/routes.py` (`GET /entities/{entity_id}/risk-contribution`); new `backend/tests/test_agent6_risk_contribution.py`.
- Frontend: new `RiskContributionPanel.tsx`; `ImpactAssessmentPage.tsx`; `types/agent6.ts` (`A6RiskContribution`); `services/agent6Api.ts` (`riskContribution`); i18n dictionaries.

## 6. Limitations

- No covariance/diversification adjustment (no return series/correlation data exists); exposure-weighted additive shares are deterministic and transparent rather than statistically estimated.
- Event contribution uses snapshot context events; if Agent 5 snapshot lacks context events, rows are empty (gap stated).
- Falls back to score-only dimension shares when no recorded exposure exists; mode is explicitly labelled `SCORE_ONLY_NO_EXPOSURE`.

## 7. Wave 2D-02 / 2D-05 addendum (SV-02, SV-03)

- **Top-level fallback (SV-02):** `GET /entities/{entity_id}/risk-contribution` now always returns an additive top-level `dimension_decomposition` block with `mode` (`SCORE_ONLY_NO_EXPOSURE` when no usable recorded exposure exists, otherwise `PER_CURRENCY_EXPOSURE_WEIGHTED`), `has_recorded_exposure`, `has_exposure_weighted_contribution`, `is_expected_loss=false`, `is_actual_economic_loss=false`, `rows`, `basis` and `note`. When the network has **no exposure currency at all** (`currencies == []`), the fallback rows are the origin enterprise's Agent 5 snapshot dimension-score shares (score share, not exposure-weighted, no currency/exposure invented). When a currency slot exists but no valid outstanding amount is recorded, both top-level `dimension_decomposition` and per-currency `by_dimension` use `SCORE_ONLY_NO_EXPOSURE`; no exposure or contribution amount is fabricated or zero-filled. Existing per-currency exposure-weighted decomposition, multi-currency isolation, direct/indirect layers and relationship/event decompositions are unchanged.
- **Terminology (SV-03):** all descriptions now state **deterministic linear weighted component contribution** (`risk_weighted_impact = recorded_outstanding × (Agent 5 risk_score / 100) × path_weight`), explicitly not Euler/covariance marginal risk, not Riskfolio finite-difference derivatives, not probability/expected loss/VaR/CVaR. Formulas and numbers are unchanged.
- **Event window (SV-01 link):** `compute_risk_contribution` accepts optional `event_window_days`; event rows and `by_event.filter` explain the UTC inclusive window and excluded counts. See `WAVE_2D_FIX_REPORT.md`.
- **Optional request parameter:** `GET /entities/{entity_id}/risk-contribution?event_window_days=1..3650` (additive; omitted = legacy no time filter).
- No new database table/column/dependency; no production data touched.
