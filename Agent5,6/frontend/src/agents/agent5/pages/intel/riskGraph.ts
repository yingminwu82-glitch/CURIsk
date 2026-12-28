import type { CorporateAssessment } from '../../../../shared/types'
import { DIMENSIONS } from '../shared'
import { PROPAGATION_MODEL } from './propagation'
import { tStatic } from '../../i18n/runtime'

export type NodeKind = 'entity' | 'dimension' | 'event' | 'evidence'
export type RelationStatus = 'OBSERVED' | 'INFERRED' | 'HYPOTHETICAL'

export interface GraphNodeSpec {
  id: string
  kind: NodeKind
  label: string
  sub?: string
  dimId?: string
  refId?: string
  status: RelationStatus
  note?: string
  position: { x: number; y: number }
}

export interface GraphEdgeSpec {
  id: string
  source: string
  target: string
  label: string
  status: RelationStatus
  rationale?: string
  dimId?: string
}

const DIM_X: Record<string, number> = {}
DIMENSIONS.forEach((d, i) => { DIM_X[d.id] = i * 250 - 625 })

/** Deterministic layered auto-layout: entity → dimensions → events → evidence (+ inferred dimension edges). */
export function buildRiskGraph(a: CorporateAssessment): { nodes: GraphNodeSpec[]; edges: GraphEdgeSpec[] } {
  const nodes: GraphNodeSpec[] = []
  const edges: GraphEdgeSpec[] = []
  const entityNodeId = `entity:${a.entity_id}`
  nodes.push({ id: entityNodeId, kind: 'entity', label: a.entity_id, sub: tStatic('Corporate Entity'), status: 'OBSERVED', position: { x: 0, y: 0 } })

  for (const d of DIMENSIONS) {
    const ds = a.dimension_scores.find((x) => x.dimension_id === d.id)
    const score = ds?.score ?? null
    nodes.push({
      id: `dim:${d.id}`, kind: 'dimension', label: tStatic(`dim.${d.id}`),
      sub: score == null ? tStatic('no score') : `${Math.round(score)}/100`,
      dimId: d.id, refId: d.id, status: 'OBSERVED', position: { x: DIM_X[d.id], y: 150 },
    })
    edges.push({ id: `obs:${entityNodeId}->dim:${d.id}`, source: entityNodeId, target: `dim:${d.id}`, label: tStatic('assessed'), status: 'OBSERVED', dimId: d.id })
  }

  const events = a.events ?? []
  const dimEventCount: Record<string, number> = {}
  let unclassifiedCount = 0
  const evidenceIds: string[] = []
  const evidenceDim: Record<string, string | undefined> = {}

  for (const ev of events) {
    const dim = ev.dimension_id && DIM_X[ev.dimension_id] != null ? ev.dimension_id : null
    let pos: { x: number; y: number }
    if (dim) {
      const j = (dimEventCount[dim] = (dimEventCount[dim] ?? 0) + 1) - 1
      pos = { x: DIM_X[dim], y: 320 + j * 82 }
    } else {
      pos = { x: 900, y: 320 + unclassifiedCount * 82 }
      unclassifiedCount += 1
    }
    nodes.push({
      id: `event:${ev.event_id}`, kind: 'event', label: ev.event_type.replace(/_/g, ' '),
      sub: new Date(ev.event_time).toLocaleDateString(), dimId: dim ?? undefined, refId: ev.event_id,
      status: 'OBSERVED', position: pos,
    })
    edges.push({ id: `obs:${entityNodeId}->event:${ev.event_id}`, source: entityNodeId, target: `event:${ev.event_id}`, label: tStatic('reported'), status: 'OBSERVED' })
    if (dim) {
      edges.push({ id: `obs:event:${ev.event_id}->dim:${dim}`, source: `event:${ev.event_id}`, target: `dim:${dim}`, label: tStatic('classified as'), status: 'OBSERVED', dimId: dim })
    }
    for (const eid of ev.evidence_ids ?? []) {
      if (!evidenceIds.includes(eid)) {
        evidenceIds.push(eid)
        evidenceDim[eid] = dim ?? undefined
      }
      edges.push({ id: `obs:event:${ev.event_id}->evidence:${eid}`, source: `event:${ev.event_id}`, target: `evidence:${eid}`, label: tStatic('cites'), status: 'OBSERVED', dimId: dim ?? undefined })
    }
  }

  evidenceIds.forEach((eid, i) => {
    nodes.push({
      id: `evidence:${eid}`, kind: 'evidence', label: eid, sub: tStatic('evidence ref (aggregate-only)'),
      dimId: evidenceDim[eid], refId: eid, status: 'OBSERVED',
      note: tStatic('Per-evidence verification detail is not exposed by contract v1.0.0 (aggregates only).'),
      position: { x: (i % 6) * 200 - 540, y: 600 + Math.floor(i / 6) * 74 },
    })
  })

  for (const pe of PROPAGATION_MODEL) {
    edges.push({
      id: `inf:${pe.from}->${pe.to}`, source: `dim:${pe.from}`, target: `dim:${pe.to}`,
      label: tStatic('inferred · {strength}', { strength: pe.strength }), status: 'INFERRED', rationale: pe.rationale, dimId: pe.from,
    })
  }

  return { nodes, edges }
}

/** Node ids kept when filtering the graph to one risk dimension (its events + their evidence + the entity). */
export function nodesForDimension(graph: { nodes: GraphNodeSpec[]; edges: GraphEdgeSpec[] }, dimId: string): Set<string> {
  const keep = new Set<string>([`dim:${dimId}`])
  for (const n of graph.nodes) {
    if (n.kind === 'entity') keep.add(n.id)
  }
  const eventsOfDim = graph.nodes.filter((n) => n.kind === 'event' && n.dimId === dimId).map((n) => n.id)
  eventsOfDim.forEach((id) => keep.add(id))
  for (const e of graph.edges) {
    if (eventsOfDim.includes(e.source) && e.target.startsWith('evidence:')) keep.add(e.target)
  }
  return keep
}
