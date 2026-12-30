import { useCallback, useRef, useState } from 'react'
import { Building2, LoaderCircle, RefreshCw, X } from 'lucide-react'
import Sidebar from './components/Sidebar'
import Header from './components/Header'
import DetailDrawer, { type DrillDetail } from './components/DetailDrawer'
import { useCorporateRisk } from './hooks/useCorporateRisk'
import Overview from './pages/Overview'
import RiskAnalysis from './pages/RiskAnalysis'
import EvidenceIntelligence from './pages/EvidenceIntelligence'
import HistoricalAnalysis from './pages/HistoricalAnalysis'
import AIExplanation from './pages/AIExplanation'
import RiskPreferences from './pages/RiskPreferences'
import { CalculationMethodologyView, ScoreContributionView } from './pages/ExplainabilityViews'
import RiskChangeIntelligence from './pages/change/RiskChangeIntelligence'
import EvidenceProvenancePage from './pages/evidence/EvidenceProvenancePage'
import ClaimLifecyclePage from './pages/lifecycle/ClaimLifecyclePage'
import RiskIntelligence from './pages/intel/RiskIntelligence'
import MonitoringOverviewPage from './pages/monitoring/MonitoringOverviewPage'
import MonitoringEventTimelinePage from './pages/monitoring/MonitoringEventTimelinePage'
import MonitoringRunsPage from './pages/monitoring/MonitoringRunsPage'
import MonitoringExceptionsPage from './pages/monitoring/MonitoringExceptionsPage'
import { LIFECYCLE_PAGE_TABS, LIFECYCLE_TABS, LIFECYCLE_TAB_TO_SUBPAGE, findAgent5Subpage } from './data/agent5Navigation'
import { DIMENSIONS } from './pages/shared'
import { useTranslation } from './i18n/useTranslation'
import { LanguageProvider } from './i18n/LanguageProvider'
import GuidedTour from '../../shared/onboarding/GuidedTour'
import { TOURS } from '../../shared/onboarding/tours'
import { useGuidedTour } from '../../shared/onboarding/useGuidedTour'

// Deep links: `?a5=<subpage id>` selects a subpage directly. Legacy lifecycle query parameters
// (`lc_tab`, `lc_review`) still open the matching module 07 / 08 subpage (or tab of Claim Lifecycle).
function initialPageFromUrl(): string {
  const q = new URLSearchParams(window.location.search)
  const a5 = q.get('a5') ?? ''
  if (a5 && findAgent5Subpage(a5)) return a5
  const lcTab = q.get('lc_tab') ?? ''
  if (lcTab && LIFECYCLE_TAB_TO_SUBPAGE[lcTab]) return LIFECYCLE_TAB_TO_SUBPAGE[lcTab]
  if (q.get('lc_review')) return 'match-review'
  return 'overview'
}

function initialLifecycleTabFromUrl(): string {
  const t = new URLSearchParams(window.location.search).get('lc_tab') ?? ''
  return LIFECYCLE_TABS.includes(t) ? t : ''
}

export default function Agent5Workspace({ onBack }: { onBack: () => void }) {
  // Global language state for the entire Agent 5 workspace (one provider, persisted in localStorage).
  return <LanguageProvider><Agent5WorkspaceInner onBack={onBack} /></LanguageProvider>
}

function Agent5WorkspaceInner({ onBack }: { onBack: () => void }) {
  const { t } = useTranslation()
  const tour = useGuidedTour('agent5')
  const [page, setPageState] = useState<string>(initialPageFromUrl)
  const [initialPage] = useState(page)
  const [initialLcTab] = useState(initialLifecycleTabFromUrl)
  const navigatedRef = useRef(false)
  const [detail, setDetail] = useState<DrillDetail | null>(null)
  const [selectedDimension, setSelectedDimension] = useState<string | null>(null)
  const [provenanceIntent, setProvenanceIntent] = useState<{ entityId: string; assessmentId?: string; evidenceId?: string; claimId?: string } | null>(null)
  const [monitorRunFocus, setMonitorRunFocus] = useState<string | null>(null)
  const corp = useCorporateRisk()

  const setPage = useCallback((next: string) => {
    navigatedRef.current = true
    setPageState(next)
    const q = new URLSearchParams(window.location.search)
    q.set('a5', next)
    window.history.replaceState(null, '', `${window.location.pathname}?${q.toString()}${window.location.hash}`)
  }, [])

  const open = (d: DrillDetail) => setDetail(d)
  const selectDimension = (dimensionId: string) => {
    setSelectedDimension(dimensionId)
    setDetail({ type: 'dimension', dimensionId })
  }
  const closeDetail = () => { setDetail(null); setSelectedDimension(null) }
  const handleReload = () => { setSelectedDimension(null); corp.reload() }

  const selectedName = selectedDimension ? t(DIMENSIONS.find((d) => d.id === selectedDimension)?.full ?? selectedDimension) : null
  const sub = findAgent5Subpage(page)
  const pageLabel = sub ? t(sub.page.label) : t('Overview')
  const pageSubtitle = sub ? `${sub.module.number} · ${t(sub.module.name)} — ${t(sub.page.description)}` : t('Overall corporate risk score and assessment status.')

  if (!corp.assessment) {
    return (
      <div className="app-shell">
        <Sidebar page={page} setPage={setPage} online={corp.online} onBack={onBack} />
        <main className="main-area">
          <Header title={pageLabel} subtitle={pageSubtitle} />
          <div className="page-content">
            <div className="panel empty-state">
              <span className="empty-icon"><Building2 size={25} /></span>
              <h3>{t("Corporate Risk Assessment")}</h3>
              <p>{corp.busy ? t('Loading mock assessment…') : corp.error || t('Run the mock assessment to begin.')}</p>
              <button className="primary-button" onClick={handleReload} disabled={corp.busy}>
                {corp.busy ? <LoaderCircle className="spin" size={17} /> : <><RefreshCw size={15} />{' '}{t("Load mock assessment")}</>}
              </button>
            </div>
          </div>
        </main>
      </div>
    )
  }

  const a = corp.assessment
  const lcInfo = LIFECYCLE_PAGE_TABS[page]
  const lcInitialTab = lcInfo
    ? (page === initialPage && !navigatedRef.current && initialLcTab ? initialLcTab : lcInfo.tab)
    : undefined
  const lcFocus = lcInfo?.focus
  const openProvenance = (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => {
    setProvenanceIntent(intent)
    setPage('evidence-provenance')
  }
  const openRuns = (runId?: string) => {
    setMonitorRunFocus(runId ?? null)
    setPage('monitoring-runs')
  }
  const provenancePage = (tab: string) => (
    <EvidenceProvenancePage key={page} initialTab={tab} intent={provenanceIntent} onIntentConsumed={() => setProvenanceIntent(null)} />
  )

  const renderPage = () => {
    switch (page) {
      // 01 · Corporate Risk Assessment
      case 'overview': return <Overview assessment={a} busy={corp.busy} onReload={handleReload} onOpenDetail={open} selectedDimension={selectedDimension} onSelectDimension={selectDimension} />
      case 'risk-analysis': return <RiskAnalysis assessment={a} onOpenDetail={open} selectedDimension={selectedDimension} onSelectDimension={selectDimension} />
      case 'risk-preferences': return <RiskPreferences weights={corp.weights} setWeights={corp.setWeights} weightTotal={corp.weightTotal} weightValid={corp.weightValid} preview={corp.preview} busy={corp.busy} />
      // 02 · Risk Explainability
      case 'score-contribution': return <ScoreContributionView assessment={a} />
      case 'calculation-methodology': return <CalculationMethodologyView assessment={a} />
      case 'historical-snapshots': return <HistoricalAnalysis history={corp.history} onOpenDetail={open} />
      case 'ai-explanation': return <AIExplanation assessment={a} onOpenDetail={open} />
      // 03 · Risk Reasoning & Propagation (existing Risk Intelligence page, focused sections)
      case 'risk-dependency-graph': return <RiskIntelligence key={page} assessment={a} onOpenDetail={open} onSelectDimension={selectDimension} focusSection="graph" />
      case 'risk-propagation': return <RiskIntelligence key={page} assessment={a} onOpenDetail={open} onSelectDimension={selectDimension} focusSection="propagation" />
      case 'what-if-scenario': return <RiskIntelligence key={page} assessment={a} onOpenDetail={open} onSelectDimension={selectDimension} focusSection="what-if" />
      case 'decision-intelligence': return <RiskIntelligence key={page} assessment={a} onOpenDetail={open} onSelectDimension={selectDimension} focusSection="decision" />
      // 04 · Autonomous Corporate Monitoring (Agent 5 corporate monitoring workspace — Phase 14)
      case 'monitoring-overview': return <MonitoringOverviewPage key={page} onOpenRuns={openRuns} onOpenEvents={() => setPage('event-timeline')} onOpenAlerts={() => setPage('monitoring-alerts')} />
      case 'event-timeline': return <MonitoringEventTimelinePage key={page} onOpenProvenance={openProvenance} onOpenRuns={openRuns} />
      case 'monitoring-runs': return <MonitoringRunsPage key={page} focusRunId={monitorRunFocus} onFocusRunConsumed={() => setMonitorRunFocus(null)} onOpenProvenance={openProvenance} onOpenEvents={() => setPage('event-timeline')} />
      case 'monitoring-alerts': return <MonitoringExceptionsPage key={page} onOpenRuns={openRuns} />
      // 05 · Risk Change Intelligence (existing page, focused sections)
      case 'risk-change-analysis': return <RiskChangeIntelligence key={page} focusSection="overview" />
      case 'driver-attribution': return <RiskChangeIntelligence key={page} focusSection="drivers" />
      case 'waterfall-analysis': return <RiskChangeIntelligence key={page} focusSection="waterfall" />
      case 'shapley-attribution': return <RiskChangeIntelligence key={page} focusSection="shapley" />
      // 06 · Evidence-to-Risk Intelligence (existing Evidence Intelligence page + Evidence Provenance tabs)
      case 'evidence-intelligence': return <EvidenceIntelligence assessment={a} onOpenDetail={open} selectedDimension={selectedDimension} />
      case 'evidence-provenance': return provenancePage('visualiser')
      case 'claim-verification': return provenancePage('claims')
      case 'evidence-quality': return provenancePage('quality')
      case 'audit-trail': return provenancePage('audit')
      // 07 · Persistent Claim & Temporal Intelligence (existing Claim Lifecycle tabs)
      case 'claim-lifecycle':
      case 'claim-evolution':
      case 'evidence-evolution':
      case 'longitudinal-analysis':
      // 08 · Claim Lifecycle Operations (existing Operations / Match Review tabs)
      case 'operations-dashboard':
      case 'synchronization-monitor':
      case 'match-review':
      case 'resolution-management':
        return <ClaimLifecyclePage key={page} initialTab={lcInitialTab} focusSection={lcFocus} onOpenProvenance={openProvenance} />
      default: return <Overview assessment={a} busy={corp.busy} onReload={handleReload} onOpenDetail={open} selectedDimension={selectedDimension} onSelectDimension={selectDimension} />
    }
  }

  return (
    <div className="app-shell">
      <Sidebar page={page} setPage={setPage} online={corp.online} onBack={onBack} />
      <main className="main-area" data-tour="agent5-content">
        <Header title={pageLabel} subtitle={pageSubtitle} onGuide={tour.start} />
        <div className="page-content">
          {corp.error && <div className="error-box">{corp.error}</div>}
          {selectedName && (
            <div className="selection-chip">
              <span>{t("Viewing dimension:")}{' '}<b>{selectedName}</b></span>
              <span className="new-badge">{t("NEW")}</span>
              <button onClick={closeDetail} aria-label={t("Clear selection")}><X size={13} />{' '}{t("Clear")}</button>
            </div>
          )}
          {sub?.page.embeddedNote && (
            <div className="rc-notice a5-embedded-note" data-testid="embedded-note">{t(sub.page.embeddedNote)}</div>
          )}
          {renderPage()}
        </div>
      </main>
      <DetailDrawer detail={detail} assessment={a} history={corp.history} onClose={closeDetail} />
      <GuidedTour tour={TOURS.agent5} controller={tour} />
    </div>
  )
}
