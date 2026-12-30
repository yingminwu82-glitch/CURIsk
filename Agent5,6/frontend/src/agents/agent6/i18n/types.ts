// Agent 6 — Impact & Alert workspace i18n types (independent from Agent 5 i18n).

export type A6Language = 'en' | 'zh-TW' | 'zh-CN'

export interface A6LanguageOption {
  id: A6Language
  label: string
}

/** Order shown in the Agent 6 language selector: English, 简体中文, 繁體中文. */
export const A6_LANGUAGES: A6LanguageOption[] = [
  { id: 'en', label: 'English' },
  { id: 'zh-CN', label: '简体中文' },
  { id: 'zh-TW', label: '繁體中文' },
]

export type A6Vars = Record<string, string | number>
export type A6Translate = (key: string, vars?: A6Vars) => string
