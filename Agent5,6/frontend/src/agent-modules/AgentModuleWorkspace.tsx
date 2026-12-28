import { ArrowLeft } from 'lucide-react'
import SystemLanguageSwitcher from '../shared/i18n/SystemLanguageSwitcher'

type AgentNumber = 1 | 2 | 3 | 4

const agentLabels: Record<AgentNumber, string> = {
  1: 'Agent 1 · Information Monitoring',
  2: 'Agent 2 · Entity Intelligence',
  3: 'Agent 3 · Event Detection',
  4: 'Agent 4 · Evidence Verification',
}

const memberAViews: Record<1 | 2, string> = {
  1: '/agent12.html?agent=1#timeline',
  2: '/agent12.html?agent=2#matching',
}

const isLocalDevelopment =
  typeof window !== 'undefined' &&
  (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1')
const memberBDashboard = import.meta.env.VITE_MEMBER_B_DASHBOARD_URL ||
  (isLocalDevelopment ? 'http://127.0.0.1:8130/dashboard' : `${window.location.origin}/member-b/dashboard`)

function memberBDashboardUrl(agentNumber: 3 | 4) {
  const url = new URL(memberBDashboard, window.location.origin)
  url.searchParams.set('view', `agent${agentNumber}`)
  return url.toString()
}

export default function AgentModuleWorkspace({ agentNumber, onBack }: { agentNumber: AgentNumber; onBack: () => void }) {
  const source = agentNumber === 1
    ? memberAViews[1]
    : agentNumber === 2
      ? memberAViews[2]
      : memberBDashboardUrl(agentNumber)

  return (
    <div className="agent-module-host">
      <header className="agent-module-hostbar">
        <button type="button" className="mon-btn" onClick={onBack}>
          <ArrowLeft size={14} /> Main Dashboard
        </button>
        <strong>{agentLabels[agentNumber]}</strong>
        <SystemLanguageSwitcher />
      </header>
      <iframe
        className="agent-module-frame"
        title={agentLabels[agentNumber]}
        src={source}
        style={{ display: 'block', width: '100%', height: 'calc(100vh - 58px)', border: 0, background: '#fff' }}
        allow="clipboard-read; clipboard-write"
      />
    </div>
  )
}
