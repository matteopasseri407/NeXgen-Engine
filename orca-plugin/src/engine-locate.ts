// Ricerca dell'eseguibile `nexgen` e lettura di `agent-guard-liveness`.
import { existsSync, readFileSync } from 'node:fs'
import { isEngineFile } from './commands'
import { pick } from './i18n'
import type { Lang } from './i18n'
import type { Engine, LastCycle } from './types'

const IS_WIN = process.platform === 'win32'

function home(): string {
  return process.env.NEXGEN_HOME || process.env.USERPROFILE || process.env.HOME || ''
}

/** La stessa precedenza del motore: AGENT_STATE_DIR, poi XDG_STATE_HOME, poi ~/.local/state. */
export function stateDir(): string {
  const explicit = process.env.AGENT_STATE_DIR
  if (explicit) return explicit
  const h = home()
  if (!process.env.NEXGEN_HOME) {
    const xdg = process.env.XDG_STATE_HOME
    if (xdg && (xdg.startsWith('/') || /^[a-zA-Z]:[\\/]/.test(xdg))) return xdg
  }
  return IS_WIN ? `${h}\\.local\\state` : `${h}/.local/state`
}

function inPath(name: string): string | null {
  const sep = IS_WIN ? '\\' : '/'
  const extensions = IS_WIN ? ['.cmd', '.exe', '.bat'] : ['']
  for (const dir of (process.env.PATH ?? '').split(IS_WIN ? ';' : ':')) {
    if (!dir) continue
    for (const extension of extensions) {
      const candidate = `${dir}${sep}${name}${extension}`
      if (existsSync(candidate)) return candidate
    }
  }
  return null
}

/**
 * Cerca `nexgen`: prima il percorso scritto in Impostazioni, poi il launcher che l'installer
 * scrive in ~/.local/bin, poi il PATH.
 */
export function findEngine(override: string, lang: Lang = 'it'): Engine {
  const tried: string[] = []
  let refused: string | null = null
  const consider = (path: string, how: string): Engine | null => {
    tried.push(path)
    if (!isEngineFile(path, IS_WIN)) return null
    return existsSync(path) ? { found: true, path, how, tried, refused } : null
  }

  const clean = override.trim().replace(/^"(.*)"$/, '$1')
  if (clean) {
    if (!isEngineFile(clean, IS_WIN)) {
      refused = pick(
        lang,
        'Il file indicato in Impostazioni non si chiama nexgen, nexgen.cmd, nexgen.exe o nexgen.bat: non lo uso.',
        'The file in Settings is not named nexgen, nexgen.cmd, nexgen.exe, or nexgen.bat, so it will not be run.'
      )
    } else {
      const hit = consider(clean, 'impostazione')
      if (hit) return hit
    }
  }

  const h = home()
  const installed = IS_WIN
    ? [`${h}\\.local\\bin\\nexgen.cmd`, `${h}\\.local\\bin\\nexgen.exe`, `${h}\\.local\\bin\\nexgen.bat`]
    : [`${h}/.local/bin/nexgen`, '/usr/local/bin/nexgen', '/opt/homebrew/bin/nexgen']
  for (const candidate of installed) {
    const hit = consider(candidate, 'launcher')
    if (hit) return hit
  }

  const fromPath = inPath('nexgen')
  if (fromPath) {
    const hit = consider(fromPath, 'PATH')
    if (hit) return hit
  }

  return { found: false, path: null, how: null, tried, refused }
}

/**
 * Il motore scrive `agent-guard-liveness` quando un ciclo di guardia finisce: prima riga il
 * tempo in secondi, seconda la versione, terza gli avvisi.
 */
export function readLastCycle(): LastCycle | null {
  const path = `${stateDir()}${IS_WIN ? '\\' : '/'}agent-guard-liveness`
  if (!existsSync(path)) return null
  try {
    const lines = readFileSync(path, 'utf8').trim().split(/\r?\n/)
    const seconds = Number(lines[0])
    if (!Number.isFinite(seconds) || seconds <= 0) return null
    const warnings = /WARN=(\d+)/.exec(lines[2] ?? '')
    return {
      at: Math.round(seconds * 1000),
      version: (lines[1] ?? '').trim(),
      warnings: warnings ? Number(warnings[1]) : 0
    }
  } catch {
    return null
  }
}
