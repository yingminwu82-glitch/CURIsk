import type { ReactNode } from 'react'
import { useA6 } from '../i18n'
import { ErrorBox } from '../shared'

export interface ChartLegendItem {
  label: string
  color: string
  kind?: 'box' | 'line' | 'dashed'
}

/**
 * Unified Agent 6 chart container with title, provenance tag, legend, and explicit
 * loading / empty / error states (never renders fabricated chart data).
 */
export default function ChartCard({ title, subtitle, testId, actions, legend, loading, error, empty, emptyText, height, children, tag }: {
  title: string
  subtitle?: ReactNode
  testId?: string
  actions?: ReactNode
  legend?: ChartLegendItem[]
  loading?: boolean
  error?: string
  empty?: boolean
  emptyText?: string
  height?: number
  children: ReactNode
  tag?: string
}) {
  const { t } = useA6()
  return (
    <section className="a6-chart-card" data-testid={testId}>
      <header className="a6-chart-head">
        <div className="a6-chart-title-wrap">
          <h4>{t(title)}</h4>
          {tag && <span className="a6-chart-tag">{t(tag)}</span>}
          {subtitle && <p>{typeof subtitle === 'string' ? t(subtitle) : subtitle}</p>}
        </div>
        {actions && <div className="a6-chart-actions">{actions}</div>}
      </header>
      {legend && legend.length > 0 && (
        <div className="a6-chart-legend" data-testid={testId ? `${testId}-legend` : undefined}>
          {legend.map((item) => (
            <span key={item.label} className="a6-chart-legend-item">
              {item.kind === 'line' || item.kind === 'dashed' ? (
                <i className={`a6-legend-line ${item.kind === 'dashed' ? 'dashed' : ''}`} style={{ borderColor: item.color }} />
              ) : (
                <i className="a6-legend-dot" style={{ background: item.color }} />
              )}
              {t(item.label)}
            </span>
          ))}
        </div>
      )}
      <div className="a6-chart-body" style={height ? { minHeight: height } : undefined}>
        {loading && <div className="a6-chart-state" data-testid={testId ? `${testId}-loading` : undefined}>{t('Loading chart data…')}</div>}
        {!loading && error && <ErrorBox message={error} />}
        {!loading && !error && empty && (
          <div className="a6-chart-state muted" data-testid={testId ? `${testId}-empty` : undefined}>
            {t(emptyText ?? 'No recorded data is available for this chart.')}
          </div>
        )}
        {!loading && !error && !empty && children}
      </div>
    </section>
  )
}
