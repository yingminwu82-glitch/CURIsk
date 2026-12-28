/** Shared Agent 6 visualization palette and semantic encodings (Modules 01–03 UI upgrade). */

export const CHART_PALETTE = ['#5487c7', '#299d72', '#d98b2b', '#8a77b8', '#dc5a45', '#6ba9c9', '#b18b45', '#4e9c91']

/** Risk-level semantic colours: Critical/High red, Medium amber, Low/Normal green, unknown muted. */
export const RISK_LEVEL_COLORS: Record<string, string> = {
  CRITICAL: '#b42318',
  HIGH: '#dc5a45',
  MEDIUM: '#d98b2b',
  LOW: '#299d72',
  UNKNOWN: '#64748b',
}

/** Stable relationship-type colours (same encoding in Cytoscape graph and ECharts). */
export const REL_TYPE_COLORS: Record<string, string> = {
  PARENT_SUBSIDIARY: '#5487c7',
  SHAREHOLDER_INVESTEE: '#7294c2',
  DIRECTOR_COMPANY: '#8a77b8',
  SUPPLIER_BUYER: '#dc5a45',
  CUSTOMER_COMPANY: '#d98b2b',
  GUARANTOR_BORROWER: '#b42318',
  RELATED_PARTY: '#299d72',
  BUSINESS_PARTNER: '#4e9c91',
  CUSTOM: '#64748b',
}

/** Confirmed / Inferred stable encoding across charts and panels. */
export const BASIS_COLORS: Record<string, string> = {
  CONFIRMED: '#299d72',
  INFERRED: '#d98b2b',
}

export const LAYER_COLORS = {
  direct: '#5487c7',
  indirect: '#8a77b8',
  origin: '#299d72',
}

export const TEXT_COLORS = {
  primary: '#172b45',
  secondary: '#42546b',
  muted: '#64748b',
  grid: '#e2e8f0',
  axis: '#cbd5e1',
  surface: '#ffffff',
  border: '#e2e8f0',
}

export const tooltipStyle = {
  backgroundColor: '#ffffff',
  borderColor: TEXT_COLORS.border,
  borderWidth: 1,
  textStyle: { color: TEXT_COLORS.primary, fontSize: 11 },
  confine: true,
}

export function riskLevelColor(level: string | null | undefined): string {
  return RISK_LEVEL_COLORS[(level || 'UNKNOWN').toUpperCase()] ?? RISK_LEVEL_COLORS.UNKNOWN
}

export function relTypeColor(type: string | null | undefined): string {
  return REL_TYPE_COLORS[(type || 'CUSTOM').toUpperCase()] ?? REL_TYPE_COLORS.CUSTOM
}

export function compactNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toLocaleString('en-US', { maximumFractionDigits: digits })
}
