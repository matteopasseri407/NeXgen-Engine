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
| La sessione comincia | L'assistente riceve un breve riepilogo dal Vault (Claude). |
| Prima che la conversazione venga accorciata | Una riga gli ricorda di salvare prima ciò che conta. |
| La sessione finisce | Se ha fatto almeno 15 chiamate a strumenti e non ha scritto niente nel Vault, una riga gli chiede di salvare. |

| Assistente | Promemoria che riceve |
|---|---|
| Claude Code | inizio, prima dell'accorciamento, fine |
| Codex | prima dell'accorciamento, fine (accetta i nuovi hook una volta in `/hooks`) |
| Antigravity | solo la fine |
| OpenCode | solo prima dell'accorciamento |

## Controllarlo, spegnerlo

`nexgen doctor` ha una riga per questo: acceso o spento, e quali promemoria ha ogni assistente. Per spegnerli tutti,
scrivi `save_reminders: false` nel tuo Vault, in `03-INFRA/agent-universal-layer/permissions/manifest.yaml`; il prossimo `nexgen sync`
toglie solo ciò che aveva aggiunto il motore. `save_reminder_tool_calls` nello stesso file cambia il 15.

## Un'installazione esistente

Un'installazione fatta prima di questa regola non la riceve da sola: il doctor legge la copia delle regole che sta nel
tuo Vault. Avvisa con `bootstrap.rules_newer`, elencando le righe mancanti, e il rimedio è copiarle dall'`AGENTS.md`
del motore, in `instructions/`. Il tuo file non viene mai sovrascritto.

## Skill che aiutano

`vault-save` salva un fatto su richiesta e controlla cosa contraddice. `vault-close` chiude una sessione scrivendo ciò
che resta. `vault-groom` mette in ordine note vecchie o doppie: mostra prima un'anteprima e non cambia niente finché
non confermi.
