import { createContext, useCallback, useMemo, type ReactNode } from 'react'
import { DEFAULT_LANGUAGE, isLanguage, translate, type Language, type Translate } from './index'
import { setRuntimeLanguage } from './runtime'
import { setSystemLanguage, useSystemLanguage } from '../../../shared/i18n/systemLanguage'

export interface LanguageContextValue {
  language: Language
  setLanguage: (language: Language) => void
  t: Translate
}

const defaultTranslate: Translate = (key, vars) => translate(DEFAULT_LANGUAGE, key, vars)

/**
 * Default context = English (identity). Components rendered outside the Agent 5 workspace
 * (e.g. shared monitoring views used by other agents) therefore keep their English behaviour.
 */
export const LanguageContext = createContext<LanguageContextValue>({
  language: DEFAULT_LANGUAGE,
  setLanguage: () => undefined,
  t: defaultTranslate,
})

export function LanguageProvider({ children }: { children: ReactNode }) {
  const language = useSystemLanguage()
  // Keep pure helper functions (labels, status metadata) on the same language as the provider state.
  setRuntimeLanguage(language)

  const setLanguage = useCallback((next: Language) => {
    if (isLanguage(next)) setSystemLanguage(next)
  }, [])

  const t = useCallback<Translate>((key, vars) => translate(language, key, vars), [language])

  const value = useMemo<LanguageContextValue>(() => ({ language, setLanguage, t }), [language, setLanguage, t])

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>
}
