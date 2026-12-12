# Il browser

🇬🇧 [English](../browser.md)

L'agente lavora nel tuo Chrome, davanti a te. Non avvia un browser suo e non apre nessuna porta di debug. Aggiungi
Playwright al manifest privato con `nexgen mcp add`:
`nexgen mcp add playwright --command npx --args=-y --args=@playwright/mcp@0.0.86 --args=--extension --args=--background --args=--no-webmcp --eager`.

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
da sola il launcher `agent-chrome` e l'attività. Su Linux le tue voci di menu che lanciavano `agent-chrome` (Chrome,
web app) vengono riscritte per avviare Chrome con lo stesso profilo e senza porta di debug, con una copia di ognuna
accanto; `nexgen doctor` nomina quelle che non ha potuto decidere. La cartella del vecchio profilo di debug resta sul
disco: quelle voci la usano ancora, quindi cancellala solo se nessuna delle tue lo fa. Rifai l'accesso nel tuo Chrome
se avevi le sessioni solo nel profilo di debug.

## Un server senza schermo

L'estensione ha bisogno di una finestra di Chrome, quindi su un server non c'è niente a cui attaccarsi. Il modo del
browser è di ogni singolo computer; il manifest condiviso resta com'è.

```sh
nexgen browser mode                 # dice il modo di questo computer
nexgen browser mode headless        # browser proprio di Playwright, senza schermo
nexgen browser mode off             # nessun browser su questo computer
nexgen browser mode extension       # di nuovo il tuo Chrome (predefinito)
```

`--dry-run` mostra in anteprima e `--json` risponde con un oggetto solo. Un cambio allinea subito gli assistenti;
riavvia le sessioni già aperte.

`headless` lancia `npx -y @playwright/mcp@0.0.86 --no-webmcp --headless --browser chromium --isolated`. Il profilo
resta in memoria: nessuna estensione, nessuno dei tuoi account, niente conservato dopo la chiusura del browser.
Scarica il browser una volta con `npx -y @playwright/mcp@0.0.86 install-browser chromium`; se mancano librerie di
sistema, aggiungi `--with-deps` (servono i diritti di amministratore). Su Linux Playwright avvia questa build senza
la sandbox di Chromium, quindi usala solo su pagine di cui hai motivo di fidarti.

Su un Linux senza né `DISPLAY` né `WAYLAND_DISPLAY`, `nexgen init` e l'aggiornamento dalla 3.4.0 scelgono `headless`
e lo dicono in una riga. Una scelta già registrata non viene mai cambiata. `nexgen doctor` indica il comando su un
computer senza schermo rimasto su `extension`.

### Restare collegati

```sh
nexgen browser mode headless --persistent
```

Il profilo viene allora conservato in `browser-profile` dentro la cartella di stato del motore (`~/.local/state`
se non indicata diversamente), così l'agente resta collegato ai siti dove ha fatto l'accesso. Leggi prima di usarlo:

- Chi può leggere quella cartella può riusare quelle sessioni. Su un server senza portachiavi di sistema, considera
  che i cookie non sono protetti da cifratura.
- Ogni agente di questo computer che ha il browser può agire con quelle sessioni, e anche una pagina che inganna
  l'agente può usarle. Accedi con un account fatto apposta per l'agente, mai con il tuo principale.
- La cartella la usa un browser alla volta: un secondo agente riceve un errore finché il primo non lo chiude.
- Tornando a `headless` senza `--persistent`, o a `off`, la cartella resta sul disco. Cancellala per eliminare le
  sessioni.
