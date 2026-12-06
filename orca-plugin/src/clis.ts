import type { CliKey } from './types'

/** Le quattro CLI, nell'ordine in cui il proprietario le nomina. */
export const CLIS: readonly { key: CliKey; label: string }[] = [
  { key: 'claude', label: 'Claude' },
  { key: 'codex', label: 'Codex' },
  { key: 'opencode', label: 'OpenCode' },
  { key: 'antigravity', label: 'Antigravity' }
]
