import { Bar, BarChart, CartesianGrid, Cell, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { CorporateAssessment } from '../../../shared/types'
import type { DrillDetail } from '../components/DetailDrawer'
import { DIMENSION_COLORS, DIMENSIONS } from './shared'
import ContributionWaterfall from './ContributionWaterfall'
import { useTranslation } from '../i18n/useTranslation'

export default function RiskAnalysis({ assessment, onOpenDetail, selectedDimension, onSelectDimension }: {
  assessment: CorporateAssessment
  onOpenDetail: (d: DrillDetail) => void
  selectedDimension: string | null
  onSelectDimension: (id: string) => void
}) {
  const { t } = useTranslation()
  const radarData = assessment.dimension_scores.map((d) => ({
    dimension: t(DIMENSIONS.find((x) => x.id === d.dimension_id)?.label ?? d.dimension_id),
    dimension_id: d.dimension_id,
    score: d.score ?? 0,
  }))

  const contributionData = assessment.dimension_scores
    .filter((d) => d.weighted_contribution != null)
    .map((d) => ({
      name: t(DIMENSIONS.find((x) => x.id === d.dimension_id)?.label ?? d.dimension_id),
      dimension_id: d.dimension_id,
      score: d.score,
      weight: d.weight,
      contribution: d.weighted_contribution,
    }))

  const selectDimension = (dimensionId: string) => {
    onSelectDimension(dimensionId)
    onOpenDetail({ type: 'dimension', dimensionId })
  }
  const onRadarClick = (e: any) => { const id = e?.activePayload?.[0]?.payload?.dimension_id; if (id) selectDimension(id) }
  const onBarClick = (e: any) => { const id = e?.activePayload?.[0]?.payload?.dimension_id; if (id) selectDimension(id) }

  return (
    <div className="corp-module">
      <div className="welcome-row"><div><h2>{t("Six-Dimension Risk Analysis")}</h2><p>{t("Per-dimension scores (0–100), weights and weighted contributions. Click any mark to select and inspect.")}{' '}<span className="new-badge">{t("NEW")}</span></p></div></div>

      <section className="grid-2">
        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Risk radar")}</h3><p>{t("Six corporate risk dimensions")}</p></div></div>
          <div style={{ height: 300 }}><ResponsiveContainer width="100%" height="100%"><RadarChart data={radarData} outerRadius="72%" onClick={onRadarClick}><PolarGrid stroke="#203143" /><PolarAngleAxis dataKey="dimension" tick={{ fill: '#74889b', fontSize: 11 }} /><PolarRadiusAxis domain={[0, 100]} tick={{ fill: '#3a4c60', fontSize: 9 }} /><Radar dataKey="score" stroke="#6e96ff" fill="#6e96ff" fillOpacity={0.3} /><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} /></RadarChart></ResponsiveContainer></div>
        </div>

        <div className="panel module-panel">
          <div className="panel-head"><div><h3>{t("Risk contribution")}</h3><p>{t("Weighted contribution per dimension")}</p></div></div>
          <div style={{ height: 300 }}><ResponsiveContainer width="100%" height="100%"><BarChart data={contributionData} layout="vertical" margin={{ left: 8, right: 16 }} onClick={onBarClick}><CartesianGrid stroke="#203143" horizontal={false} /><XAxis type="number" tick={{ fill: '#74889b', fontSize: 10 }} /><YAxis type="category" dataKey="name" width={86} tick={{ fill: '#74889b', fontSize: 11 }} /><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} formatter={(_value: number, _name: string, item: any) => [t('score {score}/100 · weight {weight}%', { score: item?.payload?.score ?? 'N/A', weight: Math.round((item?.payload?.weight ?? 0) * 100) }), t('Contribution')]} /><Bar dataKey="contribution" radius={[0, 4, 4, 0]}>{contributionData.map((d) => <Cell key={d.dimension_id} fill={(DIMENSION_COLORS[d.dimension_id] ?? '#6e96ff')} stroke={selectedDimension === d.dimension_id ? '#f5c542' : undefined} strokeWidth={selectedDimension === d.dimension_id ? 2 : 0} />)}</Bar></BarChart></ResponsiveContainer></div>
        </div>
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Score composition (Σ weighted_contribution)")}</h3><p>{t("Each segment is one dimension's weighted contribution; the sum equals the overall risk score.")}</p></div></div>
        <ContributionWaterfall assessment={assessment} />
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Dimension breakdown")}</h3><p>{t("Scores and weights are engine-computed; click a row to select and inspect.")}</p></div></div>
        {assessment.dimension_scores.map((d) => (
          <div className={`factor-row clickable ${selectedDimension === d.dimension_id ? 'selected' : ''}`} key={d.dimension_id} onClick={() => selectDimension(d.dimension_id)}>
            <div className="factor-name"><b>{t(d.dimension_name)}</b><small>{d.status === 'available' ? t('scored') : t('unavailable')}</small></div>
            <div className="factor-score">{d.score === null ? <small>{t("N/A")}</small> : <><div className="score-track"><i style={{ width: `${d.score}%` }} /></div><b>{Math.round(d.score)}</b></>}</div>
            <div className="factor-weight"><small>{t("Weight")}</small><b>{(d.weight * 100).toFixed(1)}%</b></div>
            <div className="factor-contribution"><small>{t("Contribution")}</small><b>{d.weighted_contribution?.toFixed(1) ?? '—'}</b></div>
          </div>
        ))}
      </section>
    </div>
  )
}
