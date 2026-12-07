// Il ponte con il motore NeXgen: trova `nexgen`, lancia i comandi che già stampano JSON e
// traduce la risposta nelle forme che i pannelli leggono. I comandi che il plugin può lanciare
// stanno tutti in commands.ts; qui si legge soltanto, più il file che dice quando è finito
// l'ultimo giro.
import { CLIS, clisFromPlan } from './clis'
import { argumentsAreSafe, COMMANDS, isEngineFile } from './commands'
import { findEngine, readLastCycle, stateDir } from './engine-locate'
import { oneAtATime, remembered } from './engine-queue'
import { pick } from './i18n'
import { planLaunch, start, stopTree } from './launch'
import type { Lang } from './i18n'
import { asObject, readSecretStatus, switchesFor } from './readers'
import type {
  Alignment,
  CliCounts,
  CliInfo,
  CliKey,
  CliState,
  DoctorLine,
  Engine,
  LastCycle,
  MissingKey,
  SkillRow,
  Stato,
  Strumenti,
  ToolRow
} from './types'

export { CLIS, findEngine, readLastCycle, stateDir }

const IS_WIN = process.platform === 'win32'

// --- Lanciare un comando -----------------------------------------------------

export type Run =
  | { ok: true; text: string }
  | { ok: false; message: string; outdated: boolean; /** Quello che il comando ha scritto su stdout, anche quando è fallito: con --json c'è dentro il perché. */ text?: string }

/** Cosa scrive argparse quando il comando o un'opzione non esistono: è un motore vecchio. */
const OUTDATED = /invalid choice|unrecognized arguments|no such option|unknown command/i
const MAX_OUTPUT = 8 * 1024 * 1024

/**
 * Lancia il motore e aspetta. Gli argomenti arrivano da commands.ts e sono controllati ancora
 * qui; come si avvia il programma, senza finestre, lo decide launch.ts.
 * `onLine` riceve ogni riga che il comando scrive su stderr man mano che la scrive: con `--json`
 * è lì che il motore racconta l'avanzamento, mentre stdout resta l'unico oggetto finale.
 */
export function runEngine(
  engine: Engine,
  args: readonly string[],
  timeoutMs: number,
  onLine?: (line: string) => void,
  lang?: Lang
): Promise<Run> {
  const l: Lang = lang ?? 'it'
  const refuse = (message: string): Promise<Run> => Promise.resolve({ ok: false, message, outdated: false })
  if (!engine.found || !engine.path) {
    return refuse(pick(l, 'il comando nexgen non è stato trovato', 'the nexgen command was not found'))
  }
  const path = engine.path
  if (!isEngineFile(path, IS_WIN) || !argumentsAreSafe(args)) {
    return refuse(pick(l, 'il comando non è sicuro da lanciare', 'the command is not safe to run'))
  }
  // Uno alla volta: il tetto di tempo parte quando il comando parte, non quando si mette in coda.
  return oneAtATime(() => new Promise<Run>((resolve) => {
    const env = lang ? { ...process.env, NEXGEN_LANG: lang } : { ...process.env }
    const child = start(planLaunch(path, args, IS_WIN, env))
    let out = ''
    let err = ''
    let pending = ''
    let settled = false
    const finish = (run: Run): void => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      resolve(run)
    }
    const timer = setTimeout(() => {
      stopTree(child, IS_WIN)
      finish({ ok: false, message: pick(l, 'il comando ci mette troppo a rispondere', 'the command took too long to respond'), outdated: false })
    }, timeoutMs)
    child.stdout.on('data', (chunk) => {
      if (out.length < MAX_OUTPUT) out += String(chunk)
    })
    child.stderr.on('data', (chunk) => {
      const text = String(chunk)
      if (err.length < MAX_OUTPUT) err += text
      if (!onLine) return
      pending += text
      const lines = pending.split(/\r?\n/)
      pending = lines.pop() ?? ''
      for (const line of lines) if (line.trim()) onLine(line)
    })
    child.on('error', (error) => {
      finish({ ok: false, message: error.message || pick(l, 'il comando non è partito', 'the command failed to start'), outdated: false })
    })
    child.on('close', (code) => {
      if (onLine && pending.trim()) onLine(pending)
      if (code === 0) {
        finish({ ok: true, text: out })
        return
      }
      const first = (err.trim() || out.trim()).split(/\r?\n/).find((line) => line.trim()) ?? ''
      finish({ ok: false, message: reasonIn(out) ?? (first || pick(l, 'il comando non ha risposto', 'the command returned no output')), outdated: OUTDATED.test(err), text: out })
    })
  }))
}

/** Una lettura: dalla memoria se è recente, altrimenti dal motore. `fresh` la rifà. */
export function readEngine(engine: Engine, command: { build: () => string[]; timeoutMs: number }, lang?: Lang, fresh = false): Promise<Run> {
  const args = command.build()
  return remembered(`${engine.path}|${lang ?? ''}|${args.join(' ')}`, fresh, () => runEngine(engine, args, command.timeoutMs, undefined, lang))
}

/** Con `--json` il perché di un errore sta nell'oggetto su stdout: `error.message` oppure la prima nota. */
function reasonIn(out: string): string | null {
  try {
    const obj = asObject(JSON.parse(out))
    const error = asObject(obj?.error)
    const note = Array.isArray(obj?.notes) ? obj.notes.find((line): line is string => typeof line === 'string' && line.trim() !== '') : null
    const message = typeof error?.message === 'string' && error.message.trim() ? error.message.trim() : (note ?? '').trim()
    return message || null
  } catch {
    return null
  }
}

export function parse<T>(run: Run): T | null {
  if (!run.ok) return null
  try {
    return JSON.parse(run.text) as T
  } catch {
    return null
  }
}

function failure(run: Run, label: string): string | null {
  return run.ok ? null : `${label}: ${run.message}`
}

// --- Le risposte del motore, solo i campi che leggiamo -----------------------

type InfoJson = {
  version?: string
  host?: string
  extensions?: {
    mcp?: {
      name?: string
      provenance?: string
      state?: string
      placement?: Record<string, string>
    }[]
    skills?: {
      name?: string
      origin?: string
      provenance?: string
      exposure?: string
      in_library?: boolean
      targets?: string[]
    }[]
    skills_outside_manifest?: string[]
    errors?: string[]
  }
}

type DoctorJson = {
  healthy?: boolean
  ok_count?: number
  broken_count?: number
  warning_count?: number
  undetermined_count?: number
  broken?: { message?: string; action?: string }[]
  warnings?: { message?: string; action?: string }[]
}

type PlanJson = {
  drift?: boolean
  planned_actions?: string[]
  needs_attention?: string[]
  per_cli?: Record<string, { aligned?: boolean; diff?: string[] }>
}

type McpPlanJson = {
  rows?: {
    server?: string
    cells?: Record<string, string>
    needs_env?: string | null
    trial?: unknown
  }[]
  problems?: string[]
}

// --- Tradurre per i pannelli -------------------------------------------------

/** Le CLI che `info` nomina per i suoi server; senza server non se ne inventa nessuna. */
function placements(info: InfoJson | null): Record<string, string> | undefined {
  const named = Object.assign({}, ...(info?.extensions?.mcp ?? []).map((server) => server.placement ?? {})) as Record<string, string>
  return Object.keys(named).length > 0 ? named : undefined
}

/** Senza `mcp plan` le righe vengono da `info`: stesse CLI, senza le chiavi mancanti. */
function rowsFromInfo(info: InfoJson | null, lang: Lang): NonNullable<McpPlanJson['rows']> {
  return (info?.extensions?.mcp ?? []).map((server) => ({
    server: server.name,
    cells: server.placement,
    trial: server.state === 'trial' ? pick(lang, 'su questa macchina', 'on this machine') : null
  }))
}

export function buildStato(input: {
  engine: Engine
  info: InfoJson | null
  doctor: DoctorJson | null
  plan: PlanJson | null
  lastCycle: LastCycle | null
  failures: (string | null)[]
}): Stato {
  const { engine, info, doctor, plan, lastCycle } = input
  const servers = info?.extensions?.mcp ?? []

  const clis = clisFromPlan(plan?.per_cli ?? placements(info))
  const perCli: CliCounts[] = clis.map(({ key, label }) => {
    let on = 0
    let onRequest = 0
    let off = 0
    for (const server of servers) {
      const placement = server.placement?.[key]
      if (placement === 'direct') on += 1
      else if (placement === 'gateway') onRequest += 1
      else off += 1
    }
    return { cli: key, label, on, onRequest, off }
  })

  const doctorLine: DoctorLine | null = doctor
    ? {
        healthy: doctor.healthy === true,
        ok: doctor.ok_count ?? 0,
        broken: doctor.broken_count ?? 0,
        warnings: doctor.warning_count ?? 0,
        undetermined: doctor.undetermined_count ?? 0,
        first: firstFinding(doctor)
      }
    : null

  const alignment: Alignment | null = plan
    ? {
        aligned: plan.drift !== true,
        pending: Array.isArray(plan.planned_actions) ? plan.planned_actions : [],
        attention: Array.isArray(plan.needs_attention) ? plan.needs_attention.length : 0
      }
    : null

  const failures = input.failures.filter((line): line is string => Boolean(line))

  return {
    engine,
    error: engine.found ? (failures[0] ?? null) : null,
    version: info?.version ?? null,
    host: info?.host ?? null,
    lastCycle,
    doctor: doctorLine,
    alignment,
    perCli
  }
}

function firstFinding(doctor: DoctorJson): DoctorLine['first'] {
  const finding = doctor.broken?.[0] ?? doctor.warnings?.[0]
  if (!finding) return null
  return {
    message: finding.message ?? '',
    action: finding.action ?? ''
  }
}

export function buildStrumenti(input: {
  engine: Engine
  info: InfoJson | null
  mcpPlan: McpPlanJson | null
  plan?: PlanJson | null
  secretStatus?: unknown
  failures: (string | null)[]
  lang?: Lang
}): Strumenti {
  const { engine, info, mcpPlan, plan, secretStatus } = input
  const lang: Lang = input.lang ?? 'it'
  const clis = clisFromPlan(plan?.per_cli ?? placements(info))
  const provenanceByServer = new Map<string, string>()
  for (const item of info?.extensions?.mcp ?? []) {
    if (item.name && item.provenance) provenanceByServer.set(item.name, item.provenance)
  }
  const servers = [...(mcpPlan?.rows ?? rowsFromInfo(info, lang))]
    .map((row): ToolRow | null => {
      const name = row.server?.trim()
      if (!name) return null
      const cells: Record<CliKey, CliState> = {}
      for (const cli of clis) {
        cells[cli.key] = stateOf(row.cells?.[cli.key])
      }
      const provenance = provenanceByServer.get(name)
      const isEngine = provenance === 'engine' || name === 'lazy-mcp'
      const isTrial = row.trial !== null && row.trial !== undefined
      const removeReason = isEngine
        ? pick(lang, 'Server del motore: non si toglie da qui.', 'Engine server: cannot be removed here.')
        : isTrial
          ? pick(lang, 'Server in prova: usa nexgen mcp drop dal terminale.', 'Trial server: run nexgen mcp drop in a terminal.')
          : null
      return { name, cells, note: noteOf(row.needs_env, row.trial), removable: !isEngine && !isTrial, removeReason }
    })
    .filter((row): row is ToolRow => row !== null)
    .sort((a, b) => a.name.localeCompare(b.name))

  const declared = info?.extensions?.skills ?? []
  const outside = info?.extensions?.skills_outside_manifest ?? []
  const skills: SkillRow[] = declared
    .filter((skill) => Boolean(skill.name))
    .map((skill) => ({
      name: String(skill.name),
      cells: skillCells(skill.targets, clis),
      origin: originOf(skill.origin ?? skill.provenance),
      engineOwned: skill.origin === 'engine' || skill.provenance === 'engine',
      mode: skill.exposure === 'lazy' ? 'a richiesta' : 'sempre',
      state: skill.in_library === false ? 'non in libreria' : 'pronta'
    }))
    .sort((a, b) => a.name.localeCompare(b.name))
  for (const name of outside) {
    skills.push({ name, origin: 'fuori elenco', mode: '—', state: 'non dichiarata', cells: null })
  }

  const failures = input.failures.filter((line): line is string => Boolean(line))
  const missingFromStatus = readSecretStatus(secretStatus)
  const missingKeys: MissingKey[] = missingFromStatus ?? deriveMissingKeys(mcpPlan)

  return {
    engine,
    error: engine.found ? (failures[0] ?? null) : null,
    clis,
    rows: servers,
    switches: switchesFor(info?.version ?? null, lang),
    waitingKey: servers.filter((row) => row.note?.startsWith('serve ')).map((row) => row.name),
    missingKeys,
    trials: servers
      .filter((row) => row.note?.startsWith('in prova, '))
      .map((row) => `${row.name} (${row.note?.replace(/^in prova, /, '')})`),
    checked: mcpPlan !== null,
    problems: (mcpPlan?.problems ?? info?.extensions?.errors ?? []).filter((problem) => Boolean(problem)),
    skills,
    skillsOutside: outside.length
  }
}

function deriveMissingKeys(mcpPlan: McpPlanJson | null): MissingKey[] {
  const byKey = new Map<string, string[]>()
  for (const row of mcpPlan?.rows ?? []) {
    const key = row.needs_env?.trim()
    const srv = row.server?.trim()
    if (!key || !srv) continue
    const list = byKey.get(key) ?? []
    list.push(srv)
    byKey.set(key, list)
  }
  return [...byKey.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([name, usedBy]) => ({ name, usedBy }))
}

/** Le skill del motore dicono per quali CLI sono accese; se non lo dicono non si inventa. */
function skillCells(targets: string[] | undefined, clis: readonly CliInfo[]): Record<CliKey, CliState> | null {
  if (!Array.isArray(targets)) return null
  const cells: Record<CliKey, CliState> = {}
  for (const cli of clis) {
    cells[cli.key] = targets.includes(cli.key) ? 'on' : 'off'
  }
  return cells
}

function stateOf(cell: string | undefined): CliState {
  if (cell === 'direct') return 'on'
  if (cell === 'gateway') return 'request'
  return 'off'
}

function noteOf(needsEnv: string | null | undefined, trial: unknown): string | null {
  if (needsEnv) return `serve ${needsEnv}`
  if (trial !== null && trial !== undefined) return `in prova, ${String(trial)}`
  return null
}

function originOf(origin: string | undefined): string {
  switch (origin) {
    case 'engine':
      return 'motore'
    case 'vault':
      return 'vault'
    case 'github':
    case 'installer':
      return 'esterna'
    default:
      return origin ?? '—'
  }
}

// --- Le due letture ----------------------------------------------------------
// All'apertura ognuna lancia un comando solo e leggero, lo stesso per i due pannelli. Il resto
// parte quando la persona lo chiede: `check` (controllo della macchina) e `details` (chiavi).

export type ReadOptions = { fresh?: boolean; check?: boolean; details?: boolean }

export async function loadStato(engine: Engine, lang?: Lang, options: ReadOptions = {}): Promise<Stato> {
  if (!engine.found) {
    return buildStato({ engine, info: null, doctor: null, plan: null, lastCycle: null, failures: [] })
  }
  const infoRun = await readEngine(engine, COMMANDS.info, lang, options.fresh)
  const doctorRun = options.check ? await readEngine(engine, COMMANDS.doctor, lang, true) : null
  const planRun = options.check ? await readEngine(engine, COMMANDS.plan, lang, true) : null
  return buildStato({
    engine,
    info: parse<InfoJson>(infoRun),
    doctor: doctorRun ? parse<DoctorJson>(doctorRun) : null,
    plan: planRun ? parse<PlanJson>(planRun) : null,
    lastCycle: readLastCycle(),
    failures: [failure(infoRun, 'info'), doctorRun && failure(doctorRun, 'doctor'), planRun && failure(planRun, 'plan')]
  })
}

export async function loadStrumenti(engine: Engine, lang?: Lang, options: ReadOptions = {}): Promise<Strumenti> {
  if (!engine.found) {
    return buildStrumenti({ engine, info: null, mcpPlan: null, plan: null, secretStatus: null, failures: [], lang })
  }
  const infoRun = await readEngine(engine, COMMANDS.info, lang, options.fresh)
  const mcpRun = options.details ? await readEngine(engine, COMMANDS.mcpPlan, lang, options.fresh) : null
  const secretRun = options.details ? await readEngine(engine, COMMANDS.secretStatus, lang, options.fresh) : null
  return buildStrumenti({
    engine,
    info: parse<InfoJson>(infoRun),
    mcpPlan: mcpRun ? parse<McpPlanJson>(mcpRun) : null,
    secretStatus: secretRun ? parse<unknown>(secretRun) : null,
    failures: [failure(infoRun, 'info'), mcpRun && failure(mcpRun, pick(lang ?? 'it', 'elenco connettori', 'connector list'))],
    lang
  })
}
