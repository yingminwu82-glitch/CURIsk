import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useA6, type A6Language } from './i18n'

export function localeFor(language: A6Language): string {
  return language === 'zh-CN' ? 'zh-CN' : language === 'zh-TW' ? 'zh-TW' : 'en-US'
}

export function fmtNum(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  return Number(v).toLocaleString('en-US', { maximumFractionDigits: digits })
}

export function fmtMoney(v: number | null | undefined, currency?: string | null, opts: { notRecorded?: string } = {}): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return opts.notRecorded ?? 'Not recorded'
  const digits = Math.abs(Number(v)) < 1000 && !Number.isInteger(Number(v)) ? 2 : 0
  return `${Number(v).toLocaleString('en-US', { maximumFractionDigits: digits })}${currency ? ` ${currency}` : ''}`
}

export function fmtPct(v: number | null | undefined, digits = 1): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '—'
  return `${(Number(v) * 100).toFixed(digits)}%`
}

export function fmtHours(v: number | null | undefined, language: A6Language = 'en'): string {
  if (v === null || v === undefined) return '—'
  const unit = language === 'zh-CN' ? '小时' : language === 'zh-TW' ? '小時' : 'h'
  return `${Number(v).toFixed(2)} ${unit}`
}

export function fmtDate(v: string | null | undefined, language: A6Language = 'en'): string {
  if (!v) return '—'
  const d = new Date(v.length <= 10 ? `${v}T00:00:00` : v)
  return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleDateString(localeFor(language))
}

export function fmtDateTime(v: string | null | undefined, language: A6Language = 'en'): string {
  if (!v) return '—'
  const d = new Date(v)
  return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleString(localeFor(language))
}

export function humanize(v: string | null | undefined): string {
  if (!v) return '—'
  return String(v).replace(/_/g, ' ')
}

/** English source labels for the eight impact finding categories (translated via t() when displayed). */
export const CATEGORY_LABELS: Record<string, string> = {
  CREDIT_IMPACT: 'Credit Impact',
  REPAYMENT_RISK: 'Repayment Risk',
  BANKING_RELATIONSHIP_IMPACT: 'Banking Relationship Impact',
  TRANSACTION_IMPACT: 'Transaction Impact',
  COLLATERAL_AND_GUARANTEE_IMPACT: 'Collateral & Guarantee Impact',
  REGULATORY_COMPLIANCE_IMPACT: 'Regulatory & Compliance Impact',
  DIRECT_IMPACT: 'Direct Impact',
  INDIRECT_IMPACT: 'Indirect Impact',
}

/** English source labels for the six Agent 5 corporate risk dimensions. */
export const DIMENSION_LABELS: Record<string, string> = {
  financial_risk: 'Financial Risk',
  legal_regulatory_risk: 'Legal & Regulatory Risk',
  reputation_risk: 'Reputation Risk',
  operational_risk: 'Operational Risk',
  transaction_risk: 'Transaction Risk',
  cyber_network_risk: 'Cyber & Network Risk',
}

/** English source labels for Agent 6 recommended-action categories. */
export const ACTION_CATEGORY_LABELS: Record<string, string> = {
  CREDIT_REVIEW: 'Credit Review',
  REPAYMENT_EXPOSURE_REVIEW: 'Repayment & Exposure Review',
  RELATIONSHIP_MANAGER_GUIDANCE: 'Relationship Manager Guidance',
  ENHANCED_MONITORING: 'Enhanced Monitoring',
  COLLATERAL_REVIEW: 'Collateral Review',
  ESCALATION: 'Escalation',
  GENERAL: 'General',
}

export const RESOLUTION_OUTCOMES: { value: string; label: string }[] = [
  { value: 'CONFIRMED_IMPACT', label: 'Confirmed impact' },
  { value: 'NO_MATERIAL_IMPACT', label: 'No material impact' },
  { value: 'PARTIALLY_CONFIRMED', label: 'Partially confirmed' },
  { value: 'ESCALATED', label: 'Escalated' },
  { value: 'OTHER', label: 'Other' },
]

export const CASE_OUTCOMES = RESOLUTION_OUTCOMES

export function levelTone(level: string | null | undefined): 'ok' | 'warn' | 'err' | 'info' | 'muted' {
  switch ((level || '').toUpperCase()) {
    case 'CRITICAL': return 'err'
    case 'HIGH': return 'warn'
    case 'MEDIUM': return 'info'
    case 'LOW': return 'ok'
    default: return 'muted'
  }
}

export function priorityTone(p: string | null | undefined): 'ok' | 'warn' | 'err' | 'info' | 'muted' {
  switch ((p || '').toUpperCase()) {
    case 'P1': return 'err'
    case 'P2': return 'warn'
    case 'P3': return 'info'
    case 'P4': return 'muted'
    default: return 'muted'
  }
}

export function statusTone(status: string | null | undefined): 'ok' | 'warn' | 'err' | 'info' | 'muted' {
  switch ((status || '').toUpperCase()) {
    case 'NEW': return 'info'
    case 'ACKNOWLEDGED': return 'info'
    case 'INVESTIGATION_IN_PROGRESS': return 'warn'
    case 'ACTION_REQUIRED': return 'warn'
    case 'RESOLVED': return 'ok'
    case 'CLOSED': return 'muted'
    case 'REOPENED': return 'warn'
    case 'OPEN': return 'info'
    case 'IN_PROGRESS': return 'warn'
    case 'PENDING_REVIEW': return 'warn'
    case 'ESCALATED': return 'err'
    case 'COMPLETED': return 'ok'
    case 'CANCELLED': return 'muted'
    default: return 'muted'
  }
}

export function LevelChip({ level, testId }: { level: string | null | undefined; testId?: string }) {
  const { e } = useA6()
  return <span className={`rc-chip ${levelTone(level)}`} data-testid={testId} data-level={level ?? ''}>{level ? e(level) : '—'}</span>
}

export function PriorityChip({ priority, label, testId }: { priority: string | null | undefined; label?: string | null; testId?: string }) {
  const { e } = useA6()
  return <span className={`rc-chip ${priorityTone(priority)}`} data-testid={testId} data-priority={priority ?? ''}>{priority}{label ? ` · ${e(label)}` : ''}</span>
}

export function StatusChip({ status, testId }: { status: string | null | undefined; testId?: string }) {
  const { e } = useA6()
  return <span className={`rc-chip ${statusTone(status)}`} data-testid={testId} data-status={status ?? ''}>{status ? e(status) : '—'}</span>
}

export function DataNatureChip({ nature }: { nature?: string | null }) {
  const { e, t } = useA6()
  if (!nature) return null
  const n = nature.toUpperCase()
  const tone = n === 'REAL' ? 'muted' : 'warn'
  return <span className={`rc-chip ${tone}`} data-testid="a6-data-nature" data-nature={n} title={t('Data nature of this record')}>{e(n)}</span>
}

export function Kpi({ label, value, hint, tone, testId, onClick }: { label: string; value: ReactNode; hint?: ReactNode; tone?: 'up' | 'ok' | 'warn' | 'err'; testId?: string; onClick?: () => void }) {
  const cls = `rc-kpi ${onClick ? 'm04-kpi-btn' : ''} ${tone ? `a6-kpi-${tone}` : ''}`
  const body = <>
    <small>{label}</small>
    <b>{value}</b>
    {hint !== undefined && <span className="a6-kpi-hint">{hint}</span>}
  </>
  return onClick ? <button type="button" className={cls} onClick={onClick} data-testid={testId}>{body}</button> : <div className={cls} data-testid={testId}>{body}</div>
}

export function Section({ title, sub, actions, children, testId, id, className }: { title: ReactNode; sub?: ReactNode; actions?: ReactNode; children: ReactNode; testId?: string; id?: string; className?: string }) {
  return (
    <section className={`panel module-panel rc-section ${className ?? ''}`} id={id} data-testid={testId}>
      <div className="panel-head">
        <div>
          <h3>{title}</h3>
          {sub && <p>{sub}</p>}
        </div>
        {actions && <div className="mon-actions">{actions}</div>}
      </div>
      <div className="a6-section-body">{children}</div>
    </section>
  )
}

export function Field({ label, children, wide }: { label: string; children: ReactNode; wide?: boolean }) {
  return <label className={`a6-field ${wide ? 'a6-field-wide' : ''}`}><span>{label}</span>{children}</label>
}

export function Notice({ children, tone = 'info', testId }: { children: ReactNode; tone?: 'info' | 'warn' | 'muted'; testId?: string }) {
  return <div className={`a6-notice a6-notice-${tone}`} data-testid={testId}>{children}</div>
}

export function ErrorBox({ message }: { message: string }) {
  if (!message) return null
  return <div className="error-box" data-testid="a6-error">{message}</div>
}

export function Kv({ items }: { items: { label: string; value: ReactNode }[] }) {
  return <dl className="a6-kv">{items.map((it, i) => <div key={`${it.label}-${i}`}><dt>{it.label}</dt><dd>{it.value}</dd></div>)}</dl>
}

export function RefBadge({ tier }: { tier: string }) {
  const { e } = useA6()
  const tone = tier === 'OBSERVED' ? 'ok' : tier === 'DERIVED' ? 'info' : tier === 'INFERRED' ? 'warn' : tier === 'HYPOTHETICAL' || tier === 'HYPOTHETICAL_SENSITIVITY_ASSUMPTION' ? 'err' : tier === 'ASSUMPTION_BASED' || tier === 'EXTERNAL_REFERENCE' ? 'warn' : 'muted'
  return <span className={`rc-chip ${tone}`} data-tier={tier}>{e(tier)}</span>
}

export function useLoader<T>(loader: () => Promise<T>, deps: unknown[]): { data: T | null; loading: boolean; error: string; reload: () => void } {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  const loaderRef = useRef(loader)
  loaderRef.current = loader
  useEffect(() => {
    let cancelled = false
    setLoading(true); setError('')
    loaderRef.current()
      .then((d) => { if (!cancelled) setData(d) })
      .catch((e) => { if (!cancelled) setError(e instanceof Error ? e.message : String(e)) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return { data, loading, error, reload: () => setTick((x) => x + 1) }
}
