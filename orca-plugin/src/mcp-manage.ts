// Aggiunta e rimozione dei server MCP dal pannello. Il worker valida ogni nome, indirizzo
// e argomento prima di costruire il comando e legge solo l'esito JSON del motore.
import { cliLabel } from './clis'
import { COMMANDS, safeCli, safeEnvName, safeHttpUrl, safeName, safeToken } from './commands'
import type { McpAddSpecInput } from './commands'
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

function readAddInput(
  raw: unknown,
  allowedClis?: readonly string[]
): { ok: true; value: McpAddSpecInput } | { ok: false; error: RemoveResult } {
  const obj = asObject(raw)
  const name = safeName(obj?.name?.toString().trim())
  if (!obj || !name) {
    return {
      ok: false,
      error: failed('Il nome del server non è valido (usa lettere, cifre, punto, trattino o trattino basso).', 'Correggi il nome e riprova.')
    }
  }
  const transport = obj.transport === 'url' ? 'url' : obj.transport === 'command' ? 'command' : null
  if (!transport) {
    return { ok: false, error: failed('Scegli Comando oppure Indirizzo HTTP.', 'Correggi il modulo e riprova.') }
  }
  const rawTargets = Array.isArray(obj.targets) ? obj.targets : []
  const targets = rawTargets.map((item) => safeCli(item, allowedClis)).filter((item): item is string => item !== null)
  if (targets.length === 0 || targets.length !== rawTargets.length) {
    return { ok: false, error: failed('Seleziona almeno una CLI valida.', 'Controlla le CLI scelte e riprova.') }
  }
  const rawAuthEnv = typeof obj.authEnv === 'string' ? obj.authEnv.trim() : ''
  let authEnv: string | undefined
  if (rawAuthEnv) {
    const cleanEnv = safeEnvName(rawAuthEnv)
    if (!cleanEnv) {
      return {
        ok: false,
        error: failed(
          'Il campo chiave accetta solo il nome della variabile (es. FIRECRAWL_API_KEY), mai il valore segreto.',
          'Scrivi il nome della variabile; il valore si inserisce poi con nexgen-secrets set alla tastiera.'
        )
      }
    }
    authEnv = cleanEnv
  }
  const eager = obj.eager === true
  if (transport === 'url') {
    const url = safeHttpUrl(typeof obj.url === 'string' ? obj.url.trim() : '')
    if (!url) {
      return {
        ok: false,
        error: failed('Indirizzo HTTP non valido (serve http:// o https://, senza spazi o caratteri speciali).', 'Controlla l’indirizzo e riprova.')
      }
    }
    return { ok: true, value: { name, transport, url, authEnv, targets, eager } }
  }
  const command = safeToken(typeof obj.command === 'string' ? obj.command.trim() : '')
  if (!command) {
    return {
      ok: false,
      error: failed('Comando non valido (es. npx o uvx, senza spazi nel nome del programma).', 'Correggi il comando e riprova.')
    }
  }
  const rawArgs = typeof obj.args === 'string' ? obj.args.trim() : ''
  const parts = rawArgs ? rawArgs.split(/\s+/).filter(Boolean) : []
  const args: string[] = []
  for (const part of parts) {
    const clean = safeToken(part)
    if (!clean) {
      return {
        ok: false,
        error: failed(`Argomento non accettato dal controllo di sicurezza: ${part}`, 'Togli caratteri speciali o virgolette dagli argomenti.')
      }
    }
    args.push(clean)
  }
  return { ok: true, value: { name, transport, command, args, authEnv, targets, eager } }
}

export async function runMcpAdd(
  engine: Engine,
  raw: unknown,
  dry: boolean,
  allowedClis?: readonly string[]
): Promise<RemoveResult> {
  const parsed = readAddInput(raw, allowedClis)
  if (!parsed.ok) return parsed.error
  if (!engine.found) {
    return failed('Non trovo il comando nexgen.', 'Scrivi il percorso in Impostazioni, NeXgen, Percorso di nexgen.')
  }
  const input = parsed.value
  const command = dry ? COMMANDS.mcpAddDry : COMMANDS.mcpAdd
  const run = await runEngine(engine, command.build(input), command.timeoutMs)
  if (!run.ok) return engineFailure(run)

  const payload = readManifestChange(parse<unknown>(run))
  if (!payload) {
    return failed(
      'Il motore ha risposto in un modo che il pannello non capisce.',
      'Non ho cambiato niente di cui sono sicuro: guarda con nexgen mcp plan.'
    )
  }
  const targetsText = input.targets.map(cliLabel).join(', ')
  const keyNote = input.authEnv ? ` Richiede la variabile ${input.authEnv} (da inserire alla tastiera).` : ''
  const sentence = dry
    ? `Il server ${input.name} verrà aggiunto per ${targetsText}.${keyNote}`
    : `Fatto: il server ${input.name} è stato aggiunto per ${targetsText}.${keyNote}`
  return {
    ok: true,
    changed: payload.changed,
    needsSync: payload.needsSync,
    applied: payload.applied,
    reason: payload.reason,
    sentence
  }
}
