// Il patto fra pannello e worker, scritto una volta sola: entrambi leggono questo file.
import type {
  Aggiornamenti,
  ExposureInput,
  Gateway,
  McpAddInput,
  OrcaPrep,
  RemoveInput,
  RemoveResult,
  SkillAddInput,
  SkillResult,
  Stato,
  Strumenti,
  ThirdInput,
  ThirdResult,
  ToggleInput,
  ToggleResult,
  UpdateRun,
  UpdateStart,
  UpdateStep
} from './types'

export {}

export type LocaleInput = { locale?: string }

declare module 'orca' {
  interface PluginRequests {
    /** Versione, ultimo giro, doctor e connettori visti da ogni CLI. */
    'stato.get': { input: (LocaleInput & { fresh?: boolean; check?: boolean }) | undefined; output: Stato }
    /** Un solo elenco di server e skill, con le CLI in colonna. */
    'strumenti.get': { input: (LocaleInput & { fresh?: boolean; details?: boolean }) | undefined; output: Strumenti }
    /** Chiede al motore, a vuoto, cosa cambierebbe: non scrive niente. */
    'interruttore.prova': { input: ToggleInput & LocaleInput; output: ToggleResult }
    /** Lo fa davvero: parte solo dopo il sì della persona. */
    'interruttore.applica': { input: ToggleInput & LocaleInput; output: ToggleResult }
    /** Chiede al motore cosa cambierebbe togliendo un server MCP. */
    'mcp.remove.dry': { input: RemoveInput & LocaleInput; output: RemoveResult }
    /** Toglie un server MCP dall'elenco del motore. */
    'mcp.remove.apply': { input: RemoveInput & LocaleInput; output: RemoveResult }
    /** Chiede al motore cosa cambierebbe aggiungendo un server MCP. */
    'mcp.add.dry': { input: McpAddInput & LocaleInput; output: RemoveResult }
    /** Aggiunge un server MCP all'elenco del motore. */
    'mcp.add.apply': { input: McpAddInput & LocaleInput; output: RemoveResult }
    /** I server dietro lazy-mcp: uso su questa macchina, chiavi mancanti per nome, strumenti noti. Non avvia niente. */
    'gateway.get': { input: (LocaleInput & { fresh?: boolean }) | undefined; output: Gateway }
    /** Chiede al motore cosa cambierebbe spostando un server tra gateway e montaggio diretto. */
    'mcp.exposure.dry': { input: ExposureInput & LocaleInput; output: RemoveResult }
    /** Sposta il server: parte solo dopo il sì della persona. */
    'mcp.exposure.apply': { input: ExposureInput & LocaleInput; output: RemoveResult }
    'skill.add.dry': { input: SkillAddInput & LocaleInput; output: SkillResult }
    'skill.add.apply': { input: SkillAddInput & LocaleInput; output: SkillResult }
    'skill.remove.dry': { input: RemoveInput & LocaleInput; output: SkillResult }
    'skill.remove.apply': { input: RemoveInput & LocaleInput; output: SkillResult }
    /** Versione del motore e di quello che c'è di nuovo, skill e server di terzi. */
    'aggiornamenti.get': { input: LocaleInput | undefined; output: Aggiornamenti }
    /** I passi che preparano Orca su questa macchina, dal motore. */
    'orca.get': { input: LocaleInput | undefined; output: OrcaPrep }
    /** Fa partire l'aggiornamento del motore: i passi arrivano con `aggiornamento.passo`, la fine con `aggiornamento.fine`. */
    'aggiornamento.avvia': { input: LocaleInput | undefined; output: UpdateStart }
    /** Il testo di cosa cambierebbe approvando una voce di terzi. */
    'terzi.vedi': { input: ThirdInput & LocaleInput; output: ThirdResult }
    /** Approva l'aggiornamento di una voce di terzi. */
    'terzi.approva': { input: ThirdInput & LocaleInput; output: ThirdResult }
  }
  interface PluginPanelEvents {
    'aggiornamento.passo': UpdateStep
    'aggiornamento.fine': UpdateRun
  }
}
