import type { CliInfo } from './types'

/** Le CLI che il motore serve, usate solo se il motore non manda `per_cli`. */
export const DEFAULT_CLIS: readonly CliInfo[] = [
  { key: 'claude', label: 'Claude' },
  { key: 'codex', label: 'Codex' },
  { key: 'opencode', label: 'OpenCode' },
  { key: 'antigravity', label: 'Antigravity' },
  { key: 'dsh', label: 'DeepSeek Harness' },
  { key: 'openclaw', label: 'OpenClaw' }
]

/** Compatibilità per i moduli che leggono ancora `CLIS`. */
export const CLIS = DEFAULT_CLIS

const KNOWN_LABELS: Record<string, string> = {
  claude: 'Claude',
  codex: 'Codex',
  opencode: 'OpenCode',
  antigravity: 'Antigravity',
  openclaw: 'OpenClaw',
  dsh: 'DeepSeek Harness',
  'claude-desktop': 'Claude Desktop'
}

const SAFE_CLI_KEY = /^[a-z0-9][a-z0-9-]{0,31}$/

export function cliLabel(key: string): string {
  const known = KNOWN_LABELS[key]
  if (known) return known
  return key
    .split(/[-_]+/)
    .filter(Boolean)
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

/** Estrae l'elenco delle CLI dal campo `per_cli` di `nexgen plan --json`, con ripiego su DEFAULT_CLIS. */
export function clisFromPlan(perCli: unknown): CliInfo[] {
  if (typeof perCli !== 'object' || perCli === null || Array.isArray(perCli)) {
    return [...DEFAULT_CLIS]
  }
  const keys = Object.keys(perCli).filter((key) => SAFE_CLI_KEY.test(key))
  return keys.map((key) => ({ key, label: cliLabel(key) }))
}
