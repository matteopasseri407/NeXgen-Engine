// Le forme che il worker manda ai pannelli. Stanno qui, in un file solo, perché le leggono
// protocol.ts (il patto), il worker, i lettori del motore e i due pannelli.

/** Chiave di una CLI servita dal motore (letta da `plan --json`). */
export type CliKey = string

export type CliInfo = { key: CliKey; label: string }

/** Cosa vede una CLI di una voce: la carica, la chiede quando serve, oppure non la prevede. */
export type CliState = 'on' | 'request' | 'off'

/** Dove il worker ha cercato `nexgen`, e quale ha preso. */
export type Engine = {
  found: boolean
  path: string | null
  /** Come è stato scelto: impostazione, launcher, PATH. */
  how: string | null
  /** Ogni percorso provato, in ordine. Serve a dire cosa fare quando non si trova. */
  tried: string[]
  /** Perché il percorso scritto in Impostazioni non è stato usato, se non è un file `nexgen`. */
  refused: string | null
}

/** Un giro di guardia completato: è l'ultimo momento in cui la macchina è stata allineata. */
export type LastCycle = { at: number; version: string; warnings: number }

export type DoctorLine = {
  healthy: boolean
  ok: number
  broken: number
  warnings: number
  undetermined: number
  /** Il primo guasto, o il primo avviso: cosa dice e cosa fare. */
  first: { message: string; action: string } | null
}

export type Alignment = {
  aligned: boolean
  /** Le righe con cui il motore descrive cosa rifarebbe, nella sua lingua. */
  pending: string[]
  attention: number
}

/** Quanti connettori vede una CLI, secondo il motore. */
export type CliCounts = { cli: CliKey; label: string; on: number; onRequest: number; off: number }

/** La risposta del pannello "Stato". */
export type Stato = {
  engine: Engine
  /** Una riga sola quando il motore c'è ma un comando non ha risposto. */
  /** Il motore c'è ma è più vecchio del pannello: non conosce la lettura di apertura. */
  outdated?: boolean
  /** Falso quando `info` non ha risposto: allora le liste non si mostrano. */
  loaded?: boolean
  error: string | null
  version: string | null
  host: string | null
  lastCycle: LastCycle | null
  doctor: DoctorLine | null
  alignment: Alignment | null
  perCli: CliCounts[]
}

/** Una riga dell'elenco strumenti: un server, una volta sola, con le CLI in colonna. */
export type ToolRow = {
  name: string
  cells: Record<CliKey, CliState>
  /** Per esempio "serve FIRECRAWL_API_KEY", oppure "in prova". */
  note: string | null
  /** Vero se si può togliere dal pannello (`nexgen mcp remove`); falso per i server del motore o in prova. */
  removable: boolean
  /** Motivo mostrato quando `removable` è falso. */
  removeReason: string | null
}

/** Una riga dell'elenco skill. */
export type SkillRow = {
  name: string
  origin: string
  engineOwned?: boolean
  mode: string
  state: string
  /** Cosa vede ogni CLI della skill; null quando il motore non lo dice. */
  cells: Record<CliKey, CliState> | null
}

/** Se gli interruttori si possono usare con il motore che c'è su questa macchina. */
export type Switches = { available: boolean; note: string | null }

/** Una chiave d'ambiente richiesta da uno o più server MCP e mancante su questa macchina (solo nome). */
export type MissingKey = { name: string; usedBy: string[] }

/** La risposta del pannello "Strumenti e skill". */
export type Strumenti = {
  engine: Engine
  /** Il motore c'è ma è più vecchio del pannello: non conosce la lettura di apertura. */
  outdated?: boolean
  /** Falso quando `info` non ha risposto: allora le liste non si mostrano. */
  loaded?: boolean
  error: string | null
  clis: CliInfo[]
  rows: ToolRow[]
  switches: Switches
  /** Le voci che aspettano una variabile d'ambiente per accendersi. */
  waitingKey: string[]
  /** Chiavi mancanti lette da `nexgen secret status --json` (solo nomi). */
  missingKeys: MissingKey[]
  /** Le voci in prova su questa macchina, con quanto resta. */
  trials: string[]
  /** Quello che il motore dice di non riuscire a incastrare. */
  problems: string[]
  skills: SkillRow[]
  skillsOutside: number
  /** Vero dopo che la persona ha chiesto chiavi mancanti e prove (`mcp plan`, `secret status`). */
  checked: boolean
}

/** Un server dietro lazy-mcp, come lo dice `mcp plan --inside --json`: solo nomi, mai valori. */
export type GatewayServer = {
  name: string
  purpose: string | null
  /** null quando su questa macchina non c'è un registro: l'uso non si sa. */
  calls: number | null
  loads: number | null
  lastUsed: string | null
  missingEnv: string[]
  tools: string[]
  /** `listed`: l'elenco letto dal gateway. `used`: solo quelli già caricati o chiamati. */
  toolsSource: 'listed' | 'used' | null
  directClis: string[]
}

export type Gateway = { ok: true; since: string | null; servers: GatewayServer[] } | { ok: false; message: string }

/** Cosa il pannello chiede per spostare un server tra il gateway e il montaggio diretto. */
export type ExposureInput = { name: string; exposure: 'eager' | 'lazy' }

/** Cosa il pannello chiede per accendere o spegnere una voce per una CLI. */
export type ToggleInput = { kind: 'mcp' | 'skill'; name: string; cli: CliKey; on: boolean }

/** Cosa il pannello chiede per togliere un server MCP. */
export type RemoveInput = { name: string }

/** Cosa il pannello chiede per aggiungere un server MCP. Mai un valore segreto, solo nomi di variabili. */
export type McpAddInput = {
  name: string
  transport: 'command' | 'url'
  command?: string
  args?: string
  url?: string
  authEnv?: string
  targets: CliKey[]
  eager?: boolean
}

/**
 * La risposta a una prova o a un'esecuzione. `sentence` è una frase già pronta da mostrare;
 * quando va male c'è anche il rimedio.
 */
export type ToggleResult =
  | { ok: true; changed: boolean; sentence: string; needsSync: boolean; applied: boolean | null; reason: string | null }
  | { ok: false; sentence: string; remedy: string }

export type RemoveResult = ToggleResult

export type SkillAddInput = { name: string; source: string; targets: CliKey[]; path?: string; approve?: boolean }
export type SkillResult = RemoveResult & { waiting?: boolean; entry?: string; verdict?: string; reasons?: string[]; plain?: string }

/**
 * Quello che `mcp target` e `skill target` stampano con --json (scritto dal motore, ramo
 * interruttori). Il lettore in readers.ts accetta anche una risposta a cui manca qualcosa.
 */
export type TargetPayload = {
  name: string
  cli: string
  before: boolean | null
  after: boolean | null
  changed: boolean
  needsSync: boolean
  /** Il motore ha già allineato la CLI (vero), o non ancora (falso, con `reason`); null se non lo dice. */
  applied: boolean | null
  reason: string | null
}

// --- Aggiornamenti ---------------------------------------------------------------------
// Le forme vere, scritte dal motore: `update --check --json` e `update --yes --json` (un solo
// oggetto, test_nexgen_update_json.py), `skills|mcp update --check --json` (il riepilogo di
// thirdparty_summary.py), `--show --json` (thirdparty_show.py) e `--approve --json` (lo stesso
// riepilogo). I lettori in readers.ts le leggono come sono: se il motore le cambia, si cambia
// quel file e questi tipi.

/** Il motore: la versione che c'è e, se c'è, quella nuova. */
export type EngineUpdate = {
  current: string | null
  latest: string | null
  available: boolean
  /** Le righe del registro delle modifiche che il motore manda con il controllo (al massimo otto). */
  notes: string[]
}

/**
 * `ready`: il motore la sposta da solo (o con `update`). `waiting`: aspetta il sì di una persona.
 * `retired`: l'autore ha ritirato questa versione.
 */
export type ThirdState = 'ready' | 'waiting' | 'retired'

/** Una skill o un server di terzi che richiede attenzione o che si sposterà. */
export type ThirdItem = {
  kind: 'skill' | 'mcp'
  name: string
  state: ThirdState
  /** Il motivo scritto dal motore, per esempio perché aspetta. */
  reason: string | null
  from: string | null
  to: string | null
  /** Se un sì della persona basta a spostarla (`--approve`). */
  approvable: boolean
}

/** Il controllo di una famiglia: le voci da guardare e quante sono già all'ultima versione. */
export type ThirdCheck = { items: ThirdItem[]; unchanged: number }

/** Il risultato di un controllo che può fallire da solo, senza fermare gli altri. */
export type Checked<T> = { ok: true; value: T } | { ok: false; message: string; outdated: boolean }

/** La risposta della sezione "Aggiornamenti". */
export type Aggiornamenti = {
  engine: Checked<EngineUpdate>
  skills: Checked<ThirdCheck>
  mcp: Checked<ThirdCheck>
}

/** Un passo dell'aggiornamento del motore, mentre avanza. */
export type UpdateStep = { label: string; status: 'running' | 'ok' | 'failed' }

/** La risposta al clic su "Aggiorna": l'aggiornamento parte in secondo piano e dura più di una richiesta. */
export type UpdateStart = { ok: true } | { ok: false; sentence: string; remedy: string }

export type UpdateRun =
  | { ok: true; sentence: string; steps: UpdateStep[] }
  | { ok: false; sentence: string; remedy: string; steps: UpdateStep[] }

/** Cosa si chiede a proposito di una voce di terzi. */
export type ThirdInput = { kind: 'skill' | 'mcp'; name: string }

/** Il testo di "cosa cambia", oppure l'esito di "approva". */
export type ThirdResult =
  | { ok: true; text: string }
  | { ok: false; sentence: string; remedy: string }

// --- Preparazione di Orca ------------------------------------------------------------

/** Un passo di `nexgen orca plan --json`. */
export type OrcaStep = {
  id: string
  status: 'done' | 'todo' | 'not-applicable'
  who: 'bot' | 'person'
  command: string
  note: string
}

export type OrcaPrep =
  | { ok: true; steps: OrcaStep[] }
  | { ok: false; message: string; outdated: boolean }
