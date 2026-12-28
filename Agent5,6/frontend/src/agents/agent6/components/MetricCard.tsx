import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import { useA6 } from '../i18n'

export type MetricTone = 'blue' | 'green' | 'amber' | 'red' | 'purple' | 'neutral'

/** Legacy-Fraud-Radar-inspired metric card adapted to Agent 6 real API data. */
export default function MetricCard({ label, value, hint, icon: Icon, tone = 'blue', testId, tag }: {
  label: string
  value: ReactNode
  hint?: ReactNode
  icon?: LucideIcon
  tone?: MetricTone
  testId?: string
  tag?: string
}) {
  const { t } = useA6()
  return (
    <div className={`a6-metric-card tone-${tone}`} data-testid={testId}>
      <div className="a6-metric-top">
        <span className="a6-metric-label">{t(label)}</span>
        {Icon && <span className="a6-metric-icon"><Icon size={16} strokeWidth={1.9} /></span>}
      </div>
      <div className="a6-metric-value">{value}</div>
      <div className="a6-metric-foot">
        {tag && <span className="a6-metric-tag">{t(tag)}</span>}
        {hint !== undefined && <span className="a6-metric-hint">{hint}</span>}
      </div>
    </div>
  )
}
