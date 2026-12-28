import type { A6Language } from './i18n'

export const REL_TYPE_LABELS_EN: Record<string, string> = {
  PARENT_SUBSIDIARY: 'Parent / Subsidiary',
  SHAREHOLDER_INVESTEE: 'Shareholder / Investee',
  DIRECTOR_COMPANY: 'Director / Company',
  SUPPLIER_BUYER: 'Supplier / Buyer',
  CUSTOMER_COMPANY: 'Customer / Company',
  GUARANTOR_BORROWER: 'Guarantor / Borrower',
  RELATED_PARTY: 'Related Party',
  BUSINESS_PARTNER: 'Business Partner',
  CUSTOM: 'Custom relationship',
  UNKNOWN: 'Unknown relationship',
}

export const REL_TYPE_SHORT_EN: Record<string, string> = {
  PARENT_SUBSIDIARY: 'Parent/Subs',
  SHAREHOLDER_INVESTEE: 'Shareholder',
  DIRECTOR_COMPANY: 'Director',
  SUPPLIER_BUYER: 'Supplier/Buyer',
  CUSTOMER_COMPANY: 'Customer',
  GUARANTOR_BORROWER: 'Guarantor',
  RELATED_PARTY: 'Related Party',
  BUSINESS_PARTNER: 'Partner',
  CUSTOM: 'Custom',
  UNKNOWN: 'Unknown',
}

export function relationshipTypeLabel(
  t: (key: string, vars?: Record<string, string | number>) => string,
  language: A6Language,
  value: string,
): string {
  if (language === 'en') return REL_TYPE_LABELS_EN[value] ?? value
  return t(`reltype.${value}`)
}

export function relationshipShortLabel(
  t: (key: string, vars?: Record<string, string | number>) => string,
  language: A6Language,
  value: string,
): string {
  if (language === 'en') return REL_TYPE_SHORT_EN[value] ?? value
  return t(`relshort.${value}`)
}
