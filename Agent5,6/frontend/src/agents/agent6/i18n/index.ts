import { createContext, createElement, useCallback, useContext, useMemo, type ReactNode } from 'react'
import type { A6Language, A6Translate, A6Vars } from './types'
import { A6_LANGUAGES } from './types'
import { formatBasisCode, translateEnum, translateKey, translateServerText } from './translations'
import { setSystemLanguage, useSystemLanguage } from '../../../shared/i18n/systemLanguage'

export type { A6Language, A6LanguageOption, A6Translate, A6Vars } from './types'
export { A6_LANGUAGES } from './types'
export { formatBasisCode, hasTranslation, interpolate, translateEnum, translateKey, translateServerText } from './translations'

/** Legacy key is kept synchronized for older workspaces and bookmarks. */
export const A6_LANGUAGE_STORAGE_KEY = 'curisk_agent6_language'

export function normalizeA6Language(value: unknown): A6Language {
  return value === 'zh-CN' || value === 'zh-TW' || value === 'en' ? value : 'en'
}

export interface A6I18nValue {
  language: A6Language
  setLanguage: (language: A6Language) => void
  t: A6Translate
}

const fallbackT: A6Translate = (key, vars) => translateKey('en', key, vars)

const A6I18nContext = createContext<A6I18nValue>({ language: 'en', setLanguage: () => undefined, t: fallbackT })

export function A6LanguageProvider({ children }: { children: ReactNode }) {
  const language = useSystemLanguage() as A6Language

  const setLanguage = useCallback((next: A6Language) => {
    const normalized = normalizeA6Language(next)
    setSystemLanguage(normalized)
  }, [])

  const t = useCallback<A6Translate>((key: string, vars?: A6Vars) => translateKey(language, key, vars), [language])

  const value = useMemo<A6I18nValue>(() => ({ language, setLanguage, t }), [language, setLanguage, t])
  return createElement(A6I18nContext.Provider, { value }, children)
}

export function useA6Translation(): A6I18nValue {
  return useContext(A6I18nContext)
}

/** Agent 6 hook: language, setLanguage, t(key, vars), e(rawCode) for backend enum display, td(text) for static server text. */
export function useA6() {
  const { language, setLanguage, t } = useA6Translation()
  const e = useCallback((raw: string | null | undefined) => translateEnum(language, raw), [language])
  const td = useCallback((text: string | null | undefined) => translateServerText(language, text), [language])
  const basis = useCallback((raw: string | null | undefined) => formatBasisCode(language, raw), [language])
  return { language, setLanguage, t, e, td, basis, languages: A6_LANGUAGES }
}
