// Structural event-type → risk-dimension taxonomy (mirrors backend severity.EVENT_DIMENSION_CLASSIFICATION).
// This is a taxonomy only; event SEVERITY is PENDING_APPROVAL and is not defined here.
export const EVENT_DIMENSION_CLASSIFICATION: Record<string, string> = {
  financial_distress: 'financial_risk',
  default_notice: 'financial_risk',
  credit_downgrade: 'financial_risk',
  liquidity_crisis: 'financial_risk',
  lawsuit: 'legal_regulatory_risk',
  regulatory_fine: 'legal_regulatory_risk',
  regulatory_investigation: 'legal_regulatory_risk',
  sanctions_listing: 'legal_regulatory_risk',
  negative_media: 'reputation_risk',
  executive_misconduct: 'reputation_risk',
  product_recall: 'reputation_risk',
  operational_disruption: 'operational_risk',
  supply_chain_failure: 'operational_risk',
  key_person_departure: 'operational_risk',
  fraudulent_transaction: 'transaction_risk',
  money_laundering_flag: 'transaction_risk',
  counterparty_default: 'transaction_risk',
  data_breach: 'cyber_network_risk',
  ransomware_attack: 'cyber_network_risk',
  network_intrusion: 'cyber_network_risk',
}

export const HYPOTHETICAL_EVENT_TYPES: string[] = Object.keys(EVENT_DIMENSION_CLASSIFICATION)
