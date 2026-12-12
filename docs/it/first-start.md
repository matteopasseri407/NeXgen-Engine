# Primo avvio

🇬🇧 [English](../first-start.md)

Quattro righe di comandi e due domande sulla tua memoria. Tutto il resto lo decide il motore, e si cambia dopo dalla chat di un bot.

## Cosa fai

```bash
git clone https://github.com/matteopasseri407/NeXgen-Engine.git ~/KnowledgeVault
cd ~/KnowledgeVault
sh install.sh        # Windows PowerShell: .\install.ps1
nexgen orca plan
```

`install.sh` (o `install.ps1`) lancia `nexgen init`. Su una macchina Linux pulita, installa prima Git, Python 3.11 o
più recente e il supporto Python `venv` (`sudo apt install git python3 python3-venv` su Ubuntu). `curl` non serve per
questa installazione da clone; si usa solo con il comando facoltativo per installare `uv` se manca Python. Node.js/npm
sono facoltativi e servono solo per i connettori MCP o le skill installati tramite `npx`. L'installer segnala i
prerequisiti obbligatori mancanti.

I comandi vengono installati in `~/.local/bin`. Se la cartella non è nel `PATH`, l'installer stampa la riga esatta da
aggiungere al file di avvio della shell; poi apri una shell nuova. Non modifica da solo i file della shell.
Se questo computer è senza schermo, avvia Orca come server remoto con `orca-ide serve`; consulta la [guida ai server remoti di Orca](https://orca.dev/docs/remote-servers).

## Le domande

`nexgen init` chiede per chi è la memoria (solo per te, o per un'azienda) e dove vive (questo computer, un server che
hai già, o un server che stai preparando). Premi Invio due volte e la memoria resta su questo computer. Poi mostra
cosa farà. Trova da solo gli assistenti installati qui (Claude Code, Codex, OpenCode, Antigravity, OpenClaw,
DeepSeek Harness), scrive il tuo profilo, prepara i comandi, allinea ogni assistente e controlla il risultato.

Ogni domanda ha la sua opzione, per un bot o un installatore senza tastiera: `--for me|company`,
`--memory local|server|new-server`, `--server-url`, e per un'azienda `--company-role`, `--spaces` (`--computer-name` serve solo a controllare l'hostname).
`nexgen init --yes` non chiede niente e tiene la memoria su questo computer. `--dry-run` mostra il piano e non scrive,
`--json` risponde con un solo oggetto. Per le domande di dettaglio c'è `nexgen init --advanced`.

## Le tre forme della memoria

**Su questo computer.** Nessun server e nessun Docker. La cartella del Vault è un repository Git, tutti gli assistenti
ci scrivono attraverso lo stesso programma, e ogni modifica è un commit che dice quale assistente l'ha fatta.

```bash
nexgen init --yes
nexgen memory status
```

**Su un tuo server**, per più computer. Il server è un computer sempre acceso che si affitta online.

```bash
nexgen init --memory server --server-url https://memory.example.com/mcp
nexgen secret set VAULT_LIBRARY_TOKEN --this-host
```

La seconda riga la scrivi tu: l'installazione non chiede mai il token e non lo scrive in un file leggibile. Serve il
programma `age`. Non hai ancora il server? `nexgen init --memory new-server` stampa il comando da lanciare lì e intanto
tiene la memoria qui.

**Per un'azienda**, con un server, più spazi di memoria e un ruolo per ogni computer. Lo spazio comune c'è sempre; gli
altri li scegli tu.

```bash
nexgen init --for company --memory server --server-url https://memory.example.com/mcp \
  --company-role office --spaces administration,staff
```

L'installazione scrive `spaces.yaml` nel Vault e dà a questo computer gli spazi che crea, sotto il suo hostname. Uno
spazio che esiste già non viene mai concesso dall'installazione: stampa `nexgen space grant` per chi decide. Il ruolo è
assegnato solo se `spaces.yaml` lo dichiara già, altrimenti resta un passo aperto. Sono elencati anche i token e le
istanze del server. Vedi [spaces.md](spaces.md).

**Cambiare forma dopo.** Rilancia `nexgen init`: mostra la forma attuale e non cambia niente se non lo chiedi. Passando
da un solo computer a un server, le note restano dove sono e diventano il contenuto dello spazio comune quando le
spingi sul server vuoto: l'installazione stampa i due comandi. Un computer installato prima di queste domande continua
a funzionare come oggi. `nexgen doctor` e `nexgen plan` dicono la forma in una riga e cosa manca.

## Cosa ti lascia da fare

Le ultime righe dicono "Pronto." quando il doctor non trova niente che non va. Se resta qualcosa, la riga dice cosa e
quale comando lo sistema. Poi:

1. `nexgen orca plan` elenca i passi che preparano Orca qui: il bot, il pannello, la squadra. Il tuo bot può farli uno a uno.
2. Scrivi al tuo bot in Orca. Fa lui il resto, e chiede prima di cambiare qualcosa. Il bot esiste solo dopo che premi **Crea** sulla sua scheda in Orca.
3. Per la squadra di bot, `nexgen team plan` mostra cosa verrebbe proposto, e `nexgen team offer --run` manda le schede a Orca. Vedi [team.md](team.md).

## Cosa trovi pronto, e l'unica scelta da fare

Pronto senza configurare niente:

- Le regole operative, come skill che ogni assistente può caricare: `nexgen-orchestrate` e `nexgen-working-style`.
- Il promemoria di salvataggio a fine lavoro, e la regola di salvare i fatti durevoli senza che venga chiesto.
- Due automazioni proposte da `nexgen orca plan`, ognuna dietro un controllo senza modello: la salute settimanale e la
  pulizia di fine lavoro quotidiana. Non parte niente finché il bot Machine non esiste e non le accetti; dopo averlo
  creato rilancia il piano, e i comandi indicano il modello più economico.

L'unica scelta è tua: **quale modello decide e quali eseguono**. Scegli un modello forte per i bot che pianificano e
verificano, e modelli più economici per le automazioni. Per scriverlo una volta sola, con una riserva facoltativa,
copia `03-INFRA/agent-universal-layer/mcp/team-models.yaml.example` in `team-models.yaml` nella stessa cartella. Vedi
[team.md](team.md).

## Altri modi di installare

- **Come pacchetto**: `uv tool install git+https://github.com/matteopasseri407/NeXgen-Engine` (oppure `pipx install`). Un
  pacchetto non ha una cartella per il Vault: clonane una e indicala con `nexgen init --root ~/KnowledgeVault`.
- **Guardare prima**: `nexgen init --check` non scrive niente e dice cosa manca.
- **Un solo computer, senza domande**: `nexgen init --yes`.
- **Da pacchetto**: la memoria su questo computer funziona anche lì.

## Un altro computer

Su ogni altro computer installa allo stesso modo. Se hai scelto un server, `nexgen init` sul primo computer ha
impostato il profilo per più computer. Pubblica le tue note con `nexgen vault push` e clona lo stesso Vault sull'altro.
I ruoli dei computer sono in [team.md](team.md).

## Se qualcosa va storto

`nexgen doctor` dice cosa non va con parole semplici, una riga per cosa, con il comando che lo sistema. `nexgen init`
allinea già il computer la prima volta. Lancia `nexgen sync` di nuovo solo quando cambia qualcosa, per esempio un server
o una skill nuova; si può lanciare due volte senza danni. Per togliere tutto, vedi [uninstall.md](uninstall.md).
