// Il patto fra pannello e worker, scritto una volta sola: entrambi leggono questo file.
import type { Stato, Strumenti, ToggleInput, ToggleResult } from './types'

export {}

declare module 'orca' {
  interface PluginRequests {
    /** Versione, ultimo giro, doctor e connettori visti da ogni CLI. */
    'stato.get': { output: Stato }
    /** Un solo elenco di server e skill, con le quattro CLI in colonna. */
    'strumenti.get': { output: Strumenti }
    /** Chiede al motore, a vuoto, cosa cambierebbe: non scrive niente. */
    'interruttore.prova': { input: ToggleInput; output: ToggleResult }
    /** Lo fa davvero: parte solo dopo il sì della persona. */
    'interruttore.applica': { input: ToggleInput; output: ToggleResult }
  }
  interface PluginPanelEvents {}
}
