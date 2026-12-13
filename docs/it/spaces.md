# Spazi di memoria

🇬🇧 [English](../spaces.md)

Un solo Vault per tutti è il caso normale e resta così. Un'azienda che vuole alcune note lette solo da certi
computer dichiara degli **spazi**: uno comune letto da tutti, gli altri ristretti. Ogni spazio è un server delle note
a sé, con il suo repository, la sua porta e i suoi token. L'accesso si dà a un **computer**: tutti i bot che ci
girano hanno lo stesso accesso.

## Il registro

`spaces.yaml` sta accanto al manifest dei server MCP, in `03-INFRA/agent-universal-layer/mcp/` del tuo Vault. Il
motore spedisce [un esempio](../../03-INFRA/agent-universal-layer/mcp/spaces.yaml.example). Senza il file non cambia
niente.

Prendi un'azienda di dieci persone: dieci computer e un server.

| Spazio | Chi lo riceve |
|---|---|
| `common`, il cervello comune | tutti i computer (`nodes: all`) |
| `administration`, fatture e paghe | `office-1` e `server` scrivono, `office-2` legge |
| `client-nda`, un cliente sotto NDA | i computer con il ruolo `project-lead` |

Un computer si chiama come risponde a `hostname`, scritto in minuscolo. Un **ruolo** (facoltativo) porta con sé gli spazi da leggere o
scrivere, i server MCP e le skill di un computer. `nodes:` accetta un ruolo singolo per compatibilità oppure una lista, per esempio
`design-1: [project-lead, auditor]`. Spazi, server MCP e skill dei ruoli si uniscono; fra ruoli, sullo stesso spazio vince `write` su `read`.
Un ruolo senza `mcp` o `skills` non restringe quella categoria. Uno spazio che nomina direttamente un computer prevale sui ruoli,
e i ruoli prevalgono su `nodes: all`.

## Cosa riceve ogni computer

Per ogni spazio che ha, un connettore (`vault-library` per `common`, `vault-administration`, ...) in ogni assistente.
Uno spazio che non ha non compare affatto. Ognuno legge due chiavi: `VAULT_<SPAZIO>_URL` e `VAULT_<SPAZIO>_TOKEN`
(`common` tiene `VAULT_LIBRARY_URL` e `VAULT_LIBRARY_TOKEN`).

`nexgen doctor` controlla nei due sensi: un token che manca è un guasto, il token di uno spazio che il computer non
ha è un avviso. `nexgen plan --json` elenca gli spazi di questo computer. Si stampano solo nomi.

## Ricerca per significato

L'add-on facoltativo [Hybrid RAG](https://github.com/matteopasseri407/NeXgen-addon-hybrid-rag-search) avvia un
indice per ogni spazio. Ogni indicizzatore legge solo l'archivio del proprio spazio e ha un progetto Compose e un
volume indice separati. Il server MCP dello spazio interroga il suo indice sulla rete Docker privata
`nexgen-vault-spaces`. Un computer senza connettore e token di quello spazio non può interrogarne l'indice. Ogni
spazio ha anche un segreto di ricerca suo, creato una volta dal deploy nei file privati dello spazio: il compose
nomina solo la variabile, il server MCP lo manda a ogni ricerca e l'add-on rifiuta una ricerca senza.

Sul server, imposta `NEXGEN_SEMANTIC_RAG_SOURCE` in `03-INFRA/deploy/.env` sul percorso del checkout dell'add-on,
poi esegui `nexgen deploy vault-mcp`. La configurazione aziendale usa questo deploy per ogni spazio creato.
Senza il percorso dell'add-on, la ricerca semantica resta disattivata negli spazi aziendali e il doctor segnala
l'indice mancante; il Vault privato singolo non cambia.

Ogni archivio può aggiungere esclusioni in `03-INFRA/semantic-search.json`:

```json
{
  "exclude_prefixes": ["03-INFRA/scripts/local-models/bench/cases/"]
}
```

`.git`, `.obsidian` e `99-SECRETS` restano sempre esclusi. L'add-on rilegge il file a ogni aggiornamento
dell'indice. `nexgen doctor` chiama lo strumento autenticato `semantic_status` per ogni connettore Vault montato
e segnala se l'indice manca o è obsoleto. Uno spazio senza add-on è un avviso, non un guasto: lo spazio funziona con
la sola ricerca lessicale. Il registro delle ricerche contiene ora UTC, strumento, numero di risultati e un campo
computer che dice `unverified`, perché un segreto per spazio non prova quale macchina ha chiesto; non registra
domanda né risultati.

## Dal telefono, con un bot

```sh
nexgen space list --json
nexgen space show administration --json
nexgen space add personnel --title "Personnel" --node office-1 --dry-run --json
nexgen space grant client-nda design-2 --dry-run --json
nexgen space grant administration office-3 --read-only --dry-run --json
nexgen space revoke administration office-3 --dry-run --json
nexgen role assign design-2 project-lead --dry-run --json
nexgen role assign design-2 auditor --dry-run --json
nexgen role unassign design-2 auditor --dry-run --json
nexgen role unassign design-2 --dry-run --json
```

Senza `--dry-run` il comando cambia una riga del registro (i commenti restano), allinea il computer su cui gira e
risponde con `applied` e `next_steps`. `nexgen space remove <nome>` toglie uno spazio dal registro; il repository
resta sul server. `role assign` aggiunge il ruolo senza togliere gli altri; `role unassign COMPUTER RUOLO` ne rimuove uno,
mentre senza il nome del ruolo li rimuove tutti. I ruoli li scrive una persona nel file.

## Cosa vuole una tastiera

Un bot non crea, non riceve e non mostra mai un token. Dopo aver dato un accesso, una persona:

1. pubblica il Vault con `nexgen vault push`, così il server ha il registro nuovo (un server già a spazi
   lo accetta su `common` finché cambia solo `03-INFRA/`: [una porta sola per scrivere](vault-company-access.md)).
   Un computer registrato come server non pubblica dalla sua copia: la modifica si fa su un computer che pubblica;
2. sul server esegue `nexgen deploy vault-mcp --space administration` per uno spazio nuovo, poi crea il token
   del computer (da `03-INFRA/deploy/vault-mcp/src`:
   `python3 -m vault_mcp_server.admin add --space administration --id office-3`);
3. alla tastiera di quel computer esegue `nexgen secret set VAULT_ADMINISTRATION_URL --this-host`
   e `nexgen secret set VAULT_ADMINISTRATION_TOKEN --this-host`; il computer si allinea alla sincronizzazione
   successiva.

Passando da un server già in funzione con una sola istanza: per `common` si tiene la porta su cui risponde oggi
(8081 per lo stack di questo motore).

`--this-host` conta: una chiave salvata senza è leggibile da ogni computer del Vault.

**Togliere un accesso** richiede anche il server. `revoke` leva il connettore alla sincronizzazione successiva del
computer, ma il token apre lo spazio finché non viene revocato sul server. Poi esegui
`nexgen secret remove VAULT_ADMINISTRATION_TOKEN`.

## Limiti

Un ruolo restringe quello che viene preparato, non quello che una persona a quel computer può fare a mano: il muro è
il token di ogni spazio. La sola lettura la impone il server, con il token che dà a quel computer.

Tenere alcune **cartelle** di un solo Vault per certi computer, dentro un server solo, è un altro strumento, le
**stanze** (rooms):
[Accessi al Vault in azienda](vault-company-access.md).
