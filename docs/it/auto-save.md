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

In una sessione lunga una regola si può dimenticare, quindi il motore aggiunge tre piccoli promemoria. Parlano soltanto,
non bloccano mai, e tacciono se qualcosa va storto.

| Momento | Cosa succede |
|---|---|
| La sessione comincia | L'assistente riceve un breve riepilogo dal Vault (Claude Code, Antigravity, DeepSeek Harness). |
| Prima che la conversazione venga accorciata | Una riga gli ricorda di salvare prima ciò che conta. |
| La sessione finisce | Se ha fatto almeno 15 chiamate a strumenti e non ha scritto niente nel Vault, una riga gli chiede di salvare. |

| Assistente | Inizio | Prima dell'accorciamento | Fine | Provato con il programma vero |
|---|---|---|---|---|
| Claude Code | sì | sì | sì | tutti e tre |
| Codex | no | il messaggio arriva a schermo, non al modello | sì (accetta i nuovi hook una volta in `/hooks`) | la fine |
| OpenCode | non ha l'hook | sì | non ha l'hook | prima dell'accorciamento |
| Antigravity | sì, in una sessione nuova (non con `--resume`) | non ha l'hook | sì | non provato: gli hook sono scritti dalla sua documentazione e non li abbiamo visti funzionare |
| DeepSeek Harness | sì, in una sessione ripresa | non ha l'hook | sì | la fine |
| OpenClaw | no | no | no | niente da provare |

DeepSeek Harness ha questi promemoria solo nei profili con il suo ponte facoltativo dei ganci: vedi
[clis.md](clis.md). `nexgen doctor` dice in una riga quali assistenti di quel computer restano senza promemoria a fine
sessione.

«Provato» vuol dire che una sessione vera l'ha mostrato. Dove la tabella dice che il messaggio arriva a schermo, il
promemoria lo vedi tu ma l'assistente no, quindi non salva nulla per questo. Dove l'hook non esiste, l'unica protezione è
la regola nelle istruzioni.

## Funziona?

Oggi il motore **non** tiene un conteggio delle scritture nel Vault per sessione, quindi non c'è un numero da leggere.
Esistono due segnali indiretti:

- **I salvataggi avvengono.** Ogni nota scritta con gli strumenti del Vault è un commit Git nel Vault, quindi
  `git -C <il tuo Vault> log --since="7 days ago" --oneline` è l'elenco vero di ciò che è stato salvato, con le date.
  Una settimana di lavoro senza commit vuol dire che la regola non viene seguita.
- **Sessioni che dovevano salvare e non l'hanno fatto.** Ogni volta che scatta il promemoria di fine sessione lascia un
  file vuoto in una cartella `save-reminder` dentro la cartella di stato del motore. Il numero di file è un minimo delle
  sessioni con 15 o più chiamate a strumenti e nessuna scrittura (conta solo gli assistenti con l'hook di fine, e una
  volta per sessione).

Se entrambi tacciono, `nexgen doctor` dice comunque se i promemoria sono installati. Un conteggio vero per sessione
sarebbe una funzione nuova: qui non è promesso.

## Controllarlo, spegnerlo

`nexgen doctor` ha una riga per questo: acceso o spento, e quali promemoria ha ogni assistente. Per spegnerli tutti,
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
