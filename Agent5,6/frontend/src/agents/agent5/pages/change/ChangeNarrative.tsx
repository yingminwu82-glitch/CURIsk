import { useEffect, useState, type ReactNode } from 'react'
import { ChevronDown, ChevronRight, Sparkles, X } from 'lucide-react'
import { api } from '../../../../shared/services/api'
import type { ChangeDriver, ChangeEventItem, EvidenceChangeItem, RiskChangeComparison, RiskChangeExplanationResponse } from '../../../../shared/types'
import type { ChangeSelection } from './ChangeSections'
import { dirClass, dirLabel, dimName, fmt, fmtSigned, tierClass, ts } from './helpers'
import { useTranslation } from '../../i18n/useTranslation'
import { tStatic } from '../../i18n/runtime'

// --- C. Risk Driver Explorer ------------------------------------------------------
export function ChangeDrivers({ cmp, onSelect }: { cmp: RiskChangeComparison; onSelect: (s: ChangeSelection) => void }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState<string | null>(null)
  const drivers = cmp.drivers ?? []
  return (
    <section className="panel module-panel rc-section" id="rc-sec-drivers">
      <div className="panel-head">
        <div>
          <h3>{t("Risk driver explorer")}</h3>
          <p>{t("Drivers are sorted by absolute score impact.")}{' '}<b>{t("OBSERVED")}</b>{' '}{t("= directly recorded in the snapshots/context;")}{' '}<b>{t("INFERRED")}</b>{' '}{t("= rule-based link (event/evidence → dimension), not an isolated causal effect;")}{' '}<b>{t("HYPOTHETICAL")}</b>{' '}{t("= scenario data. Click a driver for its evidence chain.")}</p>
        </div>
        <span className="muted">{drivers.length}{' '}{t("driver(s)")}</span>
      </div>
      {drivers.length === 0 ? <div className="empty-note">{t("No drivers were identified between these snapshots.")}</div> : (
        <div className="rc-drivers">
          {drivers.map((d, i) => {
            const key = d.driver_id ?? `${d.driver_type}-${i}`
            const expanded = open === key
            return (
              <div className={`rc-driver ${expanded ? 'open' : ''}`} key={key}>
                <button className="rc-driver-head" onClick={() => setOpen(expanded ? null : key)}>
                  {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  <span className="rc-rank">{d.rank ?? i + 1}</span>
                  <span className="rc-driver-name">{d.driver_name}</span>
                  <span className={`rc-chip ${tierClass(d.driver_type === 'DIMENSION_CONTRIBUTION' ? 'info' : 'muted')}`}>{d.driver_type.replace(/_/g, ' ').toLowerCase()}</span>
                  {d.related_dimension && <span className="rc-chip muted">{dimName(d.related_dimension, true)}</span>}
                  <span className={`rc-tier ${tierClass(d.evidence_tier)}`}>{d.evidence_tier}</span>
                  <span className={`rc-tier ${tierClass(d.attribution_tier)}`}>{d.attribution_tier}</span>
                  <span className={`rc-driver-impact rc-${dirClass(d.impact_direction)}`}>
                    {dirLabel(d.impact_direction)}{d.impact_value !== null ? ` ${fmtSigned(d.impact_value, 4)}` : ''}
                    {d.impact_value !== null && <small>{' '}{t("pts")}</small>}
                  </span>
                </button>
                {expanded && (
                  <div className="rc-driver-body">
                    <p>{d.attribution_explanation}</p>
                    <div className="rc-driver-grid">
                      <div><small>{t("Previous status")}</small><span>{d.previous_status ?? '—'}</span></div>
                      <div><small>{t("Current status")}</small><span>{d.current_status ?? '—'}</span></div>
                      <div><small>{t("First observed")}</small><span>{ts(d.first_observed_at)}</span></div>
                      <div><small>{t("Latest observed")}</small><span>{ts(d.latest_observed_at)}</span></div>
                    </div>
                    {d.related_event_ids.length > 0 && (
                      <div className="rc-refs"><small>{t("Related events")}</small>{d.related_event_ids.map((id) => <button key={id} className="rc-ref" onClick={() => onSelect({ kind: 'event', id })}>{id}</button>)}</div>
                    )}
                    {d.related_evidence_ids.length > 0 && (
                      <div className="rc-refs"><small>{t("Related evidence")}</small>{d.related_evidence_ids.map((id) => <button key={id} className="rc-ref" onClick={() => onSelect({ kind: 'evidence', id })}>{id}</button>)}</div>
                    )}
                    {d.source_reference.length > 0 && (
                      <div className="rc-refs"><small>{t("Source reference")}</small>{d.source_reference.map((s, j) => <span key={j} className="rc-ref static">{s}</span>)}</div>
                    )}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </section>
  )
}

// --- Event changes (supporting) -----------------------------------------------------
export function ChangeEvents({ cmp, onSelect }: { cmp: RiskChangeComparison; onSelect: (s: ChangeSelection) => void }) {
  const { t } = useTranslation()
  const ev = cmp.events
  if (!ev) return null
  const group = (title: string, items: ChangeEventItem[], cls: string, statusKey: 'added' | 'removed' | 'changed') => (
    <div className="rc-ev-group">
      <div className="rc-ev-group-title"><span className={`rc-chip ${cls}`}>{title}</span><small className="muted">{items.length}</small></div>
      {items.length === 0 ? <div className="muted rc-ev-empty">{t("None.")}</div> : items.map((e) => (
        <button key={`${title}-${e.event_id}`} className="rc-ev-item" onClick={() => onSelect({ kind: 'event', id: e.event_id })}>
          <b>{e.event_id}</b>
          <span>{String(e.event_type ?? '').replace(/_/g, ' ')} · {dimName(e.dimension_id, true)}</span>
          {statusKey === 'changed' && <span><code>{e.previous_status}</code> → <code>{e.current_status}</code></span>}
          {statusKey === 'added' && <span>{e.description ?? ''}</span>}
        </button>
      ))}
    </div>
  )
  return (
    <section className="panel module-panel rc-section">
      <div className="panel-head">
        <div>
          <h3>{t("Event changes")}</h3>
          <p>{t("Events are matched only by stable")}{' '}<code>{t("event_id")}</code>{' '}{t("(no title-similarity matching). Previous basis:")}{' '}<code>{ev.previous_basis}</code>{' '}{t("· current basis:")}{' '}<code>{ev.current_basis}</code> · {ev.previous_count} → {ev.current_count}{' '}{t("events.")}</p>
        </div>
      </div>
      <div className="rc-ev-groups">
        {group(t('Added events'), ev.added, 'info', 'added')}
        {group(t('Removed events'), ev.removed, 'warn', 'removed')}
        {group(t('Event status changed'), ev.status_changed, 'warn', 'changed')}
      </div>
      {ev.uncertain_matches.length > 0 && (
        <div className="rc-notice warn">
          <b>{t("Uncertain matches")}</b>{' '}{t("(same event cluster id, different event IDs — NOT treated as the same event):")}{' '}{ev.uncertain_matches.map((m) => <div key={`${m.previous_event_id}-${m.current_event_id}`}><code>{m.previous_event_id}</code> ↔ <code>{m.current_event_id}</code> · {m.note}</div>)}
        </div>
      )}
      {ev.previous_basis === 'TIME_WINDOW_RECONSTRUCTED' || ev.current_basis === 'TIME_WINDOW_RECONSTRUCTED' ? (
        <p className="muted rc-method">{t("Legacy snapshot: events present at that snapshot are reconstructed from recorded")}{' '}<code>{t("created_at")}</code>{' '}{t("timestamps (time-window basis, INFERRED), not from a recorded event list.")}</p>
      ) : null}
    </section>
  )
}

// --- D. Evidence Change Timeline ------------------------------------------------------
export function ChangeEvidenceTimeline({ cmp, onSelect }: { cmp: RiskChangeComparison; onSelect: (s: ChangeSelection) => void }) {
  const { t } = useTranslation()
  const ev = cmp.evidence
  if (!ev) return null
  const groups: { key: string; title: string; items: EvidenceChangeItem[]; cls: string }[] = [
    { key: 'newly_added', title: 'Newly added evidence', items: ev.newly_added, cls: 'info' },
    { key: 'status_upgraded', title: 'Evidence status upgraded', items: ev.status_upgraded, cls: 'ok' },
    { key: 'status_downgraded', title: 'Evidence status downgraded', items: ev.status_downgraded, cls: 'warn' },
    { key: 'newly_contradicted', title: 'Newly contradicted evidence', items: ev.newly_contradicted, cls: 'err' },
    { key: 'contradiction_resolved', title: 'Contradiction resolved', items: ev.contradiction_resolved, cls: 'ok' },
    { key: 'source_changed', title: 'Source changed', items: ev.source_changed, cls: 'muted' },
    { key: 'no_longer_referenced', title: 'No longer referenced', items: ev.no_longer_referenced, cls: 'warn' },
  ]
  const totalChanged = groups.reduce((n, g) => n + g.items.length, 0)
  return (
    <section className="panel module-panel rc-section">
      <div className="panel-head">
        <div>
          <h3>{t("Evidence change timeline")}</h3>
          <p>{t("Evidence status states are the frozen four-state definitions (verified · partially_supported · pending · contradicted). Click an item for its detail and original source.")}</p>
        </div>
        <span className="muted">{totalChanged}{' '}{t("change(s)")}{ev.unchanged_count !== null ? ` · ${ev.unchanged_count} ${t('unchanged')}` : ''}</span>
      </div>
      {!ev.status_comparison_available && (
        <div className="rc-notice warn">
          <b>{t("Historical Evidence Not Available.")}</b> {(ev.historical_evidence_note ?? '').replace(/^Historical Evidence Not Available:\s*/, '')}
        </div>
      )}
      {ev.status_comparison_available ? (
        <div className="rc-ev-groups">
          {groups.map((g) => (
            <div className="rc-ev-group" key={g.key}>
              <div className="rc-ev-group-title"><span className={`rc-chip ${g.cls}`}>{t(g.title)}</span><small className="muted">{g.items.length}</small></div>
              {g.items.length === 0 ? <div className="muted rc-ev-empty">{t("None.")}</div> : g.items.map((it) => (
                <button key={`${g.key}-${it.evidence_id}`} className="rc-ev-item" onClick={() => onSelect({ kind: 'evidence', id: it.evidence_id })}>
                  <b>{it.evidence_id}</b>
                  <span>
                    {it.previous_status ? <code>{it.previous_status}</code> : <span className="muted">—</span>} → <code>{it.current_status}</code>
                    {it.source ? ` · ${it.source}` : ''}
                  </span>
                  <small className="muted">{it.event_id ?? '—'} · {dimName(it.dimension_id, true)}</small>
                </button>
              ))}
            </div>
          ))}
        </div>
      ) : ev.newly_added.length > 0 && (
        <div className="rc-ev-groups">
          <div className="rc-ev-group">
            <div className="rc-ev-group-title"><span className="rc-chip info">{t("Newly added evidence (by creation timestamp)")}</span><small className="muted">{ev.newly_added.length}</small></div>
            {ev.newly_added.map((it) => (
              <button key={it.evidence_id} className="rc-ev-item" onClick={() => onSelect({ kind: 'evidence', id: it.evidence_id })}>
                <b>{it.evidence_id}</b>
                <span>{t("recorded status (current row):")}{' '}<code>{it.current_status}</code>{it.source ? ` · ${it.source}` : ''}</span>
                <small className="muted">{it.event_id ?? '—'} · {dimName(it.dimension_id, true)} · {it.status_basis}</small>
              </button>
            ))}
          </div>
        </div>
      )}
      {ev.unchanged_count ? <p className="muted rc-method">{ev.unchanged_count}{' '}{t("evidence item(s) had the same recorded status in both snapshots.")}</p> : null}
    </section>
  )
}

// --- E. AI Change Explanation ------------------------------------------------------------
const EXPLANATION_SECTIONS: { key: keyof RiskChangeExplanationResponse['explanation']; title: string }[] = [
  { key: 'what_changed', title: 'What Changed' },
  { key: 'why_it_changed', title: 'Why It Changed' },
  { key: 'key_risk_drivers', title: 'Key Risk Drivers' },
  { key: 'evidence_supporting_change', title: 'Evidence Supporting the Change' },
  { key: 'positive_developments', title: 'Positive Developments' },
  { key: 'data_quality_and_limitations', title: 'Data Quality and Limitations' },
  { key: 'recommended_investigation', title: 'Recommended Investigation' },
]

export function ChangeExplanationPanel({ cmp, entityId, previousSnapshotId, currentSnapshotId }: {
  cmp: RiskChangeComparison; entityId: string; previousSnapshotId: string | null; currentSnapshotId: string | null
}) {
  const { t } = useTranslation()
  const [result, setResult] = useState<RiskChangeExplanationResponse | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => { setResult(null); setError('') }, [entityId, previousSnapshotId, currentSnapshotId])

  const run = async () => {
    setBusy(true); setError('')
    try {
      setResult(await api.explainRiskChange(entityId, { previous_snapshot_id: previousSnapshotId, current_snapshot_id: currentSnapshotId }))
    } catch (e) { setError(e instanceof Error ? e.message : tStatic('Could not generate the change explanation')) }
    finally { setBusy(false) }
  }

  const modeLabel = (m: string) => m === 'AI_GENERATED' ? t('AI generated (grounding verified)') : m === 'RULE_BASED_FALLBACK' ? t('Rule-based fallback (LLM rejected or unavailable)') : t('Rule-based grounded')
  return (
    <section className="panel module-panel rc-section">
      <div className="panel-head">
        <div>
          <h3>{t("AI change explanation")}{' '}<small className="muted">{t("(grounded narrative)")}</small></h3>
          <p>{t("The narrative explains the deterministic analysis on this page. It never computes or overrides scores; every snapshot / event / evidence ID it cites is checked against the analysis.")}</p>
        </div>
        <button className="rc-btn primary" onClick={() => void run()} disabled={busy || cmp.insufficient_history}>
          <Sparkles size={14} /> {busy ? t('Generating…') : result ? t('Regenerate explanation') : t('Explain this change')}
        </button>
      </div>
      {error && <div className="error-box">{error}</div>}
      {!result && !busy && <div className="empty-note">{t("No explanation generated yet. The deterministic analysis above is complete and does not depend on this narrative.")}</div>}
      {result && (
        <div className="rc-explanation">
          <div className="rc-explanation-meta">
            <span className={`rc-chip ${result.generation_mode === 'AI_GENERATED' ? 'ok' : 'info'}`}>{modeLabel(result.generation_mode)}</span>
            <span className={`rc-chip ${result.grounding.valid ? 'ok' : 'err'}`}>{t("Grounding:")}{' '}{result.grounding.valid ? t('valid') : t('INVALID')} · {result.grounding.checked_ids.length}{' '}{t("ID(s) checked")}</span>
            {result.grounding.invalid_citations.length > 0 && <span className="rc-chip err">{t("Invalid citations:")}{' '}{result.grounding.invalid_citations.join(', ')}</span>}
            {result.fallback_reason && <span className="muted">{result.fallback_reason}</span>}
          </div>
          <div className="rc-explanation-summary">
            <h4>{t("Executive Summary")}</h4>
            <p>{result.explanation.executive_summary}</p>
          </div>
          <div className="rc-explanation-grid">
            {EXPLANATION_SECTIONS.map((s) => (
              <div className="rc-explanation-block" key={s.key}>
                <h4>{t(s.title)}</h4>
                {(result.explanation[s.key] as string[]).length === 0 ? <p className="muted">{t("None.")}</p> : (
                  <ul>{(result.explanation[s.key] as string[]).map((line, i) => <li key={i}>{line}</li>)}</ul>
                )}
              </div>
            ))}
          </div>
          <div className="rc-refs">
            <small>{t("Citations")}</small>
            {result.citations.snapshot_ids.map((id) => <span className="rc-ref static" key={id}>{id}</span>)}
            {result.citations.event_ids.map((id) => <span className="rc-ref static" key={id}>{id}</span>)}
            {result.citations.evidence_ids.map((id) => <span className="rc-ref static" key={id}>{id}</span>)}
            {result.citations.snapshot_ids.length + result.citations.event_ids.length + result.citations.evidence_ids.length === 0 && <span className="muted">{t("None")}</span>}
          </div>
        </div>
      )}
    </section>
  )
}

// --- F. Drill-down drawer -------------------------------------------------------------------
function evidenceItems(cmp: RiskChangeComparison): EvidenceChangeItem[] {
  const ev = cmp.evidence
  if (!ev) return []
  return [...ev.newly_added, ...ev.status_upgraded, ...ev.status_downgraded, ...ev.newly_contradicted, ...ev.contradiction_resolved, ...ev.source_changed, ...ev.no_longer_referenced]
}

function eventItems(cmp: RiskChangeComparison): ChangeEventItem[] {
  const ev = cmp.events
  if (!ev) return []
  return [...ev.added.map((e) => ({ ...e, status: 'added' })), ...ev.removed.map((e) => ({ ...e, status: 'removed' })), ...ev.status_changed.map((e) => ({ ...e, status: 'changed' }))]
}

export function ChangeDetailDrawer({ cmp, selection, onClose, onSelect }: {
  cmp: RiskChangeComparison; selection: ChangeSelection; onClose: () => void; onSelect: (s: ChangeSelection) => void
}) {
  const { t } = useTranslation()
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  if (!selection) return null
  const drivers: ChangeDriver[] = cmp.drivers ?? []
  const evItems = evidenceItems(cmp)
  const eItems = eventItems(cmp)

  let body: ReactNode = null
  if (selection.kind === 'dimension') {
    const d = (cmp.dimensions ?? []).find((x) => x.dimension_id === selection.id)
    if (!d) body = <p className="muted">{t("Dimension not found.")}</p>
    else {
      const relDrivers = drivers.filter((dr) => dr.related_dimension === d.dimension_id)
      const relEvents = eItems.filter((e) => e.dimension_id === d.dimension_id)
      const relEvidence = evItems.filter((e) => e.dimension_id === d.dimension_id)
      body = (
        <div className="detail-body">
          <h3>{t(d.dimension_name)}</h3>
          <div className="rc-detail-sides">
            <div className="rc-detail-side"><small>{t("Previous")}</small><b>{d.previous.available ? `${fmt(d.previous.score)}/100` : t('unavailable')}</b><span>{t("effective weight")}{' '}{fmt(d.previous.effective_weight, 4)}</span><span>{t("contribution")}{' '}{fmt(d.previous.weighted_contribution, 4)}</span></div>
            <div className="rc-detail-side"><small>{t("Current")}</small><b>{d.current.available ? `${fmt(d.current.score)}/100` : t('unavailable')}</b><span>{t("effective weight")}{' '}{fmt(d.current.effective_weight, 4)}</span><span>{t("contribution")}{' '}{fmt(d.current.weighted_contribution, 4)}</span></div>
          </div>
          <div className="detail-fact"><span>{t("Availability")}</span><b>{d.availability_status.replace(/_/g, ' ')}</b></div>
          <div className="detail-fact"><span>{t("Δ score")}</span><b>{d.score_change === null ? '—' : fmtSigned(d.score_change)}</b></div>
          <div className="detail-fact"><span>{t("Δ effective weight")}</span><b>{d.effective_weight_change === null ? '—' : fmtSigned(d.effective_weight_change, 4)}</b></div>
          <div className="detail-fact"><span>{t("Δ contribution")}</span><b className={`rc-${dirClass(d.direction)}`}>{d.contribution_change === null ? '—' : fmtSigned(d.contribution_change, 4)}</b></div>
          <div className="drawer-section">
            <b>{t("Effect split (")}{d.effect_type.replace(/_/g, ' ')})</b>
            <p>{t("score_effect =")}{' '}{fmtSigned(d.score_effect, 4)}<br />{t("weight_effect =")}{' '}{fmtSigned(d.weight_effect, 4)}<br />{t("availability_effect =")}{' '}{fmtSigned(d.availability_effect, 4)}</p>
            <p className="muted">{t("availability")}{' '}{d.previous_status_text} → {d.current_status_text}</p>
          </div>
          <div className="drawer-section"><b>{t("Related events (")}{relEvents.length})</b>{relEvents.length === 0 ? <p className="muted">{t("None.")}</p> : relEvents.map((e) => <button key={`${e.event_id}-${e.status}`} className="rc-ref" onClick={() => onSelect({ kind: 'event', id: e.event_id })}>{e.event_id}</button>)}</div>
          <div className="drawer-section"><b>{t("Related evidence (")}{relEvidence.length})</b>{relEvidence.length === 0 ? <p className="muted">{t("None.")}</p> : relEvidence.map((e) => <button key={`${e.evidence_id}-${e.change_type}`} className="rc-ref" onClick={() => onSelect({ kind: 'evidence', id: e.evidence_id })}>{e.evidence_id}</button>)}</div>
          <div className="drawer-section"><b>{t("Related drivers (")}{relDrivers.length})</b>{relDrivers.length === 0 ? <p className="muted">{t("None.")}</p> : relDrivers.map((dr) => <p key={dr.driver_id ?? dr.driver_name}><span className={`rc-tier ${tierClass(dr.evidence_tier)}`}>{dr.evidence_tier}</span> {dr.driver_name} · {dr.impact_direction}{dr.impact_value !== null ? ` ${fmtSigned(dr.impact_value, 4)}` : ''}</p>)}</div>
        </div>
      )
    }
  } else if (selection.kind === 'event') {
    const e = eItems.find((x) => x.event_id === selection.id)
    const relDrivers = drivers.filter((dr) => dr.related_event_ids.includes(selection.id))
    const relEvidence = evItems.filter((x) => x.event_id === selection.id)
    if (!e) body = <p className="muted">{t("Event not found in the change set (it may be unchanged between the snapshots). Event ID:")}{' '}{selection.id}</p>
    else {
      body = (
        <div className="detail-body">
          <h3>{String(e.event_type ?? '').replace(/_/g, ' ')}</h3>
          <div className="detail-fact"><span>{t("Event ID")}</span><b>{e.event_id}</b></div>
          <div className="detail-fact"><span>{t("Change")}</span><b>{e.status === 'added' ? t('Added (not in previous snapshot)') : e.status === 'removed' ? t('Removed (not in current snapshot)') : t('Status changed')}</b></div>
          <div className="detail-fact"><span>{t("Dimension")}</span><b>{dimName(e.dimension_id)}</b></div>
          <div className="detail-fact"><span>{t("Event time")}</span><b>{ts(e.event_time)}</b></div>
          {e.status === 'changed' && <div className="detail-fact"><span>{t("Evidence status")}</span><b><code>{e.previous_status}</code> → <code>{e.current_status}</code></b></div>}
          {e.description && <div className="drawer-section"><b>{t("Description")}</b><p>{e.description}</p></div>}
          {e.status === 'removed' && <p className="muted">{t("An event no longer appearing does not by itself mean the risk disappeared.")}</p>}
          <div className="drawer-section"><b>{t("Related evidence (")}{relEvidence.length})</b>{relEvidence.length === 0 ? <p className="muted">{t("None.")}</p> : relEvidence.map((x) => <button key={`${x.evidence_id}-${x.change_type}`} className="rc-ref" onClick={() => onSelect({ kind: 'evidence', id: x.evidence_id })}>{x.evidence_id}</button>)}</div>
          <div className="drawer-section"><b>{t("Related drivers (")}{relDrivers.length})</b>{relDrivers.length === 0 ? <p className="muted">{t("None.")}</p> : relDrivers.map((dr) => <p key={dr.driver_id ?? dr.driver_name}><span className={`rc-tier ${tierClass(dr.evidence_tier)}`}>{dr.evidence_tier}</span> <span className={`rc-tier ${tierClass(dr.attribution_tier)}`}>{dr.attribution_tier}</span> {dr.attribution_explanation}</p>)}</div>
        </div>
      )
    }
  } else {
    const e = evItems.find((x) => x.evidence_id === selection.id)
    const unchanged = (cmp.evidence?.unchanged ?? []).find((x) => x.evidence_id === selection.id)
    const relDrivers = drivers.filter((dr) => dr.related_evidence_ids.includes(selection.id))
    if (!e && !unchanged) body = <p className="muted">{t("Evidence")}{' '}{selection.id}{' '}{t("is not part of the recorded change set.")}</p>
    else if (unchanged && !e) {
      body = (
        <div className="detail-body">
          <h3>{t("Evidence")}{' '}{unchanged.evidence_id}</h3>
          <div className="detail-fact"><span>{t("Status (both snapshots)")}</span><b><code>{unchanged.status}</code></b></div>
          <div className="detail-fact"><span>{t("Source")}</span><b>{unchanged.source ?? '—'}</b></div>
          <div className="detail-fact"><span>{t("Related event")}</span><b>{unchanged.event_id ?? '—'}</b></div>
          <p className="muted">{t("Unchanged evidence between the recorded snapshots.")}</p>
        </div>
      )
    } else if (e) {
      body = (
        <div className="detail-body">
          <h3>{t("Evidence")}{' '}{e.evidence_id}</h3>
          <div className="detail-fact"><span>{t("Change")}</span><b>{e.change_type.replace(/_/g, ' ')}</b></div>
          <div className="detail-fact"><span>{t("Previous status")}</span><b>{e.previous_status ? <code>{e.previous_status}</code> : '—'}</b></div>
          <div className="detail-fact"><span>{t("Current status")}</span><b>{e.current_status ? <code>{e.current_status}</code> : '—'}</b></div>
          <div className="detail-fact"><span>{t("Status basis")}</span><b>{e.status_basis ?? '—'}</b></div>
          <div className="detail-fact"><span>{t("Source")}</span><b>{e.source ?? '—'}{e.source_reliability !== null && e.source_reliability !== undefined ? ` · ${t('reliability')} ${e.source_reliability}` : ''}</b></div>
          {e.source_url && <div className="detail-fact"><span>{t("Source URL")}</span><b><a href={e.source_url} target="_blank" rel="noreferrer">{t("original source")}</a></b></div>}
          {e.previous_source_url && <div className="detail-fact"><span>{t("Previous URL")}</span><b><a href={e.previous_source_url} target="_blank" rel="noreferrer">{t("previous source")}</a></b></div>}
          <div className="detail-fact"><span>{t("Published")}</span><b>{ts(e.published_at)}</b></div>
          <div className="detail-fact"><span>{t("Collected")}</span><b>{ts(e.collected_at)}</b></div>
          <div className="detail-fact"><span>{t("Related event")}</span><b>{e.event_id ?? '—'}{e.event_id && <button className="rc-ref" onClick={() => onSelect({ kind: 'event', id: e.event_id as string })}>{t("open event")}</button>}</b></div>
          <div className="detail-fact"><span>{t("Dimension")}</span><b>{dimName(e.dimension_id)}</b></div>
          {e.explanation && <div className="drawer-section"><b>{t("Change explanation")}</b><p>{e.explanation}</p></div>}
          <div className="drawer-section"><b>{t("Related drivers (")}{relDrivers.length})</b>{relDrivers.length === 0 ? <p className="muted">{t("None.")}</p> : relDrivers.map((dr) => <p key={dr.driver_id ?? dr.driver_name}><span className={`rc-tier ${tierClass(dr.evidence_tier)}`}>{dr.evidence_tier}</span> {dr.attribution_explanation}</p>)}</div>
        </div>
      )
    }
  }

  return (
    <aside className="panel-drawer rc-drawer" role="dialog" aria-modal="false" aria-label={t("Risk change detail")}>
      <div className="drawer-head">
        <div className="eyebrow">{t("RISK CHANGE DETAIL ·")}{' '}{dirLabel(cmp.overall?.change_direction ?? '')}</div>
        <button className="drawer-close" onClick={onClose} aria-label={t("Close")}><X size={17} /></button>
      </div>
      {body}
    </aside>
  )
}
