// Gli aggiornamenti: il motore, e le skill e i server di terzi.
import { COMMANDS, safeName } from './commands'
import { langFromInput, pick } from './i18n'
import type { Lang } from './i18n'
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

function notUnderstood(lang: Lang): string {
  return pick(lang, 'Il motore ha risposto in un modo che il pannello non capisce.', 'The engine returned a reply the panel does not understand.')
}

async function check<T>(
  engine: Engine,
  command: { build: () => string[]; timeoutMs: number },
  read: (json: unknown) => T | null,
  lang: Lang
): Promise<Checked<T>> {
  const run = await runEngine(engine, command.build(), command.timeoutMs, undefined, lang)
  if (!run.ok) return { ok: false, message: run.message, outdated: run.outdated }
  const value = read(parse<unknown>(run))
  return value === null ? { ok: false, message: notUnderstood(lang), outdated: false } : { ok: true, value }
}

/** Le tre domande al motore, insieme: una che fallisce non ferma le altre. */
export async function loadAggiornamenti(engine: Engine, lang: Lang = 'it'): Promise<Aggiornamenti> {
  const [motore, skills, mcp] = await Promise.all([
    check(engine, COMMANDS.updateCheck, readUpdateCheck, lang),
    check(engine, COMMANDS.skillsCheck, (json) => readThirdParty(json, 'skill'), lang),
    check(engine, COMMANDS.mcpCheck, (json) => readThirdParty(json, 'mcp'), lang)
  ])
  return { engine: motore, skills, mcp }
}

function failed(run: Extract<Run, { ok: false }>, fallback: string, lang: Lang): { sentence: string; remedy: string } {
  return {
    sentence: run.outdated
      ? pick(lang, 'Questo NeXgen è troppo vecchio per farlo da qui.', 'This NeXgen version is too old to do this here.')
      : run.message,
    remedy: run.outdated
      ? fallback
      : pick(lang, 'Riprova tra poco. Se non cambia, lancia nexgen doctor in un terminale.', 'Try again shortly. If it stays, run nexgen doctor in a terminal.')
  }
}

export async function runEngineUpdate(engine: Engine, onStep: (step: UpdateStep) => void, lang: Lang = 'it'): Promise<UpdateRun> {
  const command = COMMANDS.updateRun
  const run = await runEngine(
    engine,
    command.build(),
    command.timeoutMs,
    (line) => {
      const step = readUpdateStep(line)
      if (step) onStep(step)
    },
    lang
  )
  const report = readUpdateReport(run.text ?? '', lang)
  if (!run.ok) {
    const error = report?.error
    const sentence = error ? error.message : failed(run, '', lang).sentence
    return {
      ok: false,
      sentence: report?.rolledBack
        ? `${sentence} ${pick(lang, "Il motore è tornato com'era.", 'The engine was rolled back.')}`
        : sentence,
      remedy: error?.remedy || failed(run, pick(lang, 'Aggiornalo a mano: lancia nexgen update in un terminale.', 'Update manually: run nexgen update in a terminal.'), lang).remedy,
      steps: report?.steps ?? []
    }
  }
  const steps = report?.steps ?? []
  if (report?.updated) {
    return {
      ok: true,
      sentence: pick(lang, `Il motore è aggiornato alla versione ${report.to ?? 'nuova'}.`, `The engine is updated to version ${report.to ?? 'latest'}.`),
      steps
    }
  }
  return {
    ok: true,
    sentence: pick(lang, "Il motore era già all'ultima versione.", 'The engine is already at the latest version.'),
    steps
  }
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
  const lang = langFromInput(raw)
  const input = readThirdInput(raw)
  if (!input) {
    return {
      ok: false,
      sentence: pick(lang, 'Il nome della voce non è valido, quindi non ho fatto niente.', 'The item name is invalid, so nothing changed.'),
      remedy: pick(lang, 'Premi Rileggi e riprova dalla lista.', 'Press Refresh and try again from the list.')
    }
  }
  const command =
    input.kind === 'skill'
      ? action === 'show' ? COMMANDS.skillsShow : COMMANDS.skillsApprove
      : action === 'show' ? COMMANDS.mcpShow : COMMANDS.mcpApprove
  const run = await runEngine(engine, command.build(input.name), command.timeoutMs, undefined, lang)
  if (!run.ok) {
    return {
      ok: false,
      ...failed(run, pick(lang, 'Aggiorna il motore dal pannello Stato, poi riprova.', 'Update the engine from the Status panel, then try again.'), lang)
    }
  }
  const json = parse<unknown>(run)
  if (action === 'show') {
    const shown = readThirdShow(json, lang)
    return shown === null
      ? { ok: false, sentence: notUnderstood(lang), remedy: pick(lang, 'Premi Rileggi e riprova.', 'Press Refresh and try again.') }
      : { ok: true, text: shown }
  }
  const done = readThirdApproval(json, input.name, lang)
  if (done === null) {
    return { ok: false, sentence: notUnderstood(lang), remedy: pick(lang, 'Premi Rileggi e controlla lo stato della voce.', 'Press Refresh and check the item status.') }
  }
  return done.ok
    ? { ok: true, text: '' }
    : {
        ok: false,
        sentence: done.message,
        remedy: pick(lang, 'Premi Rileggi: se la voce è ancora in attesa, guarda cosa cambia e riprova.', 'Press Refresh: if the item is still waiting, inspect changes and try again.')
      }
}
