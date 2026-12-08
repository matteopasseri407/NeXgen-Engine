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

In una sessione lunga una regola si può dimenticare, quindi il motore aggiunge alcuni piccoli promemoria. Parlano soltanto,
non bloccano mai, e tacciono se qualcosa va storto.

| Momento | Cosa succede |
|---|---|
| La sessione comincia | L'assistente riceve un breve riepilogo dal Vault (Claude Code, Antigravity, DeepSeek Harness). |
| La conversazione viene accorciata | A Claude Code si chiede di salvare subito dopo. OpenCode chiede al riassunto di elencare ciò che non è salvato. Codex mostra prima una riga a schermo. |
| Finisce un turno | Dopo almeno 15 chiamate a strumenti e nessuna scrittura riuscita nel Vault, due righe gli chiedono di salvare; di nuovo ogni altre 30 chiamate, al massimo 4 volte per sessione. |

| Assistente | Inizio | Prima dell'accorciamento | Fine | Provato con il programma vero |
|---|---|---|---|---|
| Claude Code | sì, in una sessione ripresa e dopo un riassunto | no (glielo si chiede subito dopo il riassunto) | sì | l'inizio di una sessione ripresa e la fine; la richiesta dopo il riassunto non l'abbiamo ancora vista |
| Codex | no | il messaggio arriva a schermo, non al modello | sì (accetta i nuovi hook una volta in `/hooks`) | la fine |
| OpenCode | non ha l'hook | sì (lo legge solo la richiesta di riassunto) | non ha l'hook | il gancio scatta; l'elenco nel riassunto non è provato con un modello vero |
| Antigravity | sì, in una sessione nuova e in una ripresa con `--conversation` | non ha l'hook | sì | l'inizio e la fine |
| DeepSeek Harness | sì, in una sessione ripresa | non ha l'hook | sì | la fine |
| OpenClaw | no | no | no | niente da provare |

DeepSeek Harness ha questi promemoria solo nei profili con il suo ponte facoltativo dei ganci: vedi
[clis.md](clis.md). `nexgen doctor` dice in una riga quali assistenti di quel computer restano senza promemoria a fine
sessione.

«Provato» vuol dire che una sessione vera l'ha mostrato. Dove la tabella dice che il messaggio arriva a schermo, il
promemoria lo vedi tu ma l'assistente no, quindi non salva nulla per questo. Dove l'hook non esiste, l'unica protezione è
la regola nelle istruzioni.

## Funziona?

Il motore non tiene un conteggio delle scritture nel Vault per sessione. Cosa puoi leggere:

- **I salvataggi avvengono.** Ogni nota scritta con gli strumenti del Vault è un commit Git nel Vault, quindi
  `git -C <il tuo Vault> log --since="7 days ago" --oneline` è l'elenco vero di ciò che è stato salvato, con le date.
  Una settimana di lavoro senza commit vuol dire che la regola non viene seguita.
- **Sessioni che dovevano salvare e non l'hanno fatto.** `nexgen vault unsaved` le elenca (`--json` per un bot).
  Ognuna è una sessione oltre soglia senza scritture riuscite nel Vault: data, assistente, sessione, cartella di
  lavoro, numero di chiamate e dove sta il suo registro, mai il contenuto. Una scrittura arrivata più tardi nella stessa
  sessione la toglie. Quando un bot ha letto il registro e scritto nel Vault ciò che mancava,
  `nexgen vault unsaved --done <id>` la chiude. `nexgen doctor` dice quante aspettano e avvisa quando la più vecchia ha
  più di 7 giorni. Quante volte ogni sessione è stata avvisata sta nella cartella `save-reminder` della cartella di
  stato del motore.

Per fare quell'elenco non si chiama nessun modello, e niente distilla una sessione da solo: lo fa un bot o una persona.

**Cosa l'elenco non copre.** Lo scrive il gancio di fine turno, quindi non vede: OpenCode (non ha quel gancio);
DeepSeek Harness senza il ponte dei ganci, e con il ponte solo dove la sandbox del gancio lo lascia scrivere nella
cartella di stato; Codex finché non accetti i ganci in `/hooks`; OpenClaw; una sessione chiusa o caduta prima della
fine del suo primo turno. Non compare nemmeno una sessione che ha salvato una volta e poi ha continuato a lavorare.

## Controllarlo, spegnerlo

`nexgen doctor` ha una riga per questo: acceso o spento, e quali promemoria ha ogni assistente. Esegue anche ogni script una volta, con un evento che non cambia niente, e segnala quello mancante o rotto. Per spegnerli tutti,
scrivi `save_reminders: false` nel tuo Vault, in `03-INFRA/agent-universal-layer/permissions/manifest.yaml`; il prossimo `nexgen sync`
toglie solo ciò che aveva aggiunto il motore. `save_reminder_tool_calls` nello stesso file cambia il 15.

## Un'installazione esistente

Un'installazione fatta prima di questa regola non la riceve da sola: il doctor legge la copia delle regole che sta nel
tuo Vault. Avvisa con `bootstrap.rules_newer`, nominando le regole mancanti, dando le righe da aggiungere e stampando il comando che salva il tuo file come `AGENTS.before-core.md`, prende l'`AGENTS.md`
del motore (in `instructions/`) con il suo elenco di regole, e ti lascia rimettere le tue righe. Il motore non sovrascrive mai il tuo file.

## Skill che aiutano

`vault-save` salva un fatto su richiesta e controlla cosa contraddice. `vault-close` chiude una sessione scrivendo ciò
che resta. `vault-groom` mette in ordine note vecchie o doppie: mostra prima un'anteprima e non cambia niente finché
non confermi.
