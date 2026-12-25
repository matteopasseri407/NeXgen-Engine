# Cosa viene scritto

🇬🇧 [English](../what-gets-written.md)

Ogni file che `install.sh`, `install.ps1`, `INIT.md` e il motore in profilo MULTI (`nexgen`, un tempo `agent-sync` e
`agent-doctor`, i cui nomi vecchi funzionano ancora come alias dei launcher) possono creare o modificare fuori da questo
repo. Niente qui tocca file fuori dalla tua home, e niente gira con privilegi elevati.

## `install.sh` / `install.ps1`

Sono entrambi gusci sottili di piattaforma che trovano Python 3.11+ e passano a
`03-INFRA/scripts/nexgen_core/bootstrap.py`, che fa il lavoro allo stesso modo su ogni sistema.

`install.sh --check` (`install.ps1 -Check` su Windows) è rigorosamente in sola lettura: una cartella di scaffold
mancante viene segnalata come controllo fallito e mai creata.

`install.sh` semplice, la modalità guidata predefinita, scrive due cose:

- Le cartelle di scaffold mancanti dentro il repo (`01-NOTES/`, `02-PROJECTS/`, `04-NOW/`, `99-INDEX/`, `99-SECRETS/`,
  ciascuna con un `.gitkeep`), e solo se al tuo clone mancano, cosa che su un clone completo normalmente non accade.
- I launcher dei comandi, `nexgen` più ogni alias storico (`agent-sync`, `agent-doctor`, `vault-push` e gli altri), in
  `~/.local/bin`. È l'unica cosa che lo script scrive fuori dal repo: piccoli wrapper che trovano Python e passano al
  `nexgen_core` di questo clone. Il ciclo di guardia tiene allineato lo stesso insieme di launcher nelle esecuzioni
  successive.

L'intervista guidata di quattro domande alla fine (quante CLI, quante macchine, dove vivono i servizi) dà solo
consigli; lo script non salva nessuna delle tue risposte. Niente qui richiede admin o root.

## `INIT.md` (l'installer guidato dall'AI, qualsiasi profilo)

- `99-INDEX/USER-PROFILE.md`: il tuo profilo, l'hardware, l'elenco di CLI e macchine e la scelta di architettura.
- Facoltativamente `04-NOW/current-focus.md` o una nota sotto `01-NOTES/` o `02-PROJECTS/`, se gli fai ingerire un
  documento (CV, brief di progetto, regole di brand) durante il setup.
- `03-INFRA/agent-universal-layer/skills/skills.manifest.yaml` nella tua radice dati, se non esiste affatto. INIT.md fa
  creare all'assistente copiando lo `skills.manifest.yaml.example` distribuito dalla stessa cartella, così dopo il
  setup esistono i comandi iniziali invece di stare solo nel README. È un passo che l'installer fa a mano, in entrambi i
  profili: il ciclo di guardia e apply non semina questo file, quindi un manifest mancante resta mancante finché
  qualcosa non lo copia dentro. Niente riscrive mai un manifest esistente, quindi svuotarlo a `skills: {}` è un'uscita
  definitiva.

## Bootstrap per CLI e configurazione MCP (MINIMAL: li scrive l'agente a mano; MULTI: `nexgen sync` e `nexgen guard`)

| CLI | File di bootstrap | Configurazione MCP | Cartella delle skill |
|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` (puntatore user-scope agli `AGENTS.md` di questo repo) | campo `mcpServers` in `~/.claude.json` | `~/.claude/skills/`, per ogni skill con `claude` nei `targets` |
| App Claude Desktop | nessuno: tiene le proprie preferenze e lo stato della finestra nello stesso file, e il motore non tocca quelle chiavi | `mcpServers` in `%APPDATA%\Claude\claude_desktop_config.json` (Windows), `~/Library/Application Support/Claude/` (macOS), `~/.config/Claude/` (Linux), solo i server autorizzati: il manifest deve dichiarare `desktop_allow: true` con `readonly: true`, oppure `desktop_allow: write` per un server che scrive; il valore predefinito è il rifiuto. I nomi che il motore ha scritto sono elencati accanto in `claude_desktop_config.managed.json`, così revocare il flag toglie solo quelli | nessuna: l'app non ha una cartella di skill che il motore scrive |
| Codex | `~/.codex/AGENTS.md` | `~/.codex/config.toml` | `~/.codex/skills/` (la radice che `codex debug prompt-input` elenca, verificata su codex-cli 0.155.1) e il catalogo condiviso `~/.agents/skills/` che l'app Codex/ChatGPT legge, per ogni skill con `codex` nei `targets`. Si scrivono entrambe le viste: una versione della CLI che legge solo la prima resterebbe senza nessuna skill dell'utente |
| OpenCode v2 | `~/.config/opencode/AGENTS.md`, symlink agli `AGENTS.md` di questo repo (V2 accetta l'array `instructions` ma non lo risolve mai, quindi non viene più scritto; le voci aggiunte dal motore vengono rimosse una volta, quelle tue restano) | `mcp.servers` in `opencode.jsonc` o `opencode.json`, con il layout piatto V1 migrato una volta, più le chiavi native `plugins` e `permissions` (`plugin` e `permission` migrano una volta, le regole tue non vengono mai sovrascritte) | viste native in `~/.config/opencode/skills/` e catalogo condiviso `~/.agents/skills/`, per ogni skill con `opencode` nei `targets` |
| Antigravity | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json`\* | tre cartelle insieme, vedi sotto |
| OpenClaw | un blocco tra i marcatori `nexgen:instructions` in cima all'`AGENTS.md` di ogni workspace degli agenti in `~/.openclaw/openclaw.json` (il tuo testo sotto resta, prima si fa una copia) | `mcp.servers` in `~/.openclaw/openclaw.json`; i riferimenti `${VAR}` restano riferimenti, un URL con un segreto passa dal ponte HTTP del motore | le skill condivise `~/.agents/skills/` |
| DeepSeek Harness | `$DSH_HOME/AGENTS.md` (`~/.dsh/AGENTS.md`), symlink agli `AGENTS.md` di questo repo: l'harness lo legge per primo nella sua catena user-global, prima del condiviso `~/.agents/AGENTS.md`. Solo symlink: se l'host non può crearlo il sync lo dice e non lascia nulla al suo posto (verificato il 06/12/2026 sull'app 44.7.0, che è la versione dell'app e non quella di questo motore) | `mcp-manager.config.servers` in `<dsh_home>/profiles/desktop/cordis.patch.yml`, dove `dsh_home` è `$DSH_HOME` o `~/.dsh`; ogni altra voce di quella patch resta com'è | il catalogo condiviso `~/.agents/skills/`, che DSH scopre da solo, per ogni skill con `dsh` nei `targets` |

`exposure` non decide se una skill ottiene una vista. Una skill dichiarata viene collegata in ogni runtime nominato nei
suoi `targets`, qualunque sia la sua exposure; `lazy`, il valore predefinito, `eager`, `manual` e `core` cambiano solo
come la skill viene presentata e caricata, tramite `INDEX.md` e la lettura su richiesta.

Antigravity è l'unica CLI le cui viste delle skill si moltiplicano: una skill con target `antigravity` viene scritta in
tutte e tre `~/.gemini/antigravity-cli/skills/`, `~/.gemini/config/skills/` e `~/.gemini/skills/`, la radice storica,
perché modi diversi di avviare Antigravity sono stati visti leggere cartelle diverse.

Le sezioni MCP sono additive per impostazione predefinita: un server già nella configurazione di una CLI ma non nel
manifest viene conservato, perché può essere tuo. Un server che il motore gestisce conserva invece le chiavi che il
motore non scrive, cioè lo stato per server dell'app: l'interruttore `disabled`, le liste dei tool ammessi e negati, i
flag eager. Spegnere un server nella schermata di Antigravity, di Claude o di Codex sopravvive quindi al successivo
`nexgen sync`: vengono riscritti solo i campi di avvio (`command`, `args`, `env`, l'URL con i suoi header, i timeout).
Due tipi di nome escono comunque da ogni configurazione generata: un
nome esatto che il manifest elenca sotto `retired_servers`, una lapide esplicita, e un nome che questo motore ha
dichiarato in un sync precedente e che il manifest non dichiara più. Il motore ricorda i nomi dichiarati all'ultimo
render reale in `mcp-state.json`, nella directory di stato della macchina, così una rimozione arriva a ogni CLI anche
quando nessuno scrive una lapide. Un nome che il motore non ha mai dichiarato non viene mai toccato, e una prova in
corso o una voce in `orphans_allowlist` tiene vivo il suo nome. `nexgen doctor` segnala una voce rimasta del secondo
tipo come detrito del motore che il prossimo `nexgen sync` rimuove, mai come qualcosa da adottare. Le voci HTTP
autenticate di Antigravity usano `mcp-http-bridge.mjs`, di proprietà del motore; il JSON generato contiene solo il nome
della variabile d'ambiente del bearer, mai il suo valore. Un server HTTP autorizzato sull'app Claude Desktop passa dallo
stesso bridge, quindi anche `claude_desktop_config.json` contiene solo il nome di quella variabile.

Il gateway annota anche i nomi degli strumenti di ogni server che elenca in `lazy-mcp-tools.json`, accanto al suo
registro `lazy-mcp-audit.jsonl`: solo nomi, locali alla macchina, letti da `nexgen mcp plan --inside`, cancellabili
senza danni.
`mcp-state.json` conserva anche il modo del browser di questo computer (vedi [il browser](browser.md)); il profilo headless
persistente, se richiesto, è la cartella `browser-profile` accanto.

\* `~/.gemini/config/mcp_config.json` è il file canonico che il renderer genera: è il percorso che la documentazione
MCP di Google indica sia per l'app Antigravity sia per la CLI `agy`. Lo stesso passo lo moltiplica, con symlink o con una
copia reale su Windows quando il privilegio di symlink manca, verso altri tre percorsi:
`~/.gemini/antigravity-cli/mcp_config.json`, `~/.gemini/antigravity-ide/mcp_config.json` e
`~/.gemini/antigravity/mcp_config.json`, la cartella in cui scrivevano le versioni precedenti. `nexgen doctor` li
controlla tutti, e una macchina ancora nel layout vecchio (il file reale in `~/.gemini/antigravity/`, `~/.gemini/config/`
un link a esso) viene migrata al render successivo: il contenuto viene salvato, ripubblicato nel percorso canonico, e la
vecchia cartella diventa una delle copie. Due file reali che non concordano non vengono mai sovrascritti: il render si
ferma e nomina entrambi i percorsi.

Sono modifiche a file che devono già esistere, perché ogni CLI crea la propria configurazione predefinita la prima
volta che la apri. Niente qui crea da zero la configurazione di una CLI; se non hai mai aperto una CLI scelta, quel
passo viene saltato.

### DeepSeek Harness: una voce di patch, e un ambiente che l'harness ripulisce

L'harness compone un profilo dai suoi strati e poi applica `<dsh_home>/profiles/<profilo>/cordis.patch.yml`, un array
YAML di voci di patch che scrive anche la pagina Impostazioni dell'app. Il motore modifica ogni profilo servito che
esiste (`desktop`, `web`, `acp`, `sdk`, `headless`; la tabella in [I sei assistenti](clis.md) dice chi usa quale).
Possiede i tre interruttori di privacy in tutti, e una cosa che dipende dal profilo: `desktop` e `web` montano
`mcp-manager`, di cui il motore possiede la voce; `acp`, `sdk` e `headless` non ne montano, quindi possiede le righe
`nexgen-mcp-*` di una voce `insert`, una riga `dsh-mcp-client` per server (`headless` non ha un archivio di
credenziali, quindi un segreto è l'espressione `!!js process.env.NOME ?? ""`, che la harness valuta dall'ambiente di
avvio). Ogni altra voce, e ogni chiave di un server aggiunto da te, resta com'è, compresa un'espressione `!!js` scritta
da te. Due regole di quel file decidono cosa scrive il renderer:

- Una voce `- id: mcp-manager` sostituisce l'intera mappa `servers`. Il renderer rilegge quindi la tabella viva, toglie
  solo i nomi che il motore possiede (`retired_servers` e un nome dichiarato in un render precedente) e monta i server
  del manifest accanto a tutto ciò che hai aggiunto.
- Un figlio stdio parte con l'ambiente ripulito: ogni variabile ereditata il cui nome contiene `KEY`, `PASSWORD`,
  `SECRET` o `TOKEN`, e ogni `DSH_*`, viene tolta. Ogni nome del genere che un server legge è scritto come
  `NOME: ${credential:NOME}`; nella patch non finisce mai il valore di una credenziale.

Una macchina senza l'harness non riceve né il file né `~/.dsh`, e un profilo deve già esistere: il motore
modifica uno che la harness ha creato, non ne inventa uno, e ne serve uno nuovo alla prima sync dopo che compare. Nello stesso giro, alla stessa condizione, `$DSH_HOME/AGENTS.md`
diventa un symlink al `AGENTS.md` canonico; un file vero in quel percorso è tuo e resta com'è (lo segnalano il sync e
`nexgen doctor`). Le skill stanno nel catalogo condiviso `~/.agents/skills/`, che l'harness legge da solo.

OpenClaw non porta promemoria di salvataggio né guardrail: il suo plugin di guardia e tutto il resto che il motore faceva girare per lui sono stati tolti, e il motore lo serve solo come le altre CLI. `nexgen plan` lo dice in
una riga (`[save reminders] openclaw: ...`) finché OpenClaw è installato. Una macchina senza non riceve alcun file né `~/.openclaw`.

I profili sono stati verificati il 2026-12-07 su DeepSeek Harness 0.2.2-rc.5 (il lanciatore `dsh` che l'app porta), su una
home inventata e senza una sola chiamata al modello: `dsh --profile web|headless|acp|sdk --dump-config` mostra, dopo un
render, i server del manifest (`mcp-manager` in `web`, le righe `nexgen-mcp-*` negli altri), le righe `agent-instructions`
e `skill-filesystem` che porta la base e i tre interruttori di privacy spenti, senza avvisi sulla patch;
`--dump-config-schema` elenca i campi usati dalle righe. Il lanciatore rifiuta `desktop` ("gestito solo dall'app
Electron"), quindi quel profilo si legge dalla riga `mcp-manager` condivisa con `web`, non si stampa; se un server poi
parta dentro l'app non è provato senza aprirla.

DeepSeek Harness porta i promemoria di salvataggio solo in un profilo a cui hai aggiunto il ponte opzionale dei ganci e
la libreria che il ponte importa (vedi [clis.md](clis.md)); il motore non installa né l'uno né l'altra. Lì scrive una
riga `insert`, `nexgen-save-reminder`, nel `cordis.patch.yml` del profilo (con copia di sicurezza prima) e, in
`$DSH_HOME/nexgen-hooks/`, `hooks.json`, i due script del promemoria, il testo del briefing e il loro file di
impostazioni. `save_reminders: false` insieme a `worker_cleanup: false`, o la rimozione dei pacchetti, toglie riga e file alla sync successiva. Senza i
pacchetti non si scrive nulla, e `nexgen plan` lo dice (`[save reminders] dsh: ...`).

### Quanto del bootstrap legge ogni CLI

Ogni CLI che carica `AGENTS.md` all'avvio legge solo la prima parte del file e scarta il resto senza dirlo, quindi una
regola scritta oltre quel punto smette di esistere per quel runtime soltanto.

| CLI | File che legge | Limite, verificato il 14/11/2026 | Fonte |
|---|---|---|---|
| Antigravity | `~/.gemini/config/AGENTS.md` | 24.000 byte, oltre i quali il file viene troncato | https://antigravity.google/docs/rules/ |
| Codex | `~/.codex/AGENTS.md` | 32 KiB di default (`project_doc_max_bytes`) | https://learn.chatgpt.com/docs/agent-configuration/agents-md |
| DeepSeek harness | `~/.dsh/AGENTS.md` | 65.536 byte per catena di istruzioni | https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/context/agent-instructions/README.md |
| Claude Code | `~/.claude/CLAUDE.md` | 4 MiB, oltre i quali il file viene saltato del tutto | https://code.claude.com/docs/en/memory |

OpenCode non documenta nessun limite in byte per il suo `AGENTS.md` (https://opencode.ai/docs/instructions/), quindi per
lui non ne viene applicato nessuno. `nexgen doctor` misura il file che ogni CLI installata legge davvero, avvisa al 90%
del limite di quella CLI e segnala un allineamento rotto quando lo supera; una CLI che non è installata, o che non ha
ancora un file di istruzioni, non viene riportata. I numeri applicati stanno in `INSTRUCTION_READERS`, in
`03-INFRA/scripts/nexgen_core/checks/instruction_limits_checks.py`.

## Cosa toglie un aggiornamento dalla 3.x

Alla fine di ogni ciclo di `nexgen sync` e `nexgen guard` il motore rimuove ciò che le versioni vecchie avevano
installato e che la 4.0 non ha più. Ogni pezzo viene riconosciuto come del motore, una macchina che non ce l'ha non viene
toccata, e un secondo giro non trova niente da fare.

- OpenClaw: il job orario `nexgen-context-guard` (con `openclaw cron rm`), `nexgen` in `plugins.allow` e
  `plugins.entries` di `openclaw.json` (prima una copia), ed `extensions/nexgen` solo quando il suo manifest dice che è
  del motore. Dopo, riavvia OpenClaw.
- Claude Code: il plugin `nexgen@nexgen-engine` che la 3.x installava con `plugins.claude.enabled`, tramite
  `claude plugin`.
- L'avviso di aggiornamento in `~/.bashrc`, `~/.zshrc`, `config.fish` e nel profilo PowerShell sotto
  `~/.config/powershell`: solo il blocco esatto, dopo una copia del file.
- I file di stato del vecchio codice di quote, spesa, adozione e avvisi, per nome esatto; un ruolo `standalone` o `node`
  diventa `workstation`.
- Un collegamento `~/.local/bin/agent-sync` che punta al cancellato `agent-sync.ps1`.

`nexgen doctor` nomina ciò che è rimasto, con cosa fare. Nomina anche ciò che il motore non cambia mai da solo:
`/etc/sudoers.d/nexgen-agents` (per toglierlo serve root), un manifest che avvia ancora `playwright-human-safe.mjs`, e
una macchina i cui avvisi non arrivano a nessuno (imposta `AGENT_ALERT_WEBHOOK_URL`).

## Solo profilo MULTI: scritture aggiuntive del ciclo di guardia (`nexgen sync`, `nexgen guard`, alias `agent-sync apply`, `agent-sync guard`)

- `~/.config/systemd/user/agent-sync.service` e `agent-sync.timer`, più `agent-heartbeat.service`,
  `agent-heartbeat.timer` e `agent-alert@.service`: timer ricorrenti a livello utente, solo su Linux con systemd.
  `agent-sync.timer` esegue `nexgen guard` (pull, rigenerazione dei file di runtime delle CLI, healthcheck, nessun
  push) circa ogni 30 minuti. `agent-heartbeat.timer` esegue ogni ora un passaggio di liveness, controllo dipendenze e
  self-upgrade. `agent-alert@.service` parte solo su `OnFailure` dell'unit della guardia, per lanciare un allarme quando
  la guardia ricorrente stessa smette di girare. `nexgen doctor` inoltre fallisce quando l'ultima corsa pianificata è
  fallita o nessuna è arrivata in fondo da più di 2,5 ore, e avvisa di un tuo drop-in che sostituisce il comando di una
  unit. I nomi delle unit mantengono la grafia storica `agent-sync`,
  `agent-heartbeat` e `agent-alert` anche se il comando sotto è `nexgen`: rinominare una unit systemd su una macchina
  già installata è una migrazione a sé.
- Prima di sovrascrivere il contenuto di un file in cui si fonde (il puntatore alle istruzioni di una CLI, il suo file
  dei permessi o la registrazione di un hook guardrail), il ciclo copia accanto la versione precedente, con suffisso
  `.pre-instructions-<timestamp>.bak` per le fusioni del puntatore alle istruzioni e `.pre-permissions-<timestamp>.bak`
  per quelle di permessi e guardrail. I backup dei puntatori alle istruzioni non ruotano e si accumulano; quelli dei
  permessi tengono i tre più recenti, come le copie `<file>.bak-<timestamp>` che il renderer MCP scrive per
  `~/.claude.json`, la configurazione MCP di Antigravity, quella di OpenCode e `~/.codex/config.toml`. Una terza
  convenzione vale solo per le cartelle di libreria e di viste delle skill: se una cartella reale, non un symlink,
  occupa già il posto di una skill con contenuto diverso, una cartella tua fatta a mano o un residuo di un layout
  vecchio, viene rinominata di lato in `<name>.bak-<timestamp>` prima che il symlink gestito prenda il suo posto, su
  qualsiasi sistema, mai sovrascritta in silenzio.
- `~/.local/bin/nexgen-update` su Linux e macOS, oppure `~/.local/bin/nexgen-update.cmd` su Windows: il comando vero di
  aggiornamento, un launcher sottile generato come ogni altro nome di comando. Trova i dati tramite `AGENT_VAULT_DATA`
  o `KNOWLEDGE_VAULT_PATH`, oppure il solito checkout `~/KnowledgeVault`, poi scarica i tag pubblici delle release e non
  sposta il ramo installato finché non ha mostrato il piano e ricevuto conferma. In una topologia separata con un
  `99-INDEX/ENGINE-PIN.txt` esistente, la transazione confermata aggiorna e committa solo quel pin tramite `vault-push`
  prima del provisioning.
- `~/.nexgen-engine/`: la directory di stato locale della macchina, ridefinibile con `AGENT_STATE_DIR`, che contiene
  file che non si sincronizzano mai:
  - `agent-sync.lock`: il lock di transazione valido su tutto l'host, che porta PID, nome del comando e timestamp di chi
    lo tiene, in testo semplice, per diagnosticare un lock bloccato.
  - `agent-guard-liveness`: un timestamp che la guardia aggiorna a ogni esecuzione riuscita; il battito orario avvisa se
    invecchia.
  - `agent-healthcheck.state`: il registro JSON di debounce degli allarmi dietro ogni notifica, così lo stesso guasto
    non ti avvisa a ogni ciclo.
  - `third-party-upgrades.md`: un report delle dipendenze di terze parti pinnate (skill pinnate a GitHub, server MCP
    pinnati a npm) che si sono mosse a monte o hanno perso il supporto del publisher, più i componenti di terze parti
    che un modulo acceso dichiara di portare (`upstream:` nel catalogo dei moduli). Lo scrive il battito orario e non
    applica niente.
- `~/.claude/settings.json`, il file di impostazioni di Claude, modificato in modo additivo, e solo se il tuo Vault
  privato dichiara `agent-universal-layer/permissions/manifest.yaml`; senza quel file l'intero passo è un no-op, che è
  il caso predefinito. Una voce `hooks` registra `claude-guardrail-adapter.mjs` del motore
  (copiato in `~/.claude/` con il `nexgen-guardrail-core.mjs` condiviso) come hook `PreToolUse` su `Bash`, e copia il
  corpo del guardrail dichiarato in `~/.claude/nexgen-guardrail-hooks/<il nome che dichiara>`, qualunque nome gli dia
  il manifest privato, con un sidecar `~/.claude/nexgen-guardrail.config.json` che lo nomina. L'adapter esiste perché un
  corpo registrato direttamente fallisce aperto: Claude tratta ogni codice di uscita diverso da 2, e ogni timeout, come
  un errore non bloccante ed esegue il comando. L'adapter esegue il corpo in un sottoprocesso, trasforma ogni esito
  anomalo (crash, blocco, file mancante, risposta illeggibile) in una decisione esplicita (`ask`, oppure `deny` sotto
  `bypassPermissions`), ed esce con 2 se fallisce lui. Una registrazione scritta da una versione precedente, dove il
  corpo stesso era l'hook, viene migrata sul posto. La modalità di permesso **non** viene scritta:
  `permissions.defaultMode` e `skipDangerousModePermissionPrompt` appartengono a Claude e a chi sceglie la modalità
  nella sua schermata di impostazioni, e un motore precedente che li riasseriva a ogni ciclo poteva annullare quella
  scelta. Un blocco `posture` rimasto nel manifest privato viene ignorato, e `nexgen doctor` lo dice una volta.
- Hook guardrail di OpenCode e Antigravity, dallo stesso manifest e nello stesso passo. Un hook guardrail può
  avere come target `opencode` o `antigravity` oltre a, o al posto di, `claude`. Il contratto di hook nativo
  di ogni CLI è diverso da quello di Claude, quindi un adapter sottile del motore lo traduce da e verso la forma JSON su
  stdin e stdout che il corpo del guardrail già parla; il corpo resta lo stesso file privato del Vault per ogni CLI a cui
  punta. Tutti e quattro gli adapter condividono un core (`nexgen-guardrail-core.mjs`, distribuito accanto a ciascuno) e
  registrano ogni consultazione in `~/.local/state/guardrail/<cli>.json`, un conteggio e un orario, mai il comando. È
  quello che `nexgen doctor` legge per distinguere un guardrail che la CLI chiama davvero da uno solo registrato.
  - OpenCode: il guardrail è una cartella di plugin, `<opencode config dir>/plugins/nexgen-guardrail/`, che OpenCode
    carica da sola; nulla di essa viene scritto in `opencode.json` o `opencode.jsonc`. La cartella contiene l'adapter
    come `index.mjs` (la forma V2 `{ id, setup(ctx) }`), `nexgen-guardrail-core.mjs`, il corpo dichiarato sotto `hooks/`
    e un sidecar `nexgen-guardrail.config.json`. Il plugin veta un comando negato in
    `ctx.shell.hook("create.before")`, qualunque cosa dicano le regole dei permessi, e risponde alla richiesta di
    permesso in `ctx.permission.hook("evaluate")`. I motori precedenti registravano il file dell'adapter nell'array
    `plugins`; OpenCode 2.0.24 lo rifiuta ("configured plugin path must be a directory") e non chiama più l'hook V1
    `permission.ask`, quindi quel guardrail non veniva mai consultato. La prima esecuzione della versione nuova ritira
    quella registrazione e i file che aveva distribuito, per nome, e lascia stare gli altri plugin. L'unica regola di
    permesso che il motore scrive è `shell: ask`, ed è per il plugin: OpenCode consulta l'hook dei permessi solo per
    un'azione che sta per chiedere. Con quella regola il plugin risponde a ogni comando, `allow` per ciò che il corpo
    permette (quindi non c'è comunque richiesta) e `deny` per il resto, e il sidecar lo registra come `autoAllow` (con
    `strict`, che fa bloccare un guardrail rotto invece di chiedere). Se OpenCode non chiamasse il plugin, ogni comando
    di shell chiederebbe conferma in modo visibile invece di passare non controllato in silenzio. Un `shell: allow`
    lasciato da un motore precedente viene portato a `ask`; un `deny` esplicito sulla stessa coppia non viene mai
    toccato. Del resto dei permessi non viene scritto niente: ciò che fanno `edit` e le altre azioni è impostazione di
    OpenCode. L'oggetto `permission` storico migra una volta in regole equivalenti, così la stessa coppia ha una sola
    fonte di verità. Chi ha scelto `ask` continua a ricevere la richiesta: la regola resta `ask` e `autoAllow` resta
    spento, così il plugin si limita a bloccare un comando negato e la conferma arriva comunque. L'event sink di
    OpenCode non viene più installato, e nemmeno il codice che ripuliva una registrazione storica esiste più: una
    macchina che ne porta ancora una se la tiene.
  - Antigravity: `antigravity-guardrail-adapter.mjs` viene copiato in `~/.gemini/config/antigravity-guardrail-adapter.mjs`
    e registrato come voce `PreToolUse` sotto la chiave `nexgen-guardrail` in `~/.gemini/config/hooks.json`. Ogni altro
    nome di hook di primo livello in quel file, tuo o di un altro strumento, resta intatto. Il corpo dichiarato va in
    `~/.gemini/config/nexgen-guardrail-hooks/`, con lo stesso tipo di sidecar accanto all'adapter. `toolPermission` e
    `artifactReviewPolicy` sono impostazioni dell'app e non vengono scritte. Questo passo gira quando la CLI `agy` ha
    girato qui **oppure** quando ci ha girato l'app Antigravity o l'IDE: leggono tutti lo stesso `hooks.json` globale,
    quindi anche una macchina con l'app e senza CLI viene sorvegliata.
  - Codex: `codex-guardrail-adapter.mjs` viene copiato in `~/.codex/codex-guardrail-adapter.mjs` e registrato come voce
    `PreToolUse` con matcher `Bash` in `~/.codex/hooks.json`, accanto agli hook che hai scritto tu: il motore trova la
    propria voce dal comando e non tocca nessun altro gruppo, evento o file. Il corpo dichiarato va in
    `~/.codex/nexgen-guardrail-hooks/`, con lo stesso tipo di sidecar accanto all'adapter. Codex non esegue un hook
    finché una persona non accetta quella esatta definizione da `/hooks`: il motore scrive la registrazione e mai
    l'accettazione, quindi il primo ciclo stampa cosa devi confermare, e `nexgen doctor` segnala "registrato ma non
    accettato" (e "cambiato dopo l'accettazione") finché non lo fai. `approval_policy` e `sandbox_mode` sono
    impostazioni di Codex e non vengono scritte.
  - Promemoria di salvataggio (con o senza un corpo del guardrail): `nexgen-save-reminder.mjs`, i moduli che ha accanto
    (`nexgen-save-scan.mjs`, `nexgen-save-ledger.mjs`, `nexgen-save-due.mjs`, `nexgen-save-resume.mjs`) e il loro sidecar
    (interruttore, soglia e le frasi che i
    promemoria dicono, nella lingua del motore) vanno nella cartella di configurazione di ogni CLI, e il motore aggiunge i suoi handler **dopo** ogni hook che non è suo, così il consenso posizionale di Codex per
    gli altri hook non viene disturbato. Claude riceve `claude-vault-checkpoint.mjs` su `SessionStart`, un promemoria su
    `Stop` e uno su `UserPromptSubmit` (ciò che un motore precedente aveva registrato su `PreCompact` viene tolto); Codex
    `PreCompact` e `Stop`;
    Antigravity `SessionStart` e `Stop` (non ha un evento di compattazione), sotto la chiave `nexgen-save-reminder` in
    `~/.gemini/config/hooks.json`; OpenCode una cartella plugin `nexgen-save-reminder/` che aggiunge una riga alla
    compattazione. `Stop` parla solo se la sessione ha fatto almeno 40 chiamate a strumenti
    (`save_reminder_tool_calls` nel manifest dei permessi) e nessuna scrittura tramite `vault-library` è riuscita; una
    scrittura su `MEMORY.md` o su `memory/*.md` dentro la cartella di casa di un bot Orca vale come una. Nella chat di un
    bot Orca il turno non viene mai trattenuto: la frase aspetta il prompt successivo, che solo Claude Code porta. Una
    riga, `save_reminders: false` in `03-INFRA/agent-universal-layer/permissions/manifest.yaml`, li spegne (i ganci spariscono solo se
    c'è anche `worker_cleanup: false`), e `nexgen doctor` dice come sta.
  - Il promemoria di `Stop` scrive anche nella cartella di stato del motore: `save-reminder/<cli>-<sessione>` (quante
    volte quella sessione è stata avvisata), `save-reminder/<cli>-<sessione>.pending` (la frase in attesa del prompt
    successivo di una chat di bot) e `unsaved-sessions/<cli>-<sessione>.json` (data, assistente, identificativo
    della sessione, cartella di lavoro, numero di chiamate, percorso del registro della sessione). Della conversazione
    non viene copiato niente.
- Solo Windows, e solo se il tuo Vault privato contiene `03-INFRA/scripts/local-model-agent.ps1` (un adapter
  bring-your-own, mai parte del motore pubblico): quello script viene ricollegato, o copiato quando i privilegi di
  symlink mancano, in `~/.local/bin/local-model-agent.ps1`, accanto a due wrapper stabili,
  `~/.local/bin/local-worker.ps1` e `~/.local/bin/local-agent.ps1`.
- I quattro percorsi di configurazione di Antigravity. `~/.gemini/config/mcp_config.json` è il file canonico;
  `~/.gemini/{antigravity,antigravity-cli,antigravity-ide}/mcp_config.json` sono link a esso, copie dove i link non si
  possono fare. Un file reale già presente in uno di quei tre percorsi viene prima salvato accanto a sé, e i server che
  contiene e che il file canonico non ha vengono portati dentro. Il renderer migra una volta il layout che le versioni
  precedenti scrivevano (il file reale in `~/.gemini/antigravity/`), con lo stesso salvataggio.
- Il browser non scrive niente. `@playwright/mcp` parte dal manifest in modo a estensione (`--extension --background
  --no-webmcp`) e si attacca al Chrome che hai già aperto, tramite l'estensione Playwright. Il motore non apre nessuna
  porta di debug, non tiene un profilo del browser suo, non modifica niente nella cache di npm e non tocca mai un file
  `.desktop` di Chrome. Vedi [browser.md](browser.md).

### Windows: attività pianificata e wrapper nascosto

Su Windows ogni esecuzione di `nexgen sync` e `nexgen guard` (`install_scheduler` in `nexgen_core/scheduler.py`)
ripara da sola gli stessi trigger ricorrenti che systemd fornisce su Linux, usando solo il tuo account utente, senza
elevazione e senza servizio:

- Due wrapper VBS nascosti, `start-agent-sync-hidden.vbs` e `start-agent-heartbeat-hidden.vbs`, vengono scritti sotto
  `~/.local/state/`. Quel percorso è fisso per lo scheduler di Windows ed è separato dalla directory di stato
  `~/.nexgen-engine/`. Ognuno conserva i valori risolti di motore, dati del Vault, Vault e ramo, poi richiama lo shim
  installato `agent-sync.cmd` (modalità `guard` o `heartbeat`) tramite `cmd.exe /c`, con finestra nascosta, così nessuna
  console lampeggia a ogni ciclo.
- Le voci di Task Scheduler chiamate `KnowledgeVault Agent Sync` (ogni 30 minuti), `KnowledgeVault Agent Sync Logon`
  (all'accesso) e `KnowledgeVault Agent Heartbeat` (ogni ora) vengono create o aggiornate con `schtasks.exe`. Tutte e tre
  richiamano il loro wrapper VBS tramite `wscript.exe`.
- Se il trigger di accesso non si riesce a registrare (errore di `schtasks.exe`), una copia del wrapper di sync va nella
  cartella Esecuzione automatica (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\KnowledgeVault Agent
  Sync.vbs`) così la guardia ricorrente gira comunque dopo l'accesso.

La politica dei remoti è dato privato, non derivato di runtime del motore. In un Vault MULTI può essere dichiarata in
`03-INFRA/agent-universal-layer/sync/remotes.yaml`, partendo dal pubblico `remotes.yaml.example`. Vedi
[sync-contract.md](sync-contract.md).

## `nexgen doctor`: cosa controlla, e l'unica vera chiamata di rete

`nexgen doctor` (alias `agent-doctor`) esegue per impostazione predefinita controlli in sola lettura sui file locali:
allineamento Git, validità del manifest MCP, se la configurazione generata di ogni CLI porta davvero ogni server atteso
dal manifest, materializzazione delle skill, allineamento dei puntatori alle istruzioni, igiene dei file di bootstrap
e se valori con forma di segreto sono finiti in file tracciati. `--fix` (`--remedy`) applica i rimedi automatici che
alcuni controlli portano. `--strict` cambia solo come un risultato *indeterminato* influisce sul codice di uscita, dove
indeterminato significa un controllo che non ha potuto concludere, per esempio una CLI mai avviata su questa macchina;
non attiva nessun controllo aggiuntivo.

L'unico controllo che raggiunge la rete è la sonda di raggiungibilità MCP. Per ogni connettore che il manifest marca
`tier: core` (per esempio `vault-library`) la cui precondizione `require_env` è
soddisfatta, apre una connessione TCP grezza verso host e porta di quel connettore, con un timeout breve per connettore,
e riporta se qualcosa è in ascolto. È un semplice connect su socket, non una sessione CLI: non avvia nessun processo
`agy`, `opencode`, `claude` o `codex`, non consuma quota di modelli e gira a ogni invocazione, qualunque sia `--strict`.
Nessuna variabile d'ambiente lo salta.

Un connettore che su questa macchina non ha un indirizzo riceve l'altra metà della stessa domanda. Firecrawl è l'API
cloud del fornitore, quindi a decidere se esiste qui è la sua chiave: `nexgen doctor` riporta se `FIRECRAWL_API_KEY` è
presente, e legge solo la presenza, senza mai confrontare, stampare o scrivere il valore in un report, in un allarme o
in un log. Una macchina senza chiave riceve un avviso che nomina il comando per salvarla, non un guasto: rinunciare al
connettore è una scelta.

## `99-SECRETS/`

Solo locale. Gli agenti, seguendo il flusso in `99-SECRETS/README.md`, possono scrivere
`99-SECRETS/secrets-registry.md` (solo nomi e variabili d'ambiente, mai valori, tracciato in git). Il motore non scrive
mai valori di credenziali: restano nei keyring e negli archivi di ambiente di ogni macchina, fuori dal Vault. Niente nel
motore scrive nemmeno il registro; lo popola un agente o lo popoli tu a mano quando aggiungi un segreto.

## Cosa è installato, e di chi è

`nexgen info` elenca i server MCP e le skill presenti su questa macchina: di chi è ciascuno, a cosa è pinnato e se
a monte qualcosa si è mosso. Legge solo file locali. La risposta su cosa si è mosso a monte è quella che l'ultimo
controllo orario delle dipendenze ha lasciato, quindi `info` risponde subito e non tocca mai la rete.

### Di chi è un elemento

Una parola per server e per skill.

| Parola | Significato | Cosa lo aggiorna |
| --- | --- | --- |
| `core` | Arriva con il motore. | `nexgen update`: lo porta il motore. |
| `yours` | Vive nel tuo Vault o sul tuo disco. | Tu. Nessun altro lo tocca. |
| `third-party` | Pacchetto, repository o servizio di qualcun altro. | `nexgen mcp update` / `nexgen skills update`, dopo che il guardiano l'ha esaminato. |

Un server si giudica da come parte. Un launcher di pacchetti (`npx`, `uvx`, `docker`, ...) è di terze parti qualunque
cosa gli venga passata come argomento; un percorso sotto `${AGENT_ENGINE_ROOT}` o un comando `nexgen-*` è core; un
percorso nel tuo Vault o un percorso assoluto sul tuo disco è tuo. Una skill si giudica dal suo `origin`: `engine` è
core, `vault` è tua, `github`, `installer` e `upstream` sono di terze parti. C'è un caso che prevale: una skill che il
motore distribuisce, tenuta nel Vault con `origin: vault`, conta come core, e `info` dice se la copia nel Vault
corrisponde ancora a quella del motore.
### Cosa dice ogni riga

Per un server: dove è montato (`direct`, `lazy` per dietro il gateway, `mixed`, `off`, `in prova`/`trial`, con tra
parentesi le CLI a cui è limitato), la versione a cui è pinnato e, sotto, le note:

- `upstream X available (pinned Y)`, più se il guardiano ha autorizzato il cambio o lo trattiene, con il motivo
  detto in parole semplici;
- `not pinned`: un server `npx` senza `package@version` esegue quello che il registro serve oggi, e il controllo
  delle dipendenze non lo vede. Pinalo nel manifest.
- `N tools hidden`: il `tools_deny` della voce (vedi [lazy-mcp.md](lazy-mcp.md)).
- perché un server non è montato da nessuna parte.

Per una skill: origine e pin, se a monte si è mosso qualcosa, se è dichiarata ma non installata qui e, per una skill
core con una copia nel Vault, se la copia differisce da quella del motore. Quella che gira è la copia, quindi non segue
gli aggiornamenti del motore: identica oggi, vecchia dopo la release successiva. `nexgen skills adopt` te la
restituisce (sotto).

Le skill che sono semplicemente tue compaiono come numero; `nexgen info --all` le elenca tutte. `nexgen info --json`
porta gli stessi dati sotto `extensions`.
### Le skill che distribuisce il motore

Le installazioni più vecchie copiavano le skill iniziali del motore nel Vault e dichiaravano le copie `origin: vault`.
Una copia si congela il giorno in cui nasce: la release successiva corregge la skill, la copia tiene il testo vecchio,
e ogni CLI esegue la copia. `origin: engine` collega invece la cartella del motore, quindi `nexgen update` è l'unico
passo.

`nexgen skills adopt` elenca le copie e dice quali sono identiche a quelle del motore e quali no.
`nexgen skills adopt --all` converte quelle identiche: cambia la riga `origin` della voce (nient'altro nel manifest,
commenti compresi), sposta la copia del Vault in una cartella di backup nella directory di stato della macchina e
ricollega. Una copia che differisce resta com'è, perché può contenere qualcosa che hai scritto tu; guarda cosa
differisce, poi nominala con `--force` se il testo del motore è quello che vuoi. `nexgen doctor` avvisa finché una
copia del genere esiste, e `doctor --fix` converte quelle identiche. Pubblica il risultato con `nexgen vault push`
così le altre macchine seguono.

Una skill che vuoi tenere a modo tuo resta `origin: vault` ed è semplicemente tua: nessuno la tocca e smette di essere
segnalata quando non condivide più il nome con una skill del motore. Rinominala per dirlo.

## Cosa questo non fa mai

Niente sudo, niente modifiche fuori dalla tua home, niente telemetria e nessun push a un remoto git se non quando tu o
un agente eseguite esplicitamente un passo di pubblicazione. Ogni chiamata di rete raggiunge un servizio che hai messo
in piedi tu: la modalità Cloud-Server raggiunge solo la VPS a cui la punti, attraverso il tunnel SSH che hai
configurato, e l'altro caso è la sonda TCP del doctor descritta sopra.
