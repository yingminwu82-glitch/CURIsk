import { useCallback, useEffect, useState } from 'react'
import { Activity, Bell, CheckCircle2, ClipboardList, Clock3, FolderKanban, Gauge, Network, Radio, RefreshCw, ShieldCheck, UserCheck } from 'lucide-react'
import { AGENTS } from '../data/agents'
import { api } from '../shared/services/api'
import type { MonitorStatus, OrchestratorOverview } from '../shared/types'
import { memberAgentNumber } from '../agent-modules/agentNavigation'
import SystemLanguageSwitcher from '../shared/i18n/SystemLanguageSwitcher'
import { systemTranslate, useSystemLanguage } from '../shared/i18n/systemLanguage'

const ICONS: Record<number, typeof Radio> = {
  1: Radio, 2: Network, 3: Activity, 4: ShieldCheck, 5: Gauge, 6: Bell,
}

const AGENT_SHORT_EN: Record<number, string> = {
  1: 'Collect news, announcements and regulatory updates, then monitor changes.',
  2: 'Identify companies, resolve entities and map corporate relationships.',
  3: 'Extract, classify, deduplicate and track risk events.',
  4: 'Cross-check sources, assess reliability and identify contradictions.',
  5: 'Score six risk dimensions, levels, trends and evidence confidence.',
  6: 'Analyze banking impact, exposure scenarios, alerts and follow-up actions.',
}

export default function MainDashboard({ onOpenView }: { onOpenView: (view: string) => void }) {
  const language = useSystemLanguage()
  const t = (key: string) => systemTranslate(language, key)
  const [status, setStatus] = useState<MonitorStatus | null>(null)
  const [statusError, setStatusError] = useState(false)
  const [orch, setOrch] = useState<OrchestratorOverview | null>(null)
  const [orchError, setOrchError] = useState(false)

  const load = useCallback(() => {
    void api.monitorStatus().then((s) => { setStatus(s); setStatusError(false) }).catch(() => setStatusError(true))
    void api.orchestratorOverview().then((o) => { setOrch(o); setOrchError(false) }).catch(() => setOrchError(true))
  }, [])
  useEffect(() => { load() }, [load])

  const runtime = (n: number): string => {
    if (!status) return statusError ? t('runtime status unavailable') : t('loading runtime status…')
    if (n === 1) return `${t('sources ok')} ${status.feeds.filter((f) => f.last_status === 'ok').length}/${status.feeds.length} · ${t('docs')} ${status.documents}`
    if (n === 2) return `${t('matched')} ${status.documents_matched}/${status.documents}`
    if (n === 3) return `${t('events')} ${status.events}`
    if (n === 4) return `${t('evidence')} ${status.evidence}`
    if (n === 5) return t('assessment workspace')
    return `${t('unread alerts')} ${status.alerts_unread}`
  }

  return (
    <div className="main-dashboard">
      <div className="main-dashboard-language"><SystemLanguageSwitcher /></div>
      <header className="main-hero">
        <div className="eyebrow">{t('CURISK · MULTI-AGENT CORPORATE RISK INTELLIGENCE')}</div>
        <h1>{t('Corporate Risk Intelligence Platform')}</h1>
        <p>{t('Six independent agents that monitor, resolve, detect, verify, score and alert on enterprise risk.')}</p>
        <div className="pipeline-flow">
          {AGENTS.map((a, i) => (
            <span key={a.number} className="pipeline-step"><b>A{a.number}</b>{i < AGENTS.length - 1 && <i>→</i>}</span>
          ))}
        </div>
        {status?.last_run && (
          <p className="agent-runtime-line">
            {t('Last monitoring run')}: {status.last_run.entity_id} · {status.last_run.status} · {status.last_run.finished_at ? new Date(status.last_run.finished_at).toLocaleString() : '—'}
          </p>
        )}
      </header>

      <section className="agent-grid">
        {AGENTS.map((agent) => {
          const Icon = ICONS[agent.number]
          const completed = agent.status === 'COMPLETED'
          return (
            <button
              key={agent.number}
              className={`agent-bubble ${completed ? 'completed' : ''}`}
              onClick={() => onOpenView(agent.number <= 4 ? `agent${agent.number}` : agent.view)}
            >
              <div className="agent-top">
                <span className="agent-num">A{agent.number}</span>
                <span className={`agent-status ${completed ? 'ok' : 'pending'}`}>
                  {completed ? <CheckCircle2 size={13} /> : <Clock3 size={13} />}
                  {t(completed ? 'COMPLETED' : 'PENDING')}
                </span>
              </div>
              <span className="agent-icon"><Icon size={20} /></span>
              <h3>{t(agent.name)}</h3>
              <p>{language === 'en' ? AGENT_SHORT_EN[agent.number] : t(agent.short)}</p>
              <span className="agent-runtime">{runtime(agent.number)}</span>
              <span className="agent-cta">{t('Open module →')}</span>
            </button>
          )
        })}
      </section>

      <section className="orch-main">
        <div className="orch-main-head">
          <div>
            <div className="eyebrow">{t('AUTONOMOUS ORCHESTRATOR · HUMAN-IN-THE-LOOP')}</div>
            <h2>{t('Investigation Control')}</h2>
            <p className="muted">{t('Goal-driven planning, dynamic Agent 1–6 scheduling, human review pauses, risk cases and real execution trace.')}</p>
          </div>
          <div className="mon-actions">
            <button className="mon-btn" onClick={load}><RefreshCw size={13} /> {t('Refresh')}</button>
            <button className="mon-btn primary" onClick={() => onOpenView('orchestrator')}><ClipboardList size={13} /> {t('Open Orchestrator →')}</button>
          </div>
        </div>
        {orchError && <p className="muted">{t('Orchestrator status unavailable.')}</p>}
        <div className="orch-kpis">
          <button className="orch-kpi" onClick={() => onOpenView('orchestrator')}>
            <ClipboardList size={16} /><small>{t('Active Investigations')}</small>
            <b>{orch ? orch.active_investigations : '—'}</b>
            <span>{orch ? `${orch.tasks_total} ${t('total')} · ${orch.tasks_waiting_review} ${t('waiting review')}` : t('loading…')}</span>
          </button>
          <button className="orch-kpi" onClick={() => onOpenView('reviews')}>
            <UserCheck size={16} /><small>{t('Pending Human Reviews')}</small>
            <b>{orch ? orch.pending_reviews : '—'}</b>
            <span>{orch ? `${orch.reviews_total} ${t('review(s) recorded')}` : t('loading…')}</span>
          </button>
          <button className="orch-kpi" onClick={() => onOpenView('cases')}>
            <FolderKanban size={16} /><small>{t('Open Risk Cases')}</small>
            <b>{orch ? orch.open_cases : '—'}</b>
            <span>{orch ? `${orch.cases_total} ${t('case(s) total')}` : t('loading…')}</span>
          </button>
          <div className="orch-kpi">
            <Gauge size={16} /><small>{t('Investigation Success Rate')}</small>
            <b>{orch && orch.success_rate != null ? `${orch.success_rate}%` : '—'}</b>
            <span>{orch ? `${orch.tasks_completed} ${t('completed')} · ${orch.tasks_failed} ${t('failed')}` : t('loading…')}</span>
          </div>
        </div>

        <div className="orch-main-grid">
          <div className="orch-main-panel">
            <h3>{t('Agent Execution Status')}</h3>
            {!orch || orch.agent_status.length === 0
              ? <p className="muted">{t('No agent has been called by the orchestrator yet. Start an investigation to populate the execution trace.')}</p>
              : <ul className="orch-agent-list">{orch.agent_status.map((a) => (
                <li key={a.agent}>
                  <span className={`dot ${a.last_status === 'success' ? 'ok' : a.last_status === 'failed' ? 'err' : 'warn'}`} />
                  {memberAgentNumber(a.agent)
                    ? <button type="button" className="orch-agent-name orch-agent-jump" onClick={() => onOpenView(`agent${memberAgentNumber(a.agent)}`)}>{a.agent}</button>
                    : <span className="orch-agent-name">{a.agent}</span>}
                  <span className="mon-badge muted">{a.last_action}</span>
                  <span className={`mon-badge ${a.last_status === 'success' ? 'ok' : a.last_status === 'failed' ? 'err' : 'muted'}`}>{a.last_status}</span>
                  <small className="muted">{a.last_run_at ? new Date(a.last_run_at).toLocaleString() : '—'} · {Math.round(a.duration_ms)} ms</small>
                </li>
              ))}</ul>}
          </div>
          <div className="orch-main-panel">
            <h3>{t('Recent Alerts')}</h3>
            {!orch || orch.recent_alerts.length === 0
              ? <p className="muted">{t('No alerts yet.')}</p>
              : <ul className="orch-alert-list">{orch.recent_alerts.map((a) => (
                <li key={a.alert_id}>
                  <span className={`mon-badge ${a.priority.toLowerCase()}`}>{a.priority}</span>
                  <span>{a.title}</span>
                  <small className="muted">{a.entity_id} · <span className={`mon-badge ${a.status}`}>{a.status}</span></small>
                </li>
              ))}</ul>}
          </div>
          <div className="orch-main-panel">
            <h3>{t('Recent Investigations')}</h3>
            {!orch || orch.recent_tasks.length === 0
              ? <p className="muted">{t('No investigations yet.')}</p>
              : <ul className="orch-task-list">{orch.recent_tasks.map((t) => (
                <li key={t.task_id}>
                  <button className="orch-link" onClick={() => onOpenView('orchestrator')}><b>{t.goal}</b></button>
                  <small className="muted">{t.task_type_label} · <span className={`mon-badge ${t.status}`}>{t.status.replace(/_/g, ' ')}</span> · risk {t.summary?.risk_score ?? 'N/A'}</small>
                </li>
              ))}</ul>}
          </div>
        </div>
      </section>
      <AgentMetaFooter />
    </div>
  )
}

function AgentMetaFooter() {
  return (
    <p className="muted" style={{ marginTop: 14 }}>
      Runtime figures come from <code>/api/monitor/status</code> (live monitoring state) and <code>/api/orchestrator/overview</code> (tasks, reviews, cases, execution trace). Signals are real collected documents; nothing is fabricated.
    </p>
  )
}
