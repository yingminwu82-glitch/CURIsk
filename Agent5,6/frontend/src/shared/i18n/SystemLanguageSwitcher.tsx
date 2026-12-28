import { useState } from 'react'
import { Check, ChevronDown, Languages } from 'lucide-react'
import { LANGUAGES } from '../../agents/agent5/i18n'
import { setSystemLanguage, systemTranslate, useSystemLanguage } from './systemLanguage'
import './system-language-switcher.css'

export default function SystemLanguageSwitcher() {
  const language = useSystemLanguage()
  const [open, setOpen] = useState(false)
  const t = (key: string) => systemTranslate(language, key)
  const current = LANGUAGES.find((item) => item.id === language) ?? LANGUAGES[0]

  return (
    <div className="system-language-switcher">
      <button
        type="button"
        className={`system-language-button ${open ? 'open' : ''}`}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label={`${t('Language')}: ${current.label}`}
        title={t('Workspace language')}
        data-testid="system-language-switcher"
        onClick={() => setOpen((value) => !value)}
      >
        <Languages size={14} />
        <span>{current.label}</span>
        <ChevronDown size={12} />
      </button>
      {open && (
        <div className="system-language-menu" role="listbox" aria-label={t('Select language')}>
          {LANGUAGES.map((item) => (
            <button
              key={item.id}
              type="button"
              role="option"
              aria-selected={item.id === language}
              className={`system-language-option ${item.id === language ? 'active' : ''}`}
              onClick={() => { setSystemLanguage(item.id); setOpen(false) }}
            >
              <span>{item.label}</span>
              {item.id === language && <Check size={14} aria-hidden="true" />}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
