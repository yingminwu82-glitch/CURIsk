import { useCallback, useEffect, useMemo, useState } from 'react'
import { ArrowLeft, Bell, ChevronDown, Database, HelpCircle, RefreshCw, Sparkles } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6EntityOverview } from './types/agent6'
import ActionsPage from './ActionsPage'
import CasesPage from './CasesPage'
import DashboardPage from './DashboardPage'
import ImpactAssessmentPage from './ImpactAssessmentPage'
import PrioritisationPage from './PrioritisationPage'
import RelationshipExposurePage from './RelationshipExposurePage'
import ScenarioAnalysisPage from './ScenarioAnalysisPage'
import { A6LanguageProvider, useA6 } from './i18n'
import LanguageSwitcher from './components/LanguageSwitcher'
import GuidedTour from '../../shared/onboarding/GuidedTour'
import { TOURS } from '../../shared/onboarding/tours'
import { useGuidedTour } from '../../shared/onboarding/useGuidedTour'
import { DataNatureChip, ErrorBox, LevelChip, Notice, fmtMoney } from './shared'
import './agent6-i18n.css'
import './agent6-modules.css'
import './agent6-light.css'

const STORAGE_ENTITY = 'curisk.agent6.entity'
const DEMO_ENTITY = 'HYPOTHETICAL-IMPACT-DEMO'

export const AGENT6_MODULES = [
  { id: 'relationship', num: '01', name: 'Relationship & Exposure', short: 'Relationship network, facilities & exposure analysis' },
  { id: 'impact', num: '02', name: 'Impact Assessment', short: 'Risk contribution, dimension & event decomposition' },
  { id: 'scenarios', num: '03', name: 'Exposure Scenarios', short: 'Scenario simulation, stress, sensitivity & comparison' },
  { id: 'prioritisation', num: '04', name: 'Risk Prioritisation & Early Warning', short: 'Alert rules, priority, dedup, correlation, escalation' },
  { id: 'actions', num: '05', name: 'Action Intelligence & Recommendations', short: 'Recommended actions, owners, suggested deadlines' },
  { id: 'cases', num: '06', name: 'Investigation & Case Management', short: 'Tasks, checklist, notes, evidence, SLA, outcomes' },
  { id: 'dashboard', num: '07', name: 'Alert Lifecycle & Impact Dashboard', short: 'Inbox, lifecycle, resolution records, exposure overview' },
] as const
const CORE_MODULE_COUNT = 3
type ModuleId = typeof AGENT6_MODULES[number]['id']

const MODULE_IDS = AGENT6_MODULES.map((m) => m.id) as string[]

function initialModule(): ModuleId {
  try {
    const fromUrl = new URLSearchParams(window.location.search).get('a6')
    if (fromUrl && MODULE_IDS.includes(fromUrl)) return fromUrl as ModuleId
  } catch { /* ignore */ }
  return 'relationship'
}

function initialEntity(): string {
  try {
    const params = new URLSearchParams(window.location.search)
    return params.get('a6_entity') || window.localStorage.getItem(STORAGE_ENTITY) || ''
  } catch { return '' }
}

function writeUrl(module: ModuleId, entityId: string) {
  try {
    const url = new URL(window.location.href)
    url.searchParams.set('a6', module)
    if (entityId) url.searchParams.set('a6_entity', entityId)
    window.history.replaceState(null, '', url.toString())
  } catch { /* ignore */ }
}

export default function Agent6Workspace({ onBack }: { onBack: () => void }) {
  const back = () => {
    try {
      const url = new URL(window.location.href)
      url.searchParams.delete('a6')
      url.searchParams.delete('a6_sub')
      url.searchParams.delete('a6_entity')
      window.history.replaceState(null, '', url.toString())
    } catch { /* ignore */ }
    onBack()
  }
  return (
    <A6LanguageProvider>
      <Agent6WorkspaceInner onBack={back} />
    </A6LanguageProvider>
  )
}

function Agent6WorkspaceInner({ onBack }: { onBack: () => void }) {
  const { t, e, language } = useA6()
  const tour = useGuidedTour('agent6')
  const [module, setModuleState] = useState<ModuleId>(initialModule)
  const [entityId, setEntityId] = useState<string>(initialEntity)
  const [entities, setEntities] = useState<A6EntityOverview[]>([])
  const [entitiesError, setEntitiesError] = useState('')
  const [tick, setTick] = useState(0)
  const [entTick, setEntTick] = useState(0)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [focusCaseId, setFocusCaseId] = useState<string | null>(null)
  const [expandedModules, setExpandedModules] = useState<Partial<Record<ModuleId, boolean>>>(() => ({ [initialModule()]: true }))

  const loadEntities = useCallback(async () => {
    try {
      const res = await agent6Api.entities()
      setEntities(res.items)
      setEntitiesError('')
      return res.items
    } catch (error) {
      setEntitiesError(error instanceof Error ? error.message : String(error))
      return []
    }
  }, [])

  useEffect(() => {
    void loadEntities().then((items) => {
      if (items.length === 0) return
      setEntityId((cur) => {
        if (cur && items.some((entry) => entry.entity_id === cur)) return cur
        const demo = items.find((entry) => entry.entity_id === DEMO_ENTITY)
        return demo ? demo.entity_id : items[0].entity_id
      })
    })
  }, [loadEntities, entTick])

  const setModule = (m: ModuleId, sub?: string) => {
    setModuleState(m)
    setExpandedModules((cur) => ({ ...cur, [m]: true }))
    try {
      const url = new URL(window.location.href)
      if (sub) url.searchParams.set('a6_sub', sub)
      else url.searchParams.delete('a6_sub')
      window.history.replaceState(null, '', url.toString())
    } catch { /* ignore */ }
    writeUrl(m, entityId)
    window.dispatchEvent(new PopStateEvent('popstate'))
  }
  const selectEntity = (id: string) => {
    setEntityId(id); setFocusCaseId(null)
    try { window.localStorage.setItem(STORAGE_ENTITY, id) } catch { /* ignore */ }
    writeUrl(module, id)
  }
  const refreshAll = () => { setTick((x) => x + 1); setEntTick((x) => x + 1) }

  const seedDemo = async () => {
    setErr(''); setMsg(''); setBusy(true)
    try {
      const res = await agent6Api.seedHypotheticalDemo()
      const ids = res.entities.map((entry) => entry.entity_id)
      setMsg(t('HYPOTHETICAL demo data ready ({ids}). These are fabricated demo entities, clearly labelled HYPOTHETICAL — not real companies. Alerts, impact assessments and cases are created only when you run the Agent 6 workflow.', { ids: ids.join(', ') }))
      await loadEntities()
      setEntityId(DEMO_ENTITY)
      try { window.localStorage.setItem(STORAGE_ENTITY, DEMO_ENTITY) } catch { /* ignore */ }
      writeUrl(module, DEMO_ENTITY)
      refreshAll()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const openCase = (caseId: string) => { setFocusCaseId(caseId); setModule('cases'); setTick((x) => x + 1) }

  const current = useMemo(() => AGENT6_MODULES.find((m) => m.id === module) ?? AGENT6_MODULES[0], [module])
  const entity = useMemo(() => entities.find((entry) => entry.entity_id === entityId) ?? null, [entities, entityId])
  const demoLoaded = entities.some((entry) => entry.entity_id === DEMO_ENTITY)
  const moduleSubcategories: Partial<Record<ModuleId, { id?: string; label: string }[]>> = {
    relationship: [
      { id: 'overview', label: 'Overview' }, { id: 'network', label: 'Relationship Network' },
      { id: 'relationships', label: 'Entity Relationships' }, { id: 'exposure', label: 'Exposure Analysis' },
    ],
    impact: [
      { id: 'overview', label: 'Overview' }, { id: 'risk', label: 'Risk Contribution' },
      { id: 'dimension', label: 'Dimension Breakdown' }, { id: 'event', label: 'Event Contribution' },
    ],
    scenarios: [
      { id: 'studio', label: 'Scenario Studio' }, { id: 'stress', label: 'Stress Testing' },
      { id: 'sensitivity', label: 'Sensitivity Analysis' }, { id: 'comparison', label: 'Scenario Comparison' },
      { id: 'history', label: 'Run History' },
    ],
    prioritisation: [{ id: 'alerts', label: 'Alerts & Rules' }, { id: 'clusters', label: 'Alert Clusters' }],
    actions: [{ label: 'Recommended Actions' }],
    cases: [{ label: 'Investigation Cases' }],
    dashboard: [{ label: 'Alert Lifecycle Overview' }],
  }

  const renderModuleNav = (item: typeof AGENT6_MODULES[number]) => {
    const open = !!expandedModules[item.id]
    return <div className={`a6-nav-module ${open ? 'open' : ''} ${module === item.id ? 'active-module' : ''}`} key={item.id}>
      <button type="button" className="a6-nav-module-head" aria-expanded={open} aria-controls={`a6-nav-pages-${item.id}`} onClick={() => setExpandedModules((cur) => ({ ...cur, [item.id]: !open }))} data-testid={`a6-nav-${item.id}`}>
        <span className="a6-nav-num">{item.num}</span>
        <span className="a6-nav-module-name">{t(item.name)}</span>
        <ChevronDown size={14} className="a6-nav-chevron" aria-hidden="true" />
      </button>
      {open && <div className="a6-nav-subcategories" id={`a6-nav-pages-${item.id}`} role="group" aria-label={t(item.name)}>
        {(moduleSubcategories[item.id] ?? []).map((sub) => <button type="button" key={sub.id ?? sub.label} className={sub.id && new URLSearchParams(window.location.search).get('a6_sub') === sub.id && module === item.id ? 'active' : ''} onClick={() => setModule(item.id, sub.id)}>{t(sub.label)}</button>)}
      </div>}
    </div>
  }

  return (
    <div className="a6-shell" data-testid="a6-workspace" data-lang={language}>
      <aside className="a6-sidebar" data-testid="a6-sidebar" data-tour="a6-sidebar">
        <button type="button" className="rc-btn a6-dashboard-back" data-testid="a6-back" onClick={onBack}><ArrowLeft size={14} /> {t('Main Dashboard')}</button>
        <div className="a6-brand">
          <span className="a6-brand-mark"><Bell size={16} /></span>
          <div><b>CURisk · Agent 6</b><small>{t('IMPACT & ALERT')}</small></div>
        </div>
        <div className="a6-sidebar-section-label">{t('MODULES · 7')}</div>
        <nav className="a6-nav" aria-label={t('Agent 6 modules')}>
          <div className="a6-nav-group-label">{t('Core risk workspace · Modules 01–03')}</div>
          {AGENT6_MODULES.slice(0, CORE_MODULE_COUNT).map(renderModuleNav)}
          <div className="a6-nav-group-label">{t('Alert & case operations · Modules 04–07')}</div>
          {AGENT6_MODULES.slice(CORE_MODULE_COUNT).map(renderModuleNav)}
        </nav>
        <div className="a6-entity-card" data-testid="a6-entity-card">
          <small className="a6-card-label">{t('SELECTED COMPANY')}</small>
          {entity ? <><b className="a6-entity-name">{entity.entity_label}</b><code className="a6-entity-id">{entity.entity_id}</code><DataNatureChip nature={entity.data_nature} /><dl className="a6-entity-facts"><div><dt>{t('Agent 5 risk score')}</dt><dd>{entity.latest_agent5?.risk_score ?? '—'}{entity.latest_agent5?.risk_level ? ` · ${e(entity.latest_agent5.risk_level)}` : ''}</dd></div><div><dt>{t('Agent 6 impact')}</dt><dd>{entity.latest_impact ? <LevelChip level={entity.latest_impact.overall_impact_level} /> : t('Not assessed')}</dd></div><div><dt>{t('Open alerts')}</dt><dd>{entity.alerts_open} / {entity.alerts_total}</dd></div><div><dt>{t('Open cases / overdue')}</dt><dd>{entity.cases_open} / {entity.cases_overdue}</dd></div><div><dt>{t('Recorded exposure')}</dt><dd>{entity.actual_outstanding_exposure === null ? t('Not recorded') : fmtMoney(entity.actual_outstanding_exposure, entity.exposure_currency)}</dd></div><div><dt>{t('Data completeness')}</dt><dd>{entity.exposure_completeness_score === null ? '—' : `${Math.round(entity.exposure_completeness_score * 100)}%`}</dd></div></dl></> : <span className="muted">{t('No entity selected')}</span>}
        </div>
      </aside>
      <div className="a6-main">
        <header className="a6-topbar" data-testid="a6-topbar" data-tour="a6-topbar">
          <div className="a6-topbar-title">
            <span className="a6-topbar-num">{current.num}</span>
            <div>
              <small>{t('AGENT 6 · MODULE {num} / 07', { num: current.num })}</small>
              <h1>{t(current.name)}</h1>
            </div>
          </div>
          <div className="a6-topbar-actions">
            <button type="button" className="rc-btn" onClick={tour.start} data-testid="agent6-guide-button">
              <HelpCircle size={13} /> {t('Guide')}
            </button>
            <LanguageSwitcher />
            <label className="a6-entity-select">
              <span>{t('Company')}</span>
              <select data-testid="a6-entity-select" value={entityId} onChange={(ev) => selectEntity(ev.target.value)}>
                {entities.length === 0 && <option value="">{t('No entities available')}</option>}
                {entities.map((entry) => (
                  <option key={entry.entity_id} value={entry.entity_id}>{entry.entity_label} · {entry.entity_id}{entry.data_nature !== 'REAL' ? ` [${e(entry.data_nature)}]` : ''}</option>
                ))}
              </select>
            </label>
            <button type="button" className="rc-btn" data-testid="a6-refresh" onClick={refreshAll}><RefreshCw size={13} /> {t('Refresh')}</button>
            <button type="button" className="rc-btn" data-testid="a6-seed-demo" onClick={() => void seedDemo()} disabled={busy} title={t('Seed clearly-labelled HYPOTHETICAL demo entities (idempotent)')}><Sparkles size={13} /> {busy ? t('Seeding…') : demoLoaded ? t('HYPOTHETICAL demo loaded') : t('Seed HYPOTHETICAL demo')}</button>
          </div>
        </header>

        <div className="a6-content" data-tour="a6-content">
          {entitiesError && <ErrorBox message={t('Could not load Agent 6 entities: {error}', { error: entitiesError })} />}
          {err && <ErrorBox message={err} />}
          {msg && <Notice tone="warn" testId="a6-workspace-msg"><Database size={12} /> {msg}</Notice>}

          {!entitiesError && entities.length === 0 && (
            <div className="empty-note a6-no-entities" data-testid="a6-no-entities">
              {t('No companies are known to Agent 5 or Agent 6 yet. Run an Agent 5 corporate risk assessment first, or click “Seed HYPOTHETICAL demo” to load clearly-labelled hypothetical demo entities.')}
            </div>
          )}

          {entityId && entities.length > 0 && (
            <>
              {module === 'relationship' && <RelationshipExposurePage entityId={entityId} tick={tick} />}
              {module === 'impact' && <ImpactAssessmentPage entityId={entityId} tick={tick} />}
              {module === 'scenarios' && <ScenarioAnalysisPage entityId={entityId} tick={tick} />}
              {module === 'prioritisation' && <PrioritisationPage entityId={entityId} tick={tick} onOpenCase={openCase} />}
              {module === 'actions' && <ActionsPage entityId={entityId} tick={tick} />}
              {module === 'cases' && <CasesPage entityId={entityId} tick={tick} focusCaseId={focusCaseId} onFocusConsumed={() => setFocusCaseId(null)} />}
              {module === 'dashboard' && <DashboardPage entityId={entityId} tick={tick} onOpenCase={openCase} onGoModule={(m) => setModule(m as ModuleId)} />}
            </>
          )}
        </div>
      </div>
      <GuidedTour tour={TOURS.agent6} controller={tour} />
    </div>
  )
}
