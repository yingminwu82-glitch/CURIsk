import type { ReactNode } from 'react'
import type { MonitorEvidence, MonitorFeed, MonitorRun, MonitorRunSummary, MonitorTarget } from '../../../../shared/types'
import { useTranslation } from '../../i18n/useTranslation'

/** Run summary as persisted by the Phase 11 monitoring pipeline (fields are treated as optional / defensive). */
export type RunSummaryLike = Partial<MonitorRunSummary> & Record<string, any>

export function runSummary(run: MonitorRun | null | undefined): RunSummaryLike {
  const s = run?.summary
  return s && typeof s === 'object' ? (s as RunSummaryLike) : {}
}

export function runSummarySources(run: MonitorRun | null | undefined): { source: string; status: string; items?: number; error?: string }[] | null {
  const s = runSummary(run).sources
  return Array.isArray(s) ? s : null
}

export function runSourcesSummary(run: MonitorRun | null | undefined) {
  const sources = runSummarySources(run)
  if (!sources) return null
  const errors = sources.filter((s) => s.status === 'error')
  return { total: sources.length, ok: sources.length - errors.length, errors: errors.length, errorItems: errors }
}

/** "Assessment generated" is supported only when the run summary records an assessment result (completeness / risk score). */
export function runAssessmentRecorded(run: MonitorRun | null | undefined): boolean {
  const s = runSummary(run)
  return (typeof s.completeness === 'string' && s.completeness.length > 0) || typeof s.risk_score === 'number'
}

export function runStatusLabel(t: (key: string, vars?: Record<string, string | number>) => string, status: string | null | undefined): string {
  switch (String(status ?? '').toLowerCase()) {
    case 'completed': return t('Completed')
    case 'partial': return t('Partially Completed')
    case 'failed': return t('Failed')
    case 'pending': return t('Pending')
    case 'running': return t('Running')
    default: return status ? String(status) : '—'
  }
}

export function runStatusTone(status: string | null | undefined): 'ok' | 'warn' | 'err' | 'info' | 'muted' {
  switch (String(status ?? '').toLowerCase()) {
    case 'completed': return 'ok'
    case 'partial': return 'warn'
    case 'failed': return 'err'
    case 'running': return 'info'
    default: return 'muted'
  }
}

export function RunStatusBadge({ status }: { status: string | null | undefined }) {
  const { t } = useTranslation()
  return <span className={`rc-chip ${runStatusTone(status)}`} data-run-status={String(status ?? '')} title={String(status ?? '')}>{runStatusLabel(t, status)}</span>
}

export function formatDateTime(v: string | null | undefined): string {
  if (!v) return '—'
  const d = new Date(v)
  return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleString()
}

export function formatDateOnly(v: string | null | undefined): string {
  if (!v) return '—'
  const d = new Date(v)
  return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleDateString()
}

export function runDuration(startedAt: string | null | undefined, finishedAt: string | null | undefined): string | null {
  if (!startedAt || !finishedAt) return null
  const a = new Date(startedAt).getTime()
  const b = new Date(finishedAt).getTime()
  if (Number.isNaN(a) || Number.isNaN(b) || b < a) return null
  const sec = (b - a) / 1000
  if (sec < 60) return `${sec.toFixed(1)} s`
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return `${m} m ${s} s`
}

export function evidenceForEvent(evidence: MonitorEvidence[], eventId: string): MonitorEvidence[] {
  return evidence.filter((e) => e.event_id === eventId)
}

export function monitoringMeta(ev: { structured_attributes?: Record<string, unknown> }): {
  document_id?: string; source_name?: string; url?: string; reported_at?: string | null; collected_at?: string | null
  is_duplicate_report?: boolean; duplicate_of?: string | null; matched_keywords?: string[]
} {
  const m = (ev.structured_attributes ?? {}) as { monitoring?: Record<string, any> }
  return (m.monitoring ?? {}) as Record<string, any>
}

export function isMonitoringDiscovered(eventId: string | null | undefined): boolean {
  return String(eventId ?? '').startsWith('mon-evt-')
}

export function targetName(entityId: string | null | undefined, targets: MonitorTarget[]): string {
  const t = targets.find((x) => x.entity_id === entityId)
  return t?.company_name ?? entityId ?? '—'
}

// --- Monitoring operational exceptions (derived deterministically from real monitoring records) -------------
export type MonitoringExceptionKind = 'RUN_FAILED' | 'RUN_PARTIAL' | 'SOURCE_ERROR' | 'FEED_UNAVAILABLE' | 'ASSESSMENT_NOT_RECORDED'

export interface MonitoringException {
  id: string
  kind: MonitoringExceptionKind
  severity: 'high' | 'medium' | 'low'
  at: string | null
  entityId: string | null
  entityName: string | null
  runId: string | null
  source: string | null
  detail: string
  raw: string | null
}

/**
 * Agent 5 has no separate monitoring-alert entity. These operational exceptions are derived from genuine
 * Agent 5 monitoring execution records only: monitor runs (status + source results) and monitor source feed state.
 * Agent 6 business alerts / alert rules are NOT included.
 */
export function buildMonitoringExceptions(
  runs: MonitorRun[],
  feeds: MonitorFeed[],
  targets: MonitorTarget[],
  t: (key: string, vars?: Record<string, string | number>) => string,
): MonitoringException[] {
  const out: MonitoringException[] = []
  for (const run of runs) {
    const entityName = targetName(run.entity_id, targets)
    const at = run.finished_at ?? run.started_at ?? null
    const sources = runSummarySources(run)
    const sum = sources ? runSourcesSummary(run) : null
    const status = String(run.status ?? '').toLowerCase()
    if (status === 'failed') {
      out.push({
        id: `run-failed:${run.run_id}`, kind: 'RUN_FAILED', severity: 'high', at, entityId: run.entity_id, entityName,
        runId: run.run_id, source: null,
        detail: t('Monitoring run failed: none of the {count} source(s) were processed successfully.', { count: sum?.total ?? 0 }),
        raw: sum?.errorItems.map((e) => `${e.source}: ${e.error ?? ''}`).join(' | ') || null,
      })
    }
    if (status === 'partial' && sum) {
      out.push({
        id: `run-partial:${run.run_id}`, kind: 'RUN_PARTIAL', severity: 'medium', at, entityId: run.entity_id, entityName,
        runId: run.run_id, source: null,
        detail: t('Monitoring run partially completed: {errors} of {total} source(s) failed.', { errors: sum.errors, total: sum.total }),
        raw: null,
      })
    }
    if (sources) {
      for (const src of sources) {
        if (src.status === 'error') {
          out.push({
            id: `source-error:${run.run_id}:${src.source}`, kind: 'SOURCE_ERROR', severity: 'medium', at, entityId: run.entity_id,
            entityName, runId: run.run_id, source: src.source,
            detail: t('Monitoring source unavailable during run: {source}', { source: src.source }),
            raw: src.error ?? null,
          })
        }
      }
    }
    if (run.summary && !runAssessmentRecorded(run)) {
      out.push({
        id: `assessment:${run.run_id}`, kind: 'ASSESSMENT_NOT_RECORDED', severity: 'low', at, entityId: run.entity_id, entityName,
        runId: run.run_id, source: null,
        detail: t('Run summary does not record an assessment result (no risk score / completeness).'),
        raw: null,
      })
    }
  }
  for (const feed of feeds) {
    if (feed.last_status === 'error' || feed.last_error) {
      out.push({
        id: `feed:${feed.name}`, kind: 'FEED_UNAVAILABLE', severity: 'medium', at: feed.last_fetched_at ?? null, entityId: null, entityName: null,
        runId: null, source: feed.name,
        detail: t('Monitoring source unavailable: latest fetch failed ({source}).', { source: feed.name }),
        raw: feed.last_error ?? null,
      })
    }
  }
  return out.sort((a, b) => new Date(b.at ?? 0).getTime() - new Date(a.at ?? 0).getTime() || a.id.localeCompare(b.id))
}

export const EXCEPTION_KIND_LABEL: Record<MonitoringExceptionKind, string> = {
  RUN_FAILED: 'Monitoring run failed',
  RUN_PARTIAL: 'Monitoring run partially completed',
  SOURCE_ERROR: 'Monitoring source unavailable',
  FEED_UNAVAILABLE: 'Monitoring source unavailable',
  ASSESSMENT_NOT_RECORDED: 'Assessment not recorded',
}

export function KpiCard({ label, value, hint, onClick, tone, testId }: {
  label: string; value: ReactNode; hint?: string; onClick?: () => void; tone?: 'up' | 'down'; testId?: string
}) {
  const cls = `rc-kpi ${onClick ? 'ep-kpi-btn m04-kpi-btn' : ''}`
  const body = <><small>{label}</small><b className={tone ? `rc-${tone}` : undefined}>{value}</b><span>{hint ?? ''}</span></>
  return onClick
    ? <button type="button" className={cls} onClick={onClick} data-testid={testId}>{body}</button>
    : <div className={cls} data-testid={testId}>{body}</div>
}

export function severityTone(sev: MonitoringException['severity']): 'err' | 'warn' | 'muted' {
  return sev === 'high' ? 'err' : sev === 'medium' ? 'warn' : 'muted'
}
