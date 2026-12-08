// L'elenco di tutto quello che il plugin può far partire, in un punto solo. Ogni comando ha
// argomenti fissi, in un elenco: niente stringhe passate a una shell. I nomi che arrivano dal
// motore (server, skill, CLI) passano da `safeName` e `safeCli` prima di finire in un argomento.
// Il README del plugin riporta questo elenco riga per riga, e un test controlla che coincida.
import { DEFAULT_CLIS } from './clis'
import type { CliKey } from './types'

export const CLI_KEYS: readonly CliKey[] = DEFAULT_CLIS.map((cli) => cli.key)

const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/
const CLI_KEY = /^[a-z0-9][a-z0-9-]{0,31}$/
const ENV_NAME = /^[A-Za-z_][A-Za-z0-9_]*$/
/** Ogni argomento che arriva a un processo: nessun carattere di controllo, spazio o metacarattere da shell. */
const UNSAFE_ARG = /[\s\x00-\x1f\x7f"'`&|<>^%!;()*?~]/
const SAFE_VALUE = /^[A-Za-z0-9@._:/\\,+=-]+$/
const ENV_REF_PAIR = /^[A-Za-z_][A-Za-z0-9_]*=\$\{[A-Za-z_][A-Za-z0-9_]*\}$/
const ENGINE_FILES = ['nexgen', 'nexgen.cmd', 'nexgen.exe', 'nexgen.bat']
/** Caratteri che cmd.exe leggerebbe come comandi: un percorso che li contiene non si usa. */
const SHELL_CHARS = /["%^&|<>!\r\n`$;]/

/** Un nome di server o di skill arrivato dal motore, oppure null se non è sicuro da usare. */
export function safeName(value: unknown): string | null {
  return typeof value === 'string' && NAME.test(value) ? value : null
}

export function safeEnvName(value: unknown): string | null {
  return typeof value === 'string' && ENV_NAME.test(value) ? value : null
}

export function safeToken(value: unknown): string | null {
  if (typeof value !== 'string' || !value) return null
  return !UNSAFE_ARG.test(value) && SAFE_VALUE.test(value) ? value : null
}

export function safeHttpUrl(value: unknown): string | null {
  const token = safeToken(value)
  if (!token || (!token.startsWith('http://') && !token.startsWith('https://'))) return null
  try {
    const parsed = new URL(token)
    return (parsed.protocol === 'http:' || parsed.protocol === 'https:') && !parsed.username && !parsed.password ? token : null
  } catch {
    return null
  }
}

export function safeCli(value: unknown, allowed?: readonly string[]): CliKey | null {
  if (typeof value !== 'string' || !CLI_KEY.test(value)) return null
  if (allowed && !allowed.includes(value)) return null
  return value
}

/** Vero quando ogni argomento è fatto solo di caratteri innocui. */
export function argumentsAreSafe(args: readonly string[]): boolean {
  return args.every(
    (arg) => arg.length > 0 && !UNSAFE_ARG.test(arg) && (SAFE_VALUE.test(arg) || ENV_REF_PAIR.test(arg))
  )
}

/** Il file si chiama davvero nexgen: è l'unica cosa che `nexgenPath` può indicare. */
export function isEngineFile(path: string, windows: boolean): boolean {
  if (SHELL_CHARS.test(path)) return false
  const base = path.split(/[\\/]/).pop() ?? ''
  return ENGINE_FILES.includes(windows ? base.toLowerCase() : base)
}

export type CommandSpec<A extends unknown[]> = {
  /** La riga come la leggerebbe una persona: è quella scritta nel README. */
  line: string
  /** Se cambia qualcosa sulla macchina. */
  writes: boolean
  timeoutMs: number
  build: (...input: A) => string[]
}

function spec<A extends unknown[]>(
  line: string,
  writes: boolean,
  timeoutMs: number,
  build: (...input: A) => string[]
): CommandSpec<A> {
  return {
    line,
    writes,
    timeoutMs,
    build: (...input: A) => {
      const args = build(...input)
      if (!argumentsAreSafe(args)) throw new Error('argomento non sicuro')
      return args
    }
  }
}

function named(value: string, what: string): string {
  const ok = safeName(value)
  if (!ok) throw new Error(`${what} non valido`)
  return ok
}

function cliOf(value: string): string {
  const ok = safeCli(value)
  if (!ok) throw new Error('CLI non valida')
  return ok
}

export type McpAddSpecInput = {
  name: string
  transport: 'command' | 'url'
  command?: string
  args?: readonly string[]
  url?: string
  authEnv?: string
  targets: readonly string[]
  eager?: boolean
}

export type SkillAddSpecInput = { name: string; source: string; targets: readonly string[]; path?: string; approve?: boolean }

function buildSkillAddArgs(input: SkillAddSpecInput, dry: boolean): string[] {
  const source = input.source
  if (!/^(?:vault|(?:github:|https:\/\/github\.com\/)?[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+)$/.test(source)) throw new Error('origine non valida')
  const out = ['skill', 'add', named(input.name, 'nome'), '--source', source]
  for (const cli of input.targets) out.push('--cli', cliOf(cli))
  if (input.path) {
    if (!safeToken(input.path) || input.path.startsWith('-')) throw new Error('percorso non valido')
    out.push('--path', input.path)
  }
  if (input.approve) out.push('--approve')
  out.push('--json')
  if (dry) out.push('--dry-run')
  return out
}

function buildMcpAddArgs(input: McpAddSpecInput, dry: boolean): string[] {
  const targets = input.targets.map(cliOf)
  if (targets.length === 0) throw new Error('CLI mancanti')
  const out = ['mcp', 'add', named(input.name, 'nome'), '--targets', targets.join(',')]
  const envName = input.authEnv ? safeEnvName(input.authEnv) : null
  if (input.authEnv && !envName) throw new Error('nome variabile non valido')
  if (input.transport === 'url') {
    const url = safeHttpUrl(input.url)
    if (!url) throw new Error('indirizzo HTTP non valido')
    out.push('--url', url)
    if (envName) out.push('--auth-env', envName)
  } else {
    const cmd = safeToken(input.command)
    if (!cmd) throw new Error('comando non valido')
    out.push('--command', cmd)
    for (const arg of input.args ?? []) {
      const clean = safeToken(arg)
      if (!clean) throw new Error('argomento non valido')
      out.push(`--args=${clean}`)
    }
    if (envName) out.push('--env', `${envName}=\${${envName}}`)
  }
  if (input.eager) out.push('--eager')
  out.push('--json')
  if (dry) out.push('--dry-run')
  return out
}

const MIN = 60_000

export const COMMANDS = {
  // Letture: non cambiano niente.
  info: spec('nexgen info --json --no-doctor', false, 60_000, () => ['info', '--json', '--no-doctor']),
  doctor: spec('nexgen doctor --json --summary', false, 60_000, () => ['doctor', '--json', '--summary']),
  plan: spec('nexgen plan --json', false, 45_000, () => ['plan', '--json']),
  mcpPlan: spec('nexgen mcp plan --json', false, 30_000, () => ['mcp', 'plan', '--json']),
  mcpInside: spec('nexgen mcp plan --inside --json', false, 30_000, () => ['mcp', 'plan', '--inside', '--json']),
  updateCheck: spec('nexgen update --check --json', false, 40_000, () => ['update', '--check', '--json']),
  skillsCheck: spec('nexgen skills update --check --json', false, 40_000, () => [
    'skills',
    'update',
    '--check',
    '--json'
  ]),
  mcpCheck: spec('nexgen mcp update --check --json', false, 40_000, () => [
    'mcp',
    'update',
    '--check',
    '--json'
  ]),
  orcaPlan: spec('nexgen orca plan --json', false, 45_000, () => ['orca', 'plan', '--json']),
  secretStatus: spec('nexgen secret status --json', false, 30_000, () => ['secret', 'status', '--json']),
  skillsShow: spec('nexgen skills update --show NOME --json', false, 30_000, (name: string) => [
    'skills',
    'update',
    '--show',
    named(name, 'nome'),
    '--json'
  ]),
  mcpShow: spec('nexgen mcp update --show NOME --json', false, 30_000, (name: string) => [
    'mcp',
    'update',
    '--show',
    named(name, 'nome'),
    '--json'
  ]),
  // Prova a vuoto: il motore dice cosa cambierebbe e non scrive.
  mcpTargetDry: spec('nexgen mcp target NOME --cli CLI on|off --json --dry-run', false, 30_000, (name: string, cli: string, on: boolean) => [
    'mcp',
    'target',
    named(name, 'nome'),
    '--cli',
    cliOf(cli),
    on ? 'on' : 'off',
    '--json',
    '--dry-run'
  ]),
  skillTargetDry: spec('nexgen skill target NOME --cli CLI on|off --json --dry-run', false, 30_000, (name: string, cli: string, on: boolean) => [
    'skill',
    'target',
    named(name, 'nome'),
    '--cli',
    cliOf(cli),
    on ? 'on' : 'off',
    '--json',
    '--dry-run'
  ]),
  mcpRemoveDry: spec('nexgen mcp remove NOME --json --dry-run', false, 30_000, (name: string) => [
    'mcp',
    'remove',
    named(name, 'nome'),
    '--json',
    '--dry-run'
  ]),
  mcpAddDry: spec('nexgen mcp add NOME ... --json --dry-run', false, 30_000, (input: McpAddSpecInput) =>
    buildMcpAddArgs(input, true)
  ),
  mcpExposureDry: spec('nexgen mcp exposure NOME eager|lazy --json --dry-run', false, 30_000, (name: string, exposure: 'eager' | 'lazy') => [
    'mcp',
    'exposure',
    named(name, 'nome'),
    exposure,
    '--json',
    '--dry-run'
  ]),
  skillAddDry: spec('nexgen skill add NOME ... --json --dry-run', false, 120_000, (input: SkillAddSpecInput) => buildSkillAddArgs(input, true)),
  skillRemoveDry: spec('nexgen skill remove NOME --json --dry-run', false, 30_000, (name: string) => ['skill', 'remove', named(name, 'nome'), '--json', '--dry-run']),
  // Scritture: partono solo dopo il sì della persona.
  mcpTarget: spec('nexgen mcp target NOME --cli CLI on|off --json', true, 30_000, (name: string, cli: string, on: boolean) => [
    'mcp',
    'target',
    named(name, 'nome'),
    '--cli',
    cliOf(cli),
    on ? 'on' : 'off',
    '--json'
  ]),
  skillTarget: spec('nexgen skill target NOME --cli CLI on|off --json', true, 30_000, (name: string, cli: string, on: boolean) => [
    'skill',
    'target',
    named(name, 'nome'),
    '--cli',
    cliOf(cli),
    on ? 'on' : 'off',
    '--json'
  ]),
  mcpRemove: spec('nexgen mcp remove NOME --json', true, 30_000, (name: string) => [
    'mcp',
    'remove',
    named(name, 'nome'),
    '--json'
  ]),
  mcpAdd: spec('nexgen mcp add NOME ... --json', true, 30_000, (input: McpAddSpecInput) =>
    buildMcpAddArgs(input, false)
  ),
  mcpExposure: spec('nexgen mcp exposure NOME eager|lazy --json', true, 60_000, (name: string, exposure: 'eager' | 'lazy') => [
    'mcp',
    'exposure',
    named(name, 'nome'),
    exposure,
    '--json'
  ]),
  skillAdd: spec('nexgen skill add NOME ... --json', true, 120_000, (input: SkillAddSpecInput) => buildSkillAddArgs(input, false)),
  skillRemove: spec('nexgen skill remove NOME --json', true, 30_000, (name: string) => ['skill', 'remove', named(name, 'nome'), '--json']),
  skillsApprove: spec('nexgen skills update --approve NOME --json', true, 110_000, (name: string) => [
    'skills',
    'update',
    '--approve',
    named(name, 'nome'),
    '--json'
  ]),
  mcpApprove: spec('nexgen mcp update --approve NOME --json', true, 110_000, (name: string) => [
    'mcp',
    'update',
    '--approve',
    named(name, 'nome'),
    '--json'
  ]),
  updateRun: spec('nexgen update --yes --json', true, 15 * MIN, () => ['update', '--yes', '--json'])
} as const

/** Le righe del README, nell'ordine in cui sono scritte qui. */
export const COMMAND_LINES: string[] = Object.values(COMMANDS).map((command) => command.line)
