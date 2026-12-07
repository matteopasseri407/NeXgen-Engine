// Esegue aggiunta e rimozione skill, preservando il giudizio e gli errori del motore.
import { COMMANDS, safeCli, safeName } from './commands'
import { langFromInput, pick } from './i18n'
import { parse, runEngine } from './nexgen'
import { asObject } from './readers'
import type { Engine, SkillAddInput, SkillResult } from './types'

export async function manageSkill(engine: Engine, raw: unknown, action: 'add' | 'remove', dry: boolean, allowed?: readonly string[]): Promise<SkillResult> {
  const lang = langFromInput(raw)
  const obj = asObject(raw)
  const name = safeName(obj?.name)
  const invalid = () => ({ ok: false as const, sentence: pick(lang, 'Dati della skill non validi.', 'Invalid skill details.'), remedy: pick(lang, 'Controlla nome, origine, cartella e CLI.', 'Check the name, source, folder and CLIs.') })
  if (!name || !obj) return invalid()
  let args: string[]
  try {
    if (action === 'remove') args = (dry ? COMMANDS.skillRemoveDry : COMMANDS.skillRemove).build(name)
    else {
      if (typeof obj.source !== 'string' || !Array.isArray(obj.targets) || obj.targets.length === 0 || !obj.targets.every((item) => safeCli(item, allowed))) return invalid()
      if (obj.path !== undefined && typeof obj.path !== 'string') return invalid()
      const input: SkillAddInput = { name, source: obj.source, targets: obj.targets as string[], path: obj.path as string | undefined, approve: !dry && obj.approve === true }
      args = (dry ? COMMANDS.skillAddDry : COMMANDS.skillAdd).build(input)
    }
  } catch { return invalid() }
  const run = await runEngine(engine, args, action === 'add' ? 110_000 : 30_000, undefined, lang)
  if (!run.ok) {
    let error: Record<string, unknown> | null = null
    try { error = asObject(JSON.parse(run.text ?? '')) } catch { /* Il motore non ha restituito JSON. */ }
    return { ok: false, sentence: typeof error?.error === 'string' ? error.error : run.message, remedy: typeof error?.remedy === 'string' ? error.remedy : pick(lang, 'Controlla con nexgen doctor.', 'Check with nexgen doctor.') }
  }
  const result = asObject(parse(run))
  if (!result || result.ok !== true || typeof result.changed !== 'boolean') return { ok: false, sentence: pick(lang, 'Risposta del motore non riconosciuta.', 'Unrecognized engine response.'), remedy: pick(lang, 'Controlla lo stato prima di riprovare.', 'Check the state before trying again.') }
  const waiting = result.waiting === true
  const sentence = waiting ? pick(lang, 'La skill attende approvazione.', 'The skill awaits approval.') : dry ? pick(lang, `Anteprima per ${name}.`, `Preview for ${name}.`) : pick(lang, `Operazione completata per ${name}.`, `Operation completed for ${name}.`)
  return {
    ok: true, changed: result.changed, needsSync: result.needs_sync === true || (!dry && result.changed && result.applied === false), applied: typeof result.applied === 'boolean' ? result.applied : null,
    reason: [result.reason, result.remedy].filter((x): x is string => typeof x === 'string' && x.length > 0).join(' ') || null, sentence, waiting,
    ...(typeof result.entry === 'string' ? { entry: result.entry } : {}),
    ...(typeof result.verdict === 'string' ? { verdict: result.verdict } : {}),
    reasons: Array.isArray(result.reasons) ? result.reasons.filter((x): x is string => typeof x === 'string') : [],
    ...(typeof result.plain === 'string' ? { plain: result.plain } : {})
  }
}
