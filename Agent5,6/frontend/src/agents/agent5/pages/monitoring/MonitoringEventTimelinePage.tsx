import { useEffect, useMemo, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { ChangeEntity, MonitorEvent, MonitorEvidence, MonitorRun, MonitorTarget } from '../../../../shared/types'
import { useTranslation } from '../../i18n/useTranslation'
import { dimName, fmt, ts } from '../change/helpers'
import { DIM_ORDER } from '../evidence/shared'
import { EvidenceStatusChip } from '../evidence/shared'
import { formatDateTime, isMonitoringDiscovered, monitoringMeta, targetName } from './shared'

interface TimelineData {
  targets: MonitorTarget[]
  events: MonitorEvent[]
  evidence: MonitorEvidence[]
  runs: MonitorRun[]
  entities: ChangeEntity[]
}

export default function MonitoringEventTimelinePage({ onOpenProvenance, onOpenRuns }: {
  onOpenProvenance?: (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => void
  onOpenRuns?: (runId?: string) => void
}) {
  const { t } = useTranslation()
  const [tick, setTick] = useState(0)
  const [data, setData] = useState<TimelineData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [entityFilter, setEntityFilter] = useState('')
  const [dimFilter, setDimFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [discoveryFilter, setDiscoveryFilter] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [sortOrder, setSortOrder] = useState<'desc' | 'asc'>('desc')

  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    Promise.all([api.monitorTargets(), api.monitorEvents(), api.monitorEvidence(), api.monitorRuns(), api.corporateEntities()])
      .then(([targets, events, evidence, runs, entities]) => {
        if (!cancelled) setData({ targets, events, evidence, runs, entities })
      })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : t('Could not load the corporate risk events')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tick, t])

  const targets = data?.targets ?? []
  const targetIds = useMemo(() => new Set(targets.map((x) => x.entity_id)), [targets])
  const evidenceByEvent = useMemo(() => {
    const m = new Map<string, MonitorEvidence[]>()
    for (const ev of data?.evidence ?? []) {
      const list = m.get(ev.event_id) ?? []
      list.push(ev)
      m.set(ev.event_id, list)
    }
    return m
  }, [data])
  const entitiesById = useMemo(() => new Map((data?.entities ?? []).map((e) => [e.entity_id, e])), [data])
  const runByEvent = useMemo(() => {
    const m = new Map<string, string>()
    for (const r of data?.runs ?? []) {
      const evs = Array.isArray(r.summary?.events) ? r.summary!.events : []
      for (const ev of evs) if (ev?.event_id) m.set(ev.event_id, r.run_id)
    }
    return m
  }, [data])

  // Agent 5 corporate risk events of monitored companies only (never a general event workspace).
  const monitoredEvents = useMemo(() => (data?.events ?? []).filter((e) => targetIds.has(e.entity_id)), [data, targetIds])
  const eventTypes = useMemo(() => [...new Set(monitoredEvents.map((e) => e.event_type))].sort(), [monitoredEvents])
  const statusOf = (e: MonitorEvent): string => {
    const evs = evidenceByEvent.get(e.event_id) ?? []
    return evs.length ? String(evs[0].verification_status ?? 'pending') : 'NOT_RECORDED'
  }

  const filtered = monitoredEvents.filter((e) => {
    const discovered = isMonitoringDiscovered(e.event_id)
    if (entityFilter && e.entity_id !== entityFilter) return false
    if (dimFilter && e.dimension_id !== dimFilter) return false
    if (typeFilter && e.event_type !== typeFilter) return false
    if (statusFilter && statusOf(e) !== statusFilter) return false
    if (discoveryFilter === 'monitoring' && !discovered) return false
    if (discoveryFilter === 'other' && discovered) return false
    const eventDay = String(e.event_time ?? '').slice(0, 10)
    if (fromDate && eventDay < fromDate) return false
    if (toDate && eventDay > toDate) return false
    return true
  }).sort((a, b) => {
    const da = new Date(a.event_time ?? 0).getTime()
    const db = new Date(b.event_time ?? 0).getTime()
    return sortOrder === 'asc' ? da - db : db - da
  })

  const resetFilters = () => {
    setEntityFilter(''); setDimFilter(''); setTypeFilter(''); setStatusFilter(''); setDiscoveryFilter(''); setFromDate(''); setToDate(''); setSortOrder('desc')
  }
  const openEvidence = (e: MonitorEvent) => {
    const ent = entitiesById.get(e.entity_id)
    const evs = evidenceByEvent.get(e.event_id) ?? []
    const evidenceId = evs[0]?.evidence_id ?? (e.evidence_ids ?? [])[0]
    onOpenProvenance?.({ entityId: e.entity_id, assessmentId: ent?.latest_snapshot_id ?? undefined, evidenceId: evidenceId || undefined })
  }

  return (
    <div className="corp-module m04-page" data-testid="m04-event-timeline">
      <div className="ep-page-head">
        <div>
          <h2>{t('Event Timeline')}</h2>
          <p>{t('Corporate risk events of monitored companies recorded by Agent 5 monitoring, with the recorded evidence verification status. Discovered events are not automatically verified evidence.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={() => setTick((x) => x + 1)} disabled={loading} title={t('Reload events')}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      {error && <div className="error-box">{error}</div>}

      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div>
            <h3>{t('Corporate risk events discovered by monitoring')} ({filtered.length} / {monitoredEvents.length})</h3>
            <p>{t('Monitored companies only. Event date is the reported event time; discovery time is when the monitoring pipeline collected the source document. A discovered event is not treated as verified evidence — the verification column shows the recorded evidence state.')}</p>
          </div>
          <button className="rc-btn" onClick={() => onOpenRuns?.()}>{t('Open Monitoring Runs →')}</button>
        </div>
        <div className="mon-form lc-filter-row m04-filters">
          <select value={entityFilter} onChange={(e) => setEntityFilter(e.target.value)} aria-label={t('Company')} data-testid="m04-ev-entity">
            <option value="">{t('All monitored companies')}</option>
            {targets.map((tg) => <option key={tg.entity_id} value={tg.entity_id}>{tg.company_name}</option>)}
          </select>
          <select value={dimFilter} onChange={(e) => setDimFilter(e.target.value)} aria-label={t('Risk dimension')} data-testid="m04-ev-dimension">
            <option value="">{t('All dimensions')}</option>
            {DIM_ORDER.map((k) => <option key={k} value={k}>{dimName(k)}</option>)}
          </select>
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} aria-label={t('Event type')} data-testid="m04-ev-type">
            <option value="">{t('All event types')}</option>
            {eventTypes.map((x) => <option key={x} value={x}>{x.replace(/_/g, ' ')}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label={t('Verification status')} data-testid="m04-ev-status">
            <option value="">{t('All verification statuses')}</option>
            <option value="verified">{t('Verified')}</option>
            <option value="partially_supported">{t('Partially Supported')}</option>
            <option value="pending">{t('Pending')}</option>
            <option value="contradicted">{t('Contradicted')}</option>
            <option value="NOT_RECORDED">{t('No evidence recorded')}</option>
          </select>
          <select value={discoveryFilter} onChange={(e) => setDiscoveryFilter(e.target.value)} aria-label={t('Discovery')} data-testid="m04-ev-discovery">
            <option value="">{t('All recorded events')}</option>
            <option value="monitoring">{t('Monitoring-discovered only')}</option>
            <option value="other">{t('Other recorded events')}</option>
          </select>
          <label className="m04-date-label">{t('Event date from')} <input type="date" value={fromDate} onChange={(e) => setFromDate(e.target.value)} data-testid="m04-ev-from" /></label>
          <label className="m04-date-label">{t('to')} <input type="date" value={toDate} onChange={(e) => setToDate(e.target.value)} data-testid="m04-ev-to" /></label>
          <select value={sortOrder} onChange={(e) => setSortOrder(e.target.value === 'asc' ? 'asc' : 'desc')} aria-label={t('Sort order')} data-testid="m04-ev-sort">
            <option value="desc">{t('Newest first')}</option>
            <option value="asc">{t('Oldest first')}</option>
          </select>
          <button className="rc-btn" onClick={resetFilters}>{t('Reset filters')}</button>
        </div>
      </section>

      <section className="panel module-panel rc-section">
        {loading && !data && <div className="empty-note">{t('Loading corporate risk events…')}</div>}
        {data && targets.length === 0 && <div className="empty-note">{t('No monitoring targets are defined yet, so there are no monitored companies to show events for.')}</div>}
        {data && targets.length > 0 && monitoredEvents.length === 0 && <div className="empty-note">{t('No corporate risk events have been recorded for monitored companies yet.')}</div>}
        {data && monitoredEvents.length > 0 && filtered.length === 0 && (
          <div className="empty-note">{t('No corporate risk events match the current filters.')} <button className="rc-link-btn" onClick={resetFilters}>{t('Reset filters')}</button></div>
        )}
        {data && filtered.length > 0 && (
          <div className="rc-table-wrap">
            <table className="rc-table" data-testid="m04-events-table">
              <thead>
                <tr>
                  <th>{t('Event')}</th><th>{t('Company / entity')}</th><th>{t('Event type')}</th><th>{t('Risk dimension')}</th>
                  <th>{t('Event date')}</th><th>{t('Discovery time')}</th><th>{t('Source')}</th><th>{t('Verification status')}</th>
                  <th>{t('Related assessment')}</th><th>{t('Run')}</th><th>{t('Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((e) => {
                  const meta = monitoringMeta(e)
                  const evs = evidenceByEvent.get(e.event_id) ?? []
                  const ent = entitiesById.get(e.entity_id)
                  const runId = runByEvent.get(e.event_id)
                  const discovered = isMonitoringDiscovered(e.event_id)
                  return (
                    <tr key={e.event_id} data-event-id={e.event_id}>
                      <td>
                        <b>{e.description ?? e.event_type.replace(/_/g, ' ')}</b><br />
                        <code>{e.event_id}</code>{' '}
                        {discovered ? <span className="rc-chip info">{t('Monitoring discovery')}</span> : <span className="rc-chip muted">{t('Other recorded event')}</span>}
                      </td>
                      <td>{targetName(e.entity_id, targets)}<br /><code>{e.entity_id}</code></td>
                      <td>{e.event_type.replace(/_/g, ' ')}</td>
                      <td>{e.dimension_id ? dimName(e.dimension_id) : '—'}</td>
                      <td>{ts(e.event_time)}{meta.reported_at && <><br /><small className="muted">{t('reported source time')}: {ts(meta.reported_at)}</small></>}</td>
                      <td>{meta.collected_at ? ts(meta.collected_at) : <span className="muted" title={t('Discovery time not recorded for this event')}>{t('Not recorded')}</span>}</td>
                      <td>
                        {meta.source_name || evs[0]?.provenance?.source_name ? (
                          <>
                            {meta.source_name ?? evs[0]?.provenance?.source_name}
                            {(meta.url ?? evs[0]?.source_url) && <><br /><a href={meta.url ?? evs[0]?.source_url ?? '#'} target="_blank" rel="noreferrer">{t('original source ↗')}</a></>}
                          </>
                        ) : (evs[0]?.source_url ? <a href={evs[0].source_url} target="_blank" rel="noreferrer">{t('original source ↗')}</a> : <span className="muted">{t('Not recorded')}</span>)}
                      </td>
                      <td>
                        {evs.length === 0 ? <span className="rc-chip muted">{t('No evidence recorded')}</span> : (
                          <>
                            <EvidenceStatusChip status={evs[0].verification_status} />
                            <br /><small className="muted">{evs.length} {t('evidence record(s)')}</small>
                          </>
                        )}
                      </td>
                      <td>
                        {ent?.latest_snapshot_id ? (
                          <>
                            <code>{ent.latest_snapshot_id}</code><br />
                            <small className="muted">{t('risk score')} {fmt(ent.latest_risk_score)} · {formatDateTime(ent.latest_created_at)}</small>
                            <br /><small className="muted">{t('latest assessment for this entity')}</small>
                          </>
                        ) : <span className="muted">{t('No assessment recorded')}</span>}
                      </td>
                      <td>{runId && onOpenRuns ? <button className="rc-link-btn" onClick={() => onOpenRuns(runId)}><code>{runId}</code></button> : <span className="muted">{t('Not recorded')}</span>}</td>
                      <td>
                        <button className="rc-btn primary" onClick={() => openEvidence(e)} disabled={!onOpenProvenance} data-testid={`m04-open-evidence-${e.event_id}`}>{t('Open evidence ↗')}</button>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
