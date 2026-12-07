// Traduzione italiano/inglese per i pannelli e il worker, guidata da `env.locale` di Orca.
export type Lang = 'it' | 'en'

export function langOf(locale?: string | null): Lang {
  if (typeof locale === 'string' && locale.trim()) {
    return locale.trim().toLowerCase().startsWith('it') ? 'it' : 'en'
  }
  const envLang = typeof process !== 'undefined' ? process.env?.NEXGEN_LANG : undefined
  if (typeof envLang === 'string' && envLang.trim()) {
    return envLang.trim().toLowerCase().startsWith('it') ? 'it' : 'en'
  }
  try {
    const sys = Intl.DateTimeFormat().resolvedOptions().locale
    return sys.toLowerCase().startsWith('it') ? 'it' : 'en'
  } catch {
    return 'en'
  }
}

export function pick(lang: Lang, it: string, en: string): string {
  return lang === 'it' ? it : en
}

export function langFromInput(raw: unknown): Lang {
  if (typeof raw === 'object' && raw !== null && !Array.isArray(raw)) {
    const locale = (raw as Record<string, unknown>).locale
    if (typeof locale === 'string' && locale.trim()) return langOf(locale)
  }
  return langOf()
}

export function needsFour(lang: Lang): string {
  return pick(lang, 'Gli interruttori servono NeXgen 4.0.', 'Switches require NeXgen 4.0.')
}
