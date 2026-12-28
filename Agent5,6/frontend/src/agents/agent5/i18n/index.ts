/**
 * Agent 5 global i18n core.
 *
 * English is the source language: every message key IS the English display string, so `t('Overview')`
 * returns 'Overview' in English and the translated text from the locale dictionary for zh-CN / zh-TW.
 * Missing keys fall back to the English source text (never to a raw key token).
 *
 * The language state is global (LanguageProvider) — no page keeps its own language state.
 */
import { en } from './locales/en'
import { zhCN } from './locales/zh-CN'
import { zhTW } from './locales/zh-TW'

export type Language = 'en' | 'zh-CN' | 'zh-TW'

export const LANGUAGES: { id: Language; label: string }[] = [
  { id: 'en', label: 'English' },
  { id: 'zh-CN', label: '简体中文' },
  { id: 'zh-TW', label: '繁體中文' },
]

export const DEFAULT_LANGUAGE: Language = 'en'
export const LANGUAGE_STORAGE_KEY = 'curisk.agent5.language'

export type TranslationVars = Record<string, string | number>
export type Translate = (key: string, vars?: TranslationVars) => string

const DICTIONARIES: Record<Language, Record<string, string>> = {
  en,
  'zh-CN': zhCN,
  'zh-TW': zhTW,
}

export function isLanguage(value: unknown): value is Language {
  return value === 'en' || value === 'zh-CN' || value === 'zh-TW'
}

export function translate(language: Language, key: string, vars?: TranslationVars): string {
  const dict = DICTIONARIES[language] ?? DICTIONARIES.en
  // English: explicit English overrides (semantic status keys) first, then the key itself.
  // Other locales: locale dictionary → English dictionary → English source text (key).
  let out = language === 'en' ? (en[key] ?? key) : (dict[key] ?? en[key] ?? key)
  if (vars) {
    for (const [name, value] of Object.entries(vars)) out = out.split(`{${name}}`).join(String(value))
  }
  return out
}

export { en, zhCN, zhTW }
export { LANGUAGES as SUPPORTED_LANGUAGES }
