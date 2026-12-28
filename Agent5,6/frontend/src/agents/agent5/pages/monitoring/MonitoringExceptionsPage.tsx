import { useEffect, useMemo, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { MonitorFeed, MonitorRun, MonitorTarget } from '../../../../shared/types'
import { useTranslation } from '../../i18n/useTranslation'
import {
  buildMonitoringExceptions, EXCEPTION_KIND_LABEL, formatDateTime, KpiCard, severityTone, targetName,
  type MonitoringException, type MonitoringExceptionKind,
} from './shared'

interface ExceptionsData {
  runs: MonitorRun[]
  feeds: MonitorFeed[]
  targets: MonitorTarget[]
}

const KIND_ORDER: MonitoringExceptionKind[] = ['RUN_FAILED', 'RUN_PARTIAL', 'SOURCE_ERROR', 'FEED_UNAVAILABLE', 'ASSESSMENT_NOT_RECORDED']

export default function MonitoringExceptionsPage({ onOpenRuns }: { onOpenRuns: (runId?: string) => void }) {
  const { t } = useTranslation()
  const [tick, setTick] = useState(0)
  const [data, setData] = useState<ExceptionsData | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [kindFilter, setKindFilter] = useState('')
  const [entityFilter, setEntityFilter] = useState('')
  const [severityFilter, setSeverityFilter] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    Promise.all([api.monitorRuns(), api.monitorFeeds(), api.monitorTargets()])
      .then(([runs, feeds, targets]) => { if (!cancelled) setData({ runs, feeds, targets }) })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : t('Could not load monitoring exceptions')) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [tick, t])

  const runs = data?.runs ?? []
  const feeds = data?.feeds ?? []
  const targets = data?.targets ?? []
  const exceptions = useMemo(() => buildMonitoringExceptions(runs, feeds, targets, t), [runs, feeds, targets, t])

  const filtered = exceptions.filter((x) =>
    (!kindFilter || x.kind === kindFilter) && (!entityFilter || x.entityId === entityFilter) && (!severityFilter || x.severity === severityFilter))

  const count = (k: MonitoringExceptionKind) => exceptions.filter((x) => x.kind === k).length
  const failedRuns = count('RUN_FAILED')
  const partialRuns = count('RUN_PARTIAL')
  const sourceErrors = count('SOURCE_ERROR')
  const feedErrors = count('FEED_UNAVAILABLE')
  const assessmentMissing = count('ASSESSMENT_NOT_RECORDED')

  const sevLabel = (s: MonitoringException['severity']) => s === 'high' ? t('High') : s === 'medium' ? t('Medium') : t('Low')

  return (
    <div className="corp-module m04-page" data-testid="m04-monitoring-alerts">
      <div className="ep-page-head">
        <div>
          <h2>{t('Monitoring Alerts')}</h2>
          <p>{t('Operational exceptions of Agent 5 corporate monitoring: failed or partially completed runs, unavailable monitoring sources and missing assessment results in run records.')}</p>
        </div>
        <div className="mon-actions">
          <button className="rc-btn" onClick={() => setTick((x) => x + 1)} disabled={loading} title={t('Reload monitoring exceptions')}><RefreshCw size={13} /> {t('Refresh')}</button>
        </div>
      </div>

      {error && <div className="error-box">{error}</div>}

      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div>
            <h3>{t('Monitoring operational exceptions')}</h3>
            <p>{t('Agent 5 has no separate monitoring-alert entity. This view is derived deterministically from genuine Agent 5 monitoring execution records only — monitoring runs (status and source results) and monitoring source feed state. It does not include Agent 6 business alerts or alert rules, and no alert record is created or stored here.')}</p>
          </div>
          {data && (
            <span className="lc-chips">
              <span className={`rc-chip ${exceptions.length ? 'warn' : 'ok'}`}>{t('Exceptions')} {exceptions.length}</span>
              <span className="rc-chip muted">{t('Runs checked')} {runs.length}</span>
              <span className="rc-chip muted">{t('Sources checked')} {feeds.length}</span>
            </span>
          )}
        </div>
        {loading && !data && <div className="empty-note">{t('Loading monitoring exceptions…')}</div>}
        {data && (
          <div className="m04-kpi-grid m04-kpi-grid-6">
            <KpiCard testId="m04-alert-kpi-total" label={t('Open exceptions')} value={exceptions.length} tone={exceptions.length ? 'up' : undefined} hint={t('Derived from monitoring run and source records')} />
            <KpiCard testId="m04-alert-kpi-failed" label={t('Failed runs')} value={failedRuns} tone={failedRuns ? 'up' : undefined} hint={t('Monitoring runs with status failed')} />
            <KpiCard testId="m04-alert-kpi-partial" label={t('Partially completed runs')} value={partialRuns} hint={t('Monitoring runs with status partial')} />
            <KpiCard testId="m04-alert-kpi-source" label={t('Source errors in runs')} value={sourceErrors} hint={t('Sources that failed during a monitoring run')} />
            <KpiCard testId="m04-alert-kpi-feed" label={t('Unavailable sources')} value={feedErrors} hint={t('Enabled or configured sources whose latest fetch failed')} />
            <KpiCard testId="m04-alert-kpi-assessment" label={t('Assessment not recorded')} value={assessmentMissing} hint={t('Runs without a recorded assessment result')} />
          </div>
        )}
      </section>

      <section className="panel module-panel rc-section">
        <div className="panel-head">
          <div><h3>{t('Exception list')} ({filtered.length} / {exceptions.length})</h3><p>{t('Newest first. Exceptions are informational: Agent 5 stores no acknowledge or resolve workflow for them.')}</p></div>
        </div>
        {data && (
          <div className="mon-form lc-filter-row m04-filters">
            <select value={kindFilter} onChange={(e) => setKindFilter(e.target.value)} aria-label={t('Exception type')} data-testid="m04-alert-type">
              <option value="">{t('All exception types')}</option>
              {KIND_ORDER.map((k) => <option key={k} value={k}>{t(EXCEPTION_KIND_LABEL[k])}</option>)}
            </select>
            <select value={entityFilter} onChange={(e) => setEntityFilter(e.target.value)} aria-label={t('Monitoring target')} data-testid="m04-alert-entity">
              <option value="">{t('All monitoring targets')}</option>
              {targets.map((tg) => <option key={tg.entity_id} value={tg.entity_id}>{tg.company_name}</option>)}
            </select>
            <select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)} aria-label={t('Severity')} data-testid="m04-alert-severity">
              <option value="">{t('All severities')}</option>
              <option value="high">{t('High')}</option>
              <option value="medium">{t('Medium')}</option>
              <option value="low">{t('Low')}</option>
            </select>
            <button className="rc-btn" onClick={() => { setKindFilter(''); setEntityFilter(''); setSeverityFilter('') }}>{t('Reset filters')}</button>
          </div>
        )}
        {loading && !data && <div className="empty-note">{t('Loading monitoring exceptions…')}</div>}
        {data && exceptions.length === 0 && (
          <div className="empty-note" data-testid="m04-alert-empty">
            {runs.length === 0
              ? t('No monitoring runs are recorded yet, so there are no monitoring execution exceptions. No alerts are fabricated.')
              : t('No monitoring execution exceptions recorded: all recorded monitoring runs completed and source fetches succeeded.')}
          </div>
        )}
        {data && exceptions.length > 0 && filtered.length === 0 && <div className="empty-note">{t('No monitoring exceptions match the current filters.')}</div>}
        {data && filtered.length > 0 && (
          <div className="rc-table-wrap">
            <table className="rc-table" data-testid="m04-alerts-table">
              <thead><tr><th>{t('Raised at')}</th><th>{t('Exception type')}</th><th>{t('Severity')}</th><th>{t('Monitoring target')}</th><th>{t('Run')}</th><th>{t('Source')}</th><th>{t('Detail')}</th></tr></thead>
              <tbody>
                {filtered.map((x) => (
                  <tr key={x.id} data-exception-id={x.id}>
                    <td>{formatDateTime(x.at)}</td>
                    <td><span className="rc-chip info">{t(EXCEPTION_KIND_LABEL[x.kind])}</span></td>
                    <td><span className={`rc-chip ${severityTone(x.severity)}`}>{sevLabel(x.severity)}</span></td>
                    <td>{x.entityId ? <>{targetName(x.entityId, targets)}<br /><code>{x.entityId}</code></> : <span className="muted">{t('All targets / source level')}</span>}</td>
                    <td>{x.runId ? <button className="rc-link-btn" onClick={() => onOpenRuns(x.runId ?? undefined)}><code>{x.runId}</code></button> : <span className="muted">—</span>}</td>
                    <td>{x.source ?? '—'}</td>
                    <td>{x.detail}{x.raw ? <><br /><small className="muted"><code>{x.raw}</code></small></> : null}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}
