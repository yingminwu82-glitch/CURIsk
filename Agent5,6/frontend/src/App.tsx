import { useState } from 'react'
import MainDashboard from './pages/MainDashboard'
import Agent5Workspace from './agents/agent5'
import Agent6Workspace from './agents/agent6'
import MonitoringWorkspace from './pages/monitoring/MonitoringWorkspace'
import OrchestratorWorkspace from './pages/orchestrator/OrchestratorWorkspace'
import IntegrationWorkspace from './integration/IntegrationWorkspace'
import AgentModuleWorkspace from './agent-modules/AgentModuleWorkspace'
import { LanguageProvider } from './agents/agent5/i18n/LanguageProvider'

const ORCH_VIEWS = ['orchestrator', 'reviews', 'cases', 'trace']
const MEMBER_AGENT_VIEWS = ['agent1', 'agent2', 'agent3', 'agent4']

export default function App() {
  return (
    <LanguageProvider>
      <AppInner />
    </LanguageProvider>
  )
}

function AppInner() {
  // Restore the Agent 6 workspace from its own URL query state after a browser refresh (`?a6=...`).
  // The Integration Workspace opens via `?integration` (or `#integration`) and is otherwise opt-in.
  // Default entry remains the Main Dashboard for every URL without `a6`/`integration`.
  const [view, setView] = useState(() => {
    try {
      const params = new URLSearchParams(window.location.search)
      if (params.has('integration') || window.location.hash === '#integration') return 'integration'
      return params.has('a6') ? 'agent6' : 'main'
    } catch {
      return 'main'
    }
  })

  if (view === 'main') return <MainDashboard onOpenView={setView} />
  if (view === 'agent5') return <Agent5Workspace onBack={() => setView('main')} />
  if (view === 'agent6') return <Agent6Workspace onBack={() => setView('main')} />
  if (view === 'integration') return <IntegrationWorkspace onBack={() => setView('main')} onOpenView={setView} />
  if (MEMBER_AGENT_VIEWS.includes(view)) {
    return <AgentModuleWorkspace agentNumber={Number(view.slice(-1)) as 1 | 2 | 3 | 4} onBack={() => setView('main')} />
  }
  if (ORCH_VIEWS.includes(view)) return <OrchestratorWorkspace initialTab={view} onBack={() => setView('main')} onOpenAgent={(number) => setView(`agent${number}`)} />
  return <MonitoringWorkspace initialTab={view} onBack={() => setView('main')} />
}
