// Il processo del plugin: risponde ai pannelli lanciando i comandi del motore.
import type { OrcaWorkerApi } from 'orca/worker'
import { findEngine, loadStato, loadStrumenti } from './nexgen'
import { runMcpAdd, runMcpRemove } from './mcp-manage'
import { runToggle } from './toggles'
import { loadOrcaPrep } from './orca-prep'
import type { Aggiornamenti, OrcaPrep, Stato, Strumenti, ThirdResult, ToggleResult, UpdateStart } from './types'
import { loadAggiornamenti, runEngineUpdate, runThird } from './updates'

/** Il percorso scritto in Impostazioni, se c'è: è l'unica impostazione del plugin. */
async function enginePath(orca: OrcaWorkerApi): Promise<string> {
  const value = await orca.settings.get('nexgenPath')
  return typeof value === 'string' ? value : ''
}

export default function activate(orca: OrcaWorkerApi): void {
  let allowedClis: string[] | undefined

  orca.panels.handle('stato.get', async (): Promise<Stato> => {
    const engine = findEngine(await enginePath(orca))
    orca.log(`stato: motore ${engine.found ? engine.path : 'non trovato'}`)
    const stato = await loadStato(engine)
    if (stato.perCli.length > 0) allowedClis = stato.perCli.map((item) => item.cli)
    return stato
  })

  orca.panels.handle('strumenti.get', async (): Promise<Strumenti> => {
    const engine = findEngine(await enginePath(orca))
    const strumenti = await loadStrumenti(engine)
    if (strumenti.clis.length > 0) allowedClis = strumenti.clis.map((item) => item.key)
    return strumenti
  })

  // Il pannello manda nome e CLI: runToggle li controlla di nuovo, non si fida del pannello.
  orca.panels.handle('interruttore.prova', async (input): Promise<ToggleResult> => {
    return runToggle(findEngine(await enginePath(orca)), input, true, allowedClis)
  })

  orca.panels.handle('interruttore.applica', async (input): Promise<ToggleResult> => {
    const engine = findEngine(await enginePath(orca))
    orca.log(`interruttore: ${String(input?.kind)} ${String(input?.name)} ${String(input?.cli)}`)
    return runToggle(engine, input, false, allowedClis)
  })

  orca.panels.handle('mcp.remove.dry', async (input) => {
    return runMcpRemove(findEngine(await enginePath(orca)), input, true)
  })

  orca.panels.handle('mcp.remove.apply', async (input) => {
    const engine = findEngine(await enginePath(orca))
    orca.log(`mcp remove: ${String(input?.name)}`)
    return runMcpRemove(engine, input, false)
  })

  orca.panels.handle('mcp.add.dry', async (input) => {
    return runMcpAdd(findEngine(await enginePath(orca)), input, true, allowedClis)
  })

  orca.panels.handle('mcp.add.apply', async (input) => {
    const engine = findEngine(await enginePath(orca))
    orca.log(`mcp add: ${String(input?.name)}`)
    return runMcpAdd(engine, input, false, allowedClis)
  })

  orca.panels.handle('aggiornamenti.get', async (): Promise<Aggiornamenti> => {
    return loadAggiornamenti(findEngine(await enginePath(orca)))
  })

  // L'aggiornamento dura più di una richiesta: parte in secondo piano e racconta i passi con
  // gli eventi. Uno alla volta: un secondo clic mentre è in corso non ne lancia un altro.
  let updating = false
  orca.panels.handle('aggiornamento.avvia', async (): Promise<UpdateStart> => {
    if (updating) {
      return { ok: false, sentence: "L'aggiornamento è già in corso.", remedy: 'Aspetta che finisca: i passi compaiono qui sotto.' }
    }
    const engine = findEngine(await enginePath(orca))
    updating = true
    orca.log('aggiornamento del motore: avviato')
    void runEngineUpdate(engine, (step) => orca.panels.post('aggiornamento.passo', step)).then((run) => {
      updating = false
      orca.panels.post('aggiornamento.fine', run)
    })
    return { ok: true }
  })

  orca.panels.handle('orca.get', async (): Promise<OrcaPrep> => {
    return loadOrcaPrep(findEngine(await enginePath(orca)))
  })

  orca.panels.handle('terzi.vedi', async (input): Promise<ThirdResult> => {
    return runThird(findEngine(await enginePath(orca)), input, 'show')
  })

  orca.panels.handle('terzi.approva', async (input): Promise<ThirdResult> => {
    const engine = findEngine(await enginePath(orca))
    orca.log(`approvazione: ${String(input?.kind)} ${String(input?.name)}`)
    return runThird(engine, input, 'approve')
  })
}
