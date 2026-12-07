// La preparazione di Orca: legge `nexgen orca plan --json` e basta.
import { COMMANDS } from './commands'
import { pick } from './i18n'
import type { Lang } from './i18n'
import { parse, runEngine } from './nexgen'
import { readOrcaPlan } from './readers'
import type { Engine, OrcaPrep } from './types'

export async function loadOrcaPrep(engine: Engine, lang: Lang = 'it'): Promise<OrcaPrep> {
  const run = await runEngine(engine, COMMANDS.orcaPlan.build(), COMMANDS.orcaPlan.timeoutMs, undefined, lang)
  if (!run.ok) return { ok: false, message: run.message, outdated: run.outdated }
  const steps = readOrcaPlan(parse<unknown>(run))
  if (steps === null) {
    return {
      ok: false,
      message: pick(lang, 'Il motore ha risposto in un modo che il pannello non capisce.', 'The engine returned a reply the panel does not understand.'),
      outdated: false
    }
  }
  return { ok: true, steps }
}
