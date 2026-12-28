import { useCallback, useEffect, useMemo, useState } from 'react'
import { FlaskConical, RefreshCw } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { ChangeEntity, ChangeSnapshotMeta, RiskChangeComparison, RiskChangePairs } from '../../../../shared/types'
import { ChangeDimensions, ChangeOverview, ChangeWaterfall, type ChangeSelection } from './ChangeSections'
import { ChangeDetailDrawer, ChangeDrivers, ChangeEvents, ChangeEvidenceTimeline, ChangeExplanationPanel } from './ChangeNarrative'
import { dirLabel, fmt, fmtSigned, natureClass, natureLabel, ts } from './helpers'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

export default function RiskChangeIntelligence({ focusSection }: { focusSection?: string } = {}) {
  const { t } = useTranslation()
  const [entities, setEntities] = useState<ChangeEntity[]>([])
  const [entityId, setEntityId] = useState('')
  const [pairs, setPairs] = useState<RiskChangePairs | null>(null)
  const [prevId, setPrevId] = useState<string | null>(null)
  const [currId, setCurrId] = useState<string | null>(null)
  const [cmp, setCmp] = useState<RiskChangeComparison | null>(null)
  const [loading, setLoading] = useState(false)
  const [seeding, setSeeding] = useState(false)
  const [error, setError] = useState('')
  const [selection, setSelection] = useState<ChangeSelection>(null)
  const [tick, setTick] = useState(0)

  const loadEntities = useCallback(async (): Promise<ChangeEntity[]> => {
    const list = await api.corporateEntities()
    setEntities(list)
    return list
  }, [])

  // initial load: prefer the labelled HYPOTHETICAL scenario, then a REAL entity with ≥2 snapshots
  useEffect(() => {
    void (async () => {
      try {
        const list = await loadEntities()
        const preferred = list.find((e) => e.entity_id === 'HYPOTHETICAL-DEMO-CO')
          ?? list.find((e) => e.has_comparison && e.data_nature === 'REAL')
          ?? list.find((e) => e.has_comparison)
          ?? list[0]
        if (preferred) setEntityId(preferred.entity_id)
      } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not load assessed entities')) }
    })()
  }, [loadEntities])

  // load snapshots/pairs whenever the entity changes
  useEffect(() => {
    if (!entityId) return
    let cancelled = false
    setLoading(true); setError(''); setCmp(null); setSelection(null)
    setPairs(null); setPrevId(null); setCurrId(null)
    void (async () => {
      try {
        const p = await api.corporateRiskChanges(entityId)
        if (cancelled) return
        setPairs(p)
        if (p.pairs.length === 0) {
          setPrevId(null); setCurrId(null)
          const ins = await api.corporateRiskChangeCompare(entityId)
          if (!cancelled) setCmp(ins)
          return
        }
        const chosen = p.data_nature === 'HYPOTHETICAL' ? p.pairs[0] : p.pairs[p.pairs.length - 1]
        setPrevId(chosen.previous_snapshot_id)
        setCurrId(chosen.current_snapshot_id)
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : tStatic('Could not load snapshots'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => { cancelled = true }
  }, [entityId, tick])

  // fetch the deterministic comparison when the snapshot pair changes
  useEffect(() => {
    if (!entityId || !prevId || !currId) return
    if (!pairs || pairs.entity_id !== entityId) return // snapshots of a previous entity must not be compared against the new one
    let cancelled = false
    setLoading(true); setError(''); setSelection(null)
    void api.corporateRiskChangeCompare(entityId, prevId, currId)
      .then((res) => { if (!cancelled) setCmp(res) })
      .catch((e) => { if (!cancelled) { setCmp(null); setError(e instanceof Error ? e.message : tStatic('Could not compare the snapshots')) } })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [entityId, prevId, currId, pairs])

  const snapshots: ChangeSnapshotMeta[] = pairs?.snapshots ?? []
  const idxOf = (id: string | null) => snapshots.find((s) => s.snapshot_id === id)?.index ?? 0

  const changePrev = (id: string) => {
    setPrevId(id)
    if (idxOf(id) >= idxOf(currId)) {
      const next = snapshots.find((s) => (s.index ?? 0) > idxOf(id))
      if (next) setCurrId(next.snapshot_id)
    }
  }
  const changeCurr = (id: string) => {
    setCurrId(id)
    if (idxOf(id) <= idxOf(prevId)) {
      const before = [...snapshots].reverse().find((s) => (s.index ?? 0) < idxOf(id))
      if (before) setPrevId(before.snapshot_id)
    }
  }

  const seedHypothetical = async () => {
    setSeeding(true); setError('')
    try {
      await api.seedHypotheticalChange()
      const list = await loadEntities()
      if (list.some((e) => e.entity_id === 'HYPOTHETICAL-DEMO-CO')) {
        if (entityId === 'HYPOTHETICAL-DEMO-CO') setTick((t) => t + 1)
        else setEntityId('HYPOTHETICAL-DEMO-CO')
      }
    } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not create the HYPOTHETICAL demo scenario')) }
    finally { setSeeding(false) }
  }

  const snapOption = (s: ChangeSnapshotMeta) => t('{label} · score {score} · {time}', { label: s.label ?? `#${s.index}`, score: fmt(s.risk_score), time: ts(s.created_at) })
  const currentEntity = useMemo(() => entities.find((e) => e.entity_id === entityId), [entities, entityId])
  const insufficient = !!cmp && cmp.insufficient_history
  const compared = !!cmp && !cmp.insufficient_history

  // Module 05 subpages focus an existing section of this page (overview / drivers / waterfall / shapley split).
  useEffect(() => {
    if (!focusSection || !compared) return
    const id = focusSection === 'shapley' ? 'rc-shapley-split' : `rc-sec-${focusSection}`
    const t = window.setTimeout(() => {
      const el = document.getElementById(id)
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: focusSection === 'shapley' ? 'center' : 'start' })
        el.classList.add('rc-focus-flash')
        window.setTimeout(() => el.classList.remove('rc-focus-flash'), 2600)
      }
    }, 300)
    return () => window.clearTimeout(t)
  }, [focusSection, compared])

  return (
    <div className="corp-module rc-module">
      <div className="welcome-row">
        <div>
          <h2>{t("Risk Change Intelligence")}</h2>
          <p>{t("When a corporate risk score moves, explain what changed, why, which events and evidence drove it, what is inferred, and what is unknown — from two real Assessment Snapshots.")}</p>
        </div>
        <button className="rc-btn" onClick={() => { setTick((t) => t + 1); void loadEntities().catch(() => undefined) }} disabled={!entityId} title={t("Reload")}>
          <RefreshCw size={13} />{' '}{t("Refresh")}{' '}</button>
      </div>

      <section className="panel module-panel rc-section rc-controls">
        <div className="rc-control-row">
          <label>{t("Entity")}{' '}<select value={entityId} onChange={(e) => setEntityId(e.target.value)}>
              {entities.length === 0 && <option value="">{t("No assessed entities")}</option>}
              {entities.map((e) => (
                <option key={e.entity_id} value={e.entity_id}>
                  {e.entity_id}{e.label !== e.entity_id ? ` · ${e.label}` : ''} · {e.snapshot_count}{' '}{t("snapshot(s) ·")}{' '}{t(e.data_nature)}
                </option>
              ))}
            </select>
          </label>
          <label>{t("Previous snapshot")}{' '}<select value={prevId ?? ''} onChange={(e) => changePrev(e.target.value)} disabled={snapshots.length < 2}>
              {snapshots.map((s) => <option key={s.snapshot_id} value={s.snapshot_id} disabled={s.index === idxOf(currId)}>{snapOption(s)}</option>)}
            </select>
          </label>
          <label>{t("Current snapshot")}{' '}<select value={currId ?? ''} onChange={(e) => changeCurr(e.target.value)} disabled={snapshots.length < 2}>
              {snapshots.map((s) => <option key={s.snapshot_id} value={s.snapshot_id} disabled={s.index === idxOf(prevId)}>{snapOption(s)}</option>)}
            </select>
          </label>
          <button className="rc-btn" onClick={() => void seedHypothetical()} disabled={seeding} title={t("Create the clearly-labelled HYPOTHETICAL demo scenario (not real data)")}>
            <FlaskConical size={13} /> {seeding ? t('Creating scenario…') : t('Seed HYPOTHETICAL demo scenario')}
          </button>
        </div>
        {pairs && (
          <div className="rc-control-meta">
            <span className={`rc-nature ${natureClass(pairs.data_nature)}`}>{pairs.data_nature}</span>
            <span>{natureLabel(pairs.data_nature)}</span>
            {currentEntity && currentEntity.label !== currentEntity.entity_id && <span className="muted">· {currentEntity.label}</span>}
            {pairs.pairs.length > 1 && (
              <span className="rc-quickpicks">
                <span className="muted">{t("Comparisons:")}</span>
                {pairs.pairs.map((p) => (
                  <button
                    key={`${p.previous_snapshot_id}-${p.current_snapshot_id}`}
                    className={`rc-ref ${prevId === p.previous_snapshot_id && currId === p.current_snapshot_id ? 'active' : ''}`}
                    onClick={() => { setPrevId(p.previous_snapshot_id); setCurrId(p.current_snapshot_id) }}
                  >
                    #{p.previous_index} → #{p.current_index} · {dirLabel(p.change_direction)} {p.absolute_change === null ? '' : `(${fmtSigned(p.absolute_change, 2)})`}
                  </button>
                ))}
              </span>
            )}
          </div>
        )}
        {pairs?.data_nature === 'HYPOTHETICAL' && (
          <div className="rc-notice">
            <b>{t("HYPOTHETICAL demo scenario — not observed company data.")}</b>{' '}{t("Synthetic inputs are clearly labelled (entity")}{' '}<code>{t("HYPOTHETICAL-DEMO-CO")}</code>{t(", events/evidence prefixed")}{' '}<code>{t("hyp-")}</code>{t(") and kept separate from all real entities. Use the comparisons above: S1 → S2 risk increased · S2 → S3 risk decreased with evidence changes · S3 → S4 weight change only.")}{' '}</div>
        )}
      </section>

      {error && <div className="error-box">{error}</div>}
      {loading && !cmp && <div className="panel module-panel rc-section"><div className="empty-note">{t("Loading snapshots and computing the deterministic comparison…")}</div></div>}

      {insufficient && cmp && (
        <section className="panel module-panel rc-section">
          <div className="panel-head">
            <div><h3>{t("Insufficient historical data")}</h3><p>{t("No change analysis is generated. Nothing is inferred or fabricated for missing history.")}</p></div>
            <span className="rc-chip warn">{t("INSUFFICIENT HISTORY")}</span>
          </div>
          <div className="rc-notice warn">{cmp.message}</div>
          <div className="rc-subblock">
            <h4>{t("Recorded snapshots (")}{cmp.snapshot_count ?? 0})</h4>
            {(cmp.snapshots ?? []).length === 0 ? <p className="muted">{t("No snapshot recorded for this entity.")}</p> : (
              <table className="rc-table">
                <thead><tr><th>#</th><th>{t("Snapshot")}</th><th>{t("Risk score")}</th><th>{t("Risk level")}</th><th>{t("Completeness")}</th><th>{t("Created")}</th></tr></thead>
                <tbody>{(cmp.snapshots ?? []).map((s) => (
                  <tr key={s.snapshot_id}>
                    <td>{s.index}</td><td><code>{s.snapshot_id}</code></td><td>{fmt(s.risk_score)}</td><td>{s.risk_level}</td><td>{s.completeness_status ?? '—'}</td><td>{ts(s.created_at)}</td>
                  </tr>
                ))}</tbody>
              </table>
            )}
          </div>
          <p className="muted">{cmp.requirements}</p>
          <div className="rc-limitations"><ul>{(cmp.limitations ?? []).map((l, i) => <li key={i}>{l}</li>)}</ul></div>
        </section>
      )}

      {compared && cmp && cmp.overall && (
        <>
          <ChangeOverview cmp={cmp} />
          <ChangeDimensions cmp={cmp} onSelect={setSelection} />
          <ChangeWaterfall cmp={cmp} onSelect={setSelection} selectedDim={selection?.kind === 'dimension' ? selection.id : null} />
          <ChangeDrivers cmp={cmp} onSelect={setSelection} />
          <ChangeEvents cmp={cmp} onSelect={setSelection} />
          <ChangeEvidenceTimeline cmp={cmp} onSelect={setSelection} />
          <ChangeExplanationPanel cmp={cmp} entityId={entityId} previousSnapshotId={prevId} currentSnapshotId={currId} />
          <p className="muted rc-foot">{t("Deterministic analysis produced by the Agent 5 Risk Change Intelligence service from real Assessment Snapshots (contract v1.0.0 unchanged). Risk levels remain PENDING_APPROVAL; monitoring-derived dimension scores remain PROVISIONAL. The AI explanation is narrative only and is grounding-checked against this analysis.")}</p>
        </>
      )}

      <ChangeDetailDrawer cmp={cmp ?? ({ status: '', insufficient_history: true, entity_id: entityId, data_nature: 'REAL' } as RiskChangeComparison)} selection={selection} onClose={() => setSelection(null)} onSelect={setSelection} />
    </div>
  )
}
