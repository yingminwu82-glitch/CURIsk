import { useCallback, useEffect, useMemo, useState } from 'react'
import { ArrowLeft, Bot, CheckCircle2, HelpCircle, Play, RefreshCw, RotateCcw } from 'lucide-react'
import { api } from '../../shared/services/api'
import type { ExecutionStep, HumanReview, MonitorTarget, OrchestratorOverview, OrchestratorTask, OrchestratorTaskSummary, RiskCase } from '../../shared/types'
import { memberAgentNumber, type MemberAgentNumber } from '../../agent-modules/agentNavigation'
import SystemLanguageSwitcher from '../../shared/i18n/SystemLanguageSwitcher'
import GuidedTour from '../../shared/onboarding/GuidedTour'
import { TOURS } from '../../shared/onboarding/tours'
import { useGuidedTour } from '../../shared/onboarding/useGuidedTour'
import {
  formatSystemDateTime,
  formatSystemTime,
  systemActionLabel,
  systemAgentLabel,
  systemDimensionLabel,
  systemEventTypeLabel,
  systemPriorityLabel,
  systemReviewTypeLabel,
  systemStatusLabel,
  systemTaskTypeLabel,
  useSystemLanguage,
  useSystemTranslate,
} from '../../shared/i18n/systemLanguage'

const TABS: [string, string][] = [
  ['orchestrator', 'Orchestrator'],
  ['reviews', 'Human Review Center'],
  ['cases', 'Risk Cases'],
  ['trace', 'Execution Trace'],
]

const GOAL_EXAMPLES = [
  'Monitor Acme Corp for new risk events',
  'Investigate the corporate risk of Acme Corp',
  'Check regulatory & legal exposure for Acme Corp',
  'What are the recent risk changes for Acme Corp?',
  'Verify the evidence for Acme Corp',
  'Produce a full corporate intelligence report for Acme Corp',
]

const REVIEW_TYPES: Record<string, string> = {
  entity_match: 'Entity Match Review',
  evidence_conflict: 'Evidence Conflict Review',
  important_event: 'Important Event Review',
  high_risk_alert: 'High-Risk Alert Review',
}

const CASE_STATUSES = ['open', 'in_progress', 'pending_review', 'resolved', 'closed']

function Badge({ v }: { v: string }) {
  const language = useSystemLanguage()
  return <span className={`mon-badge ${v.toLowerCase()}`}>{systemStatusLabel(language, v)}</span>
}

function AgentJump({ label, onOpenAgent }: { label: string; onOpenAgent: (number: MemberAgentNumber) => void }) {
  const language = useSystemLanguage()
  const number = memberAgentNumber(label)
  const text = systemAgentLabel(language, label)
  return number
    ? <button type="button" className="orch-agent-jump" onClick={() => onOpenAgent(number)}>{text}</button>
    : <span>{text}</span>
}

type Translate = (key: string, vars?: Record<string, string | number>) => string

function summarizeOutput(
  action: string,
  out: Record<string, unknown>,
  language: ReturnType<typeof useSystemLanguage>,
  t: Translate,
): string {
  const n = (k: string) => (typeof out[k] === 'number' ? (out[k] as number) : 0)
  if (typeof out.error === 'string') return t('error: {error}', { error: out.error })
  if (action === 'collect') {
    const src = (out.sources as { source: string; status: string }[] | undefined) ?? []
    return t('{ok}/{total} sources ok · {n} new docs · {status}', {
      ok: src.filter((s) => s.status === 'ok').length,
      total: src.length,
      n: n('documents_fetched'),
      status: systemStatusLabel(language, String(out.collection_status ?? '')),
    })
  }
  if (action === 'match') {
    return t('{n} matched ({confirmed} confirmed · {needs_review} needs review)', {
      n: n('documents_matched'),
      confirmed: n('matched'),
      needs_review: n('needs_review'),
    })
  }
  if (action === 'detect') {
    const evs = (out.events as { event_type: string }[] | undefined) ?? []
    const labels = evs.map((e) => systemEventTypeLabel(language, e.event_type)).join(', ')
    return `${t('{n} event(s)', { n: n('events_created') })}${evs.length ? ': ' + labels : ''}`
  }
  if (action === 'verify' || action === 'verify_existing') {
    return t('{n} evidence ({verified} verified · {partially_supported} partially supported · {contradicted} contradicted)', {
      n: n('evidence_created'),
      verified: n('verified'),
      partially_supported: n('partially_supported'),
      contradicted: n('contradicted'),
    })
  }
  if (action === 'assess') {
    return t('risk_score {score} · previous {previous} · {completeness}', {
      score: String(out.risk_score ?? 'N/A'),
      previous: String(out.previous_score ?? 'N/A'),
      completeness: String(out.completeness ?? ''),
    }) + (typeof out.risk_change === 'number' ? ` · Δ +${out.risk_change}` : '')
  }
  if (action === 'alert') {
    const al = (out.alerts as { priority: string; title: string }[] | undefined) ?? []
    return `${t('{n} alert(s)', { n: n('alerts_created') })}${al.length ? ': ' + al.map((a) => `${systemPriorityLabel(language, a.priority)} ${a.title}`).join(' | ') : ''}`
  }
  if (action === 'remediate') {
    return t('round {round} · {new_documents} new docs · {new_events} new events · {new_evidence} new evidence', {
      round: String(out.round ?? '?'),
      new_documents: n('new_documents'),
      new_events: n('new_events'),
      new_evidence: n('new_evidence'),
    })
  }
  return Object.keys(out).length ? JSON.stringify(out).slice(0, 180) : '—'
}

export default function OrchestratorWorkspace({ initialTab, onBack, onOpenAgent }: {
  initialTab: string
  onBack: () => void
  onOpenAgent: (number: MemberAgentNumber) => void
}) {
  const language = useSystemLanguage()
  const t = useSystemTranslate()
  const tour = useGuidedTour('orchestrator')
  const [tab, setTab] = useState(TABS.some((t) => t[0] === initialTab) ? initialTab : 'orchestrator')
  const [overview, setOverview] = useState<OrchestratorOverview | null>(null)
  const [tasks, setTasks] = useState<OrchestratorTaskSummary[]>([])
  const [targets, setTargets] = useState<MonitorTarget[]>([])
  const [reviews, setReviews] = useState<HumanReview[]>([])
  const [cases, setCases] = useState<RiskCase[]>([])
  const [trace, setTrace] = useState<ExecutionStep[]>([])
  const [selected, setSelected] = useState<OrchestratorTask | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')

  const refresh = useCallback(async () => {
    try {
      const [ov, tk, tg, rv, cs, tr] = await Promise.all([
        api.orchestratorOverview(), api.orchestratorTasks(), api.monitorTargets(),
        api.orchestratorReviews(), api.orchestratorCases(), api.orchestratorTrace(),
      ])
      setOverview(ov); setTasks(tk); setTargets(tg); setReviews(rv); setCases(cs); setTrace(tr)
      setError('')
    } catch (e) { setError(e instanceof Error ? e.message : t('Could not load orchestrator data')) }
  }, [t])

  useEffect(() => { void refresh() }, [refresh])

  const openTask = useCallback(async (taskId: string) => {
    setBusy(taskId); setError('')
    try { setSelected(await api.orchestratorTask(taskId)) }
    catch (e) { setError(e instanceof Error ? e.message : t('Could not load task')) }
    finally { setBusy('') }
  }, [t])

  const pendingByTask = useMemo(() => {
    const m: Record<string, number> = {}
    for (const r of reviews) if (r.status === 'pending' && r.task_id) m[r.task_id] = (m[r.task_id] ?? 0) + 1
    return m
  }, [reviews])

  return (
    <div className="mon-workspace orch-workspace">
      <div className="mon-top" data-tour="orch-top">
        <div><div className="eyebrow">{t('CURISK · AUTONOMOUS ORCHESTRATOR & HUMAN-IN-THE-LOOP')}</div><h1>{t('Orchestrator · Human Review · Risk Cases')}</h1></div>
        <div className="mon-actions">
          <SystemLanguageSwitcher />
          <button className="mon-btn" onClick={tour.start} data-testid="orchestrator-guide-button"><HelpCircle size={13} /> {t('Guide')}</button>
          <button className="mon-btn" onClick={onBack}><ArrowLeft size={13} /> {t('Main Dashboard')}</button>
          <button className="mon-btn" onClick={() => void refresh()}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>
      <div className="mon-tabs" data-tour="orch-tabs">
        {TABS.map(([id, label]) => (
          <button key={id} className={`mon-tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>
            {t(label)}{id === 'reviews' && overview?.pending_reviews ? ` (${overview.pending_reviews})` : ''}
          </button>
        ))}
      </div>
      {error && <div className="error-box">{error}</div>}

      {tab === 'orchestrator' && <>
        <div className="mon-cards orch-cards">
          <div className="mon-card"><small>{t('Active investigations')}</small><b>{overview?.active_investigations ?? '—'}</b></div>
          <div className="mon-card"><small>{t('Pending human reviews')}</small><b>{overview?.pending_reviews ?? '—'}</b></div>
          <div className="mon-card"><small>{t('Open risk cases')}</small><b>{overview?.open_cases ?? '—'}</b></div>
          <div className="mon-card"><small>{t('Investigation success rate')}</small><b>{overview?.success_rate != null ? `${overview.success_rate}%` : '—'}</b></div>
          <div className="mon-card"><small>{t('Tasks completed / failed')}</small><b>{overview ? `${overview.tasks_completed} / ${overview.tasks_failed}` : '—'}</b></div>
        </div>
        <NewInvestigation targets={targets} busy={busy} onStarted={async (task) => { setSelected(task); await refresh() }} onError={setError} />
        <section className="panel module-panel mon-section" data-tour="orch-list">
          <div className="panel-head"><div><h3>{t('Investigations')}</h3><p>{t('Each task was planned from a natural-language goal and executed by the real Agent 1–6 functions. Click a task to inspect plan, trace and report.')}</p></div></div>
          {tasks.length === 0 ? <p className="muted">{t('No investigations yet. Submit a goal above.')}</p> : (
            <table className="mon-table">
              <thead><tr><th>{t('Task')}</th><th>{t('Goal')}</th><th>{t('Type')}</th><th>{t('Status')}</th><th>{t('Risk score')}</th><th>{t('Events')}</th><th>{t('Alerts')}</th><th>{t('Cases')}</th><th>{t('Rounds')}</th><th>{t('Created')}</th></tr></thead>
              <tbody>{tasks.map((task) => <tr key={task.task_id} className={`orch-row ${selected?.task_id === task.task_id ? 'selected' : ''}`} onClick={() => void openTask(task.task_id)}>
                <td><code>{task.task_id}</code></td>
                <td>{task.goal}<br /><small className="muted">{task.entity_id}</small></td>
                <td>{systemTaskTypeLabel(language, task.task_type_label)}</td>
                <td><Badge v={task.status} />{pendingByTask[task.task_id] ? <small className="muted"> {t('{n} review(s) pending — decide in Human Review Center', { n: pendingByTask[task.task_id] })}</small> : null}</td>
                <td>{task.summary?.risk_score ?? '—'}</td>
                <td>{task.summary?.events ?? '—'}</td>
                <td>{task.summary?.alerts ?? '—'}</td>
                <td>{task.summary?.case_ids.length ? task.summary.case_ids.map((c) => <code key={c}>{c} </code>) : '—'}</td>
                <td>{task.rounds}</td>
                <td>{formatSystemDateTime(language, task.created_at)}</td>
              </tr>)}</tbody>
            </table>
          )}
        </section>
        {selected && <TaskDetail task={selected} pendingReviews={pendingByTask[selected.task_id] ?? 0} onOpenAgent={onOpenAgent} onResume={async () => {
          setBusy(selected.task_id)
          try { setSelected(await api.resumeOrchestratorTask(selected.task_id)); await refresh() }
          catch (e) { setError(e instanceof Error ? e.message : t('Resume failed')) }
          finally { setBusy('') }
        }} busy={busy === selected.task_id} onClose={() => setSelected(null)} />}
      </>}

      {tab === 'reviews' && <ReviewCenter
        reviews={reviews} tasks={tasks} pendingByTask={pendingByTask} busy={busy}
        onDecide={async (reviewId, status, notes) => {
          setBusy(reviewId); setError('')
          try { await api.updateReview(reviewId, { status, notes }); await refresh(); if (selected) setSelected(await api.orchestratorTask(selected.task_id)) }
          catch (e) { setError(e instanceof Error ? e.message : t('Could not update review')) }
          finally { setBusy('') }
        }}
        onResume={async (taskId) => {
          setBusy(taskId); setError('')
          try { const resumed = await api.resumeOrchestratorTask(taskId); setSelected(resumed); await refresh(); setSelected(await api.orchestratorTask(taskId)) }
          catch (e) { setError(e instanceof Error ? e.message : t('Resume failed')) }
          finally { setBusy('') }
        }}
      />}

      {tab === 'cases' && <CaseManager cases={cases} onUpdate={async (caseId, body) => {
        setBusy(caseId); setError('')
        try { await api.updateCase(caseId, body); await refresh() }
        catch (e) { setError(e instanceof Error ? e.message : t('Could not update case')) }
        finally { setBusy('') }
      }} busy={busy} />}

      {tab === 'trace' && <section className="panel module-panel mon-section">
        <div className="panel-head"><div><h3>{t('Execution Trace')}</h3><p>{t('Real recorded execution steps (agent called, reason, input task, result, data sources, duration, success, triggered next, needs human). Only steps that actually ran are recorded; skipped plan steps are stored explicitly as skipped.')}</p></div></div>
        {trace.length === 0 ? <p className="muted">{t('No execution steps recorded yet.')}</p> : (
          <table className="mon-table">
            <thead><tr><th>{t('Time')}</th><th>{t('Task')}</th><th>{t('Agent')}</th><th>{t('Action')}</th><th>{t('Reason')}</th><th>{t('Result')}</th><th>{t('Data sources')}</th><th>{t('Duration')}</th><th>{t('Status')}</th><th>{t('Flags')}</th></tr></thead>
            <tbody>{trace.map((s, i) => <tr key={`${s.step_index}-${i}`}>
              <td>{formatSystemTime(language, s.created_at)}</td>
              <td><code>{s.task_id ?? '—'}</code></td>
              <td><AgentJump label={s.agent} onOpenAgent={onOpenAgent} /></td>
              <td>{systemActionLabel(language, s.action)}</td>
              <td><small className="muted">{t(s.reason)}</small></td>
              <td>{summarizeOutput(s.action, s.output_summary, language, t)}</td>
              <td>{s.data_sources.length ? s.data_sources.join(', ') : '—'}</td>
              <td>{s.duration_ms} ms</td>
              <td><Badge v={s.status} /></td>
              <td>{s.triggered_next && <span className="mon-badge ok">{t('→ next')}</span>}{s.needs_human && <span className="mon-badge warn">{t('needs human')}</span>}</td>
            </tr>)}</tbody>
          </table>
        )}
      </section>}
      <GuidedTour tour={TOURS.orchestrator} controller={tour} />
    </div>
  )
}

// --- New investigation form ---------------------------------------------------
function NewInvestigation({ targets, busy, onStarted, onError }: { targets: MonitorTarget[]; busy: string; onStarted: (t: OrchestratorTask) => void | Promise<void>; onError: (s: string) => void }) {
  const t = useSystemTranslate()
  const [goal, setGoal] = useState('')
  const [entityId, setEntityId] = useState('')
  const [company, setCompany] = useState('')
  const [running, setRunning] = useState(false)

  const start = async () => {
    if (goal.trim().length < 3) { onError(t('Please enter an investigation goal (min 3 characters).')); return }
    if (!entityId && !company.trim()) { onError(t('Choose a monitored company or type a company name.')); return }
    setRunning(true); onError('')
    try {
      const task = await api.createOrchestratorTask({ goal: goal.trim(), ...(entityId ? { entity_id: entityId } : { company_name: company.trim() }) })
      setGoal(''); setCompany('')
      await onStarted(task)
    } catch (e) { onError(e instanceof Error ? e.message : t('Could not start investigation')) }
    finally { setRunning(false) }
  }

  return (
    <section className="panel module-panel mon-section" data-tour="orch-new">
      <div className="panel-head"><div><h3>{t('New investigation')}</h3><p>{t('Submit a goal in natural language. The Orchestrator classifies the task type, builds a plan and schedules the agents.')}</p></div></div>
      <div className="mon-form orch-goal-form">
        <input className="orch-goal-input" placeholder={t("Investigation goal, e.g. 'Investigate the corporate risk of Acme Corp'")} value={goal} onChange={(e) => setGoal(e.target.value)} />
        <select value={entityId} onChange={(e) => setEntityId(e.target.value)}>
          <option value="">{t('— new / by name —')}</option>
          {targets.map((target) => <option key={target.entity_id} value={target.entity_id}>{target.company_name}</option>)}
        </select>
        <input placeholder={t('Company name (if not monitored yet)')} value={company} disabled={!!entityId} onChange={(e) => setCompany(e.target.value)} />
        <button className="mon-btn primary" disabled={running || !!busy} onClick={() => void start()}>
          {running ? <Bot size={13} /> : <Play size={13} />} {running ? t('Planning & running agents…') : t('Start investigation')}
        </button>
      </div>
      <div className="mon-actions orch-examples">
        {GOAL_EXAMPLES.map((g) => <button key={g} className="mon-btn" onClick={() => setGoal(g)}>{t(g)}</button>)}
      </div>
    </section>
  )
}

// --- Task detail ---------------------------------------------------------------
function TaskDetail({ task, pendingReviews, onResume, busy, onClose, onOpenAgent }: {
  task: OrchestratorTask
  pendingReviews: number
  onResume: () => void | Promise<void>
  busy: boolean
  onClose: () => void
  onOpenAgent: (number: MemberAgentNumber) => void
}) {
  const language = useSystemLanguage()
  const t = useSystemTranslate()
  const steps = task.steps ?? []
  const res = task.result
  const report = res?.report
  const reviews = task.reviews ?? []
  const canResume = task.status === 'waiting_review' && pendingReviews === 0

  return (
    <section className="panel module-panel mon-section orch-detail">
      <div className="panel-head">
        <div>
          <h3>{t('Task {id} · {type}', { id: task.task_id, type: systemTaskTypeLabel(language, task.task_type_label) })}</h3>
          <p>{task.goal} · {t('entity')} <code>{task.entity_id}</code> · <Badge v={task.status} /> · {t('rounds')} {task.rounds} · {t('budget used')} {res?.budget_used ?? '—'}/{task.budget}</p>
        </div>
        <div className="mon-actions">
          {canResume && <button className="mon-btn primary" disabled={busy} onClick={() => void onResume()}><RotateCcw size={13} /> {busy ? t('Resuming…') : t('Resume investigation')}</button>}
          {task.status === 'waiting_review' && pendingReviews > 0 && <span className="mon-badge warn">{t('{n} review(s) pending — decide in Human Review Center', { n: pendingReviews })}</span>}
          <button className="mon-btn" onClick={onClose}>{t('Close')}</button>
        </div>
      </div>

      <div className="orch-grid">
        <div>
          <h4 className="orch-h4">{t('Plan (created by the orchestrator from the goal)')}</h4>
          <ol className="orch-plan">
            {task.plan.map((p) => {
              const done = steps.some((s) => s.action === p.action && s.status === 'success')
              const skipped = steps.some((s) => s.action === p.action && s.status === 'skipped')
              return (
                <li key={p.step} className={`orch-plan-item ${done ? 'done' : skipped ? 'skipped' : ''}`}>
                  <span className="orch-plan-num">{p.step}</span>
                  <div><AgentJump label={p.agent} onOpenAgent={onOpenAgent} /> <code>{systemActionLabel(language, p.action)}</code><br /><small className="muted">{t(p.reason)}</small></div>
                  <span className="orch-plan-state">{done ? <CheckCircle2 size={13} /> : skipped ? t('skipped') : t('pending')}</span>
                </li>
              )
            })}
          </ol>
          <h4 className="orch-h4">{t('Agent call relation')}</h4>
          <div className="orch-chain">
            {task.plan.map((p, i) => <span key={p.step} className="orch-chain-node" title={t(p.reason)}>
              <AgentJump label={p.agent.split(' · ')[0]} onOpenAgent={onOpenAgent} /><small>{systemActionLabel(language, p.action)}</small>{i < task.plan.length - 1 && <i>→</i>}
            </span>)}
          </div>
        </div>
        <div>
          <h4 className="orch-h4">{t('Execution trace (real recorded steps)')}</h4>
          {steps.length === 0 ? <p className="muted">{t('No steps recorded.')}</p> : (
            <table className="mon-table">
              <thead><tr><th>#</th><th>{t('Agent')}</th><th>{t('Action')}</th><th>{t('Result')}</th><th>{t('Data sources')}</th><th>ms</th><th>{t('Status')}</th><th>{t('Flags')}</th></tr></thead>
              <tbody>{steps.map((s, i) => <tr key={`${s.step_index}-${i}`}>
                <td>{s.step_index + 1}</td>
                <td><AgentJump label={s.agent} onOpenAgent={onOpenAgent} /><br /><small className="muted">{t(s.reason)}</small></td>
                <td>{systemActionLabel(language, s.action)}</td>
                <td>{summarizeOutput(s.action, s.output_summary, language, t)}</td>
                <td>{s.data_sources.length ? s.data_sources.join(', ') : '—'}</td>
                <td>{s.duration_ms}</td>
                <td><Badge v={s.status} /></td>
                <td>{s.triggered_next && <span className="mon-badge ok">{t('→ next')}</span>}{s.needs_human && <span className="mon-badge warn">{t('needs human')}</span>}</td>
              </tr>)}</tbody>
            </table>
          )}
          <p className="muted orch-note">{t('Trace = recorded execution data (who was called, why, with what result, how long). It is not an AI-written narrative; reasons are deterministic planner text.')}</p>
        </div>
      </div>

      {reviews.length > 0 && <>
        <h4 className="orch-h4">{t('Human reviews for this task')}</h4>
        <table className="mon-table">
          <thead><tr><th>{t('Type')}</th><th>{t('Title')}</th><th>{t('Status')}</th><th>{t('Notes')}</th><th>{t('Resolved at')}</th></tr></thead>
          <tbody>{reviews.map((r) => <tr key={r.review_id}>
            <td>{systemReviewTypeLabel(language, r.review_type)}</td>
            <td>{r.title}</td>
            <td><Badge v={r.status} /></td>
            <td>{r.notes ?? '—'}</td>
            <td>{r.resolved_at ? formatSystemDateTime(language, r.resolved_at) : '—'}</td>
          </tr>)}</tbody>
        </table>
      </>}

      {res && report && <>
        <h4 className="orch-h4">{t('Final intelligence report')}</h4>
        <div className="orch-report">
          <p>{report.executive_summary}</p>
          <div className="orch-report-grid">
            <div>
              <h5>{t('Key findings')}</h5>
              <ul>{report.key_findings.map((f, i) => <li key={i}>{f}</li>)}</ul>
              <h5>{t('Evidence basis')}</h5>
              {report.evidence_basis.length === 0 ? <p className="muted">{t('No new evidence in this run.')}</p> : <ul>{report.evidence_basis.map((e, i) => <li key={i}>{e}</li>)}</ul>}
              <h5>{t('Recommended actions')}</h5>
              {report.recommended_actions.length === 0 ? <p className="muted">{t('None.')}</p> : <ul>{report.recommended_actions.map((a, i) => <li key={i}>{a}</li>)}</ul>}
            </div>
            <div>
              <h5>{t('Risk assessment')}</h5>
              <p className="orch-score"><b>{report.risk_assessment.risk_score ?? 'N/A'}</b> <span className="muted">({t(report.risk_assessment.risk_level)} · {t(report.risk_assessment.completeness)})</span></p>
              {report.risk_assessment.dimension_scores.filter((d) => d.score !== null).length > 0 && (
                <table className="mon-table"><thead><tr><th>{t('Dimension')}</th><th>{t('Score')}</th><th>{t('Contribution')}</th></tr></thead>
                  <tbody>{report.risk_assessment.dimension_scores.filter((d) => d.score !== null).map((d) => <tr key={d.dimension_id}>
                    <td>{systemDimensionLabel(language, d.dimension_id ?? d.dimension_name)}</td><td>{d.score}</td><td>{d.weighted_contribution ?? '—'}</td>
                  </tr>)}</tbody></table>
              )}
              <h5>{t('Alerts')}</h5>
              {report.alerts.length === 0 ? <p className="muted">{t('No alerts.')}</p> : <ul>{report.alerts.map((a) => <li key={a.alert_id}><span className={`mon-badge ${a.priority.toLowerCase()}`}>{systemPriorityLabel(language, a.priority)}</span> {a.title}</li>)}</ul>}
              <h5>{t('Risk cases')}</h5>
              {report.case_ids.length === 0 ? <p className="muted">{task.status === 'waiting_review' ? t('No case created yet — case creation is deferred until the high-risk alert review is confirmed.') : t('No case created.')}</p> : <p>{report.case_ids.map((c) => <code key={c}>{c} </code>)}</p>}
              <h5>{t('Sources consulted')}</h5>
              <ul>{report.sources_consulted.map((s, i) => <li key={i}>{s.source}: {systemStatusLabel(language, s.status)}{s.error ? ` — ${s.error}` : ''}</li>)}</ul>
            </div>
          </div>
          <h5>{t('Limitations')}</h5>
          <ul className="orch-limits">{report.limitations.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </div>
      </>}
      {!res && task.status === 'waiting_review' && <p className="muted orch-note">{t('No final report yet: the investigation is paused for human review.')}</p>}
    </section>
  )
}

// --- Human Review Center -------------------------------------------------------
function ReviewCenter({ reviews, tasks, pendingByTask, busy, onDecide, onResume }: {
  reviews: HumanReview[]; tasks: OrchestratorTaskSummary[]; pendingByTask: Record<string, number>; busy: string
  onDecide: (reviewId: string, status: string, notes: string) => void | Promise<void>
  onResume: (taskId: string) => void | Promise<void>
}) {
  const language = useSystemLanguage()
  const t = useSystemTranslate()
  const [statusFilter, setStatusFilter] = useState('pending')
  const [typeFilter, setTypeFilter] = useState('')
  const [notes, setNotes] = useState<Record<string, string>>({})
  const taskStatus = useMemo(() => Object.fromEntries(tasks.map((task) => [task.task_id, task.status])), [tasks])
  const filtered = reviews.filter((r) => (statusFilter === 'all' || r.status === statusFilter) && (!typeFilter || r.review_type === typeFilter))

  return <>
    <div className="mon-cards orch-cards">
      {Object.entries(REVIEW_TYPES).map(([k, label]) => (
        <div className="mon-card" key={k}><small>{t(label)}</small><b>{reviews.filter((r) => r.review_type === k && r.status === 'pending').length} {t('Pending')}</b></div>
      ))}
    </div>
    <section className="panel module-panel mon-section">
      <div className="panel-head">
        <div><h3>{t('Human Review Center')}</h3><p>{t('Decisions are recorded and affect the later flow: confirming an entity match lets the task extract events from that document; confirming a high-risk alert releases the risk case; “request more evidence” makes the resumed task collect again; rejecting a high-risk alert closes the alert.')}</p></div>
        <div className="mon-actions">
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="pending">{t('Pending')}</option><option value="confirmed">{t('Confirmed')}</option><option value="rejected">{t('Rejected')}</option>
            <option value="more_evidence_requested">{t('More evidence requested')}</option><option value="irrelevant">{t('Irrelevant')}</option><option value="all">{t('All')}</option>
          </select>
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="">{t('All review types')}</option>
            {Object.entries(REVIEW_TYPES).map(([k, label]) => <option key={k} value={k}>{t(label)}</option>)}
          </select>
        </div>
      </div>
      {filtered.length === 0 ? <p className="muted">{t('No reviews match the filter.')}</p> : filtered.map((rv) => {
        const taskId = rv.task_id
        const ready = !!taskId && taskStatus[taskId] === 'waiting_review' && (pendingByTask[taskId] ?? 0) === 0
        return (
          <div className="mon-alert orch-review" key={rv.review_id}>
            <div className="mon-alert-head">
              <span className="mon-badge warn">{systemReviewTypeLabel(language, rv.review_type)}</span>
              <b>{rv.title}</b>
              <Badge v={rv.status} />
              <small className="muted">{rv.task_id ?? '—'} · {rv.entity_id ?? '—'} · {formatSystemDateTime(language, rv.created_at)}</small>
            </div>
            <p>{rv.detail}</p>
            {rv.ref_id && <p className="muted">{t('Reference:')} <code>{rv.ref_id}</code></p>}
            {rv.notes && <p className="muted">{t('Reviewer notes:')} {rv.notes}</p>}
            <div className="mon-form">
              <input className="orch-note-input" placeholder={t('Investigation / reviewer notes')} value={notes[rv.review_id] ?? ''} onChange={(e) => setNotes({ ...notes, [rv.review_id]: e.target.value })} />
            </div>
            <div className="mon-actions">
              <button className="mon-btn primary" disabled={busy === rv.review_id || rv.status === 'confirmed'} onClick={() => void onDecide(rv.review_id, 'confirmed', notes[rv.review_id] ?? rv.notes ?? '')}>{t('Confirm')}</button>
              <button className="mon-btn" disabled={busy === rv.review_id || rv.status === 'rejected'} onClick={() => void onDecide(rv.review_id, 'rejected', notes[rv.review_id] ?? rv.notes ?? '')}>{t('Reject')}</button>
              <button className="mon-btn" disabled={busy === rv.review_id || rv.status === 'more_evidence_requested'} onClick={() => void onDecide(rv.review_id, 'more_evidence_requested', notes[rv.review_id] ?? rv.notes ?? '')}>{t('Request More Evidence')}</button>
              <button className="mon-btn" disabled={busy === rv.review_id || rv.status === 'irrelevant'} onClick={() => void onDecide(rv.review_id, 'irrelevant', notes[rv.review_id] ?? rv.notes ?? '')}>{t('Mark as Irrelevant')}</button>
              {ready && <button className="mon-btn primary" disabled={busy === taskId} onClick={() => void onResume(taskId!)}><RotateCcw size={13} /> {t('Resume task {id}', { id: taskId })}</button>}
            </div>
          </div>
        )
      })}
    </section>
  </>
}

// --- Risk Cases -----------------------------------------------------------------
function CaseManager({ cases, onUpdate, busy }: { cases: RiskCase[]; onUpdate: (caseId: string, body: { status?: string; owner?: string; note?: string; resolution?: string }) => void | Promise<void>; busy: string }) {
  const language = useSystemLanguage()
  const t = useSystemTranslate()
  const [statusFilter, setStatusFilter] = useState('')
  const filtered = statusFilter ? cases.filter((c) => c.status === statusFilter) : cases
  return <section className="panel module-panel mon-section">
    <div className="panel-head">
      <div><h3>{t('Risk Cases')}</h3><p>{t('Created from confirmed alerts with links to alerts, events, evidence and the assessment. Statuses: open · in progress · pending review · resolved · closed.')}</p></div>
      <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
        <option value="">{t('All statuses')}</option>{CASE_STATUSES.map((s) => <option key={s} value={s}>{systemStatusLabel(language, s)}</option>)}
      </select>
    </div>
    {filtered.length === 0 ? <p className="muted">{t('No risk cases yet. Cases are created from alerts after investigation (high-risk alerts only after human confirmation).')}</p> : filtered.map((c) => <CaseCard key={c.case_id} c={c} onUpdate={onUpdate} busy={busy === c.case_id} />)}
  </section>
}

function CaseCard({ c, onUpdate, busy }: { c: RiskCase; onUpdate: (caseId: string, body: { status?: string; owner?: string; note?: string; resolution?: string }) => void | Promise<void>; busy: boolean }) {
  const language = useSystemLanguage()
  const t = useSystemTranslate()
  const [owner, setOwner] = useState(c.owner ?? '')
  const [note, setNote] = useState('')
  const [resolution, setResolution] = useState(c.resolution ?? '')
  const [status, setStatus] = useState(c.status)
  return (
    <div className="mon-alert orch-case">
      <div className="mon-alert-head">
        <span className={`mon-badge ${c.priority.toLowerCase()}`}>{systemPriorityLabel(language, c.priority)}</span>
        <b>{c.title}</b>
        <Badge v={c.status} />
        <code>{c.case_id}</code>
        <small className="muted">{c.entity_id} · {formatSystemDateTime(language, c.created_at)}</small>
      </div>
      <p className="muted">
        {t('Risk category:')} <b>{c.risk_category ? systemDimensionLabel(language, c.risk_category) : '—'}</b> · {t('Owner:')} <b>{c.owner ?? t('unassigned')}</b> · {t('Assessment:')} {c.assessment_id ?? '—'}
      </p>
      <p className="muted">{t('Alerts:')} {c.alert_ids.join(', ') || '—'}<br />{t('Triggering events:')} {c.triggering_event_ids.join(', ') || '—'}<br />{t('Supporting evidence:')} {c.evidence_ids.join(', ') || '—'}</p>
      {c.notes.length > 0 && <ul className="orch-notes">{c.notes.map((n, i) => <li key={i}>{n.text} <small className="muted">· {formatSystemDateTime(language, n.at)}</small></li>)}</ul>}
      {c.resolution && <p className="muted">{t('Resolution:')} {c.resolution}</p>}
      <div className="mon-form">
        <select value={status} onChange={(e) => setStatus(e.target.value)}>{CASE_STATUSES.map((s) => <option key={s} value={s}>{systemStatusLabel(language, s)}</option>)}</select>
        <button className="mon-btn" disabled={busy || status === c.status} onClick={() => void onUpdate(c.case_id, { status })}>{t('Update status')}</button>
        <input placeholder={t('Owner')} value={owner} onChange={(e) => setOwner(e.target.value)} />
        <button className="mon-btn" disabled={busy || owner.trim() === (c.owner ?? '')} onClick={() => void onUpdate(c.case_id, { owner: owner.trim() })}>{t('Assign owner')}</button>
      </div>
      <div className="mon-form">
        <input className="orch-note-input" placeholder={t('Add investigation note')} value={note} onChange={(e) => setNote(e.target.value)} />
        <button className="mon-btn" disabled={busy || !note.trim()} onClick={async () => { await onUpdate(c.case_id, { note: note.trim() }); setNote('') }}>{t('Add note')}</button>
      </div>
      <div className="mon-form">
        <input className="orch-note-input" placeholder={t('Resolution')} value={resolution} onChange={(e) => setResolution(e.target.value)} />
        <button className="mon-btn" disabled={busy || resolution.trim() === (c.resolution ?? '')} onClick={() => void onUpdate(c.case_id, { resolution: resolution.trim() })}>{t('Save resolution')}</button>
      </div>
    </div>
  )
}
