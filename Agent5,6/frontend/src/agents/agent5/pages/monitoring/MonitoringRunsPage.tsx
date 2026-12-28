import { useEffect, useMemo, useRef, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { ChangeEntity, MonitorEvent, MonitorRun, MonitorRunEvidence, MonitorRunSummary, MonitorTarget } from '../../../../shared/types'
import { useTranslation } from '../../i18n/useTranslation'
import { dimName, fmt, ts } from '../change/helpers'
import { EvidenceStatusChip } from '../evidence/shared'
import {
  formatDateTime, KpiCard, RunStatusBadge, runAssessmentRecorded, runDuration, runSourcesSummary, runSummary,
  runSummarySources, targetName,
} from './shared'

interface RunsData {
  runs: MonitorRun[]
  targets: MonitorTarget[]
  events: MonitorEvent[]
  entities: ChangeEntity[]
}

export default function MonitoringRunsPage({ focusRunId, onFocusRunConsumed, onOpenProvenance, onOpenEvents }: {
  focusRunId?: string | null
  onFocusRunConsumed?: () => void
  onOpenProvenance?: (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => void
  onOpenEvents?: () => void
}) {
  const { t } = useTranslation()
  const [tick, setTick] = useState(0)
  const [data, setData] = useState<RunsData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [selectedRunId, setSelectedRunId] = useState<string>(focusRunId ?? '')
  const detailRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    Promise.all([api.monitorRuns(), api.monitorTargets(), api.monitorEvents(), api.corporateEntities()])
      .then(([runs, targets, events, entities]) => {
        if (!cancelled) setData({ runs, targets, events, entities })
      })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : t('Could not load monitoring runs')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tick, t])

  useEffect(() => {
    if (!focusRunId) return
    setSelectedRunId(focusRunId)
    onFocusRunConsumed?.()
    const timer = window.setTimeout(() => detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 300)
    return () => window.clearTimeout(timer)
  }, [focusRunId, onFocusRunConsumed])

  const runs = useMemo(() => {
    const list = [...(data?.runs ?? [])]
    list.sort((a, b) => new Date(b.started_at ?? 0).getTime() - new Date(a.started_at ?? 0).getTime())
    return list
  }, [data])
  const targets = data?.targets ?? []
  const entitiesById = useMemo(() => new Map((data?.entities ?? []).map((e) => [e.entity_id, e])), [data])
  const eventById = useMemo(() => new Map((data?.events ?? []).map((e) => [e.event_id, e])), [data])

  const completedRuns = runs.filter((r) => r.status === 'completed')
  const partialRuns = runs.filter((r) => r.status === 'partial')
  const failedRuns = runs.filter((r) => r.status === 'failed')
  const eventsDiscovered = runs.reduce((n, r) => n + (typeof runSummary(r).events_created === 'number' ? Number(runSummary(r).events_created) : 0), 0)
  const assessmentsGenerated = runs.filter((r) => runAssessmentRecorded(r)).length
  const selectedRun = runs.find((r) => r.run_id === selectedRunId) ?? null

  const openRun = (runId: string) => {
    setSelectedRunId(runId)
    window.setTimeout(() => detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 80)
  }

  return (
    <div className="corp-module m04-page" data-testid="m04-monitoring-runs">
      <div className="ep-page-head">
        <div>
          <h2>{t('Monitoring Runs')}</h2>
          <p>{t('Execution history of Agent 5 corporate monitoring: every recorded run, its sources, the corporate risk events it discovered and the assessment result recorded in the run summary.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={() => setTick((x) => x + 1)} disabled={loading} title={t('Reload monitoring runs')}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      {error && <div className="error-box">{error}</div>}

      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div>
            <h3>{t('Monitoring Runs Overview')}</h3>
            <p>{t('Metrics are calculated only from recorded Agent 5 monitoring runs returned by the monitoring API (most recent 50). A run without a recorded assessment result is counted as such — nothing is assumed or fabricated.')}</p>
          </div>
          <span className="lc-chips">
            <span className="rc-chip info">{t('Runs')} {runs.length}</span>
            <span className="rc-chip ok">{t('Completed')} {completedRuns.length}</span>
            {partialRuns.length > 0 && <span className="rc-chip warn">{t('Partially Completed')} {partialRuns.length}</span>}
            <span className={`rc-chip ${failedRuns.length ? 'err' : 'muted'}`}>{t('Failed')} {failedRuns.length}</span>
          </span>
        </div>
        {loading && !data && <div className="empty-note">{t('Loading monitoring runs…')}</div>}
        {data && (
          <div className="m04-kpi-grid m04-kpi-grid-6">
            <KpiCard testId="m04-run-kpi-total" label={t('Total Runs')} value={runs.length} hint={t('Recorded monitoring executions')} />
            <KpiCard testId="m04-run-kpi-completed" label={t('Successful Runs')} value={completedRuns.length} hint={t('Run status completed (all enabled sources processed)')} />
            <KpiCard testId="m04-run-kpi-partial" label={t('Partially Completed')} value={partialRuns.length} hint={t('Run status partial (some sources failed)')} />
            <KpiCard testId="m04-run-kpi-failed" label={t('Failed Runs')} value={failedRuns.length} tone={failedRuns.length ? 'up' : undefined} hint={t('Run status failed (no enabled source processed)')} />
            <KpiCard testId="m04-run-kpi-events" label={t('Events Discovered')} value={eventsDiscovered} hint={t('Sum of events_created recorded in run summaries')} onClick={() => onOpenEvents?.()} />
            <KpiCard testId="m04-run-kpi-assessments" label={t('Assessments Generated')} value={assessmentsGenerated} hint={t('Runs whose summary records an assessment result')} />
          </div>
        )}
      </section>

      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t('Run History')} ({runs.length})</h3><p>{t('Newest runs first. Click a run to open its execution details.')}</p></div>
        </div>
        {loading && !data && <div className="empty-note">{t('Loading monitoring runs…')}</div>}
        {data && runs.length === 0 && (
          <div className="empty-note">{t('No monitoring runs recorded yet. Run history is created only by actual monitoring executions; no records are fabricated.')}</div>
        )}
        {data && runs.length > 0 && (
          <div className="rc-table-wrap">
            <table className="rc-table ep-click-table" data-testid="m04-runs-table">
              <thead>
                <tr>
                  <th>{t('Run ID')}</th><th>{t('Monitoring target / entity')}</th><th>{t('Started At')}</th><th>{t('Completed At')}</th><th>{t('Duration')}</th>
                  <th>{t('Execution status')}</th><th>{t('Sources checked')}</th><th>{t('Events discovered')}</th><th>{t('Assessment generated')}</th>
                  <th>{t('Associated assessment ID')}</th><th>{t('Actions')}</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => {
                  const s = runSummary(r)
                  const src = runSourcesSummary(r)
                  return (
                    <tr key={r.run_id} className={selectedRunId === r.run_id ? 'm04-row-active' : ''} onClick={() => openRun(r.run_id)} data-run-id={r.run_id}>
                      <td><code>{r.run_id}</code></td>
                      <td><b>{targetName(r.entity_id, targets)}</b><br /><code>{r.entity_id}</code></td>
                      <td>{formatDateTime(r.started_at)}</td>
                      <td>{formatDateTime(r.finished_at)}</td>
                      <td>{runDuration(r.started_at, r.finished_at) ?? '—'}</td>
                      <td><RunStatusBadge status={r.status} /></td>
                      <td>{src ? <>{src.ok} / {src.total} {t('ok')}{src.errors > 0 ? <> · <span className="rc-up">{src.errors} {t('error(s)')}</span></> : null}</> : <span className="muted">{t('Not recorded')}</span>}</td>
                      <td>{typeof s.events_created === 'number' ? s.events_created : <span className="muted">{t('Not recorded')}</span>}</td>
                      <td>{runAssessmentRecorded(r) ? <>{t('Yes')} · {t('risk score')} {fmt(s.risk_score)}</> : <span className="muted">{t('Not recorded')}</span>}</td>
                      <td><span className="muted" title={t('The monitoring pipeline stores the assessment result in the run summary but does not store the assessment snapshot ID.')}>{t('Not recorded in run record')}</span></td>
                      <td><button className="rc-btn primary" onClick={(e) => { e.stopPropagation(); openRun(r.run_id) }} data-testid={`m04-run-details-${r.run_id}`}>{t('Details →')}</button></td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div ref={detailRef}>
        {selectedRun && (
          <RunDetail run={selectedRun} targets={targets} entitiesById={entitiesById} eventById={eventById} onClose={() => setSelectedRunId('')} onOpenProvenance={onOpenProvenance} onOpenEvents={onOpenEvents} />
        )}
      </div>
    </div>
  )
}

function RunDetail({ run, targets, entitiesById, eventById, onClose, onOpenProvenance, onOpenEvents }: {
  run: MonitorRun
  targets: MonitorTarget[]
  entitiesById: Map<string, ChangeEntity>
  eventById: Map<string, MonitorEvent>
  onClose: () => void
  onOpenProvenance?: (intent: { entityId: string; assessmentId?: string; evidenceId?: string }) => void
  onOpenEvents?: () => void
}) {
  const { t } = useTranslation()
  const s = runSummary(run)
  const sources = runSummarySources(run)
  const src = runSourcesSummary(run)
  const events = Array.isArray(s.events) ? s.events : []
  const evidence = Array.isArray(s.evidence) ? (s.evidence as MonitorRunEvidence[]) : []
  const dimScores = Array.isArray((s as Partial<MonitorRunSummary>).dimension_scores) ? (s as Partial<MonitorRunSummary>).dimension_scores! : []
  const ec = (s as any).evidence_confidence as { confidence_score?: number; confidence_level?: string; verified_count?: number; unverified_count?: number; contradictory_count?: number } | null | undefined
  const ent = entitiesById.get(run.entity_id)
  const assessmentRecorded = runAssessmentRecorded(run)
  const sourceErrors = src?.errorItems ?? []
  const status = String(run.status ?? '').toLowerCase()

  const evidenceIdForEvent = (eventId: string): string | undefined => {
    const fromRun = evidence.find((x) => x.event_id === eventId)?.evidence_id
    if (fromRun) return fromRun
    const ev = eventById.get(eventId)
    return ev?.evidence_ids?.[0]
  }
  const openEvidenceForEvent = (eventId: string) => {
    onOpenProvenance?.({ entityId: run.entity_id, assessmentId: ent?.latest_snapshot_id ?? undefined, evidenceId: evidenceIdForEvent(eventId) })
  }

  return (
    <section className="panel module-panel rc-section m04-detail" data-testid="m04-run-detail">
      <div className="panel-head">
        <div>
          <h3>{t('Run detail')} · <code>{run.run_id}</code></h3>
          <p>{targetName(run.entity_id, targets)} · <code>{run.entity_id}</code> · <RunStatusBadge status={run.status} /></p>
        </div>
        <div className="mon-actions">
          {onOpenEvents && <button className="rc-btn" onClick={onOpenEvents}>{t('Open Event Timeline →')}</button>}
          <button className="rc-btn" onClick={onClose}>{t('Close detail')}</button>
        </div>
      </div>

      <h5 className="ep-h5">{t('Execution details')}</h5>
      <div className="ops-kv-grid">
        <div className="ep-kv"><span>{t('Run ID')}</span><b><code>{run.run_id}</code></b></div>
        <div className="ep-kv"><span>{t('Monitoring target')}</span><b>{targetName(run.entity_id, targets)}</b></div>
        <div className="ep-kv"><span>{t('Entity ID')}</span><b><code>{run.entity_id}</code></b></div>
        <div className="ep-kv"><span>{t('Execution status')}</span><b><RunStatusBadge status={run.status} /> <code>{run.status}</code></b></div>
        <div className="ep-kv"><span>{t('Started At')}</span><b>{formatDateTime(run.started_at)}{s.started_at ? ` · ${ts(s.started_at)}` : ''}</b></div>
        <div className="ep-kv"><span>{t('Completed At')}</span><b>{formatDateTime(run.finished_at)}{s.finished_at ? ` · ${ts(s.finished_at)}` : ''}</b></div>
        <div className="ep-kv"><span>{t('Duration')}</span><b>{runDuration(run.started_at, run.finished_at) ?? '—'}</b></div>
        <div className="ep-kv"><span>{t('Sources processed')}</span><b>{src ? `${src.ok} / ${src.total} ${t('ok')}${src.errors ? ` · ${src.errors} ${t('error(s)')}` : ''}` : t('Not recorded')}</b></div>
        <div className="ep-kv"><span>{t('Documents fetched / matched')}</span><b>{typeof s.documents_fetched === 'number' ? s.documents_fetched : '—'} / {typeof s.documents_matched === 'number' ? s.documents_matched : '—'}</b></div>
        <div className="ep-kv"><span>{t('Events discovered')}</span><b>{typeof s.events_created === 'number' ? s.events_created : t('Not recorded')}</b></div>
        <div className="ep-kv"><span>{t('Evidence records created')}</span><b>{typeof s.evidence_created === 'number' ? s.evidence_created : t('Not recorded')}</b></div>
        <div className="ep-kv"><span>{t('Assessment recorded in run')}</span><b>{assessmentRecorded ? `${t('Yes')} · ${t('risk score')} ${fmt(s.risk_score)} · ${s.completeness ?? '—'}` : t('Not recorded')}</b></div>
      </div>

      <h5 className="ep-h5">{t('Related monitoring target')}</h5>
      {(() => {
        const tg = targets.find((x) => x.entity_id === run.entity_id)
        if (!tg) return <p className="muted ep-small">{t('The monitoring target for this entity is no longer defined.')}</p>
        return (
          <div className="ops-kv-grid">
            <div className="ep-kv"><span>{t('Company')}</span><b>{tg.company_name}</b></div>
            <div className="ep-kv"><span>{t('Aliases')}</span><b>{(tg.aliases ?? []).length ? tg.aliases.join(', ') : '—'}</b></div>
            <div className="ep-kv"><span>{t('Keywords')}</span><b>{(tg.keywords ?? []).length ? tg.keywords.join(', ') : '—'}</b></div>
            <div className="ep-kv"><span>{t('Industry')}</span><b>{tg.industry ?? '—'}</b></div>
          </div>
        )
      })()}

      <h5 className="ep-h5">{t('Errors')}</h5>
      {(status === 'failed' || status === 'partial' || sourceErrors.length > 0) ? (
        <div className="rc-notice warn">
          {status === 'failed' && <div><b>{t('Monitoring run failed')}</b> — {t('none of the enabled sources were processed successfully.')}</div>}
          {status === 'partial' && <div><b>{t('Monitoring run partially completed')}</b> — {src ? `${src.errors} / ${src.total}` : ''} {t('source(s) failed.')}</div>}
          {sourceErrors.length > 0 && (
            <ul className="ep-limits">
              {sourceErrors.map((e) => <li key={e.source}><b>{e.source}</b>: <code>{e.error ?? t('Not recorded')}</code></li>)}
            </ul>
          )}
        </div>
      ) : <p className="muted ep-small">{t('No errors recorded for this run.')}</p>}

      <h5 className="ep-h5">{t('Sources processed')} ({sources?.length ?? 0})</h5>
      {!sources ? <p className="muted ep-small">{t('Source results are not recorded in this run summary.')}</p> : sources.length === 0 ? <p className="muted ep-small">{t('No enabled sources were processed in this run.')}</p> : (
        <div className="rc-table-wrap">
          <table className="rc-table lc-mini-table" data-testid="m04-run-sources">
            <thead><tr><th>{t('Source')}</th><th>{t('Status')}</th><th>{t('Items')}</th><th>{t('Error')}</th></tr></thead>
            <tbody>
              {sources.map((x) => (
                <tr key={x.source}>
                  <td><b>{x.source}</b></td>
                  <td><span className={`rc-chip ${x.status === 'ok' ? 'ok' : x.status === 'error' ? 'err' : 'muted'}`}>{x.status === 'ok' ? t('ok') : x.status === 'error' ? t('error') : x.status}</span></td>
                  <td>{typeof x.items === 'number' ? x.items : '—'}</td>
                  <td>{x.error ? <code>{x.error}</code> : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h5 className="ep-h5">{t('Events discovered in this run')} ({events.length})</h5>
      {events.length === 0 ? <p className="muted ep-small">{t('No new corporate risk events were discovered in this run.')}</p> : (
        <div className="rc-table-wrap">
          <table className="rc-table lc-mini-table" data-testid="m04-run-events">
            <thead><tr><th>{t('Event')}</th><th>{t('Event type')}</th><th>{t('Risk dimension')}</th><th>{t('Event date')}</th><th>{t('Source')}</th><th>{t('Report')}</th><th>{t('Actions')}</th></tr></thead>
            <tbody>
              {events.map((ev) => (
                <tr key={ev.event_id}>
                  <td><b>{ev.title ?? ev.event_type.replace(/_/g, ' ')}</b><br /><code>{ev.event_id}</code></td>
                  <td>{ev.event_type.replace(/_/g, ' ')}</td>
                  <td>{ev.dimension_id ? dimName(ev.dimension_id) : '—'}</td>
                  <td>{ts(ev.event_time)}</td>
                  <td>{ev.source_name ?? '—'}</td>
                  <td>{ev.is_duplicate_report ? <span className="rc-chip muted">{t('duplicate report')}</span> : <span className="rc-chip ok">{t('new')}</span>}</td>
                  <td><button className="rc-btn" onClick={() => openEvidenceForEvent(ev.event_id)} disabled={!onOpenProvenance} data-testid={`m04-run-open-evidence-${ev.event_id}`}>{t('Open evidence ↗')}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h5 className="ep-h5">{t('Evidence records created in this run')} ({evidence.length})</h5>
      {evidence.length === 0 ? <p className="muted ep-small">{t('No evidence records were created in this run.')}</p> : (
        <div className="rc-table-wrap">
          <table className="rc-table lc-mini-table" data-testid="m04-run-evidence">
            <thead><tr><th>{t('Evidence')}</th><th>{t('Event')}</th><th>{t('Verification status')}</th><th>{t('Source')}</th><th>{t('Independent sources')}</th><th>{t('Reprint')}</th></tr></thead>
            <tbody>
              {evidence.map((ev) => (
                <tr key={ev.evidence_id}>
                  <td><code>{ev.evidence_id}</code></td>
                  <td><code>{ev.event_id}</code></td>
                  <td><EvidenceStatusChip status={ev.verification_status} /></td>
                  <td>{ev.source_name ?? '—'}</td>
                  <td>{(ev.independent_sources ?? []).length ? ev.independent_sources!.join(', ') : '—'}</td>
                  <td>{ev.is_reprint === true ? t('Yes') : ev.is_reprint === false ? t('No') : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h5 className="ep-h5">{t('Associated corporate risk assessment')}</h5>
      {assessmentRecorded ? (
        <>
          <div className="ops-kv-grid">
            <div className="ep-kv"><span>{t('Risk score')}</span><b>{fmt(s.risk_score)}</b></div>
            <div className="ep-kv"><span>{t('Risk level')}</span><b>{s.risk_level ?? '—'}</b></div>
            <div className="ep-kv"><span>{t('Completeness')}</span><b>{s.completeness ?? '—'}</b></div>
            <div className="ep-kv"><span>{t('Previous score')}</span><b>{s.previous_score === null || s.previous_score === undefined ? '—' : fmt(s.previous_score)}</b></div>
            {ec && typeof ec.confidence_score === 'number' && (
              <div className="ep-kv"><span>{t('Evidence confidence (recorded)')}</span><b>{Math.round(ec.confidence_score * 100)}% · {ec.confidence_level ?? '—'} · {t('verified')} {ec.verified_count ?? '—'} / {t('unverified')} {ec.unverified_count ?? '—'} / {t('contradicted')} {ec.contradictory_count ?? '—'}</b></div>
            )}
            {s.provisional_dimension_scoring && <div className="ep-kv"><span>{t('Dimension scoring')}</span><b><span className="rc-chip warn">PROVISIONAL</span> {t('monitoring-derived dimension scores; severity mapping remains PENDING_APPROVAL')}</b></div>}
          </div>
          {dimScores.length > 0 && (
            <div className="rc-table-wrap">
              <table className="rc-table lc-mini-table">
                <thead><tr><th>{t('Dimension')}</th><th>{t('Score')}</th><th>{t('Weighted contribution')}</th></tr></thead>
                <tbody>
                  {dimScores.map((d) => (
                    <tr key={d.dimension_id}>
                      <td>{dimName(d.dimension_id)}</td>
                      <td>{d.score === null || d.score === undefined ? 'N/A' : Math.round(d.score)}</td>
                      <td>{d.weighted_contribution === null || d.weighted_contribution === undefined ? 'N/A' : fmt(d.weighted_contribution)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : <p className="muted ep-small">{t('This run summary does not record an assessment result.')}</p>}

      <div className="rc-notice">
        <b>{t('Assessment snapshot reference')}:</b> {t('the monitoring pipeline records the assessment result (risk score, level, completeness, dimensions) in the run summary but does not store the assessment snapshot ID, so no snapshot ID is claimed for this run.')}
        {ent?.latest_snapshot_id && (
          <>
            {' '}{t('Latest recorded snapshot for this entity')}: <code>{ent.latest_snapshot_id}</code> · {t('risk score')} {fmt(ent.latest_risk_score)} · {formatDateTime(ent.latest_created_at)}.{' '}
            <button className="rc-link-btn" onClick={() => onOpenProvenance?.({ entityId: run.entity_id, assessmentId: ent.latest_snapshot_id ?? undefined })} disabled={!onOpenProvenance} data-testid="m04-run-open-latest-snapshot">{t('Open latest entity snapshot in Evidence Provenance ↗')}</button>
          </>
        )}
        {!ent?.latest_snapshot_id && <> {t('No Agent 5 assessment snapshot is recorded for this entity.')}</>}
      </div>
      <p className="muted ep-small">{t('Retry')}: {t('not available — the monitoring API exposes no retry action and the run record stores no retry status.')}</p>
    </section>
  )
}
