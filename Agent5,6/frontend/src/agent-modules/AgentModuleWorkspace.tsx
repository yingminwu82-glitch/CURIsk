import { useEffect, useRef, useState } from 'react'
import { Activity, ArrowLeft, HelpCircle, Network, Radio, ShieldCheck } from 'lucide-react'
import SystemLanguageSwitcher from '../shared/i18n/SystemLanguageSwitcher'
import GuidedTour from '../shared/onboarding/GuidedTour'
import { TOURS, type TourId } from '../shared/onboarding/tours'
import { useGuidedTour } from '../shared/onboarding/useGuidedTour'
import {
  getSystemLanguage,
  useSystemLanguage,
  useSystemTranslate,
  type SystemLanguage,
} from '../shared/i18n/systemLanguage'

type AgentNumber = 1 | 2 | 3 | 4

const agentLabels: Record<AgentNumber, string> = {
  1: 'Agent 1 · Information Monitoring',
  2: 'Agent 2 · Entity Intelligence',
  3: 'Agent 3 · Event Detection',
  4: 'Agent 4 · Evidence Verification',
}

const AGENT_ICONS = {
  1: Radio,
  2: Network,
  3: Activity,
  4: ShieldCheck,
} as const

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

function withEmbeddedLanguage(url: string, language: SystemLanguage): string {
  const parsed = new URL(url, window.location.origin)
  parsed.searchParams.set('lang', language)
  parsed.searchParams.set('embedded', '1')
  return parsed.toString()
}

export default function AgentModuleWorkspace({ agentNumber, onBack }: { agentNumber: AgentNumber; onBack: () => void }) {
  const language = useSystemLanguage()
  const t = useSystemTranslate()
  const tourId = `agent${agentNumber}` as TourId
  const tour = useGuidedTour(tourId)
  const [initialLanguage] = useState<SystemLanguage>(() => getSystemLanguage())
  const iframeRef = useRef<HTMLIFrameElement | null>(null)

  const baseSource = agentNumber === 1
    ? memberAViews[1]
    : agentNumber === 2
      ? memberAViews[2]
      : memberBDashboardUrl(agentNumber)
  const source = withEmbeddedLanguage(baseSource, initialLanguage)
  const targetOrigin = new URL(source, window.location.origin).origin

  const pushLanguage = () => {
    iframeRef.current?.contentWindow?.postMessage(
      { type: 'curisk:language', language },
      targetOrigin,
    )
  }

  useEffect(() => {
    pushLanguage()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language, targetOrigin])

  const title = t(agentLabels[agentNumber])
  const Icon = AGENT_ICONS[agentNumber]

  return (
    <div className="agent-module-host">
      <header className="agent-module-hostbar" data-tour="module-hostbar">
        <button type="button" className="mon-btn" onClick={onBack}>
          <ArrowLeft size={14} /> {t('Main Dashboard')}
        </button>
        <span className="agent-host-icon" aria-hidden="true"><Icon size={16} /></span>
        <strong>{title}</strong>
        <button type="button" className="mon-btn" onClick={tour.start} data-testid="module-guide-button">
          <HelpCircle size={13} /> {t('Guide')}
        </button>
        <SystemLanguageSwitcher />
      </header>
      <iframe
        ref={iframeRef}
        className="agent-module-frame"
        title={title}
        src={source}
        data-tour="module-frame"
        onLoad={pushLanguage}
        style={{ display: 'block', width: '100%', height: 'calc(100vh - 58px)', border: 0, background: '#fff' }}
        allow="clipboard-read; clipboard-write"
      />
      <GuidedTour tour={TOURS[tourId]} controller={tour} />
    </div>
  )
}
