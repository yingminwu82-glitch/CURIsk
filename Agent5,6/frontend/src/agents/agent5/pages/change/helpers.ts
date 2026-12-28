import type { ChangeDimension, RiskChangeComparison } from '../../../../shared/types'
import { tStatic } from '../../i18n/runtime'

export const RISK_UP = '#e56a6a'
export const RISK_DOWN = '#52d6b8'
export const RISK_NEUTRAL = '#8fa2b3'

export const DIM_SHORT: Record<string, string> = {
  financial_risk: 'Financial',
  legal_regulatory_risk: 'Legal & Regulatory',
  reputation_risk: 'Reputation',
  operational_risk: 'Operational',
  transaction_risk: 'Transaction',
  cyber_network_risk: 'Cyber & Network',
}

export const DIM_FULL: Record<string, string> = {
  financial_risk: 'Financial Risk',
  legal_regulatory_risk: 'Legal & Regulatory Risk',
  reputation_risk: 'Reputation Risk',
  operational_risk: 'Operational Risk',
  transaction_risk: 'Transaction Risk',
  cyber_network_risk: 'Cyber & Network Risk',
}

export function dimName(id: string | null | undefined, short = false): string {
  if (!id) return '—'
  const known = short ? DIM_SHORT[id] : DIM_FULL[id]
  if (!known) return id
  return tStatic(`${short ? 'dimShort' : 'dim'}.${id}`)
}

export function fmt(v: number | null | undefined, digits = 2): string {
  return v === null || v === undefined || Number.isNaN(Number(v)) ? 'N/A' : Number(v).toFixed(digits)
}

export function fmtSigned(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return 'N/A'
  const n = Number(v)
  return `${n > 0 ? '+' : ''}${n.toFixed(digits)}`
}

export function fmtPct(v: number | null | undefined, digits = 1): string {
  return v === null || v === undefined ? 'N/A' : `${(Number(v) * 100).toFixed(digits)}%`
}

export function dirLabel(d: string | null | undefined): string {
  const known = ['INCREASED', 'DECREASED', 'UNCHANGED', 'NOT_COMPARABLE', 'increase', 'decrease', 'unchanged', 'unavailable']
  return known.includes(d ?? '') ? tStatic(`dir.${d}`) : (d ?? '—')
}

export function dirClass(d: string | null | undefined): string {
  const v = (d ?? '').toLowerCase()
  if (v === 'increased' || v === 'increase') return 'up'
  if (v === 'decreased' || v === 'decrease') return 'down'
  return 'flat'
}

export function barColor(direction: string | null | undefined): string {
  const v = (direction ?? '').toLowerCase()
  if (v === 'increased' || v === 'increase') return RISK_UP
  if (v === 'decreased' || v === 'decrease') return RISK_DOWN
  return RISK_NEUTRAL
}

export function tierClass(tier: string): string {
  return String(tier || '').toLowerCase()
}

export function natureLabel(n: string): string {
  if (n === 'HYPOTHETICAL') return tStatic('nature.HYPOTHETICAL')
  if (n === 'MOCK') return tStatic('nature.MOCK')
  return tStatic('nature.REAL')
}

export function natureClass(n: string): string {
  if (n === 'HYPOTHETICAL') return 'hypothetical'
  if (n === 'MOCK') return 'mock'
  return 'real'
}

export function ts(v: string | null | undefined): string {
  if (!v) return '—'
  const d = new Date(v)
  return Number.isNaN(d.getTime()) ? v : d.toLocaleString()
}

export function availableDims(cmp: RiskChangeComparison): ChangeDimension[] {
  return cmp.dimensions ?? []
}
