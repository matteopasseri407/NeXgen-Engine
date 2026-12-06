// I lettori delle risposte del motore che nessun ramo ha ancora fissato del tutto. Tutta la
// tolleranza sta qui: se il motore cambia un nome di campo, si cambia questo file e le forme
// in types.ts, e nient'altro.
import type { Switches, TargetPayload } from './types'

type Obj = Record<string, unknown>

export function asObject(value: unknown): Obj | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value) ? (value as Obj) : null
}

export function firstString(obj: Obj, keys: readonly string[]): string | null {
  for (const key of keys) {
    const value = obj[key]
    if (typeof value === 'string' && value.trim()) return value.trim()
  }
  return null
}

export function firstBool(obj: Obj, keys: readonly string[]): boolean | null {
  for (const key of keys) {
    if (typeof obj[key] === 'boolean') return obj[key] as boolean
  }
  return null
}

/** La risposta di `mcp target` / `skill target`: serve almeno `changed`. */
export function readTarget(json: unknown): TargetPayload | null {
  const obj = asObject(json)
  if (!obj) return null
  const changed = firstBool(obj, ['changed'])
  if (changed === null) return null
  return {
    name: firstString(obj, ['name']) ?? '',
    cli: firstString(obj, ['cli']) ?? '',
    before: firstBool(obj, ['before']),
    after: firstBool(obj, ['after']),
    changed,
    needsSync: firstBool(obj, ['needs_sync']) ?? changed
  }
}

/** La major di una versione come "4.0.1" o "v3.4.0"; null se non si legge. */
export function majorOf(version: string | null | undefined): number | null {
  const match = /^v?(\d+)\./.exec((version ?? '').trim())
  return match ? Number(match[1]) : null
}

/** La riga che il pannello mostra quando il motore è troppo vecchio per gli interruttori. */
export const NEEDS_FOUR = 'Gli interruttori servono NeXgen 4.0.'

/** Gli interruttori ci sono dalla 4.0: prima il comando `target` non esiste. */
export function switchesFor(version: string | null): Switches {
  const major = majorOf(version)
  if (major === null) {
    return { available: false, note: 'Non riesco a leggere la versione del motore, quindi gli interruttori restano spenti.' }
  }
  return major >= 4 ? { available: true, note: null } : { available: false, note: NEEDS_FOUR }
}
