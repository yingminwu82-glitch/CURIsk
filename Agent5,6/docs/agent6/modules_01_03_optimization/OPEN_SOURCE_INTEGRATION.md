# Wave 2 — Open-Source Integration Report (Modules 01–03)

Research inputs: `docs/agent6/open_source_research/*` (FEATURE_MAPPING, INTEGRATION_PROPOSAL, LICENSE_REVIEW, PROJECT_COMPARISON, SOURCE_CODE_ANALYSIS) and the inspected source snapshots in the Temp research area (`opencti-platform/opencti-graphql`, IRIS `iris-backend-src`, Riskfolio-Lib `riskfolio/src`).

**No external code was copied and no new dependency was introduced in Wave 2.** All integrations below are clean-room `REBUILD` / concept `ADAPT`s written in the existing Python/FastAPI/SQLAlchemy/React stack.

## 1. Integration record

| # | Source project | Source file / function (reviewed) | Licence | Adoption | Agent 6 target | Code copied? | Rewritten? | Tests |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | OpenCTI CE | `src/rules/rules-utils.js`, `src/rules/rules-definition.ts`, `src/domain/rules.ts`, `src/domain/stixCoreRelationship.js` (relationship query/aggregation concepts), `src/rules/{relationToRelationBuilder,relationWithRelationBuilder,containerWithRefsBuilder}.ts` | Apache-2.0 (CE; no EE headers on these files; EE files were not used) | **REBUILD** (concept) | Module 01 `services/relationships.py`: entity-relationship model, bounded graph traversal, path queries, node/edge detail, confidence/basis annotations, confirmed/inferred separation | No | Yes — Python/SQLAlchemy/JSON implementation with Agent 6 enterprise isolation and causation caveats | `tests/test_agent6_relationships.py` (3), Playwright p22 A1–A9 |
| 2 | OpenCTI CE | rule-based inferred relation + explanation/hash concept (`src/rules/rules-utils.js` `createRuleContent`, `rules.ts` inferred relation explanation/hash) | Apache-2.0 (CE) | **ADAPT (partial concept)**: `relation_basis=INFERRED` vs `CONFIRMED` recorded explicitly, evidence refs / source reference; automatic OpenCTI-style rule inference engine itself not built | Module 01 relationship model/API/UI | No | Yes | relationships tests 1/2 |
| 3 | OpenCTI CE | GraphQL / Elasticsearch relation queries, STIX statistics/time-series helpers (OC-10) | Apache-2.0 | **SKIP** (Python/SQLAlchemy stack; not needed) | — | No | — | — |
| 4 | DFIR-IRIS | `business/alert_clusters.py`, `business/cluster_rules.py` (reviewed earlier A6-03/A6-04) | LGPL-3.0 backend / AGPL-3.0 frontend | **SKIP for Wave 2** (no enterprise relationship graph capability; no code copied; existing A6-03 independent implementations untouched) | — | No | — | — |
| 5 | Riskfolio-Lib | `riskfolio/src/RiskFunctions.py` `Risk_Contribution` L2627, `Risk_Margin` L2957, `Factors_Risk_Contribution` L3288; `Portfolio.py` `rp_optimization` docstring L3742 | BSD-3-Clause | **REBUILD (concept)**: deterministic linear weighted component contribution adapted to exposure × risk score × relationship path weight (not Euler/covariance marginal risk, not Riskfolio finite-difference risk derivative); covariance/Euler variance and portfolio optimiser **SKIP** (no return series/covariance; incompatible with Agent 6 scope) | Module 02 `services/risk_contribution.py`; embedded summary in Module 03 scenarios | No | Yes — deterministic Python arithmetic, no numpy/scipy/cvxpy dependency | `tests/test_agent6_risk_contribution.py`, scenario tests, p22 B1–B3 |
| 6 | Riskfolio-Lib | `VaR_Hist`/`CVaR_Hist` (RF-1), drawdowns (RF-2), estimators/Black-Litterman (RF-4), convex optimisation (RF-5), plotting/reports (RF-6) | BSD-3-Clause | **SKIP** — no return/loss distribution series or portfolio allocation in Agent 6; no fabricated probabilities/optimisations | — | No | — | — |
| 7 | durable_rules / openNPL | (prior research) | MIT | **SKIP** (not revisited; no rule-engine/DSL or NPL integration needed for Modules 01–03) | — | No | — | — |

## 2. Summary by classification (Wave 2)

| Classification | Features |
| --- | --- |
| REUSE | None (0 code/dependency reuse) |
| ADAPT | OpenCTI confirmed/inferred relation annotation concept → recorded `relation_basis` + evidence fields (partial adaptation, no inference engine) |
| REBUILD | OpenCTI-style relationship graph / traversal / path / node-edge detail / exposure network (Module 01); Riskfolio-style additive risk contribution / decomposition over exposure × score × path weight (Module 02); deterministic network scenario simulation, stress cases, one-at-a-time sensitivity, comparison (Module 03, built on Agent 6 existing scenario engine — no direct open-source source) |
| SKIP | OpenCTI GraphQL/STIX statistics; IRIS relationship features; Riskfolio VaR/CVaR, drawdown, estimators, convex optimisation, plotting; durable_rules/openNPL |

## 3. Licence compliance

- OpenCTI CE files reviewed are Apache-2.0 per LICENSE_REVIEW; no EE-licensed files (`pir-*`, `playbook-components.ts`) were used or referenced; no OpenCTI code copied, so no Apache notice obligation triggered; attribution recorded here and in Module 01 report.
- Riskfolio-Lib is BSD-3-Clause; only the mathematical concept (additive risk contribution) was reimplemented with our own definitions; no source lines copied; attribution recorded here and in Module 02 report.
- IRIS backend LGPL-3.0 / frontend AGPL-3.0: no code copied, no derivative frontend code created. Existing IRIS-inspired A6-03 clustering remains independent as documented previously.
- No third-party names/logos used as Agent 6 branding; no endorsement implied.
- No new third-party packages in `requirements`/`package.json`.

## 4. What was actually embedded in the product

- **Real embedded features:** Module 01 relationship CRUD + bounded traversable relationship graph + exposure network API/UI; Module 02 risk contribution/decomposition engine + UI; Module 03 network scenario simulation + history + stress + sensitivity + comparison + UI.
- **Not completed / not built (and why):**
  - Automatic inferred-relationship rule engine (OpenCTI OC-1): not implemented; relationships are recorded as confirmed/inferred with evidence fields. Lower value vs complexity for current data; recorded basis covers product requirement.
  - Covariance-based marginal risk contribution / VaR/CVaR (Riskfolio): intentionally skipped — no return series/covariance; using them would require fabricated statistical inputs violating Agent 6's no-invented-data principle.
  - Portfolio optimisation/efficient frontier: skipped — Agent 6 is advisory, does not allocate capital.
  - Graph database / external graph service (OpenCTI/Neo4j-style): skipped — SQLite/SQLAlchemy bounded traversal is sufficient for current scale.

## 5. Wave 2D terminology correction (SV-03)

The Wave 2B implementation was previously described informally as an "Euler-style additive decomposition". Wave 2D corrects that wording (source docstring, response `basis` fields and docs): the actual formula is a **deterministic linear weighted component contribution** `recorded_outstanding × (Agent 5 risk_score / 100) × path_weight`. It is **not** an Euler/covariance marginal risk contribution, **not** a Riskfolio finite-difference derivative, and not a probability, expected loss, VaR/CVaR or causal transmission estimate. No formula or numeric output changed; no Riskfolio code or dependency is used.
