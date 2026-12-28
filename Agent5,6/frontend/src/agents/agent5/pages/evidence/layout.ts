import type { EvidenceGraphEdge, EvidenceGraphNode } from '../../../../shared/types'

export const KIND_ORDER = ['assessment', 'dimension', 'driver', 'event', 'evidence', 'source'] as const

export const LAYER_X: Record<string, number> = {
  assessment: 0, dimension: 250, driver: 480, event: 710, evidence: 970, source: 1230,
}

export const NODE_SIZE: Record<string, { w: number; h: number }> = {
  assessment: { w: 224, h: 70 },
  dimension: { w: 202, h: 60 },
  driver: { w: 188, h: 56 },
  event: { w: 202, h: 62 },
  evidence: { w: 224, h: 74 },
  source: { w: 204, h: 64 },
}

const DIM_ORDER = ['financial_risk', 'legal_regulatory_risk', 'reputation_risk', 'operational_risk', 'transaction_risk', 'cyber_network_risk']
const DIM_INDEX: Record<string, number> = Object.fromEntries(DIM_ORDER.map((d, i) => [d, i]))
import { tStatic } from '../../i18n/runtime'
const KIND_LABEL: Record<string, string> = {
  get assessment() { return tStatic('ASSESSMENT') }, get dimension() { return tStatic('RISK DIMENSION') }, get driver() { return tStatic('RISK DRIVER') },
  get event() { return tStatic('EVENT') }, get evidence() { return tStatic('EVIDENCE') }, get source() { return tStatic('ORIGINAL SOURCE') },
}

export const NODE_KIND_LABEL = KIND_LABEL

function sortKey(n: EvidenceGraphNode): string {
  const d = n.data ?? {}
  const dimIdx = String(DIM_INDEX[(n.kind === 'dimension' ? d.dimension_id : d.dimension_id ?? d.related_dimension ?? '') as string] ?? 99).padStart(2, '0')
  if (n.kind === 'dimension') return dimIdx
  if (n.kind === 'driver') return `${dimIdx}|${n.id}`
  if (n.kind === 'event') return `${dimIdx}|${d.event_time ?? ''}|${n.id}`
  if (n.kind === 'evidence') return `${dimIdx}|${d.event_id ?? ''}|${d.verification_status ?? 'zz'}|${n.id}`
  if (n.kind === 'source') return `${n.label}|${n.id}`
  return n.id
}

/**
 * Layered left-to-right layout: assessment → dimension → driver → event → evidence → source.
 * After the deterministic initial ordering, each later layer is ordered by the barycenter of its
 * already-positioned parents (a lightweight crossing-reduction pass). Evaluated @dagrejs/dagre (MIT)
 * for this: deferred — the graph is one assessment scope with at most a handful of nodes per layer,
 * where this ~30-line pass is sufficient and avoids an extra dependency.
 */
export function computeLayout(nodes: EvidenceGraphNode[], edges: EvidenceGraphEdge[] = []): Record<string, { x: number; y: number; w: number; h: number }> {
  const gapY = 94
  const order: Record<string, EvidenceGraphNode[]> = {}
  const yCenter: Record<string, number> = {}
  for (const kind of KIND_ORDER) {
    const layer = nodes.filter((n) => n.kind === kind).sort((a, b) => sortKey(a).localeCompare(sortKey(b)))
    order[kind] = layer
    const h = (NODE_SIZE[kind] ?? { w: 210, h: 64 }).h
    const offset = -((layer.length - 1) * gapY) / 2
    layer.forEach((n, i) => { yCenter[n.id] = offset + i * gapY + h / 2 })
  }
  const incoming = new Map<string, string[]>()
  for (const e of edges) incoming.set(e.target, [...(incoming.get(e.target) ?? []), e.source])
  for (const kind of ['driver', 'event', 'evidence', 'source'] as const) {
    const layer = order[kind]
    if (layer.length <= 1) continue
    const h = (NODE_SIZE[kind] ?? { w: 210, h: 64 }).h
    const bary = (n: EvidenceGraphNode): number => {
      const parents = (incoming.get(n.id) ?? []).map((id) => yCenter[id]).filter((v) => v !== undefined)
      return parents.length ? parents.reduce((a, b) => a + b, 0) / parents.length : yCenter[n.id]
    }
    const sorted = [...layer].sort((a, b) => (bary(a) - bary(b)) || sortKey(a).localeCompare(sortKey(b)))
    const offset = -((sorted.length - 1) * gapY) / 2
    sorted.forEach((n, i) => { yCenter[n.id] = offset + i * gapY + h / 2 })
    order[kind] = sorted
  }
  const out: Record<string, { x: number; y: number; w: number; h: number }> = {}
  for (const kind of KIND_ORDER) {
    const size = NODE_SIZE[kind] ?? { w: 210, h: 64 }
    for (const n of order[kind]) {
      out[n.id] = { x: LAYER_X[kind] ?? 0, y: yCenter[n.id] - size.h / 2, w: size.w, h: size.h }
    }
  }
  return out
}
