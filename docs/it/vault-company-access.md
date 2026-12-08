# Vault MCP in azienda: una chiave per macchina, stanze con regola di accesso

🇬🇧 [English](../vault-company-access.md)

Il server MCP del Vault (`03-INFRA/deploy/vault-mcp`) può dare a ogni macchina la sua chiave, registrare chi
ha scritto ogni nota e tenere alcune cartelle solo per alcune macchine. Finché non imposti
`VAULT_MCP_CLIENTS_FILE` non cambia niente: il `VAULT_TOKEN` unico funziona come prima, come client
`default` con accesso pieno.

È controllo di accesso solo per la porta MCP. Chi legge il repository del Vault, la VPS o il repository Git
nudo legge tutto. Restano validi i limiti di licenza di [team.md](team.md).

## Esempio: una piccola azienda

Due stanze (rooms): `comune` per tutti, `direzione` per due macchine.

**1. Le stanze**, nel Vault, versionate in git (`03-INFRA/agent-universal-layer/rooms.yaml`):

```yaml
rooms:
  - name: direzione
    paths:
      - 02-DIREZIONE/**
```

Ogni nota che nessuna stanza reclama è nella stanza implicita `comune`. Una nota reclamata da più stanze le
richiede tutte. Le maiuscole non contano. Senza file c'è una sola stanza, `comune`, con tutto. Un file
malformato ferma il server all'avvio (e rifiuta le richieste se si rompe dopo): non apre mai il Vault.
Il file lo cambia solo l'amministratore, da git: il server rifiuta di scriverlo, per qualunque client.

**Le stanze si chiamavano spazi** fino a questa versione. Il file vecchio, `spaces.yaml` nella stessa cartella con
`spaces:` come prima riga, è ancora letto in questa versione, e `nexgen doctor` chiede di rinominarlo. Prima si
ricostruisce il server (`nexgen deploy vault-mcp`), poi `git mv` del file, si cambia la prima riga e si pubblica:
un server più vecchio non conosce il nome nuovo e aprirebbe tutte le stanze. Con entrambi i file il server
rifiuta di rispondere.

**2. Le chiavi**, da una persona alla tastiera sul server, con il file dei client fuori dal repository del Vault:

```sh
python -m vault_mcp_server.admin add --file /opt/vault-mcp-state/clients.json --id pc-anna  --read comune --write comune
python -m vault_mcp_server.admin add --file /opt/vault-mcp-state/clients.json --id pc-capo1 --read comune,direzione --write comune,direzione
python -m vault_mcp_server.admin add --file /opt/vault-mcp-state/clients.json --id pc-capo2 --read comune,direzione --write comune,direzione
python -m vault_mcp_server.admin list   --file /opt/vault-mcp-state/clients.json
python -m vault_mcp_server.admin revoke --file /opt/vault-mcp-state/clients.json --id pc-anna
```

Ogni `add` stampa la chiave della macchina una volta sola: conservala su quella macchina come token bearer.
Il file tiene solo l'impronta SHA-256, con permessi 0600. Ciò che un client può scrivere può anche leggerlo.
`*` vale tutte le stanze, e i nomi dopo `--read` e `--write` sono stanze. Una chiave revocata smette di funzionare alla richiesta successiva, senza riavvio.

**Non far lanciare questo comando a un modello.** Quello che stampa entra nella conversazione, e una chiave
in una conversazione è una chiave trapelata. Il comando rifiuta di stampare la chiave se l'uscita non è un
terminale: è una protezione, non una garanzia.

**3. Accendi** nel `.env` del deploy: `VAULT_MCP_CLIENTS_FILE=/opt/vault-mcp-state/clients.json`, poi
ridistribuisci. Il `VAULT_LIBRARY_TOKEN` unico smette di funzionare, salvo `VAULT_MCP_ALLOW_LEGACY_TOKEN=true`.
Un file indicato ma assente ferma il server, invece di ripiegare sul token condiviso.

## Cosa vede e cosa può fare ogni client

- Ogni strumento filtra per le stanze leggibili dal client: lettura, ricerca, ricerca semantica, collegati,
  mappa, attività recente, pagina iniziale. Una nota di una stanza non leggibile non c'è: né titolo, né
  percorso, né frammento, né conteggio, né collegamento in uscita, né suggerimento, e risponde come una nota
  inesistente. Il messaggio di un commit compare nell'attività recente solo se il client può leggere tutti i
  percorsi toccati da quel commit.
- Le scritture (crea, accoda, aggiorna nota, aggiorna sezione) richiedono che le stanze della nota siano scrivibili.
- `99-SECRETS` e `.git` restano esclusi per tutti.
- Il servizio semantico non conosce le stanze: il server filtra le sue risposte per percorso e le ricostruisce
  dai soli risultati che tiene.

## Chi ha scritto cosa

Ogni commit di scrittura ha come autore `<id client> via Vault MCP` e un trailer `Client: <id client>`.
Chi chiama può mandare `X-Vault-Agent: <nome del bot>`: viene ripulito (lettere, cifre, `. _ -` e spazi, 64
caratteri) e registrato come `Agent: <nome>`. È **un'etichetta dichiarata, non un'identità verificata**: solo
l'id del client è verificato, perché solo la chiave lo prova. I bot di un client condividono la sua chiave.
Ogni strumento di scrittura accetta anche l'argomento facoltativo `bot`, registrato allo stesso modo.
Si leggono entrambi con `git log --format='%an | %(trailers:key=Agent,valueonly,separator=%x2C) | %s'`.

## Una istanza per spazio di memoria

Le stanze descritte sopra nascondono cartelle di un solo Vault dietro un solo server. Uno **spazio di
memoria** è separato: una sua istanza del server, con contenitore, repository, porta e token propri. L'elenco è
`03-INFRA/agent-universal-layer/mcp/spaces.yaml` nel Vault aziendale (si parte da `spaces.yaml.example`).
Non è il file delle stanze una cartella più su. Senza questo file non cambia niente.

Sul server, `nexgen deploy vault-mcp` distribuisce tutti gli spazi (`--space <nome>` per uno solo; `--dry-run`
mostra il piano e non scrive niente; `--json`). I repository nascono sotto `VAULT_SPACES_ROOT` (default `/opt`);
lo spazio `common` mantiene il repository, le chiavi e i nomi di variabile che il server ha già.

### Dare il token a un computer, o toglierlo

Lo fa una persona, alla tastiera del server, con l'utente del deploy, dopo aver distribuito lo spazio:

```sh
cd <motore>/03-INFRA/deploy/vault-mcp/src
python3 -m vault_mcp_server.admin add    --space administration --id office-1               # legge e scrive
python3 -m vault_mcp_server.admin add    --space administration --id office-2 --read-only
python3 -m vault_mcp_server.admin list   --space administration                             # nomi e modalità
python3 -m vault_mcp_server.admin revoke --space administration --id office-2
```

`add` stampa il token una volta sola, con il nome della variabile che lo contiene su quel computer
(`VAULT_ADMINISTRATION_TOKEN`; `VAULT_LIBRARY_TOKEN` per `common`). Scrivilo lì, poi pulisci lo schermo.
Chi può avere un token, e in quale modalità, lo dice [il registro](spaces.md), ruoli compresi e senza badare
alle maiuscole; il comando salva il nome del computer in minuscolo. Con quel token si legge tutto e ogni strumento di scrittura spiega perché rifiuta.
Un token revocato smette di funzionare alla richiesta successiva.

### Una porta sola per scrivere

Le note di uno spazio le scrive solo il suo server: un hook `pre-receive` rifiuta il push. Sullo spazio
`common` un tipo di push passa ancora, così `nexgen vault push` continua a consegnare manifest e registro:
il ramo avanza (nessuna riscrittura, nessun altro ramo) e cambiano solo file sotto `03-INFRA/`, in ogni commit.
Gli altri spazi non accettano nessun push.

**Primo allineamento di un computer nuovo** che ha note che il server non ha ancora: il suo push è rifiutato,
e il rifiuto stampa questi tre passi, che `nexgen init --for company` elenca già prima. Li fa una persona, con una shell sul server:

1. sul server: `touch <repo>.git/nexgen-allow-push`;
2. su quel computer, entro 15 minuti: `nexgen vault push`;
3. sul server: `rm <repo>.git/nexgen-allow-push`.

Questi passi presuppongono che il Vault del computer sia un clone di quello del server. Un Vault con una storia
sua non viene spinto affatto (`nexgen vault push` si ferma prima del server): si clona il Vault del server, si
copiano le note nel clone, poi si fanno i tre passi.

La stessa porta è la via di emergenza del proprietario. Il checkout che segue un push accettato aspetta il lock
di scrittura del server, e una scrittura partita da un commit non più attuale viene rifiutata ("rileggi e riprova").

### Un server senza Docker, su un computer

`python -m vault_mcp_server` avvia lo stesso server come processo in background:

| Variabile | Valore |
|---|---|
| `PYTHONPATH` | `<motore>/03-INFRA/deploy/vault-mcp/src` |
| `VAULT_ROOT`, `VAULT_GIT_DIR` | la cartella del Vault e la sua cartella Git (`<vault>/.git`) |
| `VAULT_WRITE_ENABLED` | `true` |
| `VAULT_MCP_CLIENTS_FILE` | fuori dal Vault, esistente, con almeno un client |
| `MCP_HOST`, `MCP_PORT` | `127.0.0.1` e `8080` se non impostate |
| `VAULT_MCP_STOP_ON_STDIN_CLOSE` | `true`: avvialo con una pipe in ingresso e chiudila per fermarlo in ordine |

La salute è `GET /healthz`, l'indirizzo MCP `/mcp`. Le scritture sono rifiutate finché il Vault ha modifiche
non committate: il rifiuto nomina i file (solo quelli che chi chiama può leggere) e dice di committarli per
tenerli o ripristinarli per scartarli. Su Windows avvialo con `CREATE_NO_WINDOW` e manda l'uscita in un file di log.

## Limiti

- Una chiave identifica una macchina, non una persona né un bot. Si revoca per macchina.
- Il permesso si decide a ogni richiesta, ma l'indice delle note leggibili è in cache per 10 secondi.
- Le regole delle stanze valgono solo per il server MCP; la storia Git del Vault contiene tutto.
