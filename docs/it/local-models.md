# Modelli locali, uno alla volta

🇬🇧 [English](../local-models.md)

Un PC con una scheda video da 12 GB tiene UN modello locale alla volta. I modelli locali servono per i dati
delicati che non devono uscire dall'azienda e per i lavori leggeri che non devono consumare un piano. Orca non lo
sa: un bot locale è un agente OpenCode con un modello locale, un server spento fa fallire il turno con un errore
di connessione e due bot su due modelli si caricherebbero entrambi. `nexgen local` è il pezzo piccolo che lo impedisce.

## Il file

Uno per macchina, fuori dal repository e dal Vault condiviso: `~/.config/nexgen/local-models.yaml`
(`NEXGEN_LOCAL_MODELS` indica un altro file). Copia `03-INFRA/agent-universal-layer/templates/local-models.yaml.example`.
Ogni modello ha `name`, `start` (un elenco: programma e argomenti), `stop` (un elenco, facoltativo: senza, nexgen
ferma il processo che ha avviato), `health` (un indirizzo locale che risponde quando il modello è pronto),
`opencode_model` e una `note` facoltativa. Un comando scritto come stringa unica è rifiutato: niente passa da una shell.

## I comandi

Tutti accettano `--json` e stampano un solo oggetto JSON valido, anche in errore. Nessuno fa domande o mette in coda.

- `nexgen local status`: sola lettura. Quale modello dichiarato risponde, quale è in uso e fino a quando. `safe` è falso,
  con i modelli nominati in `running_together` o `outside_the_lock` e il rimedio in `problems`, quando due rispondono
  insieme o ne risponde uno che `nexgen local use` non tiene (avviato a mano, o con l'uso scaduto). Un bot locale lo
  legge prima di ogni lavoro.
- `nexgen local use <nome> [--minutes N] [--force]`: sotto un solo blocco per macchina. Se `<nome>` risponde già,
  rinnova l'uso ed esce. Altrimenti ferma il modello che risponde, avvia `<nome>` staccato dal terminale, aspetta
  `health` e lo dice. Se non parte, ferma ciò che ha avviato e mostra le ultime righe del log.
- `nexgen local stop`: ferma il modello che risponde e libera l'uso.

"In uso" vuol dire che `use` segna il modello come occupato per N minuti (predefinito 15), rinnovati a ogni `use`
dello stesso modello. Un `use` di un ALTRO modello mentre il primo è occupato e risponde è rifiutato con codice 3 e
una riga ("in uso da ... fino alle ..."), a meno di `--force`. Un modello morto o un uso scaduto non tengono niente.
Codici: 0 fatto, 1 fallito, 2 dichiarazione o argomenti sbagliati, 3 rifiutato (occupato, o un altro `use` in corso).

## Cosa è garantito

Un modello alla volta è garantito solo per chi passa da `nexgen local use`. Il blocco non ferma un modello avviato a
mano o da un altro programma, e non ferma nemmeno quello rimasto acceso dopo la scadenza dell'uso. Questi vengono
solo segnalati: da `nexgen local status` e da `nexgen doctor`.

## La regola per un bot su un modello locale

Primo passo di ogni turno: `nexgen local use <nome> --json`. Se è rifiutato, dillo alla persona e non insistere.

Il doctor controlla il file solo se esiste: valido, programmi di avvio trovati, nessuna coppia che risponde insieme e nessun modello che risponde fuori dal blocco.
Log di ogni modello: `~/.local/state/nexgen/local-lane/models/<nome>.log`.
