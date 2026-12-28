import { useEffect, useMemo, useState } from 'react'
import { Pencil, Plus, RefreshCw, Trash2, X } from 'lucide-react'
import { agent6Api } from './services/agent6Api'
import type {
  A6EntityGraphNode, A6EntityRelationship, A6EntityRelationshipGraph, A6EntityRelationshipListResponse, A6ExposureNetwork,
} from './types/agent6'
import { useA6 } from './i18n'
import { DataNatureChip, ErrorBox, Field, fmtMoney, fmtNum, Notice, Section, useLoader } from './shared'
import RelationshipGraph from './RelationshipGraph'
import { relationshipTypeLabel } from './relationshipMeta'
import {
  ConfirmedInferredChart, DirectIndirectExposureChart, ExposureConcentrationTreemaps, TopExposureEntitiesCharts,
} from './components/Module01Charts'

const DIRECTION_OPTIONS = ['OUTBOUND', 'BIDIRECTIONAL']
const BASIS_OPTIONS = ['CONFIRMED', 'INFERRED']
const CONFIDENCE_OPTIONS = ['HIGH', 'MEDIUM', 'LOW', 'UNKNOWN']
const RELATION_TYPES = ['PARENT_SUBSIDIARY', 'SHAREHOLDER_INVESTEE', 'DIRECTOR_COMPANY', 'SUPPLIER_BUYER', 'CUSTOMER_COMPANY', 'GUARANTOR_BORROWER', 'RELATED_PARTY', 'BUSINESS_PARTNER', 'CUSTOM']

interface RelForm {
  target: string; type: string; direction: string; basis: string; confidence: string
  source_reference: string; evidence_refs: string; valid_from: string; valid_until: string; notes: string
}
const EMPTY_FORM: RelForm = {
  target: '', type: 'PARENT_SUBSIDIARY', direction: 'OUTBOUND', basis: '', confidence: 'MEDIUM',
  source_reference: '', evidence_refs: '', valid_from: '', valid_until: '', notes: '',
}

function relTypeLabel(t: (key: string) => string, language: 'en' | 'zh-CN' | 'zh-TW', value: string): string {
  return relationshipTypeLabel(t, language, value)
}

function ExposureCell({ row, currency }: { row: Record<string, any>; currency?: string }) {
  const { t } = useA6()
  const exps = (row.exposures_by_currency || row.exposures || []) as any[]
  const list = currency ? exps.filter((x) => x.currency === currency) : exps
  if (!list.length) return <span className="muted">{t('Not recorded')}</span>
  return (
    <span>
      {list.map((x) => {
        const val = x.outstanding !== undefined ? x.outstanding : x.adjusted_potentially_affected_exposure
        return <span key={x.currency} className="rc-chip muted">{x.currency} {fmtMoney(val, x.currency, { notRecorded: t('Not recorded') })}</span>
      })}
    </span>
  )
}

export type NetworkPanelView = 'network' | 'relationships' | 'exposure' | 'all'

export default function RelationshipNetworkPanel({ entityId, tick, view = 'all' }: {
  entityId: string
  tick: number
  view?: NetworkPanelView
}) {
  const { t, e, language } = useA6()
  const [netRoot, setNetRoot] = useState(entityId)
  const [depth, setDepth] = useState(2)
  const [fType, setFType] = useState('')
  const [fBasis, setFBasis] = useState('')
  const [minConf, setMinConf] = useState('')
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [selectedEdgeId, setSelectedEdgeId] = useState<string | null>(null)
  const [form, setForm] = useState<RelForm>(EMPTY_FORM)
  const [editingRelId, setEditingRelId] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const [msg, setMsg] = useState('')
  const [busy, setBusy] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)

  const showNetwork = view === 'network' || view === 'all'
  const showRelationships = view === 'relationships' || view === 'all'
  const showExposure = view === 'exposure' || view === 'all'

  useEffect(() => {
    setNetRoot(entityId); setSelectedNodeId(null); setSelectedEdgeId(null); setErr(''); setMsg('')
    setEditingRelId(null); setForm(EMPTY_FORM)
  }, [entityId])
  useEffect(() => { setSelectedNodeId(null); setSelectedEdgeId(null) }, [netRoot, depth, fType, fBasis, minConf])

  const opts = { depth, types: fType || undefined, basis: fBasis || undefined, minConfidence: minConf || undefined }
  const rels = useLoader<A6EntityRelationshipListResponse>(() => agent6Api.entityRelationships(netRoot), [netRoot, tick, refreshKey])
  const graph = useLoader<A6EntityRelationshipGraph>(
    () => agent6Api.relationshipGraph(netRoot, opts),
    [netRoot, tick, refreshKey, depth, fType, fBasis, minConf],
  )
  const network = useLoader<A6ExposureNetwork>(
    () => agent6Api.exposureNetwork(netRoot, opts),
    [netRoot, tick, refreshKey, depth, fType, fBasis, minConf],
  )
  const refresh = () => setRefreshKey((k) => k + 1)

  const selectedNode: A6EntityGraphNode | null = useMemo(() => {
    const nodes = graph.data?.nodes ?? []
    if (selectedNodeId) {
      const found = nodes.find((n) => n.entity_id === selectedNodeId)
      if (found) return found
    }
    return nodes.find((n) => n.depth === 0) ?? nodes[0] ?? null
  }, [graph.data, selectedNodeId])

  const selectedEdge = useMemo(() => {
    if (!selectedEdgeId) return null
    return (graph.data?.edges ?? []).find((ed) => ed.edge_id === selectedEdgeId) ?? null
  }, [graph.data, selectedEdgeId])

  const setF = (k: keyof RelForm, v: string) => setForm((p) => ({ ...p, [k]: v }))

  const startEdit = (r: A6EntityRelationship) => {
    setErr(''); setMsg(''); setEditingRelId(r.relationship_id)
    setForm({
      target: r.target_entity_id, type: r.relationship_type, direction: r.direction,
      basis: r.relation_basis, confidence: r.confidence,
      source_reference: r.source_reference ?? '', evidence_refs: (r.evidence_refs ?? []).join(', '),
      valid_from: r.valid_from ?? '', valid_until: r.valid_until ?? '', notes: r.notes ?? '',
    })
  }
  const cancelEdit = () => { setEditingRelId(null); setForm({ ...EMPTY_FORM, type: form.type, direction: form.direction, confidence: form.confidence }) }

  const save = async () => {
    setErr(''); setMsg('')
    if (!editingRelId && !form.target.trim()) { setErr(t('Target enterprise ID is required.')); return }
    setBusy(true)
    try {
      const body: Record<string, unknown> = {
        relationship_type: form.type, direction: form.direction, confidence: form.confidence,
      }
      if (form.basis) body.relation_basis = form.basis
      const refs = form.evidence_refs.split(',').map((x) => x.trim()).filter(Boolean)
      if (editingRelId) {
        body.source_reference = form.source_reference.trim() ? form.source_reference.trim() : null
        body.evidence_refs = refs
        body.valid_from = form.valid_from || null
        body.valid_until = form.valid_until || null
        body.notes = form.notes.trim() ? form.notes.trim() : null
        const updated = await agent6Api.updateEntityRelationship(editingRelId, body)
        setMsg(t('Relationship {id} updated ({basis}).', { id: updated.relationship_id, basis: e(updated.relation_basis) }))
        setEditingRelId(null)
        setForm({ ...EMPTY_FORM, type: form.type, direction: form.direction, confidence: form.confidence })
      } else {
        body.target_entity_id = form.target.trim()
        if (form.source_reference.trim()) body.source_reference = form.source_reference.trim()
        if (refs.length) body.evidence_refs = refs
        if (form.valid_from) body.valid_from = form.valid_from
        if (form.valid_until) body.valid_until = form.valid_until
        if (form.notes.trim()) body.notes = form.notes.trim()
        const created = await agent6Api.addEntityRelationship(netRoot, body)
        setMsg(t('Relationship {id} recorded ({basis}).', { id: created.relationship_id, basis: e(created.relation_basis) }))
        setForm({ ...EMPTY_FORM, type: form.type, direction: form.direction, confidence: form.confidence })
      }
      refresh()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }

  const remove = async (id: string) => {
    if (!window.confirm(t('Delete relationship {id}?', { id }))) return
    setErr('')
    try {
      await agent6Api.deleteEntityRelationship(id)
      if (editingRelId === id) cancelEdit()
      setMsg(t('Relationship {id} deleted.', { id }))
      refresh()
    } catch (error) { setErr(error instanceof Error ? error.message : String(error)) }
  }

  const g = graph.data
  const n = network.data
  const rawExpiry = (row: { outstanding: number | null; outstanding_partial?: boolean }) => fmtMoney(row.outstanding, undefined, { notRecorded: t('Not recorded') }) + (row.outstanding_partial ? ` (${t('partial')})` : '')

  const filterBar = (
    <div className="a6-filters a6-cls-filters">
      <span className="rc-chip info" data-testid="a6-net-root">{t('Network root')}: <code>{netRoot}</code></span>
      <label className="a6-filter"><span>{t('Depth')}</span>
        <select data-testid="a6-net-depth" value={depth} onChange={(ev) => setDepth(Number(ev.target.value))}>
          {[1, 2, 3].map((d) => <option key={d} value={d}>{t('{n} hop(s)', { n: d })}</option>)}
        </select>
      </label>
      <label className="a6-filter"><span>{t('Relationship type')}</span>
        <select data-testid="a6-net-type" value={fType} onChange={(ev) => setFType(ev.target.value)}>
          <option value="">{t('All relationship types')}</option>
          {RELATION_TYPES.map((rt) => <option key={rt} value={rt}>{relTypeLabel(t, language, rt)}</option>)}
        </select>
      </label>
      <label className="a6-filter"><span>{t('Basis')}</span>
        <select data-testid="a6-net-basis" value={fBasis} onChange={(ev) => setFBasis(ev.target.value)}>
          <option value="">{t('All bases')}</option>
          {BASIS_OPTIONS.map((b) => <option key={b} value={b}>{e(b)}</option>)}
        </select>
      </label>
      <label className="a6-filter"><span>{t('Min confidence')}</span>
        <select data-testid="a6-net-min-conf" value={minConf} onChange={(ev) => setMinConf(ev.target.value)}>
          <option value="">{t('Any confidence')}</option>
          {CONFIDENCE_OPTIONS.map((c) => <option key={c} value={c}>{e(c)}</option>)}
        </select>
      </label>
    </div>
  )

  const networkSection = (
    <Section title={t('Related Entities & Relationship Network')} testId="a6-network-panel"
      sub={t('Recorded enterprise relationships and a bounded relationship graph rendered with Cytoscape.js. Relationship association is not causation and does not imply risk transfer; confirmed and inferred relationships are shown separately.')}
      actions={(
        <>
          {netRoot !== entityId && <button type="button" className="rc-btn" data-testid="a6-net-back-root" onClick={() => setNetRoot(entityId)}>{t('Back to {entity}', { entity: entityId })}</button>}
          <button type="button" className="rc-btn" data-testid="a6-net-refresh" onClick={refresh} disabled={graph.loading || network.loading}><RefreshCw size={12} /> {t('Refresh')}</button>
        </>
      )}>
      {err && <ErrorBox message={err} />}
      {msg && <Notice tone="info" testId="a6-net-msg">{msg}</Notice>}
      <Notice tone="muted" testId="a6-net-causation">{t('Relationship association ≠ causation. A recorded or inferred relationship does not prove risk transfer; exposure and risk values are shown as separate recorded/read-only facts.')}</Notice>
      {filterBar}
      {graph.error && <ErrorBox message={graph.error} />}
      {network.error && <ErrorBox message={network.error} />}
      {graph.loading && !g && <div className="empty-note">{t('Loading relationship graph…')}</div>}
      {g && (
        <>
          <div className="a6-chip-row" data-testid="a6-net-graph-summary">
            <span className="rc-chip muted">{t('{n} enterprise(s) · {m} relationship(s)', { n: g.node_count, m: g.edge_count })}</span>
            <span className="rc-chip info">{t('Confirmed edges')}: {g.edges.filter((x) => x.relation_basis === 'CONFIRMED').length}</span>
            <span className="rc-chip warn">{t('Inferred edges')}: {g.edges.filter((x) => x.relation_basis === 'INFERRED').length}</span>
            {g.truncated && <span className="rc-chip err">{t('Graph truncated at max node limit')}</span>}
            <span className="rc-chip muted">{t('As of')}: {g.as_of}</span>
            {selectedNode && selectedNode.depth > 0 && <span className="rc-chip ok" data-testid="a6-net-path-highlight">{t('Path to origin highlighted: {path}', { path: (selectedNode.path?.entity_ids ?? []).join(' → ') })}</span>}
          </div>
          {g.nodes.length <= 1 && <div className="empty-note" data-testid="a6-net-empty">{t('No relationships connect this enterprise within the selected filters and depth.')}</div>}
          <div data-testid="a6-net-graph">
            <RelationshipGraph graph={g} selectedEntityId={selectedNode?.entity_id ?? null} onSelectEntity={(id) => { setSelectedNodeId(id); setSelectedEdgeId(null) }}
              selectedEdgeId={selectedEdgeId} onSelectEdge={(id) => { setSelectedEdgeId(id); if (id) setSelectedNodeId(null) }} />
          </div>
          {selectedNode && (
            <div className="a6-cls-result" data-testid="a6-net-node-detail">
              <div className="a6-chip-row">
                <b>{selectedNode.entity_label}</b> <code>{selectedNode.entity_id}</code>
                <span className="rc-chip info">{t(selectedNode.role === 'ORIGIN' ? 'Origin enterprise' : selectedNode.role === 'DIRECT' ? 'Direct relationship' : 'Indirect relationship')}</span>
                <span className="rc-chip muted">{t('depth {n}', { n: selectedNode.depth })}</span>
                <DataNatureChip nature={selectedNode.data_nature} />
              </div>
              <p className="muted rc-foot" data-testid="a6-net-node-path">
                {t('Path: {path}', { path: (selectedNode.path?.entity_ids ?? [selectedNode.entity_id]).join(' → ') })}
                {selectedNode.path?.relationship_types?.length ? ` · ${selectedNode.path.relationship_types.map((x) => relTypeLabel(t, language, x)).join(' → ')}` : ''}
                {selectedNode.path?.relation_bases?.length ? ` · ${selectedNode.path.relation_bases.map((x) => e(x)).join(' → ')}` : ''}
                {selectedNode.path?.path_weight !== null && selectedNode.path?.path_weight !== undefined ? ` · ${t('path weight {w}', { w: fmtNum(selectedNode.path.path_weight, 3) })}` : ''}
              </p>
              <div className="a6-two-col">
                <div>
                  <b className="a6-block-title">{t('Recorded exposure (active facilities)')}</b>
                  {selectedNode.recorded_exposure.actual_outstanding_exposure !== null && (
                    <p data-testid="a6-net-node-exposure">{fmtMoney(selectedNode.recorded_exposure.actual_outstanding_exposure, selectedNode.recorded_exposure.currencies[0])}</p>
                  )}
                  {Object.values(selectedNode.recorded_exposure.by_currency ?? {}).length === 0
                    ? <p className="muted" data-testid="a6-net-node-no-exposure">{t('Not recorded — no active credit facility with a recorded outstanding amount.')}</p>
                    : (
                      <table className="rc-table" data-testid="a6-net-node-exposure-table">
                        <thead><tr><th>{t('Currency')}</th><th>{t('Outstanding')}</th><th>{t('Credit limit')}</th><th>{t('Undrawn')}</th></tr></thead>
                        <tbody>
                          {Object.values(selectedNode.recorded_exposure.by_currency ?? {}).map((row) => (
                            <tr key={row.currency}><td>{row.currency}</td><td>{rawExpiry(row)}</td><td>{fmtMoney(row.credit_limit, row.currency, { notRecorded: t('Not recorded') })}</td><td>{fmtMoney(row.undrawn, row.currency, { notRecorded: t('Not recorded') })}</td></tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  {selectedNode.recorded_exposure.missing?.map((m, i) => <p key={i} className="muted rc-foot">{t(m)}</p>)}
                </div>
                <div>
                  <b className="a6-block-title">{t('Agent 5 risk snapshot (read-only)')}</b>
                  {selectedNode.agent5_risk.available
                    ? (
                      <p data-testid="a6-net-node-risk">{t('Risk score {score} · level {level}', { score: fmtNum(selectedNode.agent5_risk.risk_score), level: selectedNode.agent5_risk.risk_level ?? '—' })} <span className="muted">· {selectedNode.agent5_risk.snapshot_id}</span></p>
                    )
                    : <p className="muted" data-testid="a6-net-node-no-risk">{t('No Agent 5 assessment snapshot exists for this enterprise — risk values are unavailable.')}</p>}
                </div>
              </div>
              {selectedNode.entity_id !== netRoot && (
                <div className="mon-actions a6-actions-row">
                  <button type="button" className="rc-btn primary" data-testid="a6-net-explore-node" onClick={() => setNetRoot(selectedNode.entity_id)}>{t('Explore from {entity}', { entity: selectedNode.entity_id })}</button>
                </div>
              )}
            </div>
          )}
          {selectedEdge && (
            <div className="a6-cls-result" data-testid="a6-net-edge-detail">
              <div className="a6-chip-row">
                <b>{t('Selected relationship edge')}</b> <code>{selectedEdge.relationship_id}</code>
                <span className={`rc-chip ${selectedEdge.relation_basis === 'CONFIRMED' ? 'ok' : 'warn'}`}>{e(selectedEdge.relation_basis)}</span>
                <span className="rc-chip muted">{relTypeLabel(t, language, selectedEdge.relationship_type)}</span>
                <button type="button" className="rc-btn" data-testid="a6-net-edge-close" onClick={() => setSelectedEdgeId(null)}><X size={12} /> {t('Close')}</button>
              </div>
              <dl className="a6-kv">
                <div><dt>{t('From → To')}</dt><dd><code>{selectedEdge.source_entity_id}</code> → <code>{selectedEdge.target_entity_id}</code></dd></div>
                <div><dt>{t('Direction / traversal')}</dt><dd>{e(selectedEdge.direction)} · {t('traversed')} {e(selectedEdge.traversal_direction)}</dd></div>
                <div><dt>{t('Confidence / weights')}</dt><dd>{e(selectedEdge.confidence)} ({fmtNum(selectedEdge.confidence_weight, 2)}) · {t('basis weight')} {fmtNum(selectedEdge.basis_weight, 2)}</dd></div>
                <div><dt>{t('Validity')}</dt><dd>{selectedEdge.valid_from ?? '—'} → {selectedEdge.valid_until ?? '—'}</dd></div>
                <div><dt>{t('Status')}</dt><dd>{selectedEdge.effective_status ? e(selectedEdge.effective_status) : '—'}</dd></div>
                <div><dt>{t('Source reference')}</dt><dd>{selectedEdge.source_reference || '—'}</dd></div>
              </dl>
              <p className="muted rc-foot"><b>{t('Evidence references')}:</b> {(selectedEdge.evidence_refs && selectedEdge.evidence_refs.length) ? selectedEdge.evidence_refs.join(', ') : '—'}</p>
              {selectedEdge.notes && <p className="muted rc-foot"><b>{t('Notes')}:</b> {selectedEdge.notes}</p>}
            </div>
          )}
          {g.edges.length > 0 && (
            <div className="rc-table-wrap">
              <table className="rc-table" data-testid="a6-net-edges-table">
                <thead><tr><th>{t('Relationship')}</th><th>{t('From → To')}</th><th>{t('Type')}</th><th>{t('Basis')}</th><th>{t('Confidence')}</th><th>{t('Direction')}</th><th>{t('Validity')}</th><th>{t('Status')}</th></tr></thead>
                <tbody>
                  {g.edges.map((edge) => (
                    <tr key={edge.edge_id} data-testid={`a6-net-edge-row-${edge.edge_id}`} data-basis={edge.relation_basis}
                      className={selectedEdgeId === edge.edge_id ? 'm04-row-active' : ''} onClick={() => setSelectedEdgeId(edge.edge_id)} style={{ cursor: 'pointer' }}>
                      <td><code>{edge.relationship_id}</code>{edge.source_reference ? <div className="muted rc-foot">{edge.source_reference}</div> : null}</td>
                      <td><code>{edge.source_entity_id}</code> → <code>{edge.target_entity_id}</code></td>
                      <td>{relTypeLabel(t, language, edge.relationship_type)}</td>
                      <td><span className={`rc-chip ${edge.relation_basis === 'CONFIRMED' ? 'ok' : 'warn'}`}>{e(edge.relation_basis)}</span></td>
                      <td>{e(edge.confidence)} <span className="muted">({fmtNum(edge.confidence_weight, 2)})</span></td>
                      <td>{e(edge.direction)} <span className="muted">· {t('traversed')} {e(edge.traversal_direction)}</span></td>
                      <td>{edge.valid_from ?? '—'} → {edge.valid_until ?? '—'}</td>
                      <td>{edge.effective_status ? e(edge.effective_status) : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </Section>
  )

  const relationshipsSections = (
    <div className="a6-two-col" data-testid="a6-relationship-workspace">
      <Section title={t('Recorded Relationships for {entity} ({n})', { entity: netRoot, n: rels.data?.total ?? 0 })} testId="a6-rel-list"
        sub={t('Relationships where this enterprise is source or target. Other enterprises’ unrelated relationships are never returned.')}>
        {err && <ErrorBox message={err} />}
        {msg && <Notice tone="info" testId="a6-net-msg">{msg}</Notice>}
        {rels.error && <ErrorBox message={rels.error} />}
        {rels.loading && !rels.data && <div className="empty-note">{t('Loading relationships…')}</div>}
        {rels.data && rels.data.items.length === 0 && <div className="empty-note" data-testid="a6-rel-list-empty">{t('No relationships are recorded for this enterprise yet.')}</div>}
        {rels.data && rels.data.items.length > 0 && (
          <div className="rc-table-wrap">
            <table className="rc-table" data-testid="a6-rel-list-table">
              <thead><tr><th>{t('Counterparty')}</th><th>{t('Type')}</th><th>{t('Basis')}</th><th>{t('Confidence')}</th><th>{t('Validity')}</th><th>{t('Status')}</th><th /></tr></thead>
              <tbody>
                {rels.data.items.map((r) => (
                  <tr key={r.relationship_id} data-testid={`a6-rel-row-${r.relationship_id}`} className={editingRelId === r.relationship_id ? 'm04-row-active' : ''}>
                    <td><code>{r.counterparty_entity_id}</code><div className="muted rc-foot"><code>{r.relationship_id}</code> · {e(r.connection_direction ?? '')}</div></td>
                    <td>{relTypeLabel(t, language, r.relationship_type)}</td>
                    <td><span className={`rc-chip ${r.relation_basis === 'CONFIRMED' ? 'ok' : 'warn'}`}>{e(r.relation_basis)}</span></td>
                    <td>{e(r.confidence)}</td>
                    <td>{r.valid_from ?? '—'} → {r.valid_until ?? '—'}</td>
                    <td>{r.effective_status ? e(r.effective_status) : e(r.status ?? '')}</td>
                    <td>
                      <div className="mon-actions">
                        <button type="button" className="rc-btn" data-testid={`a6-rel-edit-${r.relationship_id}`} onClick={() => startEdit(r)}><Pencil size={12} /> {t('Edit')}</button>
                        <button type="button" className="rc-btn" data-testid={`a6-rel-delete-${r.relationship_id}`} onClick={() => void remove(r.relationship_id)}><Trash2 size={12} /> {t('Delete')}</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Section>

      <Section title={editingRelId ? t('Edit Relationship {id}', { id: editingRelId }) : t('Add Relationship from {entity}', { entity: netRoot })} testId="a6-rel-form"
        sub={t('Relationships are recorded Agent 6 inputs. Use a source reference or evidence for confirmed relationships; without evidence a relationship is stored as inferred.')}>
        <div className="a6-form-grid">
          <Field label={t('Target enterprise ID')}><input data-testid="a6-rel-target" value={form.target} disabled={Boolean(editingRelId)} onChange={(ev) => setF('target', ev.target.value)} /></Field>
          <Field label={t('Relationship type')}>
            <select data-testid="a6-rel-type" value={form.type} onChange={(ev) => setF('type', ev.target.value)}>
              {RELATION_TYPES.map((rt) => <option key={rt} value={rt}>{relTypeLabel(t, language, rt)}</option>)}
            </select>
          </Field>
          <Field label={t('Direction')}>
            <select data-testid="a6-rel-direction" value={form.direction} onChange={(ev) => setF('direction', ev.target.value)}>
              {DIRECTION_OPTIONS.map((d) => <option key={d} value={d}>{e(d)}</option>)}
            </select>
          </Field>
          <Field label={t('Basis')}>
            <select data-testid="a6-rel-basis" value={form.basis} onChange={(ev) => setF('basis', ev.target.value)}>
              {!editingRelId && <option value="">{t('Auto from evidence')}</option>}
              {BASIS_OPTIONS.map((b) => <option key={b} value={b}>{e(b)}</option>)}
            </select>
          </Field>
          <Field label={t('Confidence')}>
            <select data-testid="a6-rel-confidence" value={form.confidence} onChange={(ev) => setF('confidence', ev.target.value)}>
              {CONFIDENCE_OPTIONS.map((c) => <option key={c} value={c}>{e(c)}</option>)}
            </select>
          </Field>
          <Field label={t('Source reference')}><input data-testid="a6-rel-source" value={form.source_reference} onChange={(ev) => setF('source_reference', ev.target.value)} /></Field>
          <Field label={t('Evidence references (comma separated)')}><input data-testid="a6-rel-evidence" value={form.evidence_refs} onChange={(ev) => setF('evidence_refs', ev.target.value)} /></Field>
          <Field label={t('Valid from')}><input data-testid="a6-rel-valid-from" type="date" value={form.valid_from} onChange={(ev) => setF('valid_from', ev.target.value)} /></Field>
          <Field label={t('Valid until')}><input data-testid="a6-rel-valid-until" type="date" value={form.valid_until} onChange={(ev) => setF('valid_until', ev.target.value)} /></Field>
          <Field label={t('Notes')} wide><input data-testid="a6-rel-notes" value={form.notes} onChange={(ev) => setF('notes', ev.target.value)} /></Field>
        </div>
        {editingRelId && <p className="muted rc-foot">{t('Counterparty cannot be changed while editing this relationship; delete and recreate it if the counterparty is wrong.')}</p>}
        <div className="mon-actions a6-actions-row">
          {editingRelId ? (
            <>
              <button type="button" className="rc-btn primary" data-testid="a6-rel-save-edit" onClick={() => void save()} disabled={busy}><Pencil size={13} /> {busy ? t('Saving…') : t('Save relationship')}</button>
              <button type="button" className="rc-btn" data-testid="a6-rel-cancel-edit" onClick={cancelEdit} disabled={busy}><X size={13} /> {t('Cancel edit')}</button>
            </>
          ) : (
            <button type="button" className="rc-btn primary" data-testid="a6-rel-add" onClick={() => void save()} disabled={busy || !form.target.trim()}><Plus size={13} /> {busy ? t('Saving…') : t('Add relationship')}</button>
          )}
        </div>
      </Section>
    </div>
  )

  const exposureSection = (
    <Section title={t('Exposure Network & Concentration')} testId="a6-exposure-network"
      sub={t('Direct exposure objects are directly related enterprises (depth 1); indirect exposure objects are reached at depth ≥ 2. Exposure values are recorded facility data; risk values are read-only Agent 5 snapshots. No value is propagated along relationships and currencies are never mixed in one total.')}>
      {network.loading && !n && <div className="empty-note">{t('Loading exposure network…')}</div>}
      {n && (
        <>
          <div className="a6-chip-row" data-testid="a6-net-summary">
            <span className="rc-chip muted">{t('Direct enterprises')}: {n.direct_exposure.length}</span>
            <span className="rc-chip muted">{t('Indirect enterprises')}: {n.indirect_exposure.length}</span>
            <span className="rc-chip ok">{t('Confirmed edges')}: {n.confirmed_edge_count}</span>
            <span className="rc-chip warn">{t('Inferred edges')}: {n.inferred_edge_count}</span>
            <span className="rc-chip muted">{t('Risk-associated enterprises')}: {n.risk_nodes.length}</span>
          </div>
          <div className="a6-chart-grid a6-chart-grid-2">
            <DirectIndirectExposureChart network={n} loading={network.loading} error={network.error} />
            <ConfirmedInferredChart network={n} loading={network.loading} error={network.error} />
          </div>
          <TopExposureEntitiesCharts network={n} loading={network.loading} error={network.error} />
          <ExposureConcentrationTreemaps network={n} loading={network.loading} error={network.error} />
          {n.gaps.map((gap, i) => <p key={i} className="muted rc-foot" data-testid={`a6-net-gap-${i}`}>{t(gap)}</p>)}
          {n.concentration.length > 0 && (
            <>
              <b className="a6-block-title">{t('Recorded exposure concentration')}</b>
              <div className="rc-table-wrap">
                <table className="rc-table" data-testid="a6-net-concentration">
                  <thead><tr><th>{t('Currency')}</th><th>{t('Total recorded outstanding')}</th><th>{t('Top exposure sources')}</th><th>{t('HHI')}</th></tr></thead>
                  <tbody>
                    {n.concentration.map((c) => (
                      <tr key={c.currency}>
                        <td>{c.currency}</td>
                        <td>{fmtMoney(c.total_recorded_outstanding, c.currency)}</td>
                        <td>{c.top_nodes.map((x) => <span key={x.entity_id} className="rc-chip muted">{x.entity_id} · {fmtMoney(x.outstanding, c.currency)} · {fmtNum(x.share * 100, 1)}%</span>)}</td>
                        <td>{fmtNum(c.hhi, 3)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="muted rc-foot">{t(n.concentration[0].basis)}</p>
            </>
          )}
          {n.direct_indirect.length > 0 && (
            <div className="a6-chip-row" data-testid="a6-net-direct-indirect">
              {n.direct_indirect.map((d) => (
                <span key={d.currency} className="rc-chip info">
                  {t('{currency} direct recorded {direct} ({ds}) · indirect {indirect} ({isd})', {
                    currency: d.currency,
                    direct: fmtMoney(d.direct_recorded_outstanding, d.currency, { notRecorded: t('Not recorded') }),
                    ds: d.direct_share === null ? '—' : `${fmtNum(d.direct_share * 100, 1)}%`,
                    indirect: fmtMoney(d.indirect_recorded_outstanding, d.currency, { notRecorded: t('Not recorded') }),
                    isd: d.indirect_share === null ? '—' : `${fmtNum(d.indirect_share * 100, 1)}%`,
                  })}
                </span>
              ))}
            </div>
          )}
          {[
            { key: 'direct', label: t('Direct exposure objects (depth 1)'), rows: n.direct_exposure },
            { key: 'indirect', label: t('Indirect exposure objects (depth ≥ 2)'), rows: n.indirect_exposure },
          ].map((group) => (
            <div key={group.key} data-testid={`a6-net-${group.key}-list`}>
              <b className="a6-block-title">{group.label} ({group.rows.length})</b>
              {group.rows.length === 0 ? <p className="muted">{t('None.')}</p> : (
                <div className="rc-table-wrap">
                  <table className="rc-table" data-testid={`a6-net-${group.key}-table`}>
                    <thead><tr><th>{t('Enterprise')}</th><th>{t('Path')}</th><th>{t('Basis / confidence')}</th><th>{t('Recorded exposure')}</th><th>{t('Agent 5 risk')}</th><th>{t('Missing')}</th></tr></thead>
                    <tbody>
                      {group.rows.map((row) => (
                        <tr key={row.entity_id} data-testid={`a6-net-${group.key}-row-${row.entity_id}`}>
                          <td><b>{row.entity_label}</b><div className="muted rc-foot"><code>{row.entity_id}</code></div></td>
                          <td>{row.path.entity_ids.join(' → ')}<div className="muted rc-foot">{row.relationship_types_on_path.map((x) => relTypeLabel(t, language, x)).join(' → ')}</div></td>
                          <td>{row.relation_bases_on_path.map((x) => e(x)).join(' → ')}<div className="muted rc-foot">{row.min_confidence_on_path ? e(row.min_confidence_on_path) : '—'} · {t('path weight {w}', { w: fmtNum(row.path_weight, 3) })}</div></td>
                          <td><ExposureCell row={row as any} />{row.missing?.some((m) => m.includes('facility')) ? <div className="muted rc-foot">{t('Exposure not recorded')}</div> : null}</td>
                          <td>{row.agent5_risk_available ? <>{fmtNum(row.agent5_risk_score)} · {row.agent5_risk_level ?? '—'}</> : <span className="muted">{t('Unavailable')}</span>}</td>
                          <td>{row.missing?.length ? row.missing.map((m, i) => <div key={i} className="muted rc-foot">{t(m)}</div>) : '—'}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ))}
          <p className="muted rc-foot" data-testid="a6-net-basis">{t(n.basis)}</p>
        </>
      )}
    </Section>
  )

  return (
    <>
      {showNetwork && networkSection}
      {showRelationships && relationshipsSections}
      {showExposure && exposureSection}
    </>
  )
}
