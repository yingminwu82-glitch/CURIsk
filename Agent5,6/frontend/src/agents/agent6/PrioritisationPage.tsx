import { useEffect, useMemo, useState } from 'react'
import { BellRing, Play, RefreshCw, Save, ShieldAlert } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6AlertListResponse, A6AlertRule, A6EvaluateResult, A6ListResponse } from './types/agent6'
import AlertDetailDrawer from './AlertDetailDrawer'
import ClusterIntelligencePanel from './ClusterIntelligencePanel'
import { useA6 } from './i18n'
import { writeUrlParam } from './urlState'
import {
  DIMENSION_LABELS, ErrorBox, fmtDateTime, fmtMoney, fmtNum, Kpi, LevelChip, Notice, PriorityChip, Section, StatusChip, useLoader,
} from './shared'

const PRIORITY_ORDER: Record<string, number> = { P1: 0, P2: 1, P3: 2, P4: 3 }
const DEFAULT_STATUSES = ['NEW', 'ACKNOWLEDGED', 'INVESTIGATION_IN_PROGRESS', 'ACTION_REQUIRED', 'RESOLVED', 'CLOSED']
const DEFAULT_SEVERITIES = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW']
const DEFAULT_PRIORITIES = ['P1', 'P2', 'P3', 'P4']

export default function PrioritisationPage({ entityId, tick, onOpenCase }: { entityId: string; tick: number; onOpenCase?: (caseId: string) => void }) {
  const { t, e, language, basis } = useA6()
  const { data, loading, error, reload } = useLoader<{ rules: A6ListResponse<A6AlertRule>; alerts: A6AlertListResponse }>(
    async () => {
      const [rules, alerts] = await Promise.all([agent6Api.alertRules(), agent6Api.alerts({ entity_id: entityId, limit: 200 })])
      return { rules, alerts }
    }, [entityId, tick])
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [evalResult, setEvalResult] = useState<A6EvaluateResult | null>(null)
  const [thresholdEdits, setThresholdEdits] = useState<Record<string, string>>({})
  const [openAlertId, setOpenAlertId] = useState<string | null>(null)
  const [alertBackStack, setAlertBackStack] = useState<string[]>([])
  const [fStatus, setFStatus] = useState('')
  const [fSeverity, setFSeverity] = useState('')
  const [fPriority, setFPriority] = useState('')
  const [fQuery, setFQuery] = useState('')
  const readPrioTab = () => new URLSearchParams(window.location.search).get('a6_sub') === 'clusters' ? 'clusters' : 'alerts'
  const [prioTab, setPrioTab] = useState<'alerts' | 'clusters'>(readPrioTab)
  const selectPrioTab = (next: 'alerts' | 'clusters') => { setPrioTab(next); writeUrlParam('a6_sub', next) }

  useEffect(() => {
    const syncTab = () => setPrioTab(readPrioTab())
    window.addEventListener('popstate', syncTab)
    return () => window.removeEventListener('popstate', syncTab)
  }, [])

  useEffect(() => { setEvalResult(null); setErr(''); setMsg(''); setOpenAlertId(null); setAlertBackStack([]); setFStatus(''); setFSeverity(''); setFPriority(''); setFQuery(''); setPrioTab('alerts') }, [entityId])

  // Module 04 alert navigation: opening from the list starts a fresh stack; following a related alert
  // pushes the previous alert so users can return to the original alert.
  const openAlertFresh = (id: string) => { setAlertBackStack([]); setOpenAlertId(id) }
  const openRelatedAlert = (id: string) => {
    if (!openAlertId || id === openAlertId) { setOpenAlertId(id); return }
    setAlertBackStack((stack) => [...stack, openAlertId])
    setOpenAlertId(id)
  }
  const backToPreviousAlert = () => {
    if (!alertBackStack.length) return
    const prev = alertBackStack[alertBackStack.length - 1]
    setAlertBackStack(alertBackStack.slice(0, -1))
    setOpenAlertId(prev)
  }
  const closeAlertDrawer = () => { setOpenAlertId(null); setAlertBackStack([]) }

  const rules = data?.rules.items ?? []
  const allAlerts = data?.alerts.items ?? []
  const filtered = useMemo(() => {
    const q = fQuery.trim().toLowerCase()
    return [...allAlerts]
      .filter((a) => (!fStatus || a.status === fStatus) && (!fSeverity || a.severity === fSeverity) && (!fPriority || a.priority === fPriority))
      .filter((a) => !q || `${a.alert_id} ${a.title} ${a.summary} ${a.trigger_subject ?? ''}`.toLowerCase().includes(q))
      .sort((a, b) => (PRIORITY_ORDER[a.priority] ?? 9) - (PRIORITY_ORDER[b.priority] ?? 9) || new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
  }, [allAlerts, fStatus, fSeverity, fPriority, fQuery])

  const evaluate = async () => {
    setErr(''); setMsg(''); setBusy(true)
    try {
      const res = await agent6Api.evaluateAlerts(entityId, {})
      setEvalResult(res)
      setMsg(t('Rule evaluation complete: {created} alert(s) created, {skipped} duplicate(s) skipped.', { created: res.created_count, skipped: res.skipped_duplicates.length }))
      reload()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const toggleRule = async (r: A6AlertRule) => {
    setErr(''); setMsg('')
    try { await agent6Api.updateAlertRule(r.rule_id, { enabled: !r.enabled }); setMsg(t('Rule {id} {state}.', { id: r.rule_id, state: t(r.enabled ? 'disabled' : 'enabled') })); reload() } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const saveThreshold = async (r: A6AlertRule) => {
    setErr(''); setMsg('')
    const raw = thresholdEdits[r.rule_id] ?? (r.threshold === null || r.threshold === undefined ? '' : String(r.threshold))
    const val = raw.trim() === '' ? null : Number(raw)
    if (val !== null && Number.isNaN(val)) { setErr(t('Threshold must be a number.')); return }
    try { await agent6Api.updateAlertRule(r.rule_id, { threshold: val }); setMsg(t('Threshold for {id} updated.', { id: r.rule_id })); reload() } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const open = allAlerts.filter((a) => !['RESOLVED', 'CLOSED'].includes(a.status))
  const escalationRequired = open.filter((a) => a.escalation_required).length
  const countByPriority = (p: string) => open.filter((a) => a.priority === p).length

  return (
    <div className="corp-module a6-page" data-testid="a6-page-prioritisation">
      <div className="ep-page-head">
        <div>
          <h2>{t('Risk Prioritisation & Early Warning')}</h2>
          <p>{t('Alert trigger rules, alert deduplication, related-alert correlation, escalation rules and early warning signals. Alert Severity and Priority are Agent 6 classifications independent of Agent 5’s authoritative Risk Score and Risk Level.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={reload} disabled={loading}><RefreshCw size={13} /> {t('Refresh')}</button>
          <button className="rc-btn primary" data-testid="a6-evaluate" onClick={evaluate} disabled={busy} title={t('Evaluate all enabled Agent 6 alert rules against the latest impact assessment and recorded exposure')}>
            <Play size={13} /> {busy ? t('Evaluating…') : t('Evaluate Alert Rules')}
          </button>
        </div>
      </div>

      <div className="a6-cls-tabs" role="tablist" data-testid="a6-prio-tabs">
        <button type="button" role="tab" aria-selected={prioTab === 'alerts'} className={`rc-btn ${prioTab === 'alerts' ? 'primary' : ''}`} data-testid="a6-prio-tab-alerts" onClick={() => selectPrioTab('alerts')}>{t('Alerts & Rules')}</button>
        <button type="button" role="tab" aria-selected={prioTab === 'clusters'} className={`rc-btn ${prioTab === 'clusters' ? 'primary' : ''}`} data-testid="a6-prio-tab-clusters" onClick={() => selectPrioTab('clusters')}>{t('Cluster Intelligence')}</button>
      </div>

      {prioTab === 'alerts' ? (
        <>
      {error && <ErrorBox message={error} />}
      {err && <ErrorBox message={err} />}
      {msg && <Notice tone="info" testId="a6-prio-msg">{msg}</Notice>}

      <div className="a6-kpi-grid a6-kpi-grid-6">
        <Kpi testId="a6-prio-kpi-total" label={t('Alerts for entity')} value={allAlerts.length} hint={t('All statuses recorded')} />
        <Kpi testId="a6-prio-kpi-open" label={t('Open alerts')} value={open.length} hint={t('Not RESOLVED / CLOSED')} />
        <Kpi testId="a6-prio-kpi-p1" label={t('P1 immediate')} value={countByPriority('P1')} hint={t('Open alerts at priority P1')} tone={countByPriority('P1') ? 'err' : undefined} />
        <Kpi testId="a6-prio-kpi-p2" label={t('P2 high')} value={countByPriority('P2')} hint={t('Open alerts at priority P2')} tone={countByPriority('P2') ? 'warn' : undefined} />
        <Kpi testId="a6-prio-kpi-escalation" label={t('Escalation required')} value={escalationRequired} hint={t('Derived escalation rules (age / overdue case)')} tone={escalationRequired ? 'err' : undefined} />
        <Kpi testId="a6-prio-kpi-rules" label={t('Alert rules enabled')} value={rules.filter((r) => r.enabled).length} hint={t('{n} rule(s) configured', { n: rules.length })} />
      </div>

      {evalResult && (
        <Section title={t('Last Rule Evaluation Result')} testId="a6-eval-result"
          actions={<span className="rc-chip muted">{evalResult.rules_version}</span>}>
          <div className="a6-chip-row">
            <span className="rc-chip ok">{t('Created {n}', { n: evalResult.created_count })}</span>
            <span className="rc-chip muted">{t('Duplicates skipped {n}', { n: evalResult.skipped_duplicates.length })}</span>
            <span className="rc-chip info">{t('Exposure at risk {amount}', { amount: fmtMoney(evalResult.exposure_at_risk, evalResult.exposure_currency, { notRecorded: t('Not recorded') }) })}</span>
            <span className="rc-chip muted">{t('Basis: {basis}', { basis: basis(evalResult.exposure_basis) })}</span>
            <span className="rc-chip muted">{t('Impact {id}', { id: evalResult.impact_id })}</span>
          </div>
          {evalResult.note && <p className="muted rc-foot">{t(evalResult.note)}</p>}
          <div className="a6-two-col">
            <div>
              <b className="a6-block-title">{t('Rules evaluated ({n})', { n: evalResult.rules_evaluated.length })}</b>
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-eval-rules">
                  <thead><tr><th>{t('Rule')}</th><th>{t('Type')}</th><th>{t('Fired')}</th><th>{t('Note')}</th></tr></thead>
                  <tbody>
                    {evalResult.rules_evaluated.map((r) => (
                      <tr key={r.rule_id}>
                        <td>{t(r.name)}</td><td><code>{e(r.rule_type)}</code></td>
                        <td>{r.fired ? <span className="rc-chip ok">{t('Yes')}</span> : <span className="rc-chip muted">{t('No')}</span>}</td>
                        <td>{r.note ? t(r.note) : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
            <div>
              <b className="a6-block-title">{t('Created alerts ({n})', { n: evalResult.created_count })}</b>
              {evalResult.created.length === 0 ? <p className="muted">{t('No new alerts created.')}</p> : (
                <ul className="a6-list" data-testid="a6-eval-created">
                  {evalResult.created.map((a) => (
                    <li key={a.alert_id}>
                      <button className="a6-link-btn" onClick={() => openAlertFresh(a.alert_id)}><b>{t(a.title)}</b></button>{' '}
                      <PriorityChip priority={a.priority as string} /><LevelChip level={a.severity as string} />
                    </li>
                  ))}
                </ul>
              )}
              <b className="a6-block-title">{t('Duplicates skipped ({n})', { n: evalResult.skipped_duplicates.length })}</b>
              {evalResult.skipped_duplicates.length === 0 ? <p className="muted">{t('No duplicate candidates skipped.')}</p> : (
                <ul className="a6-list" data-testid="a6-eval-skipped">
                  {evalResult.skipped_duplicates.map((s, i) => (
                    <li key={i}><b>{t(s.rule_name ?? s.rule_id)}</b> → {t('existing active alert')} <code>{s.existing_alert_id}</code> <span className="muted">({t(s.reason)})</span></li>
                  ))}
                </ul>
              )}
            </div>
          </div>
          <b className="a6-block-title">{t('Early warning signals ({n})', { n: (evalResult.early_warning_signals ?? []).length })}</b>
          {(evalResult.early_warning_signals ?? []).length === 0 ? <p className="muted">{t('No early warning signals detected for this evaluation.')}</p> : (
            <ul className="a6-list" data-testid="a6-eval-signals">
              {(evalResult.early_warning_signals ?? []).map((s, i) => (
                <li key={i}><span className="rc-chip warn">{e(s.signal)}</span>{s.dimension ? <span className="rc-chip muted">{t(DIMENSION_LABELS[s.dimension] ?? s.dimension)}</span> : null} {t(s.detail)}</li>
              ))}
            </ul>
          )}
        </Section>
      )}

      <Section title={t('Alert Trigger Rules ({n})', { n: rules.length })} testId="a6-rules"
        sub={t('Deterministic rule thresholds stored in Agent 6. Disabled rules are not evaluated. Threshold edits affect future evaluations only.')}>
        {rules.length === 0 ? <p className="muted">{t('No alert rules configured.')}</p> : (
          <div className="rc-table-wrap">
            <table className="rc-table" data-testid="a6-rules-table">
              <thead><tr><th>{t('Rule')}</th><th>{t('Type')}</th><th>{t('Description')}</th><th>{t('Threshold')}</th><th>{t('Params')}</th><th>{t('Status')}</th><th /></tr></thead>
              <tbody>
                {rules.map((r) => (
                  <tr key={r.rule_id} data-testid={`a6-rule-row-${r.rule_id}`} className={!r.enabled ? 'a6-row-disabled' : ''}>
                    <td><b>{t(r.name)}</b><br /><code>{r.rule_id}</code></td>
                    <td><span className="rc-chip info">{e(r.rule_type)}</span></td>
                    <td>{t(r.description)}</td>
                    <td>
                      {r.threshold === null || r.threshold === undefined ? <span className="muted">—</span> : (
                        <div className="mon-actions">
                          <input className="a6-inline-input" type="number" data-testid={`a6-rule-threshold-${r.rule_id}`} value={thresholdEdits[r.rule_id] ?? String(r.threshold)} onChange={(ev) => setThresholdEdits((p) => ({ ...p, [r.rule_id]: ev.target.value }))} />
                          <button className="rc-btn" data-testid={`a6-rule-save-${r.rule_id}`} onClick={() => void saveThreshold(r)}><Save size={12} /> {t('Save')}</button>
                        </div>
                      )}
                    </td>
                    <td>{Object.keys(r.params ?? {}).length === 0 ? <span className="muted">—</span> : <code className="a6-params">{JSON.stringify(r.params)}</code>}</td>
                    <td><span className={`rc-chip ${r.enabled ? 'ok' : 'muted'}`}>{e(r.enabled ? 'ENABLED' : 'DISABLED')}</span></td>
                    <td><button className="rc-btn" data-testid={`a6-rule-toggle-${r.rule_id}`} onClick={() => void toggleRule(r)}>{r.enabled ? t('Disable') : t('Enable')}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section title={t('Prioritised Alerts — {entity} ({n})', { entity: entityId, n: allAlerts.length })} testId="a6-alerts"
        sub={t('Prioritised alert list for the selected entity. Click an alert to open the alert detail with priority breakdown, linked records, lifecycle actions and investigation case creation.')}
        actions={<span className="rc-chip warn"><ShieldAlert size={11} /> {t('Agent 6 independent priorities')}</span>}>
        <div className="a6-filters">
          <label className="a6-filter"><span>{t('Status')}</span>
            <select data-testid="a6-alert-filter-status" value={fStatus} onChange={(ev) => setFStatus(ev.target.value)}>
              <option value="">{t('All statuses')}</option>
              {(data?.alerts.statuses ?? DEFAULT_STATUSES).map((s) => <option key={s} value={s}>{e(s)}</option>)}
            </select>
          </label>
          <label className="a6-filter"><span>{t('Severity')}</span>
            <select data-testid="a6-alert-filter-severity" value={fSeverity} onChange={(ev) => setFSeverity(ev.target.value)}>
              <option value="">{t('All severities')}</option>
              {(data?.alerts.severities ?? DEFAULT_SEVERITIES).map((s) => <option key={s} value={s}>{e(s)}</option>)}
            </select>
          </label>
          <label className="a6-filter"><span>{t('Priority')}</span>
            <select data-testid="a6-alert-filter-priority" value={fPriority} onChange={(ev) => setFPriority(ev.target.value)}>
              <option value="">{t('All priorities')}</option>
              {(data?.alerts.priorities ?? DEFAULT_PRIORITIES).map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
          </label>
          <label className="a6-filter a6-filter-wide"><span>{t('Search')}</span>
            <input data-testid="a6-alert-search" placeholder={t('Title, summary, ID…')} value={fQuery} onChange={(ev) => setFQuery(ev.target.value)} />
          </label>
          <span className="muted rc-foot" data-testid="a6-alert-count">{t('{shown} of {total} alert(s)', { shown: filtered.length, total: allAlerts.length })}</span>
        </div>
        {allAlerts.length === 0
          ? <div className="empty-note" data-testid="a6-alerts-empty">{t('No alerts have been raised for this entity yet. Generate an impact assessment (Module 02), optionally run a scenario (Module 03), then use “Evaluate Alert Rules”.')}</div>
          : filtered.length === 0
            ? <div className="empty-note" data-testid="a6-alerts-no-match">{t('No alerts match the current filters.')}</div>
            : (
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-alerts-table">
                  <thead><tr><th>{t('Alert')}</th><th>{t('Severity')}</th><th>{t('Priority')}</th><th>{t('Urgency')}</th><th>{t('Status')}</th><th>{t('Impact level')}</th><th>{t('Exposure at risk')}</th><th>{t('Agent 5 risk score')}</th><th>{t('Escalation')}</th><th>{t('Created')}</th><th /></tr></thead>
                  <tbody>
                    {filtered.map((a) => (
                      <tr key={a.alert_id} data-testid={`a6-alert-row-${a.alert_id}`} className={`ep-click-table-row ${openAlertId === a.alert_id ? 'm04-row-active' : ''}`} onClick={() => openAlertFresh(a.alert_id)}>
                        <td>
                          <b>{t(a.title)}</b>
                          <div className="muted rc-foot">{a.alert_id} · {a.trigger_rules.map((r) => e(r.rule_type)).join(', ')}</div>
                        </td>
                        <td><LevelChip level={a.severity} /></td>
                        <td><PriorityChip priority={a.priority} label={a.priority_label} /></td>
                        <td><span className="rc-chip muted">{e(a.urgency)}</span></td>
                        <td><StatusChip status={a.status} /></td>
                        <td><LevelChip level={a.impact_level} /></td>
                        <td>{fmtMoney(a.exposure_at_risk, a.exposure_currency, { notRecorded: t('Not recorded') })}</td>
                        <td>{fmtNum(a.agent5_risk_score)}</td>
                        <td>{a.escalation_level > 0 ? <span className="rc-chip err">{t('Level {n}', { n: a.escalation_level })}</span> : a.escalation_required ? <span className="rc-chip warn">{t('Required')}</span> : <span className="muted">—</span>}</td>
                        <td>{fmtDateTime(a.created_at, language)}</td>
                        <td><button className="rc-btn" data-testid={`a6-alert-open-${a.alert_id}`} onClick={(ev) => { ev.stopPropagation(); openAlertFresh(a.alert_id) }}><BellRing size={12} /> {t('Open')}</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
      </Section>

        </>
      ) : (
        <ClusterIntelligencePanel entityId={entityId} tick={tick} onOpenCase={onOpenCase} onOpenAlert={(id) => openAlertFresh(id)} />
      )}

      {openAlertId && (
        <AlertDetailDrawer
          alertId={openAlertId}
          onClose={closeAlertDrawer}
          onChanged={reload}
          onSelectAlert={(id) => openRelatedAlert(id)}
          onOpenCase={onOpenCase ? (caseId) => { closeAlertDrawer(); onOpenCase(caseId) } : undefined}
          showSimilarAlerts
          previousAlertId={alertBackStack.length ? alertBackStack[alertBackStack.length - 1] : null}
          onBackToAlert={alertBackStack.length ? backToPreviousAlert : undefined}
        />
      )}
    </div>
  )
}
