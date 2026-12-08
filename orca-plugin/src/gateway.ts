// Cosa c'è dietro lazy-mcp, letto dal motore, e lo spostamento di un server tra gateway e
// montaggio diretto. Aprire il gruppo non avvia nessun server: il motore legge il manifest e i
// suoi registri. Passano solo nomi, mai valori.
import { cliLabel } from './clis'
import { COMMANDS, safeName } from './commands'
import { langFromInput, needsFour, pick } from './i18n'
import type { Lang } from './i18n'
import { parse, readEngine, runEngine } from './nexgen'
import { asObject, firstString, readManifestChange } from './readers'
import type { Engine, Gateway, GatewayServer, RemoveResult } from './types'

function texts(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string' && item !== '') : []
}

function count(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

/** La risposta di `mcp plan --inside --json`: una voce senza nome si salta. */
export function readGateway(json: unknown): { since: string | null; servers: GatewayServer[] } | null {
  const obj = asObject(json)
  if (!obj || !Array.isArray(obj.servers)) return null
  const servers = obj.servers.flatMap((raw): GatewayServer[] => {
    const item = asObject(raw)
    const name = item ? firstString(item, ['server']) : null
    if (!item || !name) return []
    const source = item.tools_source === 'listed' || item.tools_source === 'used' ? item.tools_source : null
    return [
      {
        name,
        purpose: firstString(item, ['purpose']),
        calls: count(item.calls),
        loads: count(item.loads),
        lastUsed: firstString(item, ['last_used']),
        missingEnv: texts(item.missing_env),
        tools: texts(item.tools),
        toolsSource: source,
        directClis: texts(item.direct_clis)
      }
    ]
  })
  return { since: firstString(obj, ['since']), servers }
}

export async function loadGateway(engine: Engine, lang: Lang, fresh = false): Promise<Gateway> {
  if (!engine.found) {
    return { ok: false, message: pick(lang, 'Non trovo il comando nexgen.', 'Cannot find the nexgen command.') }
  }
  const run = await readEngine(engine, COMMANDS.mcpInside, lang, fresh)
  if (!run.ok) {
    const old = pick(lang, 'Per vedere dentro lazy-mcp aggiorna NeXgen Engine: nexgen update', 'To look inside lazy-mcp, update NeXgen Engine: nexgen update')
    return { ok: false, message: run.outdated ? old : run.message }
  }
  const answer = readGateway(parse<unknown>(run))
  if (!answer) {
    return { ok: false, message: pick(lang, 'Il motore ha risposto in un modo che il pannello non capisce.', 'The engine returned a reply the panel does not understand.') }
  }
  return { ok: true, ...answer }
}

function failed(sentence: string, remedy: string): RemoveResult {
  return { ok: false, sentence, remedy }
}

function sentenceFor(name: string, eager: boolean, clis: string, changed: boolean, dry: boolean, lang: Lang): string {
  if (!changed) {
    return eager
      ? pick(lang, `Il server ${name} è già montato direttamente: non cambia niente.`, `The server ${name} is already mounted directly: nothing changes.`)
      : pick(lang, `Il server ${name} è già dietro il gateway: non cambia niente.`, `The server ${name} is already behind the gateway: nothing changes.`)
  }
  if (!dry) {
    return eager
      ? pick(lang, `Fatto: il server ${name} ora è montato direttamente.`, `Done: the server ${name} is now mounted directly.`)
      : pick(lang, `Fatto: il server ${name} ora è dietro il gateway.`, `Done: the server ${name} is now behind the gateway.`)
  }
  return eager
    ? pick(
        lang,
        `Il server ${name} verrà montato direttamente: i suoi strumenti entreranno in ogni sessione di ogni CLI che lo ha (${clis}).`,
        `The server ${name} will be mounted directly: its tools will enter every session of every CLI that has it (${clis}).`
      )
    : pick(
        lang,
        `Il server ${name} andrà dietro il gateway: i suoi strumenti si caricheranno solo a richiesta (${clis}).`,
        `The server ${name} will go behind the gateway: its tools will load only on demand (${clis}).`
      )
}

export async function runExposure(engine: Engine, raw: unknown, dry: boolean): Promise<RemoveResult> {
  const lang = langFromInput(raw)
  const obj = asObject(raw)
  const name = safeName(obj?.name)
  const exposure = obj?.exposure === 'eager' || obj?.exposure === 'lazy' ? obj.exposure : null
  if (!name || !exposure) {
    return failed(
      pick(lang, 'La richiesta non è valida, quindi non ho cambiato niente.', 'The request is invalid, so nothing changed.'),
      pick(lang, 'Premi Rileggi e riprova dalla lista.', 'Press Refresh and try again from the list.')
    )
  }
  if (!engine.found) {
    return failed(
      pick(lang, 'Non trovo il comando nexgen.', 'Cannot find the nexgen command.'),
      pick(lang, 'Scrivi il percorso in Impostazioni, NeXgen, Percorso di nexgen.', 'Set the path in Settings, NeXgen, nexgen path.')
    )
  }
  const command = dry ? COMMANDS.mcpExposureDry : COMMANDS.mcpExposure
  const run = await runEngine(engine, command.build(name, exposure), command.timeoutMs, undefined, lang)
  if (!run.ok) {
    return failed(
      run.outdated ? needsFour(lang) : run.message,
      run.outdated
        ? pick(lang, 'Aggiorna il motore dal pannello Stato, poi riprova.', 'Update the engine from the Status panel, then try again.')
        : pick(lang, 'Non ho cambiato niente: guarda con nexgen mcp plan.', 'Nothing changed: check with nexgen mcp plan.')
    )
  }
  const json = parse<unknown>(run)
  const payload = readManifestChange(json)
  if (!payload) {
    return failed(
      pick(lang, 'Il motore ha risposto in un modo che il pannello non capisce.', 'The engine returned a reply the panel does not understand.'),
      pick(lang, 'Non ho cambiato niente di cui sono sicuro: guarda con nexgen mcp plan.', 'Check with nexgen mcp plan.')
    )
  }
  const clis = texts(asObject(json)?.clis).map(cliLabel).join(', ')
  return {
    ok: true,
    changed: payload.changed,
    needsSync: payload.needsSync,
    applied: payload.applied,
    reason: payload.reason,
    sentence: sentenceFor(name, exposure === 'eager', clis, payload.changed, dry, lang)
  }
}
