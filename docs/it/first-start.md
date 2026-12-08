# Primo avvio

🇬🇧 [English](../first-start.md)

Quattro righe di comandi e una domanda. Tutto il resto lo decide il motore, e si cambia dopo dalla chat di un bot.

## Cosa fai

```bash
git clone https://github.com/matteopasseri407/NeXgen-Engine.git ~/KnowledgeVault
cd ~/KnowledgeVault
sh install.sh        # Windows PowerShell: .\install.ps1
nexgen orca plan
```

`install.sh` (o `install.ps1`) lancia `nexgen init`. Servono Git e Python 3.11 o più recente; se manca uno dei due,
l'installer dice quale e come averlo.

## L'unica domanda

`nexgen init` chiede: "Usi anche altri computer, o un telefono, con gli stessi assistenti?" Rispondi `s` oppure premi
Invio. Non chiede altro. Trova da solo gli assistenti installati su questo computer (Claude Code, Codex, OpenCode,
Antigravity, OpenClaw, DeepSeek Harness), scrive il tuo profilo, prepara i comandi, allinea ogni assistente e controlla il risultato.

Per non rispondere a niente, usa `nexgen init --yes`. Un bot senza tastiera deve usare quello, oppure `nexgen init
--json`, che stampa cosa ha fatto e cosa resta, in ordine, con il comando di ogni passo. Per le domande di dettaglio
(quanti assistenti, quanti computer, dove vivono i servizi) c'è `nexgen init --advanced`.

## Cosa ti lascia da fare

Le ultime righe dicono "Pronto." quando il doctor non trova niente che non va. Se resta qualcosa, la riga dice cosa e
quale comando lo sistema. Poi:

1. `nexgen orca plan` elenca i passi che preparano Orca qui: il bot, il pannello, la squadra. Il tuo bot può farli uno a uno.
2. Scrivi al tuo bot in Orca. Fa lui il resto, e chiede prima di cambiare qualcosa. Il bot esiste solo dopo che premi **Crea** sulla sua scheda in Orca.
3. Per la squadra di bot, `nexgen team plan` mostra cosa verrebbe proposto, e `nexgen team offer --run` manda le schede a Orca. Vedi [team.md](team.md).

## Altri modi di installare

- **Come pacchetto**: `uv tool install git+https://github.com/matteopasseri407/NeXgen-Engine` (oppure `pipx install`). Un
  pacchetto non ha una cartella per il Vault: clonane una e indicala con `nexgen init --root ~/KnowledgeVault`.
- **Guardare prima**: `nexgen init --check` non scrive niente e dice cosa manca.
- **Un solo computer, senza domande**: `nexgen init --yes`.

## Un altro computer

Su ogni altro computer installa allo stesso modo. Se hai risposto sì alla domanda, `nexgen init` sul primo computer ha
impostato il profilo per più computer. Pubblica le tue note con `nexgen vault push` e clona lo stesso Vault sull'altro.
I ruoli dei computer sono in [team.md](team.md).

## Se qualcosa va storto

`nexgen doctor` dice cosa non va con parole semplici, una riga per cosa, con il comando che lo sistema. `nexgen init`
allinea già il computer la prima volta. Lancia `nexgen sync` di nuovo solo quando cambia qualcosa, per esempio un server
o una skill nuova; si può lanciare due volte senza danni. Per togliere tutto, vedi [uninstall.md](uninstall.md).
