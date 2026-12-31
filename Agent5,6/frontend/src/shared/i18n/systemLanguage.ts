import { useCallback, useSyncExternalStore } from 'react'
import { isLanguage, translate, type Language, type TranslationVars } from '../../agents/agent5/i18n'
import { systemMessages } from './systemMessages'
import { overviewMessages } from './overviewMessages'
import { memberAMessages } from '../../agent-modules/member-a/messages'

export type SystemLanguage = Language

export const SYSTEM_LANGUAGE_STORAGE_KEY = 'curisk.system.language'
const LEGACY_LANGUAGE_KEYS = ['curisk.agent5.language', 'curisk_agent6_language']
const listeners = new Set<() => void>()

function readLanguage(): SystemLanguage {
  try {
    const saved = window.localStorage.getItem(SYSTEM_LANGUAGE_STORAGE_KEY)
      ?? LEGACY_LANGUAGE_KEYS.map((key) => window.localStorage.getItem(key)).find(Boolean)
    return isLanguage(saved) ? saved : 'en'
  } catch {
    return 'en'
  }
}

let currentLanguage = readLanguage()

function notify() {
  listeners.forEach((listener) => listener())
}

if (typeof window !== 'undefined') {
  document.documentElement.lang = currentLanguage
  window.addEventListener('storage', (event) => {
    if (event.key !== SYSTEM_LANGUAGE_STORAGE_KEY && !LEGACY_LANGUAGE_KEYS.includes(event.key ?? '')) return
    currentLanguage = readLanguage()
    document.documentElement.lang = currentLanguage
    notify()
  })
}

export function getSystemLanguage(): SystemLanguage {
  return currentLanguage
}

export function setSystemLanguage(language: SystemLanguage) {
  currentLanguage = language
  try {
    window.localStorage.setItem(SYSTEM_LANGUAGE_STORAGE_KEY, language)
    for (const key of LEGACY_LANGUAGE_KEYS) window.localStorage.setItem(key, language)
  } catch {
    // Keep the current session usable when browser storage is unavailable.
  }
  document.documentElement.lang = language
  notify()
}

export function useSystemLanguage(): SystemLanguage {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    getSystemLanguage,
    () => 'en',
  )
}

function interpolate(template: string, vars?: TranslationVars): string {
  if (!vars) return template
  let out = template
  for (const [name, value] of Object.entries(vars)) {
    out = out.split(`{${name}}`).join(String(value))
  }
  return out
}

export function systemTranslate(
  language: SystemLanguage,
  key: string,
  vars?: TranslationVars,
): string {
  if (language !== 'en') {
    const own = systemMessages[language][key]
    if (own !== undefined) return interpolate(own, vars)
    const overview = overviewMessages[language][key]
    if (overview !== undefined) return interpolate(overview, vars)
    const memberA = memberAMessages[language][key]
    if (memberA !== undefined) return interpolate(memberA, vars)
  }
  return translate(language, key, vars)
}

export function useSystemTranslate() {
  const language = useSystemLanguage()
  return useCallback(
    (key: string, vars?: TranslationVars) => systemTranslate(language, key, vars),
    [language],
  )
}

/** Locale used for dates, numbers and other Intl formatting. */
export function systemLocale(language: SystemLanguage = getSystemLanguage()): string {
  if (language === 'zh-CN') return 'zh-CN'
  if (language === 'zh-TW') return 'zh-TW'
  return 'en-US'
}

export function formatSystemDateTime(
  language: SystemLanguage,
  value: string | number | Date | null | undefined,
): string {
  const date = value === null || value === undefined || value === '' ? null : new Date(value)
  if (!date || Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat(systemLocale(language), {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

export function formatSystemDate(
  language: SystemLanguage,
  value: string | number | Date | null | undefined,
): string {
  const date = value === null || value === undefined || value === '' ? null : new Date(value)
  if (!date || Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat(systemLocale(language), {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(date)
}

export function formatSystemTime(
  language: SystemLanguage,
  value: string | number | Date | null | undefined,
): string {
  const date = value === null || value === undefined || value === '' ? null : new Date(value)
  if (!date || Number.isNaN(date.getTime())) return '—'
  return new Intl.DateTimeFormat(systemLocale(language), {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

const STATUS_KEYS: Record<string, string> = {
  pending: 'Pending',
  running: 'Running',
  success: 'Succeeded',
  failed: 'Failed',
  skipped: 'Skipped',
  waiting_review: 'Waiting for human review',
  completed: 'Completed',
  in_progress: 'In progress',
  open: 'Open',
  resolved: 'Resolved',
  closed: 'Closed',
  pending_review: 'Pending review',
  queued: 'Queued',
  planned: 'Planned',
  partial: 'Partially succeeded',
  unread: 'Unread',
  read: 'Read',
  cancelled: 'Cancelled',
  ok: 'Ok',
  err: 'Failed',
  healthy: 'Healthy',
  never: 'Never collected',
  matched: 'Matched',
  unmatched: 'Unmatched',
  needs_review: 'Needs review',
  assessed: 'Assessed',
  new: 'New',
}

export function systemStatusLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = STATUS_KEYS[raw.toLowerCase()]
  return key ? systemTranslate(language, key) : systemTranslate(language, raw)
}

const PRIORITY_KEYS: Record<string, string> = {
  high: 'High',
  medium: 'Medium',
  low: 'Low',
  critical: 'Critical',
}

export function systemPriorityLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = PRIORITY_KEYS[raw.toLowerCase()]
  return key ? systemTranslate(language, key) : raw
}

const REVIEW_TYPE_KEYS: Record<string, string> = {
  entity_match: 'Entity Match Review',
  evidence_conflict: 'Evidence Conflict Review',
  important_event: 'Important Event Review',
  high_risk_alert: 'High-Risk Alert Review',
}

export function systemReviewTypeLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = REVIEW_TYPE_KEYS[raw]
  return key ? systemTranslate(language, key) : systemTranslate(language, raw)
}

const AGENT_KEYS: Record<string, string> = {
  'Agent 1 · Information Monitoring': 'Agent 1 · Information Monitoring',
  'Agent 2 · Entity Intelligence': 'Agent 2 · Entity Intelligence',
  'Agent 3 · Event Detection': 'Agent 3 · Event Detection',
  'Agent 4 · Evidence Verification': 'Agent 4 · Evidence Verification',
  'Agent 5 · Corporate Risk Assessment': 'Agent 5 · Corporate Risk Assessment',
  'Agent 6 · Impact & Alert': 'Agent 6 · Impact & Alert',
  'Orchestrator · Autonomous Investigation': 'Orchestrator · Autonomous Investigation',
  Orchestrator: 'Orchestrator',
}

export function systemAgentLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = AGENT_KEYS[raw]
  return key ? systemTranslate(language, key) : raw
}

const ACTION_KEYS: Record<string, string> = {
  collect: 'Collect',
  match: 'Match',
  detect: 'Detect',
  verify: 'Verify',
  verify_existing: 'Verify existing evidence',
  assess: 'Assess',
  alert: 'Alert',
  remediate: 'Remediate',
}

export function systemActionLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = ACTION_KEYS[raw]
  return key ? systemTranslate(language, key) : raw
}

const TASK_TYPE_KEYS: Record<string, string> = {
  company_monitoring: 'Company Monitoring',
  corporate_risk_investigation: 'Corporate Risk Investigation',
  regulatory_legal_investigation: 'Regulatory & Legal Investigation',
  recent_risk_changes: 'Recent Risk Changes',
  evidence_verification: 'Evidence Verification Task',
  full_corporate_intelligence_report: 'Full Corporate Intelligence Report',
  'Company Monitoring': 'Company Monitoring',
  'Corporate Risk Investigation': 'Corporate Risk Investigation',
  'Regulatory & Legal Investigation': 'Regulatory & Legal Investigation',
  'Recent Risk Changes': 'Recent Risk Changes',
  'Evidence Verification': 'Evidence Verification Task',
  'Full Corporate Intelligence Report': 'Full Corporate Intelligence Report',
  'Evidence Verification Task': 'Evidence Verification Task',
}

export function systemTaskTypeLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = TASK_TYPE_KEYS[raw]
  return key ? systemTranslate(language, key) : systemTranslate(language, raw)
}

const EVENT_TYPE_KEYS: Record<string, string> = {
  financial: 'Financial',
  legal_regulatory: 'Legal & Regulatory',
  reputational: 'Reputation',
  operational: 'Operational',
  transaction: 'Transaction',
  cyber: 'Cyber & Network',
  financial_distress: 'Financial Distress',
  default_notice: 'Default Notice',
  credit_downgrade: 'Credit Downgrade',
  liquidity_crisis: 'Liquidity Crisis',
  lawsuit: 'Lawsuit',
  regulatory_fine: 'Regulatory Fine',
  regulatory_investigation: 'Regulatory Investigation',
  sanctions_listing: 'Sanctions Listing',
  negative_media: 'Negative Media',
  executive_misconduct: 'Executive Misconduct',
  product_recall: 'Product Recall',
  operational_disruption: 'Operational Disruption',
  supply_chain_failure: 'Supply Chain Failure',
  key_person_departure: 'Key Person Departure',
  fraudulent_transaction: 'Fraudulent Transaction',
  money_laundering_flag: 'Money Laundering Flag',
  counterparty_default: 'Counterparty Default',
  data_breach: 'Data Breach',
  ransomware_attack: 'Ransomware Attack',
  network_intrusion: 'Network Intrusion',
}

export function systemEventTypeLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = EVENT_TYPE_KEYS[raw]
  return key ? systemTranslate(language, key) : raw.replace(/_/g, ' ')
}

const DIMENSION_KEYS: Record<string, string> = {
  financial_risk: 'Financial Risk',
  legal_regulatory_risk: 'Legal & Regulatory Risk',
  reputation_risk: 'Reputation Risk',
  operational_risk: 'Operational Risk',
  transaction_risk: 'Transaction Risk',
  cyber_network_risk: 'Cyber & Network Risk',
}

export function systemDimensionLabel(language: SystemLanguage, raw: string | null | undefined): string {
  if (!raw) return '—'
  const key = DIMENSION_KEYS[raw]
  return key ? systemTranslate(language, key) : systemTranslate(language, raw)
}
