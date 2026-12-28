import { useEffect, useState } from 'react'
import { ArrowUpRight, CheckCircle2, History, ShieldAlert, X } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6Action, A6Alert } from './types/agent6'
import SimilarAlertIntelligence from './SimilarAlertIntelligence'
import { useA6 } from './i18n'
import {
  DataNatureChip, DIMENSION_LABELS, ErrorBox, Field, fmtDateTime, fmtHours, fmtMoney, fmtNum, LevelChip, Notice, PriorityChip, RESOLUTION_OUTCOMES, Section, StatusChip, useLoader,
} from './shared'

const ACTIONS_BY_STATUS: Record<string, string[]> = {
  NEW: ['ACKNOWLEDGE', 'START_INVESTIGATION'],
  ACKNOWLEDGED: ['START_INVESTIGATION', 'RESOLVE'],
  INVESTIGATION_IN_PROGRESS: ['REQUIRE_ACTION', 'RESOLVE'],
  ACTION_REQUIRED: ['START_INVESTIGATION', 'RESOLVE'],
  RESOLVED: ['CLOSE', 'REOPEN'],
  CLOSED: ['REOPEN'],
}
const ACTION_LABELS: Record<string, string> = {
  ACKNOWLEDGE: 'Acknowledge alert',
  START_INVESTIGATION: 'Start investigation',
  REQUIRE_ACTION: 'Mark action required',
  RESOLVE: 'Resolve alert',
  CLOSE: 'Close alert',
  REOPEN: 'Reopen alert',
}

export default function AlertDetailDrawer({ alertId, onClose, onChanged, onOpenCase, onSelectAlert, showSimilarAlerts = false, previousAlertId = null, onBackToAlert }: {
  alertId: string
  onClose: () => void
  onChanged: () => void
  onOpenCase?: (caseId: string) => void
  onSelectAlert?: (alertId: string) => void
  /** Module 04 opt-in: render A6-02 Similar Alert Intelligence inside the drawer. Default false keeps other modules unchanged. */
  showSimilarAlerts?: boolean
  previousAlertId?: string | null
  onBackToAlert?: () => void
}) {
  const { t, e, language, basis } = useA6()
  const [tick, setTick] = useState(0)
  const { data: alert, loading, error } = useLoader<A6Alert>(() => agent6Api.alert(alertId), [alertId, tick])
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [actor, setActor] = useState('')
  const [note, setNote] = useState('')
  const [actionSel, setActionSel] = useState('')
  const [resolutionSummary, setResolutionSummary] = useState('')
  const [resolutionOutcome, setResolutionOutcome] = useState('')
  const [escalateReason, setEscalateReason] = useState('')
  const [caseAssigned, setCaseAssigned] = useState('')
  const [caseDue, setCaseDue] = useState('')
  const [caseSla, setCaseSla] = useState('')
  const [caseNote, setCaseNote] = useState('')
  const [createdCaseId, setCreatedCaseId] = useState<string | null>(null)

  useEffect(() => {
    setErr(''); setMsg(''); setActionSel(''); setNote(''); setResolutionSummary(''); setResolutionOutcome(''); setEscalateReason(''); setCreatedCaseId(null)
  }, [alertId])

  useEffect(() => {
    const onKey = (ev: KeyboardEvent) => { if (ev.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  const available = alert ? (ACTIONS_BY_STATUS[alert.status] ?? []) : []
  const action = available.includes(actionSel) ? actionSel : (available[0] ?? '')

  const refresh = () => { setTick((x) => x + 1); onChanged() }

  const applyTransition = async () => {
    if (!alert || !action) return
    setErr(''); setMsg(''); setBusy(true)
    try {
      if (action === 'RESOLVE' && !resolutionSummary.trim()) throw new Error(t('A resolution summary is required to resolve an alert.'))
      if (action === 'REOPEN' && !note.trim()) throw new Error(t('A reason (note) is required to reopen an alert.'))
      const body: { action: string; note?: string | null; actor?: string | null; resolution_summary?: string | null; resolution_outcome?: string | null } = {
        action, note: note.trim() || null, actor: actor.trim() || null,
      }
      if (action === 'RESOLVE') { body.resolution_summary = resolutionSummary.trim(); body.resolution_outcome = resolutionOutcome || null }
      const updated = await agent6Api.transitionAlert(alert.alert_id, body)
      setMsg(t('Lifecycle action applied: {action}. Alert status is now {status}.', { action: t(ACTION_LABELS[action] ?? action), status: e(updated.status) }))
      setNote(''); setResolutionSummary(''); setResolutionOutcome(''); setActionSel('')
      refresh()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const escalate = async () => {
    if (!alert) return
    setErr(''); setMsg(''); setBusy(true)
    try {
      if (!escalateReason.trim()) throw new Error(t('An escalation reason is required.'))
      const updated = await agent6Api.escalateAlert(alert.alert_id, { reason: escalateReason.trim(), actor: actor.trim() || null })
      setMsg(t('Alert escalated (level {level}).', { level: updated.escalation_level }))
      setEscalateReason('')
      refresh()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const createCase = async () => {
    if (!alert) return
    setErr(''); setMsg(''); setBusy(true)
    try {
      const body: Record<string, unknown> = {}
      if (caseAssigned.trim()) body.assigned_to = caseAssigned.trim()
      if (actor.trim()) { body.assigned_by = actor.trim(); body.actor = actor.trim() }
      if (caseSla.trim() !== '') body.sla_days = Number(caseSla)
      if (caseDue) body.due_date = caseDue
      if (caseNote.trim()) body.initial_note = caseNote.trim()
      const c = await agent6Api.createCase(alert.alert_id, body)
      setCreatedCaseId(c.case_id)
      setMsg(t('Investigation case {caseId} created (status {status}, assigned to {assignee}, due {due}).', { caseId: c.case_id, status: e(c.status), assignee: c.assigned_to ?? t('unassigned'), due: c.due_date ?? '—' }))
      setCaseAssigned(''); setCaseDue(''); setCaseSla(''); setCaseNote('')
      refresh()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const related = alert?.related_alerts ?? []
  const cases = alert?.cases ?? []
  const history = alert?.history ?? []
  const actions = (alert?.recommended_actions ?? []) as (A6Action | string)[]
  const bd = alert?.priority_breakdown

  return (
    <div className="a6-drawer-overlay" data-testid="a6-alert-drawer-overlay" onMouseDown={(ev) => { if (ev.target === ev.currentTarget) onClose() }}>
      <aside className="a6-drawer" data-testid="a6-alert-drawer" data-alert-id={alertId} role="dialog" aria-label={t('Alert detail')}>
        <header className="a6-drawer-head">
          <div>
            <small className="muted">{t('ALERT DETAIL · {id}', { id: alertId })}</small>
            <h3>{alert ? t(alert.title) : t('Loading alert…')}</h3>
            {alert && (
              <div className="a6-chip-row">
                <StatusChip status={alert.status} testId="a6-alert-status" />
                <PriorityChip priority={alert.priority} label={alert.priority_label} testId="a6-alert-priority" />
                <LevelChip level={alert.severity} testId="a6-alert-severity" />
                <span className="rc-chip muted">{t('Urgency: {value}', { value: e(alert.urgency) })}</span>
                <DataNatureChip nature={alert.data_nature} />
              </div>
            )}
          </div>
          <button className="rc-btn" onClick={onClose} data-testid="a6-alert-drawer-close" aria-label={t('Close alert detail')}><X size={14} /> {t('Close')}</button>
        </header>

        <div className="a6-drawer-body">
          {error && <ErrorBox message={error} />}
          {err && <ErrorBox message={err} />}
          {msg && <Notice tone="info" testId="a6-alert-msg">{msg}</Notice>}
          {loading && !alert && <div className="empty-note">{t('Loading alert detail…')}</div>}

          {alert && (
            <>
              <p className="a6-summary-text" data-testid="a6-alert-summary">{t(alert.summary)}</p>
              {(alert.escalation_level > 0 || alert.escalation_required) && (
                <Notice tone="warn" testId="a6-alert-escalation-note">
                  {alert.escalation_level > 0 && <div><b>{t('Escalated (level {level})', { level: alert.escalation_level })}</b>{alert.escalation_reason ? `: ${alert.escalation_reason}` : ''}{alert.escalated_at ? ` · ${fmtDateTime(alert.escalated_at, language)}` : ''}</div>}
                  {(alert.escalation_reasons ?? []).map((r, i) => <div key={i}><b>{t('Escalation rule {rule}:', { rule: e(r.rule) })}</b> {t(r.detail)}</div>)}
                </Notice>
              )}

              <div className="a6-kpi-grid a6-kpi-grid-4">
                <div className="rc-kpi"><small>{t('Exposure at risk')}</small><b>{fmtMoney(alert.exposure_at_risk, alert.exposure_currency, { notRecorded: t('Not recorded') })}</b><span className="a6-kpi-hint">{basis(alert.exposure_basis)}</span></div>
                <div className="rc-kpi"><small>{t('Agent 5 risk score (authoritative, read-only)')}</small><b>{alert.agent5_risk_score ?? '—'}</b><span className="a6-kpi-hint">{t('Snapshot {id}', { id: alert.agent5_snapshot_id ?? alert.assessment_snapshot_id ?? '—' })}</span></div>
                <div className="rc-kpi"><small>{t('Agent 6 impact level')}</small><b><LevelChip level={alert.impact_level} /></b><span className="a6-kpi-hint">{t('Confidence {confidence} · horizon {horizon}', { confidence: e(alert.confidence), horizon: e(alert.time_horizon) })}</span></div>
                <div className="rc-kpi"><small>{t('Evidence confidence (Agent 5)')}</small><b>{alert.evidence_confidence_score === null || alert.evidence_confidence_score === undefined ? '—' : fmtNum(alert.evidence_confidence_score, 4)}</b><span className="a6-kpi-hint">{t('Read-only from Agent 5 snapshot')}</span></div>
                <div className="rc-kpi"><small>{t('Age')}</small><b>{fmtHours(alert.age_hours, language)}</b><span className="a6-kpi-hint">{t('Created {date}', { date: fmtDateTime(alert.created_at, language) })}</span></div>
                <div className="rc-kpi"><small>{t('Acknowledgement time')}</small><b>{fmtHours(alert.acknowledgement_hours, language)}</b><span className="a6-kpi-hint">{alert.acknowledged_at ? fmtDateTime(alert.acknowledged_at, language) : t('Not acknowledged')}</span></div>
                <div className="rc-kpi"><small>{t('Resolution time')}</small><b>{fmtHours(alert.resolution_hours, language)}</b><span className="a6-kpi-hint">{alert.resolved_at ? fmtDateTime(alert.resolved_at, language) : t('Not resolved')}</span></div>
                <div className="rc-kpi"><small>{t('Reopened')}</small><b>{alert.reopened_count ?? 0}</b><span className="a6-kpi-hint">{t('Impact assessment {id}', { id: alert.impact_id })}</span></div>
              </div>

              <Section title={t('Alert Trigger Rules & Early Warning Signals')} testId="a6-alert-triggers">
                <div className="rc-table-wrap">
                  <table className="rc-table">
                    <thead><tr><th>{t('Rule')}</th><th>{t('Type')}</th><th>{t('Rule ID')}</th><th>{t('Detail')}</th></tr></thead>
                    <tbody>
                      {(alert.trigger_rules ?? []).map((r, i) => (
                        <tr key={`${r.rule_id}-${i}`}>
                          <td><b>{t(r.rule_name ?? r.name ?? r.rule_id)}</b></td>
                          <td><span className="rc-chip info">{e(r.rule_type)}</span></td>
                          <td><code>{r.rule_id}</code></td>
                          <td>{r.detail ?? r.rule_description ?? r.description ?? (r.threshold !== undefined && r.threshold !== null ? t('threshold {value}', { value: r.threshold }) : t('Rule fired'))}</td>
                        </tr>
                      ))}
                      {(alert.trigger_rules ?? []).length === 0 && <tr><td colSpan={4} className="muted">{t('No trigger rules recorded.')}</td></tr>}
                    </tbody>
                  </table>
                </div>
                {alert.trigger_subject && <p className="muted rc-foot"><b>{t('Trigger subject:')}</b> {t(alert.trigger_subject)}</p>}
                <b className="a6-block-title">{t('Early warning signals ({n})', { n: (alert.early_warning_signals ?? []).length })}</b>
                {(alert.early_warning_signals ?? []).length === 0
                  ? <p className="muted">{t('No early warning signals attached to this alert.')}</p>
                  : (
                    <ul className="a6-list" data-testid="a6-alert-signals">
                      {(alert.early_warning_signals ?? []).map((s, i) => (
                        <li key={i}><span className="rc-chip warn">{e(s.signal)}</span>{s.dimension ? <span className="rc-chip muted">{t(DIMENSION_LABELS[s.dimension] ?? s.dimension)}</span> : null} {t(s.detail)}</li>
                      ))}
                    </ul>
                  )}
              </Section>

              {bd && (
                <Section title={t('Priority & Severity Breakdown (Agent 6 independent classification)')} testId="a6-priority-breakdown">
                  <div className="a6-chip-row">
                    <PriorityChip priority={bd.priority} label={bd.priority_label} />
                    <span className="rc-chip muted">{t('Priority score {score}', { score: fmtNum(bd.priority_score, 1) })}</span>
                    <LevelChip level={bd.severity} />
                    <span className="rc-chip muted">{t('Urgency: {value}', { value: e(bd.urgency) })}</span>
                    {bd.rules_version && <span className="rc-chip muted">{bd.rules_version}</span>}
                  </div>
                  <div className="rc-table-wrap">
                    <table className="rc-table">
                      <thead><tr><th>{t('Component')}</th><th>{t('Points')}</th><th>{t('Base weight')}</th><th>{t('Effective weight')}</th><th>{t('Basis')}</th></tr></thead>
                      <tbody>
                        {(bd.components ?? []).map((c) => (
                          <tr key={c.key}>
                            <td>{t(c.label)}</td>
                            <td>{c.points === null || c.points === undefined ? '—' : fmtNum(c.points, 2)}</td>
                            <td>{fmtNum(c.weight_base, 2)}</td>
                            <td>{fmtNum(c.weight_effective, 4)}</td>
                            <td>{t(c.basis)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {(bd.severity_modifiers ?? []).length > 0 && (
                    <ul className="a6-list">
                      {(bd.severity_modifiers ?? []).map((m, i) => <li key={i}>{typeof m === 'string' ? t(m) : t('{rule}: {detail}', { rule: e(m.rule), detail: t(m.detail) })}</li>)}
                    </ul>
                  )}
                  {bd.independence_note && <Notice tone="muted" testId="a6-priority-independence">{t(bd.independence_note)}</Notice>}
                </Section>
              )}

              <Section title={t('Linked Records & Recommended Actions')} testId="a6-alert-links">
                <div className="a6-link-grid">
                  <div><b className="a6-block-title">{t('Linked events ({n})', { n: alert.linked_event_ids.length })}</b><div className="a6-chip-row">{alert.linked_event_ids.length ? alert.linked_event_ids.map((id) => <code key={id} className="a6-id-chip">{id}</code>) : <span className="muted">—</span>}</div></div>
                  <div><b className="a6-block-title">{t('Linked evidence ({n})', { n: alert.linked_evidence_ids.length })}</b><div className="a6-chip-row">{alert.linked_evidence_ids.length ? alert.linked_evidence_ids.map((id) => <code key={id} className="a6-id-chip">{id}</code>) : <span className="muted">—</span>}</div></div>
                  <div><b className="a6-block-title">{t('Linked facilities ({n})', { n: alert.linked_facility_ids.length })}</b><div className="a6-chip-row">{alert.linked_facility_ids.length ? alert.linked_facility_ids.map((id) => <code key={id} className="a6-id-chip">{id}</code>) : <span className="muted">—</span>}</div></div>
                </div>
                <b className="a6-block-title">{t('Recommended actions ({n}) — advisory only', { n: actions.length })}</b>
                {actions.length === 0 ? <p className="muted">{t('No recommended actions attached.')}</p> : (
                  <ul className="a6-list" data-testid="a6-alert-actions">
                    {actions.map((a, i) => typeof a === 'string'
                      ? <li key={i}><code>{a}</code></li>
                      : (
                        <li key={a.action_id ?? i}>
                          <span className={`rc-chip ${a.priority === 'HIGH' ? 'err' : a.priority === 'MEDIUM' ? 'warn' : 'muted'}`}>{e(a.priority)}</span>{' '}
                          <b>{t(a.title)}</b> <span className="muted">· {t(a.owner_role)} · {t('suggested deadline {days}d ({deadline})', { days: a.suggested_deadline_days, deadline: a.suggested_deadline })}</span>
                          <div className="muted rc-foot">{t(a.rationale)}</div>
                        </li>
                      ))}
                  </ul>
                )}
              </Section>

              <Section title={t('Alert Lifecycle')} testId="a6-alert-lifecycle"
                sub={t('Status flow: NEW → ACKNOWLEDGED → INVESTIGATION_IN_PROGRESS → ACTION_REQUIRED → RESOLVED → CLOSED, with REOPEN from RESOLVED/CLOSED. Human actions only — Agent 6 does not execute credit decisions.')}>
                {available.length === 0 ? <p className="muted">{t('No lifecycle action is available for status {status}.', { status: e(alert.status) })}</p> : (
                  <>
                    <div className="a6-form-grid">
                      <Field label={t('Lifecycle action')}>
                        <select data-testid="a6-alert-action-select" value={action} onChange={(ev) => setActionSel(ev.target.value)}>
                          {available.map((a) => <option key={a} value={a}>{t(ACTION_LABELS[a] ?? a)}</option>)}
                        </select>
                      </Field>
                      <Field label={t('Actor (human operator)')}><input data-testid="a6-alert-actor" placeholder={t('e.g. analyst@bank')} value={actor} onChange={(ev) => setActor(ev.target.value)} /></Field>
                      <Field label={action === 'REOPEN' ? t('Reopen reason (required)') : t('Note')} wide>
                        <input data-testid="a6-alert-note" value={note} onChange={(ev) => setNote(ev.target.value)} placeholder={action === 'REOPEN' ? t('Why is the alert being reopened?') : t('Optional note recorded in alert history')} />
                      </Field>
                      {action === 'RESOLVE' && (
                        <>
                          <Field label={t('Resolution summary (required)')} wide><textarea rows={2} data-testid="a6-alert-resolution-summary" value={resolutionSummary} onChange={(ev) => setResolutionSummary(ev.target.value)} /></Field>
                          <Field label={t('Resolution outcome')}>
                            <select data-testid="a6-alert-resolution-outcome" value={resolutionOutcome} onChange={(ev) => setResolutionOutcome(ev.target.value)}>
                              <option value="">{t('Not specified')}</option>
                              {RESOLUTION_OUTCOMES.map((o) => <option key={o.value} value={o.value}>{t(o.label)}</option>)}
                            </select>
                          </Field>
                        </>
                      )}
                    </div>
                    <div className="mon-actions a6-actions-row">
                      <button className="rc-btn primary" data-testid="a6-alert-action-apply" onClick={applyTransition} disabled={busy}><CheckCircle2 size={13} /> {t(ACTION_LABELS[action] ?? action)}</button>
                    </div>
                  </>
                )}
                {alert.status !== 'RESOLVED' && alert.status !== 'CLOSED' && (
                  <div className="a6-subblock">
                    <b className="a6-block-title">{t('Escalate alert')}</b>
                    <div className="a6-form-grid">
                      <Field label={t('Escalation reason')}><input data-testid="a6-alert-escalate-reason" value={escalateReason} onChange={(ev) => setEscalateReason(ev.target.value)} placeholder={t('e.g. Exposure above delegated authority')} /></Field>
                    </div>
                    <div className="mon-actions a6-actions-row">
                      <button className="rc-btn" data-testid="a6-alert-escalate" onClick={escalate} disabled={busy}><ArrowUpRight size={13} /> {t('Escalate alert')}</button>
                    </div>
                  </div>
                )}
              </Section>

              <Section title={t('Investigation Cases ({n})', { n: cases.length })} testId="a6-alert-cases"
                sub={t('Human investigation tasks created from this alert. Only one active case per alert.')}>
                {cases.length === 0 ? <p className="muted" data-testid="a6-alert-cases-empty">{t('No investigation case has been created for this alert yet.')}</p> : (
                  <div className="rc-table-wrap">
                    <table className="rc-table" data-testid="a6-alert-cases-table">
                      <thead><tr><th>{t('Case')}</th><th>{t('Status')}</th><th>{t('Priority')}</th><th>{t('Assigned to')}</th><th>{t('Due date')}</th><th>{t('SLA')}</th><th>{t('Outcome')}</th><th /></tr></thead>
                      <tbody>
                        {cases.map((c) => {
                          const sla = c.sla_status ?? (c.is_overdue ? 'OVERDUE' : null)
                          return (
                            <tr key={c.case_id}>
                              <td><code>{c.case_id}</code>{c.title ? <><br /><small className="muted">{t(c.title)}</small></> : null}</td>
                              <td><StatusChip status={c.status} /></td>
                              <td>{c.priority ? <PriorityChip priority={c.priority} /> : '—'}</td>
                              <td>{c.assigned_to ?? t('Unassigned')}</td>
                              <td>{c.due_date ?? '—'}</td>
                              <td>{sla ? <span className={`rc-chip ${sla === 'OVERDUE' ? 'err' : sla === 'DUE_SOON' ? 'warn' : sla === 'CLOSED' ? 'muted' : 'ok'}`}>{e(sla)}</span> : '—'}</td>
                              <td>{c.outcome ? e(c.outcome) : '—'}</td>
                              <td>{onOpenCase && <button className="rc-btn" data-testid={`a6-alert-open-case-${c.case_id}`} onClick={() => onOpenCase(c.case_id)}>{t('Open case')}</button>}</td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
                {alert.status !== 'RESOLVED' && alert.status !== 'CLOSED' && (
                  <div className="a6-subblock">
                    <b className="a6-block-title">{t('Create investigation case')}</b>
                    <div className="a6-form-grid">
                      <Field label={t('Assign to')}><input data-testid="a6-case-assignee" placeholder={t('e.g. officer@bank')} value={caseAssigned} onChange={(ev) => setCaseAssigned(ev.target.value)} /></Field>
                      <Field label={t('SLA days (optional default by priority)')}><input data-testid="a6-case-sla" type="number" min={1} max={365} value={caseSla} onChange={(ev) => setCaseSla(ev.target.value)} /></Field>
                      <Field label={t('Due date (optional)')}><input data-testid="a6-case-due" type="date" value={caseDue} onChange={(ev) => setCaseDue(ev.target.value)} /></Field>
                      <Field label={t('Initial note')} wide><input data-testid="a6-case-note" value={caseNote} onChange={(ev) => setCaseNote(ev.target.value)} /></Field>
                    </div>
                    <div className="mon-actions a6-actions-row">
                      <button className="rc-btn primary" data-testid="a6-case-create" onClick={createCase} disabled={busy}><ShieldAlert size={13} /> {t('Create investigation case')}</button>
                      {createdCaseId && onOpenCase && <button className="rc-btn" data-testid="a6-case-created-open" onClick={() => onOpenCase(createdCaseId)}>{t('Open {id} →', { id: createdCaseId })}</button>}
                    </div>
                  </div>
                )}
              </Section>

              <Section title={t('Alert History ({n})', { n: history.length })} testId="a6-alert-history">
                {history.length === 0 ? <p className="muted">{t('No lifecycle history recorded.')}</p> : (
                  <ol className="a6-timeline">
                    {history.map((ev) => (
                      <li key={ev.event_id} data-event-type={ev.event_type}>
                        <History size={12} />
                        <div>
                          <b>{e(ev.event_type)}</b>
                          {ev.from_status || ev.to_status ? <span className="muted"> · {ev.from_status ? e(ev.from_status) : '—'} → {ev.to_status ? e(ev.to_status) : '—'}</span> : null}
                          <div className="muted rc-foot">{fmtDateTime(ev.created_at, language)}{ev.actor ? ` · ${ev.actor}` : ''}{ev.note ? ` · ${t(ev.note)}` : ''}</div>
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
                {alert.resolution_summary && (
                  <Notice tone="muted" testId="a6-alert-resolution-record">
                    <b>{t('Resolution record:')}</b> {t(alert.resolution_summary)}{alert.resolution_outcome ? ` · ${t('Outcome: {value}', { value: e(alert.resolution_outcome) })}` : ''}{alert.resolved_by ? ` · ${t('Resolved by {name}', { name: alert.resolved_by })}` : ''}{alert.resolved_at ? ` · ${fmtDateTime(alert.resolved_at, language)}` : ''}{alert.closed_by ? ` · ${t('Closed by {name}', { name: alert.closed_by })}` : ''}
                  </Notice>
                )}
              </Section>

              {showSimilarAlerts && alert.alert_id === alertId && (
                <SimilarAlertIntelligence
                  key={alertId}
                  alertId={alert.alert_id}
                  version={tick}
                  onSelectAlert={onSelectAlert}
                  previousAlertId={previousAlertId}
                  onBackToAlert={onBackToAlert}
                />
              )}

              <Section title={t('Related Alerts (correlation group {group})', { group: alert.correlation_group_id ?? '—' })} testId="a6-alert-related">
                {related.length === 0 ? <p className="muted">{t('No other alerts in this correlation group.')}</p> : (
                  <ul className="a6-related-list">
                    {related.map((r) => (
                      <li key={r.alert_id}>
                        <button className="a6-link-btn" data-testid={`a6-related-${r.alert_id}`} onClick={() => onSelectAlert && onSelectAlert(r.alert_id)} disabled={!onSelectAlert}>
                          <b>{t(r.title)}</b>
                        </button>
                        <div className="a6-chip-row">
                          <code>{r.alert_id}</code>
                          <StatusChip status={r.status} />
                          <PriorityChip priority={r.priority} />
                          <LevelChip level={r.severity} />
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </Section>
            </>
          )}
        </div>
      </aside>
    </div>
  )
}
