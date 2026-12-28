import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { CorporateAssessment } from '../../../shared/types'
import { DIMENSION_COLORS, DIMENSIONS } from './shared'
import { useTranslation } from '../i18n/useTranslation'

export default function ContributionWaterfall({ assessment }: { assessment: CorporateAssessment }) {
  const { t } = useTranslation()
  const avail = assessment.dimension_scores.filter((d) => d.status === 'available' && d.weighted_contribution != null)
  if (avail.length === 0) return <div className="empty-note">{t("No available dimension scores — nothing to decompose.")}</div>
  const row: Record<string, number | string> = { name: t('Risk score') }
  avail.forEach((d) => { row[d.dimension_id] = d.weighted_contribution ?? 0 })
  const data = [row]

  return (
    <div className="waterfall">
      <div className="wf-head"><b>{t("Score composition (Σ weighted_contribution)")}</b><span>{assessment.risk_score ?? 'N/A'} / 100</span></div>
      <div style={{ height: 78 }}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart layout="vertical" data={data} margin={{ top: 0, right: 8, left: 0, bottom: 0 }}>
            <XAxis type="number" hide domain={[0, 100]} />
            <YAxis type="category" dataKey="name" hide />
            <Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} formatter={(v: number, name: string) => [Number(v).toFixed(2), t(DIMENSIONS.find((d) => d.id === name)?.full ?? name)]} />
            {avail.map((d) => <Bar key={d.dimension_id} dataKey={d.dimension_id} stackId="score" fill={(DIMENSION_COLORS[d.dimension_id] ?? '#6e96ff')} />)}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div className="wf-legend">
        {avail.map((d) => <span key={d.dimension_id}><i style={{ background: DIMENSION_COLORS[d.dimension_id] ?? '#6e96ff' }} />{t(DIMENSIONS.find((x) => x.id === d.dimension_id)?.label ?? d.dimension_id)} {d.weighted_contribution?.toFixed(1)}</span>)}
      </div>
      <p className="muted">{t("Each segment is weighted_contribution = effective_weight × score. Sum = overall risk score.")}</p>
    </div>
  )
}
