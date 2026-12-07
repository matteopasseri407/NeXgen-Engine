// Gli aggiornamenti: il motore, e le skill e i server di terzi. Un solo lavoro: chiedere al
// motore, trasformare la risposta in frasi. Cosa aggiornare lo decide il motore; "approva" è
// il suo comando, non una regola di qui.
import { COMMANDS, safeName } from './commands'
import { parse, runEngine } from './nexgen'
import type { Run } from './nexgen'
import {
  asObject,
  readThirdApproval,
  readThirdParty,
  readThirdShow,
  readUpdateCheck,
  readUpdateReport,
  readUpdateStep
} from './readers'
import type {
  Aggiornamenti,
  Checked,
  Engine,
  ThirdInput,
  ThirdResult,
  UpdateRun,
  UpdateStep
} from './types'

const NOT_UNDERSTOOD = 'Il motore ha risposto in un modo che il pannello non capisce.'

async function check<T>(
  engine: Engine,
  command: { build: () => string[]; timeoutMs: number },
  read: (json: unknown) => T | null
): Promise<Checked<T>> {
  const run = await runEngine(engine, command.build(), command.timeoutMs)
  if (!run.ok) return { ok: false, message: run.message, outdated: run.outdated }
  const value = read(parse<unknown>(run))
  return value === null ? { ok: false, message: NOT_UNDERSTOOD, outdated: false } : { ok: true, value }
}

/** Le tre domande al motore, insieme: una che fallisce non ferma le altre. */
export async function loadAggiornamenti(engine: Engine): Promise<Aggiornamenti> {
  const [motore, skills, mcp] = await Promise.all([
    check(engine, COMMANDS.updateCheck, readUpdateCheck),
    check(engine, COMMANDS.skillsCheck, (json) => readThirdParty(json, 'skill')),
    check(engine, COMMANDS.mcpCheck, (json) => readThirdParty(json, 'mcp'))
  ])
  return { engine: motore, skills, mcp }
}

function failed(run: Extract<Run, { ok: false }>, fallback: string): { sentence: string; remedy: string } {
  return {
    sentence: run.outdated ? 'Questo NeXgen è troppo vecchio per farlo da qui.' : run.message,
    remedy: run.outdated ? fallback : 'Riprova tra poco. Se non cambia, lancia nexgen doctor in un terminale.'
  }
}

/**
 * `update --yes --json`: le righe di avanzamento del motore ("3/6 ...", su stderr) diventano passi
 * mostrati subito attraverso `onStep`. Alla fine stdout porta un solo oggetto: da lì la frase.
 */
export async function runEngineUpdate(engine: Engine, onStep: (step: UpdateStep) => void): Promise<UpdateRun> {
  const command = COMMANDS.updateRun
  const run = await runEngine(engine, command.build(), command.timeoutMs, (line) => {
    const step = readUpdateStep(line)
    if (step) onStep(step)
  })
  const report = readUpdateReport(run.text ?? '')
  if (!run.ok) {
    const error = report?.error
    const sentence = error ? error.message : failed(run, '').sentence
    return {
      ok: false,
      sentence: report?.rolledBack ? `${sentence} Il motore è tornato com'era.` : sentence,
      remedy: error?.remedy || failed(run, 'Aggiornalo a mano: lancia nexgen update in un terminale.').remedy,
      steps: report?.steps ?? []
    }
  }
  const steps = report?.steps ?? []
  if (report?.updated) return { ok: true, sentence: `Il motore è aggiornato alla versione ${report.to ?? 'nuova'}.`, steps }
  return { ok: true, sentence: "Il motore era già all'ultima versione.", steps }
}

/** Legge l'input di una voce di terzi: il pannello non è fidato. */
export function readThirdInput(raw: unknown): ThirdInput | null {
  const obj = asObject(raw)
  const name = safeName(obj?.name)
  if (!obj || !name || (obj.kind !== 'skill' && obj.kind !== 'mcp')) return null
  return { kind: obj.kind, name }
}

/** "Vedi cosa cambia" e "Approva": lo stesso schema, due comandi, tutti e due con --json. */
export async function runThird(engine: Engine, raw: unknown, action: 'show' | 'approve'): Promise<ThirdResult> {
  const input = readThirdInput(raw)
  if (!input) {
    return { ok: false, sentence: 'Il nome della voce non è valido, quindi non ho fatto niente.', remedy: 'Premi Rileggi e riprova dalla lista.' }
  }
  const command =
    input.kind === 'skill'
      ? action === 'show' ? COMMANDS.skillsShow : COMMANDS.skillsApprove
      : action === 'show' ? COMMANDS.mcpShow : COMMANDS.mcpApprove
  const run = await runEngine(engine, command.build(input.name), command.timeoutMs)
  if (!run.ok) {
    return { ok: false, ...failed(run, 'Aggiorna il motore dal pannello Stato, poi riprova.') }
  }
  const json = parse<unknown>(run)
  if (action === 'show') {
    const shown = readThirdShow(json)
    return shown === null ? { ok: false, sentence: NOT_UNDERSTOOD, remedy: 'Premi Rileggi e riprova.' } : { ok: true, text: shown }
  }
  const done = readThirdApproval(json, input.name)
  if (done === null) return { ok: false, sentence: NOT_UNDERSTOOD, remedy: 'Premi Rileggi e controlla lo stato della voce.' }
  return done.ok
    ? { ok: true, text: '' }
    : { ok: false, sentence: done.message, remedy: 'Premi Rileggi: se la voce è ancora in attesa, guarda cosa cambia e riprova.' }
}
