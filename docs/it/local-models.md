# Modelli locali

🇬🇧 [English](../local-models.md)

I modelli locali servono per i dati delicati che non devono uscire dall'azienda e per i lavori leggeri che non devono
consumare un piano. Una scheda video ne tiene pochi, di solito uno, e Orca non lo sa. `nexgen local` dichiara i
modelli di un computer, li accende e li spegne, e porta nelle CLI, come fornitori locali, quelli llama.cpp.

## Dichiarare un modello

Un file per computer, fuori dal repository e dal Vault: `~/.config/nexgen/local-models.yaml`
(`NEXGEN_LOCAL_MODELS` indica un altro file). L'esempio commentato è
`03-INFRA/agent-universal-layer/templates/local-models.yaml.example`. Quattro tipi di voce:

- llama.cpp: `nexgen local add piccolo --model ~/models/piccolo.gguf --ctx 32768 --vram-gb 6 --preset qwen4`
- Strata: `nexgen local add grande --engine strata --profile app-1` (`strata profile list` elenca i profili)
- Unsloth Studio: `nexgen local add aperto --engine unsloth --model <repo>:<QUANT>`, come Studio elenca il modello
- comandi tuoi: scrivi a mano nel file `start`, `stop`, `health` e `opencode_model`.

`--program` indica il percorso completo di `llama-server`, `strata` o `unsloth` quando non è nel PATH. `--preset` copia nel tuo
file i valori di campionamento, che poi cambi; ognuno viene da una pagina della documentazione Unsloth, elencata in
`03-INFRA/scripts/nexgen_local/presets.py`. Un client può sostituirli a ogni richiesta.
Se un server Strata o Unsloth chiede una chiave, dai solo il NOME della variabile: `--api-key-env`.
`nexgen local list` e `remove <nome>` completano l'insieme.

## Strata e Unsloth tengono le loro impostazioni

Valgono le impostazioni che hai regolato dentro quei programmi; la dichiarazione non le ripete mai.
Il contesto (e per Strata porta e nome del modello) viene riletto dal programma ogni volta, e `list`, `plan` e il
doctor lo mostrano con il file e il campo da cui arriva.
Un `ctx`, `port` o `model` nel tuo file che dica altro viene segnalato dal doctor.
Se le impostazioni non si leggono, il modello non parte.

- Strata: il profilo salvato, acceso e spento con `strata runtime start|stop`.
- Unsloth Studio: `unsloth studio --api-only` più un caricamento con le impostazioni salvate; `stop` lo scarica.
  Crea una chiave API in Studio e salvala con `nexgen secret set UNSLOTH_API_KEY` (o il nome in `api_key_env`):
  `nexgen local` la legge dal proprio ambiente, altrimenti dal deposito di questo computer.
  `unsloth studio stop` non viene mai usato: chiude tutti i server di Studio, compresa l'app che hai aperta.

## Accendere e spegnere

Tutti i comandi accettano `--json` (in errore: `ok: false`, `error`, `remedy`, codice diverso da zero); quelli che
scrivono accettano `--dry-run`. Nessuno fa domande o mette in coda.

- `nexgen local use <nome> [--minutes N] [--force]`: ferma ciò che non ci sta insieme, avvia questo senza nessuna
  finestra, aspetta il controllo di salute e lo segna in uso (15 minuti se non dici altro). Se non può, dice perché:
  programma mancante, file del modello mancante, porta occupata, memoria insufficiente, nessuna risposta in tempo
  (con le ultime righe del log).
  Mentre un avvio è in corso stampa ogni 30 secondi una riga con il tempo trascorso e lo stato che il programma
  riferisce (non con `--json`, che riceve `seconds` nella risposta); `status` mostra quanto è durato l'ultimo avvio.
- `nexgen local stop`: ferma ciò che risponde e libera l'uso. Chiude un processo solo se è ancora quello che ha
  avviato (stessa data di creazione e stesso programma); altrimenti non chiude niente e lo dice. `nexgen local status`: sola lettura; `safe` è falso
  quando un modello gira fuori dal blocco o quelli accesi non stanno sulla scheda (`problems` dice cosa fare).

## Il portinaio: un indirizzo per modello, acceso alla richiesta

Un blocco `gate` su una voce mette davanti al modello un piccolo server di NeXgen, su una porta sua
(`gate.port`); `nexgen sync` allora punta i fornitori di quel modello al portinaio, non al modello.

    - name: big
      engine: strata
      profile: app-1
      gate:
        port: 8090            # dove parlano i client; il modello tiene la sua porta
        idle_minutes: 15      # opzionale: spegnilo dopo tanto senza richieste
        tools:                # opzionale: i server MCP che il portinaio esegue, in sola lettura
          - name: vault
            command: [python, my_mcp_server.py]
            allow: [search_notes, read_note]

- La prima richiesta accende il modello; se l'altro modello con portinaio risponde, viene spento prima,
  come già decide `nexgen local use`: un modello alla volta.
- Prima di accendere qualcosa il portinaio guarda la scheda. Rifiuta subito con HTTP 503 (`card_busy`,
  «scheda video occupata, riprova più tardi», con `x-should-retry: false` perché OpenCode la mostri subito invece di
  ritentare per un minuto e mezzo) quando `nvidia-smi` riporta meno memoria video libera del
  `vram_gb` del modello (8 GB se la voce non lo dice), o quando gira un programma elencato in
  `game_processes` in cima al file (predefinito: `forzahorizon6`). Un `nvidia-smi` assente o in errore, o
  un elenco dei processi illeggibile, non bloccano mai. Niente coda: il portinaio non riprova una richiesta rifiutata.
  Il controllo dei giochi viene prima di tutto, quindi un cambio rifiutato non spegne l'altro modello; che cosa
  succede al modello già acceso quando si apre un gioco è scritto più sotto. Nel cambio,
  il portinaio spegne prima l'altro modello con portinaio e aspetta fino a dieci secondi che liberi la memoria.
- Quando il server del modello rifiuta una conversazione più lunga del suo contesto, il portinaio risponde
  HTTP 400 con `code: context_length_exceeded` e la frase «la conversazione è troppo lunga per il modello
  locale, apri una chat nuova», invece dell'errore generico del server. Manda la richiesta una volta sola e non riprova.
- Ogni richiesta riparte col tempo di inattività. Dopo `idle_minutes` senza richieste il portinaio spegne
  il modello che ha acceso lui (mai uno che ha trovato acceso) e libera l'uso.
- Se il portinaio dichiara `tools`, esegue lui il giro degli strumenti: ogni voce è un server MCP stdio
  avviato attraverso `gate_filter.py`, la copia nel motore del filtro del bridge di Strata. `allow` nomina
  i soli strumenti che il modello può vedere e chiamare; ogni altro strumento di quel server è nascosto e
  una chiamata a uno di essi è rifiutata prima di arrivarci. Un server senza `allow` non dà niente.

Un unico processo nascosto serve tutti i modelli con portinaio di questa macchina:

- `nexgen local gate run`: serve in questo processo (la voce di avvio lo esegue nascosto).
- `nexgen local gate start` / `stop`: avvialo ora, nascosto, oppure fermalo insieme ai modelli che ha acceso.
- `nexgen local gate install` / `uninstall`: la voce nella cartella Esecuzione automatica, a priorità bassa.
- `nexgen local gate status`: sola lettura; per ogni modello la porta del portinaio, se ascolta e se il modello risponde.

Il suo log è `~/.local/state/nexgen/local-lane/models/gate.log`.

## Lavori per il modello locale: `nexgen local work`

`nexgen local work lavori.json --space <cartella>` dà al bot del modello locale un lavoro alla volta: l'istruzione
e l'elenco di chi usa le parole indicate vanno nella chat principale del bot (non se ne aprono mai di nuove), i file
toccati vengono confrontati con quelli permessi, i comandi del lavoro li giudicano. Se è verde c'è il commit; se è
rosso l'errore torna al modello; finiti i tentativi o i minuti, la cartella torna com'era e si passa al prossimo.
Non viene pubblicato niente.

```json
{"jobs": [{
  "name": "arrotonda-rate",
  "title": "Arrotonda le rate al centesimo",
  "instruction": "monthly_rate() restituisce più di due decimali. Arrotonda per eccesso dal mezzo e tieni il totale uguale al prezzo.",
  "words": ["monthly_rate"],
  "paths": ["src/rates.py", "tests/test_rates.py"],
  "checks": [["python", "-m", "pytest", "-q", "tests/test_rates.py"]],
  "hidden": [{"from": "hidden/test_edges.py", "to": "tests/test_edges_hidden.py",
              "run": ["python", "-m", "pytest", "-q", "tests/test_edges_hidden.py"]}],
  "attempts": 3,
  "minutes": 30
}]}
```

- `paths`: ciò che il modello può cambiare (`*` attraversa le cartelle, `src/` vale per tutto ciò che contiene).
  `checks`: liste di argomenti, mai una riga di shell. `words`, `hidden`, `attempts` (3) e `minutes` (30) sono
  facoltativi.
- `hidden`: una prova che il modello non vede. `from` è relativo alla lista, fuori dalla cartella; il file viene
  copiato in `to` solo mentre gira `run`, e se è rossa al modello si dice soltanto che manca qualche caso.
- La lista e il file degli esiti (`<lista>.results.jsonl`, o `--results`) stanno fuori dalla cartella. Ogni riga ha
  l'esito (`done`, `failed`, `declined`, `stopped`), tentativi, secondi e token locali. Il giro dopo salta i primi
  tre; per riprovare un lavoro si cancella la sua riga.
- La cartella è la radice di una cartella git pulita, su un ramo diverso da quello principale, con le dipendenze
  già installate.
- Si ferma da solo prima di un messaggio: persona al computer, gioco aperto (`game_processes`), memoria stretta,
  oppure `nexgen local work --stop`. Le soglie sono il blocco `work:` di `local-models.yaml`. Il turno già in corso
  viene lasciato finire. La presenza si misura solo su Windows, come la memoria impegnata: altrove lo dice.
- Orari, controlli prima di partire e avvisi sono di Orca (`orca automations`): per chiudere un giro di notte a una
  certa ora, un'automazione lancia `nexgen local work --stop`.
- Codice di uscita: 0 tutto fatto, 1 qualcosa non fatto, 3 fermato con lavori rimasti, 2 non è potuto partire.

Il bot è un bot di Orca su OpenCode che parla con il tuo modello locale, con gli strumenti sui file e **senza
terminale**. Il comando lo rifiuta se `.opencode/opencode.json` nella sua cartella non nega del tutto `shell` e
`task`. Quel file non lo scrive il comando: lo scrivi tu, con il permesso di modifica solo sulle cartelle di lavoro,
per esempio:

```json
"permissions": [
  {"action": "*", "resource": "*", "effect": "deny"},
  {"action": "read", "resource": "*", "effect": "allow"},
  {"action": "grep", "resource": "*", "effect": "allow"},
  {"action": "glob", "resource": "*", "effect": "allow"},
  {"action": "external_directory", "resource": "/percorso/dei/lavori/*", "effect": "allow"},
  {"action": "edit", "resource": "/percorso/dei/lavori/*", "effect": "allow"},
  {"action": "shell", "resource": "*", "effect": "deny"},
  {"action": "task", "resource": "*", "effect": "deny"}
]
```

Limiti: le prove eseguono codice appena scritto dal modello, con i tuoi permessi e senza recinto, quindi usalo solo
con cartelle e prove dove questo va bene. Una modifica a un file che git ignora non si vede. Gli strumenti dei
server MCP che concedi al bot non vengono controllati.

## Cosa è garantito

Che i modelli accesi stiano sulla scheda è garantito solo per chi passa da `nexgen local use`. Il blocco non ferma un
modello avviato a mano o da un altro programma, e non ferma nemmeno quello rimasto acceso dopo la scadenza dell'uso.
Questi vengono solo segnalati: da `nexgen local status` e da `nexgen doctor`. Un server llama.cpp o con comandi tuoi
avviato proprio da `use` e rimasto acceso per il doctor non è un avviso: dice da quanto è finito l'uso.

## La regola per un bot su un modello locale

Primo passo di ogni turno: `nexgen local use <nome> --json`. Se è rifiutato, dillo alla persona e non insistere.
Un bot con l'adattatore di chat non ha una shell sua: il suo modello lo accendi prima tu, o il bot Macchina.

## Poca memoria video

I modelli girano uno alla volta, a meno che ognuno dichiari `vram_gb` e la somma stia in `gpu_vram_gb` (o, se non lo
dichiari, in ciò che riporta `nvidia-smi`). Anche il desktop usa memoria: dichiara quella davvero libera. Chiedere un
altro modello mentre uno è in uso viene rifiutato (codice 3, chi lo tiene e fino a quando). Un modello più grande
della scheda non viene avviato. Con poca memoria riduci `ctx` o `gpu_layers`.
Con un gioco aperto la scheda è del gioco. `game_processes` in cima al file (predefinito `forzahorizon6`) elenca i
programmi che il portinaio controlla; un elenco vuoto spegne tutto questo.

- Non si accende niente, e una richiesta nuova è rifiutata anche se il modello acceso dal portinaio è ancora su.
- Un modello che il portinaio ha acceso, o sta accendendo, restituisce la scheda: il portinaio guarda ogni 10
  secondi, solo finché un modello così la occupa, e lo spegne subito, anche a metà risposta. Una risposta in
  streaming finisce con «scheda video occupata, riprova più tardi» come ultime parole; una risposta non ancora
  cominciata è quella frase come rifiuto.
- Un modello acceso a mano resta com'è.
- Un controllo costa circa 0,4 secondi di attesa e 0,2 di processore su Windows (misurati con `tasklist` su un PC
  fisso), una volta ogni 10 secondi e una a ogni richiesta verso un modello acceso dal portinaio.
- Un modello Unsloth non si può interrompere mentre si carica: viene scaricato appena il caricamento finisce.

## Nelle CLI

Dopo `nexgen sync`, ogni modello llama.cpp è un fornitore `nexgen-local-<nome>` su 127.0.0.1. Non diventa mai
il predefinito. `nexgen plan` dice quali CLI lo ricevono: OpenCode e Codex sì (a Codex serve un contesto di almeno
25000 token: `codex -c model_provider=nexgen-local-<nome> -m <modello>`); Claude, Antigravity, OpenClaw e dsh no.
Non eseguire mai `strata connect ... --write`: rende il modello locale il predefinito di una CLI. Le voci con comandi
tuoi tengono il fornitore che hai configurato tu.
I modelli Strata e Unsloth non ricevono nessun fornitore: si parla con loro nella loro app, a meno di dichiarare
l'adattatore di chat.

## Adattatore di chat per Strata e Unsloth (spento se non dichiarato)

Aggiungi `chat: opencode-adapter` alla voce, e `bot: <nome>` per usare un bot che esiste già (predefinito
`Local <nome del modello>`).
OpenCode 2 porta soltanto la conversazione; Codex non riceve nulla.

- Fornitore: contesto dalla fonte, campionamento salvato di Unsloth (temperature, top-p, top-k, min-p, penalità) in
  ogni richiesta, chiave per nome di variabile (`STRATA_API_KEY` per Strata se non dici altro).
  Il limite della risposta è un quarto del contesto, al massimo 8192 token.
  Il prompt di sistema salvato in Studio non viene copiato.
- Strumenti: il server di Strata offre i propri strumenti MCP (ricerca web, Vault in sola lettura, catalogo di
  strumenti) solo a una richiesta che li chiede, e ogni richiesta di questo fornitore porta `"strata_mcp": true`:
  gli strumenti girano dentro Strata, che passa al modello i risultati, quindi la chat mostra la risposta e mai una
  chiamata a uno strumento. Il modello è dichiarato senza strumenti propri (`capabilities.tools: false`), così
  OpenCode non gliene offre uno che non saprebbe eseguire (un modello locale a cui li mostri scrive la chiamata come
  testo). Un modello Unsloth non ha strumenti.
- Chiave: Strata genera la sua, quindi a ogni `nexgen sync` il motore la copia nel deposito di questo computer sotto
  quel nome, e di nuovo quando Strata la cambia.
  Quella di Unsloth la crei tu e la salvi con `nexgen secret set <NOME>`.
  Orca avvia il bot senza le variabili del deposito, quindi il motore scrive la chiave in un file che leggi solo tu
  (`~/.config/nexgen/key-files/<NOME>`) e la configurazione del bot contiene `{file:...}`, mai il valore
  ([variables](https://opencode.ai/docs/config#variables)).
  Il doctor dice quando un bot non può ricevere la chiave.
- Id: Orca chiede a OpenCode il modello per id (la scelta del bot, altrimenti il tuo modello predefinito delle chat
  OpenCode) e non manda nulla se la cartella non lo elenca (`model not found`).
  Il file del bot risponde a `nexgen-local-<nome>/<modello>`, all'id corto `local/<nome>` e a ogni id negli
  `aliases: [fornitore/modello]` della voce, per uno che un bot ha già scelto.
  Puntano tutti a questo computer; l'id di fornitore di un servizio online è rifiutato.
  Se nessun modello è scelto da nessuna parte, vale quello del file.
- `nexgen sync` scrive `.opencode/opencode.json` nella cartella del bot: quel modello fissato, ogni altro fornitore
  vietato (`policies`), un solo agente spoglio con un breve prompt di sistema, ogni strumento OpenCode, server MCP,
  skill e ricerca web vietati. Un modello Strata arriva comunque al web e al Vault: quegli strumenti girano dentro
  il server Strata, sul `"strata_mcp": true` della richiesta, e la risposta torna come testo.
  A server spento la chat fallisce: non ha dove ripiegare.
  I campi sono quelli della documentazione OpenCode su [config](https://opencode.ai/docs/config),
  [policies](https://opencode.ai/docs/policies), [agents](https://opencode.ai/docs/agents) e
  [permissions](https://opencode.ai/docs/permissions).
- Un bot di chat locale parla con te: non risponde alla posta degli altri bot e non scrive memoria.
  Orca gli manda comunque quelle regole; il prompt di sistema dice al modello di ignorarle e di rispondere in
  chiaro, cosa che un modello piccolo può non rispettare sempre.
- Limiti: il modello risponde dentro OpenCode, che aggiunge comunque i file `AGENTS.md` che trova (quello globale e
  quello del bot), la data e l'ambiente ([instructions](https://opencode.ai/docs/instructions)).
  Il lavoro da agente pieno di Strata resta nella sua app, finché Orca non accetta agenti personalizzati
  (issue 2284 di stablyai/orca).
- Un bot nuovo non ha cartella prima che tu prema Create, e Orca manda subito il primo turno, senza modello:
  OpenCode allora ne sceglie uno da sé, anche in cloud.
  Non scrivergli niente di privato finché `nexgen sync` non è passato e il doctor non è verde.
  Un modello scelto prima che non è tra gli id del file fallisce: scegline uno in Orca, o aggiungilo agli `aliases` e lancia `nexgen sync`.
- Le `policies` di un file più ampio (la tua configurazione globale, o quella di sistema) vincono su quelle della
  cartella: un `allow` lì riammette un fornitore, e il doctor lo dice.

## Un bot, due modelli locali

Un modello acceso con comandi tuoi può stare nello stesso bot di uno Strata o Unsloth, e scegli tra i due in Orca,
anche dal telefono. Dai a entrambe le voci `chat: opencode-adapter`, lo stesso `bot` e un `gate` ciascuna.

```yaml
models:
  - name: big                      # il primo dichiarato: il predefinito del bot
    engine: strata
    profile: app-1
    chat: opencode-adapter
    bot: Modello Locale
    gate:
      port: 8090
  - name: other
    start: [other-server, --port, "8081"]
    stop: [other-server-stop]
    health: http://127.0.0.1:8081/health
    opencode_model: mine/other-model
    model: other-model             # il nome con cui risponde il suo server
    ctx: 32768                     # il suo contesto, in token
    vram_gb: 10
    chat: opencode-adapter
    bot: Modello Locale
    gate:
      port: 8091
      tools:                       # opzionale: strumenti di sola lettura eseguiti dal portinaio
        - name: vault
          command: [python, my_mcp_server.py]
          allow: [search_notes, read_note]
```

- Quando la voce con comandi tuoi dichiara `chat`, servono `model`, `ctx` e `gate`: nessun programma li dice al
  motore. Il suo `opencode_model` deve essere un id `fornitore/modello` che non nomina nessun servizio in rete.
- `nexgen sync` scrive un solo file per il bot, con ogni modello sulla porta del suo portinaio. Il primo
  dichiarato è il predefinito; gli altri rispondono al loro `opencode_model`, a `local/<nome>` e agli `aliases`.
  Due modelli di un bot non possono avere lo stesso id.
- Nel bot sono ammessi solo i fornitori di queste voci. A un server senza chiave non arriva mai quella dell'altro.
- Il modello che scegli si accende alla prima domanda, dopo che l'altro si è spento. Con un gioco aperto la chat
  dice che la scheda video è occupata e non si accende niente.
- Il bot ha un solo prompt di sistema. Quando un modello ha strumenti e l'altro no, dice al modello di usarli
  solo se gliene vengono offerti.
- Il portinaio legge il file quando parte: dopo una modifica esegui `nexgen local gate stop` (spegne anche i
  modelli che ha acceso), `nexgen local gate start` e `nexgen sync`.
- Nessun file globale di una CLI riceve un fornitore per la voce con comandi tuoi: solo la cartella del bot. Il
  tuo server deve parlare l'API chat completions di OpenAI sotto `/v1` e non chiedere chiavi.

## Dal telefono: un bot per modello

`nexgen orca plan` propone un bot per ogni modello llama.cpp o con comandi tuoi (le voci che dichiarano `chat` sotto lo
stesso `bot` fanno un bot solo), come scheda che approvi; sulla scheda
scegli il modello.
Un modello Strata o Unsloth riceve una scheda solo con l'adattatore di chat (un bot senza strumenti, poi un passo
`nexgen sync` che lo fissa); Orca fa girare i bot solo su un suo elenco fisso di agenti.
Il bot llama.cpp controlla `nexgen local status`, accende il suo modello con `nexgen local use <nome>`, salva nel Vault i fatti
duraturi e non chiede mai segreti in chat. Un bot la cui chat gira SU un modello spento non può rispondere: prima chiedi
al bot Macchina (che gira su un piano) di "accendere <nome>", poi parla con il bot del modello.

Il doctor controlla il file quando esiste: programmi, file dei modelli, porte occupate da altri, memoria, impostazioni
diverse da quelle del programma e un modello che risponde fuori dal blocco senza essere stato avviato da `use`.
Segnala anche un bot il cui nome o cartella dice `local`/`locale` (o indicato dall'adattatore) quando nessun
`opencode.json` nella sua cartella fissa un modello di questo computer e vieta gli altri fornitori, o quando dopo di
allora gli ha risposto un modello in cloud: è un avviso finché nessuna voce dichiara `chat: opencode-adapter`, e da
allora in poi un guasto (un guasto farebbe annullare `nexgen update` prima che tu possa dichiararla).
Per un bot llama.cpp scrivi tu quel file: `model`, e sotto `policies` un `provider.use` deny di `*` seguito da un
allow del suo fornitore.
Log: `~/.local/state/nexgen/local-lane/models/<nome>.log`.
