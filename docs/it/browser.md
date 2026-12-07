# Il browser

🇬🇧 [English](../browser.md)

L'assistente lavora nel tuo Chrome, davanti a te. Non avvia un browser suo e non apre nessuna porta di debug. Il server
del browser è quello di Playwright, in modalità estensione, e la Playwright Extension è l'unica porta d'ingresso.

## Una volta per computer

1. Installa "Playwright Extension" dal Chrome Web Store, nel profilo di Chrome che usi.
2. Chiedi all'assistente di aprire una pagina. Chrome deve essere già avviato. Una pagina ti chiede di approvare il
   collegamento e di scegliere cosa può usare: un gruppo di schede, oppure alcune schede. Se non scegli niente, riceve
   una scheda vuota nuova.
3. Facoltativo: apri l'estensione, "Manage clients", copia il token e salvalo come `PLAYWRIGHT_MCP_EXTENSION_TOKEN` nei
   tuoi segreti. Con quello smetti di approvare ogni volta. Il token appartiene a un solo profilo del browser.

Su un computer con lo schermo, `nexgen doctor` te lo ricorda finché il token non c'è.

## Cosa può e cosa non può fare

- Raggiunge solo le schede sue: quelle che hai scelto, quelle che ha aperto e quelle che trascini nel suo gruppo.
  Più assistenti possono essere collegati insieme, ognuno con le sue schede.
- Può leggere i dati di tutto il browser, come i cookie. Non può cambiare lo stato di tutto il browser: aggiungere o
  cancellare cookie e concedere permessi sono rifiutati.
- Una pagina web non può registrare strumenti per l'assistente.

## Se usavi il vecchio modo

Il vecchio modo avviava un Chrome a parte, con una porta di debug e un profilo suo. Non c'è più, insieme al suo
lanciatore e alla sua attività programmata. Il prossimo `nexgen sync` toglie da solo il lanciatore e l'attività. La
cartella del vecchio profilo resta sul disco: cancellala se vuoi lo spazio. Rientra nel tuo Chrome se le sessioni
erano solo in quel profilo.

## Un server senza schermo

L'estensione ha bisogno di una finestra di Chrome, quindi non c'è niente a cui collegarsi. Lascia spento il modulo
browser (`nexgen modules set browser absent`), oppure usa il browser isolato di Playwright, che non ha estensione e non
vede i tuoi account. Usalo solo per lavori anonimi e in sola lettura.
