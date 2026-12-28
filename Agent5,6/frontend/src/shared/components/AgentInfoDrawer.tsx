import { ArrowRight, Clock3, X } from 'lucide-react'
import type { AgentMeta } from '../../data/agents'

export default function AgentInfoDrawer({ agent, onClose }: { agent: AgentMeta | null; onClose: () => void }) {
  if (!agent) return null
  return (
    <div className="drawer-overlay" onClick={onClose}>
      <aside className="drawer" onClick={(e) => e.stopPropagation()}>
        <div className="drawer-head">
          <div><div className="eyebrow">AGENT {agent.number}</div><h3>{agent.name}</h3></div>
          <button className="drawer-close" onClick={onClose}><X size={17} /></button>
        </div>

        <div className={`agent-status ${agent.status === 'COMPLETED' ? 'ok' : 'pending'}`}>
          {agent.status === 'COMPLETED' ? <span>COMPLETED</span> : <><Clock3 size={13} /> <span>NOT YET IMPLEMENTED</span></>}
        </div>

        <p className="drawer-desc">{agent.short}</p>

        <div className="drawer-section"><b>Responsibility</b><p>{agent.short}</p></div>
        <div className="drawer-section"><b>Expected inputs</b><p className="mono">{agent.inputs}</p></div>
        <div className="drawer-section"><b>Expected outputs</b><p className="mono">{agent.outputs}</p></div>
        <div className="drawer-section"><b>Dependencies</b><p>{agent.dependencies}</p></div>
        <div className="drawer-section"><b>Status</b><p>{agent.status === 'COMPLETED' ? 'Implemented and available.' : 'Not yet implemented. No operational dashboard is available.'}</p></div>

        {agent.status === 'COMPLETED' && <button className="primary-button drawer-open"><ArrowRight size={15} /> Open Agent 5 workspace</button>}
      </aside>
    </div>
  )
}
