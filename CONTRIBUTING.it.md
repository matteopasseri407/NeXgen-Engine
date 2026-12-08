# Contribuire

🇬🇧 [English](CONTRIBUTING.md)

Questo è un progetto con un solo maintainer. I contributi sono benvenuti, quindi regola le aspettative: la revisione
può richiedere tempo, e non ogni pull request rientra nello scopo del progetto anche quando è fatta bene (vedi "Design
boundaries" e "Scope and limitations" in [README.md](README.it.md)).

## Prima di scrivere codice

Per un contributo esterno più grande di una piccola correzione, apri una issue che descrive il problema e l'approccio
che proponi. Ti risparmia dal costruire qualcosa che non segue la direzione del progetto. Per una correzione piccola e
ovvia, come un refuso, un link rotto o un bug chiaro con una correzione di una riga, basta la pull request.

Per il lavoro di manutenzione assistito dall'AI, parti da [AGENTS.md](AGENTS.md), poi dalla tabella dei proprietari qui
sotto. Un compito di manutenzione autorizzato usa `developer` e un worktree isolato; non richiede una issue nuova né un
ramo per ogni correzione. Leggi i chiamanti e i test coinvolti prima di modificare. Cambia il proprietario, mantieni la
compatibilità al confine esistente, e integra dopo la verifica.

## Preparare l'ambiente di sviluppo

Usa Python 3.11 o più recente e installa le dipendenze di sviluppo:

```sh
python -m venv .venv
# Attiva .venv con il comando di attivazione della tua shell.
python -m pip install -e '.[dev]'
python 03-INFRA/scripts/check_engine.py
```

L'ultimo comando esegue il cancello della baseline Ruff committata, il cancello di disciplina su dimensioni e shell (un
file o una funzione troppo grande può esistere ma non crescere) e l'intera suite pytest. Si ferma al primo cancello che
fallisce e non invoca mai sync o release. Per un cambiamento circoscritto, passa prima il file di test pertinente ed
esegui il comando completo prima dell'integrazione. Correggi i nuovi rilievi del linter invece di rigenerare la
baseline.

Il cancello prima del push esegue i test di ogni commit `fix` non pubblicato, due commit alla volta, e stampa una riga
quando ciascuno è deciso. Una prova verde resta in memoria fuori dal repository, così il push successivo non la ripete.
`NEXGEN_GATE_JOBS` cambia quanti commit si giudicano insieme e `NEXGEN_GATE_MEMORY=0` rifà tutte le prove.
Su Windows conviene un Python che non venga dal Microsoft Store: Windows può chiudere in blocco i processi del Python
dello Store, e `check_engine.py` e `discipline init` lo segnalano.

Prima di ogni prova, il cancello lancia il controllo anti-fughe della CI su ogni commit non pubblicato, merge compresi.
Un valore tolto da un commit successivo viene rifiutato lo stesso: va rifatto il commit che l'ha aggiunto. Serve
`gitleaks`, e senza rifiuta.

### Dividere il computer

`check_engine.py` gira a priorità sotto il normale, e con lui ruff, il cancello, pytest e i loro figli;
`NEXGEN_LOW_PRIORITY=0` la lascia normale. Ogni corsa di pytest, anche scritta a mano, prende uno dei 2 posti di questo
computer (`NEXGEN_TEST_SLOTS`, 0 per nessun limite) e dice quando ne sta aspettando uno; se i file di lock non si possono
creare, o nessun posto si libera entro un'ora, gira lo stesso. In CI sono spenti entrambi. Il cancello prende il posto
da sé prima di ogni corsa di prova, così l'attesa non conta nei suoi 10 minuti; se in un'ora non se ne libera nessuno,
rifiuta e dice che il computer era occupato.

### Dove la suite mette i file temporanei

Su Windows `%TEMP%` è `C:\Users\<tu>\AppData\Local\Temp`, dentro la tua home, e tutto ciò che osserva la home con un solo
handle ricorsivo vede le migliaia di file che una suite crea e cancella lì come una tempesta di eventi che non riesce a piegare. `tests/conftest.py` imposta quindi `PYTEST_DEBUG_TEMPROOT` prima che esista il primo `tmp_path`, e
pytest tiene i suoi alberi numerati in `%SystemDrive%\Temp\nexgen-<utente>`, oppure in `%PUBLIC%\nexgen-<utente>` quando
il primo non è scrivibile. Imposta `NEXGEN_SCRATCH_ROOT` per scegliere tu la cartella; un `PYTEST_DEBUG_TEMPROOT` già
impostato da chi chiama non viene mai sovrascritto, ed è ciò su cui conta un job CI puntato a un disco veloce. pytest
ruota gli ultimi tre alberi numerati e cancella gli altri. Su Linux la directory temporanea di sistema è già fuori dalla
home e non cambia niente.

### Trovare il modulo giusto

| Comportamento | Proprietario | Test più vicini in `03-INFRA/agent-universal-layer/tests/` |
| --- | --- | --- |
| Scritture atomiche, backup, artefatti privati | `nexgen_core/files.py` | `test_nexgen_foundations.py`, `test_nexgen_quality_regressions.py` |
| Aggiornamenti di terzi (`nexgen skills update`, `nexgen mcp update`): cosa si muove, cosa aspetta, approvazione, annullamento, rollback | `nexgen_core/thirdparty_update.py`; approvazione in `thirdparty_approve.py`, rollback in `thirdparty_snapshot.py`, annullamento in `thirdparty_undo.py` | `test_nexgen_tpupdate*.py` |
| Alzare un pin e il guardiano che lo giudica | `nexgen_core/thirdparty_bump.py`, `thirdparty_guard.py` | `test_nexgen_bump.py`, `test_nexgen_bump_file_contract.py` |
| Ordine delle fasi di sync e stato dei guasti | `nexgen_core/guard.py` | `test_nexgen_phase3.py`, `test_nexgen_quality_regressions.py` |
| Download, sostituzione e pin delle skill | `nexgen_core/skill_sources.py` | `test_nexgen_skill_fetch.py`, `test_nexgen_skill_versions.py`, `test_nexgen_lazy_skills.py`, `test_nexgen_quality_regressions.py` |
| Pagina di catalogo delle skill (`~/.agents/skills/INDEX.md`) | `nexgen_core/skill_index.py` | `test_nexgen_skill_deps.py` |
| Dove un processo mette i suoi file temporanei | `nexgen_core/scratch.py`; il chiamante è `tests/conftest.py` | `test_nexgen_pytest_scratch_root.py` |
| Lock dell'host | `nexgen_core/lock.py` | `test_nexgen_lock.py` |
| Posti per le corse di test pesanti, priorità bassa | `nexgen_core/heavy_slots.py`, `nexgen_core/processes.py` | `test_nexgen_heavy_slots.py`, `test_nexgen_low_priority.py` |
| Rimozione dei workspace Orca finiti | `nexgen_core/orca_clean.py`; letture di Orca in `orca_workspaces.py`; processi che usano una cartella in `folder_users.py` | `test_nexgen_orca_clean.py`, `test_nexgen_folder_users.py` |
| Ripiego della versione in un checkout sorgente | `nexgen_local/version.py` | `test_nexgen_command_surface.py` |
| Dispatch della CLI locale e configurazione della corsia | `nexgen_local/cli.py`, `nexgen_local/cmds/base.py`, `nexgen_local/config.py`; comandi in `cmds/` | `test_nexgen_command_surface.py`, `test_nexgen_local_help_surface.py` |
| Persistenza dei token OAuth e payload di refresh | `nexgen_local/connectors/token_store.py`; richieste ai provider in `auth.py` e `drive.py` | `test_nexgen_stabilization_contracts.py`, `test_nexgen_google_client.py` |
| Id delle proposte, approvazione esclusiva e tentativi durevoli | `nexgen_local/proposals.py`; il cancello di upload in `drive_mcp.py` | `test_nexgen_proposal_execution.py`, `test_nexgen_local_drive_mcp.py`, `test_nexgen_gatefamssplit_pinning.py` |
| Componenti di terze parti dentro i moduli (`upstream:` nel catalogo dei moduli) | `nexgen_core/modules.py` (la dichiarazione), `nexgen_core/depwatch.py` (legge il pin, interroga monte) | `test_nexgen_module_upstream.py`, `test_nexgen_depwatch_abandoned.py`, `test_nexgen_playwright_pin.py` |
| Pulizia dei sottoprocessi posseduti e adapter di avvio Windows | `nexgen_core/processes.py` | `test_nexgen_mcp_transport.py`, `test_vault_groom.py` |
| Pubblicazione del Vault e file selezionati | `nexgen_core/git_ops_publish.py` (`git_ops.py` lo ri-esporta) | `test_nexgen_scoped_publish.py` |
| Indicizzazione del Vault MCP autonomo e pubblicazione delle note | `deploy/vault-mcp/src/vault_mcp_server/vault.py` | `test_deploy_vault_mcp.py` |
| Cancelli dei percorsi OCR e letture di immagini con limite | `deploy/ocr/mcp/vault_ocr_mcp.py` | `test_deploy_ocr_mcp.py` |
| Politica di montaggio MCP e conservazione dei connettori privati | `nexgen_core/renderer.py`; scrittori di dialetto in `mcp_render/` | `test_nexgen_mcp_preservation.py`, `test_nexgen_phase2.py`, `test_nexgen_lazy_mcp.py` |
| Scadenze MCP pigre, incorniciatura e correlazione delle risposte, concorrenza, ambiente dei figli, separazione lettura/scrittura | `03-INFRA/agent-universal-layer/mcp/lazy-mcp.py` (vedi [lazy-mcp.md](docs/it/lazy-mcp.md)) | `test_nexgen_mcp_transport.py`, `test_nexgen_lazy_mcp.py`, `test_nexgen_lazy_mcp_serving.py` |
| Aggiornamento a release del motore e pin meccanico | `nexgen_core/updater.py`; i passi numerati e i loro limiti in `updater_steps.py`, il blocco uno-alla-volta e la riparazione di un aggiornamento interrotto in `updater_lock.py` | `test_nexgen_update_command.py`, `test_nexgen_update_json.py`, `test_nexgen_update_lock.py`, `test_nexgen_update_interrupted.py` |
| Server MCP e skill installati: provenienza, pin, stato a monte (`nexgen info`) | `nexgen_core/extensions.py`; le sezioni in `nexgen_core/tools/info.py` (vedi [what-gets-written.md](docs/it/what-gets-written.md#cosa-è-installato-e-di-chi-è)) | `test_nexgen_extensions.py` |
| Guardrail di OpenCode: cartella di plugin, hook V2, pulizia storica | `agent-universal-layer/hooks/opencode-guardrail-plugin.mjs`, `nexgen-guardrail-core.mjs`; `nexgen_core/runtimes/opencode.py` | `test_nexgen_guardrail_adapters.py`, `test_runtimes.py`, `test_nexgen_opencode_live.py` (binario reale, saltato se manca) |
| Skill distribuite dal motore, tenute come copie congelate nel Vault (`nexgen skill adopt`, `skills.engine_copies`) | `nexgen_core/skill_adopt.py`; `check_skill_engine_copies` in `nexgen_core/checks/skill_checks.py` | `test_nexgen_skill_adopt.py` |
| Da dove viene la credenziale di un server (processo, `environment.d`, deposito dei segreti) | `_declared_value` in `agent-universal-layer/mcp/lazy-mcp.py`; `nexgen_core/deposit_env.py` | `test_nexgen_mcp_credentials.py`, `test_nexgen_mcp_trim.py` |
| Provare ogni server MCP prima di tenere il cambio di un pin | `verify_servers` in `nexgen_core/mcp_check.py`, chiamato da `thirdparty_update.py` | `test_nexgen_tpupdate.py`, `test_nexgen_mcp_check.py` |
| Corsie dei contributori | `nexgen_core/lanes.py` | `test_nexgen_lanes.py` |
| Allarme sulle dimensioni (coda di split), cancello shell e PowerShell, integrità dei test, prove di test per commit | `nexgen_core/discipline/` (`python 03-INFRA/scripts/discipline.py`) | `test_nexgen_discipline_*.py` |

Controlla i nomi reali dei file prima di scegliere un test. I moduli a grafo guidano le funzioni decisionali esistenti;
non tengono una seconda implementazione. Importa gli helper dal loro proprietario.

Gli aggiornamenti dei pin usano `nexgen_core/files.py` invece di un secondo scrittore atomico. Gli snapshot di recupero
usano lo stesso proprietario; `backup_file` accetta uno snapshot testuale già letto senza
generare una seconda politica di nomi. I dialetti MCP condividono `McpRenderer.unmounted_server_names` per le decisioni
di montaggio. Download e collocazione delle skill condividono `github_skill_source` per i confini dei repository. I
registri di versione delle skill devono essere mappe leggibili da nomi a stringhe di versione. Un registro non valido
viene conservato e segnalato dal doctor. Una scrittura di pin fallita fa fallire il sync; i byte cambiati da soli non
certificano un aggiornamento completato. Il lock dell'host del registro serializza la sua lettura e la sua scrittura,
conservando i pin degli scrittori concorrenti senza annidare il lock globale del sync.

MCP pigro e grooming del Vault condividono `nexgen_core/processes.py` per terminare alberi di sottoprocessi
posseduti. Passa solo un gruppo di processi creato da chi chiama. L'MCP pigro applica le scadenze di avvio e dei tool del
manifest all'I/O RPC, comprese le scritture sulla pipe, e limita i byte ricevuti a 8 MiB per scambio. Il provisioning ha
scadenze proprie. Un processo di supporto che il gateway può raggiungere dichiara il proprio stdin (`DEVNULL`), perché
lo stdin del gateway è il flusso del protocollo, e `test_nexgen_subprocess_stdin_contract.py` fa fallire un avvio che lo
omette. Una chiamata a un tool andata in timeout ha esito sconosciuto e non viene mai ritentata automaticamente. Solo
risposte JSON-RPC corrispondenti completano una richiesta; notifiche e risposte ad altre richieste no.

I comandi dell'updater del motore
usano lo stesso proprietario dei processi, con un budget Git di 120 secondi e un budget di comando di 600 secondi, e ogni passo numerato di un aggiornamento ha il suo limite (`updater_steps.py`). Nessun comando dell'updater aspetta una tastiera: un figlio riceve `stdin=DEVNULL`, e una domanda senza terminale è rifiutata con la riga da scrivere. I
guasti dopo l'inizio della mutazione conservano il commit precedente e le istruzioni di recupero manuale. Non dedurre un
rollback da un comando fallito; verifica il ref reale prima di descrivere l'esito.

I tipi dei campi JSON del router vengono validati prima che percorsi o parole chiave siano usati; le forme malformate
usano un instradamento deterministico senza un'altra richiesta al modello. Il cancello di upload tiene
`proposals.proposal_lock` prima di caricare l'artefatto fino alla memoria finale. Un rifiuto di prendere il lock libera
qualsiasi acquisizione precedente senza consumare la proposta. Dopo la validazione e la ricevuta di intento,
`record_attempt` persiste `attempted_at` prima di chiamare il provider. Un tentativo precedente senza completamento
salvato è incerto e non può essere ripetuto, nemmeno dopo un'eccezione o un'interruzione. Controlla il suo esito reale
prima di preparare una nuova proposta, e non azzerare mai il campo del tentativo per riprovare. `applied_at` resta prova
di un completamento restituito e salvato; un tentativo da solo non va descritto come successo né come pronto per
l'approvazione. Gli artefatti più vecchi omettono `attempted_at` e si caricano con il suo valore vuoto. Gli id delle
proposte appartengono a `proposals.py`, che `drive_mcp.py` importa per id, hash e registri dei tentativi. Creazione e
aggiornamento delle proposte Drive usano lo scrittore atomico privato. Il vecchio marcatore `sending_at` viene letto come
`attempted_at`, anche negli elenchi. I metadati di upload vengono legati allo staging con un'impronta versionata. Le
impronte mancanti richiedono una proposta nuova; quelle vecchie e non ambigue restano leggibili. Le impronte rilevano
campi cambiati; non sono firme contro uno scrittore che controlla l'intero JSON. L'id dell'artefatto deve corrispondere
al nome del file bloccato prima di caricare il cancello, e cambiare un id non deve mai dirottare il tentativo durevole
in un file diverso.


`cmds/base.py` possiede la configurazione della CLI locale e l'adapter dei modelli, compreso il confine di compatibilità
per i chiamanti più vecchi che fanno patch su `cli._config` o `cli._llm`. I comandi di dominio importano quegli helper
direttamente. Google e
Outlook condividono pubblicazione dei token e fusione dei payload di refresh tramite `token_store.py`, mentre ogni
provider mantiene il proprio endpoint e i propri scope. La diagnostica dei guasti su credenziali e manifest registra
l'operazione e il tipo di eccezione; i messaggi grezzi delle eccezioni possono contenere URL di token o contenuti di
configurazione, quindi tieni quei payload fuori dai log.

Per un bug, aggiungi prima un test che fallisce per il comportamento segnalato. Controlla anche il percorso di guasto
oltre a quello di successo: una scrittura fallita deve conservare i byte vecchi, una sostituzione fallita deve
ripristinare la fonte attiva, e un errore operativo del modello non deve causare un tentativo non richiesto. Riesegui i
test pertinenti dopo la correzione, ispeziona il diff, poi esegui il cancello completo prima del merge. Registra ogni
piattaforma o provider live non testato; un endpoint sintetico dimostra il comportamento del driver, non la disponibilità
in produzione di un provider.

### Lavorare accanto a un motore installato

Segui il contratto developer e main in [AGENTS.md](AGENTS.md). Se un'altra sessione usa lo stesso checkout, crea un
worktree Git separato; cambiare ramo in una cartella condivisa non isola i file delle due sessioni.

Preferisci le fixture sintetiche della suite di regressione per i cambiamenti di runtime. I test reindirizzano i percorsi
coinvolti e disattivano le mutazioni dell'host. La fixture condivisa rimuove le sostituzioni di configurazione e stato
ereditate, e i test di override forniscono percorsi temporanei espliciti. Un sync manuale è un'operazione di scrittura
dal vivo se non lo isoli apposta: `NEXGEN_HOME` cambia la home predefinita, ma `CODEX_HOME`, `XDG_CONFIG_HOME`,
`AGENT_STATE_DIR` e `AGENT_VAULT_DATA` possono comunque selezionare percorsi espliciti. Usa percorsi usa e getta per
tutti e imposta `NEXGEN_DISABLE_HOST_MUTATIONS=1` prima di un esperimento manuale. Non puntare mai un sync di sviluppo a
una configurazione installata per vedere cosa succede.

### Prima di taggare una release

```sh
python3 03-INFRA/scripts/nexgen_core/release.py preflight
```

Controlla le cose che sono state dimenticate almeno una volta: che `VERSION` sia una versione vera e più nuova dell'ultimo
tag, che i launcher a cui puntano i symlink della release precedente corrispondano alla tabella che li genera, che
nessuno strumento privato del maintainer sia arrivato nell'albero pubblico, e che il cancello del linter passi invece di
essere stato rigenerato.

`nexgen release ship` esegue questo preflight da solo, quindi un maintainer lo usa a parte solo per controllare una
release prima di iniziarla.

## Cosa controlla la CI su ogni PR

Tutto questo gira da solo (`.github/workflows/ci.yml`) e deve passare:

- Controlli di sintassi Python, YAML e shell, più `install.sh --check`
- Una scansione dei segreti su ogni commit aggiunto dalla PR (segreti, percorsi personali scritti a mano; vedi
  [SECURITY.it.md](SECURITY.it.md))
- `ruff` contro una baseline committata (`03-INFRA/ruff-baseline.json`), che fallisce solo su un rilievo nuovo o su uno
  esistente peggiorato, non sul debito preesistente
- `shellcheck` su ogni file `.sh`
- `pip-audit` su ogni `requirements*.txt`
- Validazione `docker compose config` per ogni stack di deploy
- Analisi statica `PSScriptAnalyzer` su ogni file `.ps1`
- Uno smoke test dal vivo del server `vault-mcp` incluso: build, esecuzione, percorso di scrittura MCP reale, verifica
  del commit
- L'intera suite di regressione pytest, su `ubuntu-latest` e su `windows-latest`

Una pull request con la CI rossa non viene unita. Se un controllo fallisce e ritieni che sbagli, per esempio un falso
positivo nella scansione dei segreti, dillo nella pull request invece di aggirare il cancello.

## Guardrail di scopo da conoscere prima di iniziare

- **Note e infrastruttura hanno percorsi di scrittura separati.** Se il tuo cambiamento tocca come si scrive nel Vault,
  conserva il confine di scrittura documentato in [README.md](README.it.md) e prova il percorso di commit MCP reale.
- **Il multipiattaforma fa parte del "fatto".** Un cambiamento di runtime richiede i cancelli di test Linux e Windows,
  oppure un limite documentato esplicitamente. Metti il comportamento condiviso in Python e tieni sottili i launcher di
  shell. Vedi la regola "Definition of done cross-platform" in `03-INFRA/agent-universal-layer/instructions/AGENTS.md`.
- **Non modificare a mano i file generati.** `render.py`, `agent_sync.py` e `nexgen skill sync` generano la configurazione
  per CLI dai manifest canonici. Se un dialetto generato è sbagliato, correggi il generatore, non l'output.

## Pubblicare

Committa lo sviluppo su `developer`, seguendo [AGENTS.md](AGENTS.md), con le note di rilascio sotto `## [Unreleased]` in
`CHANGELOG.md`. Un maintainer pubblica dal checkout di sviluppo con un solo comando:

```sh
nexgen release ship minor --install   # oppure patch / major / X.Y.Z
```

Apre la pull request da `developer` a `main`, la unisce solo dopo che i controlli richiesti passano, firma il tag di
release sul merge verificato con la chiave di quella macchina (rifiutandolo se le copie installate non accetterebbero il
firmatario), e aspetta il workflow di release e il merge di `main` di nuovo in `developer`. Entrambi i rami restano. I
passi, e come riprende un'esecuzione fermata, sono in [docs/agent-lanes.md](docs/it/agent-lanes.md#rilascio).

## Licenza

Inviando una pull request accetti che il tuo contributo possa essere incluso in questo progetto con la sua licenza
esistente ([PolyForm Noncommercial 1.0.0](LICENSE)).
