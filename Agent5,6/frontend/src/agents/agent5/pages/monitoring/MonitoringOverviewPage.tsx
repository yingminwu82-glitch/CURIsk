import { useEffect, useMemo, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { ChangeEntity, MonitorEvent, MonitorEvidence, MonitorFeed, MonitorRun, MonitorTarget } from '../../../../shared/types'
import { useTranslation } from '../../i18n/useTranslation'
import { dimName, fmt } from '../change/helpers'
import { EvidenceStatusChip } from '../evidence/shared'
import {
  buildMonitoringExceptions, formatDateTime, isMonitoringDiscovered, KpiCard, monitoringMeta, RunStatusBadge,
  runAssessmentRecorded, runDuration, runSourcesSummary, runSummary, targetName,
} from './shared'

interface OverviewData {
  targets: MonitorTarget[]
  runs: MonitorRun[]
  feeds: MonitorFeed[]
  events: MonitorEvent[]
  evidence: MonitorEvidence[]
  entities: ChangeEntity[]
}

export default function MonitoringOverviewPage({ onOpenRuns, onOpenEvents, onOpenAlerts }: {
  onOpenRuns: (runId?: string) => void
  onOpenEvents: () => void
  onOpenAlerts: () => void
}) {
  const { t } = useTranslation()
  const [tick, setTick] = useState(0)
  const [data, setData] = useState<OverviewData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    Promise.all([api.monitorTargets(), api.monitorRuns(), api.monitorFeeds(), api.monitorEvents(), api.monitorEvidence(), api.corporateEntities()])
      .then(([targets, runs, feeds, events, evidence, entities]) => {
        if (!cancelled) setData({ targets, runs, feeds, events, evidence, entities })
      })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : t('Could not load monitoring overview data')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tick, t])

  const targets = data?.targets ?? []
  const runs = data?.runs ?? []
  const feeds = data?.feeds ?? []
  const targetIds = useMemo(() => new Set(targets.map((x) => x.entity_id)), [targets])
  const monitoredEvents = useMemo(() => (data?.events ?? []).filter((e) => targetIds.has(e.entity_id)), [data, targetIds])
  const discoveredEvents = useMemo(() => monitoredEvents.filter((e) => isMonitoringDiscovered(e.event_id)), [monitoredEvents])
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

  const latestRun = runs[0] ?? null
  const latestSuccess = runs.find((r) => r.status === 'completed') ?? null
  const failedRuns = runs.filter((r) => r.status === 'failed')
  const partialRuns = runs.filter((r) => r.status === 'partial')
  const assessmentsRecorded = runs.filter((r) => runAssessmentRecorded(r)).length
  const activeTargets = targets.filter((tg) => runs.some((r) => r.entity_id === tg.entity_id && (r.status === 'completed' || r.status === 'partial'))).length
  const exceptions = useMemo(() => buildMonitoringExceptions(runs, feeds, targets, t), [runs, feeds, targets, t])
  const recentEvents = [...discoveredEvents].sort((a, b) => new Date(monitoringMeta(b).collected_at ?? b.event_time ?? 0).getTime() - new Date(monitoringMeta(a).collected_at ?? a.event_time ?? 0).getTime()).slice(0, 5)
  const recentRuns = runs.slice(0, 5)

  const scrollToTargets = () => document.getElementById('m04-targets')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  const lrSummary = latestRun ? runSummary(latestRun) : null
  const lrSources = latestRun ? runSourcesSummary(latestRun) : null

  return (
    <div className="corp-module m04-page" data-testid="m04-overview">
      <div className="ep-page-head">
        <div>
          <h2>{t('Autonomous Corporate Monitoring')}</h2>
          <p>{t('Agent 5 corporate monitoring activity: monitored companies, monitoring runs, discovered corporate risk events and the assessment recorded by each run.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={() => setTick((x) => x + 1)} disabled={loading} title={t('Reload monitoring overview')}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      {error && <div className="error-box">{error}</div>}

      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div>
            <h3>{t('Monitoring Overview')}</h3>
            <p>{t('All values are read from Agent 5 monitoring records (targets, runs, feeds, discovered events) and Agent 5 assessment snapshots. Missing data is shown as unavailable — never fabricated.')}</p>
          </div>
          {data && (
            <span className="lc-chips">
              <span className="rc-chip info">{t('Targets')} {targets.length}</span>
              <span className="rc-chip muted">{t('Runs returned by API')} {runs.length}</span>
              <span className="rc-chip ok">{t('Sources ok')} {feeds.filter((f) => f.enabled && f.last_status === 'ok').length}</span>
            </span>
          )}
        </div>
        {loading && !data && <div className="empty-note">{t('Loading monitoring overview…')}</div>}
        {data && (
          <div className="m04-kpi-grid">
            <KpiCard testId="m04-kpi-targets" label={t('Monitored companies')} value={targets.length} hint={t('Agent 5 monitoring targets')} onClick={scrollToTargets} />
            <KpiCard testId="m04-kpi-active-targets" label={t('Active monitoring targets')} value={activeTargets} hint={t('Targets with at least one processed run')} onClick={() => onOpenRuns()} />
            <KpiCard testId="m04-kpi-runs" label={t('Total monitoring runs')} value={runs.length} hint={t('Recorded in the monitoring run history (most recent 50)')} onClick={() => onOpenRuns()} />
            <KpiCard testId="m04-kpi-latest-success" label={t('Latest successful run')} value={latestSuccess ? formatDateTime(latestSuccess.finished_at ?? latestSuccess.started_at) : t('None')} hint={latestSuccess ? `${latestSuccess.run_id} · ${targetName(latestSuccess.entity_id, targets)}` : t('No successful run recorded')} onClick={() => onOpenRuns(latestSuccess?.run_id)} />
            <KpiCard testId="m04-kpi-failed" label={t('Failed runs')} value={failedRuns.length} tone={failedRuns.length ? 'up' : undefined} hint={failedRuns.length ? t('Open monitoring exceptions to review') : t('No failed runs recorded')} onClick={onOpenAlerts} />
            <KpiCard testId="m04-kpi-events" label={t('Corporate risk events discovered')} value={discoveredEvents.length} hint={t('Events recorded by monitoring for monitored companies')} onClick={onOpenEvents} />
            <KpiCard testId="m04-kpi-assessments" label={t('Assessments generated')} value={assessmentsRecorded} hint={t('Runs whose summary records an assessment result')} onClick={() => onOpenRuns()} />
            <KpiCard testId="m04-kpi-exceptions" label={t('Monitoring exceptions')} value={exceptions.length} tone={exceptions.length ? 'up' : undefined} hint={exceptions.length ? t('Failed runs, source errors or unavailable sources') : t('No monitoring execution exceptions recorded')} onClick={onOpenAlerts} />
          </div>
        )}
        {data && partialRuns.length > 0 && (
          <p className="muted rc-foot">{t('Partially completed runs')}: {partialRuns.length} · {t('Evidence records created by monitoring')}: {data.evidence.filter((e) => isMonitoringDiscovered(e.event_id)).length}</p>
        )}
      </section>

      {data && (
        <>
          <section className="panel module-panel rc-section" id="m04-targets" data-testid="m04-targets">
            <div className="panel-head">
              <div><h3>{t('Monitoring targets')} ({targets.length})</h3><p>{t('Companies monitored by Agent 5. Target management (create / remove / run) stays in the monitoring pipeline; this view is read-only.')}</p></div>
              <button className="rc-btn" onClick={() => onOpenRuns()}>{t('Open Monitoring Runs →')}</button>
            </div>
            {targets.length === 0 ? <div className="empty-note">{t('No monitoring targets are defined yet.')}</div> : (
              <div className="rc-table-wrap">
                <table className="rc-table ep-click-table" data-testid="m04-targets-table">
                  <thead><tr><th>{t('Company')}</th><th>{t('Entity ID')}</th><th>{t('Aliases')}</th><th>{t('Keywords')}</th><th>{t('Runs')}</th><th>{t('Latest run')}</th><th>{t('Discovered events')}</th><th>{t('Latest Agent 5 assessment')}</th></tr></thead>
                  <tbody>
                    {targets.map((tg) => {
                      const entityRuns = runs.filter((r) => r.entity_id === tg.entity_id)
                      const last = entityRuns[0] ?? null
                      const evCount = discoveredEvents.filter((e) => e.entity_id === tg.entity_id).length
                      const ent = entitiesById.get(tg.entity_id)
                      return (
                        <tr key={tg.entity_id} onClick={() => onOpenRuns(last?.run_id)}>
                          <td><b>{tg.company_name}</b>{tg.industry ? <><br /><small className="muted">{tg.industry}</small></> : null}</td>
                          <td><code>{tg.entity_id}</code></td>
                          <td>{(tg.aliases ?? []).length ? tg.aliases.join(', ') : '—'}</td>
                          <td>{(tg.keywords ?? []).length ? tg.keywords.join(', ') : '—'}</td>
                          <td><b>{entityRuns.length}</b></td>
                          <td>{last ? <><RunStatusBadge status={last.status} /><br /><small className="muted">{formatDateTime(last.finished_at ?? last.started_at)}</small></> : <span className="muted">{t('No run recorded')}</span>}</td>
                          <td>{evCount}</td>
                          <td>
                            {ent?.latest_snapshot_id ? (
                              <>
                                <code>{ent.latest_snapshot_id}</code><br />
                                <small className="muted">{t('risk score')} {fmt(ent.latest_risk_score)} · {formatDateTime(ent.latest_created_at)} · {ent.snapshot_count} {t('snapshot(s)')}</small>
                              </>
                            ) : <span className="muted">{t('No assessment recorded')}</span>}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="panel module-panel rc-section" data-testid="m04-latest-run">
            <div className="panel-head">
              <div><h3>{t('Latest monitoring run')}</h3><p>{t('Execution facts recorded by the monitoring pipeline in the run record.')}</p></div>
              {latestRun && <button className="rc-btn primary" onClick={() => onOpenRuns(latestRun.run_id)}>{t('Open run detail →')}</button>}
            </div>
            {!latestRun ? <div className="empty-note">{t('No monitoring runs recorded yet. Runs are created only by actual monitoring executions; no run history is fabricated.')}</div> : (
              <>
                <div className="ops-kv-grid">
                  <div className="ep-kv"><span>{t('Run ID')}</span><b><code>{latestRun.run_id}</code></b></div>
                  <div className="ep-kv"><span>{t('Monitoring target')}</span><b>{targetName(latestRun.entity_id, targets)} · <code>{latestRun.entity_id}</code></b></div>
                  <div className="ep-kv"><span>{t('Status')}</span><b><RunStatusBadge status={latestRun.status} /></b></div>
                  <div className="ep-kv"><span>{t('Started At')}</span><b>{formatDateTime(latestRun.started_at)}</b></div>
                  <div className="ep-kv"><span>{t('Completed At')}</span><b>{formatDateTime(latestRun.finished_at)}</b></div>
                  <div className="ep-kv"><span>{t('Duration')}</span><b>{runDuration(latestRun.started_at, latestRun.finished_at) ?? '—'}</b></div>
                  <div className="ep-kv"><span>{t('Sources checked')}</span><b>{lrSources ? `${lrSources.ok} / ${lrSources.total} ${t('ok')}${lrSources.errors ? ` · ${lrSources.errors} ${t('error(s)')}` : ''}` : t('Not recorded')}</b></div>
                  <div className="ep-kv"><span>{t('Documents fetched / matched')}</span><b>{typeof lrSummary?.documents_fetched === 'number' ? lrSummary.documents_fetched : '—'} / {typeof lrSummary?.documents_matched === 'number' ? lrSummary.documents_matched : '—'}</b></div>
                  <div className="ep-kv"><span>{t('Events discovered')}</span><b>{typeof lrSummary?.events_created === 'number' ? lrSummary.events_created : t('Not recorded')}</b></div>
                  <div className="ep-kv"><span>{t('Assessment recorded in run')}</span><b>{runAssessmentRecorded(latestRun) ? `${t('risk score')} ${fmt(lrSummary?.risk_score)} · ${lrSummary?.completeness ?? '—'}` : t('Not recorded')}</b></div>
                </div>
                {!runAssessmentRecorded(latestRun) && <div className="rc-notice warn">{t('This run record does not contain a recorded assessment result.')}</div>}
              </>
            )}
          </section>

          <div className="m04-two-col">
            <section className="panel module-panel rc-section" data-testid="m04-recent-runs">
              <div className="panel-head">
                <div><h3>{t('Recent monitoring runs')} ({recentRuns.length})</h3><p>{t('Latest executions of Agent 5 corporate monitoring.')}</p></div>
                <button className="rc-btn" onClick={() => onOpenRuns()}>{t('All runs →')}</button>
              </div>
              {recentRuns.length === 0 ? <div className="empty-note">{t('No monitoring runs recorded yet.')}</div> : (
                <div className="rc-table-wrap">
                  <table className="rc-table ep-click-table">
                    <thead><tr><th>{t('Run ID')}</th><th>{t('Monitoring target')}</th><th>{t('Status')}</th><th>{t('Completed At')}</th><th>{t('Events')}</th><th>{t('Assessment')}</th></tr></thead>
                    <tbody>
                      {recentRuns.map((r) => {
                        const s = runSummary(r)
                        return (
                          <tr key={r.run_id} onClick={() => onOpenRuns(r.run_id)}>
                            <td><code>{r.run_id}</code></td>
                            <td>{targetName(r.entity_id, targets)}</td>
                            <td><RunStatusBadge status={r.status} /></td>
                            <td>{formatDateTime(r.finished_at ?? r.started_at)}</td>
                            <td>{typeof s.events_created === 'number' ? s.events_created : '—'}</td>
                            <td>{runAssessmentRecorded(r) ? `${t('risk score')} ${fmt(s.risk_score)}` : <span className="muted">{t('Not recorded')}</span>}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>

            <section className="panel module-panel rc-section" data-testid="m04-recent-events">
              <div className="panel-head">
                <div><h3>{t('Recent discovered events')} ({recentEvents.length})</h3><p>{t('Corporate risk events discovered by monitoring (recorded verification status shown).')}</p></div>
                <button className="rc-btn" onClick={onOpenEvents}>{t('Open Event Timeline →')}</button>
              </div>
              {recentEvents.length === 0 ? <div className="empty-note">{t('No corporate risk events discovered by monitoring yet.')}</div> : (
                <div className="rc-table-wrap">
                  <table className="rc-table ep-click-table">
                    <thead><tr><th>{t('Event')}</th><th>{t('Company')}</th><th>{t('Event type')}</th><th>{t('Dimension')}</th><th>{t('Event date')}</th><th>{t('Verification')}</th><th>{t('Evidence')}</th></tr></thead>
                    <tbody>
                      {recentEvents.map((e) => {
                        const evs = evidenceByEvent.get(e.event_id) ?? []
                        const st = evs[0]?.verification_status ?? e.verification_status ?? 'pending'
                        return (
                          <tr key={e.event_id} onClick={onOpenEvents}>
                            <td><b>{e.description ?? e.event_type.replace(/_/g, ' ')}</b><br /><code>{e.event_id}</code></td>
                            <td>{targetName(e.entity_id, targets)}</td>
                            <td>{e.event_type.replace(/_/g, ' ')}</td>
                            <td>{e.dimension_id ? dimName(e.dimension_id, true) : '—'}</td>
                            <td>{formatDateTime(e.event_time)}</td>
                            <td><EvidenceStatusChip status={st} /></td>
                            <td>{evs.length || (e.evidence_ids ?? []).length || 0}</td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  )
}
