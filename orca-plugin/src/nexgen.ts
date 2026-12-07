// Il ponte con il motore NeXgen: trova `nexgen`, lancia i comandi che già stampano JSON e
// traduce la risposta nelle forme che i pannelli leggono. I comandi che il plugin può lanciare
// stanno tutti in commands.ts; qui si legge soltanto, più il file che dice quando è finito
// l'ultimo giro.
import { spawn } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { CLIS, clisFromPlan } from './clis'
import { argumentsAreSafe, COMMANDS, isEngineFile } from './commands'
import { asObject, switchesFor } from './readers'
import type {
  Alignment,
  CliCounts,
  CliInfo,
  CliKey,
  CliState,
  DoctorLine,
  Engine,
  LastCycle,
  SkillRow,
  Stato,
  Strumenti,
  ToolRow
} from './types'

export { CLIS }

const IS_WIN = process.platform === 'win32'

// --- Dove sta il motore ------------------------------------------------------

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
 * scrive in ~/.local/bin, poi il PATH. Il worker nasce dal processo di Orca, quindi il suo PATH
 * può non contenere il launcher: per questo i percorsi fissi vengono prima della ricerca.
 */
export function findEngine(override: string): Engine {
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
      refused =
        'Il file indicato in Impostazioni non si chiama nexgen, nexgen.cmd, nexgen.exe o nexgen.bat: non lo uso.'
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

// --- Lanciare un comando -----------------------------------------------------

export type Run =
  | { ok: true; text: string }
  | { ok: false; message: string; outdated: boolean; /** Quello che il comando ha scritto su stdout, anche quando è fallito: con --json c'è dentro il perché. */ text?: string }

/** Cosa scrive argparse quando il comando o un'opzione non esistono: è un motore vecchio. */
const OUTDATED = /invalid choice|unrecognized arguments|no such option|unknown command/i
const MAX_OUTPUT = 8 * 1024 * 1024

/**
 * Lancia il motore e aspetta. Gli argomenti arrivano da commands.ts e sono controllati ancora
 * qui. Su Windows un launcher `.cmd` non parte senza cmd.exe: la riga che gli si passa è fatta
 * solo dal percorso, già ripulito da ogni carattere speciale, e da argomenti di lettere e cifre.
 * `onLine` riceve ogni riga che il comando scrive su stderr man mano che la scrive: con `--json`
 * è lì che il motore racconta l'avanzamento, mentre stdout resta l'unico oggetto finale.
 */
export function runEngine(
  engine: Engine,
  args: readonly string[],
  timeoutMs: number,
  onLine?: (line: string) => void
): Promise<Run> {
  const refuse = (message: string): Promise<Run> => Promise.resolve({ ok: false, message, outdated: false })
  if (!engine.found || !engine.path) return refuse('il comando nexgen non è stato trovato')
  const path = engine.path
  if (!isEngineFile(path, IS_WIN) || !argumentsAreSafe(args)) {
    return refuse('il comando non è sicuro da lanciare')
  }
  return new Promise((resolve) => {
    const viaCmd = IS_WIN && /\.(cmd|bat)$/i.test(path)
    const options = { windowsHide: true, windowsVerbatimArguments: viaCmd }
    const child = viaCmd
      ? spawn('cmd.exe', ['/d', '/s', '/c', `""${path}" ${args.join(' ')}"`], options)
      : spawn(path, args, options)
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
      child.kill()
      finish({ ok: false, message: 'il comando ci mette troppo a rispondere', outdated: false })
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
      finish({ ok: false, message: error.message || 'il comando non è partito', outdated: false })
    })
    child.on('close', (code) => {
      if (onLine && pending.trim()) onLine(pending)
      if (code === 0) {
        finish({ ok: true, text: out })
        return
      }
      const first = (err.trim() || out.trim()).split(/\r?\n/).find((line) => line.trim()) ?? ''
      finish({ ok: false, message: reasonIn(out) ?? (first || 'il comando non ha risposto'), outdated: OUTDATED.test(err), text: out })
    })
  })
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

// --- L'ultimo giro -----------------------------------------------------------

/**
 * Il motore scrive `agent-guard-liveness` quando un ciclo di guardia finisce: prima riga il
 * tempo in secondi, seconda la versione, terza gli avvisi. È l'unico posto da cui si sa
 * "quando è stato allineato l'ultima volta", perché nessun comando lo stampa.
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

// --- Tradurre per i pannelli -------------------------------------------------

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

  const clis = clisFromPlan(plan?.per_cli)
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
  failures: (string | null)[]
}): Strumenti {
  const { engine, info, mcpPlan, plan } = input
  const clis = clisFromPlan(plan?.per_cli)
  const provenanceByServer = new Map<string, string>()
  for (const item of info?.extensions?.mcp ?? []) {
    if (item.name && item.provenance) provenanceByServer.set(item.name, item.provenance)
  }
  const servers = [...(mcpPlan?.rows ?? [])]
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
        ? 'Server del motore: non si toglie da qui.'
        : isTrial
          ? 'Server in prova: usa nexgen mcp drop dal terminale.'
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
      mode: skill.exposure === 'lazy' ? 'a richiesta' : 'sempre',
      state: skill.in_library === false ? 'non in libreria' : 'pronta'
    }))
    .sort((a, b) => a.name.localeCompare(b.name))
  for (const name of outside) {
    skills.push({ name, origin: 'fuori elenco', mode: '—', state: 'non dichiarata', cells: null })
  }

  const failures = input.failures.filter((line): line is string => Boolean(line))

  return {
    engine,
    error: engine.found ? (failures[0] ?? null) : null,
    clis,
    rows: servers,
    switches: switchesFor(info?.version ?? null),
    waitingKey: servers.filter((row) => row.note?.startsWith('serve ')).map((row) => row.name),
    trials: servers
      .filter((row) => row.note?.startsWith('in prova, '))
      .map((row) => `${row.name} (${row.note?.replace(/^in prova, /, '')})`),
    problems: (mcpPlan?.problems ?? []).filter((problem) => Boolean(problem)),
    skills,
    skillsOutside: outside.length
  }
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

export async function loadStato(engine: Engine): Promise<Stato> {
  if (!engine.found) {
    return buildStato({ engine, info: null, doctor: null, plan: null, lastCycle: null, failures: [] })
  }
  const [infoRun, doctorRun, planRun] = await Promise.all([
    runEngine(engine, COMMANDS.info.build(), COMMANDS.info.timeoutMs),
    runEngine(engine, COMMANDS.doctor.build(), COMMANDS.doctor.timeoutMs),
    runEngine(engine, COMMANDS.plan.build(), COMMANDS.plan.timeoutMs)
  ])
  return buildStato({
    engine,
    info: parse<InfoJson>(infoRun),
    doctor: parse<DoctorJson>(doctorRun),
    plan: parse<PlanJson>(planRun),
    lastCycle: readLastCycle(),
    failures: [failure(infoRun, 'info'), failure(doctorRun, 'doctor'), failure(planRun, 'plan')]
  })
}

export async function loadStrumenti(engine: Engine): Promise<Strumenti> {
  if (!engine.found) {
    return buildStrumenti({ engine, info: null, mcpPlan: null, plan: null, failures: [] })
  }
  const [infoRun, mcpRun, planRun] = await Promise.all([
    runEngine(engine, COMMANDS.info.build(), COMMANDS.info.timeoutMs),
    runEngine(engine, COMMANDS.mcpPlan.build(), COMMANDS.mcpPlan.timeoutMs),
    runEngine(engine, COMMANDS.plan.build(), COMMANDS.plan.timeoutMs)
  ])
  return buildStrumenti({
    engine,
    info: parse<InfoJson>(infoRun),
    mcpPlan: parse<McpPlanJson>(mcpRun),
    plan: parse<PlanJson>(planRun),
    failures: [failure(infoRun, 'info'), failure(mcpRun, 'elenco connettori')]
  })
}

