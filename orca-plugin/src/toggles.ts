// Accendere o spegnere un server o una skill per una CLI. Un solo lavoro: chiedere al motore
// prima a vuoto (`--dry-run`), poi davvero, e trasformare la sua risposta in una frase. Il
// motore decide e scrive; qui non c'è nessuna regola propria.
import { cliLabel } from './clis'
import { COMMANDS, safeCli, safeName } from './commands'
import { parse, runEngine } from './nexgen'
import type { Run } from './nexgen'
import { asObject, NEEDS_FOUR, readTarget } from './readers'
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

function engineFailure(run: Extract<Run, { ok: false }>): ToggleResult {
  if (run.outdated) {
    return failed(NEEDS_FOUR, "Aggiorna il motore dal pannello Stato, poi riprova.")
  }
  return failed(
    run.message,
    'Premi Rileggi per rileggere l\'elenco. Se il problema resta, lancia nexgen doctor in un terminale.'
  )
}

export async function runToggle(engine: Engine, raw: unknown, dry: boolean, allowedClis?: readonly string[]): Promise<ToggleResult> {
  const input = readToggleInput(raw, allowedClis)
  if (!input) {
    return failed('Il nome della voce o della CLI non è valido, quindi non ho cambiato niente.', 'Premi Rileggi e riprova dalla lista.')
  }
  if (!engine.found) {
    return failed('Non trovo il comando nexgen.', 'Scrivi il percorso in Impostazioni, NeXgen, Percorso di nexgen.')
  }
  const command =
    input.kind === 'mcp'
      ? dry ? COMMANDS.mcpTargetDry : COMMANDS.mcpTarget
      : dry ? COMMANDS.skillTargetDry : COMMANDS.skillTarget
  const run = await runEngine(engine, command.build(input.name, input.cli, input.on), command.timeoutMs)
  if (!run.ok) return engineFailure(run)

  const payload = readTarget(parse<unknown>(run))
  if (!payload) {
    return failed(
      'Il motore ha risposto in un modo che il pannello non capisce.',
      'Non ho cambiato niente di cui sono sicuro: guarda con nexgen mcp plan o nexgen skill list.'
    )
  }
  return {
    ok: true,
    changed: payload.changed,
    needsSync: payload.needsSync,
    applied: payload.applied,
    reason: payload.reason,
    sentence: sentenceFor(input, payload.changed, dry)
  }
}

function sentenceFor(input: ToggleInput, changed: boolean, dry: boolean): string {
  const cli = cliLabel(input.cli)
  const skill = input.kind === 'skill'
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
