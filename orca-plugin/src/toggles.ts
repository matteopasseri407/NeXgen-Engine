// Accendere o spegnere un server o una skill per una CLI.
import { cliLabel } from './clis'
import { COMMANDS, safeCli, safeName } from './commands'
import { langFromInput, needsFour, pick } from './i18n'
import type { Lang } from './i18n'
import { parse, runEngine } from './nexgen'
import type { Run } from './nexgen'
import { asObject, readTarget } from './readers'
import type { Engine, ToggleInput, ToggleResult } from './types'

/** Controlla quello che arriva dal pannello: il pannello è solo un'interfaccia, non si fida. */
export function readToggleInput(raw: unknown, allowedClis?: readonly string[]): ToggleInput | null {
  const obj = asObject(raw)
  if (!obj) return null
  const name = safeName(obj.name)
  const cli = safeCli(obj.cli, allowedClis)
  if (!name || !cli || typeof obj.on !== 'boolean') return null
  if (obj.kind !== 'mcp' && obj.kind !== 'skill') return null
  return { kind: obj.kind, name, cli, on: obj.on }
}

function failed(sentence: string, remedy: string): ToggleResult {
  return { ok: false, sentence, remedy }
}

function engineFailure(run: Extract<Run, { ok: false }>, lang: Lang): ToggleResult {
  if (run.outdated) {
    return failed(
      needsFour(lang),
      pick(lang, 'Aggiorna il motore dal pannello Stato, poi riprova.', 'Update the engine from the Status panel, then try again.')
    )
  }
  return failed(
    run.message,
    pick(
      lang,
      "Premi Rileggi per rileggere l'elenco. Se il problema resta, lancia nexgen doctor in un terminale.",
      'Press Refresh to reload the list. If the problem stays, run nexgen doctor in a terminal.'
    )
  )
}

export async function runToggle(engine: Engine, raw: unknown, dry: boolean, allowedClis?: readonly string[]): Promise<ToggleResult> {
  const lang = langFromInput(raw)
  const input = readToggleInput(raw, allowedClis)
  if (!input) {
    return failed(
      pick(lang, 'Il nome della voce o della CLI non è valido, quindi non ho cambiato niente.', 'The item or CLI name is invalid, so nothing changed.'),
      pick(lang, 'Premi Rileggi e riprova dalla lista.', 'Press Refresh and try again from the list.')
    )
  }
  if (!engine.found) {
    return failed(
      pick(lang, 'Non trovo il comando nexgen.', 'Cannot find the nexgen command.'),
      pick(lang, 'Scrivi il percorso in Impostazioni, NeXgen, Percorso di nexgen.', 'Set the path in Settings, NeXgen, nexgen path.')
    )
  }
  const command =
    input.kind === 'mcp'
      ? dry ? COMMANDS.mcpTargetDry : COMMANDS.mcpTarget
      : dry ? COMMANDS.skillTargetDry : COMMANDS.skillTarget
  const run = await runEngine(engine, command.build(input.name, input.cli, input.on), command.timeoutMs, undefined, lang)
  if (!run.ok) return engineFailure(run, lang)

  const payload = readTarget(parse<unknown>(run))
  if (!payload) {
    return failed(
      pick(lang, 'Il motore ha risposto in un modo che il pannello non capisce.', 'The engine returned a reply the panel does not understand.'),
      pick(lang, 'Non ho cambiato niente di cui sono sicuro: guarda con nexgen mcp plan o nexgen skill list.', 'Check with nexgen mcp plan or nexgen skill list.')
    )
  }
  return {
    ok: true,
    changed: payload.changed,
    needsSync: payload.needsSync,
    applied: payload.applied,
    reason: payload.reason,
    sentence: sentenceFor(input, payload.changed, dry, lang)
  }
}

function sentenceFor(input: ToggleInput, changed: boolean, dry: boolean, lang: Lang): string {
  const cli = cliLabel(input.cli)
  const skill = input.kind === 'skill'
  if (lang === 'en') {
    const noun = skill ? 'skill' : 'server'
    const state = input.on ? 'on' : 'off'
    if (!changed) return `The ${noun} ${input.name} is already ${state} for ${cli}: nothing changes.`
    if (dry) return `${cli} will turn ${state} the ${noun} ${input.name}. Other CLIs stay unchanged.`
    return `Done: the ${noun} ${input.name} is now ${state} for ${cli}.`
  }
  const thing = skill ? 'la skill' : 'il server'
  const state = input.on ? (skill ? 'accesa' : 'acceso') : skill ? 'spenta' : 'spento'
  if (!changed) {
    return `${skill ? 'La skill' : 'Il server'} ${input.name} è già ${state} per ${cli}: non cambia niente.`
  }
  if (dry) {
    const verb = input.on ? 'accenderà' : 'spegnerà'
    return `${cli} ${verb} ${thing} ${input.name}. Le altre CLI restano come sono.`
  }
  return `Fatto: ${thing} ${input.name} ora è ${state} per ${cli}.`
}
