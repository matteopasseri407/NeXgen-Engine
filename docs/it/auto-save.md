# Salvare da solo

🇬🇧 [English](../auto-save.md)

Non dovresti dover dire "ricordati questo". Quando decidi qualcosa, cambi direzione, o un lavoro lungo produce un fatto
che vale la pena tenere, il bot lo scrive nel Vault nello stesso turno e ti dice in una riga cosa ha salvato. Il Vault
è fatto di Markdown in Git: lo puoi leggere e puoi annullare ogni modifica.

## La regola

Due righe nelle istruzioni che ogni assistente legge:

- **Salva senza che te lo chiedano.** Una decisione, una direzione nuova, il rapporto di un worker: scrivilo subito nella sua nota.
- **Correggi ciò che contraddice.** Cerca le note che il fatto nuovo rende sbagliate, poi correggile o segnale come
  sostituite. Le note si archiviano, non si cancellano.

## I promemoria

In una sessione lunga una regola si può dimenticare, quindi il motore aggiunge alcuni piccoli promemoria. A decidere cosa
vale la pena salvare resta il modello: nessun gancio chiama un modello, e un gancio che fallisce tace.

| Momento | Cosa succede |
|---|---|
| La sessione comincia | L'assistente riceve un breve riepilogo dal Vault (Claude Code, Antigravity, DeepSeek Harness). |
| La conversazione viene accorciata | A Claude Code si dice di elencare nel riassunto ciò che non è salvato, e di salvare subito dopo. OpenCode chiede al riassunto lo stesso elenco. Codex mostra prima una riga a schermo. |
| Il primo turno che finisce dopo un riassunto | Claude Code e Codex: se dal riassunto non è stato scritto niente nel Vault, il turno viene trattenuto una volta e si chiede di salvare, oppure di dire in una riga che non c'è niente da salvare. Mai mentre un gancio sta già trattenendo il turno. |
| Finisce un turno | Dopo almeno 40 chiamate a strumenti dall'ultima scrittura riuscita nel Vault (o dall'inizio) si chiede di salvare; di nuovo ogni altre 40 chiamate, al massimo 4 volte. Ogni scrittura riuscita fa ripartire il conteggio e le 4 volte. |
| Chat di un bot Orca | Nessun promemoria di salvataggio alla fine del turno o dopo un riassunto. La chat del bot si riconosce da `bot.json` e `SOUL.md` nella cartella di lavoro. Ogni altra chat di Orca, quella di una persona compresa, riceve i promemoria alla stessa soglia di qualsiasi altra sessione: Orca imposta le sue variabili d'ambiente in ogni chat, quindi non distinguono un worker. |

Ogni promemoria è una frase breve che comincia con `NeXgen:`, nella lingua del motore (italiano o inglese); che cosa
conta come fatto durevole resta nelle regole e nella skill `vault-save`. Le frasi le scrive `nexgen sync` nel file di
impostazioni dei promemoria. All'inizio di una sessione Claude Code le mette nel contesto dell'assistente senza
mostrarle in chat. Prima di un riassunto e alla fine di un turno Claude Code non ha un canale nascosto, quindi la frase
la puoi leggere, e per il riassunto stampa anche una sua riga con il comando del gancio, che il motore non può spegnere.

| Assistente | Inizio | Prima dell'accorciamento | Fine | Provato con il programma vero |
|---|---|---|---|---|
| Claude Code | sì, in una sessione ripresa e dopo un riassunto | sì (istruzioni per il riassunto) | sì | l'inizio di una sessione ripresa e la fine; non è stata provata una sessione vera di bot |
| Codex | no | il messaggio arriva a schermo, non al modello | sì (accetta i nuovi hook una volta in `/hooks`) | la fine |
| OpenCode | non ha l'hook | sì (lo legge solo la richiesta di riassunto) | sì (il promemoria è un'istruzione di sessione, letta al passo successivo) | il gancio del riassunto scatta; la fine del turno e l'elenco nel riassunto non sono provati con un modello vero |
| Antigravity | sì, in una sessione nuova e in una ripresa con `--conversation` | non ha l'hook | sì | l'inizio e la fine |
| DeepSeek Harness | sì, in una sessione ripresa | non ha l'hook | sì | la fine |
| OpenClaw | no | no | no | niente da provare |

Chi conta il lavoro e cosa è coperto:

| Assistente | Fine del turno | Una richiesta dopo il riassunto | Nell'elenco dei non salvati | Conteggio preso da |
|---|---|---|---|---|
| Claude Code | gancio `Stop` | sì | sì | il registro della sessione |
| Codex | gancio `Stop` | sì | sì | il registro della sessione |
| OpenCode | eventi `session.idle` e `session.execution.*` | no | sì | il gancio degli strumenti del plugin |
| Antigravity | gancio `Stop` | no: non documenta un evento per il riassunto, resta il solo promemoria | sì | il registro della sessione |
| DeepSeek Harness | gancio `Stop`, nei profili con il ponte | no | solo dove la sandbox lascia scrivere il gancio | il registro della sessione |
| OpenClaw | nessuno | no | no | non si conta |

Una chat lunga non rallenta la fine del turno: il gancio salva dove si è fermato a leggere il registro e legge solo ciò
che si è aggiunto. Fa eccezione DeepSeek Harness, dove il gancio non può salvare quella posizione e legge il registro
per intero.

DeepSeek Harness ha questi promemoria solo nei profili con il suo ponte facoltativo dei ganci: vedi
[clis.md](clis.md). `nexgen doctor` dice in una riga quali assistenti di quel computer restano senza promemoria a fine
sessione, e avvisa, per nome, sui bot di Orca il cui agente non ne ha (letti da `orca bot list`; senza Orca tace).

«Provato» vuol dire che una sessione vera l'ha mostrato. Dove la tabella dice che il messaggio arriva a schermo, il
promemoria lo vedi tu ma l'assistente no, quindi non salva nulla per questo. Dove l'hook non esiste, l'unica protezione è
la regola nelle istruzioni.

## Funziona?

Il motore non tiene un conteggio delle scritture nel Vault per sessione. Cosa puoi leggere:

- **I salvataggi avvengono.** Ogni nota scritta con gli strumenti del Vault è un commit Git nel Vault, quindi
  `git -C <il tuo Vault> log --since="7 days ago" --oneline` è l'elenco vero di ciò che è stato salvato, con le date.
  Una settimana di lavoro senza commit vuol dire che la regola non viene seguita.
- **Sessioni che dovevano salvare e non l'hanno fatto.** `nexgen vault unsaved` le elenca (`--json` per un bot).
  Ognuna è una sessione oltre soglia dall'ultima scrittura riuscita nel Vault: data, assistente, sessione, cartella di
  lavoro, numero di chiamate da quella scrittura e dove sta il suo registro, mai il contenuto. Una scrittura riuscita
  chiude la voce, che si riapre se la sessione supera di nuovo la soglia. Quando un bot ha letto il registro e scritto
  nel Vault ciò che mancava, `nexgen vault unsaved --done <id>` la chiude. `nexgen doctor` dice quante aspettano e avvisa
  quando la più vecchia ha più di 7 giorni. Quante volte ogni sessione è stata avvisata sta nella cartella
  `save-reminder` della cartella di stato del motore.

Per fare quell'elenco non si chiama nessun modello, e niente distilla una sessione da solo: lo fa un bot o una persona.

**Cosa l'elenco non copre.** Si scrive alla fine di un turno, quindi non vede: DeepSeek Harness senza il ponte dei
ganci, e con il ponte solo dove la sandbox del gancio lo lascia scrivere nella cartella di stato; Codex finché non
accetti i ganci in `/hooks`; OpenClaw; una sessione chiusa o caduta prima della fine del suo primo turno; i subagenti
di OpenCode.

## Controllarlo, spegnerlo

`nexgen doctor` ha una riga per questo: acceso o spento, e quali promemoria ha ogni assistente. Esegue anche ogni script una volta, con un evento che non cambia niente, e segnala quello mancante o rotto. Per spegnerli tutti,
scrivi `save_reminders: false` nel tuo Vault, in `03-INFRA/agent-universal-layer/permissions/manifest.yaml`; il prossimo `nexgen sync`
toglie solo ciò che aveva aggiunto il motore. `save_reminder_tool_calls` nello stesso file cambia il 40.

## Ciò che un worker di Orca lascia

La pulizia di ciò che un worker di Orca crea viaggia sugli stessi ganci e ha il suo interruttore, acceso di serie:
`worker_cleanup: false` nello stesso file. Spegnere i promemoria non la spegne. La cartella temporanea di un worker è
`nexgen/<handle>` nella cartella temporanea del sistema, oppure `nexgen-<uid>/<handle>` dove quella cartella è condivisa
tra utenti. Su Linux il programma che aspetta la consegna gira come breve servizio `systemd --user` (riceve solo poche
variabili di cartelle e programmi), così la chiusura del terminale del worker non lo termina. Finché Orca tiene il
terminale di un worker, i suoi programmi e la sua cartella restano. L'attesa parte quando finisce il turno del worker; in
OpenCode anche dal comando che manda `worker_done`. Negli altri assistenti, se il coordinatore rilascia il terminale
prima che il turno sia finito, niente la avvia e la cartella resta finché non la toglie l'avvio del worker successivo.
In OpenCode la cartella nasce al primo comando di shell dell'agente, che la riceve come
`TMPDIR`; un file scritto in `/tmp` nominando quel percorso non viene tolto.

## Un'installazione esistente

Un'installazione fatta prima di questa regola non la riceve da sola: il doctor legge la copia delle regole che sta nel
tuo Vault. Avvisa con `bootstrap.rules_newer`, nominando le regole mancanti, dando le righe da aggiungere e stampando il comando che salva il tuo file come `AGENTS.before-core.md`, prende l'`AGENTS.md`
del motore (in `instructions/`) con il suo elenco di regole, e ti lascia rimettere le tue righe. Il motore non sovrascrive mai il tuo file.

## Skill che aiutano

`vault-save` salva un fatto su richiesta e controlla cosa contraddice. `vault-close` chiude una sessione scrivendo ciò
che resta. `vault-groom` mette in ordine note vecchie o doppie: mostra prima un'anteprima e non cambia niente finché
non confermi.
