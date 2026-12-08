// Il processo del plugin: risponde ai pannelli lanciando i comandi del motore.
import type { OrcaWorkerApi } from 'orca/worker'
import { langFromInput, pick } from './i18n'
import { loadGateway, runExposure } from './gateway'
import { runMcpAdd, runMcpRemove } from './mcp-manage'
import { manageSkill } from './skill-manage'
import { forgetReads } from './engine-queue'
import { findEngine, loadStato, loadStrumenti } from './nexgen'
import { loadOrcaPrep } from './orca-prep'
import { asObject } from './readers'
import { runToggle } from './toggles'
import type { Aggiornamenti, OrcaPrep, Stato, Strumenti, ToggleResult, UpdateStart } from './types'
import { loadAggiornamenti, runEngineUpdate, runThird } from './updates'

/** Il percorso scritto in Impostazioni, se c'è: è l'unica impostazione del plugin. */
async function enginePath(orca: OrcaWorkerApi): Promise<string> {
  const value = await orca.settings.get('nexgenPath')
  return typeof value === 'string' ? value : ''
}

/** Cosa chiede il pannello oltre alla lettura leggera. Solo `true` conta. */
function asked(input: unknown): { fresh: boolean; check: boolean; details: boolean } {
  const obj = asObject(input)
  return { fresh: obj?.fresh === true, check: obj?.check === true, details: obj?.details === true }
}

/** Dopo una scrittura, riuscita o no, quello che si era letto non vale più. */
async function writing<T>(job: Promise<T>): Promise<T> {
  try {
    return await job
  } finally {
    forgetReads()
  }
}

export default function activate(orca: OrcaWorkerApi): void {
  let allowedClis: string[] | undefined

  orca.panels.handle('stato.get', async (input): Promise<Stato> => {
    const lang = langFromInput(input)
    const engine = findEngine(await enginePath(orca), lang)
    orca.log(`stato: motore ${engine.found ? engine.path : 'non trovato'}`)
    const stato = await loadStato(engine, lang, asked(input))
    allowedClis = stato.perCli.map((item) => item.cli)
    return stato
  })

  orca.panels.handle('strumenti.get', async (input): Promise<Strumenti> => {
    const lang = langFromInput(input)
    const engine = findEngine(await enginePath(orca), lang)
    const strumenti = await loadStrumenti(engine, lang, asked(input))
    allowedClis = strumenti.clis.map((item) => item.key)
    return strumenti
  })

  // Il pannello manda nome e CLI: runToggle li controlla di nuovo, non si fida del pannello.
  orca.panels.handle('interruttore.prova', async (input): Promise<ToggleResult> => {
    const lang = langFromInput(input)
    return runToggle(findEngine(await enginePath(orca), lang), input, true, allowedClis)
  })

  orca.panels.handle('interruttore.applica', async (input): Promise<ToggleResult> => {
    const lang = langFromInput(input)
    const engine = findEngine(await enginePath(orca), lang)
    orca.log(`interruttore: ${String(input?.kind)} ${String(input?.name)} ${String(input?.cli)}`)
    return writing(runToggle(engine, input, false, allowedClis))
  })

  orca.panels.handle('gateway.get', async (input) => {
    const lang = langFromInput(input)
    return loadGateway(findEngine(await enginePath(orca), lang), lang, asked(input).fresh)
  })

  orca.panels.handle('mcp.exposure.dry', async (input) => {
    const lang = langFromInput(input)
    return runExposure(findEngine(await enginePath(orca), lang), input, true)
  })

  orca.panels.handle('mcp.exposure.apply', async (input) => {
    const lang = langFromInput(input)
    const engine = findEngine(await enginePath(orca), lang)
    orca.log(`mcp exposure: ${String(input?.name)} ${String(input?.exposure)}`)
    return writing(runExposure(engine, input, false))
  })

  orca.panels.handle('mcp.remove.dry', async (input) => {
    const lang = langFromInput(input)
    return runMcpRemove(findEngine(await enginePath(orca), lang), input, true)
  })

  orca.panels.handle('mcp.remove.apply', async (input) => {
    const lang = langFromInput(input)
    const engine = findEngine(await enginePath(orca), lang)
    orca.log(`mcp remove: ${String(input?.name)}`)
    return writing(runMcpRemove(engine, input, false))
  })

  orca.panels.handle('mcp.add.dry', async (input) => {
    const lang = langFromInput(input)
    return runMcpAdd(findEngine(await enginePath(orca), lang), input, true, allowedClis)
  })

  orca.panels.handle('mcp.add.apply', async (input) => {
    const lang = langFromInput(input)
    const engine = findEngine(await enginePath(orca), lang)
    orca.log(`mcp add: ${String(input?.name)}`)
    return writing(runMcpAdd(engine, input, false, allowedClis))
  })

  orca.panels.handle('skill.add.dry', async (input) => manageSkill(findEngine(await enginePath(orca), langFromInput(input)), input, 'add', true, allowedClis))
  orca.panels.handle('skill.add.apply', async (input) => writing(manageSkill(findEngine(await enginePath(orca), langFromInput(input)), input, 'add', false, allowedClis)))
  orca.panels.handle('skill.remove.dry', async (input) => manageSkill(findEngine(await enginePath(orca), langFromInput(input)), input, 'remove', true))
  orca.panels.handle('skill.remove.apply', async (input) => writing(manageSkill(findEngine(await enginePath(orca), langFromInput(input)), input, 'remove', false)))

  orca.panels.handle('aggiornamenti.get', async (input): Promise<Aggiornamenti> => {
    const lang = langFromInput(input)
    return loadAggiornamenti(findEngine(await enginePath(orca), lang), lang)
  })

  let updating = false
  orca.panels.handle('aggiornamento.avvia', async (input): Promise<UpdateStart> => {
    const lang = langFromInput(input)
    if (updating) {
      return {
        ok: false,
        sentence: pick(lang, "L'aggiornamento è già in corso.", 'An update is already running.'),
        remedy: pick(lang, 'Aspetta che finisca: i passi compaiono qui sotto.', 'Wait for it to finish: steps appear below.')
      }
    }
    const engine = findEngine(await enginePath(orca), lang)
    updating = true
    orca.log('aggiornamento del motore: avviato')
    void runEngineUpdate(engine, (step) => orca.panels.post('aggiornamento.passo', step), lang).then((run) => {
      updating = false
      forgetReads()
      orca.panels.post('aggiornamento.fine', run)
    })
    return { ok: true }
  })

  orca.panels.handle('orca.get', async (input): Promise<OrcaPrep> => {
    const lang = langFromInput(input)
    return loadOrcaPrep(findEngine(await enginePath(orca), lang), lang)
  })

  orca.panels.handle('terzi.vedi', async (input) => {
    const lang = langFromInput(input)
    return runThird(findEngine(await enginePath(orca), lang), input, 'show')
  })

  orca.panels.handle('terzi.approva', async (input) => {
    const lang = langFromInput(input)
    const engine = findEngine(await enginePath(orca), lang)
    orca.log(`approvazione: ${String(input?.kind)} ${String(input?.name)}`)
    return writing(runThird(engine, input, 'approve'))
  })
}
