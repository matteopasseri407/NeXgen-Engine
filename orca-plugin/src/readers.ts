// I lettori delle risposte del motore che nessun ramo ha ancora fissato del tutto. Tutta la
// tolleranza sta qui: se il motore cambia un nome di campo, si cambia questo file e le forme
// in types.ts, e nient'altro.
import type { EngineUpdate, OrcaStep, Switches, TargetPayload, ThirdItem, ThirdState, UpdateStep } from './types'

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

// --- Aggiornamenti -------------------------------------------------------------------

function stringList(value: unknown, max: number): string[] {
  if (!Array.isArray(value)) return []
  const lines: string[] = []
  for (const entry of value) {
    const text = typeof entry === 'string' ? entry : asObject(entry) ? firstString(asObject(entry) as Obj, ['text', 'title', 'summary', 'message']) : null
    if (text?.trim()) lines.push(text.trim())
    if (lines.length >= max) break
  }
  return lines
}

/** La risposta di `update --check --json`: la versione che c'è, quella nuova, le note. */
export function readUpdateCheck(json: unknown): EngineUpdate | null {
  const obj = asObject(json)
  if (!obj) return null
  const current = firstString(obj, ['current', 'installed', 'installed_version', 'version'])
  const latest = firstString(obj, ['latest', 'newest', 'latest_version', 'newest_tag', 'target'])
  const flag = firstBool(obj, ['update_available', 'available', 'newer', 'has_update', 'upgrade_available'])
  if (current === null && latest === null && flag === null) return null
  const plain = (version: string | null): string | null => (version ? version.replace(/^v/, '') : null)
  const available = flag ?? (latest !== null && plain(latest) !== plain(current))
  const notes = stringList(obj.changelog ?? obj.notes ?? obj.changes ?? obj.entries, 8)
  return { current, latest, available, notes }
}

function thirdState(raw: string | null, obj: Obj): ThirdState {
  if (firstBool(obj, ['retired', 'removed']) === true) return 'retired'
  if (firstBool(obj, ['pending', 'waiting', 'needs_approval']) === true) return 'waiting'
  const word = (raw ?? '').toLowerCase()
  if (/retir|remov|gone|drop/.test(word)) return 'retired'
  if (/pend|wait|held|hold|review|approv|changed|new/.test(word)) return 'waiting'
  if (/current|up.?to.?date|updated|fresh|aligned|^ok$/.test(word)) return 'current'
  return 'unknown'
}

/** Le voci di `skills update --check --json` o `mcp update --check --json`. */
export function readThirdParty(json: unknown, kind: 'skill' | 'mcp'): ThirdItem[] | null {
  const root = asObject(json)
  const list = Array.isArray(json)
    ? json
    : root
      ? ['items', 'skills', 'servers', 'entries', 'rows', 'results', 'updates'].map((key) => root[key]).find(Array.isArray)
      : null
  if (!Array.isArray(list)) return null
  const items: ThirdItem[] = []
  for (const entry of list) {
    const obj = asObject(entry)
    const name = obj ? firstString(obj, ['name', 'server', 'skill', 'id']) : null
    if (!obj || !name) continue
    items.push({
      kind,
      name,
      state: thirdState(firstString(obj, ['state', 'status', 'result']), obj),
      reason: firstString(obj, ['reason', 'why', 'note', 'message', 'detail'])
    })
  }
  return items
}

/** Una riga che `update --yes --json` scrive mentre lavora; una riga di testo vale come passo. */
export function readUpdateStep(line: string): UpdateStep | null {
  const text = line.trim()
  if (!text) return null
  let obj: Obj | null = null
  try {
    obj = asObject(JSON.parse(text))
  } catch {
    obj = null
  }
  if (!obj) return text.startsWith('{') || text.startsWith('[') ? null : { label: text, status: 'running' }
  const label = firstString(obj, ['step', 'message', 'title', 'label', 'action', 'name'])
  if (!label) return null
  const state = (firstString(obj, ['status', 'state', 'result']) ?? '').toLowerCase()
  const status = /fail|error|refus/.test(state) ? 'failed' : /ok|done|success|complete|pass/.test(state) ? 'ok' : 'running'
  return { label, status }
}

/** Se `update --yes --json` ha scritto un solo documento JSON alla fine, il suo elenco di passi. */
export function readUpdateSummary(text: string): { steps: UpdateStep[]; version: string | null } {
  let obj: Obj | null = null
  try {
    obj = asObject(JSON.parse(text))
  } catch {
    obj = null
  }
  if (!obj) return { steps: [], version: null }
  const steps: UpdateStep[] = []
  if (Array.isArray(obj.steps)) {
    for (const entry of obj.steps) {
      const step = typeof entry === 'string' ? { label: entry, status: 'ok' as const } : readUpdateStep(JSON.stringify(entry))
      if (step) steps.push(step)
    }
  }
  return { steps, version: firstString(obj, ['version', 'current', 'to', 'installed', 'new_version']) }
}

// --- Preparazione di Orca -----------------------------------------------------------

/** I passi di `nexgen orca plan --json` (forma scritta nel ramo squadra). */
export function readOrcaPlan(json: unknown): OrcaStep[] | null {
  const obj = asObject(json)
  const list = obj?.steps
  if (!Array.isArray(list)) return null
  const steps: OrcaStep[] = []
  for (const entry of list) {
    const item = asObject(entry)
    const id = item ? firstString(item, ['id']) : null
    if (!item || !id) continue
    const status = firstString(item, ['status'])
    steps.push({
      id,
      status: status === 'done' ? 'done' : status === 'not-applicable' ? 'not-applicable' : 'todo',
      who: firstString(item, ['who']) === 'person' ? 'person' : 'bot',
      command: typeof item.command === 'string' ? item.command : '',
      note: typeof item.note === 'string' ? item.note : ''
    })
  }
  return steps
}
