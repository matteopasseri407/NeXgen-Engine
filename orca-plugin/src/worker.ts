// Il processo del plugin: risponde ai pannelli lanciando i comandi del motore.
import type { OrcaWorkerApi } from 'orca/worker'
import { findEngine, loadStato, loadStrumenti } from './nexgen'
import { runToggle } from './toggles'
import type { Stato, Strumenti, ToggleResult } from './types'

/** Il percorso scritto in Impostazioni, se c'è: è l'unica impostazione del plugin. */
async function enginePath(orca: OrcaWorkerApi): Promise<string> {
  const value = await orca.settings.get('nexgenPath')
  return typeof value === 'string' ? value : ''
}

export default function activate(orca: OrcaWorkerApi): void {
  orca.panels.handle('stato.get', async (): Promise<Stato> => {
    const engine = findEngine(await enginePath(orca))
    orca.log(`stato: motore ${engine.found ? engine.path : 'non trovato'}`)
    return loadStato(engine)
  })

  orca.panels.handle('strumenti.get', async (): Promise<Strumenti> => {
    const engine = findEngine(await enginePath(orca))
    return loadStrumenti(engine)
  })

  // Il pannello manda nome e CLI: runToggle li controlla di nuovo, non si fida del pannello.
  orca.panels.handle('interruttore.prova', async (input): Promise<ToggleResult> => {
    return runToggle(findEngine(await enginePath(orca)), input, true)
  })

  orca.panels.handle('interruttore.applica', async (input): Promise<ToggleResult> => {
    const engine = findEngine(await enginePath(orca))
    orca.log(`interruttore: ${String(input?.kind)} ${String(input?.name)} ${String(input?.cli)}`)
    return runToggle(engine, input, false)
  })
}
