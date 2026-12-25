# Aggiornare il motore: i dettagli

La versione breve per una persona è [updating.md](updating.md). Questa pagina è il riferimento.

🇬🇧 [English](../upgrade.md)

Questa guida copre le installazioni da Git. Se hai installato il pacchetto con `uv` o `pipx`, aggiornalo con quel
gestore di pacchetti: `nexgen update` richiede un checkout Git del motore.

Un solo clone, come `~/KnowledgeVault`, può contenere sia il codice del motore sia i tuoi dati privati. Un'installazione
separata li tiene in clone distinti, scelti da `AGENT_ENGINE_ROOT` e `AGENT_VAULT_DATA`. L'updater gestisce entrambe le
disposizioni, e un'installazione separata registra la versione del motore in `99-INDEX/ENGINE-PIN.txt`.

## Perché tenere traccia della versione

I tuoi dati (manifest, istruzioni, skill) sono scritti contro un comportamento noto del motore. Prendere ogni volta
l'ultimo `main` cambierebbe la tua configurazione in esecuzione senza che tu l'abbia deciso. Il file `VERSION` nel tuo
clone, che `cat VERSION` stampa, è la versione che stai davvero eseguendo; spostala solo quando lo scegli tu.

## Capire se c'è un aggiornamento

`nexgen upgrades`, equivalente a `nexgen update --check`, funziona su entrambe le topologie: scarica i tag di `origin`,
in sola lettura, e riporta se esiste un tag rilasciato più nuovo del tuo `VERSION`. La modalità di controllo lascia
intatta la versione installata. Il battito pianificato tenta separatamente aggiornamenti automatici non presidiati, entro il
tetto delle release patch. `nexgen doctor` controlla l'allineamento; è il comando di aggiornamento a dirti di una
release più nuova.

Per controllare a mano:

```bash
cd ~/KnowledgeVault   # o dove l'hai clonato
git fetch --tags origin
git tag --merged origin/main --sort=-v:refname | head -1   # ultimo tag rilasciato
cat VERSION                                                  # la versione che stai davvero eseguendo
```

Se l'ultimo tag è più nuovo di `VERSION`, c'è un aggiornamento.

## Canali

Le build di sviluppo sono per chi lavora al motore. Il valore predefinito è `stable`, che segue i tag rilasciati di
`main`. Un'installazione apre `nightly` o `beta` nella propria configurazione privata
(`update.allow_channels: [nightly, beta]` in `sync/remotes.yaml`) e ricorda la scelta con
`nexgen update --channel nightly`. `nightly` segue la punta di `developer` solo quando è firmata e i suoi cancelli CI
(leak scan, suite Linux, gate Windows veloce) sono verdi su quel commit. `beta` segue solo l'ultimo commit firmato che
la suite nightly completa ha dimostrato su Windows e Linux.

## Avvisi di aggiornamento

Il motore non stampa più un invito ad aggiornare nella shell o all'accesso. `nexgen update --check` dice se esiste una release più nuova, e il battito orario applica da solo le release di patch e ti avvisa tramite il megafono quando un aggiornamento è stato rifiutato o annullato. Un hook di shell o un'attività di avvio lasciati da un motore più vecchio chiamano un comando che ora non fa niente, quindi sono innocui; toglili quando vuoi.

## Aggiornare

La strada normale è il comando multipiattaforma che installa il provisioner MULTI:

```bash
nexgen update --check
nexgen update
```

(Nome storico, ancora installato e funzionante: `nexgen-update`.)

Il primo comando scarica i tag rilasciati e stampa il changelog senza spostare il ramo né cambiare file installati. Il
secondo ripete i controlli, mostra il piano di merge, provisioning e doctor, e chiede conferma. Note, impostazioni e file
che non hai ancora salvato non lo fermano e non vengono toccati. Si ferma solo se hai cambiato un file del motore che la
versione nuova cambia anche lei: dice quale, e ti chiede di spostare la tua copia fuori dalla cartella e rilanciarlo. `nexgen update --yes` è la conferma esplicita (e l'unica che
hanno un bot o uno script: senza `--yes` e senza un terminale il comando si ferma subito con codice di uscita 2 e la
riga da scrivere; non aspetta mai una tastiera). `--json` stampa un solo oggetto su stdout, mentre i passi numerati
("3/6 Installo v4.0.0...") vanno su stderr. Ogni passo ha il suo tempo massimo, e `NEXGEN_UPDATE_TIMEOUT_SCALE=3` li
allunga tutti di tre volte. Su una macchina gira un solo aggiornamento alla volta: un secondo esce subito (codice 75) e
dice quale processo tiene il blocco. Un aggiornamento interrotto a metà lo porta a termine il giro dopo, insieme
a quello che hai scritto nel frattempo, e fino ad allora `nexgen doctor` dice la versione e il comando. Oltre a questo, `nexgen update --unattended` in più rifiuta ogni salto più grande di una release patch. Una macchina da maintainer può
alzare il tetto alle release minor con `nexgen update --set-unattended-ceiling minor`, salvato nella directory di stato
di questa macchina; `patch` lo riporta indietro. Una release major non viene mai presa in automatico.

Scopre la radice dei dati in questo ordine: `AGENT_VAULT_DATA`, `KNOWLEDGE_VAULT_PATH`, poi `~/KnowledgeVault` quando
quel valore predefinito è un checkout Git. Se non ne esiste nessuna, tiene il checkout del motore come radice dei dati.
Usa un fast-forward per un motore consumer separato. Nel clone unico predefinito permette un normale commit di merge,
così i commit dei dati privati restano sul ramo agganciato. Quando un clone dati separato ha già
`99-INDEX/ENGINE-PIN.txt`, il comando committa solo quel pin meccanico tramite `nexgen vault push` (nome storico
`vault-push`) prima del provisioning. Poi cerca ed esegue il launcher `agent-sync` (`agent-sync apply`, a cui risponde
anche il nome storico `nexgen sync`), confronta il doctor prima e dopo, e non fa mai stash, reset o rollback del lavoro
tuo da solo.

In un clone dati separato porta prima il Vault, in fast-forward, a ciò che gli altri computer hanno pubblicato. Un Vault
che non raggiunge il suo remoto, o che ha commit propri mentre il remoto ne ha altri, ferma l'aggiornamento prima di
installare qualsiasi cosa e dice cosa lanciare. Un pin che il remoto rifiuta viene riportato col motivo di git e
ritirato, commit e file.

Prima di fare il merge verifica la firma del tag di release contro i firmatari bloccati nella copia che hai già
installata (vedi [SECURITY.it.md](../../SECURITY.it.md)). Una firma sbagliata, o di una chiave che quella copia non blocca,
ferma l'aggiornamento in ogni modalità con uscita `70`. Una release che non riesce a verificare affatto, perché non c'è
firma o non c'è lo strumento di verifica sulla macchina, si installa comunque con una riga semplice che lo dice, in ogni
modalità compresa `--unattended`: una macchina che non può controllare ha comunque bisogno dei suoi aggiornamenti, e una
domanda che l'installer non sa valutare insegnerebbe solo a confermare alla cieca. `nexgen doctor` dice quando manca `gpg` e come installarlo. Il merge aspetta che un sync in corso
finisca, invece di fondere sotto di esso.

Se l'aggiornamento fallisce dopo che il motore si è mosso, torna alla versione che funzionava e ripristina il pin del
motore, in ogni modalità. Quello che hai salvato o scritto durante l'aggiornamento viene con lui: le note salvate tornano
sopra la versione di prima, e `refs/nexgen/before-rollback` conserva la storia lasciata. `--unattended` in più ricorda la release come rifiutata così il
battito successivo non la ritenta ogni ora, e lancia un allarme. Esegui `nexgen update --target <version>` tu stesso per
riprovare quella release. Codici di uscita: `70` rifiutata per la firma, `71` fallita e disfatta, `72` fallita e non
disfacibile: la ripara `nexgen update --yes`.

### L'ambiente Python del motore

`mcp` è una dipendenza fondamentale: i server MCP girano su di essa, e il `python3` di sistema di solito non ce l'ha. Per un checkout la guardia
prepara quindi un ambiente proprio, `~/.local/share/nexgen-engine/runtime`, fuori da ogni albero git così non rende mai
sporco il checkout, dall'elenco delle dipendenze in `pyproject.toml`. I launcher lo usano appena è stato preparato e
verificato, e fino ad allora ripiegano su un Python adatto qualsiasi, così la guardia e il doctor continuano a non aver
bisogno di altro che PyYAML. `nexgen runtime check` dice se l'interprete che stai eseguendo riesce a importare tutto,
`nexgen runtime ensure` crea o ripara l'ambiente a mano, e `nexgen doctor` segnala una libreria mancante come guasto,
con quel comando. Un'installazione da pacchetto è già un ambiente proprio e viene solo verificata. Quando `uv` è nel
`PATH` quell'ambiente lo costruisce lui, con `uv venv` e `uv pip install`; altrimenti il motore lo crea con
`python -m venv` e lo riempie con pip, e le due strade finiscono sullo stesso timbro e sullo stesso controllo degli
import.

Un aggiornamento che aggiunge una dipendenza non ti chiede niente. Il primo comando del nuovo albero che gira in
quell'ambiente e trova mancante una libreria dichiarata installa l'elenco delle dipendenze e si rilancia, così
l'aggiornamento che porta la 3.0 (filelock, psutil e tomlkit sono nuove) le installa strada facendo, e un'installazione
da zero crea l'ambiente quando manca una qualsiasi libreria dichiarata, non solo PyYAML. Il salto a una nuova versione
maggiore non avviene mai da solo: lancia `nexgen update` una volta da un terminale, dove vedi il piano e rispondi alla
conferma.

La sequenza manuale qui sotto resta la strada di recupero per le installazioni MINIMAL e per l'unico aggiornamento di
bootstrap da una versione precedente al comando.

1. Leggi `CHANGELOG.md` per le versioni tra il tuo `VERSION` attuale e quella verso cui ti muovi. Guarda le sezioni
   `### Changed` e `### Removed`; `### Added` è sempre sicura.
2. Assicurati che l'albero di lavoro sia pulito (`git status`). Il tuo contenuto del Vault, come `01-NOTES/`,
   `02-PROJECTS/`, `99-INDEX/USER-PROFILE.md` e `03-INFRA/agent-universal-layer/skills/skills.manifest.yaml`, vive come
   normali commit in questo stesso clone, quindi committa o metti da parte ciò che è in corso prima di spostare il ref.
3. Scarica e porta dentro il tag di destinazione:
   ```bash
   git fetch --tags origin
   git merge vX.Y.Z
   ```
   Preferisci `merge` a `git checkout vX.Y.Z`: un checkout nudo stacca `HEAD` e lascia i tuoi commit locali su `main`,
   le tue note e il tuo profilo, fuori dal ramo. Un merge li tiene su `main` e ti chiede di risolvere un conflitto solo
   se la nuova versione del motore e una tua modifica hanno toccato lo stesso file, cosa che non dovrebbe accadere se
   tieni le personalizzazioni nei tuoi dati (note, manifest, `USER-PROFILE.md`) invece di modificare a mano gli script
   del motore.
4. Esegui un passaggio di provisioning e controlla il risultato.
   - Profilo MULTI:
     ```bash
     nexgen sync
     nexgen doctor --strict --summary
     ```
     (Nomi storici, ancora funzionanti: `agent-sync apply`, `agent-doctor --strict --summary`.)
     `nexgen sync` dimostra prima che il ramo dei dati è fresco rispetto al remoto autorevole dichiarato in
     `03-INFRA/agent-universal-layer/sync/remotes.yaml`. Poi valida il contratto di configurazione prima di scrivere un
     file generato per le CLI. Stati Git non sicuri e configurazione non valida fermano il sync. Vedi
     [sync-contract.md](sync-contract.md).
   - Profilo MINIMAL: non c'è nessun `nexgen sync` o `nexgen doctor` da eseguire, perché MINIMAL non li installa mai.
     La diagnostica è visiva: apri la CLI che hai configurato e conferma che carichi ancora `AGENTS.md`, che monti
     ancora i server MCP che ti aspetti e che veda ancora le tue skill.
5. Se `nexgen doctor` riporta nuovi `FAIL` che prima dell'aggiornamento non c'erano (MULTI), o la tua CLI smette di
   comportarsi come prima (MINIMAL), qualcosa nella nuova versione non si adatta al tuo setup. Torna al commit su cui
   era il motore prima dell'aggiornamento: `nexgen update --json` lo riporta come `previous_commit` (`rollback_command` è sempre vuoto:
   nessun comando da solo torna indietro senza perdere quello che hai salvato dopo). A mano è
   `git -C <cartella del motore> reset --keep <commit prima dell'aggiornamento>`, che lascia stare il lavoro non salvato. Non usare un tag di
   release: il tag non contiene i commit che hai fatto tu e il reset li perderebbe. Il reset toglie anche i commit fatti dopo
   l'aggiornamento, quindi metti da parte quello che hai scritto da allora. Poi lancia `nexgen sync`: il reset rimette a posto i
   file, e solo il sync rimette a posto la macchina (collegamenti delle skill, file degli assistenti). Poi segnala cosa si è rotto.

   **Tornare indietro dopo il salto dalla 3.4.0 alla 4.0.** Quel salto lo esegue l'aggiornatore della 3.4.0, che non stampa
   nessun comando di ritorno: il commit va cercato a mano.
   ```bash
   git -C <cartella del motore> reflog -20
   ```
   Prendi il commit della riga subito sotto `merge v4.0.0`, poi:
   ```bash
   git -C <cartella del motore> reset --keep <quel commit>
   nexgen sync
   nexgen doctor --summary
   ```

## Se usi un'installazione Cloud-Server, il server segue il motore da solo

Tutto quanto sopra aggiorna la macchina su cui l'hai digitato. I container sotto `03-INFRA/deploy/` (la porta di
scrittura `vault-mcp` con cui parla `vault-library`, n8n) girano sul server, e continuavano a eseguire il
codice con cui erano stati costruiti mentre il motore andava avanti. Tre cose ora tengono insieme le due metà.

**L'immagine dice da cosa è stata costruita.** `nexgen deploy vault-mcp` costruisce il container con dentro il commit del
motore, e il servizio pubblica quel commit breve sulla sua rotta di salute non autenticata. Nient'altro viene pubblicato lì.

**`nexgen doctor` misura la distanza.** Su ogni macchina che dichiara il ruolo server o un'installazione Cloud-Server
stampa una riga `deploy.alignment` che confronta tre commit: quello di questo motore, quello registrato in
`99-INDEX/ENGINE-PIN.txt` per la flotta, e quello che il `vault-mcp` distribuito dichiara. Se coincidono la riga è verde.
Un server costruito da un altro commit è un guasto che nomina entrambi e l'unico comando che lo chiude:

```bash
# sul server
nexgen deploy vault-mcp
```

**Un aggiornamento sul server ridistribuisce lo stack che ha spostato.** Dopo un `nexgen update` riuscito su una macchina
con il ruolo server, se la release ha cambiato `03-INFRA/deploy/vault-mcp` il comando ricostruisce quel solo servizio e lo
sonda, anche negli aggiornamenti non presidiati, perché su una VPS senza sessione è il timer la via che aggiorna il
motore. Un aggiornamento che non ha toccato lo stack non riavvia niente. La ricostruzione avviene *prima* del controllo
finale del doctor, quindi un server non resta mai a metà: una ricostruzione che fallisce rimette il proprio container
sull'immagine che funzionava, e l'aggiornamento viene disfatto per intero.

Il deploy è lo stesso comando a mano, ed è scritto per non essere sorvegliato. Mette da parte il sorgente attuale, tiene
l'immagine in esecuzione con il tag `<immagine>-pre-deploy`, ricostruisce **solo** il servizio `vault-mcp`, e poi chiede
al server ricostruito le due chiamate MCP che fa un client (l'handshake e la lista dei tool). Se quella sonda fallisce
rimette l'immagine precedente, ripristina il sorgente salvato ed esce con un codice diverso da zero dicendolo. Una
ricostruzione è un riavvio della porta di scrittura: le note sono committate a ogni scrittura, quindi niente di ciò che è
in corso va perso, ma una chiamata a un tool in corso fallisce. Fai il deploy quando non sei a metà sessione.

Una cosa resta manuale, e il doctor lo dice invece di far finta del contrario. n8n non ha una sonda che
dichiari il suo commit, quindi una release che lo tocca è ancora segnalata da `CHANGELOG.md` e distribuita rieseguendo
`bootstrap-vps.sh`; e un server il cui container è stato costruito da una copia del sorgente fuori dal checkout nomina
quella cartella una volta con `NEXGEN_VAULT_MCP_SRC`, che il deploy riaggiorna dall'albero del motore a ogni esecuzione.
Quella copia (data anche con `--source <cartella>`) tiene il suo file compose: il sorgente va nel contesto di build che
il file dichiara, si usa il `.env` accanto al file quando c'è, e il deploy fallisce se poi il server dichiara un commit
diverso da quello appena costruito, o nessuno. Un file compose tuo deve quindi passare l'argomento di build
`NEXGEN_ENGINE_COMMIT`.

Un'installazione Local-Only non ha niente di tutto questo: nessuna VPS, nessun `deploy/`, niente da aggiornare due
volte.

## Se usi Local-Full, anche il tuo stack Docker è una seconda installazione

Lo stesso rischio di deriva vale una macchina più vicino. In modalità Local-Full gli stessi connettori sotto
`03-INFRA/deploy/` girano sul Docker di questa macchina invece che su una VPS, avviati con `nexgen stack up`. Un
`nexgen sync` o `nexgen update` qui aggiorna il codice del motore e la configurazione delle CLI, ma non riavvia né
ridistribuisce i container in esecuzione, e `nexgen doctor` non ne parla: `nexgen deploy` è il comando del server, e una
postazione di lavoro riavvia il proprio stack con `nexgen stack up`, che riapplica le definizioni compose attuali. Tieni
d'occhio `CHANGELOG.md` per qualsiasi cosa nomini `deploy/`, poi rieseguilo. `nexgen stack status` mostra cosa sta davvero
girando.

## Campi del manifest e del manifest delle skill

Il manifest MCP e quello delle skill vengono letti con tolleranza: un aggiornamento del motore che aggiunge un campo
facoltativo a uno dei due schemi non richiede niente da parte tua, perché un lettore più vecchio, da entrambe le parti,
ignora una chiave che non riconosce invece di rifiutare il documento (vedi [sync-contract.md](sync-contract.md),
"Configuration gate"). Oggi non esiste altro meccanismo automatico di migrazione dei dati oltre a questa tolleranza. Se
una release dovesse mai richiedere un rimodellamento vero di un campo esistente, `CHANGELOG.md` lo dirà esplicitamente e
darà i passi manuali.

## Quando un modulo va in pensione

Un modulo può uscire dal catalogo in una release. È successo a Firecrawl: il connettore ora è l'API cloud del fornitore,
con la tua chiave, quindi non resta niente da collocare. La derivazione ignora una voce di `modules.state.yaml` il cui
modulo non è più nel catalogo, e `nexgen doctor` la segnala una volta, come avviso, con il nome del modulo. Togli quella
riga da `03-INFRA/agent-universal-layer/modules.state.yaml` quando la vedi; nient'altro dipende da lei. Il server di un
connettore ritirato sparisce anche dalle configurazioni generate al sync successivo, e la sua chiave semplicemente non
serve più.

## Cosa non succede mai da solo

- Il tuo `VERSION` non si muove da solo.
- `nexgen sync`, `nexgen guard` e `nexgen doctor` non fanno mai `git pull` o `git checkout` sul tuo clone.
- Il tuo clone non pubblica mai codice del motore a monte. I controlli del repository GitHub e la CI valgono per i
  maintainer che pubblicano cambiamenti, non per il normale uso privato del Vault.

## Pin dei pacchetti MCP

Il motore esegue i pacchetti MCP locali con versioni `npx` esatte. I pin stanno in
`03-INFRA/agent-universal-layer/mcp/manifest.yaml`, con il bridge HTTP di Antigravity bloccato in
`nexgen_core/renderer.py`.

Non sostituire un pin con `latest`. Prova un aggiornamento di pacchetto in un setup usa e getta, esegui i controlli del
motore, poi pubblica il cambiamento del motore. Se il nuovo pacchetto causa una regressione, riporta il clone al tag
precedente come descritto sopra.

## Skill e server fatti da altri

`nexgen skills update [nome...]` e `nexgen mcp update [nome...]` controllano subito cosa c'è a monte, applicano ogni
aggiornamento che il guardiano ha autorizzato e stampano cosa è successo: cosa si è mosso (da, a), cosa aspetta una
persona con il comando esatto che lo muove, cosa ha ritirato chi pubblica, cosa è stato rimesso com'era e perché, e se
le altre macchine hanno ricevuto il cambio. Non fanno mai domande, quindi un bot in chat può lanciarli. `--json` stampa
lo stesso riepilogo in JSON, `--check` guarda soltanto e non scrive niente, `--show <nome>` stampa cosa cambierebbe per
una voce (versioni, file, righe e testo della modifica), `--approve <nome>` applica anche una voce ferma dopo il sì di
una persona (e registra chi, quando e da quale versione a quale), `--undo <nome>` riporta una voce alla versione prima
dell'ultimo aggiornamento. `bump` funziona ancora, nascosto, come lo stesso comando.

Un'approvazione toglie un blocco che chiede di leggere: uno script toccato, una modifica più grande, una minor o una
major. Non toglie mai ciò che indica una manomissione: un commit non raggiungibile, una storia riscritta, un link o un
file eseguibile dentro la skill, uno script o un collegamento automatico nuovo. Resta un rifiuto, con il motivo, e se lo
vuoi lo stesso lo modifichi a mano.

Il controllo orario fa lo stesso per ciò che il guardiano ha autorizzato (`auto` e `batch`) e scrive lo stesso riepilogo
in `third-party-last-update.json`, accanto agli altri file di stato; `nexgen info --json` e il doctor lo leggono. Una
sola impostazione, `NEXGEN_THIRDPARTY_AUTO`, sceglie cosa si muove da solo: `all` (predefinito), `auto` (solo le
modifiche a byte identici) oppure `off`. Non manda notifiche: chi lo chiede legge il riepilogo. Dopo un aggiornamento i
due manifest vengono pubblicati con la stessa via di `nexgen vault push`, così le altre macchine ricevono il pin;
`NEXGEN_THIRDPARTY_PUBLISH=0` lo spegne. Se la pubblicazione fallisce l'aggiornamento resta e il riepilogo dice
`published: false` e come finire.

Prima e dopo aver mosso i pin si fotografano i controlli del doctor su skill e MCP: se uno peggiora, ogni pin torna
indietro e la voce risulta rimessa com'era, senza ritentare finché una persona non la approva.

Per i server MCP fa una cosa in più prima di tenere il cambio: avvia ogni server il cui pin si è mosso, esattamente
come farebbero le CLI, e controlla che elenchi i suoi tool. Se uno non funziona, ogni pin torna dov'era e le
configurazioni delle CLI vengono rigenerate da quelle vecchie; non si committa niente. Dietro il gateway, un server a
cui in questa sessione manca solo una credenziale non conta contro l'aggiornamento.
### Cosa si aggiorna da solo e cosa aspetta te

Ogni voce di terzi segue una di cinque strade, e `nexgen thirdparty status` stampa, una riga per voce, quale vale per
quella voce, a che versione è ferma, quale è la più recente a monte, quando è stata controllata l'ultima volta e il
comando esatto che la muove. Chiedi prima quel comando.

| Politica stampata | Cosa significa | Come si muove |
| --- | --- | --- |
| `si alza da sola` | I byte sono identici fra la versione vecchia e la nuova, quindi niente può cambiare. | La alza il controllo orario e committa. Non devi fare niente. |
| `aspetta il tuo sì` | Solo prosa, un commit discendente, o una patch npm: forma sicura e piccola. | `nexgen skills update` / `nexgen mcp update`; lo applica anche il controllo orario, salvo `NEXGEN_THIRDPARTY_AUTO`. |
| `da guardare prima` | Uno script nuovo, un hook toccato, una minor o una major, una storia riscritta, o una versione ritirata da chi pubblica. | Leggila con `update --show <nome>`, poi `update --approve <nome>`. Un segno di manomissione resta rifiutato: modifica il pin nel file che la riga nomina. |
| `a mano, dove gira` | Un componente dentro un modulo: l'immagine n8n. | Si sostituisce dove gira, dopo averlo provato. Il motore non li riscrive mai. |
| `fluttuante, senza pin` | Un server `npx` senza `package@versione`, o un endpoint servito da altri (`mcp.vercel.com`). | Già adesso cambia senza che qui nessuno decida. Lo aggiorna chi lo serve, oppure fissi una versione per riprenderti la scelta. |

Tre cose che sorprendono:

- **Con `nexgen sync` non si aggiorna niente.** Il sync materializza il pin scritto nel manifest. Una skill o un
  server bloccato a una versione sono identici prima e dopo il sync, qualunque cosa abbia pubblicato chi sta a monte.
- **Una versione più nuova non è un aggiornamento approvato.** Il controllo delle dipendenze dice solo che qualcosa si
  è mosso; il guardiano decide se il movimento è banale. `nexgen info` conta quello che si è mosso, quindi il suo
  numero può essere più grande di quante cose aspettano te.
- **`nexgen skills update` che non fa niente è una risposta, non un guasto.** Elenca cosa resta fermo e il comando per
  ciascuna, e `nexgen thirdparty status` dice cosa serve a ogni voce.

`nexgen doctor` porta una riga per tutto questo: quante cose sono già approvate e aspettano un sì (con il comando che
le applica), oppure quante vanno guardate prima. Non diventa rosso per un aggiornamento in attesa, e `doctor -v` la
stampa.

### Da dove vengono queste meccaniche

Il motore decide cosa governa una voce e tiene il manifest; la meccanica di una certa sorgente è sempre più spesso di
qualcun altro, ed è voluto: un progetto mantenuto che si occupa di installare una cosa sola se ne accorge prima di
questo motore.

- **Una skill da github** la scarica la [CLI `skills`](https://github.com/vercel-labs/skills) (MIT, fissata a
  npm `skills@1.8.1`) quando Node è installato: risolve il commit scritto nel manifest e scarica quella sola cartella
  invece di tutto il repository, e la cartella che lascia è quella che il motore copia in libreria. Il controllo di
  integrità è il suo `skills-lock.json`, che deve nominare il commit fissato e un hash del contenuto, altrimenti i byte
  vengono rifiutati. Una macchina senza Node clona il repository al pin, esattamente come prima; una CLI assente, che
  fallisce o che risponde con un altro commit non costa niente, perché il clone segue. Il suo `update` non viene usato:
  muove le proprie installazioni e le proprie cartelle delle CLI, quindi sarebbe un secondo scrittore degli stessi byte.
  A muovere resta `nexgen skills update`.
- **Un plugin** appartiene alla CLI che lo ha installato, e il motore lo riporta invece di copiarne l'aggiornamento:
  `nexgen thirdparty status` finisce con i plugin che Claude Code, Codex e Antigravity elencano con il proprio
  `plugin list --json`, ognuno con il comando che lo muove (`claude plugin update <plugin>`,
  `codex plugin marketplace upgrade`, `agy plugin install <plugin>`). Niente di tutto questo viene eseguito dal motore.
- **La versione di un server MCP** si legge da npm e da nessun'altra parte. Il registry ufficiale MCP è stato misurato
  contro npm ed è stato rifiutato: è indietro (il server di un publisher era quattordici release dietro), e due dei
  server fissati su questa macchina non sono elencati sotto il nome del loro pacchetto, quindi leggerlo avrebbe nascosto
  proprio le release che il controllo esiste per riportare.

## Pacchetti di rilascio

Cosa pubblica una release taggata e firmata, cosa parte da solo e cosa richiede una decisione del maintainer. Ogni
affermazione qui sotto è imposta da un passo del workflow oppure è dichiarata come lacuna.

### Pubblicato a ogni release (nessun segreto richiesto)

Ogni tag produce tre asset:

- `nexgen_engine-X.Y.Z.tar.gz`, l'sdist che installano pipx e uv
- `nexgen_engine-X.Y.Z-py3-none-any.whl`, la wheel
- `SHA256SUMS`, lo sha256 di ogni asset, così qualsiasi installer può verificare

Sono l'unica fonte di byte per i canali a valle: la formula Homebrew punta all'asset sdist e ne porta lo sha256, e
PyPI riceve gli stessi file. Un artefatto, un hash, verificato ovunque.

### Tap Homebrew (automatico, richiede una configurazione iniziale)

Il passo "Update the Homebrew tap" gira a ogni release e spinge una `Formula/nexgen.rb` generata verso
`matteopasseri407/homebrew-nexgen`. È vincolato al segreto `HOMEBREW_TAP_TOKEN`: finché quel segreto non esiste, il
passo appare come skip visibile e non fa fallire la release.

Configurazione, una volta sola:

1. Crea il repository pubblico `homebrew-nexgen` (anche vuoto va bene; contiene solo formule generate).
2. Crea un token fine-grained limitato a quel repository con il solo permesso `contents: read/write` e registralo come
   segreto `HOMEBREW_TAP_TOKEN` su NeXgen-Engine.
3. La release firmata successiva genera la formula e la spinge. Il generatore è
   `03-INFRA/scripts/release_packages.py`, che fissa come risorsa Homebrew ogni dipendenza dichiarata dal pacchetto
   (quelle a runtime e il build backend), al digest che PyPI dichiara al momento della build.
4. Lacuna nota: la formula porta le dipendenze dichiarate, non la loro chiusura transitiva, che Homebrew di solito
   risolve con `brew update-python-resources`. Nessuno ha mai installato dal tap, perché il passo del workflow è uno
   skip finché il token non esiste.

Poi: `brew install matteopasseri407/nexgen/nexgen`.

### PyPI (automatico, richiede una configurazione iniziale)

Registra un token API di PyPI come segreto `PYPI_API_TOKEN` e il passo "Publish to PyPI" carica gli stessi sdist e
wheel a ogni release. Fino a quel momento `uv tool install nexgen-engine` non risolve niente, ed è per questo che il
README installa dall'URL git.

### Macchine da maintainer

Alcuni comandi pubblicano il motore invece di usarlo: `nexgen release ...`, la scansione delle fughe del repo del
motore, gli hook di disciplina di quel repo e ogni strumento privato che il motore lancia. Girano solo su una macchina
registrata come maintainer, e una registrazione sono due fatti, nessuno dei due in questo repository:

- `maintainer: true` nella configurazione privata dell'installazione, `sync/remotes.yaml` nel Vault, il file che il
  cancello dei canali di update legge già.
- una chiave di firma git che questa macchina userebbe (`git config user.signingkey`, oppure la chiave con cui firma il
  suo portachiavi), elencata in `03-INFRA/agent-universal-layer/trust/release-signers.txt`.

`nexgen maintainer status` dice quale metà manca; `nexgen maintainer register` scrive il flag in quella configurazione
privata e la lascia non committata, quindi pubblicarla è un `nexgen vault push` a parte. Il flag da solo non autorizza
niente: senza una chiave elencata l'installazione non è un maintainer, e ogni comando protetto lo dice in una riga.
Tutto quello che serve a una persona resta fuori da questo cancello, la disciplina nei suoi progetti compresa.

**Non è un confine di sicurezza.** Quello che ferma un estraneo sono i permessi di GitHub: `main` è protetto e
richiede i controlli verdi, i tag di release devono essere firmati, e il proprietario è l'unico collaboratore. La
registrazione tiene gli strumenti di chi pubblica fuori dai piedi di un'installazione che non se ne fa niente; una
macchina che mettesse il flag senza una chiave elencata non avrebbe comunque niente con cui fare push, tag o release.

### Windows: cosa esiste, cosa è una decisione

- `install.ps1 -Check` nella radice del repo è la strada Windows di oggi, versionata insieme al repo.
- La firma Authenticode è una lacuna nota: richiede un certificato di code signing (uno OV costa circa 100-400 €
  all'anno, uno EV di più) e una decisione personale su quale identità firma. Finché non succede, nel repo niente
  finge di essere firmato.
- I manifest `winget` e `scoop` richiedono un artefatto di installazione vero (un exe portabile o un MSI), non un
  sdist Python. È una decisione di packaging, PyInstaller in file singolo oppure MSI, deliberatamente non presa qui.
