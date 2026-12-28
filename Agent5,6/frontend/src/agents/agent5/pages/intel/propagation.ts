// Risk propagation model (INFERRED) — a heuristic cross-dimension transmission model.
// It is NOT derived from the company's data and is never presented as evidence or as Evidence Confidence.
import { DIMENSIONS } from '../shared'
import { tStatic } from '../../i18n/runtime'

export interface PropagationEdge {
  from: string
  to: string
  strength: number
  rationale: string
}

export const PROPAGATION_MODEL: PropagationEdge[] = [
  { from: 'cyber_network_risk', to: 'reputation_risk', strength: 0.8, rationale: 'A cyber/network incident can damage reputation.' },
  { from: 'cyber_network_risk', to: 'operational_risk', strength: 0.7, rationale: 'A network incident can disrupt operations.' },
  { from: 'cyber_network_risk', to: 'legal_regulatory_risk', strength: 0.6, rationale: 'A data breach can trigger regulatory action.' },
  { from: 'legal_regulatory_risk', to: 'financial_risk', strength: 0.75, rationale: 'Fines and litigation increase financial burden.' },
  { from: 'legal_regulatory_risk', to: 'reputation_risk', strength: 0.65, rationale: 'Regulatory action can harm reputation.' },
  { from: 'legal_regulatory_risk', to: 'operational_risk', strength: 0.4, rationale: 'Regulatory restrictions can constrain operations.' },
  { from: 'financial_risk', to: 'operational_risk', strength: 0.6, rationale: 'Funding constraints can impair operations.' },
  { from: 'financial_risk', to: 'transaction_risk', strength: 0.7, rationale: 'Financial distress weakens counterparty confidence.' },
  { from: 'reputation_risk', to: 'transaction_risk', strength: 0.55, rationale: 'Reputational damage can reduce transaction volume.' },
  { from: 'reputation_risk', to: 'financial_risk', strength: 0.5, rationale: 'Reputational damage can hurt revenue and financing.' },
  { from: 'operational_risk', to: 'reputation_risk', strength: 0.6, rationale: 'Operational failures can damage reputation.' },
  { from: 'operational_risk', to: 'financial_risk', strength: 0.55, rationale: 'Operational disruption causes financial loss.' },
  { from: 'transaction_risk', to: 'financial_risk', strength: 0.7, rationale: 'Transaction losses hit financial results.' },
  { from: 'transaction_risk', to: 'legal_regulatory_risk', strength: 0.45, rationale: 'Suspicious transactions can trigger compliance review.' },
]

export interface PropagationPath {
  nodes: string[]
  edges: PropagationEdge[]
  startScore: number
  strength: number
  status: 'INFERRED'
}

const NAME: Record<string, string> = Object.fromEntries(DIMENSIONS.map((d) => [d.id, d.full]))

export function dimName(id: string): string {
  return NAME[id] ? tStatic(`dim.${id}`) : id
}

/**
 * Modeled propagation paths starting from any dimension with a score > 0.
 * strength = (startScore / 100) × Π(edge.strength), clamped to [0, 1].
 * This is a modeled estimate (INFERRED), NOT Evidence Confidence.
 */
export function computePropagation(scores: Record<string, number | null>, maxDepth = 2): PropagationPath[] {
  const starts = Object.keys(scores).filter((k) => scores[k] != null && (scores[k] as number) > 0)
  if (starts.length === 0) return []

  const adjacency: Record<string, PropagationEdge[]> = {}
  for (const e of PROPAGATION_MODEL) {
    if (!adjacency[e.from]) adjacency[e.from] = []
    adjacency[e.from].push(e)
  }

  const paths: PropagationPath[] = []
  const walk = (start: string, current: string, visited: string[], edges: PropagationEdge[]) => {
    for (const e of adjacency[current] ?? []) {
      if (visited.includes(e.to)) continue
      const nextEdges = [...edges, e]
      const nextVisited = [...visited, e.to]
      const product = nextEdges.reduce((p, x) => p * x.strength, 1)
      const strength = Math.min(1, ((scores[start] as number) / 100) * product)
      paths.push({ nodes: nextVisited, edges: nextEdges, startScore: scores[start] as number, strength: Math.round(strength * 1000) / 1000, status: 'INFERRED' })
      if (nextEdges.length < maxDepth) walk(start, e.to, nextVisited, nextEdges)
    }
  }
  for (const s of starts) walk(s, s, [s], [])
  return paths.sort((a, b) => b.strength - a.strength)
}
