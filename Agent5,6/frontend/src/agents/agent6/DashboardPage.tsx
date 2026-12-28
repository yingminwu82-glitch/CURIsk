import { useEffect, useMemo, useState } from 'react'
import { BellRing, RefreshCw } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type { A6Alert, A6AlertListResponse, A6Dashboard } from './types/agent6'
import AlertDetailDrawer from './AlertDetailDrawer'
import OperationsIntelligence from './OperationsIntelligence'
import { useA6 } from './i18n'
import {
  DataNatureChip, ErrorBox, fmtDateTime, fmtHours, fmtMoney, fmtNum, fmtPct, Kpi, LevelChip, Notice, PriorityChip, Section, StatusChip, useLoader,
} from './shared'

const STATUS_ORDER = ['NEW', 'ACKNOWLEDGED', 'INVESTIGATION_IN_PROGRESS', 'ACTION_REQUIRED', 'RESOLVED', 'CLOSED']
const PRIORITY_ORDER: Record<string, number> = { P1: 0, P2: 1, P3: 2, P4: 3 }

export default function DashboardPage({ entityId, tick, onOpenCase, onGoModule }: {
  entityId: string
  tick: number
  onOpenCase: (caseId: string) => void
  onGoModule: (moduleId: string) => void
}) {
  const { t, e, language } = useA6()
  const [scope, setScope] = useState<'all' | 'entity'>('all')
  const [openAlertId, setOpenAlertId] = useState<string | null>(null)
  const [opsRange, setOpsRange] = useState<{ range: string; start?: string; end?: string }>({ range: '30d' })

  useEffect(() => { setOpenAlertId(null) }, [entityId])
  useEffect(() => { setOpenAlertId(null) }, [scope])

  const scopeEntityId = scope === 'entity' ? entityId : undefined

  const { data, loading, error, reload } = useLoader<{ overview: A6Dashboard; alerts: A6AlertListResponse }>(
    async () => {
      const [overview, alerts] = await Promise.all([
        agent6Api.overview(scopeEntityId, { range: opsRange.range, startDate: opsRange.start, endDate: opsRange.end }),
        agent6Api.alerts(scope === 'entity' ? { entity_id: entityId, limit: 200 } : { limit: 200 }),
      ])
      return { overview, alerts }
    }, [entityId, tick, scope, opsRange.range, opsRange.start, opsRange.end])

  const ov = data?.overview ?? null
  const alerts = useMemo(() => {
    const items = [...(data?.alerts.items ?? [])]
    const openRank = (s: string) => (['RESOLVED', 'CLOSED'].includes(s) ? 1 : 0)
    return items.sort((a, b) => openRank(a.status) - openRank(b.status) || (PRIORITY_ORDER[a.priority] ?? 9) - (PRIORITY_ORDER[b.priority] ?? 9) || new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
  }, [data])

  const statuses = useMemo(() => {
    const keys = new Set<string>(STATUS_ORDER)
    for (const k of Object.keys(ov?.alerts.by_status ?? {})) keys.add(k)
    return [...keys]
  }, [ov])

  const scopeLabel = scope === 'all' ? t('all entities') : entityId

  return (
    <div className="corp-module a6-page" data-testid="a6-page-dashboard">
      <div className="ep-page-head">
        <div>
          <h2>{t('Alert Lifecycle & Impact Dashboard')}</h2>
          <p>{t('Alert inbox, lifecycle status, resolution records, overdue investigation tasks, response times, impact overview and exposure by priority / customer / industry. All metrics are computed from stored Agent 6 records or explicitly labelled DERIVED calculations — no fabricated KPIs.')}</p>
        </div>
        <div className="mon-actions">
          <div className="a6-seg" role="group" aria-label={t('Dashboard scope')}>
            <button type="button" className={`rc-btn ${scope === 'all' ? 'primary' : ''}`} data-testid="a6-dashboard-scope-all" onClick={() => setScope('all')}>{t('All entities')}</button>
            <button type="button" className={`rc-btn ${scope === 'entity' ? 'primary' : ''}`} data-testid="a6-dashboard-scope-entity" onClick={() => setScope('entity')}>{t('Selected entity')}</button>
          </div>
          <button className="rc-btn" onClick={reload} disabled={loading}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      {error && <ErrorBox message={error} />}
      {loading && !data && <div className="empty-note">{t('Loading impact dashboard…')}</div>}

      {ov && (
        <>
          <p className="muted rc-foot" data-testid="a6-dashboard-scope-label">{t('Scope: {scope} · generated {date} · {n} alert rule(s) configured', { scope: scopeLabel, date: fmtDateTime(ov.generated_at, language), n: ov.rules_total })}</p>

          {ov.operations && (
            <OperationsIntelligence
              ops={ov.operations}
              entityScopeId={scopeEntityId}
              range={opsRange.range}
              loading={loading}
              onSelectRange={(r) => setOpsRange({ range: r })}
              onApplyCustom={(start, end) => setOpsRange({ range: 'custom', start, end })}
              onOpenAlert={(id) => setOpenAlertId(id)}
            />
          )}

          {ov.empty && (
            <Notice tone="warn" testId="a6-dashboard-empty">
              {t('No Agent 6 alerts, impact assessments or investigation cases are recorded yet for {scope}. The counts below are computed from stored records and are zero — nothing is fabricated. Start with Module 02 — Banking Impact Assessment to generate an impact assessment, then evaluate alert rules in Module 04. Use “Seed HYPOTHETICAL demo” in the header to load clearly-labelled hypothetical demo entities.', { scope: scopeLabel })}
              <div className="mon-actions a6-actions-row">
                <button className="rc-btn" onClick={() => onGoModule('impact')}>{t('Open Module 02 — Banking Impact Assessment')}</button>
                <button className="rc-btn" onClick={() => onGoModule('prioritisation')}>{t('Open Module 04 — Risk Prioritisation')}</button>
              </div>
            </Notice>
          )}

          <div className="a6-kpi-grid a6-kpi-grid-4" data-testid="a6-dashboard-kpis">
            <Kpi testId="a6-dash-kpi-alerts-total" label={t('Alerts total')} value={ov.alerts.total} hint={t('{n} open', { n: ov.alerts.open })} onClick={() => onGoModule('prioritisation')} />
            <Kpi testId="a6-dash-kpi-alerts-open" label={t('Open alerts')} value={ov.alerts.open} hint={t('NEW / ACKNOWLEDGED / INVESTIGATION_IN_PROGRESS / ACTION_REQUIRED')} onClick={() => onGoModule('prioritisation')} />
            <Kpi testId="a6-dash-kpi-escalation" label={t('Escalation required')} value={ov.alerts.escalation_required} tone={ov.alerts.escalation_required ? 'err' : undefined} hint={t('DERIVED: CRITICAL > 24h, P1/P2 > 48h or overdue linked case')} />
            <Kpi testId="a6-dash-kpi-impacts" label={t('Impact assessments')} value={ov.impact.impact_assessments} hint={t('{n} entit(ies) with impact · {m} scenario(s)', { n: ov.impact.entities_with_impact, m: ov.impact.scenarios })} onClick={() => onGoModule('impact')} />
            <Kpi testId="a6-dash-kpi-ack-hours" label={t('Avg acknowledgement time')} value={fmtHours(ov.alerts.avg_acknowledgement_hours, language)} hint={t('DERIVED · {n} acknowledged alert(s)', { n: ov.alerts.acknowledged_count })} />
            <Kpi testId="a6-dash-kpi-res-hours" label={t('Avg resolution time')} value={fmtHours(ov.alerts.avg_resolution_hours, language)} hint={t('DERIVED · {n} resolved alert(s)', { n: ov.alerts.resolved_count })} />
            <Kpi testId="a6-dash-kpi-cases-open" label={t('Open investigation cases')} value={ov.investigations.open_cases} hint={t('{n} case(s) total · {m} completed', { n: ov.investigations.total_cases, m: ov.investigations.completed_cases })} onClick={() => onGoModule('cases')} />
            <Kpi testId="a6-dash-kpi-cases-overdue" label={t('Overdue investigation tasks')} value={ov.investigations.overdue_cases} tone={ov.investigations.overdue_cases ? 'err' : undefined} hint={t('DERIVED: due date passed and case still open')} onClick={() => onGoModule('cases')} />
          </div>

          <Section title={t('Alert Lifecycle')} testId="a6-dashboard-lifecycle"
            sub={t('Alert counts by lifecycle status from stored alerts. Response times are DERIVED from stored timestamps.')}>
            <div className="a6-status-tiles">
              {statuses.map((s) => (
                <div key={s} className={`a6-status-tile ${s === 'NEW' ? 'is-new' : ''}`} data-testid={`a6-status-tile-${s}`}>
                  <StatusChip status={s} />
                  <b data-testid={`a6-status-count-${s}`}>{ov.alerts.by_status[s] ?? 0}</b>
                </div>
              ))}
            </div>
            <div className="a6-two-col">
              <div>
                <b className="a6-block-title">{t('Open alerts by severity')}</b>
                <div className="a6-chip-row" data-testid="a6-open-by-severity">
                  {Object.entries(ov.alerts.open_by_severity).map(([k, v]) => (
                    <span key={k} className="a6-count-chip"><LevelChip level={k} /> <b>{v}</b></span>
                  ))}
                </div>
              </div>
              <div>
                <b className="a6-block-title">{t('Open alerts by priority (Agent 6 independent priority)')}</b>
                <div className="a6-chip-row" data-testid="a6-open-by-priority">
                  {Object.entries(ov.alerts.open_by_priority).map(([k, v]) => (
                    <span key={k} className="a6-count-chip"><PriorityChip priority={k} /> <b>{v}</b></span>
                  ))}
                </div>
              </div>
            </div>
            <p className="muted rc-foot">{t(ov.alerts.response_time_basis)}</p>
          </Section>

          <Section title={t('Alert Inbox ({n})', { n: alerts.length })} testId="a6-dashboard-inbox"
            sub={t('All alerts for this scope, open alerts first, ordered by Agent 6 priority then recency. Click an alert to open the detail with lifecycle actions.')}
            actions={<button className="rc-btn" onClick={() => onGoModule('prioritisation')}>{t('Open Module 04 — Prioritisation →')}</button>}>
            {alerts.length === 0
              ? <div className="empty-note" data-testid="a6-inbox-empty">{t('No alerts are recorded for {scope}.', { scope: scopeLabel })}</div>
              : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-inbox-table">
                    <thead><tr><th>{t('Alert')}</th><th>{t('Entity')}</th><th>{t('Severity')}</th><th>{t('Priority')}</th><th>{t('Status')}</th><th>{t('Impact level')}</th><th>{t('Exposure at risk')}</th><th>{t('Created')}</th><th /></tr></thead>
                    <tbody>
                      {alerts.map((a: A6Alert) => (
                        <tr key={a.alert_id} data-testid={`a6-inbox-row-${a.alert_id}`} className={`ep-click-table-row ${openAlertId === a.alert_id ? 'm04-row-active' : ''}`} onClick={() => setOpenAlertId(a.alert_id)}>
                          <td><b>{t(a.title)}</b><div className="muted rc-foot">{a.alert_id}</div></td>
                          <td>{a.entity_label}<div className="muted rc-foot"><code>{a.entity_id}</code></div></td>
                          <td><LevelChip level={a.severity} /></td>
                          <td><PriorityChip priority={a.priority} label={a.priority_label} /></td>
                          <td><StatusChip status={a.status} /></td>
                          <td><LevelChip level={a.impact_level} /></td>
                          <td>{fmtMoney(a.exposure_at_risk, a.exposure_currency, { notRecorded: t('Not recorded') })}</td>
                          <td>{fmtDateTime(a.created_at, language)}</td>
                          <td><button className="rc-btn" data-testid={`a6-inbox-open-${a.alert_id}`} onClick={(ev) => { ev.stopPropagation(); setOpenAlertId(a.alert_id) }}><BellRing size={12} /> {t('Open')}</button></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
          </Section>

          <div className="a6-two-col">
            <Section title={t('Resolution Records ({n})', { n: ov.alerts.resolution_records.length })} testId="a6-resolution-records"
              sub={t('Resolved and closed alerts with their recorded resolution summary, outcome, actor and DERIVED resolution time.')}>
              {ov.alerts.resolution_records.length === 0
                ? <p className="muted" data-testid="a6-resolution-empty">{t('No resolved or closed alerts recorded for {scope}.', { scope: scopeLabel })}</p>
                : (
                  <div className="rc-table-wrap">
                    <table className="rc-table" data-testid="a6-resolution-table">
                      <thead><tr><th>{t('Alert')}</th><th>{t('Entity')}</th><th>{t('Severity / priority')}</th><th>{t('Status')}</th><th>{t('Outcome')}</th><th>{t('Resolution summary')}</th><th>{t('Resolved by')}</th><th>{t('Resolved at')}</th><th>{t('Hours')}</th><th>{t('Reopened')}</th></tr></thead>
                      <tbody>
                        {ov.alerts.resolution_records.map((r) => (
                          <tr key={r.alert_id} data-testid={`a6-resolution-row-${r.alert_id}`}>
                            <td><b>{t(r.title)}</b><div className="muted rc-foot">{r.alert_id}</div></td>
                            <td>{r.entity_label}</td>
                            <td><LevelChip level={r.severity} /> <PriorityChip priority={r.priority} /></td>
                            <td><StatusChip status={r.status} /></td>
                            <td>{r.resolution_outcome ? e(r.resolution_outcome) : '—'}</td>
                            <td>{r.resolution_summary ?? '—'}</td>
                            <td>{r.resolved_by ?? '—'}{r.closed_by ? <div className="muted rc-foot">{t('closed by {name} {date}', { name: r.closed_by, date: fmtDateTime(r.closed_at, language) })}</div> : null}</td>
                            <td>{fmtDateTime(r.resolved_at, language)}</td>
                            <td>{r.resolution_hours === null ? '—' : fmtHours(r.resolution_hours, language)}</td>
                            <td>{r.reopened_count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
            </Section>

            <Section title={t('Investigation Status')} testId="a6-investigation-status"
              sub={t('Investigation case counts and overdue tasks (DERIVED: due date passed while case is open).')}>
              <div className="a6-status-tiles">
                {Object.entries(ov.investigations.status_counts).map(([k, v]) => (
                  <div key={k} className="a6-status-tile"><StatusChip status={k} /><b data-testid={`a6-case-status-count-${k}`}>{v}</b></div>
                ))}
              </div>
              <p className="muted rc-foot">{t(ov.investigations.completion_time_basis)} {ov.investigations.avg_completion_hours === null ? '' : t('Average completion: {time}.', { time: fmtHours(ov.investigations.avg_completion_hours, language) })}</p>
              <b className="a6-block-title">{t('Overdue investigation tasks ({n})', { n: ov.investigations.overdue_tasks.length })}</b>
              {ov.investigations.overdue_tasks.length === 0
                ? <p className="muted" data-testid="a6-overdue-empty">{t('No overdue investigation tasks.')}</p>
                : (
                  <div className="rc-table-wrap">
                    <table className="rc-table" data-testid="a6-overdue-tasks">
                      <thead><tr><th>{t('Case')}</th><th>{t('Entity')}</th><th>{t('Priority')}</th><th>{t('Assigned to')}</th><th>{t('Due date')}</th><th>{t('Days overdue')}</th><th /></tr></thead>
                      <tbody>
                        {ov.investigations.overdue_tasks.map((tk) => (
                          <tr key={tk.case_id} data-testid={`a6-overdue-row-${tk.case_id}`}>
                            <td><b>{t(tk.title)}</b><div className="muted rc-foot">{tk.case_id} · {t('alert {id}', { id: tk.alert_id })} · {e(tk.status)}</div></td>
                            <td>{tk.entity_label}</td>
                            <td><PriorityChip priority={tk.priority} /></td>
                            <td>{tk.assigned_to ?? t('Unassigned')}</td>
                            <td>{tk.due_date ?? '—'}</td>
                            <td><span className="rc-chip err">{t('{n} day(s)', { n: tk.days_overdue ?? '—' })}</span></td>
                            <td><button className="rc-btn" data-testid={`a6-overdue-open-${tk.case_id}`} onClick={() => onOpenCase(tk.case_id)}>{t('Open case')}</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
            </Section>
          </div>

          <Section title={t('Exposure Overview — by Priority, Customer and Industry')} testId="a6-dashboard-exposure"
            sub={t(ov.exposure.basis)}>
            <b className="a6-block-title">{t('Exposure by priority (open alerts)')}</b>
            {ov.exposure.by_priority.length === 0
              ? <p className="muted" data-testid="a6-exposure-priority-empty">{t('No open alerts for {scope}.', { scope: scopeLabel })}</p>
              : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-exposure-priority">
                    <thead><tr><th>{t('Priority')}</th><th>{t('Open alerts')}</th><th>{t('Alerts with exposure')}</th><th>{t('Alerts without exposure')}</th><th>{t('Customers assigned')}</th><th>{t('Currency')}</th><th>{t('Exposure at risk (DERIVED, counted once per customer)')}</th></tr></thead>
                    <tbody>
                      {ov.exposure.by_priority.map((r, i) => (
                        <tr key={`${r.priority}-${r.currency ?? 'none'}-${i}`} data-testid={`a6-exposure-priority-${r.priority}`}>
                          <td><PriorityChip priority={r.priority} label={r.priority_label} /></td>
                          <td>{r.open_alerts}</td><td>{r.alerts_with_exposure}</td><td>{r.alerts_without_exposure}</td>
                          <td>{r.customers_assigned}</td><td>{r.currency ?? '—'}</td>
                          <td>{r.exposure_at_risk === null ? <span className="muted">{t('Not recorded')}</span> : <b>{fmtMoney(r.exposure_at_risk, r.currency)}</b>}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

            <b className="a6-block-title">{t('Exposure by customer')}</b>
            {ov.exposure.by_customer.length === 0
              ? <p className="muted" data-testid="a6-exposure-customer-empty">{t('No recorded banking relationship / exposure data and no open alerts for {scope}.', { scope: scopeLabel })}</p>
              : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-exposure-customer">
                    <thead><tr><th>{t('Customer')}</th><th>{t('Data nature')}</th><th>{t('Industry')}</th><th>{t('Currency')}</th><th>{t('Open alerts')}</th><th>{t('Exposure at risk (DERIVED)')}</th><th>{t('Actual outstanding exposure (RECORDED)')}</th><th>{t('Exposure completeness')}</th></tr></thead>
                    <tbody>
                      {ov.exposure.by_customer.map((r) => (
                        <tr key={r.entity_id} data-testid={`a6-exposure-customer-${r.entity_id}`}>
                          <td><b>{r.customer_name}</b><div className="muted rc-foot"><code>{r.entity_id}</code></div></td>
                          <td><DataNatureChip nature={r.data_nature} /></td>
                          <td>{r.industry ?? <span className="muted">{t('Unclassified — not recorded')}</span>}</td>
                          <td>{r.currency ?? '—'}</td>
                          <td>{r.open_alerts}{r.alerts_without_exposure > 0 ? <div className="muted rc-foot">{t('{n} without exposure at risk', { n: r.alerts_without_exposure })}</div> : null}</td>
                          <td>{r.exposure_at_risk === null ? <span className="muted">{t('Not recorded')}</span> : <b>{fmtMoney(r.exposure_at_risk, r.currency)}</b>}</td>
                          <td>{r.actual_outstanding_exposure === null ? <span className="muted">{t('Not recorded')}</span> : fmtMoney(r.actual_outstanding_exposure, r.currency)}</td>
                          <td>{r.exposure_completeness_score === null ? '—' : fmtPct(r.exposure_completeness_score, 0)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

            <b className="a6-block-title">{t('Exposure by industry')}</b>
            {ov.exposure.by_industry.length === 0
              ? <p className="muted" data-testid="a6-exposure-industry-empty">{t('No industry exposure to aggregate for {scope}.', { scope: scopeLabel })}</p>
              : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid="a6-exposure-industry">
                    <thead><tr><th>{t('Industry')}</th><th>{t('Currency')}</th><th>{t('Customers')}</th><th>{t('Open alerts')}</th><th>{t('Actual outstanding exposure')}</th><th>{t('Exposure at risk (DERIVED)')}</th></tr></thead>
                    <tbody>
                      {ov.exposure.by_industry.map((r, i) => (
                        <tr key={`${r.industry}-${r.currency ?? 'none'}-${i}`} data-industry={r.industry}>
                          <td>{r.industry}<div className="muted rc-foot">{t(r.industry_basis)}</div></td>
                          <td>{r.currency ?? '—'}</td><td>{r.customers}</td><td>{r.open_alerts}</td>
                          <td>{r.actual_outstanding_exposure === null ? <span className="muted">{t('Not recorded')}</span> : fmtMoney(r.actual_outstanding_exposure, r.currency)}</td>
                          <td>{r.exposure_at_risk === null ? <span className="muted">{t('Not recorded')}</span> : fmtMoney(r.exposure_at_risk, r.currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
          </Section>

          <div className="a6-two-col">
            <Section title={t('Impact Overview')} testId="a6-dashboard-impact"
              actions={<button className="rc-btn" onClick={() => onGoModule('impact')}>{t('Open Impact Assessment →')}</button>}>
              <div className="a6-chip-row" data-testid="a6-impact-by-level">
                {Object.entries(ov.impact.latest_by_level).map(([k, v]) => (
                  <span key={k} className="a6-count-chip"><LevelChip level={k} /> <b>{v}</b></span>
                ))}
              </div>
              <p className="muted rc-foot">{t('Latest impact level per entity: {n} entit(ies) with impact assessment · {m} assessment(s) recorded · {k} scenario(s).', { n: ov.impact.entities_with_impact, m: ov.impact.impact_assessments, k: ov.impact.scenarios })}</p>
            </Section>

            <Section title={t('Recent Lifecycle Events ({n})', { n: ov.recent_events.length })} testId="a6-recent-events">
              {ov.recent_events.length === 0
                ? <p className="muted" data-testid="a6-recent-events-empty">{t('No alert lifecycle events recorded for {scope}.', { scope: scopeLabel })}</p>
                : (
                  <ol className="a6-timeline" data-testid="a6-recent-events-list">
                    {ov.recent_events.map((ev) => (
                      <li key={ev.event_id}>
                        <div>
                          <b>{e(ev.event_type)}</b>{ev.from_status || ev.to_status ? <span className="muted"> · {ev.from_status ? e(ev.from_status) : '—'} → {ev.to_status ? e(ev.to_status) : '—'}</span> : null}
                          <div className="muted rc-foot">{fmtDateTime(ev.created_at, language)} · {ev.entity_label ?? ev.entity_id} · {ev.alert_id}{ev.actor ? ` · ${ev.actor}` : ''}{ev.note ? ` · ${t(ev.note)}` : ''}</div>
                        </div>
                      </li>
                    ))}
                  </ol>
                )}
            </Section>
          </div>

          <p className="muted rc-foot" data-testid="a6-dashboard-basis">{t(ov.data_basis)} {t('Status counts: {n} alert(s) in scope.', { n: fmtNum(ov.alerts.total, 0) })}</p>
        </>
      )}

      {openAlertId && (
        <AlertDetailDrawer alertId={openAlertId} onClose={() => setOpenAlertId(null)} onChanged={reload} onSelectAlert={(id) => setOpenAlertId(id)} onOpenCase={onOpenCase} />
      )}
    </div>
  )
}
