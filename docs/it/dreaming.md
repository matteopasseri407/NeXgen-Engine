# Dreaming

[English](../en/dreaming.md)

Dreaming passa in rassegna le note del Vault e la memoria dei bot.
Controlla le note cambiate e, a rotazione, un gruppo di note vecchie, dieci per volta con le impostazioni iniziali.
Ripara i collegamenti con una destinazione certa prima di consultare il modello.
Per ogni fatto candidato cerca in tutto il testo di ogni nota le frasi che parlano della stessa cosa e le passa al modello, da un massimo di tre note.
Il modello giudica il fatto nel merito e propone di aggiungerlo a una nota esistente, creare una nota per un argomento nuovo oppure lasciarlo com'è.
Senza il modello, Dreaming rifiuta una proposta che punta alla memoria di un bot o a un percorso fuori dal Vault, che contiene solo un rimando a un file privato di memoria o che ripete un fatto già scritto in una qualsiasi nota; il diario scrive il motivo.
Un fatto conta come ripetuto quando una frase ha lo stesso soggetto e le stesse date e cifre.
Se il soggetto coincide e una data o una cifra è diversa, la proposta diventa un conflitto: il diario mostra le due frasi e la nota, e non scrive niente.
Il controllo confronta le parole, quindi una riformulazione che non ne condivide nessuna può ancora passare: leggi la proposta prima di approvarla.
Quando il modello fallisce, il diario tiene il codice di uscita e una coda corta e ripulita del testo d'errore, e dice in parole semplici se è finito il limite d'uso.
Prima di unire o archiviare una nota il modello viene interrogato di nuovo con il testo intero delle note coinvolte, a parti di 12.000 caratteri, al massimo quattro, e ogni parte deve dire di sì. Se la nota è più lunga o manca un sì chiaro, non propone niente e il diario scrive il motivo.
Un'operazione su una nota già proposta o rifiutata non torna finché una delle sue note non cambia. Il registro sono le proposte salvate: per eseguirne una rimasta in sospeso usa il suo ID.
Le righe identiche compaiono una volta sola con l'elenco degli autori.
La memoria dei bot è in sola lettura. Dreaming copia i fatti approvati nel Vault e lascia gli originali al loro posto.
Le cartelle e le etichette sensibili sono escluse dalla richiesta al modello.

## Configurazione

Copia il [file di esempio](../../03-INFRA/agent-universal-layer/dreaming.yaml) nello stesso percorso dentro il Vault, oppure usa `--config PERCORSO` per scegliere un file locale.
Imposta `model.command` con gli argomenti del comando che avvia il modello.

```yaml
model:
  command: [claude, -p, --model, claude-haiku-5-5, --output-format, json, --tools=, --disable-slash-commands, --strict-mcp-config, --no-session-persistence, --system-prompt, "You answer with one JSON array only."]
```

Nella prova dal vero questo esempio è partito senza strumenti e ha usato circa 1.500 token oltre al testo raccolto.
Va bene qualsiasi comando che legga dallo standard input e restituisca un array JSON sullo standard output.
Se la lista è vuota, Dreaming resta spento.
Quando configuri un comando, `nexgen doctor` controlla che l'eseguibile sia disponibile.

Il valore iniziale `proponi` salva le proposte e aspetta una conferma.
Se più computer condividono il Vault, attiva Dreaming **su uno solo**, quello che ospita la copia scrivibile.
Se la configurazione del Vault è condivisa, usa un file locale o `NEXGEN_DREAM_CONFIG`.
Il ruolo Automations propone un controllo notturno e avvia Dreaming solo quando trova lavoro.

| Comando | Comportamento |
|---|---|
| `nexgen vault dream --check` | Controlla se c'è lavoro senza avviare il modello. Esce con 0 se c'è lavoro, con 1 se non c'è niente da fare o Dreaming è spento, con 2 se il controllo si rompe. L'errore finisce anche nel diario. |
| `nexgen vault dream --dry-run` | Salva una proposta anche su un computer configurato per applicare in automatico. |
| `nexgen vault dream` | Esegue un giro nella modalità configurata. |
| `nexgen vault dream --last` | Mostra l'ultima pagina del diario con operazioni eseguite, rifiutate e in attesa. |
| `nexgen vault dream apply --proposal ID` | Applica la proposta salvata senza richiamare il modello. Rifiuta ogni operazione che riguarda una nota cambiata dopo la proposta. |

Aggiungi `--json` per leggere il risultato da un altro programma.
Il diario registra le chiamate al modello di ogni passata e i token in ingresso e in uscita, se il comando li stampa: con `claude -p` serve `--output-format json`, altrimenti va bene una risposta in formato OpenAI. In caso contrario risultano non comunicati.
Il diario e le proposte restano nella cartella di stato locale del motore sotto `dreaming/`.
Con `limits.backlog_notes` regoli la rotazione, con `limits.notes` il numero di note cambiate e con `limits.operations` e `limits.rows` i limiti di lavoro e di lettura della memoria.
Il limite iniziale è di venti candidati dalla memoria per passata.
Puoi scegliere le cartelle di destinazione con `archive_root` e `promote_folder` e le esclusioni con `exclude.folders`, `exclude.prefixes`, `exclude.tags` e `exclude.bots`.

## Come applica le modifiche

Il motore scrive in una copia Git isolata senza `origin`, con un commit per operazione e uno per il registro dei riordini.
Controlla che la copia sia pulita, la storia lineare e i file modificati quelli previsti.
Dreaming rifiuta lo spostamento di note che ricevono collegamenti e le modifiche che creerebbero collegamenti rotti.
Quando la pubblicazione è configurata, Dreaming invia al remoto del Vault i commit verificati senza riscrivere la storia, poi fa avanzare il Vault locale se il ramo e i file di lavoro coincidono ancora con il punto di partenza.
Con `GROOM_NOPUSH=1` i commit verificati restano locali.
Un'unione viene rifiutata se una frase della nota assorbita con date, cifre, percorsi, comandi o collegamenti non si ritroverebbe nella nota che resta; il diario elenca le frasi.
Quando aggiunge un fatto a una nota esistente, Dreaming accoda una riga con la data e i bot autori.
