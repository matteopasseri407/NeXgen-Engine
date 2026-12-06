// La preparazione di Orca: legge `nexgen orca plan --json` e basta. Il piano lo scrive il
// motore; da qui non si crea né si cambia niente.
import { COMMANDS } from './commands'
import { parse, runEngine } from './nexgen'
import { readOrcaPlan } from './readers'
import type { Engine, OrcaPrep } from './types'

export async function loadOrcaPrep(engine: Engine): Promise<OrcaPrep> {
  const run = await runEngine(engine, COMMANDS.orcaPlan.build(), COMMANDS.orcaPlan.timeoutMs)
  if (!run.ok) return { ok: false, message: run.message, outdated: run.outdated }
  const steps = readOrcaPlan(parse<unknown>(run))
  if (steps === null) {
    return { ok: false, message: 'Il motore ha risposto in un modo che il pannello non capisce.', outdated: false }
  }
  return { ok: true, steps }
}
