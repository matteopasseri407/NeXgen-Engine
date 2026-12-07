// I lettori delle risposte del motore che nessun ramo ha ancora fissato del tutto. Tutta la
// tolleranza sta qui: se il motore cambia un nome di campo, si cambia questo file e le forme
// in types.ts, e nient'altro.
import { needsFour, pick } from './i18n'
import type { Lang } from './i18n'
import type { DoctorLine, EngineUpdate, MissingKey, OrcaStep, Switches, TargetPayload, ThirdCheck, ThirdItem, UpdateStep } from './types'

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
    // Un motore che dice `applied: true` ha già allineato: lì `needs_sync` è falso e il pannello non chiede di allineare.
    needsSync: firstBool(obj, ['needs_sync']) ?? (firstBool(obj, ['applied']) === true ? false : changed),
    applied: firstBool(obj, ['applied']),
    reason: firstString(obj, ['reason'])
  }
}

/** La risposta di `mcp remove --json` (e `mcp add --json`): `changed` e se serve allineare. */
export function readManifestChange(json: unknown): {
  name: string
  changed: boolean
  needsSync: boolean
  applied: boolean | null
  reason: string | null
  message: string | null
} | null {
  const obj = asObject(json)
  if (!obj) return null
  const changed = firstBool(obj, ['changed'])
  if (changed === null) return null
  const applied = firstBool(obj, ['applied'])
  return {
    name: firstString(obj, ['name']) ?? '',
    changed,
    needsSync: firstBool(obj, ['needs_sync']) ?? (applied === true ? false : changed),
    applied,
    reason: firstString(obj, ['reason']),
    message: firstString(obj, ['message'])
  }
}

/** La risposta di `nexgen secret status --json`: solo nomi mancanti e chi li usa. */
export function readSecretStatus(json: unknown): MissingKey[] | null {
  const obj = asObject(json)
  if (!obj || !Array.isArray(obj.missing)) return null
  const out: MissingKey[] = []
  for (const entry of obj.missing) {
    const item = asObject(entry)
    const name = item ? firstString(item, ['name']) : null
    if (!item || !name) continue
    const usedBy = Array.isArray(item.used_by)
      ? item.used_by.filter((srv): srv is string => typeof srv === 'string' && srv.trim() !== '')
      : []
    out.push({ name, usedBy })
  }
  return out
}

/**
 * `doctor --json --summary` risponde con `passed`, `fail`, `warn` e `problems`; il motore 3.4
 * stampava il rapporto intero (`ok_count`, `broken`, `warnings`). Null se non è nessuno dei due.
 */
export function readDoctor(raw: string): DoctorLine | null {
  let obj: Obj | null
  try {
    obj = asObject(JSON.parse(raw))
  } catch {
    return null
  }
  if (!obj) return null
  const count = (...keys: string[]): number => {
    const found = keys.map((key) => obj?.[key]).find((value) => typeof value === 'number')
    return typeof found === 'number' ? found : 0
  }
  if (typeof obj.passed !== 'number' && typeof obj.ok_count !== 'number') return null
  const lists = [obj.problems, obj.broken, obj.warnings].map((list) => (Array.isArray(list) ? list : []))
  const first = asObject(lists.find((list) => list.length > 0)?.[0])
  return {
    healthy: obj.healthy === true || obj.ok === true,
    ok: count('passed', 'ok_count'),
    broken: count('fail', 'broken_count'),
    warnings: count('warn', 'warning_count'),
    undetermined: count('undetermined', 'undetermined_count'),
    first: first ? { message: firstString(first, ['message']) ?? '', action: firstString(first, ['action']) ?? '' } : null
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
export function switchesFor(version: string | null, lang: Lang = 'it'): Switches {
  const major = majorOf(version)
  if (major === null) {
    return {
      available: false,
      note: pick(
        lang,
        'Non riesco a leggere la versione del motore, quindi gli interruttori restano spenti.',
        'Cannot read the engine version, so switches stay disabled.'
      )
    }
  }
  return major >= 4 ? { available: true, note: null } : { available: false, note: needsFour(lang) }
}

// --- Aggiornamenti -------------------------------------------------------------------

function stringList(value: unknown, max: number): string[] {
  if (!Array.isArray(value)) return []
  const lines: string[] = []
  for (const entry of value) {
    if (typeof entry === 'string' && entry.trim()) lines.push(entry.trim())
    if (lines.length >= max) break
  }
  return lines
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.trim() ? value.trim() : null
}

/** Una voce `error` di `update --json`: il passo, la frase e il rimedio, oppure null. */
function readError(value: unknown): { step: string; message: string; remedy: string } | null {
  const obj = asObject(value)
  const message = obj ? text(obj.message) : null
  if (!obj || !message) return null
  return { step: text(obj.step) ?? '', message, remedy: text(obj.remedy) ?? '' }
}

/** La risposta di `update --check --json`: da dove parte, dove arriva, le note. */
export function readUpdateCheck(json: unknown): EngineUpdate | null {
  const obj = asObject(json)
  if (!obj || typeof obj.available !== 'boolean') return null
  return { current: text(obj.from), latest: text(obj.to), available: obj.available, notes: stringList(obj.notes, 8) }
}

/** Dal motore `error` nel riepilogo di un controllo che non è riuscito, se c'è. */
export function readUpdateError(json: unknown): string | null {
  const obj = asObject(json)
  return obj ? (readError(obj.error)?.message ?? null) : null
}

/** Le voci di `skills update --check --json` o `mcp update --check --json`. */
export function readThirdParty(json: unknown, kind: 'skill' | 'mcp'): ThirdCheck | null {
  const root = asObject(json)
  if (!root || !Array.isArray(root.waiting) || !Array.isArray(root.retired)) return null
  const items: ThirdItem[] = []
  for (const entry of root.waiting) {
    const obj = asObject(entry)
    const name = obj ? text(obj.name) : null
    if (!obj || !name) continue
    items.push({
      kind,
      name,
      state: obj.tier === 'hold' ? 'waiting' : 'ready',
      reason: text(obj.reason),
      from: text(obj.from),
      to: text(obj.to),
      approvable: obj.approvable === true && obj.refused !== true
    })
  }
  for (const entry of root.retired) {
    const obj = asObject(entry)
    const name = obj ? text(obj.name) : null
    if (!obj || !name) continue
    items.push({ kind, name, state: 'retired', reason: text(obj.todo), from: text(obj.version), to: null, approvable: false })
  }
  return { items, unchanged: typeof root.unchanged === 'number' ? root.unchanged : 0 }
}

/** `--show NOME --json`: quello che cambierebbe, in righe che una persona legge. */
export function readThirdShow(json: unknown, lang: Lang = 'it'): string | null {
  const obj = asObject(json)
  if (!obj || obj.ok !== true || !text(obj.name)) return null
  const lines = [`${text(obj.name)}: ${text(obj.from) ?? '?'} -> ${text(obj.to) ?? '?'}`]
  const reason = text(obj.reason)
  if (reason) lines.push(reason)
  lines.push(...stringList(obj.reasons, 20).map((line) => `  ${line}`))
  const files = Array.isArray(obj.files) ? obj.files.map(asObject).filter((file): file is Obj => file !== null) : []
  if (files.length > 0) {
    lines.push(
      pick(
        lang,
        `${files.length} file, +${obj.lines_added ?? 0} -${obj.lines_removed ?? 0} righe:`,
        `${files.length} files, +${obj.lines_added ?? 0} -${obj.lines_removed ?? 0} lines:`
      )
    )
    for (const file of files) lines.push(`  ${text(file.path) ?? '?'}  +${file.added ?? 0} -${file.removed ?? 0}`)
  }
  lines.push(...stringList(obj.notes, 10))
  const diff = typeof obj.diff === 'string' ? obj.diff.trimEnd() : ''
  if (diff) lines.push('', diff)
  if (obj.truncated === true) lines.push('', pick(lang, '(il resto della modifica non è mostrato)', '(remainder of change omitted)'))
  return lines.join('\n')
}

/** `--approve NOME --json`: la voce è stata spostata, oppure la frase del motore sul perché no. */
export function readThirdApproval(json: unknown, name: string, lang: Lang = 'it'): { ok: true } | { ok: false; message: string } | null {
  const obj = asObject(json)
  if (!obj || !Array.isArray(obj.updated)) return null
  const moved = obj.updated.some((entry) => asObject(entry)?.name === name)
  if (moved && obj.ok === true) return { ok: true }
  const find = (key: string): string | null => {
    const list = Array.isArray(obj[key]) ? (obj[key] as unknown[]) : []
    const entry = list.map(asObject).find((item) => item?.name === name)
    return entry ? text(entry.reason) : null
  }
  const note = stringList(obj.notes, 1)[0]
  return {
    ok: false,
    message: find('rolled_back') ?? find('waiting') ?? note ?? pick(lang, `'${name}' non è stata spostata.`, `'${name}' was not updated.`)
  }
}

const STEP_LABEL_IT: Record<string, string> = {
  fetch: 'Cerco la versione nuova',
  'doctor-before': 'Controllo la macchina prima',
  merge: 'Porto il codice nuovo',
  pin: 'Fisso la versione',
  apply: 'Riallineo le CLI',
  deploy: 'Distribuisco',
  'doctor-after': 'Controllo la macchina dopo'
}

const STEP_LABEL_EN: Record<string, string> = {
  fetch: 'Checking for the new version',
  'doctor-before': 'Checking the machine before',
  merge: 'Pulling the new code',
  pin: 'Pinning the version',
  apply: 'Aligning CLIs',
  deploy: 'Deploying',
  'doctor-after': 'Checking the machine after'
}

/** Una riga di avanzamento del motore ("3/6 Installo v4.0.0..."), che va su stderr con --json. */
export function readUpdateStep(line: string): UpdateStep | null {
  const match = /^\s*\d+\/\d+\s+(.+?)\s*$/.exec(line)
  return match?.[1] ? { label: match[1], status: 'running' } : null
}

/** L'oggetto che `update --yes --json` stampa alla fine. */
export type UpdateReport = {
  from: string | null
  to: string | null
  updated: boolean
  rolledBack: boolean
  steps: UpdateStep[]
  error: { step: string; message: string; remedy: string } | null
}

export function readUpdateReport(raw: string, lang: Lang = 'it'): UpdateReport | null {
  let obj: Obj | null
  try {
    obj = asObject(JSON.parse(raw))
  } catch {
    return null
  }
  if (!obj || typeof obj.updated !== 'boolean') return null
  const labels = lang === 'it' ? STEP_LABEL_IT : STEP_LABEL_EN
  const steps: UpdateStep[] = []
  for (const entry of Array.isArray(obj.steps) ? obj.steps : []) {
    const row = asObject(entry)
    const name = row ? text(row.name) : null
    if (!row || !name) continue
    steps.push({ label: labels[name] ?? name, status: row.outcome === 'ok' ? 'ok' : row.outcome === 'running' ? 'running' : 'failed' })
  }
  return {
    from: text(obj.from),
    to: text(obj.to),
    updated: obj.updated,
    rolledBack: obj.rolled_back === true,
    steps,
    error: readError(obj.error)
  }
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
