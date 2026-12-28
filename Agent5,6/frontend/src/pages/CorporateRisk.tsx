import { useEffect, useMemo, useState } from 'react'
import { Building2, CheckCircle2, CircleAlert, Clock3, FileText, LoaderCircle, RefreshCw, ShieldAlert, ShieldCheck } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { AssessmentSnapshot, CorporateAssessment } from '../shared/types'
import { api } from '../shared/services/api'

const DIMENSIONS: [string, string][] = [
  ['financial_risk', 'Financial'],
  ['legal_regulatory_risk', 'Legal'],
  ['reputation_risk', 'Reputation'],
  ['operational_risk', 'Operational'],
  ['transaction_risk', 'Transaction'],
  ['cyber_network_risk', 'Cyber'],
]

const COLORS: Record<string, string> = {
  financial_risk: '#6e96ff',
  legal_regulatory_risk: '#9b7bff',
  reputation_risk: '#f5a524',
  operational_risk: '#52d6b8',
  transaction_risk: '#4fc3f7',
  cyber_network_risk: '#e56a6a',
}

const CONF_COLORS = { verified: '#52d6b8', unverified: '#f5a524', contradictory: '#e56a6a', missing: '#3a4c60' }

export default function CorporateRisk() {
  const [assessment, setAssessment] = useState<CorporateAssessment | null>(null)
  const [history, setHistory] = useState<AssessmentSnapshot[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [weights, setWeights] = useState<Record<string, number>>(() =>
    Object.fromEntries(DIMENSIONS.map(([k]) => [k, 100 / 6])),
  )

  const loadDemo = async () => {
    setBusy(true); setError('')
    try {
      const result = await api.demoAssessment()
      setAssessment(result)
      const snapshots = await api.corporateHistory(result.entity_id)
      setHistory(snapshots)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not load the mock assessment')
    } finally { setBusy(false) }
  }

  useEffect(() => { void loadDemo() }, [])

  const weightTotal = Object.values(weights).reduce((a, b) => a + b, 0)
  const weightValid = Math.abs(weightTotal - 100) < 0.01

  const preview = async () => {
    if (!assessment || !weightValid) return
    setBusy(true); setError('')
    try {
      const fractionWeights = Object.fromEntries(Object.entries(weights).map(([k, v]) => [k, v / 100]))
      const dimensionScores: Record<string, number | null> = Object.fromEntries(
        DIMENSIONS.map(([k]) => [k, assessment.dimension_scores.find((d) => d.dimension_id === k)?.score ?? null]),
      )
      const result = await api.assessCorporate(assessment.entity_id, { weights: fractionWeights, dimension_scores: dimensionScores })
      setAssessment(result)
      setHistory(await api.corporateHistory(result.entity_id))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Preview failed')
    } finally { setBusy(false) }
  }

  const radarData = useMemo(
    () => (assessment?.dimension_scores ?? []).map((d) => ({ dimension: DIMENSIONS.find(([k]) => k === d.dimension_id)?.[1] ?? d.dimension_id, score: d.score ?? 0 })),
    [assessment],
  )

  const contributionData = useMemo(
    () => (assessment?.dimension_scores ?? []).filter((d) => d.weighted_contribution != null).map((d) => ({
      name: DIMENSIONS.find(([k]) => k === d.dimension_id)?.[1] ?? d.dimension_id,
      dimension_id: d.dimension_id,
      score: d.score,
      weight: d.weight,
      contribution: d.weighted_contribution,
    })),
    [assessment],
  )

  const confidenceData = useMemo(() => {
    const c = assessment?.evidence_confidence
    if (!c) return []
    return [
      { name: 'Verified', value: c.verified_count, color: CONF_COLORS.verified },
      { name: 'Unverified', value: c.unverified_count, color: CONF_COLORS.unverified },
      { name: 'Contradictory', value: c.contradictory_count, color: CONF_COLORS.contradictory },
      { name: 'Missing', value: c.missing_dimensions.length, color: CONF_COLORS.missing },
    ].filter((x) => x.value > 0)
  }, [assessment])

  const trendData = useMemo(
    () => history.map((s, i) => ({ index: i + 1, score: s.risk_score ?? 0, level: s.risk_level })),
    [history],
  )

  if (!assessment) {
    return <div className="page-content"><div className="panel empty-state"><span className="empty-icon"><Building2 size={25} /></span><h3>Corporate risk assessment</h3><p>{busy ? 'Loading mock assessment…' : error || 'Run the mock assessment to view the six-dimension risk profile.'}</p><button className="primary-button" onClick={loadDemo} disabled={busy}>{busy ? <LoaderCircle className="spin" size={17} /> : <>Load mock assessment <RefreshCw size={15} /></>}</button></div></div>
  }

  const score = assessment.risk_score
  const conf = assessment.evidence_confidence
  const levelKey = assessment.risk_level.split(' ')[0].toLowerCase()

  return (
    <div className="corporate-layout">
      <div className="welcome-row">
        <div>
          <h2>Corporate Risk Assessment <span className="mock-badge">MOCK DATA</span></h2>
          <p>Six-dimension corporate risk scoring with independent evidence confidence. Not a real company assessment.</p>
        </div>
        <button className="primary-button" onClick={loadDemo} disabled={busy}>{busy ? <LoaderCircle className="spin" size={16} /> : <><RefreshCw size={15} /> Reload mock</>}</button>
      </div>

      {error && <div className="error-box">{error}</div>}

      <section className="corp-grid">
        <div className="panel corp-overview">
          <div className="panel-head"><div><h3>Overview</h3><p>{assessment.entity_id} · {assessment.model_version}</p></div><span className={`risk-badge ${levelKey}`}>{assessment.risk_level}</span></div>
          <div className="corp-score-row">
            <div className="corp-score">{score === null ? 'N/A' : score}<small>/100</small></div>
            <div className="corp-facts">
              <span><b>Evidence confidence</b> {Math.round(conf.confidence_score * 100)}% · {conf.confidence_level}</span>
              <span><b>Completeness</b> {assessment.completeness_status}</span>
              <span><b>Status</b> {assessment.status}</span>
              <span><b>Updated</b> {new Date(assessment.created_at).toLocaleString()}</span>
            </div>
          </div>
          <div className="corp-meter"><i style={{ width: `${score ?? 0}%` }} /></div>
          <div className="provider-pills"><span><ShieldAlert size={14} /> Thresholds: PENDING_APPROVAL</span><span><ShieldCheck size={14} /> Severity mapping: PENDING_APPROVAL</span></div>
        </div>

        <div className="panel"><div className="panel-head"><div><h3>Six-dimension risk</h3><p>Radar of per-dimension scores (0–100)</p></div></div><div style={{ height: 260 }}><ResponsiveContainer width="100%" height="100%"><RadarChart data={radarData} outerRadius="72%"><PolarGrid stroke="#203143" /><PolarAngleAxis dataKey="dimension" tick={{ fill: '#74889b', fontSize: 11 }} /><PolarRadiusAxis domain={[0, 100]} tick={{ fill: '#3a4c60', fontSize: 9 }} /><Radar dataKey="score" stroke="#6e96ff" fill="#6e96ff" fillOpacity={0.3} /><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} /></RadarChart></ResponsiveContainer></div></div>

        <div className="panel"><div className="panel-head"><div><h3>Risk contribution</h3><p>Weighted contribution per dimension</p></div></div><div style={{ height: 260 }}><ResponsiveContainer width="100%" height="100%"><BarChart data={contributionData} layout="vertical" margin={{ left: 8, right: 16 }}><CartesianGrid stroke="#203143" horizontal={false} /><XAxis type="number" tick={{ fill: '#74889b', fontSize: 10 }} /><YAxis type="category" dataKey="name" width={86} tick={{ fill: '#74889b', fontSize: 11 }} /><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} formatter={(_value: number, _name: string, item: any) => [`score ${item?.payload?.score}/100 · weight ${Math.round((item?.payload?.weight ?? 0) * 100)}%`, 'Contribution']} /><Bar dataKey="contribution" radius={[0, 4, 4, 0]}>{contributionData.map((d) => <Cell key={d.dimension_id} fill={COLORS[d.dimension_id] ?? '#6e96ff'} />)}</Bar></BarChart></ResponsiveContainer></div></div>

        <div className="panel"><div className="panel-head"><div><h3>Evidence confidence</h3><p>Independent of the risk score</p></div><b className="corp-conf">{Math.round(conf.confidence_score * 100)}%</b></div><div style={{ height: 200 }}><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={confidenceData} dataKey="value" nameKey="name" innerRadius={50} outerRadius={75} paddingAngle={2}>{confidenceData.map((entry) => <Cell key={entry.name} fill={entry.color} />)}</Pie><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} /><Legend wrapperStyle={{ fontSize: 11, color: '#74889b' }} /></PieChart></ResponsiveContainer></div><div className="conf-flags">{conf.human_review_flags.map((f) => <span key={f}><CircleAlert size={13} /> {f}</span>)}</div></div>

        <div className="panel"><div className="panel-head"><div><h3>Historical trend</h3><p>Snapshot scores across assessments</p></div></div><div style={{ height: 200 }}><ResponsiveContainer width="100%" height="100%">{trendData.length > 0 ? <LineChart data={trendData}><CartesianGrid stroke="#203143" /><XAxis dataKey="index" tick={{ fill: '#74889b', fontSize: 10 }} /><YAxis domain={[0, 100]} tick={{ fill: '#74889b', fontSize: 10 }} /><Tooltip contentStyle={{ background: '#142536', border: '1px solid #2b3d50', borderRadius: 8 }} /><Line type="monotone" dataKey="score" stroke="#52d6b8" strokeWidth={2} dot={{ r: 3 }} /></LineChart> : <div className="empty-note">No history yet.</div>}</ResponsiveContainer></div></div>

        <div className="panel"><div className="panel-head"><div><h3>Risk event timeline</h3><p>Events grouped by dimension</p></div></div><div className="timeline">{assessment.events.map((e) => <div className="timeline-row" key={e.event_id}><span className="timeline-dot" style={{ background: COLORS[e.dimension_id ?? ''] ?? '#4c5d70' }} /><div className="timeline-body"><b>{e.event_type.replace(/_/g, ' ')}</b><small>{e.dimension_id ?? 'unclassified'} · {new Date(e.event_time).toLocaleString()}</small>{e.description && <p>{e.description}</p>}</div><span className="timeline-ev">{e.evidence_ids.length} evidence</span></div>)}</div></div>

        <div className="panel"><div className="panel-head"><div><h3>Risk preferences</h3><p>Adjust six-dimension weights</p></div><span className={weightValid ? 'weight-ok' : 'weight-bad'}>{weightTotal.toFixed(1)}%</span></div><div className="weight-sliders">{DIMENSIONS.map(([key, label]) => <label className="slider-row" key={key}><span className="slider-label"><b>{label}</b></span><input type="range" min="0" max="100" step="0.5" value={weights[key]} onChange={(e) => setWeights({ ...weights, [key]: Number(e.target.value) })} /><span className="slider-value">{weights[key].toFixed(1)}%</span></label>)}</div><div className="editor-footer"><span>{weightValid ? <><ShieldCheck size={15} /> Weights total 100% — ready to preview</> : <><CircleAlert size={15} /> Weights must total 100%</>}</span><button className="primary-button" onClick={preview} disabled={!weightValid || busy}>{busy ? <LoaderCircle className="spin" size={15} /> : 'Preview assessment'}</button></div></div>

        <div className="panel"><div className="panel-head"><div><h3>Risk explanation</h3><p>Rule-based, evidence-grounded</p></div><FileText size={16} /></div><p className="corp-summary">{assessment.report.executive_summary}</p>{assessment.report.key_risk_drivers.length > 0 && <div className="drivers">{assessment.report.key_risk_drivers.map((d) => <span key={d.dimension_id} className="driver-chip">{d.dimension_name} <b>{d.weighted_contribution.toFixed(1)}</b></span>)}</div>}<div className="report-lists"><div><b>Missing information</b>{assessment.report.missing_information.map((m) => <p key={m}><Clock3 size={13} /> {m}</p>)}</div><div><b>Recommended attention</b>{assessment.report.recommended_attention.map((m) => <p key={m}><CheckCircle2 size={13} /> {m}</p>)}</div></div></div>
      </section>
    </div>
  )
}
