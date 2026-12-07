// Aggiunta e rimozione dei server MCP dal pannello. Il worker valida ogni nome prima
// di costruire il comando e legge solo l'esito JSON del motore.
import { COMMANDS, safeName } from './commands'
import { parse, runEngine } from './nexgen'
import type { Run } from './nexgen'
import { asObject, NEEDS_FOUR, readManifestChange } from './readers'
import type { Engine, RemoveResult } from './types'

function failed(sentence: string, remedy: string): RemoveResult {
  return { ok: false, sentence, remedy }
}

function engineFailure(run: Extract<Run, { ok: false }>): RemoveResult {
  if (run.outdated) {
    return failed(NEEDS_FOUR, 'Aggiorna il motore dal pannello Stato, poi riprova.')
  }
  return failed(
    run.message,
    "Premi Rileggi per rileggere l'elenco. Se il problema resta, lancia nexgen doctor in un terminale."
  )
}

export async function runMcpRemove(engine: Engine, raw: unknown, dry: boolean): Promise<RemoveResult> {
  const obj = asObject(raw)
  const name = safeName(obj?.name)
  if (!name) {
    return failed('Il nome del server non è valido, quindi non ho cambiato niente.', 'Premi Rileggi e riprova dalla lista.')
  }
  if (!engine.found) {
    return failed('Non trovo il comando nexgen.', 'Scrivi il percorso in Impostazioni, NeXgen, Percorso di nexgen.')
  }
  const command = dry ? COMMANDS.mcpRemoveDry : COMMANDS.mcpRemove
  const run = await runEngine(engine, command.build(name), command.timeoutMs)
  if (!run.ok) return engineFailure(run)

  const payload = readManifestChange(parse<unknown>(run))
  if (!payload) {
    return failed(
      'Il motore ha risposto in un modo che il pannello non capisce.',
      'Non ho cambiato niente di cui sono sicuro: guarda con nexgen mcp plan.'
    )
  }
  const sentence = dry
    ? `Il server ${name} verrà tolto dall'elenco del motore.`
    : `Fatto: il server ${name} è stato tolto.`
  return {
    ok: true,
    changed: payload.changed,
    needsSync: payload.needsSync,
    applied: payload.applied,
    reason: payload.reason,
    sentence
  }
}
