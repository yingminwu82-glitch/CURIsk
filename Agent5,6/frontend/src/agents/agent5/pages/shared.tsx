// Shared constants for the Agent 5 Corporate Risk standalone workspace.
export const DIMENSIONS: { id: string; label: string; full: string }[] = [
  { id: 'financial_risk', label: 'Financial', full: 'Financial Risk' },
  { id: 'legal_regulatory_risk', label: 'Legal', full: 'Legal & Regulatory Risk' },
  { id: 'reputation_risk', label: 'Reputation', full: 'Reputation Risk' },
  { id: 'operational_risk', label: 'Operational', full: 'Operational Risk' },
  { id: 'transaction_risk', label: 'Transaction', full: 'Transaction Risk' },
  { id: 'cyber_network_risk', label: 'Cyber', full: 'Cyber & Network Risk' },
]

export const DIMENSION_KEYS = DIMENSIONS.map((d) => d.id)

export const DIMENSION_COLORS: Record<string, string> = {
  financial_risk: '#6e96ff',
  legal_regulatory_risk: '#9b7bff',
  reputation_risk: '#f5a524',
  operational_risk: '#52d6b8',
  transaction_risk: '#4fc3f7',
  cyber_network_risk: '#e56a6a',
}

export const CONF_COLORS = {
  verified: '#52d6b8',
  unverified: '#f5a524',
  contradictory: '#e56a6a',
  missing: '#3a4c60',
}
