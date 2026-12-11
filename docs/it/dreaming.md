# Dreaming

[English](../en/dreaming.md)

Dreaming passa in rassegna le note del Vault e la memoria dei bot.
Controlla le note cambiate e, a rotazione, un gruppo di note vecchie, dieci per volta con le impostazioni iniziali.
Ripara i collegamenti con una destinazione certa e prepara una sola nota per i fatti identici salvati da più bot.
Quando una decisione richiede giudizio, il modello configurato riceve una selezione di estratti e restituisce un piano.
I fatti registrati da più bot appaiono per primi, anche se cambiano date, maiuscole o punteggiatura.
Con le impostazioni iniziali Dreaming propone un fatto per la promozione solo dopo che due bot diversi lo hanno registrato.
Con `promote.min_bots: 1` entrano anche i fatti di un solo bot e le sue note per argomento.
Le cartelle e le etichette sensibili sono escluse dalla richiesta al modello.

## Configurazione

Copia il [file di esempio](../../03-INFRA/agent-universal-layer/dreaming.yaml) nello stesso percorso dentro il Vault, oppure usa `--config PERCORSO` per scegliere un file locale.
Imposta `model.command` con gli argomenti del comando che avvia il modello.

```yaml
model:
  command: [claude, -p, --model, claude-haiku-5-5, --tools=, --disable-slash-commands, --strict-mcp-config, --no-session-persistence, --system-prompt, "You answer with one JSON array only."]
```

Nella prova dal vero questo esempio è partito senza strumenti e ha usato circa 1.500 token oltre al testo raccolto.
Va bene qualsiasi comando che legga dallo standard input e restituisca un array JSON sullo standard output.
Se la lista è vuota, Dreaming resta spento.
Quando configuri un comando, `nexgen doctor` controlla che l'eseguibile sia disponibile.

Il valore iniziale `proponi` salva le proposte e aspetta una conferma.
Attiva `mode: applica` su **un solo computer per Vault**, quello che ospita la copia scrivibile.
Se più computer condividono la configurazione, seleziona `applica` solo lì con un file locale o con `NEXGEN_DREAM_CONFIG`.
Il ruolo Automations propone un controllo notturno e avvia Dreaming solo quando trova lavoro.

| Comando | Comportamento |
|---|---|
| `nexgen vault dream --check` | Controlla se c'è lavoro senza avviare il modello. Esce con 0 se trova qualcosa. |
| `nexgen vault dream --dry-run` | Salva una proposta anche su un computer configurato per applicare in automatico. |
| `nexgen vault dream` | Esegue un giro nella modalità configurata. |
| `nexgen vault dream --last` | Mostra l'ultima pagina del diario con operazioni eseguite, rifiutate e in attesa. |
| `nexgen vault dream apply --proposal ID` | Applica la proposta salvata senza richiamare il modello. Rifiuta ogni operazione che riguarda una nota cambiata dopo la proposta. |

Aggiungi `--json` per leggere il risultato da un altro programma.
Il diario e le proposte restano nella cartella di stato locale del motore sotto `dreaming/`.
Con `limits.backlog_notes` regoli la rotazione, con `limits.notes` il numero di note cambiate e con `limits.operations` e `limits.rows` i limiti di lavoro e di lettura della memoria.
Puoi scegliere le cartelle di destinazione con `archive_root` e `promote_folder` e le esclusioni con `exclude.folders`, `exclude.prefixes`, `exclude.tags` e `exclude.bots`.

## Come applica le modifiche

Il motore scrive in una copia Git isolata senza `origin`, con un commit per operazione e uno per il registro dei riordini.
Controlla che la copia sia pulita, la storia lineare e i file modificati quelli previsti.
Dreaming rifiuta lo spostamento di note che ricevono collegamenti e le modifiche che creerebbero collegamenti rotti.
Quando la pubblicazione è configurata, Dreaming invia al remoto del Vault i commit verificati senza riscrivere la storia, poi fa avanzare il Vault locale se il ramo e i file di lavoro coincidono ancora con il punto di partenza.
Con `GROOM_NOPUSH=1` i commit verificati restano locali.
Solo dopo la promozione locale Dreaming chiede a Orca di togliere la riga promossa dalla memoria del bot, entro il limite della passata.
Il diario segnala se Orca non ha confermato la rimozione.
