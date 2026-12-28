import { useEffect, useState } from 'react'
import { ArrowUpRight, CheckCircle2, RefreshCw, X } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6Case, A6CaseClustersResponse, A6ListResponse } from './types/agent6'
import { useA6 } from './i18n'
import {
  CASE_OUTCOMES, DataNatureChip, ErrorBox, Field, fmtDateTime, fmtHours, Kv, Notice, PriorityChip, Section, StatusChip, useLoader,
} from './shared'
import './agent6-clusters.css'

const CASE_STATUSES = ['OPEN', 'IN_PROGRESS', 'PENDING_REVIEW', 'ESCALATED', 'CANCELLED']
const PATCHABLE = ['OPEN', 'IN_PROGRESS', 'PENDING_REVIEW', 'ESCALATED', 'CANCELLED']
const REF_TYPES = ['EVENT', 'EVIDENCE', 'SNAPSHOT', 'FACILITY', 'EXTERNAL']

const ESCALATION_FAILURE_MESSAGE_KEYS: Record<string, string> = {
  DATA_CONFLICT: 'The escalation conflicted with the current data state and was rolled back. Refresh the data and retry safely with the same idempotency reference.',
  RESOURCE_NOT_FOUND: 'A related record no longer exists or is unavailable. Refresh the data and retry.',
  ESCALATION_FAILED: 'Creating the investigation case failed and the escalation was rolled back. Retry safely with the same idempotency reference.',
}

function escalationFailureText(
  t: (key: string, vars?: Record<string, string | number>) => string,
  attempt: { failure_code?: string | null; failure_reason?: string | null },
): string {
  const key = attempt.failure_code ? ESCALATION_FAILURE_MESSAGE_KEYS[attempt.failure_code] : undefined
  if (key) return t(key)
  return attempt.failure_reason ? t(attempt.failure_reason) : t('Escalation failed.')
}

export default function CasesPage({ entityId, tick, focusCaseId, onFocusConsumed }: {
  entityId: string
  tick: number
  focusCaseId?: string | null
  onFocusConsumed?: () => void
}) {
  const { t, e, language } = useA6()
  const { data, loading, error, reload } = useLoader<{ list: A6ListResponse<A6Case>; all: A6ListResponse<A6Case> }>(
    async () => {
      const [list, all] = await Promise.all([agent6Api.cases({ entity_id: entityId }), agent6Api.cases({})])
      return { list, all }
    }, [entityId, tick])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [fStatus, setFStatus] = useState('')
  const [fOverdue, setFOverdue] = useState(false)
  const [fAssigned, setFAssigned] = useState('')

  useEffect(() => { setSelectedId(null); setFStatus(''); setFOverdue(false); setFAssigned('') }, [entityId])
  useEffect(() => {
    if (focusCaseId) { setSelectedId(focusCaseId); onFocusConsumed?.() }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusCaseId])

  const items = data?.list.items ?? []
  const q = fAssigned.trim().toLowerCase()
  const filtered = items
    .filter((c) => !fStatus || c.status === fStatus)
    .filter((c) => !fOverdue || c.is_overdue)
    .filter((c) => !q || `${c.assigned_to ?? ''} ${c.case_id} ${c.title}`.toLowerCase().includes(q))
  const allCases = data?.all.items ?? []
  const overdueAll = allCases.filter((c) => c.is_overdue).length
  const openAll = allCases.filter((c) => !['COMPLETED', 'CANCELLED'].includes(c.status)).length

  return (
    <div className="corp-module a6-page" data-testid="a6-page-cases">
      <div className="ep-page-head">
        <div>
          <h2>{t('Investigation & Case Management')}</h2>
          <p>{t('Human investigation tasks created from Agent 6 alerts: assignment, responsible officer, checklist, evidence collection, investigation notes, due date & SLA tracking, escalation and investigation outcome.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={reload} disabled={loading}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      {error && <ErrorBox message={error} />}

      <div className="a6-kpi-grid a6-kpi-grid-4">
        <div className="rc-kpi"><small>{t('Cases for selected entity')}</small><b data-testid="a6-case-kpi-entity">{items.length}</b><span className="a6-kpi-hint">{entityId}</span></div>
        <div className="rc-kpi"><small>{t('Cases overdue (entity)')}</small><b data-testid="a6-case-kpi-overdue">{items.filter((c) => c.is_overdue).length}</b><span className="a6-kpi-hint">{t('DERIVED: due date passed and case still open')}</span></div>
        <div className="rc-kpi"><small>{t('Open cases (all entities)')}</small><b data-testid="a6-case-kpi-open-all">{openAll}</b><span className="a6-kpi-hint">{t('{n} case(s) recorded in total', { n: allCases.length })}</span></div>
        <div className="rc-kpi"><small>{t('Overdue tasks (all entities)')}</small><b data-testid="a6-case-kpi-overdue-all">{overdueAll}</b><span className="a6-kpi-hint">{t('Investigation SLA tracking')}</span></div>
      </div>

      <Section title={t('Investigation Cases — {entity} ({n})', { entity: entityId, n: items.length })} testId="a6-cases"
        sub={t('Only one active case can exist per alert. Cases are created from an alert in Module 04 — Risk Prioritisation & Early Warning (or from the alert detail).')}>
        <div className="a6-filters">
          <label className="a6-filter"><span>{t('Status')}</span>
            <select data-testid="a6-case-filter-status" value={fStatus} onChange={(ev) => setFStatus(ev.target.value)}>
              <option value="">{t('All statuses')}</option>
              {CASE_STATUSES.concat(['COMPLETED']).map((s) => <option key={s} value={s}>{e(s)}</option>)}
            </select>
          </label>
          <label className="a6-filter"><span>{t('Responsible officer')}</span>
            <input data-testid="a6-case-filter-assigned" placeholder={t('Search assigned / id / title')} value={fAssigned} onChange={(ev) => setFAssigned(ev.target.value)} />
          </label>
          <label className="a6-check"><input type="checkbox" data-testid="a6-case-filter-overdue" checked={fOverdue} onChange={(ev) => setFOverdue(ev.target.checked)} /> {t('Overdue only')}</label>
          <span className="muted rc-foot" data-testid="a6-case-count">{t('{shown} of {total} case(s)', { shown: filtered.length, total: items.length })}</span>
        </div>
        {items.length === 0
          ? <div className="empty-note" data-testid="a6-cases-empty">{t('No investigation cases exist for this entity yet. Open an alert in Module 04 and create an investigation case from the alert detail.')}</div>
          : filtered.length === 0
            ? <div className="empty-note" data-testid="a6-cases-no-match">{t('No cases match the current filters.')}</div>
            : (
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-cases-table">
                  <thead><tr><th>{t('Case')}</th><th>{t('Status')}</th><th>{t('Priority')}</th><th>{t('Severity')}</th><th>{t('Assigned to')}</th><th>{t('Due date')}</th><th>{t('SLA')}</th><th>{t('Checklist')}</th><th>{t('Outcome')}</th><th>{t('Created')}</th></tr></thead>
                  <tbody>
                    {filtered.map((c) => (
                      <tr key={c.case_id} data-testid={`a6-case-row-${c.case_id}`} className={`ep-click-table-row ${selectedId === c.case_id ? 'm04-row-active' : ''}`} onClick={() => setSelectedId(c.case_id)}>
                        <td><b>{t(c.title)}</b><div className="muted rc-foot">{c.case_id} · {t('alert {id}', { id: c.alert_id })}</div></td>
                        <td><StatusChip status={c.status} /></td>
                        <td><PriorityChip priority={c.priority} /></td>
                        <td><span className={`rc-chip ${c.severity === 'CRITICAL' ? 'err' : c.severity === 'HIGH' ? 'warn' : 'muted'}`}>{e(c.severity)}</span></td>
                        <td>{c.assigned_to ?? <span className="muted">{t('Unassigned')}</span>}</td>
                        <td>{c.due_date ?? '—'}{c.days_until_due !== null && !['COMPLETED', 'CANCELLED'].includes(c.status) ? <div className="muted rc-foot">{c.days_until_due >= 0 ? t('{n} day(s) left', { n: c.days_until_due }) : t('{n} day(s) overdue', { n: Math.abs(c.days_until_due) })}</div> : null}</td>
                        <td><span className={`rc-chip ${c.sla_status === 'OVERDUE' ? 'err' : c.sla_status === 'DUE_SOON' ? 'warn' : c.sla_status === 'CLOSED' ? 'muted' : 'ok'}`} data-sla={c.sla_status}>{e(c.sla_status)}</span></td>
                        <td>{c.checklist_progress.done}/{c.checklist_progress.total}</td>
                        <td>{c.outcome ? e(c.outcome) : '—'}</td>
                        <td>{fmtDateTime(c.created_at, language)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
      </Section>

      {selectedId && <CaseDetail key={selectedId} caseId={selectedId} onChanged={reload} onClose={() => setSelectedId(null)} />}
    </div>
  )
}

function CaseDetail({ caseId, onChanged, onClose }: { caseId: string; onChanged: () => void; onClose: () => void }) {
  const { t, e, language } = useA6()
  const [tick, setTick] = useState(0)
  const { data: c, loading, error } = useLoader<A6Case>(() => agent6Api.caseDetail(caseId), [caseId, tick])
  const { data: clusterData, loading: clusterLoading, error: clusterError } = useLoader<A6CaseClustersResponse>(() => agent6Api.caseClusters(caseId), [caseId, tick])
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [actor, setActor] = useState('')
  const [statusSel, setStatusSel] = useState('')
  const [assignedTo, setAssignedTo] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [noteText, setNoteText] = useState('')
  const [evType, setEvType] = useState('EVENT')
  const [evRef, setEvRef] = useState('')
  const [evNote, setEvNote] = useState('')
  const [escReason, setEscReason] = useState('')
  const [outcome, setOutcome] = useState('')
  const [outcomeNotes, setOutcomeNotes] = useState('')
  const [completedBy, setCompletedBy] = useState('')

  useEffect(() => {
    if (!c) return
    setStatusSel(c.status)
    setAssignedTo(c.assigned_to ?? '')
    setDueDate(c.due_date ?? '')
  }, [c?.status, c?.assigned_to, c?.due_date, c?.updated_at]) // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (fn: () => Promise<unknown>, okMsg: string) => {
    setErr(''); setMsg(''); setBusy(true)
    try { await fn(); setMsg(okMsg); setTick((x) => x + 1); onChanged() } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  if (loading && !c) return <div className="empty-note">{t('Loading investigation case…')}</div>
  if (error && !c) return <ErrorBox message={error} />
  if (!c) return null

  const actorVal = actor.trim() || null
  const closed = c.status === 'COMPLETED' || c.status === 'CANCELLED'
  const finalStatus = c.status === 'COMPLETED' ? 'COMPLETED' : c.status === 'CANCELLED' ? 'CANCELLED' : null

  const saveFields = () => run(() => agent6Api.updateCase(c.case_id, {
    status: statusSel, assigned_to: assignedTo.trim() ? assignedTo.trim() : null,
    ...(dueDate ? { due_date: dueDate } : {}), note: 'Case fields updated', actor: actorVal,
  }), t('Case fields updated.'))

  const toggleChecklist = (itemId: string, done: boolean) => run(() => agent6Api.updateChecklistItem(c.case_id, itemId, { done, actor: actorVal }), t('Checklist item {id} {state}.', { id: itemId, state: t(done ? 'completed' : 'reopened') }))
  const addNote = () => { if (!noteText.trim()) { setErr(t('Note text is required.')); return } void run(() => agent6Api.addCaseNote(c.case_id, { text: noteText.trim(), author: actorVal }), t('Investigation note recorded.')).then(() => setNoteText('')) }
  const addEvidence = () => { if (!evRef.trim()) { setErr(t('Reference ID is required.')); return } void run(() => agent6Api.addCaseEvidence(c.case_id, { ref_type: evType, ref_id: evRef.trim(), note: evNote.trim() || null, added_by: actorVal }), t('Evidence reference collected.')).then(() => { setEvRef(''); setEvNote('') }) }
  const escalate = () => { if (!escReason.trim()) { setErr(t('Escalation reason is required.')); return } void run(() => agent6Api.escalateCase(c.case_id, { reason: escReason.trim(), actor: actorVal }), t('Case escalated.')).then(() => setEscReason('')) }
  const recordOutcome = () => { if (!outcome) { setErr(t('Select an investigation outcome.')); return } void run(() => agent6Api.recordCaseOutcome(c.case_id, { outcome, outcome_notes: outcomeNotes.trim() || null, completed_by: (completedBy.trim() || actor.trim()) || null }), t('Investigation outcome recorded.')).then(() => { setOutcome(''); setOutcomeNotes('') }) }

  return (
    <Section title={t('Investigation Case {id}', { id: c.case_id })} testId="a6-case-detail" className="m04-detail"
      actions={<button className="rc-btn" onClick={onClose}><X size={13} /> {t('Close case detail')}</button>}>
      <div className="a6-case-head">
        <div>
          <h4>{t(c.title)}</h4>
          <div className="a6-chip-row">
            <StatusChip status={c.status} testId="a6-case-status-chip" />
            <PriorityChip priority={c.priority} />
            <span className={`rc-chip ${c.severity === 'CRITICAL' ? 'err' : c.severity === 'HIGH' ? 'warn' : 'muted'}`}>{e(c.severity)}</span>
            <span className={`rc-chip ${c.sla_status === 'OVERDUE' ? 'err' : c.sla_status === 'DUE_SOON' ? 'warn' : c.sla_status === 'CLOSED' ? 'muted' : 'ok'}`} data-testid="a6-case-sla" data-sla={c.sla_status}>{t('SLA: {status}', { status: e(c.sla_status) })}</span>
            {c.is_overdue && <span className="rc-chip err" data-testid="a6-case-overdue">{t('OVERDUE by {n} day(s)', { n: Math.abs(c.days_until_due ?? 0) })}</span>}
            <DataNatureChip nature={(c as any).data_nature} />
            {c.outcome && <span className="rc-chip info" data-testid="a6-case-outcome-chip">{t('Outcome: {value}', { value: e(c.outcome) })}</span>}
            {c.escalation_level > 0 && <span className="rc-chip err">{t('Escalation level {n}', { n: c.escalation_level })}</span>}
          </div>
        </div>
        <div className="a6-case-meta">
          <span className="muted rc-foot">{t('Assigned to {name}', { name: c.assigned_to ?? t('Unassigned') })}{c.assigned_by ? ` ${t('by {name}', { name: c.assigned_by })}` : ''}</span>
          <span className="muted rc-foot">{t('Due {date}', { date: c.due_date ?? '—' })} · {t('SLA {n} day(s)', { n: c.sla_days })} · {t('Age {age}', { age: fmtHours(c.age_hours, language) })}{c.completion_hours !== null && c.completion_hours !== undefined ? ` · ${t('Completed in {time}', { time: fmtHours(c.completion_hours, language) })}` : ''}</span>
        </div>
      </div>

      {err && <ErrorBox message={err} />}
      {msg && <Notice tone="info" testId="a6-case-msg">{msg}</Notice>}
      {c.escalation_reason && <Notice tone="warn" data-testid="a6-case-escalation-note"><b>{t('Escalated:')}</b> {c.escalation_reason}{c.escalated_at ? ` · ${fmtDateTime(c.escalated_at, language)}` : ''}</Notice>}

      <Section title={t('Traceability')} testId="a6-case-traceability">
        <Kv items={[
          { label: t('Company (entity)'), value: <code>{c.entity_id}</code> },
          { label: t('Agent 6 alert'), value: <code>{c.alert_id}</code> },
          { label: t('Agent 6 impact assessment'), value: <code>{c.impact_id}</code> },
          { label: t('Agent 5 assessment snapshot'), value: c.assessment_snapshot_id ? <code>{c.assessment_snapshot_id}</code> : '—' },
          { label: t('Linked risk events'), value: c.traceability.linked_event_ids.length ? c.traceability.linked_event_ids.map((x) => <code key={x} className="a6-id-chip">{x}</code>) : '—' },
          { label: t('Linked evidence'), value: c.traceability.linked_evidence_ids.length ? c.traceability.linked_evidence_ids.map((x) => <code key={x} className="a6-id-chip">{x}</code>) : '—' },
          { label: t('Linked facilities'), value: c.traceability.linked_facility_ids.length ? c.traceability.linked_facility_ids.map((x) => <code key={x} className="a6-id-chip">{x}</code>) : '—' },
        ]} />
        {c.alert && <p className="muted rc-foot">{t('Source alert: {title} ({id}) · alert status {status}', { title: t(c.alert.title), id: c.alert.alert_id, status: e(c.alert.status) })}</p>}
      </Section>

      <Section title={t('Source Alert Cluster')} testId="a6-case-clusters"
        sub={t('Cluster association and member alerts tracked when this investigation case was created from an alert cluster in Module 04. Original alerts and membership remain independent.')}>
        {clusterError && <ErrorBox message={clusterError} />}
        {clusterLoading && !clusterData && <div className="empty-note">{t('Loading cluster association…')}</div>}
        {clusterData && clusterData.items.length === 0 && (
          <p className="muted" data-testid="a6-case-clusters-empty">{t('This case was not created from an alert cluster.')}</p>
        )}
        {clusterData && clusterData.items.map((item) => {
          const cstatus = item.cluster.status
          const tone = cstatus === 'ACTIVE' ? 'ok' : cstatus === 'ESCALATED' ? 'err' : cstatus === 'CLOSED' ? 'muted' : 'info'
          return (
            <div key={item.cluster_id} className="a6-cls-case-panel" data-testid={`a6-case-cluster-${item.cluster_id}`}>
              <div className="a6-chip-row">
                <span className="rc-chip info">{t('Source cluster')}</span>
                <code>{item.cluster_id}</code>
                <span className={`rc-chip ${tone}`} data-testid="a6-case-cluster-status">{t(cstatus === 'OPEN' ? 'Cluster status OPEN' : cstatus === 'ACTIVE' ? 'Cluster status ACTIVE' : cstatus === 'ESCALATED' ? 'Cluster status ESCALATED' : cstatus === 'CLOSED' ? 'Cluster status CLOSED' : cstatus)}</span>
                <span className="rc-chip muted">{t('Rule')}: {t(item.cluster.rule_name)}</span>
                <span className="rc-chip muted">{t('{n} selected · {m} cluster member(s)', { n: item.selected_alert_count, m: item.cluster.member_count })}</span>
              </div>
              <Kv items={[
                { label: t('Escalated at'), value: fmtDateTime(item.escalated_at, language) },
                { label: t('Escalation reason'), value: item.reason },
                { label: t('Actor'), value: item.actor ?? t('Not recorded') },
                { label: t('Rule'), value: <span><code>{item.rule_id}</code> · {t(item.cluster.rule_name)}</span> },
                { label: t('Idempotency reference'), value: <code>{item.idempotency_key}</code> },
                { label: t('Selected alert IDs'), value: <code>{item.selected_alert_ids.join(', ') || '—'}</code> },
                { label: t('Source evidence references'), value: Object.entries(item.source_evidence_refs || {}).filter(([k, v]) => k !== 'alert_ids' && Array.isArray(v) && v.length).map(([k, v]) => <code key={k} className="a6-id-chip">{k}: {(v as string[]).join(', ')}</code>) },
              ]} />
              <b className="a6-block-title">{t('Cluster member snapshot at escalation ({n})', { n: item.cluster_member_snapshot.length })}</b>
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-case-cluster-snapshot">
                  <thead><tr><th>{t('Alert')}</th><th>{t('Severity')}</th><th>{t('Priority')}</th><th>{t('Status at escalation')}</th><th>{t('Included in case selection')}</th><th>{t('Matched')}</th></tr></thead>
                  <tbody>
                    {item.cluster_member_snapshot.map((m) => (
                      <tr key={m.alert_id} data-testid={`a6-case-cluster-snapshot-${m.alert_id}`}>
                        <td><b>{t(m.title || m.alert_id)}</b><div className="muted rc-foot"><code>{m.alert_id}</code></div></td>
                        <td>{m.severity ? <span className="rc-chip muted">{e(m.severity)}</span> : '—'}</td>
                        <td>{m.priority ? <PriorityChip priority={m.priority} /> : '—'}</td>
                        <td>{m.status ? <StatusChip status={m.status} /> : '—'}</td>
                        <td>{item.selected_alert_ids.includes(m.alert_id) ? <span className="rc-chip ok">{t('Selected')}</span> : <span className="muted">—</span>}</td>
                        <td>{Object.entries(m.matched_fields || {}).map(([field, vals]) => `${field}=${(vals || []).join(', ')}`).join('; ') || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {item.attempt_history.length > 0 && (
                <>
                  <b className="a6-block-title">{t('Escalation audit trail ({n})', { n: item.attempt_history.length })}</b>
                  <ul className="a6-list" data-testid="a6-case-cluster-audit">
                    {item.attempt_history.map((attempt) => (
                      <li key={attempt.attempt_id}>
                        <span className={`rc-chip ${attempt.outcome === 'COMPLETED' ? 'ok' : 'err'}`}>{attempt.outcome === 'COMPLETED' ? t('Completed') : t('Failed')}</span>{' '}
                        {fmtDateTime(attempt.created_at, language)} · <code>{attempt.idempotency_key}</code>
                        {attempt.actor ? ` · ${attempt.actor}` : ''}
                        {attempt.case_id ? ` · ${t('case {id}', { id: attempt.case_id })}` : ''}
                        {attempt.outcome === 'FAILED' ? (
                          <>
                            {' · '}
                            {attempt.failure_code ? <code data-testid={`a6-case-cluster-audit-code-${attempt.attempt_id}`}>{attempt.failure_code}</code> : null}
                            {' '}
                            <span data-testid={`a6-case-cluster-audit-reason-${attempt.attempt_id}`}>{escalationFailureText(t, attempt)}</span>
                          </>
                        ) : ''}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </div>
          )
        })}
      </Section>

      <Section title={t('Operator & Assignment')} testId="a6-case-assignment"
        sub={t('Record the human operator acting on this case (used for notes, checklist and evidence attribution).')}>
        <div className="a6-form-grid">
          <Field label={t('Acting operator / officer')}><input data-testid="a6-case-actor" placeholder={t('e.g. officer@bank')} value={actor} onChange={(ev) => setActor(ev.target.value)} /></Field>
          <Field label={t('Status')}>
            <select data-testid="a6-case-status-select" value={statusSel} disabled={closed} onChange={(ev) => setStatusSel(ev.target.value)}>
              {(closed ? [finalStatus as string] : PATCHABLE).map((s) => <option key={s} value={s}>{e(s)}</option>)}
            </select>
          </Field>
          <Field label={t('Responsible officer (assigned to)')}><input data-testid="a6-case-assignee-input" disabled={closed} value={assignedTo} onChange={(ev) => setAssignedTo(ev.target.value)} /></Field>
          <Field label={t('Due date')}><input data-testid="a6-case-due-input" type="date" disabled={closed} value={dueDate} onChange={(ev) => setDueDate(ev.target.value)} /></Field>
        </div>
        <div className="mon-actions a6-actions-row">
          <button className="rc-btn" data-testid="a6-case-update" onClick={saveFields} disabled={busy || closed}>{closed ? t('Closed case cannot be modified') : t('Save assignment & status')}</button>
          {closed && <span className="muted rc-foot">{t('This case is {status}. Completed / cancelled cases cannot be reopened.', { status: e(c.status) })}</span>}
        </div>
      </Section>

      <Section title={t('Investigation Checklist ({done}/{total})', { done: c.checklist_progress.done, total: c.checklist_progress.total })} testId="a6-case-checklist">
        <ul className="a6-checklist">
          {c.checklist.map((it) => (
            <li key={it.item_id} data-done={it.done ? 'true' : 'false'}>
              <label className="a6-check">
                <input type="checkbox" data-testid={`a6-checklist-${it.item_id}`} checked={it.done} disabled={busy || closed} onChange={() => void toggleChecklist(it.item_id, !it.done)} />
                <span className={it.done ? 'a6-check-done' : ''}>{t(it.label)}</span>
              </label>
              <div className="muted rc-foot">{it.item_id}{it.done ? ` · ${t('done')}${it.done_by ? ` ${t('by {name}', { name: it.done_by })}` : ''}${it.done_at ? ` ${t('at {date}', { date: fmtDateTime(it.done_at, language) })}` : ''}` : ` · ${t('open')}`}{it.note ? ` · ${it.note}` : ''}</div>
            </li>
          ))}
        </ul>
      </Section>

      <div className="a6-two-col">
        <Section title={t('Investigation Notes ({n})', { n: c.notes.length })} testId="a6-case-notes">
          <div className="a6-form-grid a6-form-grid-tight">
            <Field label={t('New investigation note')} wide><textarea rows={2} data-testid="a6-case-note-text" value={noteText} onChange={(ev) => setNoteText(ev.target.value)} placeholder={t('Record findings, observations and rationale…')} /></Field>
          </div>
          <div className="mon-actions a6-actions-row">
            <button className="rc-btn primary" data-testid="a6-case-note-add" onClick={addNote} disabled={busy || closed}>{t('Add note')}</button>
          </div>
          {c.notes.length === 0 ? <p className="muted">{t('No notes recorded.')}</p> : (
            <ul className="a6-note-list" data-testid="a6-case-notes-list">
              {[...c.notes].reverse().map((n) => (
                <li key={n.note_id} data-kind={n.kind}>
                  <div className="a6-chip-row"><span className={`rc-chip ${n.kind === 'ESCALATION' ? 'err' : n.kind === 'OUTCOME' ? 'ok' : n.kind === 'STATUS' ? 'info' : 'muted'}`}>{e(n.kind)}</span><span className="muted rc-foot">{fmtDateTime(n.created_at ?? n.at, language)}{n.author ? ` · ${n.author}` : ''}</span></div>
                  <p>{t(n.text)}</p>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title={t('Evidence Collected ({n})', { n: c.evidence_collected.length })} testId="a6-case-evidence"
          sub={t('References to same-entity events, evidence, snapshots or facilities (OBSERVED), or external references with a descriptive note (EXTERNAL_REFERENCE). Duplicate references are rejected.')}>
          <div className="a6-form-grid a6-form-grid-tight">
            <Field label={t('Reference type')}>
              <select data-testid="a6-case-evidence-type" value={evType} onChange={(ev) => setEvType(ev.target.value)}>
                {REF_TYPES.map((rt) => <option key={rt} value={rt}>{e(rt)}</option>)}
              </select>
            </Field>
            <Field label={t('Reference ID')}><input data-testid="a6-case-evidence-ref" placeholder={evType === 'EXTERNAL' ? t('e.g. committee-minutes-2026-12') : t('e.g. ev-1 / evd-1 / snap-… / a6fac-…')} value={evRef} onChange={(ev) => setEvRef(ev.target.value)} /></Field>
            <Field label={evType === 'EXTERNAL' ? t('Note (required for external references)') : t('Note (optional)')} wide><input data-testid="a6-case-evidence-note" value={evNote} onChange={(ev) => setEvNote(ev.target.value)} /></Field>
          </div>
          <div className="mon-actions a6-actions-row">
            <button className="rc-btn primary" data-testid="a6-case-evidence-add" onClick={addEvidence} disabled={busy || closed}>{t('Collect evidence reference')}</button>
          </div>
          {c.evidence_collected.length === 0 ? <p className="muted">{t('No evidence collected yet.')}</p> : (
            <div className="rc-table-wrap">
              <table className="rc-table" data-testid="a6-case-evidence-table">
                <thead><tr><th>{t('Type')}</th><th>{t('Reference')}</th><th>{t('Tier')}</th><th>{t('Note')}</th><th>{t('Added')}</th></tr></thead>
                <tbody>
                  {c.evidence_collected.map((ev) => (
                    <tr key={ev.collection_id}>
                      <td><span className="rc-chip info">{e(ev.ref_type)}</span></td>
                      <td><code>{ev.ref_id}</code></td>
                      <td><span className={`rc-chip ${ev.tier === 'OBSERVED' ? 'ok' : 'warn'}`}>{e(ev.tier)}</span></td>
                      <td>{ev.note ?? '—'}</td>
                      <td>{fmtDateTime(ev.added_at, language)}{ev.added_by ? ` · ${ev.added_by}` : ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>
      </div>

      <div className="a6-two-col">
        <Section title={t('Escalate Investigation')} testId="a6-case-escalate"
          sub={t('Escalation increments the case escalation level, marks the case ESCALATED and records the reason in the case notes and alert history.')}>
          <div className="a6-form-grid a6-form-grid-tight">
            <Field label={t('Escalation reason')} wide><input data-testid="a6-case-escalate-reason" value={escReason} onChange={(ev) => setEscReason(ev.target.value)} placeholder={t('e.g. Exposure exceeds delegated authority')} /></Field>
          </div>
          <div className="mon-actions a6-actions-row">
            <button className="rc-btn" data-testid="a6-case-escalate-btn" onClick={escalate} disabled={busy || closed}><ArrowUpRight size={13} /> {t('Escalate case')}</button>
          </div>
        </Section>

        <Section title={t('Investigation Outcome')} testId="a6-case-outcome-section"
          sub={t('Recording an outcome completes the case (status COMPLETED) except outcome ESCALATED, which keeps the case escalated and open. Cancelled cases cannot receive an outcome.')}
          actions={c.outcome ? <span className="rc-chip ok">{t('Recorded: {value}', { value: e(c.outcome) })}</span> : undefined}>
          {c.outcome && (
            <Notice tone="muted" testId="a6-case-outcome-record">
              <b>{t('Outcome:')}</b> {e(c.outcome)}{c.outcome_notes ? ` — ${c.outcome_notes}` : ''}{c.completed_by ? ` · ${t('recorded by {name}', { name: c.completed_by })}` : ''}{c.completed_at ? ` · ${fmtDateTime(c.completed_at, language)}` : ''}{c.status === 'ESCALATED' ? ` · ${t('case remains escalated (not completed)')}` : ''}
            </Notice>
          )}
          {c.status === 'CANCELLED'
            ? <p className="muted">{t('This case is cancelled; an outcome cannot be recorded.')}</p>
            : (
              <>
                <div className="a6-form-grid">
                  <Field label={t('Outcome')}>
                    <select data-testid="a6-case-outcome" value={outcome} onChange={(ev) => setOutcome(ev.target.value)}>
                      <option value="">{t('Select outcome…')}</option>
                      {CASE_OUTCOMES.map((o) => <option key={o.value} value={o.value}>{t(o.label)}</option>)}
                    </select>
                  </Field>
                  <Field label={t('Completed by (defaults to acting operator)')}><input data-testid="a6-case-completed-by" value={completedBy} onChange={(ev) => setCompletedBy(ev.target.value)} /></Field>
                  <Field label={t('Outcome notes')} wide><textarea rows={2} data-testid="a6-case-outcome-notes" value={outcomeNotes} onChange={(ev) => setOutcomeNotes(ev.target.value)} /></Field>
                </div>
                <div className="mon-actions a6-actions-row">
                  <button className="rc-btn primary" data-testid="a6-case-outcome-btn" onClick={recordOutcome} disabled={busy}><CheckCircle2 size={13} /> {t('Record outcome')}</button>
                </div>
              </>
            )}
        </Section>
      </div>
    </Section>
  )
}
