// Aggiunta e rimozione dei server MCP dal pannello. Il worker valida ogni nome, indirizzo
// e argomento prima di costruire il comando e legge solo l'esito JSON del motore.
import { cliLabel } from './clis'
import { COMMANDS, safeCli, safeEnvName, safeHttpUrl, safeName, safeToken } from './commands'
import type { McpAddSpecInput } from './commands'
import { langFromInput, needsFour, pick } from './i18n'
import type { Lang } from './i18n'
import { parse, runEngine } from './nexgen'
import type { Run } from './nexgen'
import { asObject, readManifestChange } from './readers'
import type { Engine, RemoveResult } from './types'

function failed(sentence: string, remedy: string): RemoveResult {
  return { ok: false, sentence, remedy }
}

function engineFailure(run: Extract<Run, { ok: false }>, lang: Lang): RemoveResult {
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

export async function runMcpRemove(engine: Engine, raw: unknown, dry: boolean): Promise<RemoveResult> {
  const lang = langFromInput(raw)
  const obj = asObject(raw)
  const name = safeName(obj?.name)
  if (!name) {
    return failed(
      pick(lang, 'Il nome del server non è valido, quindi non ho cambiato niente.', 'The server name is invalid, so nothing changed.'),
      pick(lang, 'Premi Rileggi e riprova dalla lista.', 'Press Refresh and try again from the list.')
    )
  }
  if (!engine.found) {
    return failed(
      pick(lang, 'Non trovo il comando nexgen.', 'Cannot find the nexgen command.'),
      pick(lang, 'Scrivi il percorso in Impostazioni, NeXgen, Percorso di nexgen.', 'Set the path in Settings, NeXgen, nexgen path.')
    )
  }
  const command = dry ? COMMANDS.mcpRemoveDry : COMMANDS.mcpRemove
  const run = await runEngine(engine, command.build(name), command.timeoutMs, undefined, lang)
  if (!run.ok) return engineFailure(run, lang)

  const payload = readManifestChange(parse<unknown>(run))
  if (!payload) {
    return failed(
      pick(lang, 'Il motore ha risposto in un modo che il pannello non capisce.', 'The engine returned a reply the panel does not understand.'),
      pick(lang, 'Non ho cambiato niente di cui sono sicuro: guarda con nexgen mcp plan.', 'Check with nexgen mcp plan.')
    )
  }
  const sentence = dry
    ? pick(lang, `Il server ${name} verrà tolto dall'elenco del motore.`, `The server ${name} will be removed from the engine manifest.`)
    : pick(lang, `Fatto: il server ${name} è stato tolto.`, `Done: the server ${name} has been removed.`)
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
  lang: Lang,
  allowedClis?: readonly string[]
): { ok: true; value: McpAddSpecInput } | { ok: false; error: RemoveResult } {
  const obj = asObject(raw)
  const name = safeName(obj?.name?.toString().trim())
  if (!obj || !name) {
    return {
      ok: false,
      error: failed(
        pick(lang, 'Il nome del server non è valido (usa lettere, cifre, punto, trattino o trattino basso).', 'Invalid server name (use letters, digits, dot, hyphen, or underscore).'),
        pick(lang, 'Correggi il nome e riprova.', 'Fix the name and try again.')
      )
    }
  }
  const transport = obj.transport === 'url' ? 'url' : obj.transport === 'command' ? 'command' : null
  if (!transport) {
    return { ok: false, error: failed(pick(lang, 'Scegli Comando oppure Indirizzo HTTP.', 'Choose Command or HTTP URL.'), pick(lang, 'Correggi il modulo e riprova.', 'Fix the form and try again.')) }
  }
  const rawTargets = Array.isArray(obj.targets) ? obj.targets : []
  const targets = rawTargets.map((item) => safeCli(item, allowedClis)).filter((item): item is string => item !== null)
  if (targets.length === 0 || targets.length !== rawTargets.length) {
    return { ok: false, error: failed(pick(lang, 'Seleziona almeno una CLI valida.', 'Select at least one valid CLI.'), pick(lang, 'Controlla le CLI scelte e riprova.', 'Check the selected CLIs and try again.')) }
  }
  const rawAuthEnv = typeof obj.authEnv === 'string' ? obj.authEnv.trim() : ''
  let authEnv: string | undefined
  if (rawAuthEnv) {
    const cleanEnv = safeEnvName(rawAuthEnv)
    if (!cleanEnv) {
      return {
        ok: false,
        error: failed(
          pick(lang, 'Il campo chiave accetta solo il nome della variabile (es. FIRECRAWL_API_KEY), mai il valore segreto.', 'The key field only accepts the variable name (e.g. FIRECRAWL_API_KEY), never the secret value.'),
          pick(lang, 'Scrivi il nome della variabile; il valore si inserisce poi con nexgen-secrets set alla tastiera.', 'Enter the variable name; set its value later with nexgen-secrets set at the keyboard.')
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
        error: failed(
          pick(lang, 'Indirizzo HTTP non valido (serve http:// o https://, senza spazi o caratteri speciali).', 'Invalid HTTP URL (must start with http:// or https://, no spaces or special characters).'),
          pick(lang, 'Controlla l’indirizzo e riprova.', 'Check the URL and try again.')
        )
      }
    }
    return { ok: true, value: { name, transport, url, authEnv, targets, eager } }
  }
  const command = safeToken(typeof obj.command === 'string' ? obj.command.trim() : '')
  if (!command) {
    return {
      ok: false,
      error: failed(
        pick(lang, 'Comando non valido (es. npx o uvx, senza spazi nel nome del programma).', 'Invalid command (e.g. npx or uvx, no spaces in the executable name).'),
        pick(lang, 'Correggi il comando e riprova.', 'Fix the command and try again.')
      )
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
        error: failed(
          pick(lang, `Argomento non accettato dal controllo di sicurezza: ${part}`, `Argument rejected by safety check: ${part}`),
          pick(lang, 'Togli caratteri speciali o virgolette dagli argomenti.', 'Remove special characters or quotes from the arguments.')
        )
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
  const lang = langFromInput(raw)
  const parsed = readAddInput(raw, lang, allowedClis)
  if (!parsed.ok) return parsed.error
  if (!engine.found) {
    return failed(
      pick(lang, 'Non trovo il comando nexgen.', 'Cannot find the nexgen command.'),
      pick(lang, 'Scrivi il percorso in Impostazioni, NeXgen, Percorso di nexgen.', 'Set the path in Settings, NeXgen, nexgen path.')
    )
  }
  const input = parsed.value
  const command = dry ? COMMANDS.mcpAddDry : COMMANDS.mcpAdd
  const run = await runEngine(engine, command.build(input), command.timeoutMs, undefined, lang)
  if (!run.ok) return engineFailure(run, lang)

  const payload = readManifestChange(parse<unknown>(run))
  if (!payload) {
    return failed(
      pick(lang, 'Il motore ha risposto in un modo che il pannello non capisce.', 'The engine returned a reply the panel does not understand.'),
      pick(lang, 'Non ho cambiato niente di cui sono sicuro: guarda con nexgen mcp plan.', 'Check with nexgen mcp plan.')
    )
  }
  const targetsText = input.targets.map(cliLabel).join(', ')
  const keyNote = input.authEnv
    ? pick(lang, ` Richiede la variabile ${input.authEnv} (da inserire alla tastiera).`, ` Requires ${input.authEnv} (enter at keyboard).`)
    : ''
  const sentence = dry
    ? pick(lang, `Il server ${input.name} verrà aggiunto per ${targetsText}.${keyNote}`, `The server ${input.name} will be added for ${targetsText}.${keyNote}`)
    : pick(lang, `Fatto: il server ${input.name} è stato aggiunto per ${targetsText}.${keyNote}`, `Done: the server ${input.name} was added for ${targetsText}.${keyNote}`)
  return {
    ok: true,
    changed: payload.changed,
    needsSync: payload.needsSync,
    applied: payload.applied,
    reason: payload.reason,
    sentence
  }
}
