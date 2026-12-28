import type { A6Language, A6Vars } from './types'
import { zhTW } from './zh-TW'
import { zhCN } from './zh-CN'
import { applyDynamicServerPatterns } from './serverPatterns'

export type A6Dictionary = Record<string, string>

export const a6Dictionaries: Record<Exclude<A6Language, 'en'>, A6Dictionary> = {
  'zh-TW': zhTW,
  'zh-CN': zhCN,
}

/** Replace {name} placeholders in a template with values from vars. Unknown placeholders are left untouched. */
export function interpolate(template: string, vars?: A6Vars): string {
  if (!vars) return template
  return template.replace(/\{(\w+)\}/g, (match, name: string) => (name in vars ? String(vars[name]) : match))
}

function applyServerPatterns(language: Exclude<A6Language, 'en'>, text: string): string | null {
  const fill = (template: string, groups: string[]) => template.replace(/\$(\d)/g, (m, i: string) => groups[Number(i) - 1] ?? m)
  const simple: { re: RegExp; cn: string; tw: string }[] = [
    { re: /^Recorded for all (\d+) active facility\(ies\)\.$/, cn: '全部 $1 笔有效额度均已记录。', tw: '全部 $1 筆有效額度均已記錄。' },
    { re: /^Missing for (\d+) of (\d+) active facility\(ies\): (.+)\.$/, cn: '有效额度中有 $1/$2 笔缺失：$3。', tw: '有效額度中有 $1/$2 筆缺失：$3。' },
    { re: /^(\d+) active credit facility\(ies\) recorded\.$/, cn: '已记录 $1 笔有效信贷额度。', tw: '已記錄 $1 筆有效信貸額度。' },
    { re: /^(\d+) transaction \/ settlement relationship\(s\) recorded\.$/, cn: '已记录 $1 个交易／结算关系。', tw: '已記錄 $1 個交易／結算關係。' },
    { re: /^Facilities are recorded in multiple currencies \(([^)]+)\); amounts are reported per currency and not summed \(no FX rates are recorded\)\.$/, cn: '额度以多种币种记录（$1）；金额按币种分别列示且不进行合计（未记录汇率）。', tw: '額度以多種幣別記錄（$1）；金額按幣別分別列示且不進行合計（未記錄匯率）。' },
  ]
  for (const p of simple) {
    const m = text.match(p.re)
    if (m) return fill(language === 'zh-CN' ? p.cn : p.tw, m.slice(1))
  }
  const missingRe = /^No active credit facilities recorded — (outstanding exposure is|credit limits are|maturity dates are|repayment schedules are) unavailable\.$/
  const mm = text.match(missingRe)
  if (mm) {
    const cnMap: Record<string, string> = { 'outstanding exposure is': '未偿敞口', 'credit limits are': '信贷限额', 'maturity dates are': '到期日', 'repayment schedules are': '还款安排' }
    const twMap: Record<string, string> = { 'outstanding exposure is': '未償敞口', 'credit limits are': '信貸限額', 'maturity dates are': '到期日', 'repayment schedules are': '還款安排' }
    return language === 'zh-CN' ? `未记录有效信贷额度 — ${cnMap[mm[1]]}不可用。` : `未記錄有效信貸額度 — ${twMap[mm[1]]}不可用。`
  }
  return null
}

/**
 * Translate a UI key. English source strings are the keys; zh-TW / zh-CN dictionaries map them.
 * Unknown keys fall back to backend dynamic-text patterns, then to the key itself (English),
 * so nothing renders as an empty string.
 */
export function translateKey(language: A6Language, key: string, vars?: A6Vars): string {
  if (key === null || key === undefined) return ''
  const k = typeof key === 'string' ? key : String(key)
  if (language === 'en') return interpolate(k, vars)
  const dict = a6Dictionaries[language] ?? zhCN
  const found = dict[k]
  if (found !== undefined) return interpolate(found, vars)
  if (!vars) {
    const dynamic = applyDynamicServerPatterns(language, k)
    if (dynamic !== null) return dynamic
    const pattern = applyServerPatterns(language, k)
    if (pattern !== null) return pattern
  }
  return interpolate(k, vars)
}

export function hasTranslation(language: A6Language, key: string): boolean {
  if (language === 'en') return true
  return Object.prototype.hasOwnProperty.call(a6Dictionaries[language], key)
}

function humanizeCode(raw: string): string {
  return raw.replace(/_/g, ' ')
}

/**
 * Display label for a backend enum / code value (status, severity, priority label, urgency, horizon, tier, rule type,
 * facility type, ...). API values themselves are never changed — only the displayed text is mapped.
 * English returns the readable upper-case code text (as before i18n); Chinese uses the `enum.<CODE>` dictionary entry.
 */
export function translateEnum(language: A6Language, raw: string | null | undefined): string {
  if (raw === null || raw === undefined || raw === '') return '—'
  const code = String(raw)
  // English keeps the original API code text exactly as before i18n; Chinese maps the code to a display label.
  if (language === 'en') return code
  const dict = a6Dictionaries[language]
  const found = dict[`enum.${code}`]
  return found ?? humanizeCode(code)
}

/**
 * Translate backend-generated static text (rule names / descriptions, standard notes, checklists, basis texts...).
 * Keys are stored as `srv:<original text>`. Free-text analytical sentences generated dynamically by the backend
 * (with embedded ids/scores) have no entry and are returned unchanged as source data.
 */
export function translateServerText(language: A6Language, text: string | null | undefined): string {
  if (text === null || text === undefined || text === '') return ''
  const s = String(text)
  if (language === 'en') return s
  const dict = a6Dictionaries[language]
  const found = dict[`srv:${s}`]
  return found ?? s
}

/** Format a code-like basis string such as SCENARIO:<id>:potentially_affected_exposure for display. */
export function formatBasisCode(language: A6Language, basis: string | null | undefined): string {
  if (!basis) return '—'
  const b = String(basis)
  if (language === 'en') return b
  if (b.startsWith('SCENARIO:')) {
    const parts = b.split(':')
    const id = parts[1] ?? ''
    const rest = parts.slice(2).join(':')
    const tail = translateEnum(language, rest)
    return `${translateEnum(language, 'SCENARIO')}: ${id} · ${tail}`
  }
  return translateEnum(language, b)
}
