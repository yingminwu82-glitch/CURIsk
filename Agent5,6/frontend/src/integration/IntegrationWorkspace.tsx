import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  BellRing,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Database,
  FileSearch,
  Gauge,
  HelpCircle,
  History,
  Layers,
  Loader2,
  MinusCircle,
  Play,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Siren,
  TrendingUp,
  XCircle,
  type LucideIcon,
} from 'lucide-react'
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from 'recharts'
import { integrationApi } from './api'
import { dict, type Dict, type Lang } from './i18n'
import { useSystemLanguage } from '../shared/i18n/systemLanguage'
import SystemLanguageSwitcher from '../shared/i18n/SystemLanguageSwitcher'
import GuidedTour from '../shared/onboarding/GuidedTour'
import { TOURS } from '../shared/onboarding/tours'
import { useGuidedTour } from '../shared/onboarding/useGuidedTour'
import type {
  Assessment,
  DimensionScore,
  EntityEntry,
  HumanReviewItem,
  ImpactAssessment,
  ImpactFinding,
  OrchestratorTaskDetail,
  PipelineStep,
  RecommendedAction,
  RunEvidence,
  RunRecord,
  RunResult,
  RunSummary,
  StepName,
  StepStatus,
} from './types'
import './IntegrationWorkspace.css'

const STEP_ORDER: StepName[] = ['collect', 'match', 'detect', 'verify', 'ingest', 'assess', 'impact', 'alert']

const STEP_ICON: Record<StepName, LucideIcon> = {
  collect: FileSearch,
  match: Search,
  detect: Siren,
  verify: ShieldCheck,
  ingest: Database,
  assess: Gauge,
  impact: Layers,
  alert: BellRing,
}

const STATUS_ICON: Record<StepStatus, LucideIcon> = {
  pending: Clock,
  running: Loader2,
  success: CheckCircle2,
  failed: XCircle,
  skipped: MinusCircle,
}

// Which agent owns each pipeline step, and which steps C Orchestrator drives
// (in external mode) through the gateway before the gateway finishes the chain.
const STEP_AGENT: Record<StepName, Record<Lang, string>> = {
  collect: {
    zh: 'Agent 1 · 信息监测',
    'zh-TW': 'Agent 1 · 資訊監測',
    en: 'Agent 1 · Information Monitoring',
  },
  match: {
    zh: 'Agent 2 · 实体情报',
    'zh-TW': 'Agent 2 · 實體情報',
    en: 'Agent 2 · Entity Intelligence',
  },
  detect: {
    zh: 'Agent 3 · 事件检测',
    'zh-TW': 'Agent 3 · 事件偵測',
    en: 'Agent 3 · Event Detection',
  },
  verify: {
    zh: 'Agent 4 · 证据验证',
    'zh-TW': 'Agent 4 · 證據核驗',
    en: 'Agent 4 · Evidence Verification',
  },
  ingest: {
    zh: 'Member C · 数据入库',
    'zh-TW': 'Member C · 資料入庫',
    en: 'Member C · Persistence',
  },
  assess: {
    zh: 'Agent 5 · 风险评估',
    'zh-TW': 'Agent 5 · 風險評估',
    en: 'Agent 5 · Corporate Risk Assessment',
  },
  impact: {
    zh: 'Agent 6 · 影响评估',
    'zh-TW': 'Agent 6 · 影響評估',
    en: 'Agent 6 · Impact Assessment',
  },
  alert: {
    zh: 'Agent 6 · 预警评估',
    'zh-TW': 'Agent 6 · 預警評估',
    en: 'Agent 6 · Alert Evaluation',
  },
}
const ORCHESTRATOR_STEPS: ReadonlySet<StepName> = new Set<StepName>(['collect', 'match', 'detect', 'verify'])

function agentLabel(lang: Lang, name: StepName): string {
  return STEP_AGENT[name][lang]
}

function shortAgent(agent: string | undefined): string {
  if (!agent) return ''
  const idx = agent.indexOf('·')
  return (idx > 0 ? agent.slice(0, idx) : agent).trim()
}

function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : String(e)
}

function fmtNum(n: number | null | undefined, digits = 1): string {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  return Number(n).toFixed(digits)
}

function fmtDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '—'
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${Math.round(ms)}ms`
}

function fmtTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  const pad = (v: number) => String(v).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return iso.slice(0, 10)
}

function fmtText(value: unknown, fallback = '—'): string {
  if (value === null || value === undefined || value === '') return fallback
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (typeof value === 'number') return Number.isInteger(value) ? String(value) : value.toFixed(4)
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map((v) => fmtText(v, '')).filter(Boolean).join(', ') || fallback
  try {
    const s = JSON.stringify(value)
    return s.length > 180 ? `${s.slice(0, 177)}…` : s
  } catch {
    return String(value)
  }
}

function levelLabel(t: Dict, raw: string | null | undefined): string {
  if (!raw) return t.notAvailable
  return t.level[raw] ?? raw
}

function dimLabel(t: Dict, dimensionId: string, fallback?: string): string {
  return t.dim[dimensionId] ?? fallback ?? dimensionId
}

function badgeTone(value: string | null | undefined): 'good' | 'warn' | 'bad' | 'info' | 'neutral' {
  const v = (value || '').toUpperCase()
  if (['CRITICAL', 'HIGH', 'FAILED', 'REJECTED', 'CONTRADICTED'].includes(v)) return 'bad'
  if (
    ['MEDIUM', 'LIMITED', 'MODERATE', 'PENDING', 'PENDING_APPROVAL', 'PENDING_HUMAN_REVIEW', 'PARTIAL', 'SKIPPED', 'WAITING_REVIEW', 'AMBIGUOUS', 'UNVERIFIED', 'UNMATCHED'].includes(v)
  ) {
    return 'warn'
  }
  if (['LOW', 'MINIMAL', 'ADEQUATE', 'OK', 'SUCCESS', 'COMPLETED', 'VERIFIED', 'MATCHED', 'ACTIVE', 'CONFIRMED', 'NOT_REQUIRED'].includes(v)) {
    return 'good'
  }
  if (['RUNNING', 'PLANNED', 'PLANNING'].includes(v)) return 'info'
  return 'neutral'
}

function runStatusLabel(t: Dict, status: string): string {
  switch (status) {
    case 'running':
      return t.run_running
    case 'ok':
      return t.run_ok
    case 'partial':
      return t.run_partial
    case 'failed':
      return t.run_failed
    case 'waiting_review':
      return t.run_waiting_review
    case 'completed':
      return t.run_completed
    default:
      return status || t.notAvailable
  }
}

function stepNameLabel(t: Dict, name: StepName): string {
  switch (name) {
    case 'collect':
      return t.step_collect
    case 'match':
      return t.step_match
    case 'detect':
      return t.step_detect
    case 'verify':
      return t.step_verify
    case 'ingest':
      return t.step_ingest
    case 'assess':
      return t.step_assess
    case 'impact':
      return t.step_impact
    case 'alert':
      return t.step_alert
  }
}

function stepStatusLabel(t: Dict, status: StepStatus): string {
  switch (status) {
    case 'pending':
      return t.status_pending
    case 'running':
      return t.status_running
    case 'success':
      return t.status_success
    case 'failed':
      return t.status_failed
    case 'skipped':
      return t.status_skipped
  }
}

function stepSummaryText(step: PipelineStep, t: Dict): string {
  const s = step.summary || {}
  const n = (key: string): number | null => (typeof s[key] === 'number' ? (s[key] as number) : null)
  switch (step.name) {
    case 'collect': {
      const sources = Array.isArray(s.sources) ? (s.sources as { status?: string }[]) : []
      const okSources = sources.filter((x) => x && x.status === 'ok').length
      return `${okSources}/${sources.length} · ${step.output_count} docs`
    }
    case 'match':
      return `${n('documents_matched') ?? step.output_count} matched · ${n('matches') ?? 0} matches`
    case 'detect':
      return `${n('events_created') ?? step.output_count} events · ${n('review_items') ?? 0} review`
    case 'verify':
      return `${n('events') ?? step.input_count} events → ${n('evidence') ?? step.output_count} evidence`
    case 'ingest': {
      const evSkipped = Array.isArray(s.events_skipped_existing) ? (s.events_skipped_existing as unknown[]).length : 0
      const evdSkipped = Array.isArray(s.evidence_skipped_existing) ? (s.evidence_skipped_existing as unknown[]).length : 0
      return `+${n('events_ingested') ?? 0} events, +${n('evidence_ingested') ?? 0} evidence · skipped ${evSkipped + evdSkipped} existing`
    }
    case 'assess':
      return `score ${fmtNum(n('risk_score'), 1)} · ${levelLabel(t, s.risk_level as string | null)}`
    case 'impact':
      return `${levelLabel(t, s.overall_impact_level as string | null)} · conf ${fmtText(s.overall_confidence)}`
    case 'alert':
      return `${n('alerts_created') ?? step.output_count} alerts · review ${s.manual_review_required ? t.yes : t.no}`
    default:
      return `${step.input_count} → ${step.output_count}`
  }
}

function pendingSteps(): PipelineStep[] {
  return STEP_ORDER.map((name) => ({
    name,
    status: 'pending' as StepStatus,
    duration_ms: 0,
    input_count: 0,
    output_count: 0,
    summary: {},
    reason: null,
    error: null,
  }))
}

interface Props {
  onBack: () => void
  onOpenView?: (view: string) => void
}

export default function IntegrationWorkspace({ onBack, onOpenView }: Props) {
  const systemLanguage = useSystemLanguage()
  const lang: Lang = systemLanguage === 'en' ? 'en' : systemLanguage === 'zh-TW' ? 'zh-TW' : 'zh'
  const t = dict[lang]
  const tour = useGuidedTour('integration')

  const [entities, setEntities] = useState<EntityEntry[]>([])
  const [entityId, setEntityId] = useState('')
  const [companyInput, setCompanyInput] = useState('')
  const [run, setRun] = useState<RunRecord | null>(null)
  const [history, setHistory] = useState<RunSummary[]>([])
  const [reviews, setReviews] = useState<HumanReviewItem[]>([])
  const [gatewayMode, setGatewayMode] = useState<string>('')
  const [ciMode, setCiMode] = useState<string>('')
  const [booting, setBooting] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [runError, setRunError] = useState('')
  const [orchError, setOrchError] = useState('')
  const [running, setRunning] = useState(false)
  const [orchTask, setOrchTask] = useState<OrchestratorTaskDetail | null>(null)
  const [selectedStep, setSelectedStep] = useState<StepName | null>(null)
  const timerRef = useRef<number | null>(null)

  const selectedEntity = useMemo(
    () => entities.find((e) => e.c_entity_id === entityId) ?? null,
    [entities, entityId],
  )

  const entityReviews = useMemo(
    () => reviews.filter((r) => !entityId || r.entity_id === entityId),
    [reviews, entityId],
  )

  const stopPolling = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current)
      timerRef.current = null
    }
  }, [])

  const refreshSide = useCallback(async () => {
    const [runs, pending, cHealth] = await Promise.all([
      integrationApi.listRuns().catch(() => ({ runs: [] as RunSummary[] })),
      integrationApi.pendingReviews().catch(() => [] as HumanReviewItem[]),
      integrationApi.cHealth().catch(() => null),
    ])
    setHistory(runs.runs || [])
    setReviews(Array.isArray(pending) ? pending : [])
    if (cHealth?.orchestrator_agent_mode) setCiMode(cHealth.orchestrator_agent_mode)
  }, [])

  const loadInitial = useCallback(async () => {
    setBooting(true)
    setLoadError('')
    try {
      const [ents, health] = await Promise.all([integrationApi.entities(), integrationApi.gatewayHealth()])
      const list = Array.isArray(ents) ? ents : []
      setEntities(list)
      setGatewayMode(health.status === 'ok' ? 'external' : `external · degraded`)
      const preferred = list.find((e) => e.c_entity_id === 'ent_xinghe_001') ?? list[0]
      if (preferred) {
        setEntityId(preferred.c_entity_id)
        setCompanyInput(preferred.company_name)
      }
      await refreshSide()
    } catch (e) {
      setLoadError(errorMessage(e))
    } finally {
      setBooting(false)
    }
  }, [refreshSide])

  useEffect(() => {
    void loadInitial()
    return () => stopPolling()
  }, [loadInitial, stopPolling])

  const pollRun = useCallback(
    (runId: string) => {
      const tick = async () => {
        try {
          const rec = await integrationApi.getRun(runId)
          setRun(rec)
          if (rec.status === 'running') {
            timerRef.current = window.setTimeout(() => void tick(), 300)
          } else {
            setRunning(false)
            await refreshSide()
          }
        } catch (e) {
          setRunError(errorMessage(e))
          setRunning(false)
        }
      }
      timerRef.current = window.setTimeout(() => void tick(), 200)
    },
    [refreshSide],
  )

  const chooseCompany = (value: string) => {
    setCompanyInput(value)
    const needle = value.trim().toLowerCase()
    const found = entities.find(
      (e) =>
        e.c_entity_id.toLowerCase() === needle ||
        e.company_name.toLowerCase() === needle ||
        (e.aliases || []).some((a) => a.toLowerCase() === needle),
    )
    if (found) setEntityId(found.c_entity_id)
  }

  const handleRun = async () => {
    if (!selectedEntity || running) return
    setRunError('')
    setOrchError('')
    setSelectedStep(null)
    setRunning(true)
    // 1) C Orchestrator (external mode) drives collect/match/detect/verify via the
    //    gateway and pauses for human review when a high-risk alert is raised.
    //    It runs before the gateway full pipeline so new events/evidence reach the
    //    orchestrator's review rules (the gateway pipeline is idempotent afterwards).
    try {
      const task = await integrationApi.createOrchestratorTask({
        goal: 'Investigate corporate risk',
        company_name: selectedEntity.company_name,
      })
      setOrchTask(task)
      await refreshSide()
    } catch (e) {
      setOrchError(errorMessage(e))
    }
    // 2) Gateway 8-step pipeline (collect → ... → alert evaluation).
    try {
      const started = await integrationApi.runSync({
        c_entity_id: selectedEntity.c_entity_id,
        company_name: selectedEntity.company_name,
      })
      setRun(started)
      if (started.status === 'running') {
        pollRun(started.run_id)
      } else {
        setRunning(false)
        await refreshSide()
      }
    } catch (e) {
      setRunError(errorMessage(e))
      setRunning(false)
    }
  }

  const openHistoryRun = async (runId: string) => {
    if (running) return
    stopPolling()
    setRunError('')
    setOrchError('')
    setSelectedStep(null)
    try {
      const rec = await integrationApi.getRun(runId)
      setRun(rec)
      if (rec.status === 'running') {
        setRunning(true)
        pollRun(rec.run_id)
      }
    } catch (e) {
      setRunError(errorMessage(e))
    }
  }

  const steps = useMemo(() => {
    if (!run) return pendingSteps()
    const current = run.steps && run.steps.length ? run.steps : []
    const byName = new Map(current.map((s) => [s.name, s]))
    return STEP_ORDER.map((name) => byName.get(name) ?? pendingSteps().find((s) => s.name === name)!)
  }, [run])

  const result: RunResult | null = run?.result ?? null
  const activeStep = selectedStep ? steps.find((s) => s.name === selectedStep) ?? null : null
  const assessment: Assessment | null = result?.assessment ?? null
  const impact: ImpactAssessment | null = result?.impact ?? null
  const alerts = result?.alerts ?? null
  const confidence = assessment?.evidence_confidence ?? null
  const createdAlerts = alerts?.created ?? []
  const gatewayReview = result?.manual_review ?? null
  const reviewPending = entityReviews.length > 0 || Boolean(gatewayReview?.required)

  const radarData = useMemo(
    () =>
      (assessment?.dimension_scores ?? []).map((d) => ({
        dim: dimLabel(t, d.dimension_id, d.dimension_name),
        score: d.score === null || d.score === undefined ? 0 : d.score,
        raw: d.score,
      })),
    [assessment, t],
  )

  const statusIcon = (status: StepStatus) => {
    const Icon = STATUS_ICON[status] ?? Clock
    return <Icon size={13} className={status === 'running' ? 'iw-spin' : undefined} />
  }

  return (
    <div className="iw-shell">
      <header className="iw-header" data-tour="iw-header">
        <button className="iw-back" onClick={onBack} type="button">
          <ArrowLeft size={15} /> {t.back}
        </button>
        <div className="iw-title">
          <div className="iw-mark">
            <Layers size={18} />
          </div>
          <div>
            <b>{t.title}</b>
            <small>{t.subtitle}</small>
          </div>
        </div>
        <div className="iw-header-right">
          <span className={`iw-pill ${ciMode === 'external' ? 'ok' : 'muted'}`} data-testid="iw-ci-mode">
            {t.orchestratorMode}: {ciMode || '—'}
          </span>
          <span className={`iw-pill ${gatewayMode === 'external' ? 'ok' : 'warn'}`} data-testid="iw-gateway-mode">
            {t.pipelineMode}: {gatewayMode || '—'}
          </span>
          <SystemLanguageSwitcher />
          <button className="iw-icon-btn" type="button" onClick={tour.start} data-testid="integration-guide-button">
            <HelpCircle size={15} /> {t.guide}
          </button>
          <button className="iw-icon-btn" type="button" onClick={() => void loadInitial()} disabled={booting}>
            <RefreshCw size={15} className={booting ? 'iw-spin' : undefined} /> {t.refresh}
          </button>
        </div>
      </header>

      {loadError && (
        <div style={{ padding: '14px 22px 0' }}>
          <div className="iw-banner error" role="alert">
            {t.loadError}: {loadError}
          </div>
        </div>
      )}
      {runError && (
        <div style={{ padding: '14px 22px 0' }}>
          <div className="iw-banner error" role="alert" data-testid="iw-run-error">
            {t.runError}: {runError}
          </div>
        </div>
      )}
      {orchError && (
        <div style={{ padding: '14px 22px 0' }}>
          <div className="iw-banner error" role="alert" data-testid="iw-orch-error">
            {t.orchestratorTask}: {orchError}
          </div>
        </div>
      )}

      <main className="iw-main">
        {/* ---------------- Control / Workspace entry ---------------- */}
        <section className="iw-card iw-controls" data-tour="iw-controls">
          <div className="iw-card-title">
            <Building2 size={15} /> {t.enterprise}
            <small>{t.clickToExpand}</small>
          </div>
          <div className="iw-control-row">
            <div className="iw-field">
              <label htmlFor="iw-company">{t.selectEntity}</label>
              <input
                id="iw-company"
                className="iw-input"
                list="iw-entity-list"
                value={companyInput}
                onChange={(e) => chooseCompany(e.target.value)}
                placeholder={t.selectEntity}
                disabled={booting || running}
                data-testid="iw-company-input"
              />
              <datalist id="iw-entity-list">
                {entities.map((e) => (
                  <option key={e.c_entity_id} value={e.company_name}>
                    {e.c_entity_id} · {e.a_entity_id}
                  </option>
                ))}
              </datalist>
            </div>
            <button
              className="iw-btn iw-btn-primary"
              type="button"
              onClick={() => void handleRun()}
              disabled={!selectedEntity || running || booting}
              data-testid="iw-run-btn"
            >
              {running ? <Loader2 size={16} className="iw-spin" /> : <Play size={16} />}
              {running ? t.running : t.run}
            </button>
          </div>
          <div className="iw-hint">{t.orchestratorHint}</div>
          {companyInput.trim() && !selectedEntity && !booting && (
            <div className="iw-reason error">{t.companyNotFound}</div>
          )}

          <div className="iw-meta-grid">
            <div className="iw-meta-item">
              <span>{t.runStatus}</span>
              <b data-testid="iw-run-status">
                {run ? (
                  <span className={`iw-badge ${badgeTone(run.status)}`}>{runStatusLabel(t, run.status)}</span>
                ) : (
                  <span className="iw-muted">{t.noRunYet}</span>
                )}
              </b>
            </div>
            <div className="iw-meta-item">
              <span>{t.lastRun}</span>
              <b>{run ? fmtTime(run.finished_at || run.started_at) : t.notAvailable}</b>
            </div>
            <div className="iw-meta-item">
              <span>{t.entityId} / {t.aEntityId}</span>
              <b className="mono">
                {selectedEntity ? `${selectedEntity.c_entity_id} → ${selectedEntity.a_entity_id}` : t.notAvailable}
              </b>
            </div>
            <div className="iw-meta-item">
              <span>{t.orchestratorTask}</span>
              <b data-testid="iw-orch-task-status">
                {orchTask ? (
                  <span className={`iw-badge ${badgeTone(orchTask.status)}`}>{runStatusLabel(t, orchTask.status)}</span>
                ) : (
                  <span className="iw-muted">{t.notAvailable}</span>
                )}
              </b>
            </div>
          </div>

          <div>
            <div className="iw-card-title" style={{ marginTop: 4, marginBottom: 8 }}>
              <History size={14} /> {t.history}
              <small>{history.length}</small>
            </div>
            {history.length === 0 ? (
              <div className="iw-muted">{t.historyEmpty}</div>
            ) : (
              <div className="iw-history">
                {history.map((h) => (
                  <div
                    className={`iw-history-row ${run?.run_id === h.run_id ? 'current' : ''}`}
                    key={h.run_id}
                    data-testid="iw-history-row"
                  >
                    <span className={`iw-badge ${badgeTone(h.status)}`}>{runStatusLabel(t, h.status)}</span>
                    <span className="mono">{h.run_id}</span>
                    <span className="grow">
                      {h.company_name || h.entity_id} · {fmtTime(h.finished_at || h.started_at)}
                      {h.risk_score !== null && h.risk_score !== undefined
                        ? ` · ${t.kpiRiskScore} ${fmtNum(h.risk_score, 1)} (${levelLabel(t, h.risk_level)})`
                        : ''}
                    </span>
                    <button
                      className="iw-btn iw-btn-ghost iw-btn-sm"
                      type="button"
                      onClick={() => void openHistoryRun(h.run_id)}
                      disabled={running}
                    >
                      {t.view}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </section>

        {/* ---------------- Pipeline visualization ---------------- */}
        <section className="iw-card" data-testid="iw-pipeline" data-tour="iw-pipeline">
          <div className="iw-card-title">
            <Activity size={15} /> {t.pipelineVisualization}
            <small>{run ? `${run.run_id} · ${fmtTime(run.started_at)}` : t.clickToExpand}</small>
          </div>
          <div className="iw-bands">
            <div className="iw-band orch">
              <ClipboardCheck size={12} /> {t.bandOrchestrator}
            </div>
            <div className="iw-band gateway">
              <Layers size={12} /> {t.bandGateway}
            </div>
          </div>
          <div className="iw-steps">
            {steps.map((step, index) => {
              const Icon = STEP_ICON[step.name]
              return (
                <button
                  key={step.name}
                  type="button"
                  className={`iw-step status-${step.status} ${selectedStep === step.name ? 'selected' : ''}`}
                  onClick={() => setSelectedStep(selectedStep === step.name ? null : step.name)}
                  data-testid={`iw-step-${step.name}`}
                  data-status={step.status}
                >
                  <div className="iw-step-head">
                    <span className="iw-step-icon">
                      <Icon size={16} />
                    </span>
                    <span className="iw-step-idx">{String(index + 1).padStart(2, '0')}</span>
                  </div>
                  <div className="iw-step-name">{stepNameLabel(t, step.name)}</div>
                  <div className="iw-step-agent">
                    <span>{agentLabel(lang, step.name)}</span>
                    {ORCHESTRATOR_STEPS.has(step.name) && (
                      <span className="iw-orch-tag">{t.orchestratorTag}</span>
                    )}
                  </div>
                  <span className={`iw-step-status iw-st-${step.status}`}>
                    {statusIcon(step.status)} {stepStatusLabel(t, step.status)}
                  </span>
                  <div className="iw-step-metrics">
                    <span>
                      {t.duration} <b>{fmtDuration(step.duration_ms)}</b>
                    </span>
                    <span>
                      {t.inputCount} <b>{step.input_count}</b> · {t.outputCount} <b>{step.output_count}</b>
                    </span>
                  </div>
                  <div className="iw-step-summary">
                    {step.status === 'failed' && step.error
                      ? `${t.failReason}: ${step.error}`
                      : step.status === 'skipped' && step.reason
                        ? `${t.skipReason}: ${step.reason}`
                        : step.status === 'pending'
                          ? t.status_pending
                          : step.status === 'running'
                            ? t.status_running
                            : stepSummaryText(step, t)}
                  </div>
                </button>
              )
            })}
          </div>

          {activeStep && (
            <div className="iw-step-detail" data-testid="iw-step-detail">
              <div className="iw-step-detail-head">
                <span className={`iw-badge iw-st-${activeStep.status}`}>
                  {statusIcon(activeStep.status)} {stepStatusLabel(t, activeStep.status)}
                </span>
                <b>
                  {stepNameLabel(t, activeStep.name)} · {t.stepDetail}
                </b>
              </div>
              <div className="iw-kv">
                <div>
                  <span>{t.stepAgent}</span>
                  <b>{agentLabel(lang, activeStep.name)}</b>
                </div>
                <div>
                  <span>{t.stepOwner}</span>
                  <b>
                    {ORCHESTRATOR_STEPS.has(activeStep.name) ? t.ownerOrchestrator : t.ownerGateway}
                  </b>
                </div>
                <div>
                  <span>{t.duration}</span>
                  <b>{fmtDuration(activeStep.duration_ms)}</b>
                </div>
                <div>
                  <span>{t.inputCount}</span>
                  <b>{activeStep.input_count}</b>
                </div>
                <div>
                  <span>{t.outputCount}</span>
                  <b>{activeStep.output_count}</b>
                </div>
              </div>
              {activeStep.error && (
                <div className="iw-reason error">
                  {t.failReason}: {activeStep.error}
                </div>
              )}
              {activeStep.reason && !activeStep.error && (
                <div className="iw-reason">
                  {activeStep.status === 'skipped' ? t.skipReason : t.reason}: {activeStep.reason}
                </div>
              )}
              {activeStep.error && activeStep.reason && activeStep.reason !== activeStep.error && (
                <div className="iw-reason">{t.skipReason}: {activeStep.reason}</div>
              )}
              {Object.keys(activeStep.summary || {}).length > 0 ? (
                <>
                  <div className="iw-muted" style={{ marginBottom: 4 }}>
                    {t.rawSummary}
                  </div>
                  <pre className="iw-pre">{JSON.stringify(activeStep.summary, null, 2)}</pre>
                </>
              ) : (
                <div className="iw-muted">{t.noDetail}</div>
              )}
            </div>
          )}
        </section>

        {/* ---------------- Risk intelligence results ---------------- */}
        <section className="iw-stack" data-testid="iw-results" data-tour="iw-results">
          <div className="iw-card-title" style={{ marginBottom: 0 }}>
            <TrendingUp size={15} /> {t.resultsTitle}
            <small>{result ? `${result.task_id} · ${runStatusLabel(t, result.status)}` : ''}</small>
          </div>

          {!result && (
            <div className="iw-card iw-center">
              {run && run.status === 'running' ? (
                <>
                  <Loader2 size={18} className="iw-spin" /> {t.running}
                </>
              ) : (
                <div>
                  <div style={{ fontWeight: 700, color: '#dfe9f3', marginBottom: 6 }}>{t.emptyTitle}</div>
                  <div className="iw-muted">{t.emptyHint}</div>
                </div>
              )}
            </div>
          )}

          {result && (
            <>
              {(result.errors?.length > 0 || result.warnings?.length > 0) && (
                <div className={`iw-banner ${result.errors?.length ? 'error' : 'info'}`}>
                  {result.errors?.length > 0 && (
                    <div>
                      <b>{t.failReason}:</b> {result.errors.join(' | ')}
                    </div>
                  )}
                  {result.warnings?.length > 0 && (
                    <div style={{ marginTop: result.errors?.length ? 4 : 0 }}>
                      <b>{t.reason}:</b> {result.warnings.join(' | ')}
                    </div>
                  )}
                </div>
              )}

              {/* KPI cards */}
              <div className="iw-kpi-grid" data-testid="iw-kpis">
                <div className={`iw-kpi risk-${assessment?.risk_level ?? 'UNKNOWN'}`}>
                  <div className="iw-kpi-top">
                    <span>{t.kpiRiskScore}</span> <Gauge size={15} />
                  </div>
                  <div className="iw-kpi-value" data-testid="iw-risk-score">
                    {fmtNum(assessment?.risk_score, 1)}
                  </div>
                  <div className="iw-kpi-sub">{t.sectionAgent5}</div>
                </div>
                <div className={`iw-kpi risk-${assessment?.risk_level ?? 'UNKNOWN'}`}>
                  <div className="iw-kpi-top">
                    <span>{t.kpiRiskLevel}</span> <ShieldAlert size={15} />
                  </div>
                  <div className="iw-kpi-value" data-testid="iw-risk-level">
                    {levelLabel(t, assessment?.risk_level)}
                  </div>
                  <div className="iw-kpi-sub">{assessment?.risk_level ?? t.notAvailable}</div>
                </div>
                <div className="iw-kpi">
                  <div className="iw-kpi-top">
                    <span>{t.kpiEvidenceConfidence}</span> <ShieldCheck size={15} />
                  </div>
                  <div className="iw-kpi-value" data-testid="iw-evidence-confidence">
                    {fmtNum(confidence?.confidence_score, 3)}
                  </div>
                  <div className="iw-kpi-sub" data-testid="iw-confidence-level">
                    <span className={`iw-badge ${badgeTone(confidence?.confidence_level)}`}>
                      {levelLabel(t, confidence?.confidence_level)}
                    </span>
                    {confidence?.confidence_level ? ` · ${confidence.confidence_level}` : ''}
                  </div>
                </div>
                <div className={`iw-kpi risk-${impact?.overall_impact_level ?? 'UNKNOWN'}`}>
                  <div className="iw-kpi-top">
                    <span>{t.kpiImpactLevel}</span> <Layers size={15} />
                  </div>
                  <div className="iw-kpi-value" data-testid="iw-impact-level">
                    {levelLabel(t, impact?.overall_impact_level)}
                  </div>
                  <div className="iw-kpi-sub">
                    {t.overallConfidence}: {levelLabel(t, impact?.overall_confidence)} ({fmtText(impact?.overall_confidence)})
                  </div>
                </div>
                <div className="iw-kpi">
                  <div className="iw-kpi-top">
                    <span>{t.kpiAlerts}</span> <BellRing size={15} />
                  </div>
                  <div className="iw-kpi-value" data-testid="iw-alert-count">
                    {alerts?.created_count ?? createdAlerts.length}
                  </div>
                  <div className="iw-kpi-sub">
                    {t.alertsSkipped}: {alerts?.skipped_duplicates ?? 0}
                  </div>
                </div>
                <div className="iw-kpi">
                  <div className="iw-kpi-top">
                    <span>{t.kpiManualReview}</span> <ClipboardCheck size={15} />
                  </div>
                  <div className="iw-kpi-value" style={{ fontSize: 17 }} data-testid="iw-manual-review-kpi">
                    {reviewPending ? t.reviewPendingHuman : t.reviewNotRequired}
                  </div>
                  <div className="iw-kpi-sub">
                    {t.pendingReviews}: {entityReviews.length}
                    {gatewayReview ? ` · ${t.gatewaySignal}: ${gatewayReview.status}` : ''}
                  </div>
                </div>
              </div>

              {/* Manual review */}
              <div className="iw-card" data-testid="iw-manual-review">
                <div className="iw-card-title">
                  <ClipboardCheck size={15} /> {t.sectionManualReview}
                  <small>
                    {t.gatewaySignal} + {t.orchestratorSignal}
                  </small>
                </div>
                {reviewPending ? (
                  <div className="iw-review-banner pending">
                    <AlertTriangle size={20} color="#f5c46e" />
                    <div className="grow">
                      <b>{t.reviewPendingHuman}</b>
                      <small>
                        {entityReviews.length > 0
                          ? `${t.manualReviewRequiredReason}: ${entityReviews.map((r) => r.title).join('; ')}`
                          : `${t.manualReviewRequiredReason}: ${gatewayReview?.reason || t.notAvailable}`}
                      </small>
                    </div>
                    {onOpenView && (
                      <button
                        className="iw-btn iw-btn-ghost iw-btn-sm"
                        type="button"
                        onClick={() => onOpenView('reviews')}
                        data-testid="iw-open-reviews"
                      >
                        {t.openReviewCenter}
                      </button>
                    )}
                  </div>
                ) : (
                  <div className="iw-review-banner clear">
                    <CheckCircle2 size={20} color="#57d9a5" />
                    <div className="grow">
                      <b>{t.reviewNotRequired}</b>
                      <small>{gatewayReview?.reason || t.noPendingReviews}</small>
                    </div>
                  </div>
                )}

                <div className="iw-grid-2-eq">
                  <div>
                    <div className="iw-muted" style={{ marginBottom: 6, fontWeight: 700, color: '#a8bacb' }}>
                      {t.orchestratorSignal} ({entityReviews.length})
                    </div>
                    {entityReviews.length === 0 ? (
                      <div className="iw-muted">{t.noPendingReviews}</div>
                    ) : (
                      entityReviews.map((r) => (
                        <div className="iw-review-item" key={r.review_id} data-testid="iw-review-item">
                          <div className="iw-review-item-head">
                            <span className="iw-badge warn">{t.reviewTypes[r.review_type] ?? r.review_type}</span>
                            <b>{r.title}</b>
                            <span className="iw-badge warn" style={{ marginLeft: 'auto' }}>
                              {r.status}
                            </span>
                          </div>
                          {r.detail && <p>{r.detail}</p>}
                          <div className="meta">
                            <span>
                              {t.reviewRef}: {r.ref_id || '—'}
                            </span>
                            <span>{r.review_id}</span>
                            <span>{fmtTime(r.created_at)}</span>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                  <div>
                    <div className="iw-muted" style={{ marginBottom: 6, fontWeight: 700, color: '#a8bacb' }}>
                      {t.gatewaySignal} / {t.orchestratorTask}
                    </div>
                    <div className="iw-dl" style={{ marginBottom: 8 }}>
                      <div>
                        <span>{t.gatewaySignal}</span>
                        <b data-testid="iw-gateway-review-status">{gatewayReview?.status ?? t.notAvailable}</b>
                      </div>
                      <div>
                        <span>{t.manualReviewRequiredReason}</span>
                        <b>{gatewayReview?.reason ?? t.noDetail}</b>
                      </div>
                      <div>
                        <span>{t.reviewRef}</span>
                        <b>{gatewayReview?.alert_ids?.length ? gatewayReview.alert_ids.join(', ') : t.notAvailable}</b>
                      </div>
                      <div>
                        <span>{t.status}</span>
                        <b>{gatewayReview?.source ?? t.notAvailable}</b>
                      </div>
                    </div>
                    {orchTask ? (
                      <div className="iw-review-item" data-testid="iw-orch-task-card">
                        <div className="iw-review-item-head">
                          <b>{t.orchestratorTask}</b>
                          <span className={`iw-badge ${badgeTone(orchTask.status)}`}>
                            {runStatusLabel(t, orchTask.status)}
                          </span>
                          <span className="iw-muted mono" style={{ marginLeft: 'auto' }}>
                            {orchTask.task_id}
                          </span>
                        </div>
                        <p>{orchTask.status === 'waiting_review' ? t.orchestratorWaiting : t.orchestratorFinished}</p>
                        {orchTask.steps && orchTask.steps.length > 0 && (
                          <div className="iw-chip-row">
                            {orchTask.steps
                              .filter((s) => ['collect', 'match', 'detect', 'verify', 'ingest', 'assess', 'impact', 'alert'].includes(s.action))
                              .map((s, i) => (
                                <span
                                  key={`${s.action}-${i}`}
                                  className={`iw-badge ${badgeTone(s.status)}`}
                                  title={s.agent}
                                >
                                  {shortAgent(s.agent) ? `${shortAgent(s.agent)} · ` : ''}
                                  {s.action} · {s.status}
                                </span>
                              ))}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="iw-muted">{t.orchestratorHint}</div>
                    )}
                  </div>
                </div>
              </div>

              {/* Agent 5 + evidence confidence */}
              <div className="iw-grid-2">
                <div className="iw-card" data-testid="iw-agent5">
                  <div className="iw-card-title">
                    <Gauge size={15} /> {t.sectionAgent5}
                    <small>{assessment?.assessment_id ?? assessment?.entity_id ?? ''}</small>
                  </div>
                  <div className="iw-muted" style={{ marginBottom: 8 }}>
                    {t.scoreMethod}
                  </div>
                  <div className="iw-dl" style={{ marginBottom: 10 }}>
                    <div>
                      <span>{t.kpiRiskScore}</span>
                      <b>{fmtNum(assessment?.risk_score, 1)}</b>
                    </div>
                    <div>
                      <span>{t.kpiRiskLevel}</span>
                      <b>
                        <span className={`iw-badge ${badgeTone(assessment?.risk_level)}`}>
                          {levelLabel(t, assessment?.risk_level)} · {assessment?.risk_level ?? '—'}
                        </span>
                      </b>
                    </div>
                    <div>
                      <span>{t.status}</span>
                      <b>{assessment?.status ?? t.notAvailable}</b>
                    </div>
                    <div>
                      <span>{t.weight}</span>
                      <b>{fmtNum(assessment?.weight_coverage, 2)}</b>
                    </div>
                  </div>
                  <div className="iw-grid-2-eq">
                    <div>
                      <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                        {t.radarTitle}
                      </div>
                      {radarData.every((d) => d.raw === null || d.raw === undefined) ? (
                        <div className="iw-empty">{t.radarNoData}</div>
                      ) : (
                        <div className="iw-radar-wrap">
                          <ResponsiveContainer width="100%" height="100%">
                            <RadarChart data={radarData} outerRadius="72%">
                              <PolarGrid stroke="#1f3347" />
                              <PolarAngleAxis dataKey="dim" tick={{ fill: '#9fb4c7', fontSize: 10.5 }} />
                              <PolarRadiusAxis domain={[0, 100]} tick={{ fill: '#526579', fontSize: 10 }} axisLine={false} />
                              <Radar
                                name={t.kpiRiskScore}
                                dataKey="score"
                                stroke="#55d7b9"
                                fill="#55d7b9"
                                fillOpacity={0.28}
                                isAnimationActive={false}
                              />
                              <Tooltip
                                contentStyle={{ background: '#0b1927', border: '1px solid #203246', borderRadius: 8, fontSize: 12 }}
                                labelStyle={{ color: '#e6edf4' }}
                              />
                            </RadarChart>
                          </ResponsiveContainer>
                        </div>
                      )}
                    </div>
                    <div>
                      <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                        {t.dimensionBreakdown}
                      </div>
                      <div className="iw-table-wrap">
                        <table className="iw-table">
                          <thead>
                            <tr>
                              <th>{t.dimension}</th>
                              <th>{t.score}</th>
                              <th>{t.weight}</th>
                              <th>{t.status}</th>
                            </tr>
                          </thead>
                          <tbody>
                            {(assessment?.dimension_scores ?? []).map((d: DimensionScore) => (
                              <tr key={d.dimension_id}>
                                <td>{dimLabel(t, d.dimension_id, d.dimension_name)}</td>
                                <td>{d.score === null || d.score === undefined ? t.notAvailable : fmtNum(d.score, 1)}</td>
                                <td>{fmtNum(d.weight, 3)}</td>
                                <td>
                                  <span className={`iw-badge ${badgeTone(d.status)}`}>{d.status}</span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="iw-card" data-testid="iw-confidence">
                  <div className="iw-card-title">
                    <ShieldCheck size={15} /> {t.sectionConfidence}
                  </div>
                  <div className="iw-dl" style={{ marginBottom: 10 }}>
                    <div>
                      <span>{t.confidenceScore}</span>
                      <b>{fmtNum(confidence?.confidence_score, 4)}</b>
                    </div>
                    <div>
                      <span>{t.confidenceLevel}</span>
                      <b>
                        <span className={`iw-badge ${badgeTone(confidence?.confidence_level)}`}>
                          {levelLabel(t, confidence?.confidence_level)} · {confidence?.confidence_level ?? '—'}
                        </span>
                      </b>
                    </div>
                    <div>
                      <span>{t.verifiedCount}</span>
                      <b>{confidence?.verified_count ?? 0}</b>
                    </div>
                    <div>
                      <span>{t.unverifiedCount}</span>
                      <b>{confidence?.unverified_count ?? 0}</b>
                    </div>
                    <div>
                      <span>{t.contradictoryCount}</span>
                      <b>{confidence?.contradictory_count ?? 0}</b>
                    </div>
                    <div>
                      <span>{t.coverage}</span>
                      <b>
                        {confidence?.coverage_ratio === null || confidence?.coverage_ratio === undefined
                          ? t.notAvailable
                          : `${(confidence.coverage_ratio * 100).toFixed(1)}%`}
                      </b>
                    </div>
                    <div>
                      <span>{t.sourceReliabilityMean}</span>
                      <b>{fmtNum(confidence?.source_reliability_mean, 3)}</b>
                    </div>
                    <div>
                      <span>{t.freshnessDays}</span>
                      <b>{fmtNum(confidence?.freshness_days_mean, 1)}</b>
                    </div>
                  </div>
                  <div className="iw-muted" style={{ marginBottom: 4 }}>
                    {t.missingDimensions}
                  </div>
                  <div className="iw-chip-row" style={{ marginBottom: 10 }}>
                    {(confidence?.missing_dimensions ?? []).length === 0 ? (
                      <span className="iw-muted">{t.notAvailable}</span>
                    ) : (
                      (confidence?.missing_dimensions ?? []).map((d) => (
                        <span className="iw-chip" key={d}>
                          {dimLabel(t, d)}
                        </span>
                      ))
                    )}
                  </div>
                  <div className="iw-muted" style={{ marginBottom: 4 }}>
                    {t.humanReviewFlags}
                  </div>
                  <div className="iw-chip-row">
                    {(confidence?.human_review_flags ?? []).length === 0 ? (
                      <span className="iw-muted">{t.noDetail}</span>
                    ) : (
                      (confidence?.human_review_flags ?? []).map((f, i) => (
                        <span className="iw-chip" key={`${f}-${i}`}>
                          {f}
                        </span>
                      ))
                    )}
                  </div>
                </div>
              </div>

              {/* Entity + documents */}
              <div className="iw-grid-2">
                <div className="iw-card">
                  <div className="iw-card-title">
                    <Building2 size={15} /> {t.sectionEntity}
                  </div>
                  <div className="iw-dl">
                    <div>
                      <span>{t.entityId}</span>
                      <b className="mono">{result.entity_id}</b>
                    </div>
                    <div>
                      <span>{t.aEntityId}</span>
                      <b className="mono">{selectedEntity?.a_entity_id ?? t.notAvailable}</b>
                    </div>
                    <div>
                      <span>{t.companyName}</span>
                      <b>{result.company_name || selectedEntity?.company_name || t.notAvailable}</b>
                    </div>
                    <div>
                      <span>{t.aliases}</span>
                      <b>{(selectedEntity?.aliases ?? []).join(', ') || t.notAvailable}</b>
                    </div>
                  </div>
                </div>
                <div className="iw-card">
                  <div className="iw-card-title">
                    <BellRing size={15} /> {t.sectionAlerts}
                    <small>{alerts?.note ?? ''}</small>
                  </div>
                  <div className="iw-dl" style={{ marginBottom: 10 }}>
                    <div>
                      <span>{t.alertsCreated}</span>
                      <b>{alerts?.created_count ?? createdAlerts.length}</b>
                    </div>
                    <div>
                      <span>{t.alertsSkipped}</span>
                      <b>{alerts?.skipped_duplicates ?? 0}</b>
                    </div>
                    <div>
                      <span>{t.rulesEvaluated}</span>
                      <b>{alerts?.rules_evaluated?.length ?? 0}</b>
                    </div>
                    <div>
                      <span>{t.alertNote}</span>
                      <b>{alerts?.note ?? t.noDetail}</b>
                    </div>
                  </div>
                  {createdAlerts.length === 0 ? (
                    <div className="iw-muted">{t.noAlertsCreated}</div>
                  ) : (
                    <div className="iw-table-wrap">
                      <table className="iw-table">
                        <thead>
                          <tr>
                            <th>{t.alertTitle}</th>
                            <th>{t.alertPriority}</th>
                            <th>{t.alertStatus}</th>
                            <th>{t.alertUrgency}</th>
                            <th>{t.alertCreatedAt}</th>
                          </tr>
                        </thead>
                        <tbody>
                          {createdAlerts.map((a) => (
                            <tr key={a.alert_id}>
                              <td className="wrap">{a.title}</td>
                              <td>
                                <span className={`iw-badge ${badgeTone(a.priority)}`}>
                                  {a.priority} · {a.priority_label ?? ''}
                                </span>
                              </td>
                              <td>{fmtText(a.status)}</td>
                              <td>{fmtText(a.urgency)}</td>
                              <td className="mono">{fmtTime(a.created_at)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>
              </div>

              <div className="iw-card">
                <div className="iw-card-title">
                  <FileSearch size={15} /> {t.sectionDocuments}
                  <small>{result.documents?.length ?? 0}</small>
                </div>
                {!result.documents?.length ? (
                  <div className="iw-empty">{t.noData}</div>
                ) : (
                  <div className="iw-table-wrap">
                    <table className="iw-table" data-testid="iw-documents-table">
                      <thead>
                        <tr>
                          <th>{t.documentId}</th>
                          <th>{t.docTitle}</th>
                          <th>{t.docSource}</th>
                          <th>{t.docPublished}</th>
                          <th>{t.matchDecision}</th>
                          <th>{t.matchConfidence}</th>
                          <th>{t.matchReview}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.documents.map((d) => (
                          <tr key={d.document_id}>
                            <td className="mono">{d.document_id}</td>
                            <td className="wrap">{d.title || t.notAvailable}</td>
                            <td>{d.source || t.notAvailable}</td>
                            <td className="mono">{fmtDate(d.published_at)}</td>
                            <td>
                              <span className={`iw-badge ${badgeTone(d.match_decision)}`}>
                                {d.match_decision ?? t.notAvailable}
                              </span>
                            </td>
                            <td>{fmtNum(d.match_confidence, 3)}</td>
                            <td>
                              {d.needs_human_review ? t.yes : t.no}
                              {d.review_reason ? <div className="iw-muted">{d.review_reason}</div> : null}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="iw-card">
                <div className="iw-card-title">
                  <Search size={15} /> {t.sectionMatches}
                  <small>{result.matches?.length ?? 0}</small>
                </div>
                {!result.matches?.length ? (
                  <div className="iw-empty">{t.noData}</div>
                ) : (
                  <div className="iw-table-wrap">
                    <table className="iw-table">
                      <thead>
                        <tr>
                          <th>{t.documentId}</th>
                          <th>{t.matchTarget}</th>
                          <th>{t.matchDecision}</th>
                          <th>{t.matchConfidence}</th>
                          <th>{t.matchReview}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.matches.map((m) => (
                          <tr key={m.match_id}>
                            <td className="mono">{m.document_id}</td>
                            <td className="mono">{m.target_entity_id}</td>
                            <td>
                              <span className={`iw-badge ${badgeTone(m.decision)}`}>{m.decision}</span>
                            </td>
                            <td>{fmtNum(m.match_confidence, 3)}</td>
                            <td>
                              {m.needs_human_review ? t.yes : t.no}
                              {m.review_reason ? <div className="iw-muted">{m.review_reason}</div> : null}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="iw-card">
                <div className="iw-card-title">
                  <Siren size={15} /> {t.sectionEvents}
                  <small>{result.events?.length ?? 0}</small>
                </div>
                {!result.events?.length ? (
                  <div className="iw-empty">{t.noData}</div>
                ) : (
                  <div className="iw-table-wrap">
                    <table className="iw-table" data-testid="iw-events-table">
                      <thead>
                        <tr>
                          <th>{t.eventId}</th>
                          <th>{t.eventTitle}</th>
                          <th>{t.eventType}</th>
                          <th>{t.eventDimension}</th>
                          <th>{t.eventTime}</th>
                          <th>{t.eventSeverity}</th>
                          <th>{t.eventVerification}</th>
                          <th>{t.eventStatus}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.events.map((e) => (
                          <tr key={e.event_id}>
                            <td className="mono">{e.event_id}</td>
                            <td className="wrap">{e.event_title || e.description || t.notAvailable}</td>
                            <td>{e.event_type}</td>
                            <td>{e.dimension_id ? dimLabel(t, e.dimension_id) : t.notAvailable}</td>
                            <td className="mono">{fmtDate(e.event_time)}</td>
                            <td>{e.event_severity ?? t.notAvailable}</td>
                            <td>
                              <span className={`iw-badge ${badgeTone(e.verification_status)}`}>
                                {e.verification_status ?? t.notAvailable}
                              </span>
                              {e.needs_human_review ? (
                                <div className="iw-muted">{(e.review_reasons ?? []).join('; ') || t.reviewRequired}</div>
                              ) : null}
                            </td>
                            <td>{e.event_status ?? t.notAvailable}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              <div className="iw-card">
                <div className="iw-card-title">
                  <ShieldCheck size={15} /> {t.sectionEvidence}
                  <small>{result.evidence_items?.length ?? 0}</small>
                </div>
                {!result.evidence_items?.length ? (
                  <div className="iw-empty">{t.noData}</div>
                ) : (
                  <div className="iw-table-wrap">
                    <table className="iw-table" data-testid="iw-evidence-table">
                      <thead>
                        <tr>
                          <th>{t.evidenceId}</th>
                          <th>{t.eventId}</th>
                          <th>{t.evidenceSource}</th>
                          <th>{t.evidenceStatus}</th>
                          <th>{t.evidenceReliability}</th>
                          <th>{t.evidenceSupports}</th>
                          <th>{t.docPublished}</th>
                          <th>{t.evidenceNotes}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {(result.evidence_items as RunEvidence[]).map((ev) => (
                          <tr key={ev.evidence_id}>
                            <td className="mono">{ev.evidence_id}</td>
                            <td className="mono">{ev.event_id}</td>
                            <td className="wrap">{ev.source_name || ev.source_url || t.notAvailable}</td>
                            <td>
                              <span className={`iw-badge ${badgeTone(ev.verification_status)}`}>
                                {ev.verification_status}
                              </span>
                            </td>
                            <td>{fmtNum(ev.source_reliability, 2)}</td>
                            <td>{ev.supports_event === true ? '✓' : ev.supports_event === false ? '✗' : t.notAvailable}</td>
                            <td className="mono">{fmtDate(ev.published_at)}</td>
                            <td className="wrap">{ev.verification_notes || t.notAvailable}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Agent 6 Impact */}
              <div className="iw-card" data-testid="iw-impact">
                <div className="iw-card-title">
                  <Layers size={15} /> {t.sectionAgent6}
                  <small>{impact?.impact_id ?? ''}</small>
                </div>
                {!impact ? (
                  <div className="iw-empty">{t.noData}</div>
                ) : (
                  <>
                    <div className="iw-dl" style={{ marginBottom: 10 }}>
                      <div>
                        <span>{t.overallImpactLevel}</span>
                        <b>
                          <span className={`iw-badge ${badgeTone(impact.overall_impact_level)}`}>
                            {levelLabel(t, impact.overall_impact_level)} · {impact.overall_impact_level}
                          </span>
                        </b>
                      </div>
                      <div>
                        <span>{t.overallConfidence}</span>
                        <b>
                          {levelLabel(t, impact.overall_confidence)} ({fmtText(impact.overall_confidence)})
                        </b>
                      </div>
                      <div>
                        <span>{t.timeHorizon}</span>
                        <b>{fmtText(impact.overall_time_horizon)}</b>
                      </div>
                      <div>
                        <span>{t.alertCreatedAt}</span>
                        <b>{fmtTime(impact.created_at)}</b>
                      </div>
                    </div>
                    <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                      {t.impactSummary}
                    </div>
                    <p style={{ margin: '0 0 12px', fontSize: 12.5, color: '#cfdae5', lineHeight: 1.55 }}>
                      {impact.summary || t.notAvailable}
                    </p>

                    {(impact.findings ?? []).length > 0 && (
                      <>
                        <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                          {t.findings} ({(impact.findings ?? []).length})
                        </div>
                        <div className="iw-table-wrap" style={{ marginBottom: 12 }}>
                          <table className="iw-table">
                            <thead>
                              <tr>
                                <th>{t.findingTitle}</th>
                                <th>{t.findingCategory}</th>
                                <th>{t.findingLevel}</th>
                                <th>{t.findingConfidence}</th>
                                <th>{t.findingHorizon}</th>
                                <th>{t.findingRationale}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {(impact.findings as ImpactFinding[]).map((f) => (
                                <tr key={f.finding_id}>
                                  <td className="wrap">{f.title}</td>
                                  <td>{f.category}</td>
                                  <td>
                                    <span className={`iw-badge ${badgeTone(f.impact_level)}`}>
                                      {levelLabel(t, f.impact_level)}
                                    </span>
                                  </td>
                                  <td>{levelLabel(t, f.confidence)}</td>
                                  <td>{fmtText(f.time_horizon)}</td>
                                  <td className="wrap">{f.rationale}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </>
                    )}

                    <div className="iw-grid-2-eq">
                      <div>
                        <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                          {t.recommendedActions} ({(impact.recommended_actions ?? []).length})
                        </div>
                        {(impact.recommended_actions ?? []).length === 0 ? (
                          <div className="iw-muted">{t.noData}</div>
                        ) : (
                          (impact.recommended_actions as RecommendedAction[]).map((a, i) => (
                            <div className="iw-review-item" key={`${a.title ?? 'action'}-${i}`} style={{ marginBottom: 8 }}>
                              <div className="iw-review-item-head">
                                {a.priority && (
                                  <span className={`iw-badge ${badgeTone(a.priority)}`}>{a.priority}</span>
                                )}
                                <b>{a.title || a.category || fmtText(a)}</b>
                              </div>
                              {a.description && <p>{a.description}</p>}
                              <div className="meta">
                                {a.owner_role && (
                                  <span>
                                    {t.actionOwner}: {a.owner_role}
                                  </span>
                                )}
                                {a.suggested_deadline && (
                                  <span>
                                    {t.actionDeadline}: {fmtText(a.suggested_deadline)}
                                  </span>
                                )}
                              </div>
                            </div>
                          ))
                        )}
                      </div>
                      <div>
                        <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                          {t.exposureSummary}
                        </div>
                        {impact.exposure_summary && Object.keys(impact.exposure_summary).length > 0 ? (
                          <div className="iw-dl" style={{ marginBottom: 12 }}>
                            {Object.entries(impact.exposure_summary).map(([k, v]) => (
                              <div key={k}>
                                <span>{k}</span>
                                <b>{fmtText(v)}</b>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="iw-muted" style={{ marginBottom: 12 }}>
                            {t.noData}
                          </div>
                        )}
                        {(impact.evidence_gaps ?? []).length > 0 && (
                          <>
                            <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                              {t.evidenceGaps}
                            </div>
                            <ul className="iw-list" style={{ marginBottom: 10 }}>
                              {(impact.evidence_gaps ?? []).map((g, i) => (
                                <li key={i}>{fmtText(g)}</li>
                              ))}
                            </ul>
                          </>
                        )}
                        {(impact.assumptions ?? []).length > 0 && (
                          <>
                            <div className="iw-muted" style={{ marginBottom: 4, fontWeight: 700, color: '#a8bacb' }}>
                              {t.assumptions}
                            </div>
                            <ul className="iw-list">
                              {(impact.assumptions ?? []).map((g, i) => (
                                <li key={i}>{fmtText(g)}</li>
                              ))}
                            </ul>
                          </>
                        )}
                      </div>
                    </div>
                  </>
                )}
              </div>

              {/* Alert rules detail */}
              <div className="iw-card" data-testid="iw-alerts-rules">
                <div className="iw-card-title">
                  <BellRing size={15} /> {t.rulesEvaluated}
                  <small>{alerts?.rules_evaluated?.length ?? 0}</small>
                </div>
                {!alerts?.rules_evaluated?.length ? (
                  <div className="iw-empty">{t.noData}</div>
                ) : (
                  <div className="iw-table-wrap">
                    <table className="iw-table">
                      <thead>
                        <tr>
                          <th>Rule ID</th>
                          <th>{t.alertTitle}</th>
                          <th>{t.eventType}</th>
                          <th>{t.alertRuleFired}</th>
                          <th>{t.reason}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {alerts.rules_evaluated.map((r) => (
                          <tr key={r.rule_id}>
                            <td className="mono">{r.rule_id}</td>
                            <td className="wrap">{r.name}</td>
                            <td>{r.rule_type}</td>
                            <td>
                              <span className={`iw-badge ${r.fired ? 'warn' : 'neutral'}`}>
                                {r.fired ? t.yes : t.no}
                              </span>
                            </td>
                            <td className="wrap">{r.note || t.notAvailable}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          )}
        </section>
      </main>
      <GuidedTour tour={TOURS.integration} controller={tour} />
    </div>
  )
}
