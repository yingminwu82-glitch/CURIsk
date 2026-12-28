# Agent 6 — Open Source Project Comparison

> Research date: 2026-12-26 · Scope: Agent 6 — Impact & Alert (`backend/app/agents/agent6/`, `frontend/src/agents/agent6/`)
> Mode: source-level research only. No Agent 6 business code, Agent 5 code, API contract or dependency was changed in this phase.

## 1. Research method (what was actually inspected)

The five repositories were inspected at source level, not from README text alone:

| Repository | Snapshot inspected | How source was obtained |
|---|---|---|
| `OpenCTI-Platform/opencti` (master, pushed 2026-12-26) | `opencti-platform/opencti-graphql/src/**` (directory listings for `modules/`, `domain/`, `database/`, `rules/`, and selected module folders) + fetched raw source files: `LICENSE`, `src/rules/rules-definition.ts`, `src/rules/rules-utils.js`, `src/domain/rules.ts`, `src/domain/stixCoreRelationship.js`, `src/domain/stixCoreObject.js`, `src/database/ingestionDeduplication.ts`, `src/modules/notification/notification-domain.ts`, `src/modules/case/case-domain.ts`, `src/modules/case/case-incident/case-incident-domain.ts`, `src/modules/task/task-domain.ts`, `src/modules/dashboard/dashboard-utils.ts`, `src/modules/pir/pir-domain.ts`, `src/modules/pir/pir-utils.ts`, `src/modules/playbook/playbook-components.ts`, `src/modules/playbook/playbook-utils.ts`; frontend listings for `opencti-front/src/private/components/{cases,workspaces}` and `/{cases,workspaces}` directory names | GitHub REST contents API (directory listings + raw file endpoints). Full clone/tarball was avoided because the repository is ~1 GB (`size` 1,011,618 KB) and the network path to codeload was too slow for a full download. |
| `dfir-iris/iris-web` (master, pushed 2026-12-24) | Meta repo `docker-compose.yml`, `.gitmodules`, `LICENSE.txt`, `GPL-3.0.txt`; submodules **`dfir-iris/iris-backend`** (branch `develop`, v3.0.0, pushed 2026-12-22) and **`dfir-iris/iris-frontend`** (branch `master`, pushed 2026-12-22) | Shallow tarballs from codeload (meta repo 29 files; backend 18 MB extracted; frontend 14 MB extracted). Full local source inspected with grep/sed. |
| `dcajasn/Riskfolio-Lib` (master, pushed 2026-12-26; PyPI 8.0.2) | `riskfolio/src/RiskFunctions.py` (130 KB), `Portfolio.py` (270 KB), `AuxFunctions.py` (51 KB), `ParamsEstimation.py` (89 KB), `ConstraintsFunctions.py` (109 KB); package directory listing; PyPI metadata (`requires_dist`) | GitHub REST contents API raw files; package directory listing; PyPI JSON metadata. (codeload tarball download was truncated by the slow network; the five core modules were fetched directly.) |
| `jruizgit/rules` (durable_rules, master, pushed 2025-07-15) | Full repository tarball: `src/rules/*.c`, `src/rulespy/rules.c`, `libpy/durable/{engine.py,lang.py}`, `libjs/*`, `testpy/*`, `setup.py`, `package.json`, `LICENSE`, `README.md` | Shallow tarball from codeload (462 KB compressed, 3.0 MB extracted). |
| `open-risk/openNPL` (master, pushed 2026-12-13) | Full repository tarball: `npl_portfolio/*`, `sflp_portfolio/*`, `openNPL/urls.py`, `requirements.txt`, `tests/*`, `LICENSE` | Shallow tarball from codeload (3.06 MB compressed, 16 MB extracted). |

GitHub API metadata captured on 2026-12-26:

| Project | Stars | Forks | Open issues | Default branch | Last push | Archived | License (API) |
|---|---:|---:|---:|---|---|---|---|
| OpenCTI-Platform/opencti | 10,691 | 1,573 | 2,194 | master | 2026-12-26 | no | `other` / NOASSERTION (CE Apache-2.0 + EE license, see `LICENSE_REVIEW.md`) |
| dfir-iris/iris-web (+ iris-backend, iris-frontend) | 1,686 | 348 | 458 | master | 2026-12-24 | no | LGPL-3.0 (meta/backend) · AGPL-3.0 (frontend) |
| dcajasn/Riskfolio-Lib | 4,710 | 759 | 10 | master | 2026-12-26 | no | BSD-3-Clause |
| jruizgit/rules | 1,303 | 214 | 206 | master | 2025-07-15 | no | MIT |
| open-risk/openNPL | 35 | 16 | 7 | master | 2026-12-13 | no | MIT |

## 2. Agent 6 baseline considered

Agent 6 is a FastAPI + SQLAlchemy (SQLite in the prototype) service under `backend/app/agents/agent6/` and a React 18 / TypeScript / Vite workspace under `frontend/src/agents/agent6/`, with seven modules:

1. Relationship & Exposure — `services/core.py` (`exposure_context`, `exposure_completeness`, facility / transaction relationship CRUD)
2. Impact Assessment — `services/impact.py` (`generate_impact_assessment`, `build_recommended_actions`)
3. Exposure Scenarios — `services/scenarios.py` (`_compute`, `_map_facility`, `sensitivity_preview`)
4. Alerts / Prioritisation — `services/alerts.py` (`_rule_candidates`, `classify_priority`, `build_early_warning_signals`, `evaluate_alerts`, `_TRANSITIONS`, `transition_alert`, `escalate_alert`)
5. Recommended Actions — `services/impact.py::build_recommended_actions` + `ActionsPage.tsx` (advisory-only by design)
6. Investigation Cases — `services/cases.py` (`create_case`, checklist, notes, evidence, `escalate_case`, `record_outcome`)
7. Operations Dashboard — `services/dashboard.py::dashboard` + `DashboardPage.tsx`

Architectural constraints that matter for project selection: deterministic rules, no autonomous credit execution, Agent 5 inputs strictly read-only (`core.snapshot_inputs`), no new heavy dependencies in this phase, existing API contract unchanged, existing data stored in Agent 6's own `a6_*` tables, mostly SQLite + Python, frontend without a graph library beyond existing deps.

## 3. Comparison matrix

| Dimension | OpenCTI | IRIS | Riskfolio-Lib | durable_rules | openNPL |
|---|---|---|---|---|---|
| Domain | Cyber threat intelligence knowledge platform | Incident response / case management | Portfolio optimisation & risk measures | Rete rules engine (polyglot) | NPL loan-portfolio data platform (EBA templates) |
| Backend stack | Node.js / TypeScript, GraphQL (Apollo), Elasticsearch/OpenSearch, Redis, RabbitMQ (evidenced by `src/database/{engine.ts,redis.ts,rabbitmq.js,middleware-loader.ts}` and module imports) | Python / Flask, SQLAlchemy, PostgreSQL, Celery, RabbitMQ (blueprints/business/datamgmt/models/schema/iris_engine) | Python: numpy, scipy, pandas, cvxpy (+ CLARABEL/SCS), scikit-learn, statsmodels, arch, networkx, astropy, vectorbt, matplotlib | C core (Rete/state machine) + Python/Node/Ruby bindings | Python / Django 5.2 + Django REST Framework + pandas/numpy/scipy |
| Frontend | React / TypeScript (cases, workspaces/dashboards, widgets, PIR, custom views components) | SvelteKit 2 / Svelte 5 / Tailwind (alerts, alert-clusters, cases, dashboards, tasks) | None (matplotlib plotting helpers in `PlotFunctions.py`, `Reports.py`) | None (Node library only) | Django templates + Django admin |
| Agent 6 modules fit | Alert notifications, case/task containers, inferred relations, dedup rules (concepts only) | **Strong fit**: alert clustering/dedup, similarity/related alerts, correlation graph, cluster→case, case tasks/templates/trackers/investigation flows, dashboard named metrics (MTTD/MTTR/FPR/escalation rate) | Weak/partial: financial risk measures (VaR/CVaR/drawdown) and risk contribution/optimisation; no alert/case/relationship features | Possible generic rules engine for `alerts.py` / lifecycle state machines; poor lifecycle fit (C extension, stale) | Almost none: loan-level data schema templates; no analytics, alerting or case logic |
| Language compatibility with Agent 6 backend | Low (TypeScript/GraphQL/ES/Redis vs Python/SQLAlchemy/SQLite). Reuse = re-implementation in Python | Medium-high (Python; but Flask/SQLAlchemy/PostgreSQL/Celery vs FastAPI/SQLAlchemy/SQLite; LGPL backend: clean-room reimplementation recommended) | Medium for formulas (pure Python/NumPy) but requires numpy/scipy/pandas/cvxpy stack; Agent 6 currently has no numeric/scientific stack | Low-medium (C extension; Python bindings target old Python versions; no wheels; build toolchain risk) | Low (Django + DRF vs FastAPI; different persistence and auth models) |
| Frontend compatibility | Low (React TS but MUI/monorepo; heavy GraphQL/relay; concepts re-implementable) | Low-medium (Svelte 5 vs React TS; concepts such as correlation graph/merge dialogs can be re-built in React) | None | None | None |
| License friendliness for reuse | Mixed: CE files Apache-2.0; EE files source-available, not open source (PIR, playbook-components) | Backend LGPL-3.0 (copying triggers LGPL obligations), frontend AGPL-3.0 (strong network copyleft) → reimplement concepts, avoid copying code | BSD-3-Clause (permissive) | MIT (permissive) | MIT (permissive) |
| Maintenance signals (2026-12-26) | Very active (10.7k stars, pushed same day, 2.2k open issues; large platform) | Active (1.7k stars; backend/frontend pushed 2026-12-22; v3.0.0) | Very active (4.7k stars; pushed same day; 10 open issues; v8.0.2) | Low/stale (last push 2025-07-15; 206 open issues; Node engine pins `>=12.11 <13.11`; setup classifiers Python 2.6–3.4 era) | Low activity/small (35 stars; pushed 2026-12-13; dev release warning in README: no security features) |
| Direct code reuse (REUSE) | Essentially none (stack mismatch; EE licensing) | None directly (LGPL/AGPL + stack/framework differences); **ideas/patterns excellent** | Possible small pure-Python formula snippets (BSD) but dependency drag (cvxpy etc.) makes direct import unattractive | Possible library but maintenance/toolchain risk outweighs benefit | None worth taking |
| Recommended stance | Study concepts; rebuild selectively in Python if valuable; avoid EE files | **Primary source of ideas to ADAPT/REBUILD** into Agent 6 (Python + React) | Reference for future risk-measure formulas only; not now | SKIP integration | SKIP integration (optional data-dictionary reference for Module 1) |
| Overall fit score (Agent 6) | 2 / 5 (concepts only) | **4.5 / 5** (strong domain overlap, clean-room rebuild cost moderate) | 1.5 / 5 (domain mismatch: portfolio returns vs credit exposure snapshots) | 1 / 5 | 1 / 5 |

## 4. Project summaries

### 4.1 OpenCTI (`OpenCTI-Platform/opencti`)
- A full cyber-threat-intelligence knowledge platform (STIX2-based) with GraphQL backend (`opencti-platform/opencti-graphql/src`), React frontend (`opencti-platform/opencti-front/src`) and a huge module catalogue (`modules/case`, `modules/task`, `modules/notification`, `modules/pir`, `modules/playbook`, `modules/dashboard`, `modules/ingestionDeduplication`, `modules/workflow`, `src/rules/*`, `src/domain/stixCoreRelationship.js`, `src/database/ingestionDeduplication.ts`).
- Relevant ideas for Agent 6: rule-based relation inference with explanation/hash (`src/domain/rules.ts`, `src/rules/rules-utils.js`), alert/notification triggers with live/digest scopes and read/unread state (`modules/notification/notification-domain.ts`), case/incident containers with task templates (`modules/case`, `modules/task`), dedup hashing with TTL (`src/database/ingestionDeduplication.ts`), weighted PIR scoring (`modules/pir/pir-utils.ts::computePirScore`, EE-licensed), playbook DAG components (`modules/playbook/playbook-components.ts`, EE-licensed).
- Fit is limited: TypeScript/GraphQL/Elasticsearch/Redis/RabbitMQ platform; no direct Python reuse; EE files carry a source-available license that forbids production/derivative use without an enterprise agreement.

### 4.2 IRIS (`dfir-iris/iris-web` + `dfir-iris/iris-backend` + `dfir-iris/iris-frontend`)
- Collaborative incident-response platform v3.0.0. Backend: Flask app with explicit layering (`source/app/blueprints` → `business` → `datamgmt` → `models`; `schema` marshmallow; `iris_engine` for tasker/notifications/modules/cluster-rules inference). PostgreSQL, Celery workers, RabbitMQ. Frontend: SvelteKit 2 / Svelte 5 app with routes for alerts, alert-clusters, cases, dashboards, tasks, war rooms.
- Directly overlapping concepts (all verified in source):
  - **Alert clustering/stacking rules**: `models/cluster_rules.py::ClusterRule`, `business/cluster_rules.py` (`_rule_matches_alert`, `_group_by_value`, `_dedupe_key`, `_apply_create_cluster`, `evaluate_rules_for_alert`), `iris_engine/cluster_rules/tasks.py::evaluate_alert_rules`, `models/alert_clusters.py::AlertCluster` (`cluster_dedupe_key`), `business/alert_clusters.py` (`alert_cluster_open_matching`, `alert_cluster_open_for_rule_alert`, `alert_cluster_escalate_to_case`, `alert_cluster_merge_to_case`, `alert_cluster_correlation_graph`).
  - **Alert similarity and related-alert graph**: `models/alerts.py` (`AlertCaseAssociation`, `SimilarAlertsCache`, `AlertSimilarity`), `datamgmt/alerts/alerts_db.py` (`cache_similar_alert`, `register_related_alerts`), `business/alerts.py` (`_build_related_alerts_graph`, `alerts_get_related`), frontend `AlertRelatedGraph`, `AlertClusterCorrelationGraph.svelte`.
  - **Alert lifecycle/merge/escalate**: `business/alerts.py` (`alerts_escalate`, `alerts_merge`, `alerts_unmerge`, `alerts_batch_merge`, `alerts_batch_escalate`), alert `resolved_at` lifecycle tracking for MTTR (`models/alerts.py` comments around `resolved_at`).
  - **Dashboard named aggregations**: `datamgmt/custom_dashboard/named_aggregations.py` — `mttd_seconds`, `mttr_seconds`, `false_positive_rate`, `escalation_rate`, `alerts_window_count`; `query_engine.py` time bucketing.
  - **Case management**: `models/cases.py` (`Cases`, `CaseTimeline`, `CaseEventTimeline`, `CaseTags`, `CaseClassification`, `CaseState`), `models/models.py` (`CaseTemplate`, `CaseTasks`, `TaskStatus`, `TaskAssignee`), `models/case_trackers.py`, `business/cases.py`, `business/case_timelines.py`, `business/investigation_flows.py` + `models/investigation_flows.py` (condition-matched flows with ordered steps and per-alert progress).
  - **Notifications/webhooks**: `iris_engine/notifications/service.py` (in-app + email channel settings), `models/webhooks.py`.
- Adoption stance: best source of patterns for Agent 6 Modules 4, 6 and 7; reimplement clean-room in Python/React (LGPL/AGPL makes direct code copying undesirable).

### 4.3 Riskfolio-Lib (`dcajasn/Riskfolio-Lib`)
- Python portfolio-optimisation and risk-measure library. Core modules: `riskfolio/src/RiskFunctions.py` (VaR/CVaR/EVaR/RLVaR historical estimators, drawdown measures MDD/CDaR/EDaR/UCI, Sharpe risk, risk contribution/margin, risk parity), `Portfolio.py` (optimisation over risk measures `MV, MAD, MSV, CVaR, WR, MDD, ADD, CDaR, UCI, EVaR, EDaR, GMD, ...`; `optimization`, `rp_optimization`, `wc_optimization`, `frc_optimization`, `frontier_limits`, `efficient_frontier`), `ParamsEstimation.py` (mean/cov estimators, Black-Litterman, entropy pooling, bootstrapping, normal simulation), `ConstraintsFunctions.py` (asset/integer/risk constraints, clustering, HRP constraints), `AuxFunctions.py` (covariance denoising/shrinkage, correlation distance, information matrices).
- Agent 6 domain mismatch: Riskfolio works on return time series and portfolio weights; Agent 6 works on facility-level recorded exposure snapshots and Agent 5 dimension scores, with no historical return series and no mandate to allocate/optimise. Heavy dependency tree (`numpy, scipy, pandas, cvxpy, clarabel, SCS, scikit-learn, statsmodels, arch, networkx, astropy, vectorbt, matplotlib...` per PyPI 8.0.2 `requires_dist`).
- Adoption stance: formulas/concepts only (CVaR/expected shortfall, risk contribution, concentration/risk parity); no dependency adoption in this phase; realistically mostly SKIP/later.

### 4.4 durable_rules (`jruizgit/rules`)
- Rete-based forward-chaining rules engine with C core (`src/rules/{json,rete,state,events,regex}.c`), Python bindings (`libpy/durable/engine.py`, `lang.py`: `ruleset`, `when_all`, `when_any`, `when_start`, `statechart`, `flowchart`, `count`, `pri`, `distinct`, `timeout`, `post`, `assert_fact`, `retract_fact`, `get_state`), Node and Ruby bindings.
- Maintenance/toolchain risk: last push 2025-07-15; 206 open issues; `package.json` pins Node `>=12.11 <13.11`; `setup.py` classifiers list Python 2.6–3.4 era and builds a C extension (`durable_rules_engine`); no evidence of prebuilt wheels for current Python/Windows in the source inspected.
- Agent 6 already implements deterministic rule candidates in plain Python (`alerts.py::_rule_candidates`) with small rule volume (6 default rules) and explicit SQLAlchemy state; adopting a C Rete engine adds build/toolchain risk with little benefit. Stance: SKIP (keep the rule-design vocabulary as inspiration only).

### 4.5 openNPL (`open-risk/openNPL`)
- Django platform for EBA NPL loan-level templates: apps `npl_portfolio` (Portfolio, PortfolioSnapshot, Counterparty/Group, Loan, PropertyCollateral, NonPropertyCollateral, Forbearance, Enforcement, HistoricalRepayment, ExternalCollection, Mortgage; `eba_field_helpers.py` with EBA ITS 2023/2083 mandatory/recommended/legacy help texts) and `sflp_portfolio` (Fannie Mae SFLP templates); DRF viewsets per table; Swagger/redoc endpoints; tests.
- No alerting, no case management, no scenario or impact analytics were found in the source (`grep` for npv/irr/provision/expected loss/LGD/PD/EAD/impairment/default analytics returns only model field names and fixtures). README itself warns the current release is a development version with no security features.
- Stance: SKIP. Optional low-priority reference for enriching Module 1's exposure data dictionary (forbearance, enforcement, historical repayment, days-past-due, collateral detail fields) if Agent 6 ever adds loan-level inputs — that would be a new data-model decision, not a code integration.

## 5. Conclusion

- **IRIS is the only project with strong domain/feature overlap** with Agent 6's operational core (alerts prioritisation, correlation/dedup, investigation cases, operations dashboard). Its backend is Python/LGPL and its frontend Svelte/AGPL, so the right mode is **ADAPT/REBUILD ideas clean-room**, not copy code.
- **OpenCTI** is a large, actively maintained platform whose useful patterns (relation inference explanations, trigger notifications, dedup hashing) are TypeScript/GraphQL and partly EE-licensed; treat as reference architecture only.
- **Riskfolio-Lib** is well-maintained and permissively licensed, but its optimisation/return-series model does not match Agent 6's data; relevant only as a future formula reference for risk measures/concentration — and any loss estimate would still have to respect Agent 6's "no unsupported loss" rule.
- **durable_rules** and **openNPL** are not recommended for integration (maintenance/toolchain risk; domain mismatch respectively).

The concrete mapping (REUSE / ADAPT / REBUILD / SKIP with effort, compatibility, license risk and impact) is in `FEATURE_MAPPING.md`; source-level details and code excerpts are in `SOURCE_CODE_ANALYSIS.md`; licence analysis is in `LICENSE_REVIEW.md`; the recommended roadmap is in `INTEGRATION_PROPOSAL.md`.
