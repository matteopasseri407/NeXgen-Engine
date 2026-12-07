// L'elenco di tutto quello che il plugin può far partire, in un punto solo. Ogni comando ha
// argomenti fissi, in un elenco: niente stringhe passate a una shell. I nomi che arrivano dal
// motore (server, skill, CLI) passano da `safeName` e `safeCli` prima di finire in un argomento.
// Il README del plugin riporta questo elenco riga per riga, e un test controlla che coincida.
import { DEFAULT_CLIS } from './clis'
import type { CliKey } from './types'

export const CLI_KEYS: readonly CliKey[] = DEFAULT_CLIS.map((cli) => cli.key)

const NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/
const CLI_KEY = /^[a-z0-9][a-z0-9-]{0,31}$/
/** Ogni argomento che arriva a un processo: lettere, cifre, punto, trattino, trattino basso. */
const ARGUMENT = /^[A-Za-z0-9][A-Za-z0-9._-]*$|^--[a-z][a-z-]*$/
const ENGINE_FILES = ['nexgen', 'nexgen.cmd', 'nexgen.exe', 'nexgen.bat']
/** Caratteri che cmd.exe leggerebbe come comandi: un percorso che li contiene non si usa. */
const SHELL_CHARS = /["%^&|<>!\r\n`$;]/

/** Un nome di server o di skill arrivato dal motore, oppure null se non è sicuro da usare. */
export function safeName(value: unknown): string | null {
  return typeof value === 'string' && NAME.test(value) ? value : null
}

export function safeCli(value: unknown, allowed?: readonly string[]): CliKey | null {
  if (typeof value !== 'string' || !CLI_KEY.test(value)) return null
  if (allowed && !allowed.includes(value)) return null
  return value
}

/** Vero quando ogni argomento è fatto solo di caratteri innocui. */
export function argumentsAreSafe(args: readonly string[]): boolean {
  return args.every((arg) => ARGUMENT.test(arg))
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

const MIN = 60_000

export const COMMANDS = {
  // Letture: non cambiano niente.
  info: spec('nexgen info --json', false, 25_000, () => ['info', '--json']),
  doctor: spec('nexgen doctor --json --summary', false, 25_000, () => ['doctor', '--json', '--summary']),
  plan: spec('nexgen plan --json', false, 15_000, () => ['plan', '--json']),
  mcpPlan: spec('nexgen mcp plan --json', false, 20_000, () => ['mcp', 'plan', '--json']),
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
  orcaPlan: spec('nexgen orca plan --json', false, 20_000, () => ['orca', 'plan', '--json']),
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
