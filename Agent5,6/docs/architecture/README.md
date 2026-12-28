# CURisk Directory Architecture

This document describes the current repository layout after the directory unification. Directory organization is the only architectural concern here; business rules, scoring formulas, API contracts and database schemas are unchanged.

## Top-level layout

```text
backend/
  app/
    main.py                      # FastAPI system entry point (routers, lifespan, static frontend mount)
    shared/                      # Cross-agent infrastructure
      core/{config.py,database.py}
      llm/{base.py,deepseek.py,mock.py}
    agents/
      agent5/                    # Agent 5 — Corporate Risk Assessment (corporate_risk_v1)
        __init__.py
        routes.py                # /api/corporate router
        models/{corporate_entities.py,claim_intelligence_entities.py}
        schemas/{corporate.py,change_intelligence.py,claim_intelligence.py,evidence_intelligence.py}
        services/                # scoring, confidence, weights, dimensions, events, report,
                                 # change_*, claim_*, evidence_*, llm_explainer, deepseek_adapter, mock_*
      agent6/                    # Agent 6 — Impact & Alert
        __init__.py
        routes.py                # /api/agent6 router
        models.py                # 9 a6_* tables
        schemas.py
        services/{core,impact,scenarios,alerts,cases,dashboard,demo}.py
    api/routes/{api,monitoring,orchestrator}.py   # system / other-agent routes
    models/{entities,monitoring_entities,orchestrator_entities}.py
    schemas/{ai,risk,monitoring,orchestrator}.py
    services/{fraud_providers,monitoring,orchestrator,risk_engine}/
  tests/                         # pytest suite (agent-agnostic project test directory)
  fraud_radar.db                 # SQLite database (unchanged by the migration)

frontend/
  src/
    App.tsx                      # React system entry point (view switch)
    main.tsx                     # React DOM mount
    index.css                    # Global styles
    data/agents.ts               # Agent registry (system-level)
    shared/
      components/{AgentInfoDrawer.tsx,ContextChat.tsx}
      services/api.ts            # Shared API client (corporate, monitoring, orchestrator, legacy transaction)
      types/index.ts             # Shared domain/DTO types
    agents/
      agent5/
        index.ts                 # Public module entry -> Agent5Workspace
        Agent5Workspace.tsx
        components/{Header,Sidebar,DetailDrawer}.tsx
        data/agent5Navigation.ts
        hooks/useCorporateRisk.ts
        i18n/{index.ts,LanguageProvider.tsx,runtime.ts,useTranslation.ts,locales/{en,zh-CN,zh-TW}.ts}
        pages/                   # Overview, RiskAnalysis, EvidenceIntelligence, EventTimeline,
                                 # HistoricalAnalysis, AIExplanation, RiskPreferences, Explanation views,
                                 # change/, evidence/, intel/, lifecycle/, monitoring/
      agent6/
        index.ts                 # Public module entry -> Agent6Workspace
        Agent6Workspace.tsx
        ActionsPage.tsx, CasesPage.tsx, DashboardPage.tsx, ImpactAssessmentPage.tsx,
        PrioritisationPage.tsx, RelationshipExposurePage.tsx, ScenarioAnalysisPage.tsx,
        AlertDetailDrawer.tsx, shared.tsx, agent6-i18n.css
        components/LanguageSwitcher.tsx
        i18n/{index.ts,translations.ts,serverPatterns.ts,types.ts,zh-CN.ts,zh-TW.ts}
        services/agent6Api.ts
        types/agent6.ts
    pages/                       # System dashboard + other-agent/legacy workspaces (kept in place)
      MainDashboard.tsx
      monitoring/MonitoringWorkspace.tsx       # Agents 1–4 monitoring views
      orchestrator/OrchestratorWorkspace.tsx   # Orchestrator views
      {AIReports,ApiMonitoring,CorporateRisk,Dashboard,Placeholder,ProviderEvidence,RiskPreferences,TransactionAnalysis}.tsx
  tests/                         # Node tests for Agent 5 intel helpers (intel.test.mjs, intel_entry.ts)

docs/
  agent5/                        # Agent 5 API contract, phase reports, research
  agent6/                        # Agent 6 architecture and i18n documentation
  architecture/                  # This document
```

## System-level entry points (remain in place)

| Layer | Entry point | Notes |
|---|---|---|
| Backend | `backend/app/main.py` | Creates the `FastAPI` app, registers `app.api.routes.api`, `app.agents.agent5.routes.router`, `app.api.routes.monitoring`, `app.agents.agent6.routes.router`, `app.api.routes.orchestrator`, serves `frontend/dist` |
| Backend deployment | `index.py` (repo root) | Vercel entry importing `app.main:app` (adds `backend/` to `sys.path`) |
| Frontend | `frontend/src/App.tsx` | View switcher: Main Dashboard, Agent 5, Agent 6, Orchestrator, Monitoring workspace |
| Frontend mount | `frontend/src/main.tsx` | Mounts `<App />` and imports global `index.css` |
| Agent registry | `frontend/src/data/agents.ts` | Six-agent metadata; Agent 5 → `view: 'agent5'`, Agent 6 → `view: 'agent6'` |

## Agent module entry points

| Module | Backend entry | Frontend entry |
|---|---|---|
| Agent 5 | `app.agents.agent5.routes:router` (`backend/app/agents/agent5/routes.py`) | `frontend/src/agents/agent5/index.ts` → `Agent5Workspace.tsx` |
| Agent 6 | `app.agents.agent6.routes:router` (`backend/app/agents/agent6/routes.py`) | `frontend/src/agents/agent6/index.ts` → `Agent6Workspace.tsx` |
| Shared | `app.shared.core` (config/database), `app.shared.llm` | `frontend/src/shared/{services/api.ts,types/index.ts,components}` |

Agent 5 and Agent 6 consume their own backend services through their `routes.py` modules; other code imports the concrete service/model/schema modules directly (no additional abstraction layer).

## Unchanged by directory unification

- Agent 5 Risk Engine formulas, Evidence Confidence, risk levels and dimension scoring.
- Agent 5 Corporate Risk API Contract v1.0.0 (`/api/corporate/*`) and Agent 6 API (`/api/agent6/*`).
- Database schema and existing SQLite data (`backend/fraud_radar.db`).
- `transaction_fraud_v1` modules (`backend/app/services/risk_engine`, `fraud_providers`, `models/entities.py`, `schemas/risk.py`, legacy frontend pages), Agents 1–4 monitoring pipeline (`backend/app/services/monitoring`, `frontend/src/pages/monitoring`) and Orchestrator (`backend/app/services/orchestrator`, `frontend/src/pages/orchestrator`) — still in their original directories, with only Python/TypeScript import paths updated.
- `backend/app/shared/core/config.py` resolves `BACKEND_DIR` to `backend/` so `.env` loading and the SQLite path are unchanged.

## OpenAPI compatibility note

`backend/app/main.py` keeps the Agent 6 `CaseUpdate` OpenAPI component name stable at its pre-migration value `app__schemas__agent6__CaseUpdate` (the generated name changed when the schema module moved to `app/agents/agent6/schemas.py`). The compatibility wrapper only renames the component key and its `$ref`s in the OpenAPI document; API paths, request/response structures and runtime validation are unchanged. The resulting `/openapi.json` is identical to the pre-migration document.

## Documentation index

- Agent 5: [`docs/agent5/API.md`](../agent5/API.md), [`docs/agent5/CONTRACT_FREEZE.md`](../agent5/CONTRACT_FREEZE.md), Phase reports under `docs/agent5/`.
- Agent 6: [`docs/agent6/agent6_impact_alert.md`](../agent6/agent6_impact_alert.md), [`docs/agent6/agent6_i18n.md`](../agent6/agent6_i18n.md).
- Project overview: [`README.md`](../../README.md), [`ROADMAP.md`](../../ROADMAP.md).

## Verification commands

```powershell
# Backend
cd backend
python -m pytest

# Frontend
cd frontend
npx tsc --noEmit -p tsconfig.json
npm run build
node --test tests/intel.test.mjs
```
