import type { EvidenceGraphEdge, EvidenceGraphNode } from '../../../../shared/types'
import { EVIDENCE_STATUS_META } from './shared'
import { tStatic as tt } from '../../i18n/runtime'

const KIND_STYLE: Record<string, { fill: string; stroke: string; text: string; muted: string }> = {
  assessment: { fill: '#f2b134', stroke: '#f2b134', text: '#14202f', muted: '#3a3218' },
  dimension: { fill: '#2b2412', stroke: '#c9962f', text: '#f6d58a', muted: '#b99e63' },
  driver: { fill: '#17263a', stroke: '#3a5374', text: '#dbe7f3', muted: '#9fb0c4' },
  event: { fill: '#0f3145', stroke: '#2f6a8c', text: '#d8eefb', muted: '#9cc3d8' },
  evidence: { fill: '#101b2b', stroke: '#26384f', text: '#e1eaf2', muted: '#9fb0c4' },
  source: { fill: '#1b2534', stroke: '#41546d', text: '#dbe4ed', muted: '#9fb0c4' },
}
const EDGE_COLORS: Record<string, string> = {
  ASSESSES_DIMENSION: '#a8822f', HAS_RISK_DRIVER: '#c9962f', ATTRIBUTED_EVENT: '#6f8398', SUPPORTED_BY: '#3fbf8f',
  CONTRADICTED_BY: '#e05656', PENDING_EVIDENCE: '#7b8ea8', EVIDENCE_STATUS_UNKNOWN: '#7b8ea8', FROM_SOURCE: '#5d738c',
}
const KIND_LABEL: Record<string, string> = {
  get assessment() { return tt('ASSESSMENT') }, get dimension() { return tt('RISK DIMENSION') }, get driver() { return tt('RISK DRIVER') },
  get event() { return tt('EVENT') }, get evidence() { return tt('EVIDENCE') }, get source() { return tt('ORIGINAL SOURCE') },
}

function esc(s: unknown): string {
  return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}
function trunc(s: unknown, n: number): string {
  const t = String(s ?? '')
  return t.length > n ? `${t.slice(0, n - 1)}…` : t
}
function edgeColor(e: EvidenceGraphEdge): string {
  if (e.relation === 'ASSESSES_DIMENSION' && e.data?.availability === 'unavailable') return '#34455a'
  return EDGE_COLORS[e.relation] ?? '#5d738c'
}
function nodeTitle(n: EvidenceGraphNode): string {
  const d = n.data ?? {}
  if (n.kind === 'assessment') return String(d.entity_label ?? n.label)
  if (n.kind === 'dimension') return n.label
  if (n.kind === 'driver') return tt('Driver · {name}', { name: n.label.replace(/^Driver · /, '') })
  if (n.kind === 'event') return String(d.event_type ?? n.label).replace(/_/g, ' ')
  if (n.kind === 'evidence') return String(d.evidence_id ?? n.label)
  return String(d.source_name ?? n.label)
}
function nodeSubtitle(n: EvidenceGraphNode): string {
  const d = n.data ?? {}
  if (n.kind === 'assessment') return d.risk_score !== null && d.risk_score !== undefined ? tt('score {score} · {context}', { score: d.risk_score, context: d.context_status === 'RECORDED_CONTEXT' ? tt('context recorded') : tt('legacy · no context') }) : String(d.context_status ?? '')
  if (n.kind === 'dimension') return d.availability === 'available' ? tt('score {score} · contribution {contribution}', { score: d.dimension_score, contribution: d.weighted_contribution }) : tt('no data (excluded, not zero)')
  if (n.kind === 'driver') return `${String(d.impact_direction ?? '').replace(/_/g, ' ')}${d.impact_value !== null && d.impact_value !== undefined ? ` ${d.impact_value}` : ''}`
  if (n.kind === 'event') return `${String(d.event_id ?? '')}${d.event_time ? ` · ${String(d.event_time).slice(0, 10)}` : ''}`
  if (n.kind === 'evidence') return `${d.source_name ?? tt('unknown source')} · ${d.verification_status ? (EVIDENCE_STATUS_META[d.verification_status as string] ?? EVIDENCE_STATUS_META.NOT_RECORDED).label : tt('not recorded')}`
  return String(d.source_type ?? '')
}
function nodeBadge(n: EvidenceGraphNode): { text: string; color: string } | null {
  const d = n.data ?? {}
  if (n.kind === 'evidence') {
    const m = EVIDENCE_STATUS_META[(d.verification_status as string) ?? 'NOT_RECORDED'] ?? EVIDENCE_STATUS_META.NOT_RECORDED
    return { text: m.label, color: m.color }
  }
  if (n.kind === 'event') return { text: String(d.event_status ?? '').replace(/_/g, ' ').toLowerCase(), color: '#9cc3d8' }
  if (n.kind === 'driver') return { text: tt('tier.OBSERVED'), color: '#3a5374' }
  if (n.kind === 'source') return { text: tt('source'), color: '#41546d' }
  if (n.kind === 'assessment') return { text: tt('assessment'), color: '#14202f' }
  return null
}

export type ExportNode = { node: EvidenceGraphNode; x: number; y: number; w: number; h: number }

/** Build a standalone SVG of the provenance graph from the laid-out nodes and edges. */
export function buildProvenanceSvg(items: ExportNode[], edges: EvidenceGraphEdge[], opts?: { title?: string }): string {
  const pad = 44
  const minX = Math.min(...items.map((i) => i.x)) - pad
  const minY = Math.min(...items.map((i) => i.y)) - pad - 22
  const maxX = Math.max(...items.map((i) => i.x + i.w)) + pad
  const maxY = Math.max(...items.map((i) => i.y + i.h)) + pad
  const width = Math.max(320, maxX - minX)
  const height = Math.max(200, maxY - minY)
  const pos = new Map(items.map((i) => [i.node.id, i]))
  const colors = new Set<string>()
  for (const e of edges) colors.add(edgeColor(e))

  const defs = [...colors].map((c) => `<marker id="arr-${c.slice(1)}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="${c}"/></marker>`).join('')

  const edgeParts: string[] = []
  for (const e of edges) {
    const s = pos.get(e.source)
    const t = pos.get(e.target)
    if (!s || !t) continue
    const x1 = s.x + s.w, y1 = s.y + s.h / 2
    const x2 = t.x, y2 = t.y + t.h / 2
    const c = edgeColor(e)
    const dash = e.data?.tier === 'INFERRED' ? ' stroke-dasharray="5 4"' : ''
    edgeParts.push(`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${c}" stroke-width="1.6" opacity="0.9"${dash} marker-end="url(#arr-${c.slice(1)})"/>`)
    if (e.label) {
      const mx = (x1 + x2) / 2
      const my = (y1 + y2) / 2 - 4
      edgeParts.push(`<text x="${mx}" y="${my}" fill="#c3cfdb" font-size="9" font-weight="600" text-anchor="middle" paint-order="stroke" stroke="#0b1420" stroke-width="3">${esc(e.label)}</text>`)
    }
  }

  const nodeParts: string[] = []
  for (const { node, x, y, w, h } of items) {
    const st = KIND_STYLE[node.kind] ?? KIND_STYLE.driver
    const statusColor = node.kind === 'evidence' ? (EVIDENCE_STATUS_META[(node.data?.verification_status as string) ?? 'NOT_RECORDED'] ?? EVIDENCE_STATUS_META.NOT_RECORDED).color : null
    nodeParts.push(`<g>
  <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8" fill="${st.fill}" stroke="${st.stroke}" stroke-width="1.2"/>
  ${statusColor ? `<rect x="${x}" y="${y}" width="4" height="${h}" rx="2" fill="${statusColor}"/>` : ''}
  <text x="${x + 10}" y="${y + 13}" fill="${st.muted}" font-size="7" font-weight="700" letter-spacing="0.7">${esc(KIND_LABEL[node.kind] ?? node.kind.toUpperCase())}</text>
  <text x="${x + 10}" y="${y + 28}" fill="${st.text}" font-size="11" font-weight="700">${esc(trunc(nodeTitle(node), 30))}</text>
  <text x="${x + 10}" y="${y + 41}" fill="${st.muted}" font-size="8.5">${esc(trunc(nodeSubtitle(node), 40))}</text>
  ${nodeBadge(node) ? `<text x="${x + w - 8}" y="${y + 13}" fill="${nodeBadge(node)!.color}" font-size="7.5" font-weight="800" text-anchor="end">${esc(nodeBadge(node)!.text)}</text>` : ''}
  <text x="${x + 10}" y="${y + h - 6}" fill="${st.muted}" font-size="7.5">${esc(trunc(node.data_id, 38))}</text>
</g>`)
  }

  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="${Math.ceil(width)}" height="${Math.ceil(height)}" viewBox="${minX} ${minY} ${Math.ceil(width)} ${Math.ceil(height)}" font-family="Segoe UI, Arial, sans-serif">
<defs>${defs}</defs>
<rect x="${minX}" y="${minY}" width="${Math.ceil(width)}" height="${Math.ceil(height)}" fill="#0a111b"/>
<text x="${minX + pad}" y="${minY + 26}" fill="#eef3f9" font-size="14" font-weight="700" font-family="Manrope, Segoe UI, Arial, sans-serif">${esc(opts?.title ?? tt('Evidence Provenance Graph'))}</text>
${edgeParts.join('\n')}
${nodeParts.join('\n')}
</svg>`
}

export async function svgToPngBlob(svg: string, scale = 2): Promise<Blob> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    const url = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg)
    img.onload = () => {
      const canvas = document.createElement('canvas')
      const w = (img as HTMLImageElement).naturalWidth || 1200
      const h = (img as HTMLImageElement).naturalHeight || 800
      canvas.width = w * scale
      canvas.height = h * scale
      const ctx = canvas.getContext('2d')
      if (!ctx) { reject(new Error(tt('canvas unavailable'))); return }
      ctx.fillStyle = '#0a111b'
      ctx.fillRect(0, 0, canvas.width, canvas.height)
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error(tt('PNG export failed')))), 'image/png')
    }
    img.onerror = () => reject(new Error(tt('SVG rasterisation failed')))
    img.src = url
  })
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}
