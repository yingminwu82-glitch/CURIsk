import { Fragment, useEffect, useMemo, useState } from 'react'
import { ChevronDown, ChevronUp, Info, X } from 'lucide-react'
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { agent6Api } from './services/agent6Api'
import type { A6AlertQuery } from './services/agent6Api'
import type { A6Alert, A6Operations, A6OpsInsight, A6OpsMetric } from './types/agent6'
import { useA6 } from './i18n'
import { ErrorBox, fmtHours, fmtNum, Notice, Section, StatusChip } from './shared'
import './agent6-dashboard.css'

const WEEKDAY_KEYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const SEVERITY_KEYS = ['CRITICAL', 'HIGH', 'MEDIUM', 'LOW', 'UNKNOWN']
const SEVERITY_COLORS: Record<string, string> = {
  CRITICAL: '#ff6b6f', HIGH: '#f3a35c', MEDIUM: '#6fb4e8', LOW: '#55d7b9', UNKNOWN: '#8fa2b3',
}
const STATUS_COLORS: Record<string, string> = {
  NEW: '#6fb4e8', ACKNOWLEDGED: '#55d7b9', INVESTIGATION_IN_PROGRESS: '#f3c58a', ACTION_REQUIRED: '#f3a35c',
  RESOLVED: '#68d8ae', CLOSED: '#8fa2b3',
}
const RANGE_KEYS: { key: string; label: string; testId: string }[] = [
  { key: '24h', label: 'Last 24 hours', testId: 'a6-ops-range-24h' },
  { key: '7d', label: 'Last 7 days', testId: 'a6-ops-range-7d' },
  { key: '30d', label: 'Last 30 days', testId: 'a6-ops-range-30d' },
  { key: '90d', label: 'Last 90 days', testId: 'a6-ops-range-90d' },
  { key: 'all', label: 'All recorded data', testId: 'a6-ops-range-all' },
]

interface MetricMeta {
  key: keyof A6Operations['metrics']
  testId: string
  labelKey: string
  shortKey: string
  formulaKey: string
  sourceCode: string
}

const METRIC_META: MetricMeta[] = [
  {
    key: 'mttd_hours', testId: 'mttd', labelKey: 'MTTD — Mean Time to Detect', shortKey: 'Detection time',
    formulaKey: 'MTTD = alert creation time − earliest linked Agent 5 source event time (UTC). Mean over valid observations; missing event timestamps are excluded and never counted as zero; negative durations are invalid.',
    sourceCode: 'a6_alerts.linked_event_ids · a6_alerts.created_at · corporate_risk_events.event_time (Agent 5, read-only)',
  },
  {
    key: 'mttr_hours', testId: 'mttr', labelKey: 'MTTR — Mean Time to Resolve', shortKey: 'Resolution time',
    formulaKey: 'MTTR = resolved_at − created_at (UTC) for alerts in the selected period that have a recorded resolution timestamp. Unresolved alerts are excluded; negative durations are invalid; null when no valid observation exists.',
    sourceCode: 'a6_alerts.created_at · a6_alerts.resolved_at',
  },
  {
    key: 'avg_acknowledgement_hours', testId: 'ack', labelKey: 'Average Acknowledgement Time', shortKey: 'Acknowledgement time',
    formulaKey: 'Average acknowledgement time = acknowledged_at − created_at (UTC) for alerts in the selected period. Alerts never acknowledged are missing; negative durations are invalid; null when no valid observation exists.',
    sourceCode: 'a6_alerts.created_at · a6_alerts.acknowledged_at',
  },
  {
    key: 'false_positive_rate_proxy', testId: 'fpr', labelKey: 'False Positive Rate (Proxy)', shortKey: 'No-material-impact rate',
    formulaKey: 'False Positive Rate (Proxy) = resolved alerts in the selected period with resolution_outcome NO_MATERIAL_IMPACT ÷ resolved alerts with a valid resolution_outcome. Open/pending alerts are excluded. NO_MATERIAL_IMPACT is a proxy indicator, not a verified ground-truth false-positive label.',
    sourceCode: 'a6_alerts.status · a6_alerts.resolved_at · a6_alerts.resolution_outcome',
  },
  {
    key: 'escalation_rate', testId: 'escalation', labelKey: 'Escalation Rate', shortKey: 'Escalated alerts',
    formulaKey: 'Escalation Rate = distinct alerts in the selected period with escalation_level > 0 ÷ distinct alerts in the period (deduplicated by alert_id). Null when there are no eligible alerts; 0.00% is an actual zero.',
    sourceCode: 'a6_alerts.alert_id · a6_alerts.escalation_level',
  },
  {
    key: 'alerts_last_24h', testId: 'last24h', labelKey: 'Alerts Last 24 Hours', shortKey: 'Rolling 24-hour alert volume',
    formulaKey: 'Rolling count of alerts created in (calculation time − 24 hours, calculation time]. Future-dated records are excluded. This metric is independent of the selected analysis period and follows the selected entity scope only.',
    sourceCode: 'a6_alerts.created_at',
  },
]

type Drill =
  | { kind: 'status'; value: string }
  | { kind: 'severity'; value: string }
  | { kind: 'date'; value: string }
  | { kind: 'heat'; weekday: number; hour: number }
  | { kind: 'rule'; value: string }

interface Props {
  ops: A6Operations
  entityScopeId?: string
  range: string
  loading?: boolean
  onSelectRange: (range: string) => void
  onApplyCustom: (start: string, end: string) => void
  onOpenAlert: (alertId: string) => void
}

function parseUtc(iso: string): Date {
  const hasZone = /[zZ]$|[+-]\d{2}:\d{2}$/.test(iso)
  return new Date(hasZone ? iso : `${iso}Z`)
}

function fmtUtc(iso: string | null | undefined, language: string): string {
  if (!iso) return '—'
  const d = parseUtc(iso)
  if (Number.isNaN(d.getTime())) return String(iso)
  const loc = language === 'zh-CN' ? 'zh-CN' : language === 'zh-TW' ? 'zh-TW' : 'en-US'
  return d.toLocaleString(loc, { timeZone: 'UTC' })
}

function utcDateOf(iso: string): string {
  const d = parseUtc(iso)
  return Number.isNaN(d.getTime()) ? '' : d.toISOString().slice(0, 10)
}

function hourText(h: number): string {
  return `${String(h).padStart(2, '0')}:00–${String((h + 1) % 24).padStart(2, '0')}:00 UTC`
}

export default function OperationsIntelligence({ ops, entityScopeId, range, loading, onSelectRange, onApplyCustom, onOpenAlert }: Props) {
  const { t, e, language } = useA6()
  const [showCustom, setShowCustom] = useState(range === 'custom')
  const [customStart, setCustomStart] = useState(ops.period.key === 'custom' ? (ops.period.start_date ?? '') : '')
  const [customEnd, setCustomEnd] = useState(ops.period.key === 'custom' ? ops.period.end_date : '')
  const [customErr, setCustomErr] = useState('')
  const [openMetric, setOpenMetric] = useState<string | null>(null)
  const [drill, setDrill] = useState<Drill | null>(null)
  const [drillAlerts, setDrillAlerts] = useState<A6Alert[]>([])
  const [drillTotal, setDrillTotal] = useState<number>(0)
  const [drillLoading, setDrillLoading] = useState(false)
  const [drillErr, setDrillErr] = useState('')

  useEffect(() => { setDrill(null) }, [entityScopeId, range])

  useEffect(() => {
    if (!drill) { setDrillAlerts([]); setDrillTotal(0); setDrillErr(''); return }
    let cancelled = false
    setDrillLoading(true); setDrillErr('')
    const query: A6AlertQuery = { limit: 200 }
    if (entityScopeId) query.entity_id = entityScopeId
    if (drill.kind === 'status') query.status = drill.value
    if (drill.kind === 'severity') query.severity = drill.value
    agent6Api.alerts(query).then((res) => {
      if (cancelled) return
      const startMs = ops.period.start ? parseUtc(ops.period.start).getTime() : -Infinity
      const endMs = parseUtc(ops.period.end).getTime()
      const inPeriod = (a: A6Alert): boolean => {
        const ms = parseUtc(a.created_at).getTime()
        return !Number.isNaN(ms) && ms >= startMs && ms <= endMs
      }
      let items = res.items.filter(inPeriod)
      if (drill.kind === 'date') items = items.filter((a) => utcDateOf(a.created_at) === drill.value)
      if (drill.kind === 'heat') {
        items = items.filter((a) => {
          const d = parseUtc(a.created_at)
          if (Number.isNaN(d.getTime())) return false
          const weekday = (d.getUTCDay() + 6) % 7
          return weekday === drill.weekday && d.getUTCHours() === drill.hour
        })
      }
      if (drill.kind === 'rule') {
        items = items.filter((a) => {
          const first = a.trigger_rules?.[0] as { rule_type?: string } | undefined
          return (first?.rule_type ?? 'UNKNOWN') === drill.value
        })
      }
      setDrillAlerts(items)
      setDrillTotal(items.length)
    }).catch((err) => { if (!cancelled) setDrillErr(err instanceof Error ? err.message : String(err)) })
      .finally(() => { if (!cancelled) setDrillLoading(false) })
    return () => { cancelled = true }
  }, [drill, entityScopeId, ops.period.start, ops.period.end])

  const metricLabel = (key: string): string => {
    const alias: Record<string, string> = { mttd: 'mttd_hours', mttr: 'mttr_hours', ack: 'avg_acknowledgement_hours' }
    const meta = METRIC_META.find((m) => m.key === (alias[key] ?? key))
    return meta ? t(meta.labelKey) : key
  }

  const metricValueText = (m: A6OpsMetric): string => {
    if (m.value === null || m.value === undefined) {
      return m.status === 'INSUFFICIENT_DATA' ? t('Insufficient Data') : t('Not Available')
    }
    if (m.unit === 'hours') return fmtHours(m.value, language)
    if (m.unit === 'percent') return `${num2(m.value)}%`
    return fmtNum(m.value, 0)
  }

  const statusLabel = (status: string): string => {
    if (status === 'OK') return t('Available')
    if (status === 'INSUFFICIENT_DATA') return t('Insufficient Data')
    if (status === 'NOT_AVAILABLE') return t('Not Available')
    return status
  }
  const statusTone = (status: string): string => (status === 'OK' ? 'ok' : status === 'INSUFFICIENT_DATA' ? 'warn' : 'muted')

  const periodLabel = useMemo(() => {
    const p = ops.period
    const base = p.key === '24h' ? t('Last 24 hours') : p.key === '7d' ? t('Last 7 days') : p.key === '30d' ? t('Last 30 days')
      : p.key === '90d' ? t('Last 90 days') : p.key === 'all' ? t('All recorded data') : t('Custom range')
    const span = p.start ? `${fmtUtc(p.start, language)} → ${fmtUtc(p.end, language)}` : t('up to {end}', { end: fmtUtc(p.end, language) })
    return `${base} · ${span} (UTC)`
  }, [ops.period, t, language])

  const submitCustom = () => {
    setCustomErr('')
    if (!customStart || !customEnd) { setCustomErr(t('Select both a start date and an end date.')); return }
    if (customEnd < customStart) { setCustomErr(t('End date must not be earlier than start date.')); return }
    const spanDays = Math.round((Date.parse(`${customEnd}T00:00:00Z`) - Date.parse(`${customStart}T00:00:00Z`)) / 86400000) + 1
    if (!Number.isFinite(spanDays) || spanDays > 366) { setCustomErr(t('Custom range must not exceed 366 days.')); return }
    onApplyCustom(customStart, customEnd)
  }

  const daily = ops.daily_volume
  const buckets = daily.buckets
  const emptyPeriod = ops.alerts_in_period === 0
  const sevKeys = useMemo(() => {
    const keys = new Set<string>(SEVERITY_KEYS)
    for (const b of buckets) Object.keys(b.by_severity ?? {}).forEach((k) => keys.add(k))
    return [...keys]
  }, [buckets])

  const severityTotals = useMemo(() => {
    const out: Record<string, number> = {}
    for (const b of buckets) for (const [k, v] of Object.entries(b.by_severity ?? {})) out[k] = (out[k] ?? 0) + v
    for (const k of SEVERITY_KEYS) out[k] = out[k] ?? 0
    return out
  }, [buckets])

  const lifeData = ops.lifecycle.statuses.map((s) => ({
    status: s, count: ops.lifecycle.by_status[s] ?? 0, pct: ops.lifecycle.percentages[s] ?? null,
  }))

  const drillLabel = (d: Drill): string => {
    if (d.kind === 'status') return `${t('Status')}: ${e(d.value)}`
    if (d.kind === 'severity') return `${t('Severity')}: ${e(d.value)}`
    if (d.kind === 'date') return `${t('Created date (UTC)')}: ${d.value}`
    if (d.kind === 'heat') return `${t('Time of day (UTC)')}: ${t(WEEKDAY_KEYS[d.weekday])} ${hourText(d.hour)}`
    return `${t('Alert category (trigger rule type)')}: ${e(d.value)}`
  }

  const num2 = (v: unknown): string => { const n = Number(v); return Number.isFinite(n) ? n.toFixed(2) : '—' }

  const insightText = (ins: A6OpsInsight): string => {
    const p = ins.params ?? {}
    const dir = (p.direction as string | undefined) === 'increased' ? t('increased') : (p.direction as string | undefined) === 'decreased' ? t('decreased') : t('unchanged')
    const metricNames = (list: any[]): string => list.map((m) => `${metricLabel(String(m.key ?? ''))}${m.coverage_pct !== undefined && m.coverage_pct !== null ? ` (${fmtNum(Number(m.coverage_pct), 0)}%)` : ''}${m.status ? ` — ${statusLabel(String(m.status))}` : ''}`).join('; ')
    switch (ins.code) {
      case 'VOLUME_CHANGE':
        return t('Alert volume {direction} by {pct}% compared with the previous period ({current} alerts vs {previous}).', { direction: dir, pct: num2(p.change_pct), current: p.current, previous: p.previous })
      case 'VOLUME_NO_BASELINE':
        return t('{current} alert(s) in the selected period; no alerts in the preceding comparison period, so no percentage change is computed.', { current: p.current })
      case 'MTTD_CHANGE':
        return p.change_pct === null || p.change_pct === undefined
          ? t('Average MTTD increased from 0 to {current} h (previous period: 0 h).', { current: p.current })
          : t('Average MTTD {direction} by {pct}% compared with the previous period ({current} h vs {previous} h; valid samples {curN} vs {prevN}).', { direction: dir, pct: num2(p.change_pct), current: p.current, previous: p.previous, curN: p.current_samples, prevN: p.previous_samples })
      case 'MTTR_CHANGE':
        return p.change_pct === null || p.change_pct === undefined
          ? t('Average MTTR increased from 0 to {current} h (previous period: 0 h).', { current: p.current })
          : t('Average MTTR {direction} by {pct}% compared with the previous period ({current} h vs {previous} h; valid samples {curN} vs {prevN}).', { direction: dir, pct: num2(p.change_pct), current: p.current, previous: p.previous, curN: p.current_samples, prevN: p.previous_samples })
      case 'ACK_TIME_CHANGE':
        return p.change_pct === null || p.change_pct === undefined
          ? t('Average acknowledgement time increased from 0 to {current} h (previous period: 0 h).', { current: p.current })
          : t('Average acknowledgement time {direction} by {pct}% compared with the previous period ({current} h vs {previous} h; valid samples {curN} vs {prevN}).', { direction: dir, pct: num2(p.change_pct), current: p.current, previous: p.previous, curN: p.current_samples, prevN: p.previous_samples })
      case 'ESCALATION_RATE_CHANGE':
        return t('Escalation rate changed by {pp} percentage points compared with the previous period ({current}% vs {previous}%).', { pp: num2(p.change_pp), current: num2(p.current_pct), previous: num2(p.previous_pct) })
      case 'FALSE_POSITIVE_RATE_CHANGE':
        return t('False Positive Rate (Proxy) changed by {pp} percentage points compared with the previous period ({current}% vs {previous}%).', { pp: num2(p.change_pp), current: num2(p.current_pct), previous: num2(p.previous_pct) })
      case 'TIME_CONCENTRATION':
        return t('Alert creation concentrated on {weekday} ({count} of {total}, {share}%) and around {hour} ({hourCount} of {total}, {hourShare}%).', {
          weekday: t(WEEKDAY_KEYS[Number(p.top_weekday) % 7]), count: p.top_weekday_count, total: p.total, share: fmtNum(Number(p.top_weekday_share_pct), 1),
          hour: hourText(Number(p.top_hour)), hourCount: p.top_hour_count, hourShare: fmtNum(Number(p.top_hour_share_pct), 1),
        })
      case 'LOW_COVERAGE_METRICS':
        return t('Limited data coverage (below {threshold}%): {metrics}.', { threshold: fmtNum(Number(p.threshold_pct), 0), metrics: metricNames(p.metrics ?? []) })
      case 'METRICS_NOT_AVAILABLE':
        return t('Metrics unavailable or with insufficient data: {metrics}.', { metrics: metricNames(p.metrics ?? []) })
      case 'INSUFFICIENT_COMPARISON_DATA':
        return t('Comparison with the previous period is not available for {metrics} (requires at least {min} valid observations in each period).', { metrics: (p.metrics ?? []).map((k: string) => metricLabel(k)).join('; '), min: p.min_observations_per_period })
      default:
        return t('Statistical observation')
    }
  }

  const activeCustom = range === 'custom' || showCustom

  return (
    <div className="a6-ops" data-testid="a6-ops-root">
      {/* ---------------- Period toolbar ---------------- */}
      <div className="a6-ops-toolbar" data-testid="a6-ops-toolbar">
        <div className="a6-ops-period">
          <small className="a6-card-label">{t('OPERATIONAL ANALYSIS PERIOD')}</small>
          <div className="a6-chip-row" role="group" aria-label={t('Operational analysis period')}>
            {RANGE_KEYS.map((r) => (
              <button key={r.key} type="button" className={`rc-btn ${range === r.key ? 'primary' : ''}`} data-testid={r.testId} data-active={range === r.key ? 'true' : 'false'} onClick={() => { setShowCustom(false); setCustomErr(''); onSelectRange(r.key) }}>{t(r.label)}</button>
            ))}
            <button type="button" className={`rc-btn ${range === 'custom' ? 'primary' : ''}`} data-testid="a6-ops-range-custom" data-active={range === 'custom' ? 'true' : 'false'} onClick={() => { setShowCustom(true); setCustomErr('') }}>{t('Custom range')}</button>
          </div>
          {activeCustom && (
            <div className="a6-ops-custom" data-testid="a6-ops-custom">
              <label className="a6-filter"><span>{t('Start date (UTC)')}</span><input type="date" data-testid="a6-ops-custom-start" value={customStart} onChange={(ev) => setCustomStart(ev.target.value)} /></label>
              <label className="a6-filter"><span>{t('End date (UTC)')}</span><input type="date" data-testid="a6-ops-custom-end" value={customEnd} onChange={(ev) => setCustomEnd(ev.target.value)} /></label>
              <button type="button" className="rc-btn primary" data-testid="a6-ops-custom-apply" onClick={submitCustom}>{t('Apply range')}</button>
              {customErr && <span className="a6-ops-custom-err" data-testid="a6-ops-custom-error">{customErr}</span>}
            </div>
          )}
        </div>
        <div className="a6-ops-period-meta">
          <span data-testid="a6-ops-period-label"><b>{periodLabel}</b></span>
          <span className="muted rc-foot">{t('Alerts in period: {n} · alerts in scope: {total} · calculated {at}', { n: ops.alerts_in_period, total: ops.alerts_in_scope, at: fmtUtc(ops.calculated_at, language) })}{loading ? ` · ${t('Updating…')}` : ''}</span>
          {ops.period.comparison && (
            <span className="muted rc-foot" data-testid="a6-ops-comparison-label">{t('Comparison period: {start} → {end} (previous period of equal length; alerts: {n})', { start: fmtUtc(ops.period.comparison.start, language), end: fmtUtc(ops.period.comparison.end, language), n: ops.alerts_in_previous_period ?? 0 })}</span>
          )}
          <span className="muted rc-foot">{t('All timestamps and buckets use UTC. Future-dated alerts are excluded from operational analytics.')}</span>
        </div>
      </div>

      {/* ---------------- 5.1 Alert Operations Overview ---------------- */}
      <Section title={t('Alert Operations Overview')} testId="a6-ops-overview"
        sub={t('Operational KPIs for the selected analysis period. Every metric shows its unit, status, sample count and coverage; click the info button for formula, data source and data-quality details.')}>
        <div className="a6-ops-metric-grid">
          {METRIC_META.map((meta) => {
            const m = ops.metrics[meta.key]
            const open = openMetric === meta.testId
            return (
              <div key={meta.testId} className="a6-ops-metric" data-testid={`a6-ops-kpi-${meta.testId}`} data-status={m.status}>
                <div className="a6-ops-metric-head">
                  <div>
                    <small className="a6-card-label">{t(meta.labelKey)}</small>
                    <div className="a6-ops-metric-value" data-testid={`a6-ops-kpi-${meta.testId}-value`}>{metricValueText(m)}</div>
                    <span className="a6-kpi-hint">{t(meta.shortKey)}</span>
                  </div>
                  <button type="button" className="a6-ops-info-btn" data-testid={`a6-ops-kpi-${meta.testId}-toggle`} aria-expanded={open} aria-label={t('Show calculation details')} title={t(meta.formulaKey)} onClick={() => setOpenMetric(open ? null : meta.testId)}>
                    <Info size={13} />{open ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                  </button>
                </div>
                <div className="a6-chip-row">
                  <span className={`rc-chip ${statusTone(m.status)}`} data-testid={`a6-ops-kpi-${meta.testId}-status`}>{statusLabel(m.status)}</span>
                  {m.coverage_pct !== null && m.coverage_pct !== undefined
                    ? <span className="rc-chip muted">{t('Coverage {pct}%', { pct: fmtNum(m.coverage_pct, 1) })}</span>
                    : <span className="rc-chip muted">{t('Coverage n/a')}</span>}
                </div>
                <div className="a6-kpi-hint" data-testid={`a6-ops-kpi-${meta.testId}-samples`}>{t('{valid} valid · {invalid} invalid · {missing} missing · {eligible} eligible', { valid: m.valid_count, invalid: m.invalid_count, missing: m.missing_count, eligible: m.eligible_count })}</div>
                {open && (
                  <div className="a6-ops-metric-detail" data-testid={`a6-ops-kpi-${meta.testId}-detail`}>
                    <div><b>{t('Formula')}</b><p>{t(meta.formulaKey)}</p></div>
                    <div><b>{t('Calculation period')}</b><p>{periodLabel}</p></div>
                    <div><b>{t('Calculated at')}</b><p>{fmtUtc(ops.calculated_at, language)}</p></div>
                    <div><b>{t('Data source')}</b><p><code>{meta.sourceCode}</code></p></div>
                    <div><b>{t('Status')}</b><p>{statusLabel(m.status)}{m.status !== 'OK' ? ` — ${m.eligible_count === 0 ? t('no eligible observations in the selected period') : t('no valid observations among eligible records')}` : ''}</p></div>
                    <div><b>{t('Observation counts')}</b><p>{t('eligible {eligible} · valid {valid} · invalid {invalid} · missing {missing}', { eligible: m.eligible_count, valid: m.valid_count, invalid: m.invalid_count, missing: m.missing_count })}</p></div>
                    {(m.unit === 'percent') && (
                      <div><b>{t('Numerator / denominator')}</b><p>{m.numerator ?? '—'} / {m.denominator ?? '—'}{m.denominator ? ` = ${num2(m.value)}%` : ''}</p></div>
                    )}
                    {meta.testId === 'last24h' && m.window_start && (
                      <div><b>{t('Rolling window')}</b><p>{fmtUtc(m.window_start, language)} → {fmtUtc(m.window_end, language)} (UTC)</p></div>
                    )}
                    {meta.testId === 'fpr' && (
                      <p className="a6-ops-proxy-note">{t('False Positive Rate (Proxy) uses resolution outcome NO_MATERIAL_IMPACT as a proxy indicator. It is not a verified ground-truth false-positive label.')}</p>
                    )}
                    {meta.testId === 'mttd' && (
                      <p className="muted rc-foot">{t('Source event selection: earliest linked Agent 5 CorporateRiskEvent.event_time among the alert’s linked events.')}</p>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      </Section>

      {/* ---------------- 5.2 Alert Trend Intelligence ---------------- */}
      <Section title={t('Alert Trend Intelligence')} testId="a6-ops-trend"
        sub={t('Daily alert volume and severity distribution over time (UTC) for the selected period. Click a chart bar or date bucket to list the matching alerts.')}>
        {emptyPeriod || daily.total === 0 ? (
          <div className="empty-note a6-ops-empty" data-testid="a6-ops-trend-empty">{t('No alerts were created in the selected period. Daily buckets are zero-filled actual zeros; adjust the analysis period to see activity.')}</div>
        ) : (
          <>
            <div className="a6-ops-chart" data-testid="a6-ops-trend-chart">
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={buckets} margin={{ top: 8, right: 12, bottom: 4, left: 0 }} onClick={(state: any) => {
                  const payload = state?.activePayload?.[0]?.payload
                  if (payload?.date) setDrill({ kind: 'date', value: String(payload.date) })
                }}>
                  <CartesianGrid stroke="#1a2d3e" vertical={false} />
                  <XAxis dataKey="date" tickFormatter={(v: string) => String(v).slice(5)} tick={{ fill: '#7f92a4', fontSize: 10 }} stroke="#22354a" interval="preserveStartEnd" minTickGap={18} />
                  <YAxis allowDecimals={false} tick={{ fill: '#7f92a4', fontSize: 10 }} stroke="#22354a" width={30} />
                  <Tooltip contentStyle={{ background: '#0e1d2b', border: '1px solid #2a3a50', borderRadius: 8, fontSize: 11 }} labelStyle={{ color: '#e6edf4' }} itemStyle={{ color: '#c9d5e0' }} labelFormatter={(label) => `${label} (UTC)`} formatter={(value: any, name: any) => [value, e(String(name))]} />
                  <Legend formatter={(value: any) => e(String(value))} wrapperStyle={{ fontSize: 10 }} />
                  {sevKeys.map((sev) => <Bar key={sev} dataKey={`by_severity.${sev}`} name={sev} stackId="sev" fill={SEVERITY_COLORS[sev] ?? '#8fa2b3'} />)}
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="a6-ops-bucket-row" data-testid="a6-ops-trend-buckets">
              <span className="a6-block-title">{t('Date buckets (click to filter alerts)')}</span>
              <div className="a6-chip-row">
                {buckets.filter((b) => b.total > 0).map((b) => (
                  <button key={b.date} type="button" className={`rc-btn ${drill?.kind === 'date' && drill.value === b.date ? 'primary' : ''}`} data-testid={`a6-ops-trend-bucket-${b.date}`} onClick={() => setDrill({ kind: 'date', value: b.date })}>{b.date} · {b.total}</button>
                ))}
              </div>
            </div>
            <div className="a6-ops-split">
              <div>
                <b className="a6-block-title">{t('Alert severity distribution (selected period)')}</b>
                <div className="a6-chip-row" data-testid="a6-ops-severity-chips">
                  {SEVERITY_KEYS.map((sev) => (
                    <button key={sev} type="button" className={`rc-btn ${drill?.kind === 'severity' && drill.value === sev ? 'primary' : ''}`} data-testid={`a6-ops-severity-chip-${sev}`} onClick={() => setDrill({ kind: 'severity', value: sev })}>
                      <span className="a6-ops-dot" style={{ background: SEVERITY_COLORS[sev] }} /> {e(sev)} · {severityTotals[sev] ?? 0}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </>
        )}
      </Section>

      {/* ---------------- 5.3 Alert Lifecycle Analytics ---------------- */}
      <Section title={t('Alert Lifecycle Analytics')} testId="a6-ops-lifecycle"
        sub={t('Current lifecycle status of alerts created in the selected period, using the existing Agent 6 statuses only. Click a slice or status button to list the matching alerts.')}>
        {ops.lifecycle.total === 0 ? (
          <div className="empty-note a6-ops-empty" data-testid="a6-ops-lifecycle-empty">{t('No alerts in the selected period — lifecycle counts are zero.')}</div>
        ) : (
          <div className="a6-ops-lifecycle-wrap">
            <div className="a6-ops-chart a6-ops-donut" data-testid="a6-ops-lifecycle-chart">
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie data={lifeData} dataKey="count" nameKey="status" innerRadius={52} outerRadius={82} paddingAngle={2} stroke="#0e1d2b" strokeWidth={2}
                    onClick={(entry: any) => { const status = entry?.status ?? entry?.payload?.status; if (status) setDrill({ kind: 'status', value: String(status) }) }}>
                    {lifeData.map((row) => <Cell key={row.status} fill={STATUS_COLORS[row.status] ?? '#8fa2b3'} cursor="pointer" />)}
                  </Pie>
                  <Tooltip contentStyle={{ background: '#0e1d2b', border: '1px solid #2a3a50', borderRadius: 8, fontSize: 11 }} formatter={(value: any, name: any) => [`${value} (${fmtNum((Number(value) / Math.max(ops.lifecycle.total, 1)) * 100, 1)}%)`, e(String(name))]} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="a6-ops-lifecycle-legend" data-testid="a6-ops-lifecycle-legend">
              <div className="muted rc-foot">{t('Total eligible alerts in period: {n}', { n: ops.lifecycle.total })}</div>
              {lifeData.map((row) => (
                <button key={row.status} type="button" className={`a6-ops-lifecycle-row ${drill?.kind === 'status' && drill.value === row.status ? 'active' : ''}`} data-testid={`a6-ops-lifecycle-status-${row.status}`} onClick={() => setDrill({ kind: 'status', value: row.status })}>
                  <span className="a6-ops-dot" style={{ background: STATUS_COLORS[row.status] ?? '#8fa2b3' }} />
                  <span className="a6-ops-lifecycle-name">{e(row.status)}</span>
                  <b>{row.count}</b>
                  <span className="muted rc-foot">{row.pct === null ? '—' : `${fmtNum(row.pct, 1)}%`}</span>
                </button>
              ))}
            </div>
          </div>
        )}
      </Section>

      {/* ---------------- Drilldown (chart click result) ---------------- */}
      {drill && (
        <Section title={t('Filtered alerts')} testId="a6-ops-drilldown"
          actions={<button type="button" className="rc-btn" data-testid="a6-ops-drill-clear" onClick={() => setDrill(null)}><X size={12} /> {t('Clear filter')}</button>}>
          <div className="a6-chip-row">
            <span className="rc-chip info" data-testid="a6-ops-drill-label">{drillLabel(drill)}</span>
            <span className="rc-chip muted">{t('{n} matching alert(s)', { n: drillTotal })}</span>
          </div>
          {drillErr && <ErrorBox message={drillErr} />}
          {drillLoading && <div className="empty-note">{t('Loading alerts…')}</div>}
          {!drillLoading && !drillErr && drillAlerts.length === 0 && (
            <div className="empty-note" data-testid="a6-ops-drill-empty">{t('No alerts match the selected filter.')}</div>
          )}
          {!drillLoading && drillAlerts.length > 0 && (
            <div className="rc-table-wrap">
              <table className="rc-table" data-testid="a6-ops-drill-table">
                <thead><tr><th>{t('Alert')}</th><th>{t('Severity')}</th><th>{t('Priority')}</th><th>{t('Status')}</th><th>{t('Created')}</th><th /></tr></thead>
                <tbody>
                  {drillAlerts.slice(0, 100).map((a) => (
                    <tr key={a.alert_id} data-testid={`a6-ops-drill-row-${a.alert_id}`}>
                      <td><b>{t(a.title)}</b><div className="muted rc-foot">{a.alert_id}</div></td>
                      <td><span className={`rc-chip ${a.severity === 'CRITICAL' ? 'err' : a.severity === 'HIGH' ? 'warn' : 'muted'}`}>{e(a.severity)}</span></td>
                      <td><span className="rc-chip muted">{a.priority}</span></td>
                      <td><StatusChip status={a.status} /></td>
                      <td>{fmtUtc(a.created_at, language)}</td>
                      <td><button type="button" className="rc-btn" data-testid={`a6-ops-drill-open-${a.alert_id}`} onClick={() => onOpenAlert(a.alert_id)}>{t('Open')}</button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Section>
      )}

      {/* ---------------- 5.4 Operational Performance ---------------- */}
      <Section title={t('Operational Performance')} testId="a6-ops-performance"
        sub={t('Duration distributions and average processing times by severity and alert category (trigger rule type) for valid observations in the selected period. Averages are shown only where valid samples exist; no causality is implied.')}>
        <div className="a6-ops-two-charts">
          <div>
            <b className="a6-block-title">{t('Acknowledgement time distribution (hours)')}</b>
            {ops.performance.acknowledgement_distribution.total_valid === 0
              ? <div className="empty-note a6-ops-empty" data-testid="a6-ops-ack-dist-empty">{t('No valid acknowledgement observations in the selected period.')}</div>
              : (
                <div className="a6-ops-chart" data-testid="a6-ops-ack-distribution">
                  <ResponsiveContainer width="100%" height={210}>
                    <BarChart data={ops.performance.acknowledgement_distribution.buckets} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
                      <CartesianGrid stroke="#1a2d3e" vertical={false} />
                      <XAxis dataKey="key" tick={{ fill: '#7f92a4', fontSize: 10 }} stroke="#22354a" />
                      <YAxis allowDecimals={false} tick={{ fill: '#7f92a4', fontSize: 10 }} stroke="#22354a" width={30} />
                      <Tooltip contentStyle={{ background: '#0e1d2b', border: '1px solid #2a3a50', borderRadius: 8, fontSize: 11 }} formatter={(value: any) => [t('{n} alert(s)', { n: value }), t('Alerts')]} labelFormatter={(label) => `${label} — ${t('hours')}`} />
                      <Bar dataKey="count" fill="#55d7b9" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
          </div>
          <div>
            <b className="a6-block-title">{t('Resolution duration distribution (hours)')}</b>
            {ops.performance.resolution_distribution.total_valid === 0
              ? <div className="empty-note a6-ops-empty" data-testid="a6-ops-res-dist-empty">{t('No valid resolution duration observations in the selected period.')}</div>
              : (
                <div className="a6-ops-chart" data-testid="a6-ops-resolution-distribution">
                  <ResponsiveContainer width="100%" height={210}>
                    <BarChart data={ops.performance.resolution_distribution.buckets} margin={{ top: 8, right: 8, bottom: 4, left: 0 }}>
                      <CartesianGrid stroke="#1a2d3e" vertical={false} />
                      <XAxis dataKey="key" tick={{ fill: '#7f92a4', fontSize: 10 }} stroke="#22354a" />
                      <YAxis allowDecimals={false} tick={{ fill: '#7f92a4', fontSize: 10 }} stroke="#22354a" width={30} />
                      <Tooltip contentStyle={{ background: '#0e1d2b', border: '1px solid #2a3a50', borderRadius: 8, fontSize: 11 }} formatter={(value: any) => [t('{n} alert(s)', { n: value }), t('Alerts')]} labelFormatter={(label) => `${label} — ${t('hours')}`} />
                      <Bar dataKey="count" fill="#6fb4e8" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
          </div>
        </div>

        <b className="a6-block-title">{t('Processing time by severity')}</b>
        <div className="rc-table-wrap">
          <table className="rc-table" data-testid="a6-ops-by-severity">
            <thead><tr><th>{t('Severity')}</th><th>{t('Alerts')}</th><th>{t('Avg MTTD')}</th><th>{t('Avg acknowledgement time')}</th><th>{t('Avg resolution time (MTTR)')}</th></tr></thead>
            <tbody>
              {ops.performance.by_severity.map((row) => (
                <tr key={row.key} data-testid={`a6-ops-sev-row-${row.key}`}>
                  <td><span className={`rc-chip ${row.key === 'CRITICAL' ? 'err' : row.key === 'HIGH' ? 'warn' : row.key === 'MEDIUM' ? 'info' : 'muted'}`}>{e(row.key)}</span></td>
                  <td>{row.alerts}</td>
                  <td>{row.mttd_hours === null ? '—' : fmtHours(row.mttd_hours, language)} <small className="muted">n={row.mttd_valid_count}</small></td>
                  <td>{row.acknowledgement_hours === null ? '—' : fmtHours(row.acknowledgement_hours, language)} <small className="muted">n={row.acknowledgement_valid_count}</small></td>
                  <td>{row.resolution_hours === null ? '—' : fmtHours(row.resolution_hours, language)} <small className="muted">n={row.resolution_valid_count}</small></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <b className="a6-block-title">{t('Processing time by alert category (trigger rule type)')}</b>
        <div className="rc-table-wrap">
          <table className="rc-table" data-testid="a6-ops-by-rule">
            <thead><tr><th>{t('Alert category (trigger rule type)')}</th><th>{t('Alerts')}</th><th>{t('Avg MTTD')}</th><th>{t('Avg acknowledgement time')}</th><th>{t('Avg resolution time (MTTR)')}</th></tr></thead>
            <tbody>
              {ops.performance.by_trigger_rule.map((row) => (
                <tr key={row.key} data-testid={`a6-ops-rule-row-${row.key}`}>
                  <td><span className="rc-chip info">{e(row.key)}</span></td>
                  <td>{row.alerts}</td>
                  <td>{row.mttd_hours === null ? '—' : fmtHours(row.mttd_hours, language)} <small className="muted">n={row.mttd_valid_count}</small></td>
                  <td>{row.acknowledgement_hours === null ? '—' : fmtHours(row.acknowledgement_hours, language)} <small className="muted">n={row.acknowledgement_valid_count}</small></td>
                  <td>{row.resolution_hours === null ? '—' : fmtHours(row.resolution_hours, language)} <small className="muted">n={row.resolution_valid_count}</small></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <b className="a6-block-title">{t('Alert category distribution (primary trigger rule type)')}</b>
        {ops.trigger_rule_distribution.items.length === 0
          ? <p className="muted">{t('No alerts in the selected period.')}</p>
          : (
            <div className="a6-ops-rule-bars" data-testid="a6-ops-rule-distribution">
              {ops.trigger_rule_distribution.items.map((row) => {
                const max = Math.max(...ops.trigger_rule_distribution.items.map((x) => x.count), 1)
                return (
                  <button key={row.rule_type} type="button" className={`a6-ops-rule-bar ${drill?.kind === 'rule' && drill.value === row.rule_type ? 'active' : ''}`} data-testid={`a6-ops-rule-bar-${row.rule_type}`} title={t('{rule}: {n} alert(s) ({pct}%)', { rule: e(row.rule_type), n: row.count, pct: row.share_pct ?? '—' })} onClick={() => setDrill({ kind: 'rule', value: row.rule_type })}>
                    <span className="a6-ops-rule-name">{e(row.rule_type)}</span>
                    <span className="a6-ops-rule-track"><span className="a6-ops-rule-fill" style={{ width: `${(row.count / max) * 100}%` }} /></span>
                    <span className="a6-ops-rule-count">{row.count} · {row.share_pct === null ? '—' : `${fmtNum(row.share_pct, 1)}%`}</span>
                  </button>
                )
              })}
            </div>
          )}
      </Section>

      {/* ---------------- 5.5 Alert Activity Heatmap ---------------- */}
      <Section title={t('Alert Activity Heatmap')} testId="a6-ops-heatmap"
        sub={t('Alert creation concentration by UTC weekday and hour for the selected period. Zero counts are actual zeros within the period; hover a cell for details and click to filter alerts.')}>
        {ops.heatmap.total === 0 ? (
          <div className="empty-note a6-ops-empty" data-testid="a6-ops-heatmap-empty">{t('No alerts were created in the selected period, so the heatmap has no activity to display (actual zero). Adjust the analysis period or record alerts.')}</div>
        ) : (
          <>
            <div className="a6-ops-heat-legend">
              <span className="muted rc-foot">{t('Period: {period}', { period: periodLabel })}</span>
              <span className="a6-ops-heat-scale"><span className="muted rc-foot">{t('Fewer')}</span><i style={{ background: 'rgba(85, 215, 185, 0.18)' }} /><i style={{ background: 'rgba(85, 215, 185, 0.45)' }} /><i style={{ background: 'rgba(85, 215, 185, 0.72)' }} /><i style={{ background: 'rgba(85, 215, 185, 1)' }} /><span className="muted rc-foot">{t('More')} · {t('max {n}', { n: ops.heatmap.max_count })}</span></span>
              <span className="muted rc-foot">{t('Total alerts in heatmap: {n}', { n: ops.heatmap.total })}</span>
            </div>
            <div className="a6-ops-heatmap-scroll">
              <div className="a6-ops-heatmap" data-testid="a6-ops-heatmap-grid">
                <div className="a6-ops-heat-corner" />
                {ops.heatmap.hours.map((h) => <div key={`h-${h}`} className="a6-ops-heat-hour" title={hourText(h)}>{h % 3 === 0 ? h : ''}</div>)}
                {ops.heatmap.matrix.map((row, d) => (
                  <Fragment key={`d-${d}`}>
                    <div className="a6-ops-heat-day">{t(WEEKDAY_KEYS[d])}</div>
                    {row.map((count, h) => {
                      const ratio = ops.heatmap.max_count > 0 ? count / ops.heatmap.max_count : 0
                      const bg = count === 0 ? '#0e1d2b' : `rgba(85, 215, 185, ${(0.16 + 0.8 * ratio).toFixed(2)})`
                      const fg = ratio > 0.55 ? '#06201f' : '#bfe9df'
                      const label = t('{weekday} {hour} — {n} alert(s)', { weekday: t(WEEKDAY_KEYS[d]), hour: hourText(h), n: count })
                      return (
                        <button key={`c-${d}-${h}`} type="button" className={`a6-ops-heat-cell ${drill?.kind === 'heat' && drill.weekday === d && drill.hour === h ? 'active' : ''}`} style={{ background: bg, color: fg }} title={`${label} (UTC)`} aria-label={label} data-testid={`a6-ops-heat-cell-${d}-${h}`} onClick={() => setDrill({ kind: 'heat', weekday: d, hour: h })}>
                          {count > 0 ? count : ''}
                        </button>
                      )
                    })}
                  </Fragment>
                ))}
              </div>
            </div>
            <p className="muted rc-foot">{t('Rows: UTC weekday (Mon–Sun). Columns: UTC hour (0–23). The selected period is shown above.')}</p>
          </>
        )}
      </Section>

      {/* ---------------- 5.6 Data Quality & Coverage ---------------- */}
      <Section title={t('Data Quality & Coverage')} testId="a6-ops-quality"
        sub={t('Sample counts, coverage and availability for every operational metric. Missing or invalid observations are excluded and never converted to zero; null means Not Available or Insufficient Data.')}>
        <div className="rc-table-wrap">
          <table className="rc-table" data-testid="a6-ops-quality-table">
            <thead><tr><th>{t('Metric')}</th><th>{t('Status')}</th><th>{t('Eligible')}</th><th>{t('Valid')}</th><th>{t('Invalid')}</th><th>{t('Missing')}</th><th>{t('Coverage')}</th></tr></thead>
            <tbody>
              {ops.data_quality.metrics.map((row) => (
                <tr key={row.key} data-testid={`a6-ops-quality-row-${row.key}`}>
                  <td>{metricLabel(row.key)}</td>
                  <td><span className={`rc-chip ${statusTone(row.status)}`}>{statusLabel(row.status)}</span></td>
                  <td>{row.eligible_count}</td><td>{row.valid_count}</td><td>{row.invalid_count}</td><td>{row.missing_count}</td>
                  <td>{row.coverage_pct === null ? '—' : `${fmtNum(row.coverage_pct, 1)}%`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <Notice tone="muted" testId="a6-ops-fpr-note">
          <b>{t('About False Positive Rate (Proxy):')}</b> {t('False Positive Rate (Proxy) counts resolved alerts with resolution outcome NO_MATERIAL_IMPACT divided by resolved alerts with a valid resolution outcome. Open and pending alerts are excluded. NO_MATERIAL_IMPACT is a proxy indicator, not a verified ground-truth false-positive label, and resolution outcomes are never modified by this dashboard.')}
        </Notice>
        <ul className="a6-list">
          <li>{t('MTTD requires Agent 5 source event timestamps (CorporateRiskEvent.event_time, read-only); alerts without a linked event timestamp are reported as missing samples, not zero.')}</li>
          <li>{t('MTTR, acknowledgement time, false-positive proxy and escalation rate use stored Agent 6 alert timestamps and fields for the selected period. The legacy all-time averages in the sections below are preserved unchanged.')}</li>
          <li>{t('Alerts Last 24 Hours is a rolling window from calculation time and ignores the selected analysis period; future-dated alerts are excluded everywhere.')}</li>
          <li>{t('Coverage = valid observations ÷ eligible observations × 100. A low-coverage warning is raised below {threshold}% (fixed documented rule).', { threshold: fmtNum(ops.data_quality.low_coverage_threshold_pct, 0) })}</li>
          <li>{t('Analysis data are stored Agent 6 records and read-only Agent 5 event timestamps; no value is fabricated or estimated.')}</li>
        </ul>
      </Section>

      {/* ---------------- 5.7 Operational Intelligence Insights ---------------- */}
      <Section title={t('Operational Intelligence Insights')} testId="a6-ops-insights"
        sub={t('Deterministic statistical observations derived from the metrics above. These are not AI-generated interpretations; no LLM is used and no metric is calculated or altered by the insight layer.')}
        actions={<span className="rc-chip info" data-testid="a6-ops-insights-source">{t('Statistical rule · not AI-generated')}</span>}>
        {ops.insights.length === 0 ? (
          <div className="empty-note a6-ops-empty" data-testid="a6-ops-insights-empty">{emptyPeriod ? t('Insufficient Data — no alerts were created in the selected period.') : t('No material statistical observations for the selected period.')}</div>
        ) : (
          <ul className="a6-ops-insights-list" data-testid="a6-ops-insights-list">
            {ops.insights.map((ins, idx) => (
              <li key={`${ins.code}-${idx}`} data-testid={`a6-ops-insight-${ins.code}`} data-kind={ins.kind}>
                <span className={`rc-chip ${ins.kind === 'DATA_QUALITY' ? 'warn' : 'info'}`}>{ins.kind === 'DATA_QUALITY' ? t('Data quality') : t('Statistical observation')}</span>
                <span className="a6-ops-insight-text">{insightText(ins)}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="muted rc-foot">{t('Insight rules: volume comparison uses the immediately preceding period of equal length when it contains alerts; change observations require at least {min} valid observations in each period and report material changes of ≥ {pct}% (means) or ≥ {pp} percentage points (rates). Thresholds are fixed and documented in METRIC_DEFINITIONS.md.', { min: ops.insights_meta.thresholds.min_observations_per_period ?? 2, pct: fmtNum(ops.insights_meta.thresholds.material_relative_change_pct ?? 25, 0), pp: fmtNum(ops.insights_meta.thresholds.material_rate_change_pp ?? 10, 0) })}</p>
      </Section>
    </div>
  )
}
