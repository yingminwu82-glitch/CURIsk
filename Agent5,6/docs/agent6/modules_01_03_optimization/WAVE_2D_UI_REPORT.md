# Wave 2D-UI — Agent 6 Modules 01–03 Information Architecture & Visualization Upgrade

**Date:** 2026-12-27. **Scope:** Agent 6 Module 01 (Relationship & Exposure), Module 02 (Impact Assessment), Module 03 (Exposure Scenarios) frontend pages/components, Agent 6 navigation/layout, Agent 6-specific charts/icons/styles/types, frontend data adapters, i18n, tests/docs. No backend algorithm, risk formula, database structure or Agent 5 contract was changed.

## 1. Final page information architecture

- Agent 6 remains a 7-module workspace; Modules 01–03 are grouped in the sidebar as **“Core risk workspace · Modules 01–03”**, Modules 04–07 as **“Alert & case operations · Modules 04–07”**. Topbar module number/title and selected-entity context are preserved.
- Each of Modules 01–03 now has a visible module-level secondary navigation (`ModuleSubNav`) with active state, icons, numbering and descriptions. The selected sub-tab is stored in URL query `a6_sub` alongside existing `a6` (module) and `a6_entity`; browser refresh restores the same module/sub-tab, and returning to the Main Dashboard clears Agent 6 query parameters.
- `AGENT6_MODULES` names updated to `Relationship & Exposure`, `Impact Assessment`, `Exposure Scenarios`; all existing module ids/testids (`a6-nav-relationship`, `a6-nav-impact`, `a6-nav-scenarios`, `a6-page-relationship`, `a6-page-impact`, `a6-page-scenarios`) remain unchanged.
- Each page shows a module eyebrow (`AGENT 6 · MODULE 0x · …`), title, description and the secondary navigation below the page header. Existing entry from the Main Dashboard is unchanged.

### Module 01 — Relationship & Exposure (4 sub-tabs)

| Sub-tab | Content |
| --- | --- |
| **Overview** | Relationship/exposure metric cards (network enterprises, edges, risk-associated enterprises, completeness), recorded exposure by currency donut, direct vs indirect exposure, confirmed vs inferred donut, Agent 5 risk association bar, risk association summary table, data-gap summary, Exposure Context Summary KPIs, Banking Relationship Profile form |
| **Relationship Network** | Interactive Cytoscape.js enterprise relationship graph with filters (depth, type, basis, min confidence), summary chips, graph toolbar (zoom in/out, fit, reset), legend, selected-node detail, selected-edge detail, path-to-origin highlight, edge table |
| **Entity Relationships** | Recorded relationship list with searchable context, Create Relationship form, Edit (prefilled PATCH form; counterparty locked), Delete |
| **Exposure Analysis** | Completeness checks, Data Gaps, Credit Facilities (list/add/edit/delete), Transaction Relationships, Exposure Network & Concentration: direct/indirect charts, per-currency Top Exposure bars, per-currency treemap, confirmed/inferred donut, concentration/HHI table, direct/indirect entity tables |

### Module 02 — Impact Assessment (4 sub-tabs)

| Sub-tab | Content |
| --- | --- |
| **Overview** | Impact assessment summary KPIs + generated assessment content (preserved), Risk Contribution overview metric cards (risk-weighted impact, recorded outstanding, top exposure share, direct/indirect contribution, Agent 5 coverage) and Top Contributors / Exposure Share / Direct-vs-Indirect charts, Agent 5 read-only reference, findings, assumptions/gaps, recommended actions, assessment history |
| **Risk Contribution** | Depth/basis filters; per-currency KPI row, Top Contributing Entities horizontal ranking bars, Exposure Weight vs Agent 5 Risk Score scatter, Risk-Weighted Contribution treemap, Exposure Share donut, exposure/risk-weighted contribution tables, relationship-type and per-relationship tables, direct/indirect layer basis |
| **Dimension Breakdown** | Six-dimension horizontal weighted-score bar chart (weighted score + contribution share labels), auxiliary radar chart, exact dimension table with contribution bars; top-level `SCORE_ONLY_NO_EXPOSURE` fallback block and score-only chart when no valid recorded exposure exists |
| **Event Contribution** | Event type / event window filters, filter chips (UTC inclusive window, included/excluded counts), Event Contribution horizontal bars, Event Dimension donut, exact event table with dimension/evidence/basis/causality notes |

### Module 03 — Exposure Scenarios (5 sub-tabs)

| Sub-tab | Content |
| --- | --- |
| **Scenario Studio** | Scenario selector, Create Exposure Scenario form, selected scenario result (KPIs, basis, mapping, dimensions, per-currency breakdown, sensitivity preview), Recorded vs Scenario exposure chart, Scenario Studio edit/duplicate/run-again actions, assumption notes, network simulation tables, Module 02 summary, event contribution table, stored scenarios list |
| **Stress Testing** | Run stress test on selected scenario; Best/Base/Worst/custom table; Stress case comparison grouped bar chart; per-currency network weighted affected grouped bars; impacted-entity ranking bar (Worst case); notes |
| **Sensitivity Analysis** | Parameter + optional values form; Tornado chart around the base case when the base parameter value is present in the sweep (otherwise an explicit sensitivity profile line chart with a note that the base case was not in the sweep); exact rows table; notes |
| **Scenario Comparison** | 2–6 scenario checkboxes + run compare; comparison table; headline metrics grouped bars; delta vs baseline bar; per-currency network weighted affected bars; related-enterprise impact grouped bars per currency; parameter differences; related-enterprise and risk-contribution comparison tables; causation/basis notes |
| **Run History** | Selected scenario run list with latest badge, run number/actor/network status, “View result” toggle; run detail panel with KPIs, inputs recorded for that run, assumptions, network depth/scale and event filter |

## 2. Secondary navigation summary

- Module 01: `Overview` · `Relationship Network` · `Entity Relationships` · `Exposure Analysis`
- Module 02: `Overview` · `Risk Contribution` · `Dimension Breakdown` · `Event Contribution`
- Module 03: `Scenario Studio` · `Stress Testing` · `Sensitivity Analysis` · `Scenario Comparison` · `Run History`
- Test IDs: `a6-subnav-relationship|impact|scenarios`, `a6-subnav-<module>-<tab>`; URL parameter `a6_sub`; state restores on refresh.

## 3. Charts implemented per module

| Module / sub-tab | Charts | Data source (real API fields only) |
| --- | --- | --- |
| M01 Overview | Per-currency Recorded Exposure donut (outstanding vs undrawn within one currency); Direct vs Indirect Recorded Exposure bar; Confirmed vs Inferred Relationship Evidence donut; Agent 5 Risk Association bar | `GET /entities/{id}/relationship` (`exposure.by_currency`), `GET /entities/{id}/exposure-network` (`direct_indirect`, `confirmed_edge_count`, `inferred_edge_count`, `risk_nodes`) |
| M01 Relationship Network | Cytoscape.js network graph | `GET /entities/{id}/relationship-graph` (nodes/edges/path) |
| M01 Exposure Analysis | Direct vs Indirect exposure bar; Top Exposure Entities horizontal bars per currency; Exposure Concentration treemap per currency; Confirmed vs Inferred donut | `GET /entities/{id}/exposure-network` (`direct_indirect`, `concentration`, `nodes[].exposures_by_currency`, `confirmed_edge_count`, `inferred_edge_count`) |
| M02 Overview | Top Contributor horizontal bar; Exposure Share donut; Direct vs Indirect risk-weighted impact bar | `GET /entities/{id}/risk-contribution` (`risk_weighted_contribution`, `exposure_contribution`, `direct_indirect`) |
| M02 Risk Contribution | Top Contributing Entities ranking bar; Exposure Weight vs Agent 5 Risk Score scatter; Risk-Weighted Contribution treemap; Exposure Share donut | `risk_weighted_contribution`, `exposure_contribution` (no fabricated values) |
| M02 Dimension Breakdown | Six-dimension weighted-score bar; auxiliary Radar chart | `by_dimension.rows` (EXPOSURE_WEIGHTED / SCORE_ONLY_NO_EXPOSURE); top-level `dimension_decomposition.rows` fallback |
| M02 Event Contribution | Event Contribution share horizontal bars; Event Contribution by Dimension donut | `by_event.rows`, `by_event.filter` |
| M03 Scenario Studio | Recorded vs Scenario exposure grouped bars per currency | `selected.by_currency` / scalar recorded, potentially affected, adjusted potentially affected, estimated loss |
| M03 Stress Testing | Stress case comparison grouped bars; per-currency network impact grouped bars; impacted entity ranking horizontal bar (Worst case) | `stress.cases[].summary` (`potentially_affected_exposure`, `adjusted_*`, `estimated_loss`, `network_by_currency`), `case.result.network.top_entities_by_currency` |
| M03 Sensitivity Analysis | Sensitivity Tornado chart around base case row (or explicit profile chart when base value not in sweep) | `sensitivity.rows` (parameter value, adjusted/potentially affected/estimated values, `network_by_currency`), `base_parameters`, selected scenario parameters |
| M03 Scenario Comparison | Headline comparison grouped bars; delta vs baseline bars; per-currency network weighted affected bars; related-enterprise impact grouped bars per currency | `compare.scenarios[].summary`, `network_by_currency`, `deltas_vs_baseline`, `entity_comparison` |
| M03 Run History | No chart; status chips + expandable detail panel | `scenarioRuns` (`result`, `parameters`, `run_number`, timestamps) |

All charts are wrapped by `ChartCard` with title, provenance tag (`RECORDED` / `DERIVED` / `READ-ONLY Agent 5` / `HYPOTHETICAL`), legend, and explicit **Loading / Empty / Error** states. Multi-currency data is always rendered per currency (no cross-currency sum). Missing values are shown as unavailable / `—`, never zero-filled.

## 4. Open-source projects researched and selected

Verified from the npm registry metadata and installed package LICENSE files after installation:

| Project | Version | License | Decision / reason |
| --- | --- | --- | --- |
| **Apache ECharts** | 6.1.0 (`echarts`, deps `zrender` 6.1.0, `tslib` 2.3.0) | Apache-2.0 | **REUSE/ADAPT as primary chart engine.** Mature canvas charting with bar, donut/pie, treemap, scatter, radar, line/area and rich tooltips/legends; tree-shaken modular imports (`echarts/core` + registered charts/components). Implemented as the unified Agent 6 chart engine for all Modules 01–03 charts. License inspected in `node_modules/echarts/LICENSE`. |
| **Cytoscape.js** | 3.35.1 | MIT | **REUSE as primary relationship-network graph engine.** Bundled TypeScript types (`index.d.ts`), zero runtime dependencies, deterministic layout support, node/edge styling functions, zoom/pan, events, classes for path/selection highlighting. Replaced custom SVG graph in Module 01. License inspected in `node_modules/cytoscape/LICENSE`. |
| **AntV G6** | 5.1.1 | MIT | **SKIP** as relationship graph engine. npm metadata shows a much heavier dependency graph (11+ `@antv/*` packages incl. `@antv/g`, `@antv/g-canvas`, `@antv/layout`, `@antv/algorithm`, `@antv/component`). Cytoscape.js already covers all required graph interactions with zero runtime dependencies; adding two full graph engines was explicitly avoided. |
| **lucide-react** | 0.468.0 (already installed) | ISC | **REUSE** existing unified icon system across metric cards, navigation, toolbars, chart cards; no new icon package installed. |
| **Recharts** | 2.15.0 (already installed) | MIT | Existing legacy dashboards keep it unchanged; **ADAPT** its AreaChart/legend/tooltip visual structure into the new ECharts components rather than rewriting existing mature charts. No duplicate chart stack was added to Agent 6 pages. |

## 5. Legacy Fraud Radar asset mapping (actual)

Inspected: `fraud-radar-main/frontend/src/pages/Dashboard.tsx`, `components/Sidebar.tsx`, `components/Header.tsx`, `package.json`, `src/index.css`.

| Legacy asset | Classification | What was actually adapted in Agent 6 |
| --- | --- | --- |
| Metric Card (`Dashboard.tsx` `Metric`) | **ADAPT** | `components/MetricCard.tsx` + `.a6-metric-card` CSS: icon tile, uppercase label, large numeric value, tag/hint footer, semantic tone accents (blue/green/amber/red/purple); all values come from Agent 6 APIs |
| Recharts AreaChart structure | **ADAPT** (visual structure → ECharts) | Gradient/series/tooltip/axis styling principles adapted into `components/EChart.tsx` + `chartTheme.ts`; sensitivity profile uses an ECharts line/area chart. Legacy Recharts components remain untouched for the legacy dashboard |
| Risk Donut | **ADAPT** | ECharts donut series in Module 01 (per-currency exposure, confirmed/inferred), Module 02 (exposure share, event dimension) with center label and semantic colors — real API data only |
| Chart Legend / Tooltip | **REUSE / ADAPT** | Unified `ChartCard` legend + `chartTheme.ts` `tooltipStyle`; risk/basis/type color semantics shared with the graph |
| lucide-react icon system | **REUSE** | Existing lucide icons used consistently in sidebar, sub-nav, metric cards, graph toolbar and chart cards |
| Sidebar / Header visual structure | **ADAPT** | `Agent6Workspace` sidebar group labels, module hierarchy, page eyebrow/title/description and topbar action grouping; no legacy sidebar/header code copied |
| Legacy transaction data / fake numbers | **SKIP** | None imported; all Agent 6 charts use live API responses |
| Legacy Transaction page business logic | **SKIP** | Not relevant to Agent 6 Modules 01–03 |

## 6. New and modified files

**New frontend files**
- `frontend/src/agents/agent6/urlState.ts` — URL query state helpers + `useA6Subtab` (`a6_sub` persistence, popstate handling).
- `frontend/src/agents/agent6/chartTheme.ts` — unified chart palette, risk/relationship/basis colors, tooltip style.
- `frontend/src/agents/agent6/agent6-modules.css` — Agent 6-scoped navigation, metric cards, chart cards, graph/legend and responsive styles.
- `frontend/src/agents/agent6/components/ModuleSubNav.tsx`.
- `frontend/src/agents/agent6/components/EChart.tsx` — modular ECharts wrapper (init/dispose/ResizeObserver).
- `frontend/src/agents/agent6/components/MetricCard.tsx`.
- `frontend/src/agents/agent6/components/ChartCard.tsx` — chart container with tag, legend, loading/empty/error states.
- `frontend/src/agents/agent6/components/Module01Charts.tsx`.
- `frontend/src/agents/agent6/components/Module01Overview.tsx`.
- `frontend/src/agents/agent6/components/Module02Charts.tsx`.
- `frontend/src/agents/agent6/components/Module03Charts.tsx`.
- `docs/agent6/modules_01_03_optimization/WAVE_2D_UI_REPORT.md`.

**Modified frontend files**
- `frontend/src/agents/agent6/Agent6Workspace.tsx` — module names, sidebar grouping, CSS import, URL-state cleanup on module/back navigation.
- `frontend/src/agents/agent6/RelationshipExposurePage.tsx` — Module 01 sub-tabs, overview charts/metrics, tab-scoped content.
- `frontend/src/agents/agent6/RelationshipNetworkPanel.tsx` — view modes (`network` / `relationships` / `exposure`), Cytoscape integration, edge detail, path highlight, edit relationship flow, exposure charts.
- `frontend/src/agents/agent6/RelationshipGraph.tsx` — rewritten with Cytoscape.js (replacing hand-built SVG rendering).
- `frontend/src/agents/agent6/ImpactAssessmentPage.tsx` — Module 02 sub-tabs and view routing.
- `frontend/src/agents/agent6/RiskContributionPanel.tsx` — view-aware risk contribution workspace with all charts/filters and fallback block.
- `frontend/src/agents/agent6/ScenarioAnalysisPage.tsx` — Module 03 sub-tabs, scenario selector, tab-scoped sections.
- `frontend/src/agents/agent6/ScenarioStudio.tsx` — view modes, Scenario Studio chart, stress/sensitivity/comparison charts, run history detail panel.
- `frontend/src/agents/agent6/i18n/zh-CN.ts`, `zh-TW.ts` — additive translations for all new UI strings, nav labels, chart titles and module names.
- `frontend/package.json`, `frontend/package-lock.json` — added `echarts` and `cytoscape`.
- `frontend/src/App.tsx` — minimal initial route restoration: if URL has `?a6=...`, initial view is Agent 6; default entry without `a6` remains Main Dashboard (needed for browser-refresh persistence; Main Dashboard component itself was not changed).

**No backend files changed in this Wave.** (Backend Wave 2D changes from the preceding task remain as documented in `WAVE_2D_FIX_REPORT.md`.)

## 7. New dependencies

| Dependency | Version | License | Reason |
| --- | --- | --- | --- |
| `echarts` | `^6.1.0` (resolved 6.1.0) | Apache-2.0 | Primary comprehensive chart engine for Modules 01–03 (bars, donut, treemap, scatter, radar, line/area, tooltips). |
| `cytoscape` | `^3.35.1` (resolved 3.35.1) | MIT | Primary relationship-network graph engine for Module 01 (deterministic layout, styling, events, zoom/pan, path classes). |

Transitive deps: `zrender@6.1.0`, `tslib@2.3.0` (via ECharts); Cytoscape has no runtime dependencies. No G6 or other graph engine was added. No backend dependencies changed.

## 8. Verification and results

- TypeScript: `npx tsc --noEmit` → exit 0.
- Production build: `npm run build` → success (`tsc -b && vite build`); Vite reports chunk-size warning (main bundle ~3.76 MB / ~1.10 MB gzip due to ECharts + Cytoscape; build succeeds).
- Backend regression (after UI work, backend unchanged): `pytest tests/test_agent6*.py -q` → **81 passed**.
- Full backend baseline from Wave 2D: **269 passed, 2 failed** — only the two known historical baseline failures (`tests/test_api.py::test_same_transaction_can_be_rescored_with_another_profile`, `tests/test_llm.py::test_mock_llm_report_and_chat_are_deterministic_and_use_engine_score`).
- Targeted browser E2E (`p23_wave2d_ui_e2e.py`, Playwright Chromium/Edge, disposable verify DB, fresh seed): **33/33 checks passed**, covering:
  - Module 01 secondary nav, overview metrics/charts, Cytoscape node/edge rendering, node/edge click details, path highlight classes, type filter, relationship edit PATCH, exposure charts/tables, empty state;
  - Module 02 secondary nav, overview KPI values matched against API (`812.9 USD`), risk ranking/scatter/treemap/donut charts + tables matched to API, dimension bar/radar/table values matched to API, event charts/filter/table/causality notes, refresh URL state, no-exposure `SCORE_ONLY_NO_EXPOSURE` fallback, isolated loading + error states;
  - Module 03 secondary nav, scenario creation via UI, recorded-vs-scenario chart, stress test table + 3 charts, sensitivity tornado chart + rows, comparison table + charts + parameter diffs, run history detail, refresh URL state;
  - zh-CN localization of new navigation/chart/metric strings; Main Dashboard entry return;
  - zero browser console/page errors; zero unexpected HTTP ≥ 400 responses.
- Responsive check at 900 px viewport: `document.documentElement.scrollWidth == window.innerWidth == 900`, sub-nav visible, Cytoscape height 420, no page errors. Screenshots saved under temp verification folder (not committed to repo).

## 9. Unimplemented features and reasons

- **Sankey diagram:** skipped. The relationship graph has no flow volumes and Agent 6 explicitly does not propagate exposure/risk along relationships (relationship is association, not causation/transfer). A Sankey would imply a flow model that does not exist in the data.
- **Heatmap:** skipped for Modules 01–03. Current APIs do not provide a suitable two-dimensional matrix (e.g., event type × time bucket counts) without fabricating buckets/aggregation; such aggregation is outside this UI task and would risk inventing data.
- **AntV G6:** skipped (alternative graph engine with heavier dependency graph; Cytoscape.js covers all requirements).
- **Recharts migration:** not performed; existing Recharts usage outside Agent 6 Modules 01–03 was left untouched, and Agent 6 pages use the unified ECharts engine.
- **Time-series/Area charts for Agent 6 risk metrics:** no time-series API exists for Agent 6 Modules 01–03; not fabricated. The legacy AreaChart visual style is adapted to the sensitivity profile line/area chart.
- **Backend computation/API changes:** intentionally none for this UI Wave; all displayed values come from existing endpoints (including Wave 2D additive fields).

## 10. Scope and compliance statement

- Modified only Agent 6 Module 01–03 frontend pages/components, Agent 6 navigation/layout, Agent 6-specific charts/styles/types/i18n and related docs/tests.
- **Not modified:** Agent 1–5 source/contracts, Agent 6 Modules 04–07 pages/components/data, Orchestrator, Main Dashboard component/logic, Agent 5 frozen Corporate Risk API contract (`docs/agent5/CONTRACT_FREEZE.md`), `transaction_fraud_v1`, or any `.env` / environment file.
- The only change outside `frontend/src/agents/agent6/**` is the 6-line Agent 6 URL-initialisation hook in `frontend/src/App.tsx` required for browser-refresh page restoration (`?a6=` presence); the default Main Dashboard route and all other workspaces are unchanged.
- No backend risk algorithm, score formula, database schema or Agent 5 data contract was modified in this Wave.
- No `.env` file was read, printed, copied, moved or modified. No production database (`backend/fraud_radar.db`) was modified (SHA-256 checked after verification: `017df9e6954520628be0c4ace096056b1b0bf7865738ae3f24a3e4f26756f4ca`); the disposable `verify_fraud_radar_ui.db` was removed after testing.
