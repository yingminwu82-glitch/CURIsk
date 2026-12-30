import { useEffect, useState } from 'react'
import { Activity, ArrowLeft, ChevronDown, FileText, Gauge, GitBranch, GitCompare, Milestone, Radar, ShieldCheck, Workflow } from 'lucide-react'
import { AGENT5_MODULES, findAgent5Subpage } from '../data/agent5Navigation'
import { useTranslation } from '../i18n/useTranslation'

const MODULE_ICONS: Record<string, typeof Gauge> = {
  'corporate-risk-assessment': Gauge,
  'risk-explainability': FileText,
  'risk-reasoning-propagation': GitBranch,
  'autonomous-corporate-monitoring': Radar,
  'risk-change-intelligence': GitCompare,
  'evidence-to-risk-intelligence': ShieldCheck,
  'persistent-claim-temporal-intelligence': Milestone,
  'claim-lifecycle-operations': Workflow,
}

export default function Sidebar({ page, setPage, online, onBack }: { page: string; setPage: (page: string) => void; online: boolean; onBack?: () => void }) {
  const { t } = useTranslation()
  const active = findAgent5Subpage(page)
  const activeModuleId = active?.module.id ?? AGENT5_MODULES[0].id
  // Each module is expandable/collapsible; the module that owns the active page is always kept open.
  const [expanded, setExpanded] = useState<Record<string, boolean>>(() => ({ [activeModuleId]: true }))

  useEffect(() => {
    setExpanded((cur) => (cur[activeModuleId] ? cur : { ...cur, [activeModuleId]: true }))
  }, [activeModuleId])

  return <aside className="sidebar a5-sidebar" aria-label={t("Agent 5 navigation")} data-tour="agent5-sidebar">
    {onBack && <button className="nav-link back-link" onClick={onBack}><ArrowLeft size={16} /><span>{t("Main Dashboard")}</span></button>}
    <div className="brand"><span className="brand-mark"><ShieldCheck size={16} /></span><span><b>{t("Corporate Risk")}</b><small>{t("AGENT 5 · INTELLIGENCE")}</small></span></div>
    <div className="workspace-select"><div className="workspace-icon">{t("A5")}</div><span><b>{t("Agent 5")}</b><small>{t("Corporate Risk Assessment")}</small></span></div>
    <nav className="nav-section a5-nav" aria-label={t("Eight modules")}>
      <div className="nav-label">{t("MODULES · 8")}</div>
      {AGENT5_MODULES.map((m) => {
        const Icon = MODULE_ICONS[m.id] ?? Gauge
        const isActiveModule = m.id === activeModuleId
        const open = !!expanded[m.id]
        const listId = `a5-module-pages-${m.id}`
        return (
          <div key={m.id} className={`nav-module ${isActiveModule ? 'active-module' : ''} ${open ? 'open' : ''}`} data-module-id={m.id}>
            <button
              type="button"
              className="nav-module-head"
              onClick={() => setExpanded((cur) => ({ ...cur, [m.id]: !cur[m.id] }))}
              aria-expanded={open}
              aria-controls={listId}
              data-testid={`module-${m.number}`}
              title={`${m.number} ${t(m.name)}`}
            >
              <span className="nav-module-num">{m.number}</span>
              <Icon size={15} className="nav-module-icon" aria-hidden="true" />
              <span className="nav-module-name">{t(m.name)}</span>
              <ChevronDown size={14} className="nav-module-chev" aria-hidden="true" />
            </button>
            {open && (
              <div className="nav-module-pages" id={listId} role="group" aria-label={t(m.name)}>
                {m.pages.map((p) => {
                  const isActive = page === p.id
                  return (
                    <button
                      type="button"
                      key={p.id}
                      className={`nav-link nav-subpage ${isActive ? 'active' : ''}`}
                      onClick={() => setPage(p.id)}
                      aria-current={isActive ? 'page' : undefined}
                      data-testid={`nav-${p.id}`}
                      title={`${m.number} ${t(m.name)} · ${t(p.label)}`}
                    >
                      <span className="nav-subpage-dot" aria-hidden="true" />
                      <span className="nav-subpage-label">{t(p.label)}</span>
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        )
      })}
    </nav>
    <div className="sidebar-bottom"><div className="system-status"><span className={`status-dot ${online ? '' : 'offline'}`} /><span><b>{online ? t('Backend connected') : t('API unavailable')}</b><small>{online ? t('Corporate risk engine ready') : t('Check backend connection')}</small></span><Activity size={16} /></div></div>
  </aside>
}
