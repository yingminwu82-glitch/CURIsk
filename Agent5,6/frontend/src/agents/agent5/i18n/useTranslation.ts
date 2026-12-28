import { useContext } from 'react'
import { LanguageContext, type LanguageContextValue } from './LanguageProvider'

/**
 * Global Agent 5 translation hook.
 *   const { t, language, setLanguage } = useTranslation()
 */
export function useTranslation(): LanguageContextValue {
  return useContext(LanguageContext)
}

export default useTranslation
