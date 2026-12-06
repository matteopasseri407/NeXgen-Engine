// Il patto fra pannello e worker, scritto una volta sola: entrambi leggono questo file.
import type { Stato, Strumenti } from './types'

export {}

declare module 'orca' {
  interface PluginRequests {
    /** Versione, ultimo giro, doctor e connettori visti da ogni CLI. */
    'stato.get': { output: Stato }
    /** Un solo elenco di server e skill, con le quattro CLI in colonna. */
    'strumenti.get': { output: Strumenti }
  }
  interface PluginPanelEvents {}
}
