# Aggiornare

🇬🇧 [English](../updating.md)

Si aggiornano tre tipi di cose: il motore, le skill e i server fatti da altri, e le tue note. Ognuno si muove a modo
suo, e niente cambia alle tue spalle tranne i piccoli aggiornamenti sicuri descritti qui sotto.

## Il motore

```bash
nexgen update --check     # guarda, non cambia niente, dice se c'è una versione più nuova
nexgen update --yes       # aggiorna; aggiungi --json per un bot
```

`--check` stampa cosa cambierebbe. `--yes` è il tuo sì: senza, e senza un terminale su cui rispondere, il comando si
ferma subito e stampa la riga da scrivere. Non aspetta mai una tastiera che non c'è.

Un aggiornamento procede a passi numerati ("3/6 Installo v4.0.0...") e ogni passo ha il suo tempo massimo. Prima
controlla la firma della versione, confronta il doctor prima e dopo, e su un computer ne gira uno alla volta. Se un
passo fallisce o scade, torna alla versione che funzionava e dice quale passo e cosa fare. Un aggiornamento
interrotto a metà (terminale chiuso, corrente saltata) lo ripara il giro dopo. `nexgen update --target v4.0.0`
chiede una versione precisa. Il controllo orario applica da solo le versioni di correzione; quelle più grandi
aspettano te.

## Skill e server fatti da altri

```bash
nexgen skills update --check      # cosa è indietro, e cosa aspetta te
nexgen skills update              # muove ciò che è sicuro, dice cosa è successo
nexgen mcp update                 # lo stesso, per i server MCP
```

Non fanno mai domande. Ciò che è sicuro si muove da solo: file identici, piccoli cambi di testo, una versione di
correzione. Ciò che potrebbe fare di più, come uno script nuovo, un hook nuovo o un salto grande di versione, aspetta
ed è elencato con il suo motivo.

| Vuoi | Comando |
|---|---|
| Vedere cosa cambierebbe un aggiornamento in attesa | `nexgen skills update --show <nome>` |
| Accettarlo, dopo il tuo sì | `nexgen skills update --approve <nome>` |
| Tornare alla versione di prima | `nexgen skills update --undo <nome>` |

Per i server usa `nexgen mcp update`. Un'approvazione non toglie mai un segno di manomissione: un commit
irraggiungibile, una storia riscritta, un collegamento o un file eseguibile dentro una skill. Restano rifiutati, con il
motivo. Prima e dopo ogni spostamento si confronta il doctor: se qualcosa peggiora, i riferimenti tornano indietro e la
voce è elencata come rimessa a posto. Dopo un aggiornamento i riferimenti sono pubblicati sugli altri tuoi computer
(`nexgen vault push` fa lo stesso a mano). `nexgen info` mostra di chi è ogni voce, e `nexgen thirdparty status` dice
cosa serve a ciascuna.

## Le tue note

Le tue note e il tuo profilo non sono mai toccati da un aggiornamento. Stanno nel tuo Vault, in Git, e arrivano agli
altri computer con `nexgen vault push`.

## Tornare indietro

- Il motore torna indietro da solo quando un aggiornamento fallisce. Per riprovare una versione, indicala con `--target`.
- Una skill o un server di terzi torna indietro con `--undo <nome>`.
- Le tue note sono in Git: ogni modifica si può vedere e annullare.

## Da sapere

- `nexgen sync` non aggiorna niente. Applica ciò che il Vault dice già.
- Una versione più nuova non è un aggiornamento approvato: `nexgen info` conta cosa si è mosso, il guardiano decide cosa è sicuro.
- Su un computer che ospita i tuoi servizi (`nexgen deploy`), i dettagli sono in [upgrade.md](upgrade.md).
