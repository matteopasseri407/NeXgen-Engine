# NeXgen

Due pannelli nella barra laterale destra di Orca, e un worker che parla con il motore NeXgen installato su questa macchina.

- `NeXgen: stato` mostra versione del motore, ultimo giro di allineamento, verdetto del doctor e quante voci vede ogni CLI.
  Ha anche la sezione Aggiornamenti: se c'è una versione nuova del motore, il bottone Aggiorna la installa e mostra i passi mentre avanzano. Le skill e gli strumenti di terzi sono aggiornati, in attesa o ritirati; per quelli in attesa si guarda cosa cambia e poi si approva.
  C'è anche la Preparazione di Orca: i passi di `nexgen orca plan`, ognuno fatto, da fare o non necessario qui, con la riga da copiare quando tocca alla persona. Nessun bottone crea bot: i bot nascono solo dalla scheda di Orca.
- `NeXgen: strumenti` mostra un elenco di server MCP e skill, con un interruttore per ogni CLI restituita dal motore. Un clic chiede al motore cosa cambierebbe (`--dry-run`), lo dice in una frase, aspetta il sì e solo allora scrive. Con un motore più vecchio della 4.0 gli interruttori restano spenti.

La scheda di `lazy-mcp` si apre: dentro, ogni server dietro il gateway con a cosa serve, chiamate e ultimo uso su questa macchina, le chiavi che gli mancano (per nome), gli strumenti già noti e l'interruttore «Carica sempre direttamente», con anteprima e conferma. Aprirla non avvia nessun server.

La versione 0.3.2 richiede una nuova approvazione in Orca. Version 0.3.2 requires a new approval in Orca.

## Quanto pesa

All'apertura ogni pannello lancia un solo comando leggero (`nexgen info --json --no-doctor`), lo stesso per i due.
Controllo della macchina, aggiornamenti in rete, passi per Orca e chiavi mancanti partono solo con il loro bottone.
I comandi vanno uno alla volta, ognuno con un tetto di tempo, e le letture restano in memoria cinque minuti; **Rileggi** le rifà.

## Motore più vecchio del pannello

Se il motore non conosce la lettura di apertura (3.4.0 e precedenti), i due pannelli mostrano una riga sola: aggiorna NeXgen Engine con `nexgen update`.
Gli interruttori si accendono dalla 4.0.

L'idea: Orca oggi mostra lo stesso connettore una volta per CLI. Qui compare una volta sola, con le CLI in colonna.

## Come è fatto

- `orca-plugin.json`: manifest, due pannelli e una impostazione (`nexgenPath`).
- `src/worker.ts`: `export default function activate(orca)`; risponde alle richieste dei pannelli.
- `src/nexgen.ts`: trova l'eseguibile `nexgen`, lancia i comandi del motore con un timeout e legge la loro risposta JSON.
- `src/launch.ts`: l'unico punto che avvia un processo. Su Windows salta il `nexgen.cmd` e avvia il Python del motore con la console nascosta; allo scadere del tetto di tempo ferma anche i figli.
- `src/panels/*.tsx`: i due pannelli, con i componenti di Orca.
- `src/protocol.ts`: le forme delle richieste, condivise da pannelli e worker.
- `src/*.test.ts(x)`, `src/panels/*.check.ts`: test e scenari di resa.

Orca traspila i file quando li carica: nessun passo di build.

## Sviluppo

Senza Orca installato, con Node 24, esegui `npm ci` una volta e poi `npm test`.
I test usano un finto locale delle API Orca; quando Orca è disponibile, esegui anche il suo test kit.

```sh
orca plugin validate .
orca plugin test .
orca plugin check .     # rende i pannelli una volta, senza caricarli nell'Orca del proprietario
npx -p typescript tsc -p .
```

Il percorso del motore si trova da solo. Se il pannello dice che non lo trova, compila **Percorso di nexgen** nelle impostazioni del plugin: serve `nexgen` installato su questa macchina.

## Cosa può lanciare il plugin

Il plugin non apre nessuna connessione di rete e non usa una shell per i suoi comandi. Lancia solo il programma `nexgen`, con argomenti fissi in un elenco, e solo i comandi qui sotto: sono scritti in `src/commands.ts`, e un test controlla che questo elenco e quel file coincidano.

I nomi di server, skill e CLI che arrivano dal motore vengono controllati prima di diventare un argomento: lettere, cifre, punto, trattino e trattino basso, e per le CLI i nomi letti da `nexgen plan --json` (`per_cli`). L'impostazione **Percorso di nexgen** accetta solo un file che si chiama `nexgen`, `nexgen.cmd`, `nexgen.exe` o `nexgen.bat`.

Comandi che leggono soltanto:

    nexgen info --json --no-doctor
    nexgen doctor --json --summary
    nexgen plan --json
    nexgen mcp plan --json
    nexgen mcp plan --inside --json
    nexgen update --check --json
    nexgen skills update --check --json
    nexgen mcp update --check --json
    nexgen orca plan --json
    nexgen secret status --json
    nexgen skills update --show NOME --json
    nexgen mcp update --show NOME --json
    nexgen mcp target NOME --cli CLI on|off --json --dry-run
    nexgen skill target NOME --cli CLI on|off --json --dry-run
    nexgen mcp remove NOME --json --dry-run
    nexgen mcp add NOME ... --json --dry-run
    nexgen mcp exposure NOME eager|lazy --json --dry-run
    nexgen skill add NOME ... --json --dry-run
    nexgen skill remove NOME --json --dry-run

Comandi che cambiano qualcosa, e partono solo dopo che la persona ha confermato nel pannello:

    nexgen mcp target NOME --cli CLI on|off --json
    nexgen skill target NOME --cli CLI on|off --json
    nexgen mcp remove NOME --json
    nexgen mcp add NOME ... --json
    nexgen mcp exposure NOME eager|lazy --json
    nexgen skill add NOME ... --json
    nexgen skill remove NOME --json
    nexgen skills update --approve NOME --json
    nexgen mcp update --approve NOME --json
    nexgen update --yes --json

Altro il plugin non lancia. L'unico file che legge fuori da `nexgen` è `agent-guard-liveness`, nella cartella di stato del motore, per sapere quando è finito l'ultimo giro.

## Dal telefono

Chiedi al bot della macchina di mostrare prima l'anteprima e attendere la tua conferma prima di ogni modifica.
Sostituisci i segnaposto con i dati reali, senza scrivere valori segreti in chat.

| Azione del pannello | Frase da scrivere al bot | Comando |
| --- | --- | --- |
| Stato e controllo macchina | Mostrami stato e controllo NeXgen. | `nexgen info --json --no-doctor`, `nexgen doctor --json --summary`, `nexgen plan --json` |
| Preparazione Orca | Mostrami i passi per preparare Orca. | `nexgen orca plan --json` |
| Elenco strumenti e chiavi mancanti | Mostrami server, skill e nomi delle chiavi mancanti. | `nexgen info --json --no-doctor`, `nexgen mcp plan --json`, `nexgen secret status --json` |
| Guarda dentro lazy-mcp | Cosa c'è dentro lazy-mcp? Cosa non uso mai? | `nexgen mcp plan --inside --json` |
| Monta un server direttamente o rimettilo dietro il gateway | Anteprima, poi chiedimi conferma per montare NOME direttamente (o dietro il gateway). | `nexgen mcp exposure NOME eager` oppure `lazy`, prima con `--dry-run --json`, poi con `--json` |
| Accendi o spegni un server | Anteprima, poi chiedimi conferma per accendere o spegnere NOME su CLI. | `nexgen mcp target NOME --cli CLI on` oppure `off`, prima con `--dry-run --json`, poi con `--json` |
| Accendi o spegni una skill | Anteprima, poi chiedimi conferma per accendere o spegnere la skill NOME su CLI. | `nexgen skill target NOME --cli CLI on` oppure `off`, prima con `--dry-run --json`, poi con `--json` |
| Aggiungi un server MCP | Prepara il server NOME con comando o indirizzo e CLI indicate, mostrami l'anteprima e chiedimi conferma. | `nexgen mcp add NOME --targets CLI --command COMANDO --json --dry-run`, poi senza `--dry-run`; per HTTP usa `--url INDIRIZZO` |
| Togli un server MCP | Mostrami cosa cambia togliendo NOME e chiedimi conferma. | `nexgen mcp remove NOME --dry-run --json`, poi `nexgen mcp remove NOME --json` |
| Aggiungi una skill / Add a skill | Mostrami l'anteprima per aggiungere NOME da ORIGINE sulle CLI scelte, poi chiedimi conferma. / Preview adding NAME from SOURCE for the selected CLIs, then ask for confirmation. | `nexgen skill add NOME --source ORIGINE --cli CLI --dry-run --json`, poi senza `--dry-run`; se è in attesa, mostra il giudizio e chiedi conferma distinta prima di aggiungere `--approve`. |
| Togli una skill / Remove a skill | Mostrami cosa cambia togliendo la skill NOME e chiedimi conferma. / Preview removing skill NAME and ask for confirmation. | `nexgen skill remove NOME --dry-run --json`, poi `nexgen skill remove NOME --json`. |
| Controlla aggiornamenti | Controlla aggiornamenti del motore, delle skill e dei server. | `nexgen update --check --json`, `nexgen skills update --check --json`, `nexgen mcp update --check --json` |
| Vedi aggiornamento di una voce | Mostrami cosa cambia per la skill o il server NOME. | `nexgen skills update --show NOME --json` oppure `nexgen mcp update --show NOME --json` |
| Approva aggiornamento di una voce | Dopo avermi mostrato le modifiche, chiedimi conferma per aggiornare NOME. | `nexgen skills update --approve NOME --json` oppure `nexgen mcp update --approve NOME --json` |
| Aggiorna il motore | Controlla la nuova versione e chiedimi conferma prima di aggiornare il motore. | `nexgen update --check --json`, poi `nexgen update --yes --json` |

## Aspetto

I pannelli usano solo i componenti di Orca e i suoi colori di tema, in chiaro e in scuro: un pannello "components" non può caricare caratteri né fogli di stile, quindi il carattere del sito (Manrope, blu-nero, italiano diretto) passa dai testi, dalla gerarchia e dalla spaziatura, non dai colori. Una colonna sola, niente tabelle larghe, nessun caricamento dalla rete.
