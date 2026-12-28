import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Clock3, RefreshCw } from 'lucide-react'
import type { AssessmentSnapshot } from '../../../shared/types'
import type { DrillDetail } from '../components/DetailDrawer'
import { historicalAttribution } from './explanation'
import DimensionHeatmap from './DimensionHeatmap'
import { useTranslation } from '../i18n/useTranslation'

export default function HistoricalAnalysis({ history, onOpenDetail }: { history: AssessmentSnapshot[]; onOpenDetail: (d: DrillDetail) => void }) {
  const { t } = useTranslation()
  const points = history.map((s, i) => {
    const prev = i > 0 ? history[i - 1] : null
    const weightChanged = prev ? JSON.stringify(prev.weights_snapshot) !== JSON.stringify(s.weights_snapshot) : false
    return { index: i + 1, score: s.risk_score ?? 0, level: s.risk_level, weightChanged, time: s.created_at }
  })

  const onLineClick = (e: any) => { const idx = e?.activePayload?.[0]?.payload?.index; if (idx) onOpenDetail({ type: 'trend', index: idx }) }
  const diff = historicalAttribution(history)

  return (
    <div className="corp-module">
      <div className="welcome-row"><div><h2>{t("Historical Risk Analysis")}</h2><p>{t("Risk score over assessments, with weight changes tracked separately. Click a point for detail.")}</p></div></div>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Risk trend")}</h3><p>{t("Immutable assessment snapshots")}</p></div></div>
        <div style={{ height: 260 }}>{points.length > 0
          ? <ResponsiveContainer width="100%" height="100%"><LineChart data={points} onClick={onLineClick}><CartesianGrid stroke="#203143" /><XAxis dataKey="index" tick={{ fill: '#74889b', fontSize: 10 }} /><YAxis domain={[0, 100]} tick={{ fill: '#74889b', fontSize: 10 }} /><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} /><Line type="monotone" dataKey="score" stroke="#52d6b8" strokeWidth={2} dot={{ r: 4 }} /></LineChart></ResponsiveContainer>
          : <div className="empty-note">{t("No history yet.")}</div>}
        </div>
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Assessment history")}</h3><p>{t("Score changes vs weight changes")}</p></div></div>
        {points.length > 0 ? (
          <div>
            {points.map((p) => (
              <div className="ov-status-row clickable" key={p.index} onClick={() => onOpenDetail({ type: 'trend', index: p.index })}>
                <span><Clock3 size={13} />{' '}{t("Assessment")}{' '}{p.index}</span>
                <b>{t("score")}{' '}{p.score}{p.weightChanged ? <><RefreshCw size={11} />{' '}{t("weights changed")}</> : null}</b>
                <small className="muted">{new Date(p.time).toLocaleString()}</small>
              </div>
            ))}
          </div>
        ) : <div className="empty-note">{t("No assessments recorded.")}</div>}
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Dimension × time heatmap")}</h3><p>{t("Per-dimension score across assessments; empty cell = no score (not zero).")}</p></div></div>
        <DimensionHeatmap history={history} />
      </section>

      <section className="panel module-panel">
        <div className="panel-head"><div><h3>{t("Historical change summary")}</h3><p>{t("Latest two snapshots: A score change · B weight change · C completeness change. Not an exact additive decomposition of Δscore.")}</p></div></div>
        {diff.hasComparison ? (
          <>
            <div className="ov-status-row"><span>{t("Overall score change")}</span><b>{diff.fromScore ?? 'N/A'} → {diff.toScore ?? 'N/A'}{diff.scoreDelta !== null ? ` (Δ ${diff.scoreDelta})` : ''}</b></div>
            {diff.levelChange && <div className="ov-status-row"><span>{t("Risk level change")}</span><b>{diff.levelChange}</b></div>}
            <div className="fx-limits wide"><span>{t("A · Dimension score change")}</span>{diff.scoreChange.length ? diff.scoreChange.map((s) => <p key={s}>{s}</p>) : <p className="muted">{t("No dimension score changes.")}</p>}</div>
            <div className="fx-limits wide"><span>{t("B · Weight change (user preference)")}</span>{diff.weightChange.length ? diff.weightChange.map((s) => <p key={s}>{s}</p>) : <p className="muted">{t("No weight changes.")}</p>}</div>
            <div className="fx-limits wide"><span>{t("C · Completeness change (missing data)")}</span>{diff.completenessChange.length ? diff.completenessChange.map((s) => <p key={s}>{s}</p>) : <p className="muted">{t("No completeness changes.")}</p>}</div>
            <div className="ev-note">{t("Weight changes are shown separately from actual risk changes — a weight change is not evidence the company's risk worsened. When weights and dimension scores change together, effective_weight is renormalized across available dimensions, so the interaction term is not isolated: this is a change listing, not a precise attribution.")}</div>
          </>
        ) : <div className="empty-note">{t("At least two assessments are needed to compare.")}</div>}
      </section>
    </div>
  )
}
