// Dati di prova per i test e per `orca plugin check`: sono la forma di una risposta vera,
// accorciata a poche voci. Non contengono percorsi personali.
import { DEFAULT_CLIS } from '../clis'
import type { Aggiornamenti, CliState, Gateway, OrcaPrep, Stato, Strumenti, ToolRow } from '../types'

export const statoOk: Stato = {
  engine: {
    found: true,
    path: 'C:\\Users\\esempio\\.local\\bin\\nexgen.cmd',
    how: 'launcher',
    tried: ['C:\\Users\\esempio\\.local\\bin\\nexgen.cmd'],
    refused: null
  },
  error: null,
  version: '3.4.0',
  host: 'workstation-demo',
  lastCycle: { at: Date.now() - 11 * 60_000, version: '3.4.0', warnings: 3 },
  doctor: {
    healthy: false,
    ok: 53,
    broken: 0,
    warnings: 13,
    undetermined: 4,
    first: {
      message: "Codex: l'hook del guardrail è registrato ma non accettato, quindi lo salta.",
      action: 'Apri Codex, lancia /hooks e accetta l\'hook del guardrail NeXgen.'
    }
  },
  alignment: {
    aligned: false,
    pending: [
      "[mcp] Alcune configurazioni delle CLI non coincidono con quello che l'elenco scriverebbe: codex."
    ],
    attention: 1
  },
  perCli: [
    { cli: 'claude', label: 'Claude', on: 2, onRequest: 24, off: 0 },
    { cli: 'codex', label: 'Codex', on: 2, onRequest: 24, off: 0 },
    { cli: 'opencode', label: 'OpenCode', on: 2, onRequest: 23, off: 1 },
    { cli: 'antigravity', label: 'Antigravity', on: 2, onRequest: 22, off: 2 },
    { cli: 'dsh', label: 'DeepSeek Harness', on: 2, onRequest: 20, off: 4 },
    { cli: 'openclaw', label: 'OpenClaw', on: 0, onRequest: 0, off: 26 }
  ]
}

export const statoAssente: Stato = {
  engine: {
    found: false,
    path: null,
    how: null,
    tried: ['C:\\Users\\esempio\\.local\\bin\\nexgen.cmd', 'C:\\Users\\esempio\\.local\\bin\\nexgen.exe'],
    refused: null
  },
  error: null,
  version: null,
  host: null,
  lastCycle: null,
  doctor: null,
  alignment: null,
  perCli: [
    { cli: 'claude', label: 'Claude', on: 0, onRequest: 0, off: 0 },
    { cli: 'codex', label: 'Codex', on: 0, onRequest: 0, off: 0 },
    { cli: 'opencode', label: 'OpenCode', on: 0, onRequest: 0, off: 0 },
    { cli: 'antigravity', label: 'Antigravity', on: 0, onRequest: 0, off: 0 },
    { cli: 'dsh', label: 'DeepSeek Harness', on: 0, onRequest: 0, off: 0 },
    { cli: 'openclaw', label: 'OpenClaw', on: 0, onRequest: 0, off: 0 }
  ]
}

export const strumentiOk: Strumenti = {
  engine: statoOk.engine,
  error: null,
  clis: [...DEFAULT_CLIS],
  rows: [
    {
      name: 'firecrawl',
      cells: { claude: 'request', codex: 'request', opencode: 'request', antigravity: 'request', dsh: 'off', openclaw: 'off' },
      note: 'serve FIRECRAWL_API_KEY',
      removable: true,
      removeReason: null
    },
    {
      name: 'playwright',
      cells: { claude: 'request', codex: 'request', opencode: 'request', antigravity: 'request', dsh: 'off', openclaw: 'off' },
      note: null,
      removable: true,
      removeReason: null
    },
    {
      name: 'vault-library',
      cells: { claude: 'on', codex: 'on', opencode: 'on', antigravity: 'on', dsh: 'on', openclaw: 'off' },
      note: null,
      removable: false,
      removeReason: 'Server del motore: non si toglie da qui.'
    }
  ],
  switches: { available: true, note: null },
  waitingKey: ['firecrawl'],
  missingKeys: [{ name: 'FIRECRAWL_API_KEY', usedBy: ['firecrawl'] }],
  trials: [],
  problems: [],
  skills: [
    {
      name: 'agent-layer-sync',
      origin: 'motore',
      mode: 'sempre',
      state: 'pronta',
      cells: { claude: 'on', codex: 'on', opencode: 'on', antigravity: 'on', dsh: 'on', openclaw: 'off' }
    },
    {
      name: 'vault-save',
      origin: 'vault',
      mode: 'a richiesta',
      state: 'pronta',
      cells: { claude: 'on', codex: 'on', opencode: 'off', antigravity: 'off', dsh: 'off', openclaw: 'off' }
    }
  ],
  skillsOutside: 0,
  checked: true
}

export const strumentiAssente: Strumenti = {
  engine: statoAssente.engine,
  error: null,
  clis: [...DEFAULT_CLIS],
  rows: [],
  switches: { available: false, note: null },
  waitingKey: [],
  missingKeys: [],
  trials: [],
  problems: [],
  skills: [],
  skillsOutside: 0,
  checked: true
}

/** Un motore di una versione che non ha ancora gli interruttori. */
export const strumentiVecchio: Strumenti = {
  ...strumentiOk,
  switches: { available: false, note: 'Gli interruttori servono NeXgen 4.0.' }
}

const everywhere = (state: CliState): ToolRow['cells'] => Object.fromEntries(DEFAULT_CLIS.map((cli) => [cli.key, state]))
const engineRow = (name: string): ToolRow => ({ name, cells: everywhere('on'), note: null, removable: false, removeReason: 'Server del motore: non si toglie da qui.' })

/** Come su una macchina vera: lazy-mcp c'è, due server stanno dietro, uno è diretto e spostabile. */
export const strumentiConGateway: Strumenti = {
  ...strumentiOk,
  rows: [
    { name: 'drive', cells: everywhere('on'), note: null, removable: true, removeReason: null },
    strumentiOk.rows[0],
    engineRow('lazy-mcp'),
    strumentiOk.rows[1],
    engineRow('vault-library')
  ],
  skills: []
}

export const gatewayDentro: Gateway = {
  ok: true,
  since: '2026-08-30',
  servers: [
    { name: 'playwright', purpose: null, calls: 12, loads: 3, lastUsed: '2026-12-05', missingEnv: [], tools: ['browser_click', 'browser_navigate'], toolsSource: 'listed', directClis: [] },
    { name: 'firecrawl', purpose: 'Legge le pagine web', calls: 0, loads: 0, lastUsed: null, missingEnv: ['FIRECRAWL_API_KEY'], tools: [], toolsSource: null, directClis: [] }
  ]
}

export const aggiornamentiNuovo: Aggiornamenti = {
  engine: {
    ok: true,
    value: {
      current: '4.0.0',
      latest: '4.1.0',
      available: true,
      notes: ['Cambiato: il pannello ora governa gli interruttori.']
    }
  },
  skills: {
    ok: true,
    value: {
      items: [
        {
          kind: 'skill',
          name: 'seo-helper',
          state: 'waiting',
          reason: "Lo script è cambiato dopo l'ultima approvazione.",
          from: 'a1b2c3d',
          to: 'e4f5a6b',
          approvable: true
        },
        { kind: 'skill', name: 'old-notes', state: 'retired', reason: null, from: '1.0.0', to: null, approvable: false }
      ],
      unchanged: 1
    }
  },
  mcp: { ok: true, value: { items: [], unchanged: 1 } }
}

export const aggiornamentiVecchio: Aggiornamenti = {
  engine: { ok: false, message: 'invalid choice', outdated: true },
  skills: { ok: false, message: 'invalid choice', outdated: true },
  mcp: { ok: false, message: 'invalid choice', outdated: true }
}

export const orcaPiano: OrcaPrep = {
  ok: true,
  steps: [
    { id: 'orca', status: 'done', who: 'person', command: 'Install Orca from https://orca.dev and open it once', note: 'Orca 1.4.248' },
    { id: 'server-secrets', status: 'not-applicable', who: 'person', command: 'nexgen doctor --json --summary', note: '' },
    { id: 'panel', status: 'todo', who: 'person', command: 'orca plugin install nexgen.panel', note: 'Orca chiede alla persona di approvarlo.' },
    { id: 'team', status: 'todo', who: 'bot', command: 'nexgen team offer --run', note: '' }
  ]
}
