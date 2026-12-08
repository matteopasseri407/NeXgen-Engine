# Il pannello in Orca

🇬🇧 [English](../panel.md)

Su un computer con lo schermo, NeXgen aggiunge due pannelli alla barra di destra di Orca. Mostrano in un posto solo le
stesse cose che ti dice il bot, e usano gli stessi comandi: niente di ciò che fa il pannello è nascosto al motore.

## Installarlo

`nexgen orca plan` ha un passo `panel`. È l'unico passo che approvi tu: Orca chiede, tu decidi. Il plugin è la cartella
`orca-plugin/` del motore. Serve `nexgen` installato sullo stesso computer; se il pannello non lo trova, scrivi il suo
percorso nell'impostazione del plugin "Percorso di nexgen".

Un aggiornamento del motore non aggiorna il pannello dentro Orca. Se Orca ne ha uno più vecchio, il passo `panel` torna
da fare e `nexgen doctor` avvisa, entrambi con il comando da lanciare.

## NeXgen: stato

- La versione del motore, l'ultimo allineamento, il verdetto del doctor e quante voci vede ogni CLI.
- **Aggiornamenti**: se c'è un motore più nuovo, con un bottone Aggiorna che mostra i passi mentre avanzano. Le skill e
  i server di terzi sono elencati come aggiornati, in attesa o ritirati; per uno in attesa vedi cosa cambia, poi approvi.
- **Preparazione di Orca**: i passi di `nexgen orca plan`, ognuno fatto, da fare o non necessario qui, con la riga da
  copiare quando il passo tocca a te. Nessun bottone crea bot: un bot nasce solo dalla sua scheda in Orca.

## NeXgen: strumenti

Un solo elenco di server e skill, con un interruttore per ognuna delle CLI che il motore serve. Orca mostra lo stesso server una
volta per CLI; qui compare una volta sola, con le CLI in colonna. Un clic chiede al motore cosa cambierebbe
(`--dry-run`), lo dice in una frase, aspetta il tuo sì e solo allora scrive.

La scheda di `lazy-mcp` si apre in un gruppo con ogni server dietro il gateway: a cosa serve, chiamate e ultimo uso
su questa macchina, le variabili che gli mancano per nome, i nomi degli strumenti già noti e un interruttore che lo
monta direttamente (con anteprima e il tuo sì). Aprirla non avvia nessun server.

## Cosa può lanciare il plugin

Non apre nessuna connessione di rete e non usa una shell. Lancia solo `nexgen`, con argomenti fissi, e solo questi comandi:

- Solo lettura: `nexgen info --json`, `nexgen doctor --json --summary`, `nexgen plan --json`, `nexgen mcp plan --json`,
  `nexgen mcp plan --inside --json`, `nexgen update --check --json`, `nexgen skills update --check --json`, `nexgen mcp update --check --json`,
  `nexgen orca plan --json`, e le forme `--show` e `--dry-run` dei comandi qui sotto.
- Dopo la tua conferma nel pannello: `nexgen mcp exposure`, `nexgen mcp target`, `nexgen skill target`, `nexgen skills update --approve` e
  `nexgen mcp update --approve`, ognuno con `--json`.

I nomi che arrivano dal motore sono controllati prima di diventare un argomento. L'elenco è in
`orca-plugin/src/commands.ts`, e un test tiene uguali l'elenco e il file.
