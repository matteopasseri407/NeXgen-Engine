# Il browser

🇬🇧 [English](../browser.md)

L'agente lavora nel tuo Chrome, davanti a te. Non avvia un browser suo e non apre nessuna porta di debug. Il manifest
lancia il server MCP di Playwright in modo a estensione:
`npx -y @playwright/mcp@0.0.86 --extension --background --no-webmcp`.

## Come funziona

- L'estensione Playwright, installata nel tuo Chrome, è l'unica porta. Nient'altro può pilotare il browser.
- La prima volta che un agente apre il browser, una pagina ti chiede di approvare la connessione e di scegliere cosa
  può usare: un gruppo di schede intero, o alcune schede. Se non scegli niente, riceve una scheda vuota nuova.
- Un agente raggiunge solo le schede che possiede: quelle che hai scelto, quelle che ha aperto e quelle che trascini nel
  suo gruppo. Più agenti possono essere collegati insieme, ognuno con le sue schede.
- Può leggere i dati di tutto il browser, come i cookie. Non può cambiarne lo stato: aggiungere o cancellare cookie e
  concedere permessi viene rifiutato.
- `--no-webmcp` impedisce a una pagina web di registrare strumenti per l'agente.

## Una volta per computer

1. Installa "Playwright Extension" dal Chrome Web Store, nel profilo Chrome che usi.
2. Chiedi all'agente di aprire una pagina e approva la connessione quando la pagina te lo chiede.
3. Facoltativo: apri l'estensione, "Manage clients", copia il token e salvalo come `PLAYWRIGHT_MCP_EXTENSION_TOKEN`
   nei tuoi segreti. Con il token non approvi più ogni volta. Il token appartiene a un solo profilo del browser.

`nexgen doctor` te lo ricorda su un computer con schermo finché il token non è impostato. Chrome deve essere già
aperto: `--background` non lo avvia.

## Se usavi il vecchio modo

Il vecchio modo avviava un Chrome separato sulla porta 9222, con un profilo suo. Non c'è più, insieme a `agent-chrome`,
`nexgen tool chrome`, all'attività di Windows "NeXgen Agent Chrome" e al wrapper di Playwright. La prossima sync toglie
da sola il launcher `agent-chrome` e l'attività. La cartella del vecchio profilo di debug resta sul disco: cancellala
se vuoi lo spazio, non la legge nessuno. Rifai l'accesso nel tuo Chrome se avevi le sessioni solo nel profilo di debug.

## Un server senza schermo

L'estensione ha bisogno di una finestra di Chrome, quindi non c'è niente a cui attaccarsi. Lascia spento il modulo
browser, oppure usa il browser isolato di Playwright, che non ha estensione e non vede i tuoi account:
`npx -y @playwright/mcp@0.0.86 --headless --isolated`. Usalo solo per lavoro di sola lettura e anonimo.
