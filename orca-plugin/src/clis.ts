import type { CliKey } from './types'

/** Le CLI che il motore serve, nell'ordine in cui il proprietario le nomina: l'unico elenco del pannello. */
export const CLIS: readonly { key: CliKey; label: string }[] = [
  { key: 'claude', label: 'Claude' },
  { key: 'codex', label: 'Codex' },
  { key: 'opencode', label: 'OpenCode' },
  { key: 'antigravity', label: 'Antigravity' },
  { key: 'dsh', label: 'DeepSeek Harness' },
  { key: 'openclaw', label: 'OpenClaw' }
]
