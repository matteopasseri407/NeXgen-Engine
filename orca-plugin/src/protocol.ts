// Il patto fra pannello e worker, scritto una volta sola: entrambi leggono questo file.
// I nomi e le forme arrivano nei passi successivi.
export {}

declare module 'orca' {
  interface PluginRequests {}
  interface PluginPanelEvents {}
}
