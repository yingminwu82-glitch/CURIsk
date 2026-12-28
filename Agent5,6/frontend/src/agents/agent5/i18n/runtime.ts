import { DEFAULT_LANGUAGE, translate, type Language, type Translate } from './index'

/**
 * Runtime mirror of the LanguageProvider's language for pure helper functions that are not React
 * components (label maps, `dimName`, status metadata, etc.). It is NOT an independent state:
 * LanguageProvider is the single source of truth and writes this value on every render.
 */
let currentLanguage: Language = DEFAULT_LANGUAGE

export function setRuntimeLanguage(language: Language): void {
  currentLanguage = language
}

export function getRuntimeLanguage(): Language {
  return currentLanguage
}

export const tStatic: Translate = (key, vars) => translate(currentLanguage, key, vars)
