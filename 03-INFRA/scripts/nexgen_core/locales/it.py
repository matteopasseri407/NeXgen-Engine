"""Italiano.

Chi installa questo motore non è chi lo scrive. Il codice resta in inglese —
lo leggono chi lo mantiene e gli assistenti che ci lavorano — e questo file è
il posto in cui quel codice impara a rivolgersi a una persona che l'inglese
non lo legge.

Regole per chi traduce:

- La chiave è la frase inglese esatta. Se cambia in inglese, il messaggio
  ripiega sull'inglese finché qualcuno non aggiorna la riga qui. È voluto:
  meglio una frase inglese giusta che una frase italiana vecchia.
- I campi fra graffe si possono spostare, ma non se ne possono inventare di
  nuovi: un test lo verifica, perché una graffa che non esiste nella sorgente
  fa ripiegare il messaggio sull'inglese per sempre e in silenzio.
- Si dice COSA non va, non quale funzione ha fallito. Una sola azione, pronta
  da incollare. Il dettaglio tecnico resta in inglese: lo legge chi sta
  cercando il guasto, non chi lo subisce.
- Dare del tu. Questo motore parla a una persona, non a un ufficio.
"""
from __future__ import annotations

MESSAGES: dict[str, str] = {
    # --- Quello che i ganci dicono (nexgen_core/save_reminders.py) -----------
    # Una frase sola, al massimo 140 caratteri: una persona può leggerla in chat.
    "NeXgen: if the task touches the user's world, first do one targeted Vault read (rule 'Probe first').":
        "NeXgen: se il compito riguarda il mondo dell'utente, prima una lettura mirata nel Vault (regola «Probe first»).",
    "NeXgen: context just summarized: save to the Vault any lasting fact still unsaved (skill vault-save), then carry on.":
        "NeXgen: contesto appena riassunto: salva nel Vault ciò che vale nel tempo (skill vault-save), poi prosegui.",
    "NeXgen: in the summary, list the lasting facts not yet saved to the Vault, to be saved at the next turn.":
        "NeXgen: nel riassunto elenca i fatti durevoli non ancora salvati nel Vault, da salvare al turno successivo.",
    "NeXgen: the context is being summarized; if nothing then reaches the Vault, a reminder follows.":
        "NeXgen: il contesto viene riassunto; se poi non si salva nulla nel Vault, arriva un promemoria.",
    "NeXgen: nothing saved to the Vault since the summary: save what lasts (skill vault-save), or say there is nothing.":
        "NeXgen: dal riassunto il Vault è fermo: salva ciò che vale nel tempo (skill vault-save), o dì che non c'è nulla.",
    "NeXgen: before closing, save to the Vault what will still matter (skill vault-save); if nothing, say so and go on.":
        "NeXgen: prima di chiudere salva nel Vault ciò che vale nel tempo (skill vault-save); se non c'è nulla, dillo e prosegui.",
    "{name} is still running with no use on record: `nexgen local stop` frees the card":
        "{name} è ancora acceso e non risulta nessun uso: `nexgen local stop` libera la scheda",
    "{name} is still running, its use ended {minutes} min ago: `nexgen local stop` frees the card":
        "{name} è ancora acceso, il suo uso è finito da {minutes} min: `nexgen local stop` libera la scheda",
    "Show the engine version and exit": "Mostra la versione del motore ed esce",
    # --- Il referto ---------------------------------------------------------
    "Problems detected that need your attention:": "Cose che richiedono la tua attenzione:",
    "Checks that could not be verified right now:": "Cose che non è stato possibile verificare adesso:",
    "Checks passed ({count}):": "Controlli superati ({count}):",
    "Suggested action:": "Cosa fare:",
    "({count} checks passed)": "({count} controlli superati)",

    # --- Gli avvisi che arrivano a una persona ------------------------------
    # Il testo sorgente di ogni avviso sta in nexgen_core/alerts.py: qui c'è solo
    # come si legge. Titolo corto, una frase, e in fondo la sola cosa da fare.
    "Action required:": "Cosa fare:",
    "NeXgen: the alignment stopped": "NeXgen: l'allineamento si è fermato",
    "{hours} hours without a check, so your notes may be out of date.":
        "{hours} ore senza un controllo: le tue note potrebbero non essere aggiornate.",
    "NeXgen: the engine cannot check itself": "NeXgen: il motore non riesce a controllarsi",
    "Its own record of the last check is unreadable, so nothing is being watched.":
        "Il suo appunto dell'ultimo controllo non si legge, quindi non sta controllando niente.",
    "NeXgen: the update was blocked": "NeXgen: l'aggiornamento è stato bloccato",
    "The new version is not signed by a key this computer trusts, so nothing was installed.":
        "La nuova versione non è firmata da una chiave di cui questo computer si fida, "
        "quindi non è stato installato niente.",
    "NeXgen: the update was undone": "NeXgen: l'aggiornamento è stato annullato",
    "The version that worked is back. This release will not be installed on its own.":
        "È tornata la versione che funzionava. Questa versione non verrà installata da sola.",
    "NeXgen: the update stopped halfway": "NeXgen: l'aggiornamento si è fermato a metà",
    "The engine may be only partly updated. Read the report before you try again.":
        "Il motore potrebbe essere aggiornato solo a metà. Leggi il referto prima di riprovare.",
    "NeXgen: the recurring check did not start": "NeXgen: il controllo periodico non è partito",
    "Until it runs, this computer stops keeping itself up to date.":
        "Finché non parte, questo computer smette di aggiornarsi da solo.",
    "NeXgen: the notification works": "NeXgen: la notifica funziona",
    "This is how an alert from the engine looks on this screen.":
        "Ecco come appare un avviso del motore su questo schermo.",

    # --- Quello che la 4.0 ha ritirato e un aggiornamento toglie o nomina --
    'OpenClaw: removed the hourly job {name}, which ran a command the engine no longer has':
        'OpenClaw: tolto il job orario {name}, che lanciava un comando che il motore non ha più',
    "OpenClaw: removed the engine's old plugin from {path}; restart the OpenClaw gateway if it is running":
        'OpenClaw: tolto il vecchio plugin del motore da {path}; se il gateway di OpenClaw è acceso, riavvialo',
    "OpenClaw: removed the engine's old plugin folder {path}":
        'OpenClaw: tolta la vecchia cartella del plugin del motore {path}',
    'Could not remove what an older version left for {name} ({error})':
        'Non sono riuscito a togliere quello che una versione vecchia ha lasciato per {name} ({error})',
    "{path} does not say it is the engine's plugin, so it was left in place":
        "{path} non risulta essere il plugin del motore, quindi è rimasto dov'è",
    "If you did not put it there, delete {path} and its 'nexgen' lines under plugins in {config}.":
        "Se non l'hai messo tu, cancella {path} e le sue righe 'nexgen' sotto plugins in {config}.",
    '{path} could not be read, so the old plugin was not removed':
        '{path} non si legge, quindi il vecchio plugin non è stato tolto',
    "Remove 'nexgen' from plugins.allow and plugins.entries in {config}, then run 'nexgen sync'.":
        "Togli 'nexgen' da plugins.allow e plugins.entries in {config}, poi lancia 'nexgen sync'.",
    'the old NeXgen plugin is still installed':
        'il vecchio plugin di NeXgen è ancora installato',
    "Run 'nexgen sync', then restart the OpenClaw gateway.":
        "Lancia 'nexgen sync', poi riavvia il gateway di OpenClaw.",
    'the hourly job {name} could not be removed ({reason})':
        'il job orario {name} non è stato tolto ({reason})',
    "Run 'openclaw cron list --all', then 'openclaw cron rm <id>' for the job {name}.":
        "Lancia 'openclaw cron list --all', poi 'openclaw cron rm <id>' per il job {name}.",
    'OpenClaw still carries pieces of an older NeXgen: {items}.':
        'OpenClaw ha ancora pezzi di un NeXgen vecchio: {items}.',
    'OpenClaw carries nothing from an older NeXgen':
        'OpenClaw non ha niente di un NeXgen vecchio',
    'Alerts have a webhook to go to':
        'Gli avvisi hanno un webhook a cui andare',
    'Set {name} to your webhook address as an environment variable of this user (Linux: a line in ~/.config/environment.d/nexgen.conf; Windows: setx), then sign in again.':
        "Metti in {name} l'indirizzo del tuo webhook, come variabile d'ambiente di questo utente (Linux: una riga in ~/.config/environment.d/nexgen.conf; Windows: setx), poi rientra nella sessione.",
    '{names} still set, but the engine no longer sends to Telegram and there is no webhook.':
        "{names} ancora impostate, ma il motore non manda più a Telegram e non c'è un webhook.",
    'Alerts from this machine reach nobody: it has no webhook and no desktop.':
        'Gli avvisi di questa macchina non arrivano a nessuno: non ha né webhook né desktop.',
    'Alerts show on this desktop':
        'Gli avvisi compaiono su questo desktop',
    'An older NeXgen server install left a sudo grant in {path}: some docker, apt, systemctl and journalctl commands still run as root without a password.':
        'Una vecchia installazione server di NeXgen ha lasciato un permesso sudo in {path}: alcuni comandi docker, apt, systemctl e journalctl girano ancora come root senza password.',
    'Remove it yourself: sudo rm {path}':
        'Toglilo tu: sudo rm {path}',
    'Claude Code: removed the old NeXgen plugin, which registered the guard, servers and skills twice':
        'Claude Code: tolto il vecchio plugin di NeXgen, che registrava due volte guardia, server e skill',
    'Claude Code may still load the old NeXgen plugin, so the guard, servers and skills run twice.':
        'Claude Code potrebbe ancora caricare il vecchio plugin di NeXgen: guardia, server e skill girano due volte.',
    "Run 'nexgen sync'. If this line stays, run: {commands}; then delete {path}.":
        "Lancia 'nexgen sync'. Se la riga resta, lancia: {commands}; poi cancella {path}.",
    "The 'usage' verb was removed in NeXgen Engine 4.0: Orca shows plan usage and spend.":
        "Il comando 'usage' è stato tolto in NeXgen Engine 4.0: consumo e spesa dei piani li mostra Orca.",
    "The 'bootstrap-alerts' verb was removed in NeXgen Engine 4.0, and nothing replaces it: nothing called it.":
        "Il comando 'bootstrap-alerts' è stato tolto in NeXgen Engine 4.0 e niente lo sostituisce: non lo chiamava nessuno.",
    "The 'tool quota' verb was removed in NeXgen Engine 4.0: Orca shows the provider quotas.":
        "Il comando 'tool quota' è stato tolto in NeXgen Engine 4.0: le quote dei provider le mostra Orca.",
    "The 'tool usage' verb was removed in NeXgen Engine 4.0: Orca shows plan usage and spend.":
        "Il comando 'tool usage' è stato tolto in NeXgen Engine 4.0: consumo e spesa dei piani li mostra Orca.",
    "The 'mcp bridge' verb was removed in NeXgen Engine 4.0, and nothing replaces it: each CLI starts its own MCP servers.":
        "Il comando 'mcp bridge' è stato tolto in NeXgen Engine 4.0 e niente lo sostituisce: ogni CLI avvia i suoi server MCP.",
    "The 'local sup' verb was removed in NeXgen Engine 4.0: use Orca to supervise workers.":
        "Il comando 'local sup' è stato tolto in NeXgen Engine 4.0: per sorvegliare i worker usa Orca.",
    'Removed the old update notice from {path} (a copy of the file is beside it)':
        "Tolto il vecchio avviso di aggiornamento da {path} (accanto c'è una copia del file)",
    'Every new shell still starts the engine for the retired update notice: {paths}.':
        "Ogni nuova shell avvia ancora il motore per l'avviso di aggiornamento ritirato: {paths}.",
    "Delete the lines that run 'nexgen tool update-notifier' from those files.":
        "Cancella da quei file le righe che lanciano 'nexgen tool update-notifier'.",
    'Removed state files of retired features: {names}':
        'Tolti i file di stato di funzioni ritirate: {names}',
    "Recorded this machine's role as workstation: '{role}' no longer exists":
        "Il ruolo di questa macchina ora è workstation: '{role}' non esiste più",
    'The MCP server {names} still starts {wrapper}, which no longer exists.':
        'Il server MCP {names} avvia ancora {wrapper}, che non esiste più.',
    "In {path}, replace its command and args with: {command} (see docs/browser.md), then run 'nexgen sync'.":
        "In {path} sostituisci il suo command e i suoi args con: {command} (vedi docs/it/browser.md), poi lancia 'nexgen sync'.",
    'Removed {path}: it pointed at a script that no longer exists':
        'Tolto {path}: puntava a uno script che non esiste più',

    # --- Chiedere una notifica di prova -------------------------------------
    "Show me what an alert looks like on this screen":
        "Mostrami come appare un avviso su questo schermo",
    "Send one sample notification now": "Manda subito una notifica di prova",
    "Add --test to show this on the screen now.":
        "Aggiungi --test per farla comparire adesso sullo schermo.",
    "This computer has no desktop that can show a notification.":
        "Questo computer non ha uno schermo su cui mostrare una notifica.",
    "Sent: the notification should be on your screen now.":
        "Inviata: la notifica dovrebbe essere sullo schermo adesso.",
    (
        "The notification could not be shown. Try again from inside the desktop session, "
        "then run: nexgen doctor"
    ): (
        "Non sono riuscito a mostrare la notifica. Riprova dalla sessione grafica, "
        "poi lancia: nexgen doctor"
    ),

    # --- Pubblicare il proprio lavoro ---------------------------------------
    "Local commit done (Local-Only mode: no remote to update)":
        "Commit locale eseguito (modalità solo-locale: non c'è nessun remoto da aggiornare)",
    "Nothing to commit (Local-Only mode: no remote to update)":
        "Non c'era niente da salvare (modalità solo-locale: non c'è nessun remoto da aggiornare)",
    "Published successfully": "Pubblicato",
    "Nothing to publish": "Niente da pubblicare",
    "Could not reach {remote} for publishing": "Non riesco a raggiungere {remote} per pubblicare",
    (
        "{remote} unreachable: the commit stays local, publish it later with 'nexgen vault push'"
    ): (
        "{remote} non raggiungibile: il commit resta qui, ripubblicalo più tardi con 'nexgen vault push'"
    ),

    # --- Allineare la macchina ----------------------------------------------
    "Alignment completed successfully": "Allineamento completato",
    "MCP configurations regenerated for every CLI":
        "Configurazioni dei connettori rigenerate per tutti gli assistenti",
    "Commands realigned ({count})": "Comandi riparati ({count})",
    "Liveness recorded successfully": "Battito registrato",

    # --- Lo stack dei servizi -----------------------------------------------
    (
        "Docker is not installed on this machine. Install it, or use a server with "
        "'bootstrap-vps.sh' if you prefer to host it elsewhere."
    ): (
        "Docker non è installato su questa macchina. Installalo, oppure usa un server "
        "con 'bootstrap-vps.sh' se preferisci ospitarlo altrove."
    ),
    (
        "Docker is installed but does not answer this user. Usually the missing piece is "
        "group membership: 'sudo usermod -aG docker $USER', then open a new session."
    ): (
        "Docker è installato ma non risponde a questo utente. Di solito manca "
        "l'appartenenza al gruppo: 'sudo usermod -aG docker $USER', poi riapri la sessione."
    ),
    "{name} started": "{name} avviato",
    "{name} stopped": "{name} fermato",
    "running": "attivo",
    "not running": "non attivo",
    (
        "{down} of {total} services are not answering. Start them with: nexgen stack up"
    ): (
        "{down} servizi su {total} non rispondono. Avviali con: nexgen stack up"
    ),
    (
        "Reopen your session (or export those variables), then run: nexgen sync"
    ): (
        "Riapri la sessione (oppure esporta quelle variabili), poi esegui: nexgen sync"
    ),

    # --- v2 core translation pass (nexgen_core/*.py + cli/*.py) -----------
    'Everything is aligned and working ({count} checks passed).':
        'Tutto allineato e funzionante ({count} controlli superati).',
    'auto-remedied': 'riparato automaticamente',
    'NeXgen Engine — keeps your machines and your assistants aligned.': 'NeXgen Engine — tiene allineate le tue macchine e i tuoi assistenti.',
    'Interrupted.': 'Interrotto.',
    'NeXgen Engine Doctor (v2) - Alignment diagnostics and verification': "NeXgen Engine Doctor (v2) - Diagnostica e verifica dell'allineamento",
    'Show every check run, including the ones that passed': 'Mostra tutti i controlli eseguiti, compresi quelli superati',
    'Strict mode: treat undetermined states as non-compliant too': 'Modalità rigorosa: tratta come guasto anche ciò che non si può verificare',
    'Print the output in JSON format': "Stampa l'output in formato JSON",
    'Print the summary with FAIL=N OK=N counts': 'Stampa il riepilogo con i conteggi FAIL=N OK=N',
    'Print how long each check took, slowest first': 'Stampa quanto ha impiegato ogni controllo, dal più lento',
    'Check timings (slowest first): {count} checks': 'Tempi dei controlli (dal più lento): {count} controlli',
    'Apply automatic remedies for fixable problems': 'Applica i rimedi automatici per i problemi riparabili',
    'Align this machine now': 'Allinea questa macchina adesso',
    'Proceed even without reaching the remote': 'Procedi anche senza raggiungere il remoto',
    "Don't regenerate the connector configurations": 'Non rigenerare le configurazioni dei connettori',
    'The recurring alignment cycle (never publishes)': 'Il ciclo ricorrente di allineamento (non pubblica mai)',
    'Download the data without regenerating derived files': 'Scarica i dati senza rigenerare i file derivati',
    'Check the configuration without writing anything': 'Controlla la configurazione senza scrivere niente',
    "Tell me if something's wrong": 'Dimmi se qualcosa non va',
    'List everything that was checked': 'Elenca tutto ciò che è stato controllato',
    'Also treat undetermined results as failures': 'Tratta come guasto anche ciò che non si può verificare',
    'Output in JSON format': 'Output in formato JSON',
    'With --json: skip the machine check, for a quick read': 'Con --json: salta il controllo della macchina, per una lettura veloce',
    'A one-line summary': 'Una riga di riepilogo',
    'Apply the available automatic remedies': 'Applica i rimedi automatici disponibili',
    'Update the engine, with confirmation': 'Aggiorna il motore, con conferma',
    "Show me what's moved upstream": 'Mostrami cosa si è mosso a monte',
    "What's installed on this machine, without touching anything": "Cosa c'è installato su questa macchina, senza toccare niente",
    'Show the resolved remote configuration': 'Mostra la configurazione dei remoti risolta',
    "The engine's own Python environment (libraries the lane needs)":
        "L'ambiente Python del motore (le librerie che servono alla lane)",
    'Liveness beat and maintenance tasks (internal use)': 'Battito di liveness e manutenzioni (uso interno)',
    'Alert for a guard unit that failed to start (internal use)': "Allarme per un'unità di guardia non partita (uso interno)",
    'a guard unit': "un'unità di guardia",
    'Heartbeat: {status} ({message})': 'Battito: {status} ({message})',
    'active': 'attivo',
    'stalled': 'fermo',
    'notify-failure: {summary} (no alert channel configured)': 'notify-failure: {summary} (nessun canale di allarme configurato)',
    '>>> MCP connectors per runtime': '>>> Connettori MCP per assistente',
    ' — optional, not mounted: {names}': ' — opzionali, non montati: {names}',
    'none': 'nessuno',
    '>>> Skills: manifest compared against the materialized library': '>>> Skill: manifest a confronto con la libreria materializzata',
    '  {materialized} materialized, {declared} declared': '  {materialized} materializzate, {declared} dichiarate',
    '  outside the manifest (kept, never deleted): {names}': '  fuori manifest (conservate, mai cancellate): {names}',
    '  declared but not materialized yet: {names}': '  dichiarate ma non ancora materializzate: {names}',
    '>>> Instructions per runtime': '>>> Istruzioni per assistente',
    ">>> Runtimes' native memories": '>>> Memorie native degli assistenti',
    'Read-only: nothing was modified.': 'Sola lettura: niente è stato modificato.',
    '{count} durable facts in {path}': '{count} fatti durevoli in {path}',
    'no native memory': 'nessuna memoria nativa',
    '{count} transcript files in {path} (to be distilled, not structured memory)': '{count} file di trascrizione in {path} (da distillare, non memoria strutturata)',
    'no transcripts': 'nessuna trascrizione',
    'Find, show, and materialize skills': 'Trova, mostra e materializza le skill',
    'List the managed skills': 'Elenca le skill gestite',
    'Search for a skill by name or description': 'Cerca una skill per nome o descrizione',
    'One or more terms, ANDed together': 'Uno o più termini: devono comparire tutti',
    "Show a skill's body": 'Mostra il corpo di una skill',
    "Print a skill's file path": 'Stampa il percorso del file di una skill',
    'Materialize the declared skills': 'Materializza le skill dichiarate',
    'Quarantine the inherited views': 'Metti in quarantena le viste ereditate',
    'Check the manifest without writing anything': 'Controlla il manifest senza scrivere niente',
    'Regenerate the skill catalog': 'Rigenera il catalogo delle skill',
    'Verdicts are stale or missing, recomputing them now (bounded network checks)...': 'I verdetti sono vecchi o mancano, li ricalcolo adesso (controlli di rete brevi)...',
    'No verdicts available right now (offline?). Nothing moved.': 'Nessun verdetto al momento (offline?). Non ho mosso niente.',
    'Nothing vetted to raise. {held} items stay held.': 'Niente da alzare. {held} voci restano ferme.',
    'These {count} updates passed the deterministic checks:': 'Questi {count} aggiornamenti hanno passato i controlli:',
    '{held} items stay held (never touched by this command):': '{held} voci restano ferme (questo comando non le tocca):',
    'Raise these {count} pins? [s/N] ': 'Alzo questi {count} pin? [s/N] ',
    "New card: run it from a bot's chat, the person presses Create. A bot Orca already has instead: nexgen team adopt --bot <name or id> --role {roles}":
        'Scheda nuova: va lanciato dalla chat di un bot, la persona preme Crea. Per un bot che Orca ha già, invece: nexgen team adopt --bot <nome o id> --role {roles}',
    "The adopted bots in {path} cannot be read: fix or delete that file, then run 'nexgen team adopt' again.":
        "Non riesco a leggere i bot adottati in {path}: correggi o cancella quel file, poi rilancia 'nexgen team adopt'.",
    'No bot is adopted on this machine.':
        'Su questa macchina nessun bot è adottato.',
    'not on Orca any more':
        'non più su Orca',
    '{role}: {bot} ({id}), {state}':
        '{role}: {bot} ({id}), {state}',
    'Nothing to change.':
        'Niente da cambiare.',
    'Say which role to forget.':
        "Di' quale ruolo dimenticare.",
    'Forgot the adopted bot of {role}.':
        'Ho dimenticato il bot adottato per {role}.',
    'Would forget the adopted bot of {role}.':
        'Dimenticherei il bot adottato per {role}.',
    'Say which bot covers which role.':
        "Di' quale bot copre quale ruolo.",
    "Orca did not answer 'orca bot list', so the bot cannot be checked.":
        "Orca non ha risposto a 'orca bot list', quindi il bot non si può controllare.",
    'Open Orca, then run the command again.':
        'Apri Orca, poi rilancia il comando.',
    'Orca has no bot with the name or id {bot}.':
        "Orca non ha nessun bot con il nome o l'id {bot}.",
    "See the names and ids with 'orca bot list --json'.":
        "Guarda nomi e id con 'orca bot list --json'.",
    'More than one bot is called {bot}: {ids}':
        'Più di un bot si chiama {bot}: {ids}',
    'Run the command again with the id instead of the name.':
        "Rilancia il comando con l'id al posto del nome.",
    '{bot} now covers {role} on this machine.':
        'Ora {bot} copre {role} su questa macchina.',
    'Would record that {bot} covers {role} on this machine.':
        'Scriverei che {bot} copre {role} su questa macchina.',
    'Say that a bot Orca already has covers a role on this machine':
        'Scrivi che un bot già presente in Orca copre un ruolo su questa macchina',
    "Name or id of the bot, as 'orca bot list' shows it":
        "Nome o id del bot, come lo mostra 'orca bot list'",
    'The role the bot covers':
        'Il ruolo che il bot copre',
    'List the adopted bots':
        'Elenca i bot adottati',
    "Run 'nexgen team adopt --list' once the file is fixed.":
        "Dopo aver corretto il file, lancia 'nexgen team adopt --list'.",
    'Forget the adopted bot of a role':
        'Dimentica il bot adottato per un ruolo',
    'covered by the adopted bot {bot}':
        'coperto dal bot adottato {bot}',
    'Nothing moved.': 'Non ho mosso niente.',
    'all': 'tutte',
    "Nobody can type here, so nothing moved. After the person's yes, run for each item: nexgen skills update --approve <name> (an MCP server: nexgen mcp update --approve <name>)":
        "Qui nessuno può scrivere, quindi non ho mosso niente. Dopo il sì della persona, lancia per ogni voce: nexgen skills update --approve <nome> (per un server MCP: nexgen mcp update --approve <nome>)",
    "'{what}': pin already moved, skipped": "'{what}': pin già mosso, saltato",
    "'{what}': pin {old} -> {new}": "'{what}': pin {old} -> {new}",
    "'{what}': {old} -> {new}": "'{what}': {old} -> {new}",
    "'{what}': no precise target, skipped": "'{what}': bersaglio impreciso, saltato",
    "'{what}': upstream-owned, update it with its installer": "'{what}': è del suo installatore, aggiornalo con quello",
    'cannot back up {path}, nothing written': 'non riesco a fare il backup di {path}, non ho scritto niente',
    'Backups kept next to the manifests: {backups}': 'Backup tenuti accanto ai manifest: {backups}',
    "'{what}': held back, '{other}' shares the pin and is not approved": "'{what}': fermo, '{other}' condivide il pin e non è approvato",
    'edits rolled back, manifests restored from {backups}': 'modifiche annullate, manifest ripristinati da {backups}',
    'Another bump is already running, retry in a minute.': 'Un altro bump è già in corso, riprova tra un minuto.',
    '{count} identical-bytes pins already moved on their own:': '{count} pin identici già mossi da soli:',
    'write failed ({error}), manifests restored from backups': 'scrittura fallita ({error}), manifest ripristinati dai backup',
    'write failed ({error}), manifests untouched': 'scrittura fallita ({error}), manifest intoccati',
    'install failed, pins rolled back to retry next round': 'installazione fallita, pin ripristinati: ci riprovo al prossimo giro',
    'could not restore {path} from {backup}': 'non ho potuto ripristinare {path} da {backup}',
    'The connector services, on this machine': 'I servizi dei connettori, su questa macchina',
    'Start the services and configure the connectors': 'Avvia i servizi e configura i connettori',
    'Only some services, instead of all of them': 'Solo alcuni servizi, invece di tutti',
    'Stop the services, leaving the data intact': 'Ferma i servizi, lasciando intatti i dati',
    'Which services are responding': 'Quali servizi stanno rispondendo',
    "The last lines of a service that won't start": 'Le ultime righe di un servizio che non parte',
    'Connector variables written to {target}': 'Variabili dei connettori scritte in {target}',
    'Tools shipped with the engine': 'Utensili distribuiti con il motore',
    'The trustworthy local time, with sync status': "L'ora locale attendibile, con lo stato della sincronizzazione",
    "Open a folder in the system's file manager": 'Apri una cartella nel gestore file del sistema',
    'Commands on memory (the Vault)': 'Comandi sulla memoria (il Vault)',
    'Publish the durable work': 'Pubblica il lavoro durevole',
    'Commit message': 'Messaggio di commit',
    'Specific files to publish': 'File specifici da pubblicare',
    'Consolidate notes: preview by default, apply with confirmation': 'Consolida le note: anteprima di default, applica con conferma',
    'Map the structure of the notes': 'Mappa la struttura delle note',
    "Analyze notes' freshness and lifecycle": 'Analizza freschezza e ciclo di vita delle note',
    "Publish the durable work (alias for 'vault push')": "Pubblica il lavoro durevole (alias di 'vault push')",
    'MCP and Skill configurations valid': 'Configurazioni MCP e Skill valide',
    'Updated instruction pointer {path}': 'Aggiornato puntatore istruzioni {path}',
    '{label} instructions restored to canonical': 'Istruzioni di {label} riportate al canonico',
    'opencode instructions restored to canonical': 'Istruzioni di opencode riportate al canonico',
    'local-model: relinked local-model-agent.ps1': 'local-model: relinkato local-model-agent.ps1',
    'local-model: copied local-model-agent.ps1': 'local-model: copiato local-model-agent.ps1',
    'local-model: installed wrapper {name}': 'local-model: installato wrapper {name}',
    'runtime-permissions: could not read {path} ({error})': 'runtime-permissions: impossibile leggere {path} ({error})',
    'runtime-permissions: the root of {path} is not a map': 'runtime-permissions: la radice di {path} non è una mappa',
    'runtime-permissions: guardrail body missing ({path})': 'runtime-permissions: corpo del guardrail mancante ({path})',
    'Operation blocked by Git: {reason}': 'Operazione bloccata da Git: {reason}',
    'Error during automatic update: {reason}': "Errore durante l'aggiornamento automatico: {reason}",
    'Data state: {status}': 'Stato dati: {status}',
    'MCP configurations not regenerated (explicitly requested)': 'Configurazioni MCP non rigenerate (richiesto esplicitamente)',
    'Startup self-alignment configured': "Auto-allineamento all'avvio configurato",
    'Error during the alignment operation: {error}': "Errore durante l'operazione di allineamento: {error}",
    'Data updated successfully via fast-forward from {ref}': 'Dati aggiornati con successo tramite fast-forward da {ref}',
    'Fast-forward failed: {error}': 'Fast-forward fallito: {error}',
    "a git rebase is in progress in the vault: run 'git rebase --abort' before continuing": "un rebase git è in corso nel vault: esegui 'git rebase --abort' prima di procedere",
    "a git merge is in progress in the vault: run 'git merge --abort' before continuing": "un merge git è in corso nel vault: esegui 'git merge --abort' prima di procedere",
    'Local-Only mode': 'Modalità Local-Only',
    'detached HEAD': 'HEAD staccato (detached)',
    "Current branch '{found}', expected '{expected}'": "Branch corrente '{found}', atteso '{expected}'",
    'Unsaved changes on {count} tracked files': 'Modifiche non salvate su {count} file tracciati',
    'Offline manually allowed (remote missing)': 'Offline consentito manualmente (remoto assente)',
    "Authoritative remote '{remote}' not configured": "Remoto autoritativo '{remote}' non configurato",
    'Offline manually allowed': 'Offline consentito manualmente',
    'Could not reach remote {ref}: {detail}': 'Impossibile raggiungere il remoto {ref}: {detail}',
    'Could not reach remote {ref}': 'Impossibile raggiungere il remoto {ref}',
    "Local branch '{branch}' not found": "Branch locale '{branch}' non trovato",
    "Local branch '{branch}' is not on {remote} yet": "Il branch locale '{branch}' non è ancora presente su {remote}",
    'Error computing merge-base with {ref}': 'Errore nel calcolo merge-base con {ref}',
    'Data already aligned': 'Dati già allineati',
    'Remote {remote} has new commits (update available)': 'Il remoto {remote} ha nuovi commit (aggiornamento disponibile)',
    'Local branch has commits not yet sent to {remote}': 'Il branch locale ha commit non ancora inviati a {remote}',
    'Local branch has diverged from {remote} (manual resolution required)': 'Il branch locale è divergente rispetto a {remote} (risoluzione manuale richiesta)',
    'git add failed: {error}': 'git add fallito: {error}',
    'git commit failed: {error}': 'git commit fallito: {error}',
    'Push to {remote} failed: {error}': 'Push su {remote} fallito: {error}',
    'Push after rebase failed: {error}': 'Push dopo rebase fallito: {error}',
    'Failed to create quarantine branch {branch}: {error}': 'Creazione branch di quarantena {branch} fallita: {error}',
    'Created {q_branch}, but reset to {remote}/{branch} failed: {error}': 'Creato {q_branch}, ma il reset su {remote}/{branch} è fallito: {error}',
    'MCP rendering failed ({error}): fix the CLI config and re-run': 'Il rendering MCP è fallito ({error}): correggi la config della CLI e rilancia',
    "Phase '{phase}' failed: {error}": "La fase '{phase}' è fallita: {error}",
    'Alignment ran every phase, but these failed: {phases} (see actions above)': "L'allineamento ha eseguito tutte le fasi, ma queste sono fallite: {phases} (vedi le azioni qui sopra)",
    '(last cycle: these phases failed: {phases})': '(ultimo ciclo: queste fasi sono fallite: {phases})',
    'The last guard cycle completed every phase.': "L'ultimo ciclo del guard ha completato tutte le fasi.",
    'The last guard cycle could not complete these phases: {phases}.': "L'ultimo ciclo del guard non è riuscito a completare queste fasi: {phases}.",
    "Run 'nexgen sync' and read the lines marked [ERROR] to see why.": "Lancia 'nexgen sync' e leggi le righe marcate [ERROR] per capire perché.",
    "Automatic remedies were skipped: another sync is running on this machine.": "Le riparazioni automatiche sono state saltate: su questa macchina è in corso un'altra sincronizzazione.",
    "Wait for it to finish, then run 'nexgen doctor --fix' again.": "Aspetta che finisca, poi rilancia 'nexgen doctor --fix'.",
    "Not published: {detail} Reconcile the quarantine branch ('nexgen vault quarantine --diff <branch>'), then publish again.": "Non pubblicato: {detail} Riconcilia il branch di quarantena ('nexgen vault quarantine --diff <branch>'), poi pubblica di nuovo.",
    "Diverged local commits moved to quarantine branch '{q_branch}'. Local branch reset to {remote}/{branch}.": "I commit locali divergenti sono stati spostati nel branch di quarantena '{q_branch}'. Branch locale reimpostato su {remote}/{branch}.",
    'Realigned with {remote}/{branch} via rebase': 'Riallineato con {remote}/{branch} tramite rebase',
    'Error during divergence resolution: {reason}': 'Errore durante la risoluzione della divergenza: {reason}',
    'No quarantine branches in the Vault': 'Nessun branch di quarantena nel Vault',
    'Warnings (nothing is blocked):': 'Avvisi (niente è bloccato):',
    'Found {count} quarantine branch(es) with isolated diverged changes: {branches}': 'Trovati {count} branch di quarantena con modifiche divergenti isolate: {branches}',
    "Review diff with 'git diff main..{branch}', reconcile changes into canonical files, then remove the quarantine branch with 'git branch -D {branch}'.": "Verifica il diff con 'git diff main..{branch}', integra le modifiche nei file canonici, poi elimina il branch di quarantena con 'git branch -D {branch}'.",
    'No guard cycle has been recorded yet': 'Nessun ciclo di guardia precedentemente registrato',
    'Guard active (last completed {minutes:.0f} minutes ago)': 'Guard attivo (ultimo completamento {minutes:.0f} minuti fa)',
    'Error reading liveness: {error}': 'Errore lettura liveness: {error}',
    "The skills manifest doesn't exist: {path}": 'Il manifest delle skill non esiste: {path}',
    "'{name}': the name can't become a folder": "'{name}': il nome non può diventare una cartella",
    "'{name}': unknown origin '{origin}'": "'{name}': origine '{origin}' sconosciuta",
    "'{name}': unknown exposure '{exposure}'": "'{name}': esposizione '{exposure}' sconosciuta",
    "'{name}': unknown runtimes {runtimes}": "'{name}': runtime sconosciuti {runtimes}",
    "'{name}': github origin without 'repo'": "'{name}': origine github senza 'repo'",
    "'{name}': github origin without 'commit'": "'{name}': origine github senza 'commit'",
    "'{name}': installer origin without 'version'": "'{name}': origine installer senza 'version'",
    "'{name}': missing SKILL.md file under {path}": "'{name}': manca il file SKILL.md sotto {path}",
    "Linked skill '{name}' into the library": "Collegata skill '{name}' alla libreria",
    "github skill '{name}': pin '{commit}' is not a full 40-character commit, skipping the entry": "Skill github '{name}': il pin '{commit}' non è un commit completo a 40 caratteri, salto la voce",
    "github skill '{name}': cloning {repo} failed: {error}": "Skill github '{name}': clonazione di {repo} fallita: {error}",
    "github skill '{name}': commit {commit} is not reachable in the repository: {error}": "Skill github '{name}': il commit {commit} non è raggiungibile nel repository: {error}",
    "github skill '{name}': {repo} did not respond within {timeout}s, retrying next cycle": "Skill github '{name}': {repo} non ha risposto entro {timeout}s, riprovo al giro successivo",
    "github skill '{name}': {error}": "Skill github '{name}': {error}",
    "Linked github skill '{name}' into the library": "Collegata skill github '{name}' alla libreria",
    "Created active view '{name}' for {target}": "Creata vista attiva '{name}' per {target}",
    '{prefix}: managed view kept': '{prefix}: vista gestita mantenuta',
    '{prefix}: destination already exists, view left untouched': '{prefix}: destinazione già esistente, vista lasciata intatta',
    '{prefix}: would be quarantined outside the discovery roots': '{prefix}: sarebbe messa in quarantena fuori dalle root discovery',
    '{prefix}: quarantined outside the discovery roots': '{prefix}: messa in quarantena fuori dalle root discovery',
    'Usage: nexgen skills [list|find|show|path] <arguments>\n       nexgen skills [apply|index|validate] [--migrate-legacy]': 'Uso: nexgen skills [list|find|show|path] <argomenti>\n     nexgen skills [apply|index|validate] [--migrate-legacy]',
    '{failed} of {total} skills were not synced.': '{failed} skill su {total} non sono state sincronizzate.',
    'Skills synced successfully ({count} changes applied).': 'Skill sincronizzate con successo ({count} modifiche applicate).',
    'Skills manifest: {count} problems.': 'Manifest delle skill: {count} problemi.',
    'Skills manifest: no problems.': 'Manifest delle skill: nessun problema.',
    'Index generated at {path}': 'Indice generato in {path}',
    'Usage: nexgen skills find <term> [term...]': 'Uso: nexgen skills find <termine> [termine...]',
    'No managed skill matches: {terms}': 'Nessuna skill gestita corrisponde a: {terms}',
    'Usage: nexgen skills {cmd} <skill-name>': 'Uso: nexgen skills {cmd} <nome-skill>',
    "'{name}' is not a valid skill name: letters, digits, dots, hyphens and underscores are allowed.": "'{name}' non è un nome di skill valido: sono ammessi lettere, cifre, punto, trattino e trattino basso.",
    'Unrecognized command: {cmd}\nUsage: nexgen skills [list|find|show|path] or nexgen skills [apply|index|validate] [--migrate-legacy]': 'Comando non riconosciuto: {cmd}\nUso: nexgen skills [list|find|show|path] o nexgen skills [apply|index|validate] [--migrate-legacy]',
    "Skill '{name}' not available: the skills manifest doesn't exist yet ({path}). Align this machine first.": "Skill '{name}' non disponibile: il manifest delle skill non esiste ancora ({path}). Esegui prima l'allineamento di questa macchina.",
    "Skill '{name}' is declared in the manifest but hasn't been materialized yet. Run 'nexgen sync'.": "Skill '{name}' è dichiarata nel manifest ma non è ancora stata materializzata. Esegui 'nexgen sync'.",
    "Skill '{name}' is not declared in the skills manifest.": "Skill '{name}' non è dichiarata nel manifest delle skill.",
    '{name} not present: nothing to restore for {cli}.': '{name} non presente: niente da ripristinare per {cli}.',
    'no backup {pattern} found: nothing to restore.': 'nessun backup {pattern} trovato: niente da ripristinare.',
    "backup {name} doesn't parse ({error}); refusing to restore a broken file.": 'il backup {name} non si analizza ({error}); rifiuto di ripristinare un file rotto.',
    '{cli}: config already matches the most recent backup; nothing to restore.': "{cli}: la config e' gia' il backup piu' recente; nessun ripristino necessario.",
    'RESTORED {name} from {source}.': 'RIPRISTINATO {name} da {source}.',
    '{cli}: {name} not present -- already clean, nothing to reset.': "{cli}: {name} non presente -- gia' pulito, niente da resettare.",
    "{cli}'s writer can't recreate {name} from scratch if it gets removed; you'd reset with no way back short of render.py --revert {cli}. Nothing is touched.": "il writer di {cli} non puo' ricreare {name} da zero se viene rimosso; resetteresti senza via di ritorno se non render.py --revert {cli}. Niente viene toccato.",
    'RESET {cli}: removed {name} (backup {backup}). Undo with: render.py --revert {cli}. Reprovision clean with: nexgen sync (or render.py --write {cli}).': 'RESET {cli}: rimosso {name} (backup {backup}). Undo con: render.py --revert {cli}. Riprovisiona pulito con: nexgen sync (o render.py --write {cli}).',
    '{name} is not valid JSON/TOML ({error}). Restore a .bak-* backup before retrying.': "{name} non e' JSON/TOML valido ({error}). Ripristina un backup .bak-* prima di riprovare.",
    'invalid MCP manifest ({error}).': 'manifest MCP non valido ({error}).',
    '{cli} config not present (not installed, or never launched): nothing to adopt.': '{cli} config non presente (non installata, o mai avviata): niente da adottare.',
    '{cli}: every live server is already in the manifest -- nothing to adopt.': "{cli}: ogni server vivo e' gia' nel manifest -- niente da adottare.",
    '{cli} MCP config cannot be read safely; check its syntax and retry.': 'Non riesco a leggere in sicurezza la config MCP di {cli}; controlla la sintassi e riprova.',
    'Skipped DSH MCP entries that could not be read or proposed: {names}.': 'Voci MCP DSH non leggibili o non proponibili, ignorate: {names}.',
    'a server carries a literal secret (<AUTH>). Convert it to an env-var reference before adopting.': 'un server porta un segreto letterale (<AUTH>). Convertilo in riferimento env-var prima di adottare.',
    'could not read the manifest ({error}).': 'impossibile leggere il manifest ({error}).',
    "could not find the top-level 'servers:' block; add the entries by hand.": "impossibile trovare il blocco top-level 'servers:'; aggiungi le voci a mano.",
    'adopted {count} servers into the manifest: {names}. Backup: {backup}. Review and commit.': 'adottati {count} server nel manifest: {names}. Backup: {backup}. Rivedi e committa.',
    '{cli}: {count} servers in the live config but NOT in the manifest.': '{cli}: {count} server nella config viva ma NON nel manifest.',
    "manifest.yaml STUB below -- review it, adjust it, then place it under 'servers:'. Secrets shown as <AUTH>.": "STUB manifest.yaml di seguito -- rivedi, aggiusta, poi metti sotto 'servers:'. Segreti mostrati come <AUTH>.",
    "Rerun with --apply to add them under 'servers:' (backup + re-validation).": "Rilancia con --apply per aggiungerli sotto 'servers:' (backup + ri-validazione).",
    # --- Gli interruttori: un server o una skill on/off per una sola CLI ------
    "Turn one server on or off for one CLI, in the manifest": "Accendi o spegni un server per una sola CLI, nel manifest",
    "The CLI to change": "La CLI da cambiare",
    "on or off": "on oppure off",
    "Machine-readable output": "Uscita leggibile da una macchina",
    "Show what would change, write nothing": "Mostra cosa cambierebbe, senza scrivere",
    "unknown CLI '{cli}' (known: {known})": "CLI sconosciuta '{cli}' (note: {known})",
    "cannot read the manifest ({error}); fix it first": "non riesco a leggere il manifest ({error}); sistemalo prima",
    "'{name}' is retired: it is not in the manifest": "'{name}' e' ritirato: non sta nel manifest",
    "no server named '{name}' in the manifest": "nessun server chiamato '{name}' nel manifest",
    "'{name}' would stay off even when enabled; fix its entry in the manifest by hand": "'{name}' resterebbe spento anche abilitato; correggi la sua voce nel manifest a mano",
    "'{name}' is not a server entry; fix the manifest by hand": "'{name}' non e' una voce di server; correggi il manifest a mano",
    "'{name}' is already {state} for {cli}: nothing written.": "'{name}' e' gia' {state} per {cli}: non ho scritto niente.",
    "dry run (nothing written): '{name}' would be {state} for {cli} (targets: {targets}).": "prova a vuoto (non ho scritto niente): '{name}' sarebbe {state} per {cli} (destinazioni: {targets}).",
    "cannot edit '{name}' safely: its 'targets' field is not a list this command owns; edit it by hand.": "non posso modificare '{name}' in sicurezza: il suo campo 'targets' non e' una lista che questo comando sappia riscrivere; correggilo a mano.",
    "'{name}' is now {state} for {cli} (targets: {targets}). Backup: {backup}.": "'{name}' ora è {state} per {cli} (destinazioni: {targets}). Copia di sicurezza: {backup}.",
    "Remove one server from the manifest, with a backup": "Togli un server dal manifest, con un backup",
    "dry run (nothing written): '{name}' would be removed from the manifest.": "prova a vuoto (non ho scritto niente): '{name}' sarebbe tolto dal manifest.",
    "cannot find the block of '{name}' in the manifest; remove it by hand.": "non trovo il blocco di '{name}' nel manifest; toglilo a mano.",
    "'{name}' removed from the manifest. Backup: {backup}.": "'{name}' tolto dal manifest. Copia di sicurezza: {backup}.",
    "Turn one skill on or off for one CLI, in the skills manifest": "Accendi o spegni una skill per una sola CLI, nel manifest delle skill",
    "Skill name in the manifest": "Nome della skill nel manifest",
    "cannot read the skills manifest ({error}); fix it first": "non riesco a leggere il manifest delle skill ({error}); sistemalo prima",
    "no skill named '{name}' in the skills manifest": "nessuna skill chiamata '{name}' nel manifest delle skill",
    "'{name}' is not a skill entry; fix the manifest by hand": "'{name}' non e' una voce di skill; correggi il manifest a mano",
    "skill '{name}' is already {state} for {cli}: nothing written.": "la skill '{name}' e' gia' {state} per {cli}: non ho scritto niente.",
    "dry run (nothing written): skill '{name}' would be {state} for {cli} (targets: {targets}).": "prova a vuoto (non ho scritto niente): la skill '{name}' sarebbe {state} per {cli} (destinazioni: {targets}).",
    "skills manifest updated": "manifest delle skill aggiornato",
    "could not lock the skills manifest for writing ({error}).": "non riesco a bloccare il manifest delle skill per scriverlo ({error}).",
    "could not lock the manifest for writing ({error}).": "non riesco a bloccare il manifest per scriverlo ({error}).",
    "could not read the skills manifest ({error}).": "impossibile leggere il manifest delle skill ({error}).",
    "the new skills manifest would not load ({error}); nothing was written.": "il nuovo manifest delle skill non si carica ({error}); non ho scritto niente.",
    "could not write the skills manifest ({error}); nothing changed.": "impossibile scrivere il manifest delle skill ({error}); non e' cambiato niente.",
    "skill '{name}' is now {state} for {cli} (targets: {targets}). Backup: {backup}.": "la skill '{name}' ora è {state} per {cli} (destinazioni: {targets}). Copia di sicurezza: {backup}.",
    "not checked: the vault directory does not exist": "non verificato: la cartella del Vault non esiste",
    '(none)': '(nessuno)',
    "Usage: render.py [--write CLI|--revert CLI|--reset CLI|--adopt CLI [--apply]|--inventory]\n  --write CLI      regenerate the CLI's MCP section from the manifest\n  --revert CLI     restore the CLI's config from its most recent backup\n  --reset CLI      backup + remove the config (antigravity/opencode only)\n  --adopt CLI      manifest stub for live servers outside the manifest (--apply to apply)\n  --inventory      list the MCP servers per CLI (read-only)": "Uso: render.py [--write CLI|--revert CLI|--reset CLI|--adopt CLI [--apply]|--inventory]\n  --write CLI      rigenera la sezione MCP della CLI dal manifest\n  --revert CLI     ripristina la config della CLI dal backup piu' recente\n  --reset CLI      backup + rimozione della config (solo antigravity/opencode)\n  --adopt CLI      stub manifest per i server vivi fuori manifest (--apply per applicare)\n  --inventory      elenca i server MCP per CLI (read-only)",
    'render.py: unknown argument: {arg}': 'render.py: argomento sconosciuto: {arg}',
    'Claude configuration updated': 'Configurazione Claude aggiornata',
    'Antigravity configuration updated': 'Configurazione Antigravity aggiornata',
    'OpenCode configuration updated': 'Configurazione OpenCode aggiornata',
    'Codex configuration updated': 'Configurazione Codex aggiornata',
    "Codex: its own hook file could not be read, so the guardrail's trust is unknown ({error}).": "Codex: non ho potuto leggere il suo file degli hook, quindi non so se il guardrail e' stato accettato ({error}).",
    "Fix the JSON in Codex's hooks.json, then run 'nexgen doctor' again.": "Sistema il JSON in hooks.json di Codex, poi rilancia 'nexgen doctor'.",
    "Codex: the guardrail is deployed but not registered in its own hooks.json.": "Codex: il guardrail e' installato ma non registrato nel suo hooks.json.",
    "Run 'nexgen sync' to register it. Until then Codex's shell commands are not checked.": "Lancia 'nexgen sync' per registrarlo. Fino ad allora i comandi shell di Codex non vengono controllati.",
    "Codex has accepted the guardrail hook, so Codex runs it.": "Codex ha accettato l'hook del guardrail, quindi lo esegue.",
    "Codex: the guardrail hook changed after it was accepted, so Codex skips it until it is reviewed again.": "Codex: l'hook del guardrail e' cambiato dopo essere stato accettato, quindi lo salta finche' non lo rivedi.",
    "Open Codex, run /hooks and accept the new version of the NeXgen guardrail hook.": "Apri Codex, lancia /hooks e accetta la nuova versione dell'hook del guardrail NeXgen.",
    "Codex: the guardrail hook is registered but not trusted, so Codex skips it.": "Codex: l'hook del guardrail e' registrato ma non accettato, quindi lo salta.",
    "Open Codex, run /hooks and accept the NeXgen guardrail hook.": "Apri Codex, lancia /hooks e accetta l'hook del guardrail NeXgen.",
    "posture is no longer applied: each app's own setting decides": "la postura non viene piu' applicata: decide l'impostazione di ogni app",
    # --- checks/orca_checks.py: cosa dice Orca della macchina che lo affianca ---
    "Orca is not installed here, so there is nothing to compare with it.": "Orca non e' installata qui, quindi non c'e' niente da confrontare.",
    "Orca {version} answers its CLI.": "Orca {version} risponde sulla sua CLI.",
    "Orca did not answer 'orca pair devices', so pairing is unknown.": "Orca non ha risposto a 'orca pair devices', quindi non so se la macchina e' appaiata.",
    "Start Orca once, then run 'nexgen doctor' again.": "Avvia Orca una volta, poi rilancia 'nexgen doctor'.",
    "Orca has {count} device(s) paired with this machine.": "Orca ha {count} dispositivi appaiati a questa macchina.",
    "No device is paired with Orca on this machine, so the telephone cannot reach it.": "Nessun dispositivo e' appaiato a Orca su questa macchina, quindi il telefono non la raggiunge.",
    "Run 'orca pair' and connect the device you want to use.": "Lancia 'orca pair' e collega il dispositivo che vuoi usare.",
    "Orca did not answer 'orca mcp list', so duplicates are unknown.": "Orca non ha risposto a 'orca mcp list', quindi non so se ci sono doppioni.",
    "Orca also mounts MCP server(s) the manifest declares: {names}.": "Orca monta anche server MCP dichiarati nel manifest: {names}.",
    "Keep each server in one place: remove it from Orca or from the manifest.": "Tieni ogni server in un posto solo: toglilo da Orca o dal manifest.",
    "Orca mounts no MCP server the manifest also declares.": "Orca non monta nessun server MCP che il manifest dichiari anche lui.",
    "Orca keeps no assembled instruction copy on this machine.": "Orca non tiene copie assemblate delle istruzioni su questa macchina.",
    "Every Orca instruction copy fits the tightest harness limit ({limit} bytes).": "Ogni copia delle istruzioni di Orca sta dentro il limite piu' stretto ({limit} byte).",
    "An Orca instruction copy is past the tightest harness limit ({limit} bytes): {copies}. The harness drops the end of it without saying so.": "Una copia delle istruzioni di Orca supera il limite piu' stretto ({limit} byte): {copies}. La harness ne perde la coda senza dirlo.",
    "Start a new Orca session so the copy is rebuilt, or move task-specific content out of the canonical file.": "Avvia una nuova sessione Orca perche' la copia venga ricostruita, oppure sposta fuori dal file canonico il contenuto che riguarda un solo compito.",
    # --- checks/orca_checks.py: il deposito dei segreti nell'unita' del server Orca ---
    "The Orca server's secrets deposit is checked on Linux/systemd only.": "Il deposito dei segreti del server Orca si controlla solo su Linux/systemd.",
    "No user unit runs the Orca server here.": "Nessuna unita' utente avvia il server Orca qui.",
    "No secrets deposit exists here, so the Orca server has nothing to load.": "Qui non esiste un deposito dei segreti, quindi il server Orca non ha niente da caricare.",
    "The Orca server unit loads the secrets deposit.": "L'unita' del server Orca carica il deposito dei segreti.",
    "No active MCP server declares an environment name, so the deposit has nothing to pass.": "Nessun server MCP attivo dichiara un nome d'ambiente, quindi il deposito non ha niente da passare.",
    "restart the service yourself: systemctl --user daemon-reload and systemctl --user restart {units}": "riavvia il servizio tu: systemctl --user daemon-reload e systemctl --user restart {units}",
    "The secrets deposit drop-in is written for {units}; {restart}.": "Il drop-in del deposito dei segreti e' scritto per {units}; {restart}.",
    "Run 'systemctl --user daemon-reload' and restart the Orca service yourself.": "Lancia 'systemctl --user daemon-reload' e riavvia tu il servizio Orca.",
    "The Orca server unit does not load the secrets deposit, or its drop-in is out of date, so the bots it starts answer 401 from the Vault ({units}).": "L'unita' del server Orca non carica il deposito dei segreti, o il suo drop-in e' vecchio, quindi i bot che avvia rispondono 401 dal Vault ({units}).",
    "Run 'nexgen doctor --fix' to write the drop-in, then {restart}.": "Lancia 'nexgen doctor --fix' per scrivere il drop-in, poi {restart}.",
    'install Homebrew (https://brew.sh), then: brew install': 'installa Homebrew (https://brew.sh), poi: brew install',
    "your system's package manager": 'il gestore di pacchetti del tuo sistema',
    'needs Python {wanted} or later → {hint} python3': 'serve Python {wanted} o successivo → {hint} python3',
    'only needed if you keep encrypted secrets in 99-SECRETS/': 'serve solo se tieni segreti cifrati in 99-SECRETS/',
    'only needed for the full install on this machine (nexgen stack up)': "serve solo per l'installazione completa su questa macchina (nexgen stack up)",
    '{name}/ (created)': '{name}/ (creata)',
    'rerun without --check to create it': 'rilancia senza --check per crearla',
    'the clone looks incomplete: double-check you cloned the whole repository': 'il clone sembra incompleto: ricontrolla di aver clonato tutto il repository',
    '{count} commands installed in ~/.local/bin': '{count} comandi installati in ~/.local/bin',
    'To use nexgen in a new shell, add this line to {config}: {command}':
        'Per usare nexgen in una nuova shell, aggiungi questa riga a {config}: {command}',
    'commands not installed ({error})': 'comandi non installati ({error})',
    'How many CLIs will you use?': 'Quante CLI userai?',
    'How many machines do you want kept in sync?': 'Quante macchine vuoi tenere allineate?',
    'Where do the services live?': 'Dove vivono i servizi?',
    'N=none / H=here / S=on a server': 'N=nessuno / H=qui / S=su un server',
    'Checks prerequisites, prepares the vault, and says what the next step is.': 'Controlla i prerequisiti, prepara il vault e dice qual è il passo dopo.',
    'Checks only: no questions and no writes': 'Solo controlli: nessuna domanda e nessuna scrittura',
    'Vault root (default: the repository folder)': 'Radice del vault (default: la cartella del repository)',
    'NeXgen Engine · first run': 'NeXgen Engine · primo avvio',
    "A Git vault for your assistants' configuration and memory.": 'Un vault in Git per la configurazione e la memoria dei tuoi assistenti.',
    'Prerequisites': 'Prerequisiti',
    'Vault structure': 'Struttura del vault',
    'Assistants found on this machine': 'Assistenti trovati su questa macchina',
    'Something required is missing.': 'Manca qualcosa di necessario.',
    'Fix it and rerun.': 'Sistemalo e rilancia.',
    (
        "the installer creates it in the engine's own Python environment "
        "(on Ubuntu this needs 'sudo apt install python3-venv')"
    ): (
        "lo crea l'installer nell'ambiente Python del motore "
        "(su Ubuntu serve 'sudo apt install python3-venv')"
    ),
    (
        'PyYAML is missing: the engine is creating its own Python environment in {dir} '
        '(a few minutes, once per machine).'
    ): (
        'Manca PyYAML: il motore si crea il proprio ambiente Python in {dir} '
        '(qualche minuto, una volta sola per macchina).'
    ),
    (
        "The engine's environment lacks {names}: installing the engine's dependency list "
        'into {dir}, then running the command again.'
    ): (
        "All'ambiente del motore manca {names}: installo in {dir} le dipendenze del motore, "
        'poi rilancio il comando.'
    ),
    'Profile:': 'Profilo:',
    'Services:': 'Servizi:',
    "the local services run here: 'nexgen stack up' starts them.": "i servizi locali girano qui: 'nexgen stack up' li avvia.",
    'the services live on a server: see 03-INFRA/deploy/.': 'i servizi stanno su un server: vedi 03-INFRA/deploy/.',
    'Next step': 'Passo successivo',
    'Open {file} and paste its contents into a command-line assistant\n  opened in this folder. It will ask you a few questions and mount the\n  connectors and skills.': 'Apri {file} e incollane il contenuto in un assistente da riga di\n  comando aperto in questa cartella. Ti farà qualche domanda e monterà\n  connettori e skill.',

    # --- checks/, runtimes/, stack/, tools/, vault/ (this pass) -------------
    # --- checks/env_checks.py ---
    "State directory '{state_dir}' does not exist.": "La cartella di stato '{state_dir}' non esiste.",
    "Create the directory with: mkdir -p {state_dir}": "Crea la cartella con: mkdir -p {state_dir}",
    "State directory present ({state_dir})": "Cartella di stato presente ({state_dir})",
    "Knowledge Vault folder '{vault_path}' was not found.": "La cartella del Knowledge Vault '{vault_path}' non è stata trovata.",
    "Check the KNOWLEDGE_VAULT_PATH environment variable or clone the Vault.": "Controlla la variabile d'ambiente KNOWLEDGE_VAULT_PATH oppure clona il Vault.",
    "Knowledge Vault found at {vault_path}": "Knowledge Vault trovato in {vault_path}",

    # --- checks/git_checks.py ---
    "Data state aligned ({message})": "Stato dati allineato ({message})",
    "There are unsaved changes in the Vault ({count} files).": "Ci sono modifiche non salvate nel Vault ({count} file).",
    "Stage them first ('git add <file>'), then run 'nexgen vault push' to publish them.": "Prima mettile in stage ('git add <file>'), poi esegui 'nexgen vault push' per pubblicarle.",
    "There is an interrupted merge or rebase in the Vault.": "C'è un'operazione di merge o rebase interrotta nel Vault.",
    "Run 'git rebase --abort' or 'git merge --abort' inside the Vault.": "Esegui 'git rebase --abort' oppure 'git merge --abort' dentro il Vault.",
    "Could not check alignment with the remote server: {message}": "Non riesco a verificare l'allineamento con il server remoto: {message}",
    "Check the internet connection or the remote configuration.": "Controlla la connessione internet o la configurazione del remoto.",
    "There are commits unpublished in the Vault for more than {age_hours}h (the oldest exceeds the {threshold_hours}h threshold).": "Ci sono commit non pubblicati nel Vault da più di {age_hours}h (il più vecchio supera la soglia di {threshold_hours}h).",
    "Run 'nexgen vault push' to publish them.": "Esegui 'nexgen vault push' per pubblicarli.",
    "The local Vault has new commits ready to be pushed.": "Il Vault locale ha nuovi commit pronti per essere inviati.",
    "Remote {remote} has new commits not yet downloaded.": "Il remoto {remote} ha nuovi commit non ancora scaricati.",
    "Run 'nexgen sync' or 'nexgen sync pull' to align the Vault.": "Esegui 'nexgen sync' oppure 'nexgen sync pull' per allineare il Vault.",
    "Git misalignment in the Vault: {message}": "Disallineamento Git nel Vault: {message}",
    "Run 'nexgen sync' to check and attempt alignment.": "Esegui 'nexgen sync' per verificare e tentare l'allineamento.",
    "Could not check the alignment of mirror '{mirror}': the authoritative remote '{remote}' is unreachable.": "Non riesco a verificare l'allineamento del mirror '{mirror}': il remoto autoritativo '{remote}' non è raggiungibile.",
    "Mirror '{mirror}' is unreachable, so its alignment could not be checked.": "Il mirror '{mirror}' non è raggiungibile, quindi non è stato possibile verificarne l'allineamento.",
    "Mirror '{mirror}' aligned with authoritative remote '{remote}'": "Mirror '{mirror}' allineato al remoto autoritativo '{remote}'",
    "Mirror '{mirror}' is not aligned with the branch published on '{remote}'.": "Il mirror '{mirror}' non è allineato al branch pubblicato su '{remote}'.",
    "Run 'git push {mirror} {branch}' from the Vault to realign it (the canonical Vault remains {remote}).": "Esegui 'git push {mirror} {branch}' dal Vault per riallinearlo (il Vault canonico resta {remote}).",

    # --- checks/identity_checks.py ---
    "The assistant's personal space does not exist on this machine yet.": "Lo spazio personale dell'assistente non esiste ancora su questa macchina.",
    "No action needed, unless you want to create it.": "Non serve fare niente, a meno che tu non voglia crearlo.",
    "The assistant's personal space exists but cannot be read.": "Lo spazio personale dell'assistente esiste ma non riesco a leggerlo.",
    "Check the permissions on {self_file}": "Controlla i permessi di {self_file}",
    "Personal space present and readable": "Spazio personale presente e leggibile",
    "No frontmatter to check": "Nessun frontmatter da controllare",
    "Could not read the personal space to check its metadata.": "Non riesco a leggere lo spazio personale per controllarne i metadati.",
    "The personal space has no metadata header.": "Lo spazio personale non ha l'intestazione dei metadati.",
    "Add a '---' block with 'status:' at the top of {filename}": "Aggiungi un blocco '---' con 'status:' in cima a {filename}",
    "The personal space is missing {fields} in its metadata.": "Allo spazio personale manca {fields} nei metadati.",
    "Add '{field}:' to the header of {filename}": "Aggiungi '{field}:' nell'intestazione di {filename}",
    "Personal space metadata is in order": "Metadati dello spazio personale a posto",
    "No native memory alongside the Vault": "Nessuna memoria nativa in parallelo al Vault",
    "A runtime keeps a memory of its own alongside the Vault: {found}. Two separate memories end up saying different things.": "Un runtime tiene una memoria propria accanto al Vault: {found}. Due memorie separate finiscono per dire cose diverse.",
    "Some runtimes keep a memory of their own alongside the Vault: {found}. Two separate memories end up saying different things.": "Alcuni runtime tengono una memoria propria accanto al Vault: {found}. Due memorie separate finiscono per dire cose diverse.",
    "nexgen inventory   # to see what it holds before deciding": "nexgen inventory   # per vedere cosa contiene prima di decidere",

    # --- checks/instructions_checks.py ---
    "The canonical instructions file does not exist ({canon}).": "Il file di istruzioni canonico non esiste ({canon}).",
    "Restore 03-INFRA/agent-universal-layer/instructions/AGENTS.md from the Vault.": "Ripristina 03-INFRA/agent-universal-layer/instructions/AGENTS.md dal Vault.",
    "Canonical instructions file AGENTS.md present": "File di istruzioni canonico AGENTS.md presente",
    "Could not read ~/.claude/CLAUDE.md: {error}": "Non riesco a leggere ~/.claude/CLAUDE.md: {error}",
    "~/.claude/CLAUDE.md correctly points to the canonical AGENTS.md file": "~/.claude/CLAUDE.md punta correttamente al file canonico AGENTS.md",
    "{cli_name} points to the canonical AGENTS.md file": "{cli_name} punta al file canonico AGENTS.md",
    "{cli_name}'s instructions ({pointer_file}) do not point to the canonical AGENTS.md file.": "Le istruzioni di {cli_name} ({pointer_file}) non puntano al file canonico AGENTS.md.",
    "Run 'nexgen sync' to recreate the pointer.": "Esegui 'nexgen sync' per ricreare il puntatore.",
    "{cli_name} is installed but doesn't have the pointer to the canonical instructions yet ({pointer_file}).": "{cli_name} è installato ma non ha ancora il puntatore alle istruzioni canoniche ({pointer_file}).",
    "Run 'nexgen sync' to generate the pointer.": "Esegui 'nexgen sync' per generare il puntatore.",
    "Run 'nexgen sync' to generate it.": "Esegui 'nexgen sync' per generarlo.",
    "The AGENTS.md bootstrap is {size} bytes, over the {budget} budget.": "Il bootstrap AGENTS.md pesa {size} byte, oltre il budget di {budget}.",
    "Move task-specific content into a load-on-demand note, pulled in only when needed.": "Sposta il contenuto specifico di un compito in una nota caricata on-demand, richiamata solo quando serve.",
    "AGENTS.md bootstrap within budget ({size}/{budget} bytes)": "Bootstrap AGENTS.md entro il budget ({size}/{budget} byte)",
    "Detail note(s) over the {budget}-byte budget: {notes}.": "Nota/e di dettaglio oltre il budget di {budget} byte: {notes}.",
    "Consider splitting the note into smaller sections loaded on demand.": "Valuta di dividere la nota in sezioni più piccole caricate on-demand.",
    "Detail notes within the {budget}-byte budget": "Note di dettaglio entro il budget di {budget} byte",
    "Could not read the AGENTS.md bootstrap: {error}": "Non riesco a leggere il bootstrap AGENTS.md: {error}",
    "No load-on-demand pointers to check in the bootstrap": "Nessun puntatore load-on-demand da verificare nel bootstrap",
    "Load-on-demand pointer(s) in the bootstrap that don't resolve to an existing file: {pointers}.": "Puntatore/i load-on-demand nel bootstrap che non risolvono a un file esistente: {pointers}.",
    "Fix or remove the references to renamed/removed notes in AGENTS.md.": "Correggi o rimuovi i riferimenti alle note rinominate o rimosse in AGENTS.md.",
    "All {checked} load-on-demand pointers in the bootstrap resolve correctly": "Tutti i {checked} puntatori load-on-demand del bootstrap risolvono correttamente",

    # --- checks/instruction_limits_checks.py: il limite di lettura di ogni harness ---
    "Verified read limits: {limits}":
        "Limiti di lettura verificati: {limits}",
    "AGENTS.md fits every installed harness ({size}/{limit} bytes at the tightest limit, {name})":
        "AGENTS.md sta dentro ogni harness installato ({size}/{limit} byte al limite più stretto, {name})",
    "The AGENTS.md bootstrap is over the read limit of {readers}: everything past it is dropped silently, so those rules never reach that runtime.":
        "Il bootstrap AGENTS.md supera il limite di lettura di {readers}: tutto quello che sta dopo viene scartato in silenzio, quindi quelle regole non arrivano mai a quel runtime.",
    "The AGENTS.md bootstrap is within {percent}% of the read limit of {readers}.":
        "Il bootstrap AGENTS.md è al {percent}% del limite di lettura di {readers}.",
    "Move task-specific content into a load-on-demand note before the next addition.":
        "Sposta il contenuto specifico di un compito in una nota caricata on-demand prima della prossima aggiunta.",

    # --- guard_instructions.py: il puntatore di Claude e quello vecchio ---
    'instruction pointer {path} left untouched: it cannot be read ({error})':
        "Puntatore istruzioni {path} lasciato com'è: non si riesce a leggerlo ({error})",
    'instruction pointer {path} could not be removed ({error})':
        "Non sono riuscito a rimuovere il puntatore istruzioni {path} ({error})",
    'Removed the old instruction pointer {path}: Claude reads ~/.claude/CLAUDE.md':
        "Rimosso il vecchio puntatore istruzioni {path}: Claude legge ~/.claude/CLAUDE.md",
    '{path} holds your own instructions: left untouched':
        "{path} contiene tue istruzioni: lasciato com'è",
    '{path} holds your own instructions: left untouched, Claude reads {target}':
        "{path} contiene tue istruzioni: lasciato com'è, Claude legge {target}",
    '{path} is a symlink: left untouched, Claude reads {target}':
        "{path} è un symlink: lasciato com'è, Claude legge {target}",
    '{path} kept: {target} is a symlink to it, removing it would leave the link dangling':
        "{path} tenuto: {target} è un symlink che punta lì, rimuoverlo lascerebbe il link a vuoto",
    '{path} still holds the old pointer: kept, because {target} holds your own instructions':
        "{path} contiene ancora il vecchio puntatore: tenuto, perché {target} contiene tue istruzioni",

    # --- checks/mcp_*.py ---
    "The MCP manifest '{manifest_path}' does not exist.": "Il manifest MCP '{manifest_path}' non esiste.",
    "Create or restore mcp/manifest.yaml from the templates.": "Crea o ripristina mcp/manifest.yaml dai template.",
    "MCP manifest valid with {count} servers declared": "Manifest MCP valido con {count} server dichiarati",
    "The MCP manifest contains errors: {error}": "Il manifest MCP contiene errori: {error}",
    "Fix the syntax of mcp/manifest.yaml.": "Correggi la sintassi di mcp/manifest.yaml.",
    "Some CLIs' MCP configs are missing servers expected by the manifest: {parts}": "Le config MCP di alcuni assistenti non hanno tutti i server attesi dal manifest: {parts}",
    "Run 'nexgen sync' to regenerate them.": "Esegui 'nexgen sync' per rigenerarle.",
    "MCP configuration files generated and aligned for all active CLIs": "File di configurazione MCP generati e allineati per tutti gli assistenti attivi",
    "MCP entries outside the manifest: {retired} were retired by the engine, {orphans} were added by hand.": "Voci MCP fuori dal manifest: {retired} sono state ritirate dal motore, {orphans} sono state aggiunte a mano.",
    "Adopt only the hand-added ones with 'nexgen import --from <cli>' or declare them in mcp/manifest.yaml; the next 'nexgen sync' removes the retired entries.": "Adotta solo quelle aggiunte a mano con 'nexgen import --from <cli>' o dichiarale in mcp/manifest.yaml; il prossimo 'nexgen sync' rimuove le voci ritirate.",
    "MCP entries the engine retired are still configured: {parts}": "Voci MCP ritirate dal motore ma ancora configurate: {parts}",
    "No action needed: they are engine debris, and the next 'nexgen sync' removes them.": "Non serve fare niente: sono residui del motore e il prossimo 'nexgen sync' li rimuove.",

    # --- checks/reachability_checks.py ---
    "MCP connector '{name}' reachable": "Connettore MCP '{name}' raggiungibile",
    "MCP connector '{name}' is not responding ({detail}).": "Il connettore MCP '{name}' non risponde ({detail}).",
    "Check that the service behind '{name}' is running, then rerun the doctor.": "Controlla che il servizio dietro '{name}' sia avviato, poi riesegui il doctor.",
    "Could not check the reachability of '{name}' ({detail}).": "Non è stato possibile verificare la raggiungibilità di '{name}' ({detail}).",
    "The MCP manifest could not be read, so the {name} key was not checked.": "Non riesco a leggere il manifest MCP, quindi la chiave di {name} non è stata verificata.",
    "The manifest declares no {name} connector: nothing to check": "Il manifest non dichiara alcun connettore {name}: niente da verificare",
    "The {name} connector declares no key to check.": "Il connettore {name} non dichiara alcuna chiave da verificare.",
    "The {name} connector can mount: {gate} is set": "Il connettore {name} può essere montato: {gate} è impostata",
    "The {name} connector is not mounted here: {gate} is not set.": "Il connettore {name} non è montato qui: {gate} non è impostata.",
    "Store it with 'nexgen secret set {gate}': the value stays in the secret store, and the next sync mounts the connector.": "Salvala con 'nexgen secret set {gate}': il valore resta nel deposito dei segreti e il prossimo sync monta il connettore.",

    # --- checks/security_checks.py ---
    "The canonical AGENTS.md bootstrap is not present.": "Il bootstrap canonico AGENTS.md non è presente.",
    "Check the vault structure (03-INFRA/agent-universal-layer/instructions/).": "Controlla la struttura del vault (03-INFRA/agent-universal-layer/instructions/).",
    "The mandatory rules file required-rules.txt is not present.": "Il file delle regole obbligatorie required-rules.txt non è presente.",
    "Restore required-rules.txt next to AGENTS.md.": "Ripristina required-rules.txt accanto ad AGENTS.md.",
    "{count} required invariant rule(s) missing from the AGENTS.md bootstrap (unintended drift): {rules}": "{count} regola/e invariante/i richiesta/e assente/i dal bootstrap AGENTS.md (drift non voluto): {rules}",
    "Add to {path}: {lines}": "Aggiungi a {path}: {lines}",
    "All mandatory invariant rules are present in AGENTS.md": "Tutte le regole invarianti obbligatorie sono presenti in AGENTS.md",
    "Could not read the bootstrap or the rules: {error}": "Non riesco a leggere il bootstrap o le regole: {error}",
    "Save reminders are off (save_reminders: false in the permission manifest).": "I promemoria di salvataggio sono spenti (save_reminders: false nel manifest dei permessi).",
    "Remove that line from the manifest to turn them on again.": "Togli quella riga dal manifest per riaccenderli.",
    "Save reminders are on: from {count} tool calls with no vault write, the assistant is asked to save at the end of a turn, again every 40 more calls and at most 4 times in a session.": "I promemoria di salvataggio sono accesi: da {count} chiamate a strumenti senza scritture nel Vault, a fine turno si chiede all'assistente di salvare, di nuovo ogni altre 40 chiamate e al massimo 4 volte per sessione.",
    "{cli}: the save reminder is not registered for {events}.": "{cli}: il promemoria di salvataggio non è registrato per {events}.",
    "Run 'nexgen sync' to register it. {cli} must also have been launched once on this machine.": "Lancia 'nexgen sync' per registrarlo. {cli} deve anche essere stato avviato almeno una volta su questa macchina.",
    "{cli}: the save reminder is registered for {events}.": "{cli}: il promemoria di salvataggio è registrato per {events}.",
    "codex: no SessionStart briefing hook in this CLI; PreCompact and Stop are wired for save reminders.": "codex: nessun gancio SessionStart per il riepilogo in questa CLI; sono agganciati PreCompact e Stop per i promemoria.",
    "antigravity: this CLI has no PreCompact (compaction) event; SessionStart and Stop are wired for save reminders, and both were seen working, the start also on a session resumed with --conversation.": "antigravity: questa CLI non ha l'evento PreCompact (compattazione); sono agganciati SessionStart e Stop per i promemoria, e li abbiamo visti scattare entrambi, l'inizio anche riprendendo una sessione con --conversation.",
    "dsh: its hook bridge has no PreCompact (compaction) event; SessionStart and Stop are wired in the "
    "profiles that have the bridge, and SessionStart may miss the first request.":
        "dsh: il suo ponte per i ganci non ha l'evento PreCompact (compattazione); SessionStart e Stop sono "
        "collegati nei profili che hanno il ponte, e SessionStart può non arrivare alla prima richiesta.",
    "Orca bots with no save reminder at the end of a turn: {bots}.":
        "Bot di Orca senza promemoria di salvataggio a fine turno: {bots}.",
    "Run 'nexgen sync'; for an agent that has no such hook, ask the bot to save before you close.":
        "Lancia 'nexgen sync'; per un agente che non ha quel gancio, chiedi al bot di salvare prima di chiudere.",
    "    log: kept by {cli} itself, session {session}":
        "    registro: tenuto da {cli}, sessione {session}",
    "opencode: no SessionStart hook in this CLI; compaction and the end of a turn are wired for save reminders.":
        "opencode: questa CLI non ha un gancio SessionStart; per i promemoria di salvataggio sono collegati il "
        "riassunto e la fine del turno.",
    "Could not compare the Vault's AGENTS.md with the rules this engine ships.": "Non riesco a confrontare l'AGENTS.md del Vault con le regole che il motore spedisce.",
    "The Vault's AGENTS.md has every rule this engine ships.": "L'AGENTS.md del Vault ha tutte le regole che il motore spedisce.",
    "{count} rule(s) this engine ships are missing from your Vault's AGENTS.md, which keeps its own copy: {rules}": "{count} regole che il motore spedisce mancano nell'AGENTS.md del tuo Vault, che tiene una copia propria: {rules}",
    "the Vault cannot reach {remote}: {error}": "il Vault non raggiunge {remote}: {error}",
    "the Vault cannot be compared with {remote}: {error}": "il Vault non si può confrontare con {remote}: {error}",
    "the Vault has {ahead} commit(s) of its own and {remote} has {behind} it lacks: run 'nexgen vault push' first": "il Vault ha {ahead} commit propri e {remote} ne ha {behind} che mancano: lancia prima 'nexgen vault push'",
    "Nothing was installed: {problem}. Then run 'nexgen update' again.": "Non è stato installato niente: {problem}. Poi rilancia 'nexgen update'.",
    "Take the engine's new core and keep your own file beside it: {command}  Then put your own lines from AGENTS.before-core.md back into AGENTS.md and run nexgen doctor. The engine never rewrites your file.": "Prendi il nuovo nucleo del motore e tieni il tuo file accanto: {command}  Poi rimetti in AGENTS.md le tue righe da AGENTS.before-core.md e lancia nexgen doctor. Il motore non riscrive mai il tuo file.",
    "MCP manifest missing, could not check the tokens.": "Manifest MCP assente, non è stato possibile verificare i token.",
    "Tokens required by active MCP HTTP servers are missing from the environment: {tokens}": "Token richiesti dai server HTTP MCP attivi assenti dall'ambiente: {tokens}",
    "Set the missing env vars (see 99-SECRETS / environment.d) and rerun nexgen sync.": "Imposta le variabili d'ambiente mancanti (vedi 99-SECRETS / environment.d) e riesegui nexgen sync.",
    "All tokens for active MCP HTTP servers are present in the environment": "Tutti i token dei server HTTP MCP attivi sono presenti nell'ambiente",

    # --- checks/skill_checks.py ---
    "The skills manifest '{manifest_path}' does not exist.": "Il manifest delle skill '{manifest_path}' non esiste.",
    "Create or restore skills.manifest.yaml from the templates.": "Crea o ripristina skills.manifest.yaml dai template.",
    "Skills manifest valid with {count} skills declared": "Manifest skill valido con {count} skill dichiarate",
    "The skills manifest contains errors: {error}": "Il manifest delle skill contiene errori: {error}",
    "Fix the syntax of skills.manifest.yaml.": "Correggi la sintassi di skills.manifest.yaml.",
    "The skill catalog (~/.agents/skills/INDEX.md) is not present.": "Il catalogo delle skill (~/.agents/skills/INDEX.md) non è presente.",
    "Run 'nexgen sync' to materialize the skills and regenerate the index.": "Esegui 'nexgen sync' per materializzare le skill e rigenerare l'indice.",
    "Skill catalog present and aligned": "Catalogo delle skill presente e allineato",
    "Skill library entry/entries with a broken or self-referential symlink: {entries}.": "Voce/i della libreria skill con symlink rotto o auto-referenziale: {entries}.",
    "Run 'nexgen sync' to regenerate the library; remove the entries manually if they stay broken.": "Esegui 'nexgen sync' per rigenerare la libreria; se restano rotte, rimuovi le voci a mano.",
    "No broken symlinks in the skill library": "Nessun symlink rotto nella libreria skill",
    "Skill views that no longer hold the bytes of their library entry: {views}.": "Viste delle skill che non contengono più i byte della loro voce in libreria: {views}.",
    "Run 'nexgen sync': it rewrites the view from the library, and a copy with an edit of yours is set aside with a backup first.": "Esegui 'nexgen sync': riscrive la vista dalla libreria, e una copia con una tua modifica viene prima messa da parte con un backup.",
    "Every skill view holds the bytes of its library entry": "Ogni vista delle skill contiene i byte della sua voce in libreria",
    "Skills materialized but not declared in the manifest: {skills}.": "Skill materializzate ma non dichiarate nel manifest: {skills}.",
    "Adopt the useful skills by adding them to skills.manifest.yaml, or remove them manually from the library (the sync won't delete them on its own).": "Adotta le skill utili aggiungendole a skills.manifest.yaml, oppure rimuovile a mano dalla libreria (il sync non le cancella da solo).",
    "No out-of-manifest skills to reconcile": "Nessuna skill fuori manifest da riconciliare",
    "Skills declared in the manifest but not materialized: {skills}.": "Skill dichiarate nel manifest ma non materializzate: {skills}.",
    "Run 'nexgen sync' to materialize them.": "Esegui 'nexgen sync' per materializzarle.",
    "All skills declared in the manifest are materialized": "Tutte le skill dichiarate nel manifest sono materializzate",
    "No engine starter commands declared in the manifest": "Nessun comando starter del motore dichiarato nel manifest",
    "Engine starter command(s) not materialized as an active view: {commands}.": "Comando/i starter del motore non materializzati come vista attiva: {commands}.",
    "Run 'nexgen sync' to regenerate the views.": "Esegui 'nexgen sync' per rigenerare le viste.",
    "All engine starter commands are materialized as an active view": "Tutti i comandi starter del motore sono materializzati come vista attiva",
    "{count} problem(s) in the skills manifest.": "{count} problema/i nel manifest delle skill.",
    "Fix the entries listed: {entries}": "Correggi le voci indicate: {entries}",
    "Skills manifest is semantically valid": "Manifest delle skill semanticamente valido",

    # --- stack/runner.py ---
    "Missing stack description for '{stack}': {cfile}": "Manca la descrizione dello stack '{stack}': {cfile}",
    "Unknown service '{name}'. Available ones are: {known}": "Servizio '{name}' sconosciuto. Quelli disponibili sono: {known}",
    "Generated {count} missing secrets ({names})": "Generati {count} segreti mancanti ({names})",
    "'{name}' did not start: {detail}": "'{name}' non è partito: {detail}",
    "no detail": "nessun dettaglio",
    "{name}: did not stop ({detail})": "{name}: non si è fermato ({detail})",
    "Unknown service '{name}'.": "Servizio '{name}' sconosciuto.",

    # --- tools/now.py ---
    "Deterministic current date/time source for agents": "Sorgente deterministica di data/ora corrente per gli assistenti",
    "Output in JSON": "Output in JSON",
    "Output human-readable": "Output leggibile da un umano",
    "Output for shell eval": "Output per shell eval",

    # --- tools/vault_map.py ---
    "deterministic structural map of a Markdown vault (read-only)": "mappa strutturale deterministica di un vault Markdown (sola lettura)",
    "vault root directory": "cartella radice del vault",
    "full machine-readable output": "output completo leggibile da una macchina",
    "one summary line + broken list; always exit 0": "una riga di riepilogo + l'elenco dei link rotti; esce sempre con 0",
    "hubs to show in the human report": "hub da mostrare nel referto leggibile da un umano",
    "nexgen vault map: not a directory: {vault}": "nexgen vault map: non è una cartella: {vault}",
    "nexgen vault map: {notes} notes, {links} links": "nexgen vault map: {notes} note, {links} collegamenti",
    "broken links ({count}):": "collegamenti rotti ({count}):",
    "  (probably moved to: {hint})": "  (probabilmente spostato in: {hint})",
    "orphan notes ({count}):": "note orfane ({count}):",
    "top hubs (inbound):": "hub principali (in entrata):",
    "dead links inside archived notes (frozen history, low priority): {count}": "collegamenti morti dentro note archiviate (storia congelata, bassa priorità): {count}",
    "valid-but-excluded targets (e.g. 99-SECRETS, assets): {count}": "destinazioni valide ma escluse (es. 99-SECRETS, allegati): {count}",

    # --- tools/open_folder.py ---
    "Error: an absolute path to an existing folder is required.": "Errore: serve un percorso assoluto di una cartella esistente.",
    "Error: the folder does not exist.": "Errore: la cartella non esiste.",
    "Error: the path does not point to a folder.": "Errore: il percorso non indica una cartella.",
    "Error opening folder on Windows: {error}": "Errore nell'apertura della cartella su Windows: {error}",
    "Error opening folder on macOS: {error}": "Errore nell'apertura della cartella su macOS: {error}",
    "Error: could not find a command to open the file manager (gio or xdg-open).": "Errore: non trovo un comando per aprire il file manager (gio o xdg-open).",
    "Error opening folder: {error}": "Errore nell'apertura della cartella: {error}",
    "Folder opened: {resolved}": "Cartella aperta: {resolved}",
    "Usage: nexgen tool open <absolute-folder-path>\n\nOpens a local folder in the default file manager.": "Uso: nexgen tool open <percorso-assoluto-cartella>\n\nApre una cartella locale nel file manager predefinito.",

    # --- vault/gate.py ---
    "nexgen vault groom: the vault's working tree is not clean ({repo}) -- commit or stash them first. Aborting: the temp-clone gate needs a clean HEAD to clone from, zero writes made.": "nexgen vault groom: l'albero di lavoro del vault non è pulito ({repo}) -- fai prima il commit o lo stash. Interrompo: il cancello del clone temporaneo ha bisogno di un HEAD pulito da cui clonare, zero scritture effettuate.",
    "nexgen vault groom: plan record changed after approval (expected {expected}, got {current}) -- aborting, zero writes. Re-run and re-approve.": "nexgen vault groom: il piano registrato è cambiato dopo l'approvazione (atteso {expected}, trovato {current}) -- interrompo, zero scritture. Riesegui e riapprova.",
    " Proposed tranche (sha256 {short_hash}...) -- read it before confirming": " Tranche proposta (sha256 {short_hash}...) -- leggila prima di confermare",
    "Type exactly 'yes' to execute THIS tranche as-is.": "Digita esattamente 'yes' per eseguire QUESTA tranche così com'è.",
    "Any other answer cancels: no changes to the vault.": "Qualunque altra risposta annulla: nessuna modifica al vault.",
    "Proceed? > ": "Procedo? > ",

    # --- vault/groom.py ---
    (
        "usage: nexgen vault groom [preview|apply]\n"
        "\n"
        "  (default / preview)  read-only: proposes one grooming tranche and stops.\n"
        "                        Never prompts, never writes -- always safe to run.\n"
        "  apply                 the guarded flow: propose (read-only), show you the\n"
        "                        tranche, require a typed 'yes', then execute exactly\n"
        "                        that tranche inside a throwaway clone with no\n"
        "                        remote, and promote it into the real vault only if\n"
        "                        the audit afterward is clean.\n"
        "\n"
        "Environment:\n"
        "  GROOM_RUNNER       claude|codex|agy (default: claude)\n"
        "  GROOM_MODEL        model name passed to the runner (default: claude-sonnet-5)\n"
        "  GROOM_NOPUSH=1     after a clean apply, keep the promoted commits local\n"
        "                     (skip the auto-publish step)\n"
        "  GROOM_LOG          override the preview/propose-pass log path\n"
        "  GROOM_STATE_DIR    where clones and audit records land\n"
        "                     (default: ~/.local/state/vault-groom)\n"
        "  AGENT_VAULT_DATA / KNOWLEDGE_VAULT_PATH   where the vault lives\n"
    ): (
        "uso: nexgen vault groom [preview|apply]\n"
        "\n"
        "  (predefinito / preview)  sola lettura: propone una tranche di pulizia e si ferma.\n"
        "                        Non chiede mai conferma, non scrive mai -- sempre sicuro da eseguire.\n"
        "  apply                 il flusso guardato: propone (sola lettura), ti mostra la\n"
        "                        tranche, richiede di digitare 'yes', poi esegue esattamente\n"
        "                        quella tranche dentro un clone usa-e-getta senza\n"
        "                        remoto, e la promuove nel vault reale solo se\n"
        "                        l'audit successivo è pulito.\n"
        "\n"
        "Ambiente:\n"
        "  GROOM_RUNNER       claude|codex|agy (default: claude)\n"
        "  GROOM_MODEL        nome del modello passato al runner (default: claude-sonnet-5)\n"
        "  GROOM_NOPUSH=1     dopo un apply pulito, tiene i commit promossi in locale\n"
        "                     (salta il passaggio di pubblicazione automatica)\n"
        "  GROOM_LOG          sovrascrive il percorso di log della passata preview/propose\n"
        "  GROOM_STATE_DIR    dove finiscono i cloni e i referti di audit\n"
        "                     (default: ~/.local/state/vault-groom)\n"
        "  AGENT_VAULT_DATA / KNOWLEDGE_VAULT_PATH   dove si trova il vault\n"
    ),
    "log: {log_path}": "log: {log_path}",
    "audit record: {record_path}": "referto di audit: {record_path}",
    "nexgen vault groom: vault = {vault}": "nexgen vault groom: vault = {vault}",
    "nexgen vault groom: empty proposal, nothing to review -- aborting.": "nexgen vault groom: proposta vuota, niente da revisionare -- interrompo.",
    "nexgen vault groom: cancelled, no changes to the vault.": "nexgen vault groom: annullato, nessuna modifica al vault.",
    "nexgen vault groom: unknown mode '{mode}'\n\n{usage}": "nexgen vault groom: modalità sconosciuta '{mode}'\n\n{usage}",
    "nexgen vault groom: the vault does not exist or is not a folder: {vault}": "nexgen vault groom: il vault non esiste o non è una cartella: {vault}",
    "nexgen vault groom: could not prepare the temp clone: {error}": "nexgen vault groom: non riesco a preparare il clone temporaneo: {error}",

    # --- vault/audit_cli.py ---
    "the REAL vault -- never touched until promotion": "il vault REALE -- mai toccato fino alla promozione",
    "the temp-clone gate's working dir": "la cartella di lavoro del cancello del clone temporaneo",
    "the real vault's HEAD before the clone was made": "l'HEAD del vault reale prima di creare il clone",
    "exit code of the write-pass runner CLI -- non-zero blocks promotion unconditionally": "codice di uscita della CLI del write pass -- diverso da zero blocca sempre la promozione",
    "attempt agent_sync.py publish after a successful promotion; omit to never push this run": "tenta 'agent_sync.py publish' dopo una promozione riuscita; ometti per non pubblicare mai in questa esecuzione",
    "directory containing agent_sync.py (required together with --push-if-clean)": "cartella che contiene agent_sync.py (richiesta insieme a --push-if-clean)",

    # --- Passaggio dalla versione precedente -------------------------------
    "No engine version recorded here yet; this machine has not completed a cycle with a version that records one.":
        "Nessuna versione del motore registrata qui: questa macchina non ha ancora completato un ciclo con una versione che la registri.",
    "It gets recorded on the first completed cycle.":
        "Viene registrata al primo ciclo completato.",
    "Last completed cycle: engine {version}":
        "Ultimo ciclo completato: motore {version}",
    "The last completed cycle ran engine {recorded}, this one is {current}.":
        "L'ultimo ciclo completato ha girato col motore {recorded}, questo è il {current}.",
    "Normal right after an update; it lines up on the next cycle.":
        "Normale subito dopo un aggiornamento: si allinea al ciclo successivo.",

    # --- Primo avvio: l'installazione che arriva fino in fondo ---------------
    "Three questions": "Tre domande",
    "Setting it up": "Preparazione",
    "Where you are": "A che punto sei",
    "Ready.": "Pronto.",
    "Nothing else is required.": "Non serve altro.",
    "Profile filled in: {fields}": "Profilo compilato: {fields}",
    "Profile already filled in: left untouched.":
        "Profilo già compilato: lasciato com'è.",
    "{file} is not in this vault: nothing to fill in.":
        "{file} non c'è in questo vault: niente da compilare.",
    "none detected yet": "nessuna rilevata per ora",
    "Authoritative remote set to '{remote}'.":
        "Remoto autoritativo impostato su '{remote}'.",
    "Only 'authoritative_remote' can be set from the command line; mirrors are edited in remotes.yaml.":
        "Solo 'authoritative_remote' si imposta da riga di comando; i mirror si modificano in remotes.yaml.",
    "Could not write {path}: {error}":
        "Impossibile scrivere {path}: {error}",
    "Remotes already declared: left untouched.":
        "Remoti già dichiarati: lasciati com'erano.",
    "Skill manifest seeded from the example; it is yours to edit.":
        "Manifest delle skill creato dall'esempio: da qui in poi è tuo.",
    "Skill manifest already there: left untouched.":
        "Manifest delle skill già presente: lasciato com'era.",
    "No example skill manifest in this vault.":
        "In questo vault non c'è un manifest delle skill d'esempio.",
    "Machine aligned.": "Macchina allineata.",
    "Alignment did not finish: {detail}":
        "L'allineamento non è arrivato in fondo: {detail}",
    "Alignment could not be run: {error}":
        "Non è stato possibile eseguire l'allineamento: {error}",
    "no reason given": "senza spiegazione",
    "The check itself could not run: {error}":
        "Il controllo stesso non è potuto partire: {error}",
    "Installed. {count} thing(s) still need attention:":
        "Installato. {count} cosa/e richiedono ancora attenzione:",
    "Installed. {count} thing(s) are left for you:":
        "Installato. {count} cosa/e da fare:",
    "Everything else is in place.":
        "Il resto è a posto.",
    "...and {more} more: run 'nexgen doctor'.":
        "...e altre {more}: esegui 'nexgen doctor'.",
    "From now on: 'nexgen doctor' tells you if anything is wrong, and 'nexgen update' brings in a new version.":
        "Da adesso: 'nexgen doctor' ti dice se qualcosa non va, e 'nexgen update' porta una versione nuova.",
    "Want the guided path too, to bring your own documents in? Open INIT.md.":
        "Vuoi anche il percorso guidato, per portare dentro i tuoi documenti? Apri INIT.md.",
    "Everything required is in place. Run the installer without --check.":
        "C'è tutto quello che serve. Esegui l'installer senza --check.",
    "One question": "Una domanda",
    "Do you also use other computers, or a phone, with the same assistants?":
        "Usi anche altri computer, o un telefono, con gli stessi assistenti?",
    "Ask nothing: use the default answer to every question":
        "Non chiede niente: usa la risposta predefinita a ogni domanda",
    "Print what was done and what is left as one JSON object (asks nothing)":
        "Stampa cosa è stato fatto e cosa resta, come un solo oggetto JSON (non chiede niente)",
    "Ask the detailed questions: how many assistants, machines, where the services live":
        "Fa le domande di dettaglio: quanti assistenti, quante macchine, dove vivono i servizi",
    "Same as --yes: single machine, no questions, no secrets, no remote required":
        "Come --yes: una sola macchina, nessuna domanda, nessun segreto, nessun remoto",
    "Next: 'nexgen orca plan' lists what sets Orca up here. Then write to your bot.":
        "Adesso: 'nexgen orca plan' elenca cosa prepara Orca qui. Poi scrivi al tuo bot.",
    "Install Claude Code, Codex, OpenCode or Antigravity, then run 'nexgen sync'.":
        "Installa Claude Code, Codex, OpenCode o Antigravity, poi lancia 'nexgen sync'.",
    "Lists what is still wrong and the command that fixes each thing.":
        "Elenca cosa non va ancora e il comando che sistema ogni cosa.",
    "The Claude Desktop app holds connectors the engine does not manage yet: look, then add them.":
        "L'app Claude Desktop ha connettori che il motore non gestisce ancora: guardali, poi aggiungili.",
    "On each other computer: install the engine, then run this command.":
        "Su ogni altro computer: installa il motore, poi lancia questo comando.",
    "Lists the steps that set Orca up here: the bot, the panel, the team.":
        "Elenca i passi che preparano Orca qui: il bot, il pannello, la squadra.",
    "Write to your bot in Orca. It runs the rest.":
        "Scrivi al tuo bot in Orca. Fa lui il resto.",
    "Uses the default answer to every question.":
        "Usa la risposta predefinita a ogni domanda.",
    "no assistant found yet": "nessun assistente ancora presente",
    "install Claude Code, Codex, OpenCode or Antigravity when you want one: the engine will configure it on its own from then on":
        "installa Claude Code, Codex, OpenCode o Antigravity quando ne vorrai uno: da lì in poi il motore lo configura da sé",
    "Nothing to do if you did not mean to run it. To run the connectors on this machine: 'nexgen stack up'.":
        "Niente da fare, se non volevi avviarlo. Per far girare i connettori su questa macchina: 'nexgen stack up'.",
    "→ {action}": "→ {action}",

    "Setup recorded in the vault's history.":
        "Configurazione registrata nella storia del vault.",
    "Nothing to record.": "Niente da registrare.",
    "Could not stage the setup files.":
        "Non è stato possibile preparare i file di configurazione.",
    "Setup could not be recorded: {detail}":
        "Non è stato possibile registrare la configurazione: {detail}",
    " No remote is set up yet, so it stays local for now; 'nexgen config authoritative_remote <name>' names one later.":
        " Non c'è ancora nessun remoto configurato, quindi per ora resta locale; "
        "'nexgen config authoritative_remote <nome>' lo imposterà più avanti.",
    "The alignment stopped first: {reason}":
        "L'allineamento si è fermato prima: {reason}",
    "Run 'nexgen doctor' for the whole list; most of it clears with 'nexgen sync'.":
        "Esegui 'nexgen doctor' per l'elenco completo; quasi tutto si risolve con 'nexgen sync'.",

    # --- Errori parlanti (bug-hunt finale pre-2.3.4) -------------------------
    "Unexpected error: {error}":
        "Errore inatteso: {error}",
    "Run 'nexgen doctor' to check the machine, and retry.":
        "Esegui 'nexgen doctor' per controllare la macchina e riprova.",
    (
        "Could not acquire lock '{lock_path}' after {timeout:.1f}s "
        "(another sync is still running). Wait a minute and retry; "
        "if it keeps happening, look for a stuck 'nexgen sync' process."
    ):
        (
            "Non riesco a prendere il lock '{lock_path}' dopo {timeout:.1f}s "
            "(un altro sync è ancora in corso). Aspetta un minuto e riprova; "
            "se continua, cerca un processo 'nexgen sync' bloccato."
        ),
    "Refusing to delete '{branch}': only quarantine/* branches can be deleted with this command.":
        "Mi rifiuto di cancellare '{branch}': con questo comando puoi cancellare solo branch quarantine/*.",
    "Deleted quarantine branch {branch}":
        "Branch di quarantena {branch} cancellato",
    "Error deleting branch {branch}: {error}":
        "Errore cancellando il branch {branch}: {error}",
    "Error getting diff for {branch}: {error}":
        "Errore leggendo il diff di {branch}: {error}",
    "No quarantine branches in the Vault.":
        "Nessun branch di quarantena nel Vault.",
    "Quarantine branches ({count}):":
        "Branch di quarantena ({count}):",

    # --- Secondo giro: sync/guard production grade ---------------------------
    "Refusing to quarantine: HEAD is on '{found}', not '{expected}'":
        "Mi rifiuto di mettere in quarantena: sei su '{found}', non su '{expected}'",
    (
        "Work preserved on {q_branch}, but could not switch back to {branch}: {error}. "
        "No reset was performed; switch back by hand and retry."
    ):
        (
            "Lavoro al sicuro su {q_branch}, ma non riesco a tornare su {branch}: {error}. "
            "Nessun reset eseguito; torna indietro a mano e riprova."
        ),
    (
        "{remote} unreachable or without branch {branch}: the commit stays local, publish it later with 'nexgen vault push'"
    ):
        (
            "{remote} non raggiungibile o senza branch {branch}: il commit resta qui, "
            "ripubblicalo più tardi con 'nexgen vault push'"
        ),
    "Could not resolve {remote}/{branch} for publishing":
        "Non riesco a risolvere {remote}/{branch} per pubblicare",
    (
        "Rebase succeeded but restoring the stashed changes failed: resolve the conflict, then push with 'nexgen vault push'. "
        "Nothing was pushed; the work is in 'git stash list'."
    ):
        (
            "Rebase riuscito ma non riesco a ripristinare le modifiche accantonate: risolvi il conflitto, "
            "poi pusha con 'nexgen vault push'. Non ho pushato niente; il lavoro è in 'git stash list'."
        ),
    (
        "Rebase failed and could not be aborted cleanly: resolve the state by hand "
        "('git rebase --abort', 'git stash list'), then retry. Nothing was pushed."
    ):
        (
            "Rebase fallito e non riesco ad abortirlo in modo pulito: sistema lo stato a mano "
            "('git rebase --abort', 'git stash list'), poi riprova. Non ho pushato niente."
        ),
    (
        "Rebase aborted and stashed changes could not be restored: resolve the conflict, "
        "then push with 'nexgen vault push'. Nothing was pushed; the work is in 'git stash list'."
    ):
        (
            "Rebase abortito ma non riesco a ripristinare le modifiche accantonate: risolvi il conflitto, "
            "poi pusha con 'nexgen vault push'. Non ho pushato niente; il lavoro è in 'git stash list'."
        ),
    "a git cherry-pick is in progress in the vault: resolve it before continuing":
        "c'è un cherry-pick a metà nel Vault: sistemalo prima di continuare",
    "a git revert is in progress in the vault: resolve it before continuing":
        "c'è un revert a metà nel Vault: sistemalo prima di continuare",
    "mirror {mirror} not updated ({error}); primary is safe, retry the mirror later":
        "mirror {mirror} non aggiornato ({error}); il primario è a posto, riprova il mirror più tardi",
    (
        "{count} new infra files never committed ({files}): stage and publish them, or they stay local-only."
    ):
        (
            "{count} file infra nuovi mai committati ({files}): mettili in stage e pubblicali, "
            "o restano solo qui."
        ),
    "Stage the new infra files with nexgen vault push.":
        "Metti in stage i nuovi file infra con nexgen vault push.",
    (
        "New infra files never committed ({count}): stage them with nexgen vault push, or they stay local-only."
    ):
        (
            "File infra nuovi mai committati ({count}): mettili in stage con nexgen vault push, "
            "o restano solo qui."
        ),
    "Could not prepare the lock directory '{path}' ({error}).":
        "Non riesco a preparare la cartella del lock '{path}' ({error}).",
    (
        "MCP rendering failed after skills were synced ({error}): fix the CLI config and re-run"
    ):
        (
            "Render MCP fallito dopo aver sincronizzato le skill ({error}): sistema la config del CLI e rilancia"
        ),
    "MCP render failed for: {clis}":
        "Render MCP fallito per: {clis}",
    "Pull completed (derived files not regenerated: run apply next)":
        "Pull completato (file derivati non rigenerati: ora lancia apply)",
    "Alignment completed with warnings (see actions above)":
        "Allineamento completato con avvisi (vedi sopra)",
    "instruction pointer {path} left untouched: safety backup failed ({error})":
        "Puntatore istruzioni {path} lasciato com'è: backup di sicurezza fallito ({error})",
    "opencode dead 'instructions' entries left untouched: safety backup failed ({error})":
        "Voci 'instructions' obsolete di opencode lasciate com'erano: backup di sicurezza fallito ({error})",
    "instruction pointer {path} not aligned ({error})":
        "Puntatore istruzioni {path} non allineato ({error})",
    "Startup self-alignment reported no success and no error; verify with `nexgen doctor`":
        "L'auto-allineamento all'avvio non ha detto né sì né no; verifica con `nexgen doctor`",
    "local-model: adapter not relinked ({error})":
        "local-model: adapter non ricollegato ({error})",
    "Infra auto-commit failed; the Git inspection below decides whether the cycle can proceed":
        "Auto-commit infra fallito; l'ispezione Git qui sotto decide se il ciclo può andare avanti",
    "The remotes file {path} is unreadable ({error}); pushes would silently fall back to 'origin'.":
        "Il file remotes {path} non si legge ({error}); i push ricadrebbero su 'origin' in silenzio.",
    "The remotes file {path} does not contain a map; pushes would silently fall back to 'origin'.":
        "Il file remotes {path} non contiene una mappa; i push ricadrebbero su 'origin' in silenzio.",
    "Fix the YAML syntax of remotes.yaml.":
        "Sistema la sintassi YAML di remotes.yaml.",
    "Fix the structure of remotes.yaml (authoritative_remote, mirrors).":
        "Sistema la struttura di remotes.yaml (authoritative_remote, mirrors).",
    "Remotes declaration readable":
        "Dichiarazione remotes leggibile",
    "(last cycle completed with {count} warnings)":
        "(ultimo ciclo completato con {count} avvisi)",
    "the installer for '{name}' ran but left no new copy to claim: keeping the previous version":
        "l'installer di '{name}' è andato ma non ha lasciato copie nuove da prendere: tengo la versione precedente",
    "Third-party skills materialized at an older pin than the manifest: {skills}.":
        "Skill terze materializzate a un pin più vecchio del manifest: {skills}.",
    "Run 'nexgen sync' to fetch the declared pins.":
        "Lancia 'nexgen sync' per scaricare i pin dichiarati.",
    "Third-party skills with no recorded pin (freshness unknown until the next sync): {skills}.":
        "Skill terze senza pin registrato (freschezza ignota fino al prossimo sync): {skills}.",
    "Run 'nexgen sync' once to record the materialized pins.":
        "Lancia una volta 'nexgen sync' per registrare i pin materializzati.",
    "All pinned third-party skills match the manifest":
        "Tutte le skill terze pinnate corrispondono al manifest",
    "Skill '{name}' removed with its library entry for {target}":
        "Skill '{name}' rimossa insieme alla sua entry di libreria per {target}",
    "the 'servers:' block is flow-style with entries; expand it to block style by hand, then rerun.":
        "il blocco 'servers:' è flow-style con entry; espandilo a block style a mano e rilancia.",
    "No drift in the probed domains (see 'not checked here' below for the rest).":
        "Nessun drift nei domini sondati (vedi 'non controllato qui' sotto per il resto).",
    (
        "MCP reachability, upstream versions and secrets drift: doctor-only, "
        "they need the network or live credentials a plan never touches."
    ):
        (
            "Raggiungibilità MCP, versioni upstream e drift segreti: solo doctor, "
            "servono rete o credenziali live che un plan non tocca mai."
        ),

    # --- Agent lanes: un solo workflow per gli agenti -----------------------
    "Engine checkout on '{branch}', clean and aligned":
        "Checkout del motore su '{branch}', pulito e allineato",
    "{count} uncommitted files":
        "{count} file non committati",

    # --- Fondamenta: path/file/config blindati --------------------------------
    "Refusing to overwrite unreadable file {path}: {exc}":
        "Mi rifiuto di sovrascrivere il file illeggibile {path}: {exc}",
    'Could not open lock {path}: {error}':
        'Impossibile aprire il lock {path}: {error}',
    'Cannot verify the existing skill library: {path}':
        'Impossibile verificare la libreria skill esistente: {path}',
    'Could not check the engine lane: missing ref {ref}':
        'Impossibile verificare la corsia del motore: manca il riferimento {ref}.',
    "Fetch the engine repository's remote branches and run doctor again.":
        'Scarica i riferimenti remoti del repository del motore e riesegui doctor.',
    'Lock timeout must be finite.':
        'Il timeout del lock deve essere un numero finito.',

    # --- Falla traballanti: scheduler/moduli/runtime/monitor ------------------
    "unclosed template block: missing '{{ end }}'":
        "Blocco template non chiuso: manca '{{ end }}'",
    "Guard starting up (last cycle {minutes:.0f} minutes ago, machine just started)":
        "Guardia in avvio (ultimo ciclo {minutes:.0f} minuti fa, macchina appena partita)",
    "systemd: neither ~/.local/bin/agent-sync nor ~/.local/bin/nexgen exists yet; timer not armed (will be retried on a future run once a shim is created)":
        "systemd: non c'è ancora né ~/.local/bin/agent-sync né ~/.local/bin/nexgen; timer non armato (si riprova al prossimo giro quando c'è uno shim)",
    "systemd: systemctl not found — files written but the timers are NOT enabled":
        "systemd: systemctl non trovato — file scritti ma i timer NON sono attivi",
    "Cannot read skill version record at {path} ({error}).":
        "Impossibile leggere il registro delle versioni skill in {path} ({error}).",
    "Skill '{name}' pin could not be recorded ({error}); update is incomplete.":
        "La versione della skill '{name}' non è stata salvata ({error}); aggiornamento incompleto.",
    "Cannot verify the recorded pin for skill '{name}' ({error}).":
        "Impossibile verificare la versione salvata della skill '{name}' ({error}).",
    "The skill version record cannot be read or is invalid.":
        "Il registro delle versioni skill è illeggibile o non valido.",
    "Inspect and repair installed-skill-versions.json before syncing skills.":
        "Controlla e correggi installed-skill-versions.json prima del sync delle skill.",
    "Engine development belongs on developer (current branch: {branch}).": "Lo sviluppo dell'Engine va su developer (ramo attuale: {branch}).",
    "Move the work to developer and run the engine test gate.": "Porta il lavoro su developer ed esegui il gate dei test dell'Engine.",
    "Engine installed from releases on 'main'; the maintainer lane does not apply.": "Engine installato dalle release su 'main'; la corsia del manutentore non si applica qui.",
    "Engine checkout on developer; development commits and local edits are allowed.": "Checkout dell'Engine su developer; commit di sviluppo e modifiche locali sono consentiti.",
    "Engine branch check failed: {detail}": "Controllo del ramo Engine fallito: {detail}",
    'settings outside the server list':
        "impostazioni fuori dall'elenco dei server",
    'Some CLI configurations no longer match what the manifest would write: {parts}':
        'Alcune configurazioni delle CLI non coincidono più con quello che il manifest scriverebbe: {parts}',
    "Run 'nexgen sync' to regenerate them (the guard cycle does it on its own too).":
        "Esegui 'nexgen sync' per rigenerarle (lo fa da solo anche il ciclo di guardia).",
    'Could not compare these CLI configurations with the manifest: {parts}':
        'Impossibile confrontare queste configurazioni delle CLI con il manifest: {parts}',
    'Every CLI configuration matches what the manifest would write':
        'Ogni configurazione delle CLI coincide con quello che il manifest scriverebbe',
    'Some MCP servers point at a program that is not installed here: {parts}':
        'Alcuni server MCP puntano a un programma non installato su questa macchina: {parts}',
    'Install the missing program, or disable the server in the manifest on this machine.':
        'Installa il programma mancante, oppure disattiva il server nel manifest su questa macchina.',
    'Every stdio MCP server has a program to start':
        'Ogni server MCP locale ha un programma da avviare',
    "Refusing to publish: {remote} is the engine's public repository ({url}), and the vault is private. The commit stays local; point the remote at your own private repository.":
        "Pubblicazione rifiutata: {remote} è il repository pubblico dell'engine ({url}) e il vault è privato. Il commit resta locale; punta il remote al tuo repository privato.",
    "No remote of the Vault points at the engine's public repository":
        "Nessun remote del Vault punta al repository pubblico dell'engine",
    "The Vault has a remote that is the engine's public repository: {remotes}":
        "Il Vault ha un remote che è il repository pubblico dell'engine: {remotes}",
    "Point it at your own private repository ('git remote set-url <name> <url>') or remove it ('git remote remove <name>'). Publishing is refused until then.":
        "Puntalo al tuo repository privato ('git remote set-url <nome> <url>') oppure toglilo ('git remote remove <nome>'). Fino ad allora la pubblicazione è rifiutata.",
    "Update channel only: {remotes} serve the engine updates and never receive your notes, which go to {auth}.":
        "Solo canale degli aggiornamenti: {remotes} serve per gli update del motore e non riceve mai le tue note, che vanno su {auth}.",
    "Make {name} fetch-only once: 'git remote set-url --push {name} DISABLED'. Your notes already go to {auth}.":
        "Rendi {name} di sola lettura una volta sola: 'git remote set-url --push {name} DISABLED'. Le tue note vanno già su {auth}.",
    "Bare 'git push' would publish to {name}: run 'git remote set-url --push {name} DISABLED' once to keep it fetch-only.":
        "Un 'git push' senza argomenti pubblicherebbe su {name}: dai una volta sola 'git remote set-url --push {name} DISABLED' per tenerlo di sola lettura.",
    'Scheduled-task state is checked on Linux/systemd only; not checked here.':
        'Lo stato delle attività pianificate si controlla solo su Linux/systemd; qui non è stato controllato.',
    'systemd is not available here (or host changes are disabled): the timers were not checked.':
        'systemd non è disponibile qui (o le modifiche alla macchina sono disattivate): i timer non sono stati controllati.',
    "The guard's timers are not running, so nothing tends this machine: {units}":
        'I timer della guardia non girano, quindi nessuno si occupa di questa macchina: {units}',
    "Run 'nexgen guard' once to write and enable them. On a machine with no login session, also: loginctl enable-linger $USER.":
        "Esegui 'nexgen guard' una volta per scriverli e attivarli. Su una macchina senza sessione di login anche: loginctl enable-linger $USER.",
    'The guard and heartbeat timers are enabled and running':
        'I timer della guardia e del battito sono attivi e in funzione',
    'No engine launchers found in {dir}; not checked.':
        "Nessun launcher dell'engine trovato in {dir}; non controllato.",
    'Some engine commands point at an engine that is no longer there: {commands}':
        "Alcuni comandi dell'engine puntano a un engine che non c'è più: {commands}",
    "Run 'nexgen init' from the engine you want to use: it rewrites every launcher.":
        "Esegui 'nexgen init' dall'engine che vuoi usare: riscrive tutti i launcher.",
    "Windows tasks and launchers are checked on Windows only.":
        "Attività e launcher di Windows si controllano solo su Windows.",
    "Old-form engine tasks or launchers, which can open a console window: {names}":
        "Attività o launcher dell'engine nella forma vecchia, che possono aprire una finestra di console: {names}",
    "Run 'nexgen sync': it rewrites them.": "Esegui 'nexgen sync': li riscrive.",
    "{name} (a second start at sign-in)": "{name} (un secondo avvio all'accesso)",
    "Engine tasks and launchers are in the current form.": "Attività e launcher dell'engine sono nella forma attuale.",
    'Every engine command points at an engine that exists ({count} checked)':
        "Ogni comando dell'engine punta a un engine che esiste ({count} controllati)",
    "The units' engine folder is checked on Linux/systemd only; not checked here.":
        "La cartella del motore nelle unità si controlla solo su Linux/systemd; qui non è stato controllato.",
    "No guard unit declares an engine folder here: nothing was checked.":
        "Nessuna unità della guardia dichiara la cartella del motore: non c'era niente da controllare.",
    "The guard units name an engine folder that no longer exists: {units}":
        "Le unità della guardia indicano una cartella del motore che non esiste più: {units}",
    "Run 'nexgen sync' again so the units are rewritten.":
        "Rilancia `nexgen sync` per riscrivere le unità.",
    'Copy {source} over {twin}, then commit it in the Vault.':
        'Copia {source} sopra {twin}, poi fai il commit nel Vault.',
    'The MCP manifest could not be read, so placement was not checked: {error}':
        'Il manifest MCP non si legge, quindi la disposizione non è stata controllata: {error}',
    'The MCP placement is incoherent: {problems}':
        'La disposizione degli MCP è incoerente: {problems}',
    "Run 'nexgen mcp plan' to see it per CLI, then fix the manifest.":
        "Esegui 'nexgen mcp plan' per vederla per CLI, poi correggi il manifest.",
    "Every CLI's gateway is mounted where servers are routed behind it":
        'Il gateway di ogni CLI è montato dove ci sono server instradati dietro di lui',
    'why':
        'perché',
    'needs {env}':
        'serve {env}',
    'Served by the gateway, per CLI:':
        'Serviti dal gateway, per CLI:',
    'Compared with how the gateway served before it knew its CLI:':
        'Rispetto a come serviva il gateway prima di sapere la sua CLI:',
    'no longer served: {names}':
        'non più serviti: {names}',
    'newly served: {names}':
        'ora serviti: {names}',
    'Incoherent:':
        'Incoerente:',
    'No MCP manifest at {path}':
        'Nessun manifest MCP in {path}',
    'no answer to {method} within {seconds:g}s':
        'nessuna risposta a {method} entro {seconds:g}s',
    'the process ended before answering {method}':
        'il processo è terminato prima di rispondere a {method}',
    'the gateway is not mounted in {cli}, but {names} are routed behind it':
        'il gateway non è montato in {cli}, ma {names} sono instradati dietro di lui',
    'the gateway does not offer {tools}':
        'il gateway non offre {tools}',
    'the gateway thinks it serves {other}, not {cli}':
        'il gateway crede di servire {other}, non {cli}',
    'the rendered gateway entry does not carry {var}={cli}':
        'la voce del gateway scritta non porta {var}={cli}',
    '{name} should be behind the gateway in {cli} and is not listed':
        '{name} dovrebbe stare dietro il gateway in {cli} e non è elencato',
    '{name} is served in {cli} but the plan does not route it there':
        '{name} è servito in {cli} ma il piano non lo instrada lì',
    'gateway served {count} server(s) in {seconds}s: {names}':
        'il gateway ha servito {count} server in {seconds}s: {names}',
    '--eager and --lazy contradict each other: pick one (lazy is the default)':
        '--eager e --lazy si contraddicono: scegline uno (lazy è il predefinito)',
    'a trial lasts between a moment and {max:g} hours, not {hours:g}':
        'una prova dura da un attimo a {max:g} ore, non {hours:g}',
    "'{name}' is already in the manifest: a trial would only shadow it":
        "'{name}' è già nel manifest: una prova lo coprirebbe soltanto",
    "{name} is on trial for {hours:g}h on this machine only: it is served by the gateway (no CLI config is touched, nothing syncs) and disappears by itself. Keep it with 'nexgen mcp promote {name}', end it with 'nexgen mcp drop {name}'.":
        "{name} è in prova per {hours:g}h solo su questa macchina: lo serve il gateway (nessuna config delle CLI viene toccata, niente si sincronizza) e sparisce da solo. Tienilo con 'nexgen mcp promote {name}', chiudilo con 'nexgen mcp drop {name}'.",
    'No MCP servers on trial.':
        'Nessun server MCP in prova.',
    '{left} left':
        '{left} rimasti',
    '{name}: trial ended.':
        '{name}: prova terminata.',
    '{name} is not on trial here.':
        '{name} non è in prova qui.',
    '{name} is not on trial here (it may have expired).':
        '{name} non è in prova qui (può essere scaduto).',
    'trial, {left} left, this machine only':
        'prova, {left} rimasti, solo questa macchina',
    'MCP trials that ran out were removed: {names}':
        'Prove MCP scadute e rimosse: {names}',
    'MCP trials could not be tidied: {error}':
        'Non è stato possibile ripulire le prove MCP: {error}',
    'No MCP servers on trial':
        'Nessun server MCP in prova',
    'MCP servers on trial on this machine, not synced: {names}':
        'Server MCP in prova su questa macchina, non sincronizzati: {names}',
    "Keep one with 'nexgen mcp promote <name>' or end it with 'nexgen mcp drop <name>'; they end by themselves anyway.":
        "Tienine uno con 'nexgen mcp promote <nome>' o chiudilo con 'nexgen mcp drop <nome>'; finiscono comunque da soli.",
    'needs {var} in the environment':
        "serve {var} nell'ambiente",
    '{tools} tools, about {tokens} tokens of definitions loaded up front':
        '{tools} strumenti, circa {tokens} token di definizioni caricati subito',
    '{tools} tools, ~{tokens} tokens, {seconds}s':
        '{tools} strumenti, ~{tokens} token, {seconds}s',
    # --- Cosa c'è installato (nexgen info) e l'aggiornamento dei pin -------------
    "core": "core",
    "yours": "tuo",
    "third-party": "di terzi",
    "direct": "diretto",
    "lazy": "lazy",
    "mixed": "misto",
    "off": "spento",
    "trial": "in prova",
    "CONNECTORS (MCP)": "CONNETTORI (MCP)",
    "THIRD-PARTY INSIDE MODULES": "COMPONENTI DI TERZI NEI MODULI",
    "SKILLS": "SKILL",
    "upstream {new} available (pinned {old})": "a monte c'è la {new} (tu hai la {old})",
    "held: {why}": "ferma: {why}",
    "read the changelog first": "prima leggi cosa è cambiato",
    "cleared, ready to raise": "controllata, si può alzare",
    "not pinned: runs whatever the registry serves today, and nothing watches it":
        "non è bloccato a una versione: parte con quella che c'è oggi nel registro, e nessuno la controlla",
    "{count} tools hidden": "{count} strumenti nascosti",
    "only {count} tools exposed": "solo {count} strumenti esposti",
    "not mounted anywhere: {why}": "non è montato da nessuna parte: {why}",
    "your Vault's copy differs from the engine's, and the copy is what runs":
        "la copia nel tuo Vault è diversa da quella del motore, e quella che gira è la tua copia",
    "declared but not materialized on this machine yet": "dichiarata ma non ancora installata su questa macchina",
    "could not read the installed connectors and skills": "non sono riuscito a leggere i connettori e le skill installati",
    "{count} more (yours, or core ones that follow the engine): nexgen info --all":
        "altre {count} (tue, o del motore che lo seguono): nexgen info --all",
    "a frozen copy in your Vault, identical to the engine's today: nexgen skills adopt":
        "una copia ferma nel tuo Vault, oggi uguale a quella del motore: nexgen skills adopt",
    "outside the manifest (kept, never deleted): {names}": "fuori dal manifest (tenute, mai cancellate): {names}",
    "Newer upstream versions exist for third-party items: {count} (checked {age} ago).":
        "Ci sono versioni più nuove per cose di terzi: {count} (controllato {age} fa).",
    "upstream {new} available (the engine's default image is {old}; the server running it may differ)":
        "a monte c'è la {new} (l'immagine predefinita del motore è la {old}; quella che gira sul server può essere diversa)",
    "its publisher withdrew support for this version: {why}":
        "chi lo pubblica ha smesso di supportare questa versione: {why}",
    "Support withdrawn by the publisher: {names}": "Supporto ritirato da chi li pubblica: {names}",
    "no CLI is in its targets": "nessuna CLI è tra quelle a cui è destinato",
    "switched off in the manifest": "spento nel manifest",
    "neither core nor switched on": "non è essenziale e non è acceso",
    "Third-party pins are current (checked {age} ago).": "Le versioni di terzi sono aggiornate (controllato {age} fa).",
    # --- nexgen thirdparty status: cosa si aggiorna da solo e cosa aspetta te ---------
    "nexgen thirdparty status  says, item by item, what updates by itself and what waits for you.":
        "nexgen thirdparty status  dice, voce per voce, cosa si aggiorna da sola e cosa aspetta te.",
    "What updates by itself, what waits for you, and what to type":
        "Cosa si aggiorna da solo, cosa aspetta te e cosa devi digitare",
    "One line per third-party item: pin, newest, policy and the command that moves it":
        "Una riga per ogni voce di terzi: versione ferma, più recente, politica e comando che la muove",
    "moves by itself": "si alza da sola",
    "waits for your yes": "aspetta il tuo sì",
    "needs a look first": "da guardare prima",
    "up to date": "già aggiornata",
    "floating, no pin": "fluttuante, senza pin",
    "by hand, where it runs": "a mano, dove gira",
    "never checked": "mai controllata",
    "module": "modulo",
    "Name": "Nome",
    "Kind": "Tipo",
    "Pinned": "Ferma a",
    "Newest": "Più recente",
    "Policy": "Politica",
    "What moves it": "Cosa la muove",
    "How to read this": "Come si legge",
    "the hourly watch raises it by itself, without asking":
        "il controllo orario la alza da solo, senza chiedere",
    "nothing here decides what runs: pin a version in the manifest, or let whoever serves it decide":
        "qui nessuno decide cosa gira: fissa una versione nel manifest, oppure lascia decidere a chi lo serve",
    "a component of a module: replace it where it runs, after trying it":
        "un componente di un modulo: si sostituisce dove gira, dopo averlo provato",
    "Upstream last checked {age} ago, by the hourly dependency watch.":
        "Ultimo controllo a monte {age} fa, dal controllo orario delle dipendenze.",
    "Upstream was never checked on this machine yet: the hourly watch does it, or run {command}.":
        "Su questa macchina le versioni a monte non sono mai state controllate: lo fa il controllo orario, oppure lancia {command}.",
    "{items} third-party items: {ready} ready to move, {looking} need a look, {handed} updated where they run, {floating} with no pin.":
        "{items} voci di terzi: {ready} pronte da alzare, {looking} da guardare prima, {handed} aggiornate dove girano, {floating} senza pin.",
    "{count} of them move by themselves: the hourly watch raises them without asking.":
        "{count} si alzano da sole: il controllo orario le alza senza chiedere.",
    "Why an item is where it is": "Perché una voce sta dove sta",
    "No third-party skill or MCP server is declared on this machine.":
        "Su questa macchina non è dichiarata nessuna skill o server MCP di terzi.",
    "A manifest could not be read: {error}": "Un manifest non si è potuto leggere: {error}",
    " and {count} more": " e altre {count}",
    "Third-party updates cleared and waiting for one yes ({count}): {names}.":
        "Aggiornamenti di terzi già controllati e in attesa di un tuo sì ({count}): {names}.",
    "Third-party updates that need a look first ({count}): {names}.":
        "Aggiornamenti di terzi da guardare prima ({count}): {names}.",
    "Run 'nexgen thirdparty status': one line per item, with the exact thing that moves it.":
        "Lancia 'nexgen thirdparty status': una riga per voce, con la cosa esatta che la muove.",
    "Upstream versions have not been checked on this machine yet.":
        "Su questa macchina le versioni a monte non sono ancora state controllate.",
    "The hourly watch does it, or run '{command}' now.":
        "Lo fa il controllo orario, oppure lancia '{command}' adesso.",
    "No third-party update is waiting ({count} items watched).":
        "Nessun aggiornamento di terzi in attesa ({count} voci sorvegliate).",
    "Trying the new versions before keeping them: {names}": "Provo le versioni nuove prima di tenerle: {names}",
    "could not try {names}: {error}": "non sono riuscito a provare {names}: {error}",
    "could not regenerate the configurations ({error})": "non sono riuscito a rigenerare le configurazioni ({error})",
    "the new version did not work: every pin is back where it was and the configurations regenerated":
        "la versione nuova non funziona: ogni versione è tornata com'era e le configurazioni sono state rigenerate",
    "{name}: it starts but lists no tools": "{name}: parte ma non mostra nessuno strumento",
    # --- Le skill del motore: seguire il motore invece di tenere copie ferme ---
    "differs in {files}; the engine's text has {added} lines yours lacks and yours has {removed} the engine's lacks":
        "è diversa in {files}; il testo del motore ha {added} righe che la tua non ha, la tua ne ha {removed} che il motore non ha",
    "Nothing to do: no skill in your Vault is a copy of one the engine ships.":
        "Niente da fare: nel tuo Vault nessuna skill è una copia di una che il motore porta con sé.",
    "Skills the engine ships and your Vault keeps its own copy of (the copy runs, so it does not follow engine updates):":
        "Skill che il motore porta con sé e di cui il tuo Vault tiene una copia (gira la copia, quindi non segue gli aggiornamenti del motore):",
    "Name skills or use --all, not both.": "Nomina le skill oppure usa --all, non tutte e due.",
    "Commit and publish with 'nexgen vault push' so the other machines follow too.":
        "Salva e pubblica con 'nexgen vault push' così le altre macchine ti seguono.",
    "identical to the engine's": "uguale a quella del motore",
    "not a skill the engine ships, or already followed from the engine":
        "non è una skill del motore, oppure segue già il motore",
    "would follow the engine (your copy kept in a backup folder)":
        "seguirebbe il motore (la tua copia resta in una cartella di backup)",
    "cannot back up the manifest, nothing written": "non riesco a fare il backup del manifest, non ho scritto niente",
    "the manifest no longer validates ({problems}); put back as it was":
        "il manifest non è più valido ({problems}); l'ho rimesso com'era",
    "follows the engine now; your copy is in {where}": "ora segue il motore; la tua copia è in {where}",
    "could not find a single `origin: vault` line in its manifest entry: edit it by hand":
        "non trovo una sola riga `origin: vault` nella sua voce del manifest: modificala a mano",
    "Left alone: look first, then --force if the engine's is the one you want.":
        "Lasciata stare: guardala prima, poi --force se vuoi quella del motore.",
    "follows the engine now; its old copy could not be moved away ({error})":
        "ora segue il motore; non sono riuscito a spostare la vecchia copia ({error})",
    "identical to the engine's: {names}": "uguali a quelle del motore: {names}",
    "different from the engine's: {names}": "diverse da quelle del motore: {names}",
    "Skills the engine ships are kept as copies in the Vault, so engine updates do not reach them ({parts}).":
        "Alcune skill del motore sono tenute come copie nel Vault, quindi gli aggiornamenti del motore non le raggiungono ({parts}).",
    "Run 'nexgen skills adopt --all' (identical ones) and look at the others with 'nexgen skills adopt'.":
        "Lancia 'nexgen skills adopt --all' (per quelle uguali) e guarda le altre con 'nexgen skills adopt'.",
    "No skill the engine ships is kept as a frozen copy in the Vault":
        "Nessuna skill del motore è tenuta come copia ferma nel Vault",
    # --- Primo avvio da pacchetto e gateway nel manifest ---------------------------
    "this folder is not a vault yet: clone the template into it first: git clone {url} {root}":
        "questa cartella non è ancora un Vault: prima clonaci dentro il modello: git clone {url} {root}",
    "The gateway ({gateway}) was not in the manifest, so it was added too: nothing behind it is reachable without it.":
        "Il gateway ({gateway}) non era nel manifest, quindi l'ho aggiunto anch'esso: senza, niente di ciò che ci sta dietro è raggiungibile.",
    "The gateway ({gateway}) is not in your manifest, and a trial is served by it. Adding any server with 'nexgen mcp add' puts it in; or copy the {gateway} entry from the shipped template.":
        "Il gateway ({gateway}) non è nel tuo manifest e una prova passa da lì. Aggiungere un server qualsiasi con 'nexgen mcp add' lo mette; oppure copia la voce {gateway} dal modello fornito.",
    'Could not read the Codex version of {which}, so the desktop app and the CLI were not compared.':
        'Non riesco a leggere la versione di Codex di {which}, quindi app desktop e CLI non sono stati confrontati.',
    'the one bundled in ChatGPT desktop':
        'quella inclusa in ChatGPT desktop',
    "The browser attaches to your own Chrome through the Playwright Extension, and no token for it is set.":
        "Il browser si collega al tuo Chrome tramite l'estensione Playwright, e non c'è nessun token impostato.",
    "Once per computer: install the \"Playwright Extension\" in Chrome, and approve the connection the first "
    "time the agent opens the browser. The token ({name}) is optional: it only saves approving every time.":
        "Una volta per computer: installa l'estensione \"Playwright Extension\" in Chrome e approva la connessione "
        "la prima volta che l'agente apre il browser. Il token ({name}) è facoltativo: serve solo a non approvare ogni volta.",
    'the codex CLI':
        'la CLI codex',
    'ChatGPT desktop and the codex CLI run the same Codex version ({version})':
        'ChatGPT desktop e la CLI codex usano la stessa versione di Codex ({version})',
    'ChatGPT desktop bundles Codex {desktop} but the codex CLI is {cli}; both read the same ~/.codex, so each may run settings the other does not understand.':
        "ChatGPT desktop include Codex {desktop} ma la CLI codex è {cli}; leggono entrambi lo stesso ~/.codex, quindi ciascuno potrebbe eseguire impostazioni che l'altro non capisce.",
    "Antigravity's MCP configuration has not been rendered on this machine yet, so its copies were not compared.":
        'La configurazione MCP di Antigravity non è ancora stata generata su questa macchina, quindi le sue copie non sono state confrontate.',
    'points elsewhere':
        'punta altrove',
    'differs':
        'diversa',
    'missing':
        'mancante',
    'Antigravity reads its MCP servers from folders that no longer match the canonical file: {parts}':
        'Antigravity legge i server MCP da cartelle che non corrispondono più al file canonico: {parts}',
    "Run 'nexgen sync' to point every folder back at the canonical file.":
        "Esegui 'nexgen sync' per far puntare di nuovo ogni cartella al file canonico.",
    "Antigravity's MCP configuration is the same in every folder it reads from":
        'La configurazione MCP di Antigravity è la stessa in ogni cartella da cui legge',
    # Rilevamento
    # Il piano
    "not found":
        "non trovato",
    # Quando l'aggiornamento deve aspettare: chi legge deve capire perché e che non serve fare niente.
    "no output":
        "nessun output",
    # --- Come il gateway è raggiungibile -----------------------------------------
    # Il comando
    # L'installazione con un comando (unità B2)
    # --- Un gateway su una macchina accesa, senza schermo ------------------------
    "failed":
        "fallito",
    # Un gateway su una macchina accesa, raggiunta per nome MagicDNS

    "the server role owns this machine, and its notes are written with the vault-library":
        "questa macchina ha il ruolo server, e le sue note si scrivono col vault-library",
    "the vault-library here serves {path}, which is another checkout":
        "il vault-library di questa macchina serve {path}, che è un'altra copia",
    "Vault clone updated with a fast-forward from {ref}":
        "Copia del Vault aggiornata con un fast-forward da {ref}",
    "Vault clone not updated ({detail}): the notes it reads may be stale":
        "Copia del Vault non aggiornata ({detail}): le note che legge possono essere vecchie",
    "Nothing local to quarantine":
        "Non c'è niente di locale da mettere in quarantena",
    "Local changes could not be recorded on {branch}; nothing was lost and the working tree is unchanged":
        "Le modifiche locali non sono state registrate su {branch}; non si è perso niente e la cartella di lavoro è com'era",
    "Local changes are safe on '{branch}', but realigning {target} failed: {error}":
        "Le modifiche locali sono al sicuro su '{branch}', ma il riallineamento a {target} non è riuscito: {error}",
    "Local changes parked on quarantine branch '{branch}': notes are written with the vault-library, not with git.":
        "Modifiche locali messe da parte sul ramo di quarantena '{branch}': le note si scrivono col vault-library, non con git.",
    "Vault clone read-only ({reason}): there is no remote to pull from":
        "Copia del Vault in sola lettura ({reason}): non c'è un remoto da cui scaricare",
    "Vault clone read-only, and it could not be realigned: {message}":
        "Copia del Vault in sola lettura, e non è stato possibile riallinearla: {message}",
    "Could not check the read-only vault clone: {message}":
        "Non ho potuto controllare la copia del Vault in sola lettura: {message}",
    "Check the connection and the remote, then run 'nexgen doctor' again.":
        "Controlla la connessione e il remoto, poi lancia di nuovo 'nexgen doctor'.",
    "Run 'nexgen pull': it parks them on a 'quarantine/diverged-*' branch and realigns the clone.":
        "Lancia 'nexgen pull': mette le modifiche da parte su un ramo 'quarantine/diverged-*' e riallinea la copia.",
    "The gateway's vault clone has {count} unpublished change(s): notes are written with the vault-library, not with git.":
        "Nel clone del gateway ci sono {count} modifiche non pubblicate: le note si scrivono col vault-library, non con git.",
    "{commits} commit(s) not published, {files} file(s) modified":
        "{commits} commit non pubblicati, {files} file modificati",
    "The gateway's vault clone is read-only and aligned; notes are written with the vault-library.":
        "Il clone del gateway è in sola lettura e allineato; le note si scrivono col vault-library.",
    "Refusing to publish from this vault clone ({reason}). Notes are written with the vault-library.":
        "Mi rifiuto di pubblicare da questa copia del Vault ({reason}). Le note si scrivono col vault-library.",
    "read-only vault clone: the pins are not committed here":
        "copia del Vault in sola lettura: i pin non vengono committati qui",
    "Which role this machine runs, and how to record it":
        "Che ruolo ha questa macchina, e come registrarlo",
    "Record the role this machine runs":
        "Registra il ruolo di questa macchina",
    "The role to record":
        "Il ruolo da registrare",
    "This machine is recorded as: {role}":
        "Questa macchina risulta: {role}",
    "The record lives in {path}":
        "Il registro è in {path}",
    "No role is recorded on this machine.":
        "Su questa macchina non è registrato nessun ruolo.",
    "The role could not be recorded in {path}":
        "Non sono riuscito a registrare il ruolo in {path}",
    "Recorded the role: {role}":
        "Ruolo registrato: {role}",
    "If this is the always-on server, record it with 'nexgen role set server'.":
        "Se questa è la macchina server sempre accesa, registralo con 'nexgen role set server'.",
    # --- I ruoli della macchina: il piano di --check ------------------------
    # --- l'esecuzione oraria del contesto: cosa compatta e cosa no -------------
    # --- Strumenti da maintainer: nascosti dove non possono girare -----------------
    "Not a maintainer machine: the publishing tools are hidden here":
        'Non è una macchina da maintainer: qui gli strumenti di pubblicazione sono nascosti',
    "Registered as maintainer, and {reason}":
        'Registrata come maintainer, e {reason}',
    "Registered as maintainer but half of it is missing: {reason}":
        'Registrata come maintainer ma ne manca metà: {reason}',
    "Run `nexgen maintainer status`: it names the missing half and how to supply it":
        'Lancia `nexgen maintainer status`: dice quale metà manca e come fornirla',
    "this is a maintainer tool; this installation is not registered as maintainer: see `nexgen maintainer status`":
        'questo è uno strumento da maintainer; questa installazione non è registrata come maintainer: '
        'vedi `nexgen maintainer status`',
    "maintainer: yes (this installation may run the maintainer tools)":
        'maintainer: sì (questa installazione può usare gli strumenti del maintainer)',
    "maintainer: no (this installation is not registered as maintainer)":
        'maintainer: no (questa installazione non è registrata come maintainer)',
    "The maintainer tools may run on this installation.":
        'Gli strumenti del maintainer possono girare su questa installazione.',
    "Maintainer tools are refused here: the line above says what is missing.":
        'Qui gli strumenti del maintainer vengono rifiutati: la riga sopra dice cosa manca.',
    "There is no private config at {path}.":
        "Non c'è nessuna configurazione privata in {path}.",
    "Add this line to it, then run this command again:":
        'Aggiungi questa riga, poi rilancia lo stesso comando:',
    "Registered in {path}.":
        'Registrata in {path}.',
    "Is this installation registered as maintainer ('status', 'register')":
        "Questa installazione è registrata come maintainer ('status', 'register')",
    "Say whether this installation may run the maintainer tools":
        'Dì se questa installazione può usare gli strumenti del maintainer',
    "Register this installation as maintainer, in its own private config":
        'Registra questa installazione come maintainer, nella sua configurazione privata',
    # --- il deploy della metà server: le righe che una persona legge ---
    "This engine has no commit to compare: the checkout is not a git repository.":
        'Questo motore non ha un commit da confrontare: il checkout non è un repository git.',
    "The deployed vault-mcp did not answer on its health route, so its engine commit was not read ({detail}).":
        'Il vault-mcp distribuito non ha risposto sulla sua rotta di salute, quindi il suo commit del motore non è stato letto ({detail}).',
    "Nothing to do if the server is meant to be down. Otherwise check that the stack runs and the tunnel is open.":
        'Niente da fare se il server deve essere spento. Altrimenti controlla che lo stack giri e che il tunnel sia aperto.',
    "The deployed vault-mcp does not say which engine commit it was built from, so this installation cannot prove the server half is current.":
        'Il vault-mcp distribuito non dice da quale commit del motore è stato costruito, quindi questa installazione non può dimostrare che la metà server sia aggiornata.',
    "On the server run '{command}': it rebuilds the service and stamps the commit it built.":
        "Sul server esegui '{command}': ricostruisce il servizio e ci scrive dentro il commit con cui l'ha costruito.",
    "Engine and deployed vault-mcp are on {commit}":
        'Motore e vault-mcp distribuito sono sullo stesso commit {commit}',
    "The deployed vault-mcp was built from {deployed}; nothing it is built from has changed up to {engine}, so the server half is current.":
        'Il vault-mcp distribuito è stato costruito da {deployed}; da allora fino a {engine} non è cambiato niente di ciò da cui è costruito, quindi la metà server è aggiornata.',
    "The deployed vault-mcp was built from {deployed}, this engine is {engine}: the server half is behind.":
        'Il vault-mcp distribuito è stato costruito da {deployed}, questo motore è {engine}: la metà server è indietro.',
    "On the server run '{command}': it rebuilds that one service, probes it, and puts the previous image back if the probe fails. An update on a server now does this by itself.":
        "Sul server esegui '{command}': ricostruisce quel solo servizio, lo sonda e rimette l'immagine precedente se la sonda fallisce. Un aggiornamento su un server ora lo fa da solo.",
    "The Vault pins {pin} but this engine is {engine}: the other machines catch up on their next update.":
        'Il Vault fissa {pin} ma questo motore è {engine}: le altre macchine si allineano al prossimo aggiornamento.',
    "Nothing to do here: run 'nexgen update' on the machines that are behind.":
        "Qui non c'è niente da fare: esegui 'nexgen update' sulle macchine che sono indietro.",
    "'nexgen deploy' rebuilds the stack on the server that runs it; this machine is {role}.":
        "'nexgen deploy' ricostruisce lo stack sul server che lo esegue; questa macchina è {role}.",
    "On a machine that runs the connectors itself, use 'nexgen stack up': it does not need a rebuild.":
        "Su una macchina che esegue i connettori in proprio usa 'nexgen stack up': non serve una ricostruzione.",
    "not declared":
        'non dichiarato',
    "{service} is on engine commit {commit} (previous source kept in {backup})":
        '{service} è sul commit {commit} del motore (il sorgente precedente è in {backup})',
    "Deploying {service} from engine commit {commit}":
        'Distribuisco {service} dal commit {commit} del motore',
    "  previous source saved in {dir}":
        '  sorgente precedente salvato in {dir}',
    "  previous image kept as {tag}":
        '  immagine precedente tenuta come {tag}',
    "  source refreshed from the engine tree in {dir}":
        "  sorgente riaggiornato dall'albero del motore in {dir}",
    "  building {service}...":
        '  costruisco {service}...',
    "  starting {service}...":
        '  avvio {service}...',
    "  it answers MCP with {count} tool(s)":
        '  risponde a MCP con {count} tool',
    "  the probe failed: {detail}":
        '  la sonda è fallita: {detail}',
    "the build failed: {detail}":
        'la costruzione è fallita: {detail}',
    "the service did not start: {detail}":
        'il servizio non è partito: {detail}',
    "the rebuilt service did not answer the MCP protocol: {service} is back on the code that worked":
        'il servizio ricostruito non ha risposto al protocollo MCP: {service} è tornato al codice che funzionava',
    "no VAULT_LIBRARY_TOKEN in {file}: the service would refuse to start. Run bootstrap-vps.sh first":
        'nessun VAULT_LIBRARY_TOKEN in {file}: il servizio si rifiuterebbe di partire. Esegui prima bootstrap-vps.sh',
    "{compose} is missing: the compose file that started this service has to sit beside its source (pass --source with the directory that holds both)":
        '{compose} manca: il file compose che ha avviato questo servizio deve stare accanto al suo sorgente (passa --source con la cartella che li contiene entrambi)',
    "the engine at {root} is not a git checkout, so nothing says which commit the image is built from":
        "il motore in {root} non è un checkout git, quindi niente dice da quale commit è costruita l'immagine",
    "the previous source could not be saved ({error}); nothing was rebuilt":
        'il sorgente precedente non è stato salvato ({error}); non è stato ricostruito niente',
    "there was no previous image to go back to: the service is running the new one":
        "non c'era un'immagine precedente a cui tornare: il servizio sta eseguendo quella nuova",
    "the previous image is back: {image}":
        "l'immagine precedente è tornata: {image}",
    "the previous image could not be restored ({detail})":
        "l'immagine precedente non è stata ripristinata ({detail})",
    "the saved source could not be put back ({error})":
        'il sorgente salvato non è stato rimesso a posto ({error})',
    "the saved source is back in {dir}":
        'il sorgente salvato è tornato in {dir}',
    "\n{stack} changed in this update: redeploying it here.":
        '\n{stack} è cambiato in questo aggiornamento: lo ridistribuisco qui.',
    "the update could not tell which stacks moved ({detail})":
        "l'aggiornamento non ha potuto dire quali stack si sono mossi ({detail})",

    "No Claude Desktop extensions installed here":
        "Qui Claude Desktop non ha estensioni installate",
    "Could not read the Claude Desktop extensions: {error}":
        "Non riesco a leggere le estensioni di Claude Desktop: {error}",
    "Claude Desktop runs {count} extensions of its own: {names}":
        "Claude Desktop fa girare {count} estensioni sue: {names}",
    "Every enabled Claude Desktop extension is acknowledged ({count})":
        "Ogni estensione attiva di Claude Desktop è dichiarata ({count})",
    "{stack} is not deployed from this engine, so it was left as it is: {reason}":
        "{stack} non è installato da questo motore, quindi l'ho lasciato com'è: {reason}",
    "Redeploy it where it runs: nexgen deploy vault-mcp --source <the folder with its compose file>":
        "Ricostruiscilo dove gira: nexgen deploy vault-mcp --source <la cartella con il suo compose>",
    "Skill '{name}' retired: this engine no longer ships it":
        "Skill '{name}' ritirata: questo motore non la spedisce piu'",
    "The 'council' verb was removed in NeXgen Engine 4.0: use Orca for a council of bots.":
        "Il verbo 'council' è stato tolto nella 4.0 di NeXgen Engine: per un consiglio di bot usa Orca.",
    "The 'quota' verb was removed in NeXgen Engine 4.0: Orca shows the provider quotas.":
        "Il verbo 'quota' è stato tolto nella 4.0 di NeXgen Engine: le quote dei provider le mostra Orca.",
    "The 'models' verb was removed in NeXgen Engine 4.0: Orca lists the models.":
        "Il verbo 'models' è stato tolto nella 4.0 di NeXgen Engine: i modelli li elenca Orca.",
    "The 'chrome' verb was removed: the browser now attaches to your own Chrome through the Playwright Extension (see docs/browser.md).":
        "Il verbo 'chrome' è stato rimosso: il browser ora si collega al tuo Chrome tramite l'estensione Playwright (vedi docs/it/browser.md).",
    "The 'openclaw' verb was removed in NeXgen Engine 4.0, and nothing replaces it: the engine no longer sets OpenClaw up, and still serves its MCP servers, skills and instructions on every sync.":
        "Il verbo 'openclaw' è stato tolto nella 4.0 di NeXgen Engine e niente lo sostituisce: il motore non prepara più OpenClaw, e a ogni sync ne serve ancora server MCP, skill e istruzioni.",
    "Removed '{name}' from modules.state.yaml: the module catalog does not declare it.":
        "Tolto '{name}' da modules.state.yaml: il catalogo dei moduli non lo dichiara.",
    # --- La squadra di bot --------------------------------------------------
    "{where}: '{key}' must be a list of names":
        "{where}: '{key}' deve essere un elenco di nomi",
    "{where}: not valid YAML (a role is a mapping)":
        "{where}: YAML non valido (un ruolo è una mappa)",
    "{where}: id '{id}' must match the file name":
        "{where}: l'id '{id}' deve coincidere con il nome del file",
    "{where}: automation '{name}' needs 'when' and 'asks'":
        "{where}: l'automazione '{name}' vuole 'when' e 'asks'",
    "{where}: not valid YAML ({reason})":
        "{where}: YAML non valido ({reason})",
    "{where}: missing '{key}'":
        "{where}: manca '{key}'",
    "{where}: {key} '{value}' is not one of {allowed}":
        "{where}: {key} '{value}' non è uno fra {allowed}",
    "team.yaml: 'roles' must be a list of role ids":
        "team.yaml: 'roles' deve essere un elenco di id di ruolo",
    "common.yaml: cannot be read ({reason})":
        "common.yaml: non si legge ({reason})",
    "common.yaml: 'soul' must be the text every bot shares":
        "common.yaml: 'soul' deve essere il testo che ogni bot condivide",
    "team.yaml lists '{id}' but roles/{id}.yaml does not exist":
        "team.yaml elenca '{id}' ma roles/{id}.yaml non esiste",
    "roles/{id}.yaml is not listed in team.yaml":
        "roles/{id}.yaml non è elencato in team.yaml",
    "team.yaml: cannot be read ({reason})":
        "team.yaml: non si riesce a leggere ({reason})",
    "Unknown pack {packs}. Packs: {known}":
        "Pacchetto sconosciuto: {packs}. Pacchetti: {known}",
    "Unknown role {roles}. Roles: {known}":
        "Ruolo sconosciuto: {roles}. Ruoli: {known}",
    "{name}: {exists}, {where} ({pack}, {tier})":
        "{name}: {exists}, {where} ({pack}, {tier})",
    "already on Orca":
        "già su Orca",
    "not on Orca yet":
        "non ancora su Orca",
    "Orca did not say":
        "Orca non l'ha detto",
    "belongs on this machine":
        "va su questa macchina",
    "belongs on the server":
        "va sul server",
    "belongs on the server, and this machine has not recorded its role":
        "va sul server, e questa macchina non ha registrato il proprio ruolo",
    "Orca is not installed on this machine, so the bots cannot be checked.":
        "Orca non è installato su questa macchina, quindi i bot non si possono controllare.",
    "Orca is not installed on this machine, so there is nothing to propose to.":
        "Orca non è installato su questa macchina, quindi non c'è a chi proporre.",
    "Orca did not answer 'orca bot list', so what exists is unknown and nothing is proposed.":
        "Orca non ha risposto a 'orca bot list': non so cosa esiste già e non propongo niente.",
    "Orca refused: an offer can only be made from a bot's chat. It has to be run from a bot, in chat.":
        "Orca ha rifiutato: una proposta si può fare solo dalla chat di un bot. Va lanciato da un bot, in chat.",
    "Nothing to offer: every role of the team that belongs here is already on Orca.":
        "Niente da proporre: ogni ruolo della squadra che va qui è già su Orca.",
    "The team of bots: what it would be here and the cards that propose it":
        "La squadra di bot: cosa sarebbe qui e le schede che la propongono",
    "Show each role, where it goes, whether Orca has it and what is missing here":
        "Mostra ogni ruolo, dove va, se Orca ce l'ha già e cosa manca qui",
    "Add an optional pack (repeatable)":
        "Aggiunge un pacchetto facoltativo (ripetibile)",
    "Propose the bots Orca does not have yet, as cards the person accepts":
        "Propone i bot che Orca non ha ancora, come schede che la persona accetta",
    "Propose only this role, wherever it belongs (repeatable)":
        "Propone solo questo ruolo, ovunque vada (ripetibile)",
    "Hand the offers to Orca instead of only printing them":
        "Passa le proposte a Orca invece di stamparle soltanto",
    "The role files are not valid:":
        "I file dei ruoli non sono validi:",
    "Orca did not answer 'orca bot list', so the bots cannot be checked.":
        "Orca non ha risposto a 'orca bot list', quindi i bot non si possono controllare.",
    "skills":
        "skill",
    "MCP servers":
        "server MCP",
    "Vault spaces":
        "spazi del Vault",
    "Orca could not offer {role}: {reason}":
        "Orca non ha potuto proporre {role}: {reason}",
    "Offered {role}: the person presses Create to accept.":
        "Proposto {role}: la persona preme Crea per accettare.",
    "missing {kind}: {names}":
        "mancano {kind}: {names}",
    "Needs the {bot} bot to exist first.":
        "Prima deve esistere il bot {bot}.",
    "Needs Orca first.":
        "Prima serve Orca.",
    "Install Orca from https://orca.dev and open it once":
        "Installa Orca da https://orca.dev e aprilo una volta",
    "Install Orca from https://orca.dev and open it once, or run `orca-ide serve` on a headless Linux server":
        "Installa Orca da https://orca.dev e aprilo una volta, oppure avvia `orca-ide serve` su un server Linux senza schermo",
    "Orca {version}":
        "Orca {version}",
    "This install carries no Orca plugin folder.":
        "Questa installazione non ha la cartella del plugin di Orca.",
    "Orca asks the person to approve it.":
        "Orca chiede alla persona di approvarlo.",
    "Orca runs panel {installed}, this engine ships {shipped}.":
        "Orca ha il pannello {installed}, questo motore spedisce il {shipped}.",
    "Orca runs the panel this engine ships.":
        "Orca ha il pannello che questo motore spedisce.",
    "Run it yourself, Orca may ask you to approve it: {command}":
        "Lancialo tu, Orca può chiederti di approvarlo: {command}",
    "No screen here.":
        "Qui non c'è uno schermo.",
    "Preparing Orca for this machine":
        "Preparare Orca su questa macchina",
    "List the steps that prepare Orca here, with their state and who runs each":
        "Elenca i passi che preparano Orca qui, con lo stato e chi li lancia",
    # --- nexgen orca clean ----------------------------------------------
    "'orca {command}' did not answer: {said}":
        "'orca {command}' non ha risposto: {said}",
    "'orca {command}' returned only part of its list.":
        "'orca {command}' ha restituito solo una parte dell'elenco.",
    'a worker still has its terminal open in it':
        'un worker ha ancora il suo terminale aperto lì',
    'the running processes could not be checked: {why}':
        'non è stato possibile controllare i processi in corso: {why}',
    "somebody used a finished worker's chat after Orca released it":
        "qualcuno ha usato la chat di un worker concluso dopo che Orca l'aveva rilasciato",
    'it is the workspace open in Orca right now':
        'è il workspace aperto in Orca in questo momento',
    "'orca {command}' answered in a form this version cannot read.":
        "'orca {command}' ha risposto in una forma che questa versione non sa leggere.",
    'an agent is open in it':
        "c'è un agente aperto",
    'Orca cannot say what one of its terminals is running':
        'Orca non sa dire cosa gira in uno dei suoi terminali',
    "Open Orca on this computer, then run 'nexgen orca clean' again.":
        "Apri Orca su questo computer, poi rilancia 'nexgen orca clean'.",
    # --- nexgen update: i passi ---------------------------------------------
    "Reading the release list and its notes": "Leggo l'elenco delle versioni e le note",
    "Checking the machine before the update": "Controllo la macchina prima dell'aggiornamento",
    "Installing {target}": "Installo {target}",
    "Publishing the engine pin": "Pubblico il riferimento di versione del motore",
    "Aligning this machine with {target} (nexgen sync)": "Allineo questa macchina a {target} (nexgen sync)",
    "Rebuilding the server stacks this release moved": "Ricostruisco i servizi del server che questa versione ha toccato",
    "Checking the machine after the update": "Controllo la macchina dopo l'aggiornamento",
    "{target} is installed, with no record that this machine finished aligning with it: running that once now.":
        "{target} è installata, ma non risulta che questa macchina abbia finito di allinearsi: lo faccio adesso, una volta sola.",
    "This machine is aligned with {target}; the doctor still reports {count} failures: run 'nexgen doctor'.":
        "Questa macchina è allineata a {target}; il doctor segnala ancora {count} guasti: lancia 'nexgen doctor'.",
    "This machine is aligned with {target}: the doctor reports no failures.":
        "Questa macchina è allineata a {target}: il doctor non segnala guasti.",
    "A step ran out of time. If this machine is only slow, run it again with {env}=3 (every limit three times longer); otherwise find what '{step}' was waiting for.":
        "Un passo ha superato il tempo concesso. Se questa macchina è solo lenta, rilancia con {env}=3 (ogni limite tre volte più lungo); altrimenti scopri che cosa aspettava il passo '{step}'.",
    "Run 'nexgen doctor' to see what is wrong, then run 'nexgen update --yes' again.":
        "Lancia 'nexgen doctor' per vedere cosa non va, poi rilancia 'nexgen update --yes'.",
    "The previous update (pid {pid}) ended without finishing; nothing was left half done.":
        "L'aggiornamento precedente (pid {pid}) è finito senza concludere; non ha lasciato niente a metà.",
    "Wait for the running update to finish, then run it again.":
        "Aspetta che l'aggiornamento in corso finisca, poi rilancialo.",
    "Another alignment is running on this machine; trying again in {seconds}s...":
        "Un altro allineamento è in corso su questa macchina; riprovo tra {seconds}s...",
    "Rolled back to {previous}: {reason}. {todo}": "Tornato a {previous}: {reason}. {todo}",
    "the new version could not be merged": "la versione nuova non si è unita",
    "the engine pin was not published": "il pin del motore non è stato pubblicato",
    "'nexgen sync' failed": "'nexgen sync' non è riuscito",
    "a server stack did not rebuild": "un servizio del server non si è ricostruito",
    "the check after the update found a new problem": "il controllo dopo l'aggiornamento ha trovato un problema nuovo",
    "a step of the update failed": "un passo dell'aggiornamento non è riuscito",
    "Check the connection to the Vault, then run 'nexgen update' again.":
        "Controlla il collegamento al Vault, poi rilancia 'nexgen update'.",
    "Run 'nexgen doctor', then 'nexgen update' again.": "Lancia 'nexgen doctor', poi di nuovo 'nexgen update'.",
    "The record of this update could not be written: {error}": "Il registro di questo aggiornamento non è stato scritto: {error}",
    "The last update, to {target}, was undone: {reason}.": "L'ultimo aggiornamento, a {target}, è stato annullato: {reason}.",
    "The last update, to {target}, failed and could not be undone: {reason}.":
        "L'ultimo aggiornamento, a {target}, è fallito e non si è potuto annullare: {reason}.",
    "A program is holding a file of the engine open; trying again in {seconds}s...":
        "Un programma tiene aperto un file del motore; riprovo fra {seconds}s...",
    " A program is holding a file of the engine open (an agent CLI, an MCP server, an antivirus): close it, then run the update again.":
        " Un programma tiene aperto un file del motore (una CLI degli agenti, un server MCP, un antivirus): chiudilo, poi rilancia l'aggiornamento.",
    "From {origin} to {target} in {seconds}s.": "Da {origin} a {target} in {seconds}s.",
    "Doctor: {fail} fail, {ok} ok, {warn} warn (before: {before_fail} fail).":
        "Doctor: {fail} guasti, {ok} ok, {warn} avvisi (prima: {before_fail} guasti).",
    'Third-party update, checked {when}':
        'Aggiornamento di terze parti, controllato {when}',
    'Updated ({count}):':
        'Aggiornate ({count}):',
    'Waiting for a person ({count}):':
        'In attesa di una persona ({count}):',
    'Withdrawn by the publisher ({count}):':
        'Ritirate dal publisher ({count}):',
    'Put back ({count}):':
        "Rimesse com'erano ({count}):",
    'Unchanged: {count}':
        'Invariate: {count}',
    'Published to the other machines: yes':
        'Pubblicato per le altre macchine: sì',
    'Published to the other machines: no':
        'Pubblicato per le altre macchine: no',
    'Nothing to update.':
        'Niente da aggiornare.',
    'It is replaced where it runs, not from a manifest: nothing here can apply it.':
        'Si sostituisce dove gira, non da un manifest: da qui non si può applicare.',
    'The guardian found something an approval cannot lift ({reason}): read it with --show and edit the manifest by hand if you still want it.':
        'Il guardiano ha trovato qualcosa che un sì non può togliere ({reason}): leggilo con --show e, se lo vuoi lo stesso, modifica il manifest a mano.',
    'no reason recorded':
        'nessun motivo registrato',
    'It was put back after the last try: approve it to try again.':
        "È stato rimesso com'era dopo l'ultimo tentativo: approvalo per riprovare.",
    'The publisher withdrew this version: pick another one and edit {manifest}.':
        "Il publisher ha ritirato questa versione: scegline un'altra e modifica {manifest}.",
    "No third-party item called '{name}' is declared on this machine.":
        "Su questa macchina non c'è nessuna voce di terzi chiamata '{name}'.",
    'It was not applied.':
        'Non è stato applicato.',
    'Update the third-party {noun} that are safe to move, and say what happened':
        'Aggiorna ({noun} di terze parti) ciò che si può muovere in sicurezza e dice cosa è successo',
    'Only these items (default: all)':
        'Solo queste voci (di default tutte)',
    'Only look: write nothing, apply nothing':
        'Guarda soltanto: non scrive e non applica niente',
    'Machine-readable summary':
        'Riepilogo leggibile da una macchina',
    'Also apply this held item, after a person said yes (repeatable)':
        'Applica anche questa voce ferma, dopo il sì di una persona (ripetibile)',
    'Who said yes (default: the account running this)':
        "Chi ha detto sì (di default l'account che lancia il comando)",
    'Another third-party update is already running, retry in a minute.':
        'Un altro aggiornamento di terze parti è già in corso, riprova fra un minuto.',
    'This machine does not write the Vault: {reason}':
        'Questa macchina non scrive nel Vault: {reason}',
    'The doctor got worse after the update ({checks}): every pin is back where it was.':
        "Dopo l'aggiornamento il doctor è peggiorato ({checks}): ogni versione è tornata dov'era.",
    "No update of '{name}' is recorded on this machine, so there is nothing to undo.":
        "Su questa macchina non risulta nessun aggiornamento di '{name}', quindi non c'è niente da annullare.",
    'undone by a person':
        'annullato da una persona',
    'Take this item back to the version it had before its last update (repeatable)':
        "Riporta questa voce alla versione che aveva prima dell'ultimo aggiornamento (ripetibile)",
    'This Vault has no remote, so there is nothing to publish to.':
        "Questo Vault non ha un remoto: non c'è dove pubblicare.",
    "Publishing to the other machines is switched off ({setting}=0): run '{remedy}' when you want them to have it.":
        "La pubblicazione per le altre macchine è spenta ({setting}=0): quando vuoi che la ricevano, lancia '{remedy}'.",
    "Not published to the other machines ({why}). The update is valid on this machine; finish with '{remedy}'.":
        "Non pubblicato per le altre macchine ({why}). L'aggiornamento resta valido su questa macchina; per finire lancia '{remedy}'.",
    'it did not go through':
        'non è andata a buon fine',
    'the Vault is not on a branch':
        'il Vault non è su un ramo',
    'the remote could not be read':
        'il remoto non è raggiungibile',
    'the remote branch could not be compared':
        'il ramo remoto non si lascia confrontare',
    'the remote has commits this machine does not have yet':
        'il remoto ha commit che questa macchina non ha ancora',
    'this Vault has other commits not published yet':
        'nel Vault ci sono altri commit non ancora pubblicati, che questo aggiornamento non può spingere al posto tuo',
    'one command per kind moves them: nexgen skills update, nexgen mcp update':
        'un comando per tipo le muove: nexgen skills update, nexgen mcp update',
    'read what changed (the command shows it), then approve it, or edit the file named here':
        'leggi cosa è cambiato (il comando lo mostra), poi approvala, oppure modifica il file indicato qui',
    'no upstream answer yet: the hourly watch does it, or run the command on its line now':
        'nessuna risposta da monte: lo fa il controllo orario, oppure lancia adesso il comando sulla sua riga',
    'One command per kind moves them: {skills}, {mcp}':
        'Un comando per tipo le muove: {skills}, {mcp}',
    "Run '{command}': it raises every cleared pin and says what it did.":
        "Lancia '{command}': alza ogni versione già controllata e dice cosa ha fatto.",
    'nexgen skills update  (and: nexgen mcp update)  raises the ones the guardian cleared, tries each server and puts the old pin back if it fails.':
        'nexgen skills update  (e: nexgen mcp update)  alza quelle che il guardiano ha controllato, prova ogni server e, se non parte, rimette la versione di prima.',
    'Upstream versions not checked on this machine yet: the hourly watch will, or run nexgen skills update --check.':
        'Su questa macchina le versioni a monte non sono ancora state controllate: lo fa il controllo orario, oppure lancia nexgen skills update --check.',
    'No third-party update has been recorded on this machine yet.':
        'Su questa macchina non è ancora stato registrato nessun aggiornamento di terze parti.',
    'Last third-party update {age} ago: {updated} updated, {waiting} waiting.':
        'Ultimo aggiornamento di terze parti {age} fa: {updated} aggiornate, {waiting} in attesa.',
    '{count} put back because something got worse.':
        "{count} rimesse com'erano perché qualcosa è peggiorato.",
    "Read why with 'nexgen skills update --check --json', or approve the item again when you are sure.":
        "Leggi il perché con 'nexgen skills update --check --json', oppure approva di nuovo la voce quando sei sicuro.",
    "'{name}' is declared twice in {file} (lines {first} and {second}): only the second counts.":
        "'{name}' è dichiarato due volte in {file} (righe {first} e {second}): conta solo la seconda.",
    'No skill or MCP server is declared twice.':
        'Nessuna skill né server MCP è dichiarato due volte.',
    'Open the file and delete the block you do not mean: the update watch pins the second one.':
        'Apri il file e togli il blocco che non intendi: il controllo degli aggiornamenti fissa la seconda.',
    'Print what would change for this item (versions, files, lines, the text of the change) and stop':
        'Stampa cosa cambierebbe per questa voce (versioni, file, righe, il testo della modifica) e si ferma',
    'Could not download the source to read the change.':
        'Non sono riuscita a scaricare la sorgente per leggere la modifica.',
    "Nothing is waiting for '{name}': it is up to date, or no third-party item has that name.":
        "Per '{name}' non c'è niente in attesa: o è aggiornato, o nessuna voce di terzi ha quel nome.",
    'A package has no file list here: read its changelog before approving.':
        "Per un pacchetto qui non c'è l'elenco dei file: leggi il suo changelog prima di approvare.",
    '{count} files, +{added} -{removed} lines:':
        '{count} file, +{added} -{removed} righe:',
    '(cut after {count} lines)':
        '(tagliato dopo {count} righe)',
    'To apply it: {command}':
        'Per applicarlo: {command}',
    # --- Modelli locali: uno alla volta ---
    "No local models are declared: create {path} (an example is in docs/local-models.md)":
        "Nessun modello locale dichiarato: crea {path} (un esempio è in docs/local-models.md)",
    "Model #{index} must be a mapping with name, start, health and opencode_model":
        "Il modello n. {index} deve essere una voce con name, start, health e opencode_model",
    "Model #{index} needs a `name` of letters, digits, dots, dashes or underscores":
        "Il modello n. {index} ha bisogno di un `name` con lettere, cifre, punti, trattini o trattini bassi",
    "Model '{name}' has unknown fields: {fields}":
        "Il modello '{name}' ha campi sconosciuti: {fields}",
    "Model '{name}' needs an `opencode_model` (the name OpenCode calls it by)":
        "Il modello '{name}' ha bisogno di `opencode_model` (il nome con cui OpenCode lo chiama)",
    "Model '{name}': `note` must be text":
        "Modello '{name}': `note` deve essere testo",
    "Model '{name}': `{field}` must be a list of arguments, not a single string":
        "Modello '{name}': `{field}` deve essere un elenco di argomenti, non una stringa sola",
    "Model '{name}': `health` must be an http address, like http://127.0.0.1:8080/v1/models":
        "Modello '{name}': `health` deve essere un indirizzo http, come http://127.0.0.1:8080/v1/models",
    "Model '{name}': `health` must point to this machine (127.0.0.1 or localhost)":
        "Modello '{name}': `health` deve puntare a questa macchina (127.0.0.1 o localhost)",
    "Model '{name}': `health` needs a port, like http://127.0.0.1:8080/v1/models":
        "Modello '{name}': `health` ha bisogno di una porta, come http://127.0.0.1:8080/v1/models",
    "Model '{name}': `start_timeout_seconds` must be a whole number from 1 to {max}":
        "Modello '{name}': `start_timeout_seconds` deve essere un numero intero da 1 a {max}",
    "{path} is not valid YAML: {error}":
        "{path} non è un YAML valido: {error}",
    "Model '{name}' is declared twice":
        "Il modello '{name}' è dichiarato due volte",
    "{name} still answers after its stop command":
        "{name} risponde ancora dopo il suo comando di arresto",
    "{name} did not answer {health} within {seconds} seconds":
        "{name} non ha risposto su {health} entro {seconds} secondi",
    "{names} answer at the same time, and the card holds one model: run `nexgen local use <name>` to keep one":
        "{names} rispondono insieme, e la scheda ne tiene uno solo: lancia `nexgen local use <nome>` per tenerne uno",
    "{name} answers but nexgen did not start it and it declares no `stop` command: stop it yourself":
        "{name} risponde ma non l'ha avviato nexgen e non dichiara un comando `stop`: fermalo tu",
    "Another `nexgen local` command is changing the model right now; try again in a minute":
        "Un altro comando `nexgen local` sta cambiando il modello in questo momento: riprova fra un minuto",
    "Cannot use {wanted}: in use by {holder} until {until}; try again later":
        "Non posso usare {wanted}: in uso da {holder} fino alle {until}; riprova più tardi",
    "{name} exited with code {code} before it answered":
        "{name} è uscito con codice {code} prima di rispondere",
    "Unknown model '{name}'; declared: {known}":
        "Modello '{name}' sconosciuto; dichiarati: {known}",
    "{name} could not be started ({program}): {error}":
        "{name} non si è potuto avviare ({program}): {error}",
    "answering":
        "risponde",
    "down":
        "spento",
    " (in use)":
        " (in uso)",
    "In use: {model} until {until}":
        "In uso: {model} fino alle {until}",
    "Problem: {problem}":
        "Problema: {problem}",
    "--minutes must be from 1 to 1440":
        "--minutes deve andare da 1 a 1440",
    "Stopped: {names}":
        "Fermati: {names}",
    "nothing was running":
        "niente era in esecuzione",
    "{model} is running, in use until {until}":
        "{model} è acceso, in uso fino alle {until}",
    "{model} renewed, in use until {until}":
        "{model} rinnovato, in uso fino alle {until}",
    "show which declared local model answers and which is in use (read-only)":
        "mostra quale modello locale dichiarato risponde e quale è in uso (sola lettura)",
    "make one local model the one this machine runs (starts it, refuses if another is in use)":
        "fa di un modello locale quello che gira su questa macchina (lo avvia, rifiuta se un altro è in uso)",
    "how long the model stays marked in use (default 15)":
        "per quanto il modello resta segnato in uso (predefinito 15)",
    "take the machine even if another model is in use":
        "prende la macchina anche se un altro modello è in uso",
    "stop the local model that answers and free the use":
        "ferma il modello locale che risponde e libera l'uso",
    # --- Il portinaio dei modelli locali (nexgen_local/gate*.py) ---------------
    "starts a local model on demand and stops it when idle":
        "accende un modello locale alla richiesta e lo spegne quando resta inattivo",
    "serve in this process until stopped (the logon entry runs it hidden)":
        "resta in ascolto in questo processo finché non lo fermi (la voce di avvio lo esegue nascosto)",
    "show whether the gate runs and what it holds (read-only)":
        "mostra se il portinaio è in esecuzione e cosa tiene acceso (sola lettura)",
    "start the gate hidden, and wait until it answers":
        "avvia il portinaio nascosto e aspetta che risponda",
    "stop the gate and the models it started":
        "ferma il portinaio e i modelli che ha acceso",
    "put the hidden gate entry in the Startup folder":
        "mette la voce nascosta del portinaio nella cartella Esecuzione automatica",
    "take the gate's Startup entry away":
        "toglie la voce del portinaio dalla cartella Esecuzione automatica",
    "The gate runs (pid {pid})":
        "Il portinaio è in esecuzione (pid {pid})",
    "The gate is not running":
        "Il portinaio non è in esecuzione",
    "model answering":
        "modello che risponde",
    "model down":
        "modello spento",
    "gate on {port}":
        "portinaio sulla porta {port}",
    "gate port {port} closed":
        "porta {port} del portinaio chiusa",
    ", tools {names}":
        ", strumenti {names}",
    "Gate stopped; models stopped: {names}":
        "Portinaio fermato; modelli fermati: {names}",
    "written":
        "scritto",
    "already as it should be":
        "già come deve essere",
    "{path}: {changed}":
        "{path}: {changed}",
    "No model declares a gate: add `gate: {port: 8090}` to one entry of the local-models file":
        "Nessun modello dichiara un portinaio: aggiungi `gate: {port: 8090}` a una voce del file dei modelli locali",
    "{name}: the gate port {port} cannot be opened: {error}":
        "{name}: la porta {port} del portinaio non si apre: {error}",
    "The gate serves {names}":
        "Il portinaio serve {names}",
    "idle check of {name} failed: {error}":
        "controllo di inattività di {name} fallito: {error}",
    "These models are still running: {names}":
        "Questi modelli sono ancora accesi: {names}",
    "The gate did not answer in time: read {log}":
        "Il portinaio non ha risposto in tempo: leggi {log}",
    "{name} could not be started":
        "{name} non si è potuto avviare",
    "the model did not answer: {error}":
        "il modello non ha risposto: {error}",
    "The logon entry is Windows-only: start the gate with `nexgen local gate start`":
        "La voce di avvio esiste solo su Windows: avvia il portinaio con `nexgen local gate start`",
    "The logon entry is Windows-only":
        "La voce di avvio esiste solo su Windows",
    "APPDATA is not set: there is no Startup folder to write":
        "APPDATA non è impostata: non c'è una cartella Esecuzione automatica dove scrivere",
    "{path} is not the gate's entry: move it away first":
        "{path} non è la voce del portinaio: spostala prima",
    "{path} cannot be read: {error}":
        "{path} non si legge: {error}",
    "{path} is not the gate's entry: it was left as it is":
        "{path} non è la voce del portinaio: è rimasta com'è",
    "Model '{name}': `gate` must be a mapping with at least a `port`":
        "Modello '{name}': `gate` deve essere una mappa con almeno `port`",
    "Model '{name}': unknown gate fields: {fields}":
        "Modello '{name}': campi sconosciuti in `gate`: {fields}",
    "Model '{name}': `gate.port` must be a whole number from 1 to 65535":
        "Modello '{name}': `gate.port` deve essere un numero intero da 1 a 65535",
    "Model '{name}': `gate.idle_minutes` must be a whole number from 1 to {max}":
        "Modello '{name}': `gate.idle_minutes` deve essere un numero intero da 1 a {max}",
    "Model '{name}': `gate.tools` must be a list of MCP servers":
        "Modello '{name}': `gate.tools` deve essere una lista di server MCP",
    "Model '{name}': gate tool #{index} must be a mapping":
        "Modello '{name}': lo strumento #{index} del portinaio deve essere una mappa",
    "Model '{name}': unknown gate tool fields: {fields}":
        "Modello '{name}': campi sconosciuti nello strumento del portinaio: {fields}",
    "Model '{name}': gate tool #{index} needs a `name` of letters, digits, dots, dashes or underscores":
        "Modello '{name}': lo strumento #{index} del portinaio ha bisogno di un `name` fatto di lettere, cifre, punti, trattini o trattini bassi",
    "Model '{name}': gate tool server '{server}' is declared twice":
        "Modello '{name}': il server '{server}' del portinaio è dichiarato due volte",
    "Model '{name}': `allow` of gate tool server '{server}' must be a list of tool names":
        "Modello '{name}': `allow` del server '{server}' del portinaio deve essere una lista di nomi di strumento",
    "Model '{name}': `env` of gate tool server '{server}' must map names to text values":
        "Modello '{name}': `env` del server '{server}' del portinaio deve associare nomi a valori di testo",
    "Models '{first}' and '{second}' share the gate port {port}":
        "I modelli '{first}' e '{second}' condividono la porta {port} del portinaio",
    "Model '{name}': the gate port {port} is the port of model '{owner}'":
        "Modello '{name}': la porta {port} del portinaio è la porta del modello '{owner}'",
    "The local model gate does not answer for: {names}":
        "Il portinaio dei modelli locali non risponde per: {names}",
    "Run `nexgen local gate start`, or `nexgen local gate install` to start it at logon":
        "Lancia `nexgen local gate start`, o `nexgen local gate install` per avviarlo all'accesso",
    "{count} local models declared, their start programs exist, at most one answers":
        "{count} modelli locali dichiarati, i programmi di avvio ci sono, al massimo uno risponde",
    "Start program not found for: {names}":
        "Programma di avvio non trovato per: {names}",
    "Correct the `start` command of those models in {path}":
        "Correggi il comando `start` di quei modelli in {path}",
    "Run `nexgen local stop`, then `nexgen local use <name>`":
        "Lancia `nexgen local stop`, poi `nexgen local use <nome>`",
    "Fix {path}; docs/local-models.md shows a valid example":
        "Correggi {path}; docs/local-models.md mostra un esempio valido",
    'Add and inspect MCP connectors':
        'Aggiungi e guarda i connettori MCP',
    'Add one server to the manifest: validated, atomic, with backup':
        'Aggiungi un server al manifest: controllato, scritto in un colpo solo, con copia di sicurezza',
    'Allowlist every tool of this (lazy) server as read-only':
        'Ammetti ogni strumento di questo server (lazy) come sola lettura',
    'Allowlist every tool of this server as read-only':
        'Ammetti ogni strumento di questo server come sola lettura',
    'Also adopt a copy that differs (it is kept in a backup folder)':
        'Prendi anche una copia diversa da quella del motore (resta in una cartella di copie)',
    "Comma-separated CLIs ({names}) or 'all' (the default)":
        "Assistenti separati da virgola ({names}) oppure 'all' (predefinito)",
    "Comma-separated CLIs (claude,codex,antigravity,opencode,openclaw,dsh) or 'all' (the default)":
        "Assistenti separati da virgola (claude,codex,antigravity,opencode,openclaw,dsh) oppure 'all' (predefinito)",
    "Comma-separated CLIs or 'all' (the default)":
        "Assistenti separati da virgola oppure 'all' (predefinito)",
    "Create or repair the environment from the engine's dependency list":
        "Crea o ripara l'ambiente dall'elenco delle dipendenze del motore",
    'Days before a note is considered stale':
        'Giorni dopo i quali una nota è considerata vecchia',
    "Declare one module's state (absent|local|remote)":
        'Dichiara lo stato di un modulo (absent|local|remote)',
    'Delete a reconciled quarantine branch':
        'Cancella un ramo di quarantena già riconciliato',
    'End a trial now':
        'Chiudi subito una prova',
    'Environment entry KEY=VALUE for a stdio server; secret-shaped values must be ${VAR} references':
        'Voce di ambiente CHIAVE=VALORE per un server stdio; i valori che sembrano segreti devono essere riferimenti ${VAR}',
    'Environment entry KEY=VALUE for a stdio server; values must be ${VAR} references when secret-shaped':
        'Voce di ambiente CHIAVE=VALORE per un server stdio; i valori che sembrano segreti devono essere riferimenti ${VAR}',
    "Every copy identical to the engine's":
        'Ogni copia identica a quella del motore',
    'Exit non-zero when an essential library cannot be imported':
        'Esce con errore se una libreria essenziale non si importa',
    'Exit non-zero when drift is found':
        'Esce con errore se trova differenze',
    'First-run installer: prepares the vault and aligns this machine':
        'Primo avvio: prepara il Vault e allinea questa macchina',
    'Folder path to open':
        'Percorso della cartella da aprire',
    'Follow the engine for the skills it ships, instead of keeping frozen copies in the Vault':
        'Segui il motore per le skill che porta, invece di tenere copie ferme nel Vault',
    'Force the declaration onto every machine that shares the vault.':
        'Imponi la dichiarazione a ogni macchina che condivide il Vault.',
    'Force the declaration to this machine only, whatever the module declares.':
        'Imponi la dichiarazione solo a questa macchina, qualunque cosa dica il modulo.',
    'Force the language of the messages (for example: it, en)':
        'Forza la lingua dei messaggi (per esempio: it, en)',
    'Generate manifest stubs from a live CLI config (read-only, on stdout)':
        'Genera bozze di manifest dalla configurazione viva di un assistente (sola lettura, a schermo)',
    'Governed local-model lane (read-only, optional)':
        'Modelli locali governati (sola lettura, facoltativo)',
    'Graph distance for --context':
        'Distanza nel grafo per --context',
    'How many hours the trial lasts (default 24, at most 168)':
        'Quante ore dura la prova (predefinito 24, al massimo 168)',
    'Inspect or clean up quarantine branches':
        'Guarda o pulisci i rami di quarantena',
    'Instead: measure the directly mounted servers (tools and weight of what a CLI loads up front)':
        'Invece: misura i server montati direttamente (strumenti e peso di ciò che un assistente carica subito)',
    'Inventory: every module and its state on this machine':
        'Elenco: ogni modulo e il suo stato su questa macchina',
    'Keep a trial: write it into the manifest, where it syncs to every machine':
        'Tieni una prova: scrivila nel manifest, da dove arriva su ogni macchina',
    'Like --dry-run, but exits non-zero when drift is found (for CI)':
        'Come --dry-run, ma esce con errore se trova differenze (per la CI)',
    'Lines before a note is considered large':
        'Righe oltre le quali una nota è considerata lunga',
    'List every skill, not only the third-party and the changed ones':
        'Elenca ogni skill, non solo quelle di terzi e quelle cambiate',
    "Maintainers: ship a release in one command ('nexgen release ship --help')":
        "Per chi mantiene il motore: pubblica una versione con un comando ('nexgen release ship --help')",
    'Maximum neighbours for --context':
        'Massimo di note vicine per --context',
    'Maximum rows per section':
        'Massimo di righe per sezione',
    "Module id from 'modules list'":
        "Nome del modulo da 'modules list'",
    'Mount it directly in every CLI instead: for the few servers that must always be there':
        'Montalo invece direttamente in ogni assistente: per i pochi server che devono esserci sempre',
    'Name of the env var carrying the bearer token':
        'Nome della variabile che porta il token',
    'Name of the env var carrying the bearer token (the manifest never stores the token)':
        'Nome della variabile che porta il token (il manifest non conserva mai il token)',
    'New value; writes remotes.yaml':
        'Nuovo valore; scrive remotes.yaml',
    'One argument per flag; repeatable. Use --args=-value for values starting with a dash':
        'Un argomento per opzione; si ripete. Usa --args=-valore per i valori che iniziano con un trattino',
    'One-line summary check for doctor/CI':
        'Controllo in una riga, per il doctor e la CI',
    'Only this CLI':
        'Solo questo assistente',
    'Output in JSON format, with provenance':
        'Uscita in JSON, con la provenienza',
    "Path previously given to 'modules add'":
        "Percorso dato prima a 'modules add'",
    'Path to the module repository':
        'Percorso del repository del modulo',
    'Pick up a repository that declares itself a module':
        'Prendi un repository che si dichiara modulo',
    'Preview proposed changes (default) or apply them':
        'Anteprima delle modifiche (predefinito) oppure applicale',
    'Print the plan instead of applying it (never writes, never fetches)':
        'Mostra il piano invece di applicarlo (non scrive e non scarica niente)',
    'Print the stub instead of writing':
        'Mostra la bozza invece di scrivere',
    'Print to stdout only (the default; accepted for explicitness)':
        'Mostra solo a schermo (predefinito; accettato per chiarezza)',
    'Read-only: the servers on trial here and how long they have left':
        'Sola lettura: i server in prova qui e quanto tempo resta loro',
    'Read-only: the servers per CLI as they would render now':
        'Sola lettura: i server di ogni assistente come verrebbero scritti ora',
    'Read-only: which server is mounted directly, behind the gateway, or absent, per CLI, and why':
        'Sola lettura: quale server è montato direttamente, dietro il gateway o assente, per ogni assistente, e perché',
    'Rebuild the stack this machine runs from the engine it just updated':
        'Ricostruisci i servizi di questa macchina dal motore appena aggiornato',
    'Rebuild the vault write door, probe it, and roll it back if it fails':
        'Ricostruisci la porta di scrittura del Vault, provala e torna indietro se non funziona',
    "Seconds to wait for the gateway's index (backends are started to build it)":
        "Secondi di attesa per l'indice del gateway (per costruirlo si avviano i server)",
    'Serve through the gateway (this is the default; accepted for older scripts)':
        'Servi tramite il gateway (è il predefinito; accettato per gli script vecchi)',
    'Server name':
        'Nome del server',
    'Server name in the manifest':
        'Nome del server nel manifest',
    'Show diff against main for a quarantine branch':
        'Mostra le differenze di un ramo di quarantena rispetto a main',
    'Show what an apply would change, without changing anything':
        'Mostra cosa cambierebbe un allineamento, senza cambiare niente',
    'Show what would change, change nothing':
        'Mostra cosa cambierebbe, senza cambiare niente',
    'Single machine: no questions, no secrets, no remote required':
        'Una sola macchina: niente domande, niente segreti, nessun remoto richiesto',
    'Skills to adopt (default: list them)':
        'Skill da prendere (predefinito: elencale)',
    "Start each CLI's gateway as that CLI would and compare what it serves with the plan (starts the backends)":
        'Avvia il gateway di ogni assistente come lo farebbe lui e confronta ciò che serve con il piano (avvia i server)',
    'Stdio command (e.g. npx); mutually exclusive with --url':
        'Comando stdio (per esempio npx); non insieme a --url',
    'Stop picking up an external module on this machine':
        'Smetti di prendere un modulo esterno su questa macchina',
    'The CLI whose live config to read':
        "L'assistente di cui leggere la configurazione viva",
    "The engine's modules: what is installed where":
        'I moduli del motore: cosa è installato dove',
    'The neighbourhood of one note instead of the whole map':
        'Le note vicine a una nota, invece di tutta la mappa',
    'The state to declare':
        'Lo stato da dichiarare',
    'Try a server on this machine only: served by the gateway, not synced, gone by itself after --for hours':
        'Prova un server solo su questa macchina: servito dal gateway, non sincronizzato, sparisce da solo dopo --for ore',
    'Update the third-party MCP servers that are safe to move, and say what happened':
        'Aggiorna i server MCP di terzi che si possono muovere senza rischi, e dì cosa è successo',
    'Update the third-party skills that are safe to move, and say what happened':
        'Aggiorna le skill di terzi che si possono muovere senza rischi, e dì cosa è successo',
    'Visual system status and architecture dashboard':
        "Stato della macchina e del motore, a colpo d'occhio",
    'Write the stubs into the manifest (backup + validation + rollback)':
        'Scrivi le bozze nel manifest (copia, controllo e ritorno indietro)',
    'http(s) URL of a streamable-http server; mutually exclusive with --command':
        'Indirizzo http(s) di un server streamable-http; non insieme a --command',
    'show this help message and exit':
        'mostra questo aiuto ed esci',
    'usage: ':
        'uso: ',
    'positional arguments':
        'argomenti',
    'options':
        'opzioni',
    'the following arguments are required: %s':
        'mancano questi argomenti: %s',
    'unrecognized arguments: %s':
        'argomenti non riconosciuti: %s',
    'invalid choice: %(value)r (choose from %(choices)s)':
        'scelta non valida: %(value)r (scegli tra %(choices)s)',
    'expected one argument':
        'serve un argomento',
    'ambiguous option: %(option)s could match %(matches)s':
        'opzione ambigua: %(option)s può essere %(matches)s',
    'usage: nexgen <command> [options]':
        'uso: nexgen <comando> [opzioni]',
    'See':
        'Vedere',
    'Align':
        'Allineare',
    'Update':
        'Aggiornare',
    'Switch on and off':
        'Accendere e spegnere',
    'Team and Orca':
        'Squadra e Orca',
    'Vault and keys':
        'Vault e chiavi',
    'Local models':
        'Modelli locali',
    'Show what sync would change, without changing anything':
        'Mostra cosa cambierebbe sync, senza cambiare niente',
    'Tell me if something is wrong, and how to fix it':
        'Dimmi se qualcosa non va, e come rimediare',
    'Show what this machine has':
        "Mostra cosa c'è su questa macchina",
    'Align this machine with the Vault now':
        'Allinea adesso questa macchina al Vault',
    'Update the engine (look first with --check)':
        'Aggiorna il motore (guarda prima con --check)',
    'Move third-party skills or MCP servers to their newest safe version':
        "Porta le skill o i server MCP di terzi all'ultima versione sicura",
    'Turn a server or a skill on or off for one assistant':
        'Accendi o spegni un server o una skill per un assistente',
    'See the team of bots here, and propose the missing ones':
        'Guarda la squadra di bot qui e proponi quelli che mancano',
    'Publish the work saved in the Vault':
        'Pubblica il lavoro salvato nel Vault',
    'Local models, only if you use them':
        'Modelli locali, solo se li usi',
    'Options:':
        'Opzioni:',
    "Everything else still works: 'nexgen help --all' lists it. 'nexgen <command> --help' explains one command.":
        "Tutto il resto funziona ancora: 'nexgen help --all' lo elenca. 'nexgen <comando> --help' spiega un comando.",
    "'nexgen <command> --help' explains one command.":
        "'nexgen <comando> --help' spiega un comando.",
    'Every command, for whoever works on the engine itself:':
        'Ogni comando, per chi mette le mani nel motore:',
    'Check and deliberately install a released NeXgen Engine tag.':
        'Controlla e installa con consapevolezza una versione pubblicata di NeXgen Engine.',
    'check and show release notes without moving the installed branch':
        'controlla e mostra le note di versione, senza spostare il motore installato',
    'confirm the displayed update plan non-interactively':
        'conferma il piano mostrato, senza fare domande',
    'install even when the release signature cannot be verified (explicit opt-in, never default)':
        'installa anche se la firma della versione non si può verificare (solo se lo chiedi tu, mai predefinito)',
    'apply a released update without a confirmation prompt, but only a patch-level jump (same major.minor); refuses a minor or major release instead of asking':
        'applica un aggiornamento senza chiedere conferma, ma solo un salto piccolo (stessa major.minor); rifiuta una versione maggiore invece di chiedere',
    'print one JSON object on stdout (from, to, updated, steps, rolled_back, doctor, error); the text goes to stderr':
        "stampa un solo oggetto JSON (from, to, updated, steps, rolled_back, doctor, error); il testo va sull'errore standard",
    'install this released tag instead of the newest one':
        "installa questa versione invece dell'ultima",
    'which NeXgen Engine this machine follows: stable (released tags, the default), nightly (the tip of developer, signed and green on the CI gates it requires) or beta (the newest signed commit the full nightly suite proved). The nightly and beta channels are closed on an installation whose private config does not open them. The choice is remembered; without the flag the remembered channel is used':
        "quale NeXgen Engine segue questa macchina: stable (versioni pubblicate, predefinito), nightly (la punta di developer, firmata e verde nei controlli richiesti) o beta (l'ultimo commit firmato che la prova notturna completa ha superato). Nightly e beta sono chiusi su un'installazione la cui configurazione privata non li apre. La scelta viene ricordata; senza l'opzione si usa il canale ricordato",
    'remember on this machine how large a jump --unattended may take (a major one never), then exit':
        'ricorda su questa macchina quanto grande può essere il salto di --unattended (mai una versione maggiore), poi esce',
    "With 'apply': stands for the typed 'yes' and runs the saved preview, so nothing is asked":
        "Con 'apply': vale come lo 'yes' scritto ed esegue l'anteprima salvata, quindi non viene chiesto niente",
    "With 'apply': the saved preview to run (default: the last one)":
        "Con 'apply': l'anteprima salvata da eseguire (predefinita: l'ultima)",
    "nexgen vault groom: {reason} Nothing was done: run 'nexgen vault groom' for a new preview.":
        "nexgen vault groom: {reason} Non è stato fatto niente: lancia 'nexgen vault groom' per una nuova anteprima.",
    "there is no saved preview '{id}'.": "non c'è nessuna anteprima salvata '{id}'.",
    "the saved preview '{id}' cannot be read.": "l'anteprima salvata '{id}' non si può leggere.",
    "the text of the saved preview '{id}' was changed after it was shown.":
        "il testo dell'anteprima salvata '{id}' è cambiato dopo che è stato mostrato.",
    "there is no saved preview to apply.": "non c'è nessuna anteprima salvata da applicare.",
    "the saved preview belongs to another Vault.": "l'anteprima salvata è di un altro Vault.",
    "the Vault changed since that preview.": "il Vault è cambiato da quell'anteprima.",
    "nexgen vault groom: the Vault changed since that preview. Nothing was done: run 'nexgen vault groom' for a new preview.":
        "nexgen vault groom: il Vault è cambiato da quell'anteprima. Non è stato fatto niente: lancia 'nexgen vault groom' per una nuova anteprima.",
    "This preview was not saved: the Vault has uncommitted changes. Commit them and preview again to apply it from a chat.":
        "Questa anteprima non è stata salvata: il Vault ha modifiche senza commit. Fai il commit e rifai l'anteprima per poterla applicare da una chat.",
    "proposal: {id}": "proposta: {id}",
    "To run exactly this one after a yes: nexgen vault groom apply --yes --proposal {id}":
        "Per eseguire esattamente questa dopo un sì: nexgen vault groom apply --yes --proposal {id}",
    "Run 'nexgen vault groom --json', show it to the person, then after a yes run: nexgen vault groom apply --yes --proposal <id> --json":
        "Lancia 'nexgen vault groom --json', mostrala alla persona, poi dopo un sì lancia: nexgen vault groom apply --yes --proposal <id> --json",
    "nexgen vault groom: nobody can type the confirmation here, nothing was done. After the person's yes, run: nexgen vault groom apply --yes":
        "nexgen vault groom: qui nessuno può scrivere la conferma, non è stato fatto niente. Dopo il sì della persona, lancia: nexgen vault groom apply --yes",
    "After the person's yes, run: nexgen vault groom apply --yes --json":
        'Dopo il sì della persona, lancia: nexgen vault groom apply --yes --json',
    'List what would be published, publish nothing':
        'Elenca cosa verrebbe pubblicato, senza pubblicare niente',
    'Output in JSON format: one object saying what changed':
        'Uscita in JSON: un solo oggetto che dice cosa è cambiato',
    "Preview only, even with 'apply'":
        "Solo anteprima, anche con 'apply'",
    "Run 'nexgen doctor' to see what is wrong, fix it, then run 'nexgen sync' again.":
        "Lancia 'nexgen doctor' per vedere cosa non va, correggilo, poi rilancia 'nexgen sync'.",
    'Would publish {count} file(s):':
        'Pubblicherei {count} file:',
    'Nothing to publish: the Vault has no unsaved changes.':
        'Niente da pubblicare: il Vault non ha modifiche non salvate.',
    "Run 'nexgen doctor' to see what blocks the Vault, then run 'nexgen vault push' again.":
        "Lancia 'nexgen doctor' per vedere cosa blocca il Vault, poi rilancia 'nexgen vault push'.",
    "Run 'nexgen vault groom' to preview what it would do, and 'nexgen doctor' if it still fails.":
        "Lancia 'nexgen vault groom' per vedere cosa farebbe, e 'nexgen doctor' se continua a fallire.",
    "Fix what the message says, then run the same command again; 'nexgen doctor' checks the rest.":
        "Correggi ciò che dice il messaggio, poi rilancia lo stesso comando; 'nexgen doctor' controlla il resto.",
    "Change the manifest only; align later with 'nexgen sync'":
        "Cambia solo il manifest; allinea dopo con 'nexgen sync'",
    "Run 'nexgen sync' to align it now.":
        "Lancia 'nexgen sync' per allinearlo adesso.",
    'Aligned: {what}.':
        'Allineato: {what}.',
    'Not aligned yet ({reason}). {remedy}':
        'Non ancora allineato ({reason}). {remedy}',
    'dry run':
        'prova a vuoto',
    'nothing changed':
        'non è cambiato niente',
    "Run 'nexgen sync' when you are done to align it.":
        "Quando hai finito lancia 'nexgen sync' per allineare.",
    'the connectors of {who}':
        'i connettori di {who}',
    'every assistant':
        'ogni assistente',
    'the connectors of every assistant':
        'i connettori di ogni assistente',
    'the skills of every assistant':
        'le skill di ogni assistente',
    "'{cli}' has no connector file the engine writes.":
        "'{cli}' non ha un file di connettori che il motore scrive.",
    'could not write: {clis}':
        'non sono riuscito a scrivere: {clis}',
    '{cli} was not written':
        '{cli} non è stato scritto',
    "See the server names with 'nexgen mcp plan', then run the command again.":
        "Guarda i nomi dei server con 'nexgen mcp plan', poi rilancia il comando.",
    "See the skill names with 'nexgen skills list', then run the command again.":
        "Guarda i nomi delle skill con 'nexgen skills list', poi rilancia il comando.",
    '{name} added to the manifest for {targets}. Backup: {backup}.':
        '{name} aggiunto al manifest per {targets}. Copia di sicurezza: {backup}.',
    'The keys the connectors need: which are missing, by name':
        'Le chiavi che servono ai connettori: quali mancano, per nome',
    'Say which keys are missing and who uses each (never a value)':
        'Dì quali chiavi mancano e chi usa ciascuna (mai un valore)',
    "Run 'nexgen doctor' to see what is wrong with the MCP manifest, then ask again.":
        "Lancia 'nexgen doctor' per vedere cosa non va nel manifest MCP, poi richiedi.",
    'The MCP manifest could not be read, so what is missing cannot be said ({error}).':
        'Il manifest MCP non si legge, quindi non posso dire cosa manca ({error}).',
    "At this machine's keyboard, run: nexgen secret set <NAME>":
        'Dalla tastiera di questa macchina, lancia: nexgen secret set <NOME>',
    "At this machine's keyboard, run: nexgen secret set {name}":
        'Dalla tastiera di questa macchina, lancia: nexgen secret set {name}',
    'No key is missing ({count} present).':
        'Nessuna chiave manca ({count} presenti).',
    '{count} key(s) missing:':
        'Mancano {count} chiavi:',
    '{name}: used by {servers}':
        '{name}: la usano {servers}',
    "{path} still names assistants that are no longer supported ({names}). They were skipped. Run 'nexgen doctor --fix' to remove them from that file.":
        "{path} nomina ancora assistenti che non sono più supportati ({names}). Sono stati saltati. Lancia 'nexgen doctor --fix' per toglierli da quel file.",
    "Removed {names} from '{key}' in {file}, line {line}: the engine no longer supports them.":
        "Tolto {names} da '{key}' in {file}, riga {line}: il motore non li supporta più.",
    "Removed the row '{name}' from {file}: this engine no longer ships that skill.":
        "Tolta la riga '{name}' da {file}: questo motore non spedisce più quella skill.",
    "Nothing was written. Run 'nexgen doctor --fix' to make these changes.":
        "Non ho scritto niente. Lancia 'nexgen doctor --fix' per fare queste modifiche.",
    '{message} ({count} times)':
        '{message} ({count} volte)',
    '({count} times)':
        '({count} volte)',
    '({count} times: {names}{more})':
        '({count} volte: {names}{more})',
    ' and more':
        ' e altri',
    'Why:':
        'Perché:',
    'Fix:':
        'Rimedio:',
    '{count} notice':
        '{count} avviso',
    '{count} notices':
        '{count} avvisi',
    'Nothing to fix, {notices}.':
        'Niente da sistemare, {notices}.',
    '{count} thing to fix':
        '{count} cosa da sistemare',
    '{count} things to fix':
        '{count} cose da sistemare',
    'To fix:':
        'Da sistemare:',
    'Worth knowing:':
        'Da sapere:',
    'Could not be checked right now:':
        'Non si è potuto controllare adesso:',
    '{cli} has not used the guardrail yet.':
        '{cli} non ha ancora usato il guardrail.',
    'Either nothing has been run in {cli} since the guardrail was installed, or {cli} is not calling it.':
        'O in {cli} non è stato lanciato niente da quando il guardrail è installato, oppure {cli} non lo chiama.',
    "Open {cli}, run any shell command, then run 'nexgen doctor' again. If this stays, the guardrail is not connected to {cli}: run 'nexgen sync'.":
        "Apri {cli}, lancia un comando qualsiasi, poi rilancia 'nexgen doctor'. Se resta così, il guardrail non è collegato a {cli}: lancia 'nexgen sync'.",
    'a key it needs is not set in this process':
        'una chiave che gli serve non è impostata in questo processo',
    'Some assistants were not running, so I could not check their connectors: {parts}':
        'Alcuni assistenti non erano avviati, quindi non ho potuto controllare i loro connettori: {parts}',
    "Start the assistants named above, then run 'nexgen doctor' again.":
        "Avvia gli assistenti elencati sopra, poi rilancia 'nexgen doctor'.",
    "The configuration is not valid, so nothing was aligned: {error}. Fix the file named, then run 'nexgen plan' to see what would change.":
        "La configurazione non è valida, quindi non ho allineato niente: {error}. Correggi il file indicato, poi lancia 'nexgen plan' per vedere cosa cambierebbe.",
    "The skills were not installed. The first [ERROR] line above says which one: fix it, then run 'nexgen sync' again.":
        "Non ho installato le skill. La prima riga [ERROR] qui sopra dice quale: correggila, poi rilancia 'nexgen sync'.",
    "The guardrail refused {name}: it points outside permissions/. Move it inside permissions/, then run 'nexgen sync'.":
        "Il guardrail ha rifiutato {name}: punta fuori da permissions/. Spostalo dentro permissions/, poi lancia 'nexgen sync'.",
    "'{name}': the pin '{commit}' is not a full 40-character commit. Put the full commit id in skills.manifest.yaml.":
        "'{name}': il pin '{commit}' non è un commit completo a 40 caratteri. Metti l'id completo del commit in skills.manifest.yaml.",
    "Nothing was changed. To follow the engine for every identical copy run 'nexgen skills adopt --all'; for one that differs run 'nexgen skills adopt <name> --force'.":
        "Non è cambiato niente. Per far seguire il motore a ogni copia identica lancia 'nexgen skills adopt --all'; per una che differisce lancia 'nexgen skills adopt <nome> --force'.",
    "A confirmation is needed and there is no keyboard to ask. Look at the plan with 'nexgen update --check', then run 'nexgen update --yes'.":
        "Serve una conferma e qui non c'è una tastiera per chiedertela. Guarda il piano con 'nexgen update --check', poi lancia 'nexgen update --yes'.",
    'I saved the new setting but did not publish it. Run: nexgen vault push {file}':
        "Ho salvato la nuova impostazione ma non l'ho pubblicata. Lancia: nexgen vault push {file}",
    "The 'nexgen' command is not under ~/.local/bin yet, so the recurring check is not scheduled (timer not armed). Run 'nexgen init' to install it; the next run tries again.":
        "Il comando 'nexgen' non è ancora in ~/.local/bin, quindi il controllo periodico non è programmato (timer non armato). Esegui 'nexgen init' per installarlo; la prossima esecuzione riprova.",
    "The recurring check could not start: {reason}. On a machine without a screen, run 'loginctl enable-linger $USER', then 'nexgen sync'.":
        "Il controllo periodico non è partito: {reason}. Su una macchina senza schermo esegui 'loginctl enable-linger $USER', poi 'nexgen sync'.",
    "The scheduled task was not installed: {path} does not exist yet. Run 'nexgen init' to create it; the next run tries again.":
        "L'attività programmata non è stata installata: {path} non esiste ancora. Esegui 'nexgen init' per crearlo; la prossima esecuzione riprova.",
    "skill '{name}': its installer was not run (version {version}). Run 'nexgen skill sync' to install it":
        "skill '{name}': il suo installatore non è stato eseguito (versione {version}). Esegui 'nexgen skill sync' per installarla",
    "skill '{name}': version {version} is not installed yet and the old one is kept. Run 'nexgen skill sync' to install it":
        "skill '{name}': la versione {version} non è ancora installata e resta la vecchia. Esegui 'nexgen skill sync' per installarla",
    "Usage: nexgen skill find <term> [term...]": "Uso: nexgen skill find <termine> [termine...]",
    "Usage: nexgen skill {cmd} <skill-name>": "Uso: nexgen skill {cmd} <nome-skill>",
    "Usage: nexgen skill [list|find|show|path] <arguments>\n       nexgen skill [sync|index|validate] [--migrate-legacy]":
        "Uso: nexgen skill [list|find|show|path] <argomenti>\n     nexgen skill [sync|index|validate] [--migrate-legacy]",
    "Unrecognized command: {cmd}\nUsage: nexgen skill [list|find|show|path|sync|index|validate] [--migrate-legacy]":
        "Comando non riconosciuto: {cmd}\nUso: nexgen skill [list|find|show|path|sync|index|validate] [--migrate-legacy]",
    "Local install": "Installazione locale",
    "Start": "Iniziare",
    "Set this machine up the first time (one question, or none with --yes)":
        "Prepara questa macchina la prima volta (una domanda, o nessuna con --yes)",
    "Would stop: {names}": "Fermerei: {names}",
    "nothing is running": "niente è acceso",
    "Would start {model}": "Avvierei {model}",
    "Would keep {model} running": "Lascerei acceso {model}",
    " and stop: {names}": " e fermerei: {names}",

    # --- secrets store (secrets_store/, cli/secret_write_cmds.py) ---
    "The 'age' program is not installed, and the store is encrypted with it.": "Il programma 'age' non è installato, e il deposito è cifrato con quello.",
    "Install 'age' (apt install age, brew install age, winget install FiloSottile.age), then ask again.": "Installa 'age' (apt install age, brew install age, winget install FiloSottile.age), poi richiedi.",
    "'{program}' failed (exit {code}).": "'{program}' non è riuscito (uscita {code}).",
    "'{program}' could not run ({error}).": "'{program}' non è partito ({error}).",
    "'{name}' is not a valid variable name.": "'{name}' non è un nome di variabile valido.",
    "The value of '{name}' holds a NUL byte.": "Il valore di '{name}' contiene un byte NUL.",
    "'{name}' is not a valid key name.": "'{name}' non è un nome di chiave valido.",
    "Use letters, digits and underscores, like MY_API_KEY.": "Usa lettere, cifre e trattini bassi, come MY_API_KEY.",
    "The value is empty.": "Il valore è vuoto.",
    "Type the value, then press Enter.": "Scrivi il valore, poi premi Invio.",
    "'{name}' is already stored.": "'{name}' è già salvata.",
    "Run 'nexgen secret set {name}' to replace it.": "Lancia 'nexgen secret set {name}' per sostituirla.",
    "This value for '{name}' was retired as expired or revoked.": "Questo valore per '{name}' era stato ritirato perché scaduto o revocato.",
    "Create a new key at the provider and store that one.": "Crea una chiave nuova presso il fornitore e salva quella.",
    "'{name}' is not stored.": "'{name}' non è salvata.",
    "Run 'nexgen secret list' to see the names.": "Lancia 'nexgen secret list' per vedere i nomi.",
    "This machine has no key yet.": "Questa macchina non ha ancora una chiave.",
    "Run 'nexgen secret set <NAME>': the first one creates it.": "Lancia 'nexgen secret set <NOME>': la prima la crea.",
    "No machine is enrolled to read the store.": "Nessuna macchina è registrata per leggere il deposito.",
    "Run 'nexgen secret set <NAME>' on this machine.": "Lancia 'nexgen secret set <NOME>' su questa macchina.",
    "The store could not be read ({error}).": "Il deposito non si legge ({error}).",
    "If this machine is new, run 'nexgen secret list' on a machine that already reads the store, then 'nexgen vault push' there and sync here.": "Se questa macchina è nuova, lancia 'nexgen secret list' su una macchina che già legge il deposito, poi lì 'nexgen vault push' e qui un sync.",
    "{count} shared key(s):": "{count} chiavi condivise:",
    "{count} key(s) for this machine only:": "{count} chiavi solo per questa macchina:",
    "The value is typed at the keyboard of this machine: no keyboard here, nothing was stored.": "Il valore si scrive alla tastiera di questa macchina: qui non c'è una tastiera, non è stato salvato niente.",
    "No value was typed, nothing was stored.": "Non è stato scritto alcun valore, non è stato salvato niente.",
    "Run it again and type the value.": "Rilancia il comando e scrivi il valore.",
    "{name} stored ({scope}); {count} key(s) ready for this machine's tools.": "{name} salvata ({scope}); {count} chiavi pronte per gli strumenti di questa macchina.",
    "Store a key: the value is typed hidden at this machine's keyboard": "Salva una chiave: il valore si scrive nascosto alla tastiera di questa macchina",
    "Keep it for this machine only, not for the others": "Tienila solo per questa macchina, non per le altre",
    "Say what would happen, change nothing": "Dì cosa succederebbe, senza cambiare niente",
    "Remove a key from the store": "Togli una chiave dal deposito",
    "The key is dead: its value can never be stored again": "La chiave è morta: il suo valore non potrà più essere salvato",
    "List the stored keys by name (never a value)": "Elenca le chiavi salvate per nome (mai un valore)",
    "Value for {name} (hidden, Enter to confirm): ": "Valore per {name} (nascosto, Invio per confermare): ",
    "Would store {name} ({scope}), asking for the value at the keyboard.": "Salverei {name} ({scope}), chiedendo il valore alla tastiera.",
    "Would remove {name}.": "Toglierei {name}.",
    "{name} removed.": "{name} tolta.",
    "Would remove {name}{scope}.": "Toglierei {name}{scope}.",
    "{name} removed{scope}.": "{name} tolta{scope}.",
    " from host {host}": " dall'host {host}",
    "Remove the key from this host's per-host store": "Togli la chiave dal deposito per macchina indicato",
    "The keys the connectors need: see what is missing, store or remove one": "Le chiavi che servono ai connettori: vedi cosa manca, salvane o togline una",
    "See which keys are missing or stored by name, or store one at this keyboard": "Vedi quali chiavi mancano o sono salvate per nome, o salvane una a questa tastiera",
    "the 'age' program is not installed, so the keys cannot be stored: install it, then run 'nexgen secret set <NAME>' for each key.": "il programma 'age' non è installato, quindi le chiavi non si possono salvare: installalo, poi lancia 'nexgen secret set <NOME>' per ogni chiave.",
    "writing the values for this machine failed: run 'nexgen secret set <NAME>' again for one of them before they reach the environment.": "scrivere i valori per questa macchina non è riuscito: rilancia 'nexgen secret set <NOME>' per una di esse prima che arrivino all'ambiente.",
    "after enrollment, wire them with 'nexgen secret set <NAME>' (add --this-host to keep one for this machine only).": "dopo la registrazione, collegale con 'nexgen secret set <NOME>' (aggiungi --this-host per tenerne una solo per questa macchina).",
    "every referenced secret is already stored, but writing them for this machine failed: run 'nexgen secret set <NAME>' again for one of them.": "ogni segreto citato è già salvato, ma scriverli per questa macchina non è riuscito: rilancia 'nexgen secret set <NOME>' per uno di essi.",
    "At this machine's keyboard, run 'nexgen secret set <NAME>' for each (add --this-host to keep it for this machine only).": "Dalla tastiera di questa macchina, lancia 'nexgen secret set <NOME>' per ciascuna (aggiungi --this-host per tenerla solo per questa macchina).",
    "Run 'nexgen secret set <NAME>' again for any key to rewrite the files, and check permissions with 'chmod 600'.": "Rilancia 'nexgen secret set <NOME>' per una chiave qualsiasi per riscrivere i file, e controlla i permessi con 'chmod 600'.",
    "{names} answer(s) outside the lock (started by hand, or its use expired): run `nexgen local use <name>` to take it under the lock, or `nexgen local stop` to free the card": "{names}: risponde fuori dal blocco (avviato a mano, o con l'uso scaduto): lancia `nexgen local use <nome>` per metterlo sotto il blocco, o `nexgen local stop` per liberare la scheda",
    "This machine uses the manager of its own Vault ({path}) under the old name; the engine's is `nexgen secret`.": "Questa macchina usa sotto il vecchio nome il gestore del proprio Vault ({path}); quello del motore è `nexgen secret`.",
    "Would rename {old} to {new}.": "Rinominerei {old} in {new}.",
    "{old} renamed to {new}.": "{old} rinominata in {new}.",
    "Pick a name that is not stored, or remove that one first.": "Scegli un nome non ancora salvato, oppure rimuovi prima quello.",
    "The old doctor is now two commands: `nexgen doctor` and `nexgen secret status`. Running both.": "Il vecchio doctor ora sono due comandi: `nexgen doctor` e `nexgen secret status`. Li lancio entrambi.",
    "A stored value is never printed: `get` does not exist in the engine's manager.": "Un valore salvato non viene mai stampato: `get` non esiste nel gestore del motore.",
    "Tools read the key from their environment: it is already there after `nexgen secret set`, which also rewrites the runtime file.": "Gli strumenti leggono la chiave dal proprio ambiente: c'è già dopo `nexgen secret set`, che riscrive anche il file di runtime.",
    "`set-oauth` is not part of the engine's manager: it belongs to a personal adapter.": "`set-oauth` non fa parte del gestore del motore: appartiene a un adattatore personale.",
    "Use the manager of your own Vault for it, or store the token as a key with `nexgen secret set <NAME>`.": "Usa il gestore del tuo Vault, oppure salva il token come chiave con `nexgen secret set <NOME>`.",
    "Add a skill to the skills manifest (a Vault skill or a pinned GitHub one)": "Aggiungi una skill al manifest delle skill (una del Vault o una di GitHub con versione fissata)",
    "Name of the skill": "Nome della skill",
    "'vault' for a skill in your Vault, or a GitHub repository (owner/name)": "'vault' per una skill nel tuo Vault, oppure un repository GitHub (proprietario/nome)",
    "Only for this CLI (repeatable; default: every CLI)": "Solo per questa CLI (ripetibile; predefinito: tutte)",
    "Folder of the skill inside the repository (default: the root)": "Cartella della skill dentro il repository (predefinito: la radice)",
    "A person read it and says yes to a skill the guardian held for approval": "Una persona l'ha letta e dice di sì a una skill che il guardiano ha tenuto ferma",
    "Remove a skill from the skills manifest, with a backup": "Togli una skill dal manifest delle skill, con un backup",
    "Check the name and the source, then run the command again (see 'nexgen skills add --help').": "Controlla il nome e l'origine, poi rilancia il comando (vedi 'nexgen skills add --help').",
    "'{name}' cannot be a skill name: it has to be a plain folder name": "'{name}' non può essere il nome di una skill: deve essere un semplice nome di cartella",
    "'{name}' belongs to Orca, which installs and updates it itself": "'{name}' è di Orca, che la installa e la aggiorna da sé",
    "'{source}' is not a source: use 'vault' or a GitHub repository (owner/name)": "'{source}' non è un'origine: usa 'vault' o un repository GitHub (proprietario/nome)",
    "'{name}' is already in the skills manifest: switch it with 'nexgen skill target' or take it out with 'nexgen skill remove' first": "'{name}' è già nel manifest delle skill: accendila o spegnila con 'nexgen skill target', oppure toglila prima con 'nexgen skill remove'",
    "cannot reach '{repo}' to pin it: try again when you are online": "non riesco a raggiungere '{repo}' per fissarne la versione: riprova quando sei online",
    "'{name}' needs your yes before it is turned on ({reason}). Read it, then run: {command}": "'{name}' aspetta il tuo sì prima di accendersi ({reason}). Leggila, poi lancia: {command}",
    "there is no folder '{name}' with a SKILL.md in the Vault's skills: create it there first": "nelle skill del Vault non c'è una cartella '{name}' con un SKILL.md: creala prima lì",
    "dry run (nothing written). Entry to add under 'skills:':\n{entry}": "prova a vuoto (non ho scritto niente). Voce da aggiungere sotto 'skills:':\n{entry}",
    "'{name}' is already in the skills manifest: nothing was written.": "'{name}' è già nel manifest delle skill: non ho scritto niente.",
    "skill '{name}' added to the skills manifest. Backup: {backup}.": "skill '{name}' aggiunta al manifest delle skill. Backup: {backup}.",
    "'{name}' ships with the engine and cannot be removed: turn it off for a CLI with 'nexgen skill target {name} --cli <cli> off'": "'{name}' è del motore e non si toglie: spegnila per una CLI con 'nexgen skill target {name} --cli <cli> off'",
    "dry run (nothing written): skill '{name}' would be removed from the skills manifest.": "prova a vuoto (non ho scritto niente): la skill '{name}' sarebbe tolta dal manifest delle skill.",
    "cannot find the block of '{name}' in the skills manifest; remove it by hand.": "non trovo il blocco di '{name}' nel manifest delle skill: toglilo a mano.",
    "skill '{name}' removed from the skills manifest. Backup: {backup}.": "skill '{name}' tolta dal manifest delle skill. Backup: {backup}.",
    "The folder stays ({path}): delete it yourself if you do not need it.":
        "La cartella resta ({path}): cancellala tu se non ti serve.",
    'I could not check it properly: it stays where it is and I will try again by myself.':
        'Non sono riuscita a controllare bene: resta fermo, ci riprovo da sola.',
    'Nothing new: it stays where it is.':
        "Niente di nuovo: resta dov'è.",
    'The folder it names does not exist in this version: look at it first.':
        'Lo scope indicato non esiste in questa versione: da guardare prima.',
    'There is a link to a file outside the skill ({name}): look at it first.':
        "C'è un rimando a un file fuori dalla skill ({name}): da guardare prima.",
    'There is a reference to another repository ({name}): look at it first.':
        "C'è un riferimento a un altro repository ({name}): da guardare prima.",
    'There is a file that can run by itself ({name}): look at it first.':
        "C'è un file che può partire da solo ({name}): da guardare prima.",
    'A file is recorded in an unusual way ({name}): look at it first.':
        'Un file è registrato in modo strano ({name}): da guardare prima.',
    'Something is off in the version numbers: look at it first.':
        'Non torna qualcosa nei numeri di versione: da guardare prima.',
    "The project's history was rewritten: unusual, look at it first.":
        'La storia del progetto è stata riscritta: strano, da guardare prima.',
    "The skill's main file disappears: look at it first.":
        'Sparisce il file principale della skill: da guardare prima.',
    'It touches the automatic hooks ({names}): look at it first.':
        'Tocca i collegamenti automatici ({names}): da guardare prima.',
    'It changes files that are not text ({names}): look at it first.':
        'Cambia file che non sono testi ({names}): da guardare prima.',
    'Too much changes at once ({files} files): look at it first.':
        'Cambia troppa roba in una volta ({files} file): da guardare prima.',
    'Only text was touched up ({files} files): no new program, same author.':
        'Solo testi ritoccati ({files} file): nessun programma nuovo, stesso autore.',
    'I could not download it to check it: I will try again by myself next time.':
        'Non sono riuscita a scaricarlo per controllarlo: ci riprovo da sola al prossimo giro.',
    'The check stopped halfway: it stays where it is and I will try again by myself.':
        'Il controllo si è interrotto a metà: resta fermo, ci riprovo da sola.',
    'A big jump ({pinned} -> {latest}): look at it calmly.':
        'Salto grosso ({pinned} -> {latest}): da guardare con calma.',
    'It brings new things ({pinned} -> {latest}): look at it first.':
        'Ci sono novità dentro ({pinned} -> {latest}): da guardare prima.',
    'A small touch-up ({pinned} -> {latest}), same line: no new features.':
        'Piccolo ritocco ({pinned} -> {latest}), stessa linea: niente funzioni nuove.',
    'The version is written in an unusual way: I cannot judge it, it stays where it is.':
        'Versione scritta in modo strano: non so giudicarla, resta ferma.',
    'It is a component of a module (a program or a patched launcher): update it by hand after trying it. Here it is only reported.':
        'È un componente di un modulo (un programma o un lanciatore con patch): si aggiorna a mano dopo averlo provato. Qui lo segnalo soltanto.',
    'I cannot tell where it comes from: it stays where it is.':
        'Non capisco da dove viene: resta fermo.',
    'Unknown type: it stays where it is.':
        'Tipo sconosciuto: resta fermo.',
    'The check broke: it stays where it is.':
        'Il controllo si è rotto: resta fermo.',
    'The folder check does not add up: I leave it and ask you to look.':
        'Il controllo dello scope non torna: resto ferma e faccio guardare.',
    'The content is the same as before: only the number changes.':
        'Contenuto identico a prima: cambia solo il numero, niente di nuovo dentro.',
    'There is a new program inside ({name}): look at it first.':
        "C'è un programma nuovo dentro ({name}): da guardare prima.",
    'I could not check it properly: it stays where it is.':
        'Non sono riuscita a controllare bene: resta fermo.',
    'I could not download it to check it: try again when you are online.':
        'Non sono riuscita a scaricarla per controllarla: riprova quando sei online.',
    'The check stopped halfway: it stays where it is.':
        'Il controllo si è interrotto a metà: resta fermo.',
    # --- DeepSeek Harness and OpenClaw, served again ---
    'OpenClaw configuration updated':
        'Configurazione di OpenClaw aggiornata',
    'OpenClaw configuration not present: nothing rendered for it':
        'Configurazione di OpenClaw assente: non ho generato nulla per lui',
    'OpenClaw instructions aligned in {path}':
        'Istruzioni di OpenClaw allineate in {path}',
    'OpenClaw instructions at {path} left untouched ({error})':
        'Istruzioni di OpenClaw in {path} lasciate come sono ({error})',
    "OpenClaw instructions at {path}: the managed block's markers are incomplete, left untouched":
        'Istruzioni di OpenClaw in {path}: i segnaposto del blocco gestito sono incompleti, lasciate come sono',
    'OpenClaw instructions at {path} left untouched: safety backup failed ({error})':
        'Istruzioni di OpenClaw in {path} lasciate come sono: la copia di sicurezza non è riuscita ({error})',
    'OpenClaw reads the canonical AGENTS.md from {count} agent workspace(s)':
        "OpenClaw legge l'AGENTS.md canonico da {count} spazi di lavoro di agenti",
    "OpenClaw's AGENTS.md is not aligned in {count} workspace(s): {paths}.":
        "L'AGENTS.md di OpenClaw non è allineato in {count} spazi di lavoro: {paths}.",
    "OpenClaw declares workspace folder(s) that don't exist yet: {paths}.":
        'OpenClaw dichiara cartelle di lavoro che non esistono ancora: {paths}.',
    "Open OpenClaw once on each agent: it creates the folder, and the next 'nexgen sync' adds the block.":
        "Apri OpenClaw una volta su ogni agente: crea la cartella, e il prossimo 'nexgen sync' aggiunge il blocco.",
    "Could not read OpenClaw's instructions at {path}: {error}":
        'Non riesco a leggere le istruzioni di OpenClaw in {path}: {error}',
    "Workspace folders OpenClaw declares but don't exist yet: {paths}":
        'Cartelle di lavoro che OpenClaw dichiara ma non esistono ancora: {paths}',
    'OpenClaw has no hook the engine registers: its guardrail plugin was removed, and the reminder went with it. Save by hand at the end of a session':
        'OpenClaw non ha un gancio che il motore registri: il suo plugin di guardia è stato tolto e il promemoria con lui. Salva a mano a fine sessione',
    "Move your own lines elsewhere and let 'nexgen sync' link {canon}, or keep this file and accept that "
    "{cli_name} does not load the canonical rules.":
        "Sposta altrove le tue righe e lascia che 'nexgen sync' colleghi {canon}, oppure tieni questo file e "
        "accetta che {cli_name} non carichi le regole canoniche.",
    "linked in {profiles}": "collegati in {profiles}",
    "not linked yet in {profiles} ('nexgen sync' links them)":
        "non ancora collegati in {profiles} (li collega 'nexgen sync')",
    "no hook bridge in {profiles}, so save by hand there: it is an optional package, add it with "
    "'dsh plugin --profile <name> add {package}@<v> {protocol}@<v>' (<v> is what 'dsh --version' prints), "
    "then 'nexgen sync'":
        "nessun ponte per i ganci in {profiles}, quindi lì salva a mano: è un pacchetto opzionale, aggiungilo con "
        "'dsh plugin --profile <nome> add {package}@<v> {protocol}@<v>' (<v> è quello che stampa 'dsh --version'), "
        "poi 'nexgen sync'",
    "any profile": "nessun profilo",
    "[save reminders] dsh: would link them in profiles {profiles}":
        "[save reminders] dsh: li collegherebbe nei profili {profiles}",
    "[save reminders] dsh: would remove them from profiles {profiles}":
        "[save reminders] dsh: li toglierebbe dai profili {profiles}",
    "served: {served}": "serviti: {served}",
    "not created yet: {missing} (served at the first sync after the harness creates them)":
        "non ancora creati: {missing} (serviti alla prima sync dopo che la harness li crea)",
    "sdk-minimal owns a complete tree of its own and is not served":
        "sdk-minimal ha un albero tutto suo e non viene servito",
    'instruction pointer {path} not aligned ({error}): {cli} reads the canonical rules only through a symlink, and a copy would stop following them':
        'Puntatore istruzioni {path} non allineato ({error}): {cli} legge le regole canoniche solo attraverso un symlink, e una copia smetterebbe di seguirle',
    "{cli_name}'s user-global instructions ({pointer_file}) are a real file, so {cli_name} reads those instead of the canonical AGENTS.md. The engine leaves it alone.":
        "Le istruzioni user-global di {cli_name} ({pointer_file}) sono un file vero, quindi {cli_name} legge quelle invece degli AGENTS.md canonici. Il motore lo lascia com'è.",
    # --- Restored with the DeepSeek Harness / OpenClaw runtimes ---
    "Run 'nexgen sync' to rewrite the managed block; the text outside it is yours and is never touched.":
        "Lancia 'nexgen sync' per riscrivere il blocco gestito; il testo fuori dal blocco e' tuo e non viene mai toccato.",
    # --- Restored with the DeepSeek Harness / OpenClaw runtimes ---
    'error: unrecognized option {option}':
        'errore: opzione non riconosciuta {option}',
    'Did you mean {option}?':
        'Intendevi {option}?',
    "Run '{command} --help' to see the options it has.":
        "Lancia '{command} --help' per vedere le opzioni che ha.",
    'Also list the states each module supports':
        'Elenca anche gli stati che ogni modulo supporta',
    "show program's version number and exit":
        'mostra la versione ed esce',
    'The release rules, callable from CI and from the command line.':
        'Le regole di rilascio, richiamabili dalla CI e dalla riga di comando.',
    'Do VERSION and the tag agree?':
        'VERSION e il tag coincidono?',
    'Everything a release needs to be true before tagging':
        'Tutto ciò che deve essere vero prima di mettere il tag',
    "Bump, merge, tag, publish and sync in one command (see 'ship --help')":
        "Aggiorna la versione, unisce, mette il tag, pubblica e riallinea in un solo comando (vedi 'ship --help')",
    'Which commit range needs to be scanned':
        'Quale intervallo di commit va controllato',
    'already published ref; absent means full ancestry':
        'riferimento già pubblicato; se manca si controlla tutta la storia',
    'Has the tagged commit passed the checks main requires?':
        'Il commit col tag ha superato i controlli che main richiede?',
    'seconds to wait for a required check that has not reported yet':
        'secondi da aspettare per un controllo richiesto che non ha ancora risposto',
    'Compute next semver version':
        'Calcola la prossima versione semver',
    'Bump version files in repository':
        'Aggiorna i file di versione nel repository',
    'patch, minor, major or X.Y.Z (ignored if VERSION is already bumped)':
        'patch, minor, major oppure X.Y.Z (ignorato se VERSION è già aggiornato)',
    'one line added on top of the Unreleased notes':
        'una riga aggiunta in cima alle note non ancora rilasciate',
    "also run 'nexgen update --yes' and doctor on this machine":
        "lancia anche 'nexgen update --yes' e il doctor su questa macchina",
    'the development checkout (default: the git repository of the current directory)':
        'la copia di sviluppo (predefinita: il repository git della cartella corrente)',
    'seconds between polls':
        "secondi tra un controllo e l'altro",
    'One command from `developer` to a published, signed release.':
        'Un solo comando da `developer` a una versione pubblicata e firmata.',
    'Governed local lane: read-only, tools chosen by the engine, receipts on the audit log.':
        'Corsia locale governata: sola lettura, strumenti scelti dal motore, ricevute nel registro di controllo.',
    'A directory containing {manifest} is a module. Adding it registers it for THIS machine only, because a checkout exists where it exists.':
        'Una cartella che contiene {manifest} è un modulo. Aggiungerla la registra solo per QUESTA macchina, perché una copia esiste dove si trova.',
    "No skill named {names} is shipped by the engine: see the list with 'nexgen skills adopt'.":
        "Il motore non include nessuna skill chiamata {names}: guarda l'elenco con 'nexgen skills adopt'.",
    'Skipped (does not apply here):':
        'Saltati (non valgono su questa macchina):',
    'Connectors that wait for a key were not checked: {parts}':
        'I connettori che aspettano una chiave non sono stati controllati: {parts}',
    "Not offered: Orca stopped at the first refusal. Run these from a bot's chat:":
        'Non proposti: Orca si è fermato al primo rifiuto. Lancia questi comandi dalla chat di un bot:',
    "--targets is required: a comma-separated CLI list or the literal 'all'":
        "--targets è obbligatorio: un elenco di CLI separate da virgola oppure la parola 'all'",
    'unknown target(s): {unknown} (known: {known})':
        'destinazioni sconosciute: {unknown} (note: {known})',
    '--targets selected no runtime':
        '--targets non ha scelto nessun assistente',
    "'{name}' is not a safe manifest key (letters, digits, dot, dash, underscore)":
        "'{name}' non è un nome valido per il manifest (lettere, cifre, punto, trattino, sottolineatura)",
    'give exactly one of --command/--url':
        'indica una sola tra --command e --url',
    '--command must be a plain string':
        '--command deve essere un testo semplice',
    '--url must be an http(s) URL':
        '--url deve essere un indirizzo http(s)',
    '--auth-env only applies to an http server: with --command it would be silently dropped. Pass credentials through --env instead.':
        '--auth-env vale solo per un server http: con --command verrebbe ignorato in silenzio. Passa le credenziali con --env.',
    '--env only applies to a stdio server: with --url it would be silently dropped. Pass headers via --auth-env.':
        '--env vale solo per un server stdio: con --url verrebbe ignorato in silenzio. Passa gli header con --auth-env.',
    '--auth-env must name a real environment variable (letters, digits, underscore)':
        "--auth-env deve nominare una vera variabile d'ambiente (lettere, cifre, sottolineatura)",
    '--readonly only means something behind the gateway (the default), not with --eager':
        '--readonly ha senso solo dietro il gateway (il predefinito), non con --eager',
    'refused: {reason}':
        'rifiutato: {reason}',
    "'{name}' is already declared in the manifest: edit it by hand.":
        "'{name}' è già dichiarato nel manifest: modificalo a mano.",
    "'{name}' is retired: remove it from retired_servers first if you really mean to bring it back.":
        "'{name}' è ritirato: toglilo prima da retired_servers se vuoi davvero riportarlo.",
    "dry run (nothing written). Stub to add under 'servers:':\n{stub}":
        "prova a vuoto (non è stato scritto niente). Bozza da aggiungere sotto 'servers:':\n{stub}",
    '--env entries must be KEY=VALUE, got {pair}':
        'le voci di --env devono essere CHIAVE=VALORE, ricevuto {pair}',
    '{key}=${{...}} must name a real environment variable (letters, digits, underscore)':
        "{key}=${{...}} deve nominare una vera variabile d'ambiente (lettere, cifre, sottolineatura)",
    'the entry {key} looks like a credential: pass an environment reference instead, {key}=${{SOME_VAR}}':
        "la voce {key} sembra una credenziale: passa invece un riferimento a una variabile d'ambiente, {key}=${{SOME_VAR}}",
    'cannot read the manifest ({error}); fix it before adding':
        'non riesco a leggere il manifest ({error}); sistemalo prima di aggiungere',
    'Launcher shims, scheduler units and modules: idempotent self-repair phases; on an aligned machine they write nothing.':
        'Comandi, unità del pianificatore e moduli: fasi che si riparano da sole e si possono ripetere; su una macchina allineata non scrivono niente.',
    'The vault is not a Git repository.':
        'Il Vault non è un repository Git.',
    'Local-Only mode: no remote to compare against.':
        'Modalità solo locale: nessun remoto con cui confrontarsi.',
    "Upstream state not checked (a plan never touches the network); 'nexgen sync' fetches and fast-forwards if behind.":
        "Il remoto non è stato controllato (un piano non tocca mai la rete); 'nexgen sync' scarica e avanza se sei indietro.",
    'Git conflict or pending operation: {msg}':
        'Conflitto Git o operazione in sospeso: {msg}',
    'Resolve the Git conflict (apply is blocked until then).':
        "Risolvi il conflitto Git (finché c'è, l'allineamento è bloccato).",
    'Detached HEAD: apply would refuse to run.':
        "HEAD staccato: l'allineamento si rifiuterebbe di partire.",
    'Check out a branch before applying.':
        'Passa a un ramo prima di allineare.',
    "Uncommitted changes on {count} tracked files (apply auto-commits the engine's own files, everything else blocks it).":
        "Modifiche non registrate su {count} file tracciati (l'allineamento registra da solo i file del motore, tutto il resto lo blocca).",
    'Commit or stash the pending changes.':
        'Registra o metti da parte le modifiche in sospeso.',
    'The vault directory does not exist; nothing else was probed.':
        'La cartella del Vault non esiste; non è stato controllato altro.',
    'MCP':
        'MCP',
    'skill':
        'skill',
    'plugin':
        'plugin',
    'Plugins installed by the harnesses (their own command updates them)':
        'Plugin installati dagli assistenti (li aggiorna il loro comando)',
    'No harness on this machine reports a plugin.':
        'Nessun assistente di questa macchina riporta un plugin.',
    "{problem}: that harness' plugins are not listed":
        "{problem}: i plugin di quell'assistente non sono elencati",
    '{harness}: disabled':
        '{harness}: disattivato',
    '~/.claude/CLAUDE.md holds your own instructions, so Claude Code reads those instead of the canonical AGENTS.md. The engine leaves that file alone.':
        "~/.claude/CLAUDE.md contiene istruzioni tue, quindi Claude Code legge quelle invece dell'AGENTS.md canonico. Il motore non tocca quel file.",
    "OpenCode's global AGENTS.md scope file points elsewhere ({scope}).":
        'Il file AGENTS.md globale di OpenCode punta altrove ({scope}).',
    "Run 'nexgen sync' to restore it to canonical.":
        "Lancia 'nexgen sync' per riportarlo al canonico.",
    '~/.claude/CLAUDE.md is missing: Claude Code reads no instructions ({claude_file}).':
        '~/.claude/CLAUDE.md manca: Claude Code non legge nessuna istruzione ({claude_file}).',
    "Run 'nexgen sync' to write the pointer to {canon}.":
        "Lancia 'nexgen sync' per scrivere il puntatore a {canon}.",
    '~/.claude/CLAUDE.md is a symlink that does not name the canonical AGENTS.md file.':
        "~/.claude/CLAUDE.md è un collegamento che non indica l'AGENTS.md canonico.",
    "Run 'nexgen sync' to put the pointer at that path.":
        "Lancia 'nexgen sync' per mettere il puntatore a quel percorso.",
    'The pointer in ~/.claude/CLAUDE.md names a path that is not the canonical AGENTS.md.':
        "Il puntatore in ~/.claude/CLAUDE.md indica un percorso che non è l'AGENTS.md canonico.",
    "Run 'nexgen sync' to refresh the pointer.":
        "Lancia 'nexgen sync' per aggiornare il puntatore.",
    "OpenCode's global AGENTS.md is a real file, not the canonical pointer (private derivative?). V2 loads this file, not the 'instructions' array.":
        "L'AGENTS.md globale di OpenCode è un file vero, non il puntatore canonico (una derivazione privata?). La V2 carica questo file, non l'elenco 'instructions'.",
    "Verify it references the canonical bootstrap, or restore the pointer with 'nexgen sync'.":
        "Controlla che richiami l'avvio canonico, oppure ripristina il puntatore con 'nexgen sync'.",
    'OpenCode is installed but its global AGENTS.md scope file is missing ({scope}).':
        'OpenCode è installato ma manca il suo file AGENTS.md globale ({scope}).',
    'OpenCode V2 loads the canonical AGENTS.md scope file':
        'OpenCode V2 carica il file AGENTS.md canonico',
    "OpenCode's global AGENTS.md scope file references the canonical bootstrap":
        "Il file AGENTS.md globale di OpenCode richiama l'avvio canonico",
    "Could not read OpenCode's global AGENTS.md scope file: {error}":
        'Non riesco a leggere il file AGENTS.md globale di OpenCode: {error}',
    'Module catalog valid with {count} modules ({external} external)':
        'Catalogo dei moduli valido: {count} moduli ({external} esterni)',
    "'{mid}' is declared but not in the catalog":
        "'{mid}' è dichiarato ma non è nel catalogo",
    "'{mid}' declares state '{state}', not supported by the catalog ({supported})":
        "'{mid}' dichiara lo stato '{state}', che il catalogo non supporta ({supported})",
    'The module state file declares things the catalog does not: {problems}':
        'Il file degli stati dei moduli dichiara cose che il catalogo non ha: {problems}',
    "Run 'nexgen modules list --all' to see the supported states and fix modules.state.yaml.":
        "Lancia 'nexgen modules list --all' per vedere gli stati supportati e correggi modules.state.yaml.",
    'The module catalog is invalid: {error}':
        'Il catalogo dei moduli non è valido: {error}',
    'Fix agent-universal-layer/modules/modules.yaml and rerun the sync.':
        "Correggi agent-universal-layer/modules/modules.yaml e rilancia 'nexgen sync'.",
    'The per-machine module state could not be read: {error}':
        'Non riesco a leggere gli stati dei moduli di questa macchina: {error}',
    'Module readiness could not be assessed: {error}':
        'Non riesco a valutare se i moduli sono pronti: {error}',
    "Module '{mid}' is not ready: {problems}":
        "Il modulo '{mid}' non è pronto: {problems}",
    "Module '{mid}': requirements met ({detail})":
        "Modulo '{mid}': requisiti soddisfatti ({detail})",
    "Module '{mid}' healthy: {detail}":
        "Modulo '{mid}' in salute: {detail}",
    "Module '{mid}' installed but not working: {detail}":
        "Modulo '{mid}' installato ma non funziona: {detail}",
    'Host: {host}':
        'Macchina: {host}',
    "Declare or change states with 'nexgen modules set <module> <state>'; possible states per module are listed by 'nexgen modules list --all'.":
        "Dichiara o cambia gli stati con 'nexgen modules set <modulo> <stato>'; gli stati possibili per ogni modulo li elenca 'nexgen modules list --all'.",
    "module '{module}' picked up from {repo} for host {host} ({path})":
        "modulo '{module}' preso da {repo} per la macchina {host} ({path})",
    'this machine only':
        'solo questa macchina',
    'every machine sharing the vault':
        'ogni macchina che condivide il Vault',
    'scope: {scope} ({note})':
        'ambito: {scope} ({note})',
    'It stays absent until you declare it: nexgen modules set {module} local':
        'Resta assente finché non lo dichiari: nexgen modules set {module} local',
    'no longer picked up: {repo} ({path})':
        'non è più preso: {repo} ({path})',
    "module '{module}' set to '{state}' ({path})":
        "modulo '{module}' impostato a '{state}' ({path})",
    'No modules found: the catalog is missing or unreadable.':
        'Nessun modulo trovato: il catalogo manca o non si legge.',
    '{repo} is not registered on this host':
        '{repo} non è registrato su questa macchina',
    "unknown module '{module}'. Known: {known}":
        "modulo '{module}' sconosciuto. Noti: {known}",
    "module '{module}' does not support state '{state}'. Supported: {supported}":
        "il modulo '{module}' non supporta lo stato '{state}'. Supportati: {supported}",
    'declared scope: host':
        'ambito dichiarato: macchina',
    'forced with --here':
        'forzato con --here',
    '(this machine only: {host} - {why})':
        '(solo questa macchina: {host} - {why})',
    'Could not write the state: {error}':
        'Non riesco a scrivere lo stato: {error}',
    "Run 'nexgen doctor' to check the engine files, then retry.":
        "Lancia 'nexgen doctor' per controllare i file del motore, poi riprova.",
    'The role files are not valid.':
        'I file dei ruoli non sono validi.',
    'Check the pack or role name and run the command again.':
        'Controlla il nome del pacchetto o del ruolo e rilancia il comando.',
    'The Vault folder {path} does not exist.':
        'La cartella del Vault {path} non esiste.',
    "Run 'nexgen init' to set this machine up, or point KNOWLEDGE_VAULT_PATH at the right folder.":
        "Lancia 'nexgen init' per preparare questa macchina, oppure punta KNOWLEDGE_VAULT_PATH alla cartella giusta.",
    'Fix the manifest named above (its backup sits beside it), then run the command again.':
        'Correggi il manifest indicato sopra (il suo backup è accanto), poi rilancia il comando.',
    'Engine environment: {detail}.':
        'Ambiente del motore: {detail}.',
    'Plan for {vault} (engine {version}, branch {branch}, commit {commit})':
        'Piano per {vault} (motore {version}, ramo {branch}, commit {commit})',
    'Every essential library can be imported.':
        'Ogni libreria essenziale si può importare.',
    'This engine is installed as a package: its own environment is the runtime.':
        'Questo motore è installato come pacchetto: il suo ambiente è quello in uso.',
    'STOP: --dry-run and --apply contradict each other; pick one.':
        'STOP: --dry-run e --apply si contraddicono; scegline una.',
    'DRIFT: an apply would change or unblock the following:':
        'DIFFERENZE: un allineamento cambierebbe o sbloccherebbe questo:',
    '  aligned: {line}':
        '  allineato: {line}',
    '  needs attention: {line}':
        '  richiede attenzione: {line}',
    '  not checked here: {line}':
        '  non controllato qui: {line}',
    'Missing: {names}':
        'Mancano: {names}',
    "The private config now has uncommitted changes; publish them with 'nexgen vault push {file}'.":
        "La configurazione privata ha modifiche non registrate; pubblicale con 'nexgen vault push {file}'.",
    'the private config could not be read ({path}): {error}':
        'la configurazione privata non si riesce a leggere ({path}): {error}',
    'the private config says maintainer: true ({path})':
        'la configurazione privata dice maintainer: true ({path})',
    'the private config does not say maintainer: true ({path})':
        'la configurazione privata non dice maintainer: true ({path})',
    "no git signing key is configured on this machine (git config user.signingkey, or the keyring's default secret key)":
        'su questa macchina non è configurata nessuna chiave di firma git (git config user.signingkey, o la chiave segreta predefinita del portachiavi)',
    '{tool} did not answer within {seconds} seconds, so the signing key was not checked: try again':
        '{tool} non ha risposto entro {seconds} secondi, quindi la chiave di firma non è stata controllata: riprova',
    'the signing key {key} is a listed release signer':
        'la chiave di firma {key} è tra i firmatari delle versioni',
    'the signing key {key} is not in {file} of the installed engine':
        'la chiave di firma {key} non è in {file} del motore installato',
    'Read-only KnowledgeVault lifecycle audit.':
        'Controllo di sola lettura del ciclo di vita del KnowledgeVault.',
    'YYYY-MM-DD, defaults to today.':
        'AAAA-MM-GG, di default oggi.',
    '... +{remaining} more':
        '... +{remaining} altri',
    'OK':
        'OK',
    'KnowledgeVault lifecycle audit':
        'Controllo del ciclo di vita del KnowledgeVault',
    'Date: {date}':
        'Data: {date}',
    'Markdown notes: {count}':
        'Note Markdown: {count}',
    'Relaxed prefixes: {names}':
        'Prefissi con regole allentate: {names}',
    'Generated dirs: {names}':
        'Cartelle generate: {names}',
    'Status counts: {counts}':
        'Conteggio degli stati: {counts}',
    'This is an audit list, not an automatic deletion list.':
        'Questo è un elenco da controllare, non un elenco da cancellare in automatico.',
    '{lines} lines':
        '{lines} righe',
    'Generated or bulky payloads':
        'Contenuti generati o voluminosi',
    'No frontmatter outside accepted generated paths':
        'Senza intestazione fuori dai percorsi generati ammessi',
    'Missing status':
        'Stato mancante',
    'Missing type outside relaxed prefixes':
        'Tipo mancante fuori dai prefissi allentati',
    'Missing review/update date outside relaxed prefixes':
        'Data di revisione o aggiornamento mancante fuori dai prefissi allentati',
    'Non-standard status outside relaxed prefixes':
        'Stato non standard fuori dai prefissi allentati',
    'Stale by review date':
        'Vecchie secondo la data di revisione',
    'Large notes':
        'Note lunghe',
    'Historical or superseded hints near top':
        'Segnali di nota storica o superata in cima',
    'Handoff notes still in the vault (delete once the task is done, per AGENTS.md)':
        'Note di passaggio ancora nel Vault (da cancellare a lavoro finito, come dice AGENTS.md)',
    "Run 'nexgen doctor' for full diagnosis · 'nexgen modules list' for module matrix":
        "Lancia 'nexgen doctor' per la diagnosi completa · 'nexgen modules list' per la matrice dei moduli",
    'No MCP servers configured outside the manifest':
        'Nessun server MCP configurato fuori dal manifest',
    'Every secret reference in the manifest resolves on this machine':
        'Ogni riferimento a un segreto nel manifest si risolve su questa macchina',
    'MCP servers configured outside the manifest (kept, never removed): {parts}':
        'Server MCP configurati fuori dal manifest (tenuti, mai tolti): {parts}',
    "Adopt them with 'nexgen import --from <cli>' or declare them in mcp/manifest.yaml; add them to orphans_allowlist if they are legitimate.":
        "Adottali con 'nexgen import --from <cli>' o dichiarali in mcp/manifest.yaml; mettili in orphans_allowlist se sono voluti.",
    'No unacknowledged MCP orphans ({count} allowlisted)':
        'Nessun server MCP orfano non riconosciuto ({count} ammessi)',
    'MCP servers reference secrets this machine does not provide: {parts}':
        'Dei server MCP citano segreti che questa macchina non ha: {parts}',
    "Wire them with 'nexgen-secrets set <name>' (shared) or 'set-host <name>' (this host), then materialize.":
        "Collegali con 'nexgen-secrets set <nome>' (condiviso) o 'set-host <nome>' (solo questa macchina), poi materializzali.",
    'The MCP manifest could not be read, so secret references were not checked.':
        'Il manifest MCP non si è potuto leggere, quindi i riferimenti ai segreti non sono stati controllati.',
    'Some declared MCP dependencies are not provisioned yet: {problems}':
        'Alcune dipendenze MCP dichiarate non sono ancora pronte: {problems}',
    "Git-kind dependencies are provisioned lazily at the first server load; run 'nexgen sync' once (or use the server) to provision them.":
        "Le dipendenze di tipo git si preparano al primo caricamento del server; lancia 'nexgen sync' una volta (o usa il server) per prepararle.",
    'Every manifest server in Claude Desktop carries the Desktop allow flag':
        'Ogni server del manifest in Claude Desktop ha il permesso Desktop',
    'All declared MCP dependencies are satisfied on this machine':
        'Tutte le dipendenze MCP dichiarate sono soddisfatte su questa macchina',
    "Claude Desktop is allowed a server that is not declared read-only (the app has no guardrail hooks): {names}. Use 'readonly: true' if it cannot write, or 'desktop_allow: write' if it must.":
        "A Claude Desktop è permesso un server non dichiarato di sola lettura (l'app non ha ganci di protezione): {names}. Usa 'readonly: true' se non può scrivere, o 'desktop_allow: write' se deve.",
    "Set 'readonly: true' on those entries only if they really cannot write, otherwise set 'desktop_allow: write'.":
        "Metti 'readonly: true' su quelle voci solo se davvero non possono scrivere, altrimenti metti 'desktop_allow: write'.",
    'Claude Desktop never launched here: no allowlist to check':
        'Claude Desktop non è mai stato avviato qui: nessun elenco di permessi da controllare',
    'Claude Desktop runs manifest servers without the Desktop allow flag (no guardrail hooks there): {names}':
        'Claude Desktop usa dei server del manifest senza il permesso Desktop (lì non ci sono ganci di protezione): {names}',
    "Set 'desktop_allow: true' with 'readonly: true' for a read-only server, 'desktop_allow: write' for one that writes, or remove them from the Desktop config with the app closed.":
        "Metti 'desktop_allow: true' con 'readonly: true' per un server di sola lettura, 'desktop_allow: write' per uno che scrive, oppure toglili dalla configurazione di Desktop con l'app chiusa.",
    'Write access in Claude Desktop: {names}':
        'Accesso in scrittura in Claude Desktop: {names}',
    'The MCP manifest could not be read, so declared dependencies were not checked.':
        'Il manifest MCP non si è potuto leggere, quindi le dipendenze dichiarate non sono state controllate.',
    'The MCP manifest could not be read, so the Desktop allowlist was not checked.':
        "Il manifest MCP non si è potuto leggere, quindi l'elenco dei permessi Desktop non è stato controllato.",
    'Could not read the Claude Desktop config: {error}':
        'Non riesco a leggere la configurazione di Claude Desktop: {error}',
    'This machine is not declared as a server.': 'Questa macchina non è dichiarata come server.',
    "On this machine, use 'nexgen stack up'.": "Su questa macchina usa 'nexgen stack up'.",
    'Would rebuild {service}': 'Ricostruirei {service}',
    'Check the deployment and retry.': 'Controlla il rilascio e riprova.',
    'Check the module and retry.': 'Controlla il modulo e riprova.',
    "Would pick up module '{module}' from {repo}": "Registrerei il modulo '{module}' da {repo}",
    'Would stop picking up {repo}': 'Smetterei di registrare {repo}',
    "Would set module '{module}' to '{state}'": "Imposterei il modulo '{module}' su '{state}'",
    'Would record the role: {role}': 'Registrerei il ruolo: {role}',
    'Choose a known role.': 'Scegli un ruolo disponibile.',
    'Check the state directory permissions.': 'Controlla i permessi della cartella di stato.',
    'Choose a known service.': 'Scegli un servizio disponibile.',
    'Would start: {names}': 'Avvierei: {names}',
    'Check the services and retry.': 'Controlla i servizi e riprova.',
    'Would check or provision the engine runtime at {path}':
        "Controllerei o preparerei l'ambiente del motore in {path}",
    'Check the runtime and retry.': "Controlla l'ambiente del motore e riprova.",
    'Would fetch and update the data repository; upstream state is not checked.':
        'Scaricherei e aggiornerei i dati; lo stato remoto non è stato controllato.',
    'Check the plan and retry.': 'Controlla il piano e riprova.',
    'no trust anchor in the installed tree ({file} is missing)':
        "nessun punto di fiducia nell'albero installato (manca {file})",
    # The `nexgen info` screen.
    'AI OPERATING LAYER': "LIVELLO OPERATIVO PER L'IA",
    'One Canonical Source. Any Agent. Always in Sync.': 'Una sola fonte. Qualsiasi assistente. Sempre allineati.',
    'BEHAVIOR': 'COMPORTAMENTO',
    'CONFIGURATION': 'CONFIGURAZIONE',
    'MEMORY': 'MEMORIA',
    'Host:': 'Macchina:',
    '{count} notes': '{count} note',
    'PLANES & RUNTIMES': 'PIANI E ASSISTENTI',
    'Behavior': 'Comportamento',
    'Configuration': 'Configurazione',
    'Memory': 'Memoria',
    'AGENTS.md canonical bootstrap (universal rules)': 'AGENTS.md, le regole universali',
    '{count} Target Runtimes ({runtimes})': '{count} assistenti di destinazione ({runtimes})',
    'KnowledgeVault (CAS per-section lock, Git versioned)': 'KnowledgeVault (blocco per sezione, versionato in Git)',
    'MODULES (CATALOG & PER-MACHINE STATE)': 'MODULI (CATALOGO E STATO DI QUESTA MACCHINA)',
    'Active': 'Attivi',
    'Standby/Off': 'In attesa o spenti',
    'State': 'Stato',
    "No modules declared yet (run 'nexgen modules list')": "Nessun modulo dichiarato (lancia 'nexgen modules list')",
    'SECURITY & DIAGNOSTICS': 'SICUREZZA E DIAGNOSI',
    'Secrets Store': 'Chiavi',
    'Health/Doctor': 'Salute',
    'Fix what the message says, then run the same command again.': 'Correggi ciò che dice il messaggio, poi rilancia lo stesso comando.',
    "List the servers on trial with 'nexgen mcp trials'.": "Elenca i server in prova con 'nexgen mcp trials'.",
    '{name}: the trial would end. Nothing was written.': '{name}: la prova finirebbe. Non è stato scritto niente.',
    '{name} would be on trial for {hours:g}h on this machine only. Nothing was written.': '{name} sarebbe in prova per {hours:g} ore solo su questa macchina. Non è stato scritto niente.',
    "Run 'nexgen doctor' to see what is wrong, then run 'nexgen mcp check' again.": "Lancia 'nexgen doctor' per vedere cosa non va, poi rilancia 'nexgen mcp check'.",
    'Stopped at the time limit of {seconds:g}s with checks left.': 'Fermato al tetto di tempo di {seconds:g} secondi con controlli ancora da fare.',
    "{count} check(s) failed: see 'results'.": "{count} controlli falliti: vedi 'results'.",
    'With --json: the most the whole check may take (default 300 seconds)': "Con --json: il tempo massimo dell'intero controllo (predefinito 300 secondi)",
    "would materialize '{name}' into the library": "materializzerebbe '{name}' nella libreria",
    "would create the view of '{name}' for {target}": "creerebbe la vista di '{name}' per {target}",
    "would remove the view of '{name}' from {folder}": "toglierebbe la vista di '{name}' da {folder}",
    'would regenerate the skill index': "rigenererebbe l'indice delle skill",
    "Run 'nexgen doctor' to see what is wrong with the skills manifest, then run the command again.": "Lancia 'nexgen doctor' per vedere cosa non va nel manifest delle skill, poi rilancia il comando.",
    'Nothing would change.': 'Non cambierebbe niente.',
    "{count} skill(s) were not synced: see 'actions'.": "{count} skill non sincronizzate: vedi 'actions'.",
    "See the list with 'nexgen skills adopt --json', then run the command again.": "Guarda l'elenco con 'nexgen skills adopt --json', poi rilancia il comando.",
    'The engine ships no skill named {names}.': 'Il motore non distribuisce nessuna skill chiamata {names}.',
    'Run it with --dry-run to look, or with --apply to write.': 'Lancialo con --dry-run per guardare, o con --apply per scrivere.',
    'The live config of {cli} cannot be read.': 'La configurazione di {cli} non si legge.',
    'Confirm the deletion': 'Conferma la cancellazione',
    "List the branches with 'nexgen vault quarantine', then run the command again.": "Elenca i rami con 'nexgen vault quarantine', poi rilancia il comando.",
    "There is no quarantine branch named '{branch}'.": "Non c'è un ramo di quarantena chiamato '{branch}'.",
    'Would delete {branch}, with {count} commit(s) that are not on main. Nothing was changed.': 'Cancellerebbe {branch}, con {count} commit che non sono su main. Non è stato cambiato niente.',
    'Not deleted: removing a branch needs an explicit confirmation.': 'Non cancellato: togliere un ramo richiede una conferma esplicita.',
    'Look first with --dry-run, then repeat the command with --yes.': 'Guarda prima con --dry-run, poi ripeti il comando con --yes.',
    "Run 'nexgen stack status' to see the services and Docker.": "Lancia 'nexgen stack status' per vedere i servizi e Docker.",
    'Some services did not stop: {names}': 'Alcuni servizi non si sono fermati: {names}',
    'Would stop: {names}. Nothing was changed.': 'Fermerebbe: {names}. Non è stato cambiato niente.',
    "Run 'nexgen config authoritative_remote <name>' with the name of a Git remote of the Vault.": "Lancia 'nexgen config authoritative_remote <nome>' con il nome di un remoto Git del Vault.",
    'The remote name is empty.': 'Il nome del remoto è vuoto.',
    "The authoritative remote would be '{remote}' (now: {previous}). Nothing was written.": "Il remoto autorevole diventerebbe '{remote}' (ora: {previous}). Non è stato scritto niente.",
    "The core names skills your skills.manifest.yaml does not declare yet: run 'nexgen doctor --fix' to add them, then 'nexgen sync'.": "Il nucleo nomina skill che il tuo skills.manifest.yaml non dichiara ancora: lancia 'nexgen doctor --fix' per aggiungerle, poi 'nexgen sync'.",
    'The skills manifest declares every skill this engine ships.': 'Il manifest delle skill dichiara tutte le skill di questo motore.',
    'The skills manifest does not declare these engine skills: {names}.': 'Il manifest delle skill non dichiara queste skill del motore: {names}.',
    "Run 'nexgen doctor --fix --dry-run' to see the change, then 'nexgen doctor --fix' and 'nexgen sync'.": "Lancia 'nexgen doctor --fix --dry-run' per vedere cosa cambia, poi 'nexgen doctor --fix' e 'nexgen sync'.",
    "Added the engine skill '{name}' to {file}, with the targets of the example.": "Aggiunta la skill del motore '{name}' a {file}, con i bersagli dell'esempio.",
    "'{owner}' is on and its skill '{skill}' is off. To turn it on: nexgen skill target {skill} --cli claude on (repeat for each CLI you use).": "'{owner}' è acceso e la sua skill '{skill}' è spenta. Per accenderla: nexgen skill target {skill} --cli claude on (ripeti per ogni CLI che usi).",
    'With --fix: list what it would change and write nothing': 'Con --fix: elenca cosa cambierebbe e non scrive niente',
    "'--dry-run' previews '--fix': without it the doctor only reads, so there is nothing to preview.": "'--dry-run' è l'anteprima di '--fix': senza, il doctor legge soltanto e non c'è niente da vedere in anteprima.",
    "Run 'nexgen doctor --fix --dry-run', or 'nexgen doctor' to read.": "Lancia 'nexgen doctor --fix --dry-run', oppure 'nexgen doctor' per leggere.",
    "'--fix' would change nothing.": "'--fix' non cambierebbe niente.",
    'Automatic remedy for [{id}]: {message}': 'Rimedio automatico per [{id}]: {message}',
    "Would remove '{name}' from modules.state.yaml: the module catalog does not declare it.": "Toglierei '{name}' da modules.state.yaml: il catalogo dei moduli non lo dichiara.",
    'Engine: {path}': 'Motore: {path}',
    'Data:   {path}': 'Dati:   {path}',
    'Current: v{version}': 'Installata: v{version}',
    'Channel: {channel}': 'Canale: {channel}',
    'Target:  {label} (VERSION {version}; {detail})': 'Arrivo:  {label} (VERSION {version}; {detail})',
    'Latest released target: {ref}': 'Ultima versione pubblicata: {ref}',
    'NeXgen Engine is already at {label}.': 'NeXgen Engine è già a {label}.',
    'v{current} is ahead of the newest release ({ref}): nothing to update to. Expected on a pre-release; the next published release will be picked up.': "v{current} è più avanti dell'ultima versione pubblicata ({ref}): niente da aggiornare. È normale su una pre-release; la prossima versione pubblicata verrà presa.",
    'NeXgen Engine is already at the requested released version.': 'NeXgen Engine è già alla versione pubblicata richiesta.',
    'Release notes:': 'Note di versione:',
    'Commits carried by {label}:': 'Commit portati da {label}:',
    'Release signature: verified ({detail}).': 'Firma della versione: verificata ({detail}).',
    'WARNING: the signature of {ref} could not be verified: {detail}.': 'ATTENZIONE: la firma di {ref} non si è potuta verificare: {detail}.',
    'Note: the signature of {ref} could not be checked on this machine; installing anyway.': 'Nota: su questa macchina la firma di {ref} non si può controllare; installo lo stesso.',
    'Check only. No installed files or branch were changed.': 'Solo controllo. Nessun file installato né ramo è stato cambiato.',
    'Plan:': 'Piano:',
    'Update cancelled. No installed files or branch were changed.': 'Aggiornamento annullato. Nessun file installato né ramo è stato cambiato.',
    'Invalid GitHub repository.': 'Repository GitHub non valido.',
    'Realignment not verified. Check gh authentication and the merge of main into developer on GitHub.': "Riallineamento non verificato. Controlla l'autenticazione gh e il merge di main in developer su GitHub.",
    'Realignment stopped. Check the merge of main into developer on GitHub.': 'Riallineamento fermato. Controlla il merge main verso developer su GitHub.',
    'The merge answer cannot be verified. Check developer on GitHub.': 'Risposta del merge non verificabile. Controlla developer su GitHub.',
    'Developer already includes main.': 'Developer include già main.',
    'Developer realigned to main: {sha}.': 'Developer riallineato a main: {sha}.',
    '{label} path does not exist: {path}': "il percorso '{label}' non esiste: {path}",
    '{label} is not inside a Git repository: {path}': "'{label}': la cartella non è dentro un repository Git: {path}",
    "no space '{space}' in {file}": "nessuno spazio '{space}' in {file}",
    "the repository of space '{space}' could not be prepared (exit {code})": "il repository dello spazio '{space}' non si è potuto preparare (uscita {code})",
    'no VAULT_MCP_UID in {file}: run bootstrap-vps.sh first': 'manca VAULT_MCP_UID in {file}: lancia prima bootstrap-vps.sh',
    "Space '{space}' on port {port}": "Spazio '{space}' sulla porta {port}",
    'Deploy one space of spaces.yaml; without it, every space (or the single instance)': "Ricostruisce un solo spazio di spaces.yaml; senza, tutti (o l'istanza unica)",
    "Space '{space}' is on engine commit {commit}": "Lo spazio '{space}' è sul commit {commit} del motore",
    "Would rebuild space '{space}': container {container}, port {port}, repository {repository}": "Ricostruirei lo spazio '{space}': container {container}, porta {port}, repository {repository}",
    "Fix spaces.yaml in the Vault, then run '{command}' on the server.": "Correggi spaces.yaml nel Vault, poi lancia '{command}' sul server.",
    # --- Ricerca per significato (add-on Hybrid RAG) --------------------------
    "Semantic index for '{name}' is ready and current.": "L'indice semantico per '{name}' è pronto e aggiornato.",
    "Semantic search is not installed for '{name}'.": "La ricerca per significato non è installata per '{name}'.",
    "To add it, install the Hybrid RAG add-on on the server and run 'nexgen deploy vault-mcp'.": "Per aggiungerla, installa l'add-on Hybrid RAG sul server e lancia 'nexgen deploy vault-mcp'.",
    "Semantic index for '{name}' is missing or stale ({detail}).": "L'indice semantico per '{name}' manca o è obsoleto ({detail}).",
    "On the server, run 'nexgen deploy vault-mcp' and check the semantic add-on for this space.": "Sul server lancia 'nexgen deploy vault-mcp' e controlla l'add-on semantico di questo spazio.",
    "the semantic RAG add-on is missing its docker-compose.yml: {path}": "all'add-on RAG semantico manca docker-compose.yml: {path}",
    "the semantic search network could not be created (exit {code})": "la rete della ricerca semantica non si è potuta creare (uscita {code})",
    "the semantic index for space '{space}' could not be prepared (exit {code})": "l'indice semantico dello spazio '{space}' non si è potuto preparare (uscita {code})",
    "the search settings of space '{space}' could not be written: {path}": "le impostazioni di ricerca dello spazio '{space}' non si sono potute scrivere: {path}",
    # --- Spazi di memoria ----------------------------------------------------
    'Both {new} and {old} exist: the notes server refuses to serve until one is left': 'Esistono sia {new} sia {old}: il server delle note rifiuta di rispondere finché non ne resta uno',
    "Keep every rule in {new}, delete {old}, then run 'nexgen vault push'.": "Tieni tutte le regole in {new}, cancella {old}, poi lancia 'nexgen vault push'.",
    'The folder rules of the notes server are still in {old}: they are now called rooms, and the old name is read for this release only': 'Le regole di cartella del server delle note sono ancora in {old}: ora si chiamano rooms, e il nome vecchio è letto solo in questa versione',
    "First rebuild the server ('nexgen deploy vault-mcp'): an older one does not know the new name and would open every room. Then run 'git mv {old} {new}' in the Vault, make its first line 'rooms:' and run 'nexgen vault push'.": "Prima ricostruisci il server ('nexgen deploy vault-mcp'): uno più vecchio non conosce il nome nuovo e aprirebbe tutte le stanze. Poi lancia 'git mv {old} {new}' nel Vault, metti 'rooms:' come prima riga e lancia 'nexgen vault push'.",
    'first revoke the old token: its access changes': 'prima revoca il token vecchio: il suo accesso cambia',
    'There is no spaces registry yet.': "Il registro degli spazi non c'è ancora.",
    "Create the first space with 'nexgen space add <name> --title <title>'.": "Crea il primo spazio con 'nexgen space add <name> --title <title>'.",
    "There is no space named '{name}'.": "Non c'è nessuno spazio di nome '{name}'.",
    "Run 'nexgen space list' to see them.": "Esegui 'nexgen space list' per vederli.",
    "'{name}' is not a computer name": "'{name}' non è il nome di un computer",
    "use the name the computer prints with 'hostname'": "usa il nome che il computer stampa con 'hostname'",
    "'{name}' is not a space name": "'{name}' non è un nome di spazio",
    'use lowercase letters, digits and dashes': 'usa lettere minuscole, cifre e trattini',
    "The space '{name}' already exists.": "Lo spazio '{name}' esiste già.",
    "Run 'nexgen space show {name}'.": "Esegui 'nexgen space show {name}'.",
    "The company space '{name}' cannot be removed.": "Lo spazio aziendale '{name}' non si può rimuovere.",
    "Limit who gets it by writing its 'nodes:' list in spaces.yaml.": "Per limitare chi lo riceve scrivi la sua lista 'nodes:' in spaces.yaml.",
    "Role {roles} still lists the space '{name}'.": "Il ruolo {roles} elenca ancora lo spazio '{name}'.",
    'Take it out of those roles in spaces.yaml, then remove the space.': 'Toglilo da quei ruoli in spaces.yaml, poi rimuovi lo spazio.',
    "The space '{name}' is given to every computer.": "Lo spazio '{name}' è dato a tutti i computer.",
    "Replace 'nodes: all' with the list of computers in spaces.yaml, then revoke.": "Sostituisci 'nodes: all' con l'elenco dei computer in spaces.yaml, poi togli l'accesso.",
    "'{computer}' gets '{name}' from its role '{role}'.": "'{computer}' riceve '{name}' dal suo ruolo '{role}'.",
    "Change its role with 'nexgen role assign' or 'nexgen role unassign'.": "Cambia il suo ruolo con 'nexgen role assign' o 'nexgen role unassign'.",
    "There is no role named '{role}' in spaces.yaml.": "In spaces.yaml non c'è un ruolo di nome '{role}'.",
    "Declare it under 'roles:' first. Declared: {known}": "Prima dichiaralo sotto 'roles:'. Dichiarati: {known}",
    "create the token of '{computer}' for the space '{space}' ({access})": "crea il token di '{computer}' per lo spazio '{space}' ({access})",
    "type the space's address at this computer's keyboard": "scrivi l'indirizzo dello spazio alla tastiera di questo computer",
    "type the token at this computer's keyboard, never in a chat": 'scrivi il token alla tastiera di questo computer, mai in una chat',
    'align it once the Vault has arrived': 'allinealo quando il Vault è arrivato',
    "revoke the token of '{computer}' for the space '{space}': until then it still opens it": "revoca il token di '{computer}' per lo spazio '{space}': finché non lo fai lo apre ancora",
    'remove the token from this computer': 'togli il token da questo computer',
    'remove the address from this computer': "togli l'indirizzo da questo computer",
    "create the note repository and its server instance for '{space}' (port {port})": "crea il repository delle note e l'istanza del server per '{space}' (porta {port})",
    "stop the server instance of '{space}'; its repository stays": "ferma l'istanza del server di '{space}'; il repository resta",
    'publish the Vault so the other computers receive the registry': 'pubblica il Vault perché gli altri computer ricevano il registro',
    'This part of spaces.yaml is not written in a form the command can edit.': 'Questa parte di spaces.yaml non è scritta in una forma che il comando sa modificare.',
    "Edit spaces.yaml by hand, then run 'nexgen doctor'.": "Modifica spaces.yaml a mano, poi esegui 'nexgen doctor'.",
    "The line of '{computer}' under 'nodes:' cannot be edited.": "La riga di '{computer}' sotto 'nodes:' non si può modificare.",
    "'{name}' is not a connector name": "'{name}' non è un nome di connettore",
    'use letters, digits and dashes': 'usa lettere, cifre e trattini',
    "space '{name}' needs a port number": "allo spazio '{name}' serve un numero di porta",
    "add 'port: 8788', one per space": "aggiungi 'port: 8788', una per spazio",
    "space '{name}' does not say which computers get it": "lo spazio '{name}' non dice quali computer lo ricevono",
    "add 'nodes: all', 'nodes: [office-1]' or 'nodes: []'": "aggiungi 'nodes: all', 'nodes: [office-1]' o 'nodes: []'",
    "role '{role}' lists '{space}' under both read and write": "il ruolo '{role}' elenca '{space}' sia in lettura sia in scrittura",
    'keep one of the two': 'tienine uno solo',
    'no space is declared': 'nessuno spazio è dichiarato',
    "declare at least one under 'spaces:', or delete the file": "dichiarane almeno uno sotto 'spaces:', oppure cancella il file",
    "'{key}' must be a block of 'name: value' lines": "'{key}' deve essere un blocco di righe 'nome: valore'",
    'indent its entries by two spaces': 'rientra le voci di due spazi',
    "'{key}' must be a list of names": "'{key}' deve essere un elenco di nomi",
    'write it as [name-1, name-2]': 'scrivilo come [nome-1, nome-2]',
    "space '{name}' has no '{key}'": "allo spazio '{name}' manca '{key}'",
    "add '{key}: ...' under it": "aggiungi '{key}: ...' sotto",
    '{path} line {line}: {message} ({remedy})': '{path} riga {line}: {message} ({remedy})',
    "unknown key '{key}'": "chiave sconosciuta '{key}'",
    'use one of: {known}': 'usa una di: {known}',
    "spaces '{a}' and '{b}' have the same {key}": "gli spazi '{a}' e '{b}' hanno lo stesso valore per: {key}",
    'give each space its own': 'dai a ogni spazio il suo',
    "role '{role}' names the unknown space '{space}'": "il ruolo '{role}' nomina lo spazio sconosciuto '{space}'",
    "declare it under 'spaces:' or remove it from the role": "dichiaralo sotto 'spaces:' o toglilo dal ruolo",
    "computer '{computer}' has the unknown role '{role}'": "il computer '{computer}' ha il ruolo sconosciuto '{role}'",
    "declare it under 'roles:' or use one that is there": "dichiaralo sotto 'roles:' o usane uno che c'è",
    "'{key}' is written twice": "'{key}' è scritto due volte",
    'this is not valid YAML': 'questo non è YAML valido',
    'check the indentation and the punctuation of that line': 'controlla il rientro e la punteggiatura di quella riga',
    'the file cannot be read ({error})': 'il file non si può leggere ({error})',
    'save it as UTF-8 text this user can read': 'salvalo come testo UTF-8 leggibile da questo utente',
    'variable names': 'nomi di variabile',
    'Nothing to change: it is already so.': 'Niente da cambiare: è già così.',
    "This computer is '{computer}'.": "Questo computer è '{computer}'.",
    'Declare a new space': 'Dichiara uno spazio nuovo',
    'Give a computer a space': 'Dà uno spazio a un computer',
    'dry run (nothing written): {done}': 'prova (non è stato scritto niente): {done}',
    '[{where}] {what}': '[{where}] {what}',
    'this computer': 'questo computer',
    "Space '{name}' added.": "Spazio '{name}' aggiunto.",
    "Space '{name}' removed from the registry.": "Spazio '{name}' tolto dal registro.",
    "'{computer}' now gets '{name}' ({access}).": "'{computer}' ora riceve '{name}' ({access}).",
    "'{computer}' no longer gets '{name}'.": "'{computer}' non riceve più '{name}'.",
    'No spaces registry: one Vault for every computer, as before.': 'Nessun registro degli spazi: un solo Vault per tutti i computer, come prima.',
    'Keys on a computer that gets it: {url}, {token}': 'Chiavi sul computer che lo riceve: {url}, {token}',
    'Memory spaces: which computers read and write which notes': 'Spazi di memoria: quali computer leggono e scrivono quali note',
    "List the spaces and this computer's access": "Elenca gli spazi e l'accesso di questo computer",
    'One space: who gets it and which keys it needs': 'Uno spazio: chi lo riceve e quali chiavi servono',
    'What the space holds, in a few words': 'Cosa contiene lo spazio, in poche parole',
    'MCP connector name (default: vault-<space>)': 'Nome del connettore MCP (predefinito: vault-<spazio>)',
    'Repository on the server (default: the connector name)': 'Repository sul server (predefinito: il nome del connettore)',
    'Server port (default: the next free one)': 'Porta del server (predefinita: la prima libera)',
    'A computer that gets it (repeatable)': 'Un computer che lo riceve (ripetibile)',
    'It may read, not write': 'Può leggere, non scrivere',
    'Remove a space from the registry': 'Toglie uno spazio dal registro',
    'Take a space from a computer': 'Toglie uno spazio a un computer',
    'The registry was not written ({error}).': 'Il registro non è stato scritto ({error}).',
    'Run the command again.': 'Riesegui il comando.',
    'Given to every computer.': 'Dato a tutti i computer.',
    "'{computer}' now has the role '{role}'.": "'{computer}' ora ha il ruolo '{role}'.",
    "'{computer}' no longer has a role.": "'{computer}' non ha più un ruolo.",
    "The spaces registry gives '{computer}' the role: {role}": "Il registro degli spazi dà a '{computer}' il ruolo: {role}",
    "The spaces registry gives '{computer}' the roles: {roles}": "Il registro degli spazi dà a '{computer}' i ruoli: {roles}",
    "The spaces registry gives '{computer}' no role.": "Il registro degli spazi non dà nessun ruolo a '{computer}'.",
    'Give a computer a role of the spaces registry': 'Dà a un computer un ruolo del registro degli spazi',
    'Take its role away from a computer': 'Toglie il ruolo a un computer',
    'Add a role to a computer in the spaces registry': 'Aggiunge un ruolo a un computer nel registro degli spazi',
    'Optional role to remove; omit it to remove all roles': 'Ruolo facoltativo da rimuovere; omettilo per rimuovere tutti i ruoli',
    'Remove one or all roles from a computer': 'Rimuove uno o tutti i ruoli da un computer',
    "'{computer}' no longer has the role '{role}'.": "'{computer}' non ha più il ruolo '{role}'.",
    'This computer is given spaces whose token it does not have: {names}': 'A questo computer sono dati spazi di cui non ha il token: {names}',
    "At this computer's keyboard, run: {commands}": 'Alla tastiera di questo computer esegui: {commands}',
    'These spaces have no address here, so their connector is not mounted: {names}': 'Questi spazi qui non hanno un indirizzo, quindi il loro connettore non è montato: {names}',
    'This computer holds tokens of spaces it is not given: {names}': 'Questo computer ha token di spazi che non gli sono dati: {names}',
    'Revoke them on the server, then run: {commands}': 'Revocali sul server, poi esegui: {commands}',
    "The spaces registry gives no space to this computer ('{computer}').": "Il registro degli spazi non dà nessuno spazio a questo computer ('{computer}').",
    'If that is wrong, run: nexgen space grant <space> {computer}': 'Se è un errore esegui: nexgen space grant <space> {computer}',
    'This computer holds the keys of its {count} space(s), and no other': "Questo computer ha le chiavi dei suoi {count} spazi, e nessun'altra",
    'The spaces registry is not valid: {error}': 'Il registro degli spazi non è valido: {error}',
    "'{name}' is not a repository name": "'{name}' non è un nome di repository",
    'use letters, digits, dots, dashes and underscores': 'usa lettere, cifre, punti, trattini e trattini bassi',
    "'{key}' must be a text": "'{key}' deve essere un testo",
    'write it in quotes': 'scrivilo tra virgolette',
    'this looks like a secret': 'questo sembra un segreto',
    'remove it: this file never holds a key, a token or a password': 'toglilo: questo file non contiene mai chiavi, token o password',
    'this value cannot be handed to Orca safely': 'questo valore non si può passare a Orca in sicurezza',
    'leave out " % ^ & | < > ! and do not start it with a dash': 'togli " % ^ & | < > ! e non farlo iniziare con un trattino',
    "unknown role '{role}'": "ruolo '{role}' sconosciuto",
    "bot '{name}' has no purpose": "il bot '{name}' non ha uno scopo",
    "add 'purpose: ...' (one sentence) or 'template: ...'": "aggiungi 'purpose: ...' (una frase) o 'template: ...'",
    'Here {installed}, wanted {wanted}.': 'Qui {installed}, voluta {wanted}.',
    "It waits for a person's approval on this computer.": "Aspetta l'approvazione di una persona su questo computer.",
    'Not in orca.yaml for this computer: keep it by adding it there, or remove it.': 'Non è in orca.yaml per questo computer: per tenerlo aggiungilo lì, altrimenti toglilo.',
    "Choose the model {model} on the card or in the bot's settings.": 'Scegli il modello {model} sulla scheda o nelle impostazioni del bot.',
    "Here it runs on {installed}, wanted {wanted}: change it in the bot's settings in Orca.": 'Qui gira su {installed}, voluto {wanted}: cambialo nelle impostazioni del bot in Orca.',
    'Not in orca.yaml for this computer: keep it by adding it there, or remove it in Orca.': 'Non è in orca.yaml per questo computer: per tenerlo aggiungilo lì, altrimenti toglilo in Orca.',
    '{missing} missing, {different} different, {extra} extra': 'mancanti {missing}, diversi {different}, in più {extra}',
    'orca.yaml cannot be used: {error}': 'orca.yaml non si può usare: {error}',
    "Fix the line named above, then run 'nexgen orca plan'.": "Correggi la riga indicata sopra, poi esegui 'nexgen orca plan'.",
    'Orca is not installed here, so orca.yaml has nothing to align.': 'Orca non è installato qui, quindi orca.yaml non ha niente da allineare.',
    'Orca did not answer, so its alignment with orca.yaml is unknown.': 'Orca non ha risposto, quindi non si sa se è allineato a orca.yaml.',
    "Orca's plugins and bots here match orca.yaml.": 'Plugin e bot di Orca qui corrispondono a orca.yaml.',
    'Orca on this computer differs from orca.yaml: {counts}.': 'Orca su questo computer è diverso da orca.yaml: {counts}.',
    'The Vault has no orca.yaml, so plugins and bots are not compared. Create it by copying '
    '03-INFRA/agent-universal-layer/mcp/orca.yaml.example to orca.yaml beside manifest.yaml.':
        'Nel Vault manca orca.yaml, quindi plugin e bot non vengono confrontati. Crealo copiando '
        '03-INFRA/agent-universal-layer/mcp/orca.yaml.example in orca.yaml, accanto a manifest.yaml.',
    'This bot already exists; adopt it instead of creating another.':
        'Questo bot esiste già; adottalo invece di crearne un altro.',
    'This existing bot matches the declared role; adopt it instead of creating another.':
        'Questo bot esistente corrisponde al ruolo dichiarato; adottalo invece di crearne un altro.',
    "An equivalent automation is already present for {bot}.": "C'è già un'automazione equivalente per {bot}.",
    'Orca Desktop is not installed here.': 'Orca Desktop non è installato qui.',
    "Run 'nexgen orca plan' to see each one, then 'nexgen orca apply'.": "Esegui 'nexgen orca plan' per vederli, poi 'nexgen orca apply'.",
    'The card is in the chat: the person presses Create.': 'La scheda è in chat: la persona preme Create.',
    'This Vault has no orca.yaml, so there is nothing to align.': "Questo Vault non ha orca.yaml, quindi non c'è niente da allineare.",
    'Orca Desktop': 'Orca Desktop',
    'Orca without a window': 'Orca senza finestra',
    'Orca CLI': 'CLI di Orca',
    '{source} {version}': '{source} {version}',
    'The panel could not be verified from {source}; it is not assumed to be missing.':
        'Non è stato possibile verificare il pannello da {source}; non si presume che manchi.',
    '{source} did not list the panel; its absence from the visible Orca cannot be confirmed.':
        '{source} non ha elencato il pannello; non si può confermare che manchi nell’Orca visibile.',
    'The plugin list and version were read from {source}.': 'Elenco plugin e versione letti da {source}.',
    'Several existing bots may match: {choices}. Choose one to adopt before offering a new bot.':
        'Più bot esistenti potrebbero corrispondere: {choices}. Scegline uno da adottare prima di proporne uno nuovo.',
    'This existing bot does this role; adopt it instead of creating another.':
        'Questo bot esistente svolge già il ruolo; adottalo invece di crearne un altro.',
    'Then review the remaining roles: {commands}': 'Poi controlla i ruoli rimanenti: {commands}',
    'Existing {role} bot; adopt it instead of creating another: {command}':
        'Il bot {role} esiste già; adottalo invece di crearne un altro: {command}',
    'Several existing bots may match {role}: {names}. Choose one to adopt before offering a new bot.':
        'Più bot esistenti potrebbero corrispondere a {role}: {names}. Scegline uno da adottare prima di proporne uno nuovo.',
    'A similar automation already exists for {bot}, but its prompt or precheck is unclear. Review it before creating another.':
        'Esiste già un’automazione simile per {bot}, ma non è chiaro il suo prompt o la precheck. Controllala prima di crearne un’altra.',
    'Orca could not take every offer.': 'Orca non è riuscito a prendere tutte le proposte.',
    "'{key}' is the engine's own panel": "'{key}' è il pannello del motore",
    "leave it out: 'nexgen orca plan' and 'nexgen doctor' already follow its version":
        "toglilo: 'nexgen orca plan' e 'nexgen doctor' ne seguono già la versione",
    "Read the message of each failed entry, then run 'nexgen orca apply' again.": "Leggi il messaggio di ogni voce fallita, poi esegui di nuovo 'nexgen orca apply'.",
    'Offer the bots orca.yaml wants here and print the commands that stay with a person':
        'Propone i bot che orca.yaml vuole qui e stampa i comandi che restano a una persona',
    'The Orca service has its own configuration folder, and its bots find there what you have.': 'Il servizio Orca ha una sua cartella di configurazione, e i suoi bot ci trovano quello che hai tu.',
    'The Orca service ({unit}) keeps its configuration in {service}, not in {user}, so its bots do not see: {names}.': 'Il servizio Orca ({unit}) tiene la configurazione in {service}, non in {user}, quindi i suoi bot non vedono: {names}.',
    'Run: {commands}. Then start a new bot chat.': 'Esegui: {commands}. Poi apri una nuova chat del bot.',
    "No screen here: the browser now runs headless on this computer ('nexgen browser mode' changes it). Download it once: {command}": "Qui non c'è uno schermo: su questo computer il browser ora gira headless (si cambia con 'nexgen browser mode'). Scaricalo una volta: {command}",
    'Browser mode on this computer: {mode}': 'Modo del browser su questo computer: {mode}',
    'It keeps its sign-ins in {path}': 'Gli accessi restano in {path}',
    "'--persistent' only applies to the headless browser.": "'--persistent' vale solo per il browser headless.",
    "The MCP manifest has no 'playwright' server with '--extension' to turn headless.": "Il manifest MCP non ha un server 'playwright' con '--extension' da rendere headless.",
    "Restore the engine's 'playwright' entry in the MCP manifest, then run the command again.": "Ripristina nel manifest MCP la voce 'playwright' del motore, poi rilancia il comando.",
    'Would set the browser mode to {mode}.': 'Imposterei il modo del browser su {mode}.',
    'Download the browser once: {command}': 'Scarica il browser una volta: {command}',
    'Whoever can use the agent or read {path} can act with the sign-ins kept there.': "Chi può usare l'agente o leggere {path} può agire con gli accessi conservati lì.",
    'Which browser the agent drives on this computer': "Quale browser guida l'agente su questo computer",
    'Say or change the browser mode of this computer': 'Dice o cambia il modo del browser di questo computer',
    'extension (your Chrome), headless (no screen, no accounts of yours) or off': 'extension (il tuo Chrome), headless (senza schermo, senza i tuoi account) o off',
    'With headless: keep the sign-ins in a profile folder on this computer': 'Con headless: conserva gli accessi in una cartella di profilo su questo computer',
    'The browser is set to your own Chrome through the Playwright Extension, and this computer has no screen.': 'Il browser è impostato sul tuo Chrome tramite la Playwright Extension, e questo computer non ha uno schermo.',
    "Run 'nexgen browser mode headless' (or 'nexgen browser mode off').": "Lancia 'nexgen browser mode headless' (oppure 'nexgen browser mode off').",
    'Instead: the servers behind the gateway, one line each, with their use on this machine': 'Invece: i server dietro il gateway, una riga ciascuno, con quanto si usano su questa macchina',
    'Mount a server directly (eager) or serve it through the gateway (lazy)': 'Monta un server direttamente (eager) oppure lo serve attraverso il gateway (lazy)',
    'eager or lazy': 'eager oppure lazy',
    'use unknown': 'uso sconosciuto',
    '{count} call(s), last {date}': 'chiamate: {count}, ultima il {date}',
    'never used on this machine since {since}': 'mai usato su questa macchina dal {since}',
    'loaded {count} time(s)': 'caricamenti: {count}',
    'missing {names}': 'manca {names}',
    '{count} tool(s)': 'strumenti: {count}',
    'direct in {clis}, not counted there': 'diretto in {clis}, lì non si conta',
    'on trial': 'in prova',
    'Behind lazy-mcp: {count} server(s). Counted on this machine only, log since {since}.': 'Dietro lazy-mcp: {count} server. Conta solo questa macchina, registro dal {since}.',
    'Behind lazy-mcp: {count} server(s). No usage log on this machine yet, so use is unknown.': "Dietro lazy-mcp: {count} server. Su questa macchina non c'è ancora un registro, quindi l'uso non si sa.",
    'Nothing is removed from here. Mount one directly: nexgen mcp exposure <name> eager. Take one away: nexgen mcp remove <name>.': 'Da qui non si toglie niente. Per montarne uno direttamente: nexgen mcp exposure <nome> eager. Per toglierlo: nexgen mcp remove <nome>.',
    "'{name}' must stay mounted directly: it cannot go behind the gateway.": "'{name}' deve restare montato direttamente: non può andare dietro il gateway.",
    "'{name}' is off in every CLI: turn it on first with 'nexgen mcp target {name} --cli <cli> on'.": "'{name}' è spento in ogni CLI: prima accendilo con 'nexgen mcp target {name} --cli <cli> on'.",
    "'{name}' was not moved, the plan would break: {why}": "'{name}' non è stato spostato, il piano si romperebbe: {why}",
    "cannot edit '{name}' safely: its entry is not in a shape this command owns; edit it by hand.": "non posso modificare '{name}' in sicurezza: la sua voce non ha la forma che questo comando sa scrivere; modificala a mano.",
    'Its tools will enter every session of every CLI that has it: {clis}.': 'I suoi strumenti entreranno in ogni sessione di ogni CLI che lo ha: {clis}.',
    'Its tools will be loaded only when asked, through the gateway, in: {clis}.': 'I suoi strumenti si caricheranno solo a richiesta, dal gateway, in: {clis}.',
    'exposure must be one of: {known}': 'exposure deve essere uno tra: {known}',
    "'{name}' is already {exposure}: nothing written.": "'{name}' è già {exposure}: non è stato scritto niente.",
    "dry run (nothing written): '{name}' would become {exposure}.": "prova (non è stato scritto niente): '{name}' diventerebbe {exposure}.",
    "'{name}' is now {exposure}. Backup: {backup}.": "'{name}' ora è {exposure}. Copia di sicurezza: {backup}.",
    'Menu entry {name} was not rewritten ({error})': 'La voce di menu {name} non è stata riscritta ({error})',
    "Menu entry {name} now starts the browser itself, not the removed '{launcher}'; the old one is {copy}": "La voce di menu {name} ora avvia direttamente il browser, non più il comando rimosso '{launcher}'; quella vecchia è {copy}",
    'No menu entry or shortcut points at a command the engine removed': 'Nessuna voce di menu o collegamento punta a un comando rimosso dal motore',
    'Menu entries or shortcuts point at a command the engine removed: {files}': 'Voci di menu o collegamenti puntano a un comando rimosso dal motore: {files}',
    'Edit each one so that it starts the program itself, or delete it.': 'Modifica ognuno perché avvii direttamente il programma, oppure cancellalo.',
    "The retired task '{task}' is still registered in Windows.": "L'attività ritirata '{task}' è ancora registrata in Windows.",
    'From an administrator terminal run: {command}': 'Da un terminale amministratore lancia: {command}',
    'No recurring sync is installed here: its last run was not checked.': 'Qui non è installato nessun sync ricorrente: la sua ultima corsa non è stata controllata.',
    'The last scheduled sync failed ({result}, exit code {code}).': "L'ultimo sync pianificato è fallito ({result}, codice di uscita {code}).",
    "Run 'nexgen sync', and if the next run fails too read 'journalctl --user -u {unit}'.": "Lancia 'nexgen sync' e, se anche la prossima corsa fallisce, leggi 'journalctl --user -u {unit}'.",
    'No completed sync is recorded here yet.': 'Qui non risulta ancora nessun sync completato.',
    "Run 'nexgen sync' once, then 'nexgen doctor' again.": "Lancia 'nexgen sync' una volta, poi di nuovo 'nexgen doctor'.",
    'No sync has completed for {hours} hours: the scheduled one is not working.': 'Nessun sync è arrivato in fondo da {hours} ore: quello pianificato non sta funzionando.',
    'A sync completed recently, but systemd could not be asked how the scheduled one ended.': "Un sync è arrivato in fondo di recente, ma non è stato possibile chiedere a systemd com'è finito quello pianificato.",
    'The scheduled sync ran recently and did not fail.': 'Il sync pianificato è passato di recente e non è fallito.',
    'A drop-in replaces the command of an engine unit and is no longer needed, remove it: {paths}': "Un drop-in sostituisce il comando di un'unità del motore e non serve più, toglilo: {paths}",
    "Delete the file, then run 'systemctl --user daemon-reload'.": "Cancella il file, poi lancia 'systemctl --user daemon-reload'.",
    'No drop-in replaces the command of an engine unit.': "Nessun drop-in sostituisce il comando di un'unità del motore.",
    '{tag} is not a published version. The latest published ones: {latest}. Run it again with one of these after --target, or without --target for the newest.':
        '{tag} non è una versione pubblicata. Le ultime pubblicate: {latest}. Rilancia con una di queste dopo --target, oppure senza --target per la più nuova.',
    'nexgen vault map: there is no note \'{note}\'. Give its path, file name or title. To find it by a word it contains: git -C "{vault}" grep -il "<word>" -- "*.md"':
        'nexgen vault map: non c\'è nessuna nota \'{note}\'. Indica il percorso, il nome del file o il titolo. Per cercarla con una parola che contiene: git -C "{vault}" grep -il "<parola>" -- "*.md"',
    'No save reminder at the end of a session on this computer: {clis}. Save by hand there.':
        'Su questo computer restano senza promemoria di salvataggio a fine sessione: {clis}. Lì salva a mano.',
    '{cli}: the save reminder is written for {events} but not accepted, so Codex skips it.':
        '{cli}: il promemoria di salvataggio è scritto per {events} ma non è stato accettato, quindi Codex lo salta.',
    'Run /hooks inside Codex and trust the NeXgen save reminder hooks.':
        'Apri /hooks dentro Codex e accetta i ganci del promemoria di salvataggio di NeXgen.',
    '{cli}: the save reminder is registered but does not run: {files} is missing or broken.':
        '{cli}: il promemoria di salvataggio è registrato ma non funziona: {files} manca o è rotto.',
    "Run 'nexgen sync' to put the files back, then 'nexgen doctor' again.":
        "Esegui 'nexgen sync' per rimettere i file, poi di nuovo 'nexgen doctor'.",
    'No session is waiting to be saved.': 'Nessuna sessione aspetta di essere salvata.',
    'Sessions that did work and saved nothing: {count}, the oldest from {days} days ago.':
        'Sessioni che hanno lavorato senza salvare niente: {count}, la più vecchia di {days} giorni fa.',
    "List them with 'nexgen vault unsaved', then ask a bot to write to the Vault what is missing.":
        "Elencale con 'nexgen vault unsaved', poi chiedi a un bot di scrivere nel Vault ciò che manca.",
    'List the sessions that did real work and never saved it': 'Elenca le sessioni che hanno lavorato senza salvare niente',
    'Close one session, once what it produced is in the Vault': 'Chiude una sessione, quando ciò che ha prodotto è nel Vault',
    "There is no open session named '{id}'.": "Non c'è nessuna sessione aperta di nome '{id}'.",
    "List them with 'nexgen vault unsaved', then run the command again.":
        "Elencale con 'nexgen vault unsaved', poi ripeti il comando.",
    'Would close {id}. Nothing was changed.': 'Chiuderebbe {id}. Niente è stato modificato.',
    'Closed {id}.': 'Chiusa {id}.',
    'Sessions with work and no save ({count}), oldest first:': 'Sessioni con lavoro e nessun salvataggio ({count}), dalla più vecchia:',
    '  {id}  {date}  {calls} tool calls  {folder}': '  {id}  {date}  {calls} chiamate a strumenti  {folder}',
    '    log: {path}': '    registro: {path}',
    '    log: {path} (no longer there)': '    registro: {path} (non c\'è più)',
    'After writing to the Vault what one produced, close it: nexgen vault unsaved --done <id>':
        'Dopo aver scritto nel Vault ciò che una ha prodotto, chiudila: nexgen vault unsaved --done <id>',
    'Every installed CLI has a save reminder at the end of a session.':
        'Ogni CLI installata ha il promemoria di salvataggio a fine sessione.',
    # --- La memoria di nexgen init --------------------------------------------
    'Could not set {name} for later sessions. Run: setx {name} {url}':
        'Non sono riuscito a impostare {name} per le prossime sessioni. Esegui: setx {name} {url}',
    'The memory is served on this computer: each assistant starts it when it needs it.':
        'La memoria è servita da questo computer: ogni assistente la avvia quando gli serve.',
    'Memory form recorded: {form}.':
        'Forma della memoria annotata: {form}.',
    '{name} set to {url}; it reaches programs opened from now on.':
        '{name} impostata a {url}: la ricevono i programmi aperti da adesso.',
    'Who the memory is for: only me, or a company or group':
        "Per chi è la memoria: solo per me, oppure per un'azienda o un gruppo",
    'Where the memory lives: on this computer, on a server you have, or on one you are preparing':
        'Dove vive la memoria: su questo computer, su un server che hai già, o su uno che stai preparando',
    'Address of the memory server (never put a token in it)':
        'Indirizzo del server della memoria (mai un token dentro)',
    'Company only: the role of this computer':
        'Solo azienda: il ruolo di questo computer',
    'Company only: other memory spaces to create, separated by commas':
        'Solo azienda: altri spazi di memoria da creare, separati da virgole',
    "'{url}' is not a server address.":
        "'{url}' non è l'indirizzo di un server.",
    'Pass --server-url like https://memory.example.com/mcp':
        'Passa --server-url scritto così: https://memory.example.com/mcp',
    'The server address must not contain a password or a token.':
        "L'indirizzo del server non deve contenere password o token.",
    "Pass the address only; the token is typed later with 'nexgen secret set'.":
        "Passa solo l'indirizzo: il token si scrive dopo con 'nexgen secret set'.",
    "'{name}' is not a valid space name.":
        "'{name}' non è un nome di spazio valido.",
    "Use lower case letters, digits and '-', like administration.":
        "Usa lettere minuscole, cifre e '-', come administration.",
    'A company memory needs a server: spaces and roles do not exist on one computer alone.':
        "La memoria di un'azienda richiede un server: spazi e ruoli non esistono su un computer solo.",
    'Pass --memory server --server-url ADDRESS, or --memory new-server.':
        'Passa --memory server --server-url INDIRIZZO, oppure --memory new-server.',
    '--computer-name, --company-role and --spaces are for a company memory.':
        "--computer-name, --company-role e --spaces valgono per la memoria di un'azienda.",
    'Add --for company, or remove those options.':
        'Aggiungi --for company, oppure togli quelle opzioni.',
    'A memory on a server needs its address.':
        'Per una memoria su server serve il suo indirizzo.',
    'Add --server-url https://HOST/mcp':
        'Aggiungi --server-url https://HOST/mcp',
    '--server-url only goes with --memory server.':
        '--server-url va solo con --memory server.',
    'Remove --server-url or use --memory server.':
        'Togli --server-url oppure usa --memory server.',
    'Memory of this computer: {form}. Left as it is. To change it: nexgen init --memory local|server|new-server':
        "Memoria di questo computer: {form}. Lasciata com'è. Per cambiarla: nexgen init --memory local|server|new-server",
    'Memory of this computer: {form}.':
        'Memoria di questo computer: {form}.',
    'Do you want to change it?':
        'Vuoi cambiarla?',
    '1=a server you already have / 2=you are preparing it now':
        '1=un server che hai già / 2=lo stai preparando adesso',
    'Enter=on this computer / 2=a server you already have / 3=you are preparing a server now':
        'Invio=su questo computer / 2=un server che hai già / 3=stai preparando adesso un server',
    'Where does the memory live?':
        'Dove vive la memoria?',
    'Its role in the company? (for example office, sales; Enter to skip)':
        'Il suo ruolo in azienda? (per esempio office, sales; Invio per saltare)',
    'Everybody gets the common memory. Other spaces to create? For example: {examples}':
        'Tutti hanno la memoria comune. Altri spazi da creare? Per esempio: {examples}',
    'comma separated; Enter for none':
        'separate da virgole; Invio per nessuna',
    'The address of the server?':
        "L'indirizzo del server?",
    'Is this memory just for you, or for a company or a group?':
        "Questa memoria è solo per te, oppure per un'azienda o un gruppo?",
    'Enter=just me / c=company':
        'Invio=solo per me / c=azienda',
    'Memory: {form}.':
        'Memoria: {form}.',
    'To complete it: {steps}':
        'Per completarla: {steps}',
    'Set it up with: {command}':
        'Si imposta con: {command}',
    'Complete.':
        'Completa.',
    'the notes folder is not a Git repository':
        'la cartella delle note non è un repository Git',
    'the notes server is not part of this installation':
        'il server delle note non fa parte di questa installazione',
    'the assistants are not connected to it':
        'gli assistenti non sono collegati',
    'the server is not connected yet':
        'il server non è ancora collegato',
    'the server address {name}':
        "l'indirizzo del server {name}",
    "this computer's token {name}":
        'il token di questo computer {name}',
    'minimal, on this computer':
        'minimale, su questo computer',
    'with a server':
        'con server',
    'company':
        'aziendale',
    'not set up':
        'non impostata',
    'The memory stays on this computer, in {vault}: every assistant writes into it. No server and no Docker.':
        'La memoria resta su questo computer, in {vault}: ci scrivono tutti gli assistenti. Niente server e niente Docker.',
    "This computer is '{computer}' (role: {role}). Memory spaces: {spaces}.":
        "Questo computer è '{computer}' (ruolo: {role}). Spazi di memoria: {spaces}.",
    'Your notes stay on this computer too: they become the content of the common space once you push them to the server.':
        'Le tue note restano anche qui: diventano il contenuto dello spazio comune quando le invii al server.',
    'This computer stops using the server {url}. Nothing on the server is touched.':
        'Questo computer smette di usare il server {url}. Sul server non si tocca niente.',
    "Only while the server's memory is still empty: your notes become the common space. Never force the push.":
        "Solo finché la memoria del server è vuota: le tue note diventano lo spazio comune. Non forzare mai l'invio.",
    "After the push: this computer takes the server's copy as the true one.":
        "Dopo l'invio: questo computer prende per vera la copia del server.",
    "Type this computer's token for the server. It needs the 'age' program.":
        "Scrivi il token di questo computer per il server. Serve il programma 'age'.",
    'Until your server is ready the memory stays on this computer, in {vault}.':
        'Finché il server non è pronto la memoria resta su questo computer, in {vault}.',
    'The memory lives on the server {url}. Its address goes into the variable {name}.':
        "La memoria vive sul server {url}. L'indirizzo va nella variabile {name}.",
    'The token is typed by you at this keyboard: this installation never asks for it.':
        "Il token lo scrivi tu a questa tastiera: l'installazione non lo chiede mai.",
    'Run it on the server, then open the tunnel from this computer: ssh -L 127.0.0.1:8081:127.0.0.1:8081 USER@SERVER -N':
        'Eseguilo sul server, poi apri il tunnel da questo computer: ssh -L 127.0.0.1:8081:127.0.0.1:8081 USER@SERVER -N',
    'When the server answers, run this on each computer.':
        'Quando il server risponde, eseguilo su ogni computer.',
    'whose address is already set':
        'il cui indirizzo è già impostato',
    'The memory starts and offers {count} tools.':
        'La memoria si avvia e offre {count} strumenti.',
    'The memory of this computer: its form and whether it answers':
        'La memoria di questo computer: la sua forma e se risponde',
    'The form of the memory, what is missing, and a real start of it':
        'La forma della memoria, cosa manca, e un avvio vero',
    'The memory did not start: {error}':
        'La memoria non si è avviata: {error}',
    "Run 'nexgen doctor', then try again.":
        "Esegui 'nexgen doctor', poi riprova.",
    'Memory spaces written in {path}.':
        'Spazi di memoria scritti in {path}.',
    'The memory spaces already say this: nothing changed.':
        'Gli spazi di memoria dicono già così: non è cambiato niente.',
    "The memory spaces know this computer as '{name}', its hostname.":
        "Gli spazi di memoria conoscono questo computer come '{name}', il suo hostname.",
    'Leave out --computer-name, or pass {name}.':
        'Togli --computer-name, oppure passa {name}.',
    "Company only: this computer's hostname, as a check":
        "Solo azienda: l'hostname di questo computer, come controllo",
    "The space '{name}' already exists: whoever runs the company decides who gets it.":
        "Lo spazio '{name}' esiste già: chi lo riceve lo decide chi gestisce l'azienda.",
    "First write the role '{role}' under 'roles:' in {path}, then run this.":
        "Prima scrivi il ruolo '{role}' sotto 'roles:' in {path}, poi esegui questo.",
    'a valid spaces registry':
        'un registro degli spazi valido',
    'the spaces registry':
        'il registro degli spazi',
    "this computer's role '{role}'":
        "il ruolo '{role}' di questo computer",
    'Memory: here is what I will do':
        'Memoria: ecco cosa farò',
    'The memory':
        'La memoria',
    'Go ahead?':
        'Procedo?',
    'Nothing was written.':
        'Non è stato scritto niente.',
    "The company's spaces are worked out once the engine's libraries are installed.":
        "Gli spazi dell'azienda vengono calcolati dopo l'installazione delle librerie del motore.",
    # Local models served by llama.cpp.
    '{count} local models declared, {running} answer and fit the card together':
        '{count} modelli locali dichiarati, {running} rispondono e stanno insieme sulla scheda',
    'Model file not found for: {names}':
        'File del modello non trovato per: {names}',
    'Correct the `model` path of those models in {path}':
        'Correggi il percorso `model` di quei modelli in {path}',
    'The port of these models is taken by something else: {names}':
        'La porta di questi modelli è occupata da qualcos’altro: {names}',
    'Free the port, or give the model another `port` in {path}':
        'Libera la porta, oppure dai al modello un’altra `port` in {path}',
    '  local models: {line}':
        '  modelli locali: {line}',
    'Correct the command; `nexgen local <verb> --help` lists the options':
        'Correggi il comando; `nexgen local <verbo> --help` elenca le opzioni',
    'Declare a model with `nexgen local add <name> --model <file>`':
        'Dichiara un modello con `nexgen local add <nome> --model <file>`',
    'Correct the declaration file; docs/local-models.md shows a valid example':
        'Correggi il file di dichiarazione; docs/local-models.md mostra un esempio valido',
    'Edit the declaration file by hand':
        'Modifica a mano il file di dichiarazione',
    'Run `nexgen local list` and use a declared name':
        'Esegui `nexgen local list` e usa un nome dichiarato',
    'Try again after the time shown':
        'Riprova dopo l’ora indicata',
    'Try again in a minute':
        'Riprova fra un minuto',
    'Stop that model yourself, then run `nexgen local status`':
        'Ferma tu quel modello, poi esegui `nexgen local status`',
    'Read the last log lines, correct the declaration and try again':
        'Leggi le ultime righe del log, correggi la dichiarazione e riprova',
    'Give the path of a GGUF file that exists on this machine':
        'Indica il percorso di un file GGUF che esiste su questa macchina',
    'Lower `ctx` or `gpu_layers`, or use a smaller model file':
        'Riduci `ctx` o `gpu_layers`, oppure usa un file di modello più piccolo',
    'Free the port, or give this model another `port`':
        'Libera la porta, oppure dai a questo modello un’altra `port`',
    'Run `nexgen local stop` first':
        'Prima esegui `nexgen local stop`',
    'Run `nexgen local remove <name>` first, or pick another name':
        'Prima esegui `nexgen local remove <nome>`, oppure scegli un altro nome',
    '{names} answer at the same time and need {need} GB of video memory, more than the card gives: run `nexgen local use <name>` to keep what fits':
        '{names} rispondono insieme e chiedono {need} GB di memoria video, più di quanta ne dà la scheda: esegui `nexgen local use <nome>` per tenere ciò che ci sta',
    '`models` must be a list of models':
        '`models` deve essere un elenco di modelli',
    '`{field}` must be a number of gigabytes':
        '`{field}` deve essere un numero di gigabyte',
    '`game_processes` must be a list of program names':
        '`game_processes` deve essere un elenco di nomi di programma',
    "Models '{first}' and '{second}' of one bot both answer to `{wanted}`":
        "I modelli '{first}' e '{second}' dello stesso bot rispondono entrambi a `{wanted}`",
    "Model '{name}': `chat` needs a `gate`, which starts the model when the bot is asked":
        "Modello '{name}': `chat` richiede un `gate`, che accende il modello quando si scrive al bot",
    "Model '{name}': `chat` needs `model`, the name its server answers to":
        "Modello '{name}': `chat` richiede `model`, il nome con cui risponde il suo server",
    "Model '{name}': `chat` needs `ctx`, the context in tokens, from 128 to {max}":
        "Modello '{name}': `chat` richiede `ctx`, il contesto in token, da 128 a {max}",
    "Model '{name}': with `chat`, `opencode_model` must be a `provider/model` id that names no online service":
        "Modello '{name}': con `chat`, `opencode_model` deve essere un id `fornitore/modello` che non nomina nessun servizio in rete",
    'own commands':
        'comandi propri',
    '{name}: refused, a game holds the video card ({game})':
        '{name}: rifiutato, la scheda video è di un gioco ({game})',
    '{name}: the video card goes to the game ({game})':
        '{name}: la scheda video passa al gioco ({game})',
    'game check failed: {error}':
        'controllo dei giochi fallito: {error}',
    'The video card is busy: try again later':
        'scheda video occupata, riprova più tardi',
    'The conversation is too long for the local model: open a new chat':
        'la conversazione è troppo lunga per il modello locale, apri una chat nuova',
    'The model answered with a tool call instead of words: try again':
        'il modello ha risposto con una chiamata a uno strumento invece che con parole, riprova',
    "Model '{name}': {problem}":
        "Modello '{name}': {problem}",
    'Pick the model {model} on the card.':
        'Scegli il modello {model} sulla scheda di proposta.',
    'opencode: yes, one local provider per model ({names}), never the default':
        'opencode: sì, un fornitore locale per modello ({names}), mai predefinito',
    'codex: yes, one provider per model, never the default; choose it with `codex -c model_provider=nexgen-local-<name> -m <name>`':
        'codex: sì, un fornitore per modello, mai predefinito; si sceglie con `codex -c model_provider=nexgen-local-<nome> -m <nome>`',
    "claude, claude-desktop: no, they speak Anthropic's API, and pointing them elsewhere replaces their own models":
        'claude, claude-desktop: no, parlano l’API di Anthropic, e puntarli altrove sostituisce i loro modelli',
    'antigravity: no, it has no setting for another model server':
        'antigravity: no, non ha un’impostazione per un altro server di modelli',
    'openclaw, dsh: no, the engine writes no provider there':
        'openclaw, dsh: no, il motore non vi scrive fornitori',
    "codex: {names} have a context below {tokens} tokens, too small for Codex's own instructions":
        'codex: {names} hanno un contesto sotto {tokens} token, troppo piccolo per le istruzioni di Codex',
    '{path} updated for {name}. Run `nexgen sync` to bring it into the CLIs.':
        '{path} aggiornato per {name}. Esegui `nexgen sync` per portarlo nelle CLI.',
    'Dry run: {path} would change for {name}':
        'Prova a vuoto: {path} cambierebbe per {name}',
    'A model name is made of letters, digits, dots, dashes or underscores':
        'Il nome di un modello è fatto di lettere, cifre, punti, trattini o trattini bassi',
    "Model '{name}' is declared already":
        "Il modello '{name}' è già dichiarato",
    '{name}: the model file {path} does not exist':
        '{name}: il file del modello {path} non esiste',
    "Unknown preset '{name}'; presets: {known}":
        "Preset sconosciuto '{name}'; preset: {known}",
    '{name} is running: stop it before taking it out':
        '{name} è acceso: fermalo prima di toglierlo',
    'No local models are declared.':
        'Nessun modello locale dichiarato.',
    'context size in tokens':
        'dimensione del contesto in token',
    'layers kept on the video card':
        'strati tenuti sulla scheda video',
    'video memory the model takes, in GB':
        'memoria video occupata dal modello, in GB',
    'sampling values of a model family: {known}':
        'valori di campionamento di una famiglia di modelli: {known}',
    'one more argument for llama-server (repeatable: --arg=--flag)':
        'un argomento in più per llama-server (ripetibile: --arg=--opzione)',
    'take a model out of the declaration (the file stays)':
        'toglie un modello dalla dichiarazione (il file resta)',
    'show the declared models (starts and asks nothing)':
        'mostra i modelli dichiarati (non avvia e non interroga niente)',
    '`{field}` must be a whole number from {low} to {high}':
        '`{field}` deve essere un numero intero da {low} a {high}',
    '`sampling` must give numbers for: {names}':
        '`sampling` deve dare numeri per: {names}',
    '`{field}` must be text':
        '`{field}` deve essere testo',
    'unknown fields: {fields}':
        'campi sconosciuti: {fields}',
    '`engine` must be {engine}':
        '`engine` deve essere {engine}',
    '`model` (the GGUF file) and `port` are required':
        '`model` (il file GGUF) e `port` sono obbligatori',
    '`args` must be a list of arguments, not a single string':
        '`args` deve essere un elenco di argomenti, non una stringa unica',
    '{path} is laid out in a way nexgen will not rewrite: edit it by hand':
        '{path} è scritto in un modo che nexgen non riscrive: modificalo a mano',
    '{name}: port {port} is already taken by another program':
        '{name}: la porta {port} è già occupata da un altro programma',
    '{name}: the program {program} was not found':
        '{name}: il programma {program} non è stato trovato',
    '{name} declares {need} GB of video memory and the card has {card} GB':
        '{name} dichiara {need} GB di memoria video e la scheda ne ha {card}',
    'who serves the model (default llama.cpp)':
        'chi serve il modello (predefinito llama.cpp)',
    'Strata: the saved profile to start (`strata profile list`)':
        'Strata: il profilo salvato da avviare (`strata profile list`)',
    '`profile` is required: `strata profile list` shows the saved ones':
        '`profile` è obbligatorio: `strata profile list` mostra quelli salvati',
    '`api_key_env` is the NAME of an environment variable, never the key itself':
        "`api_key_env` è il NOME di una variabile d'ambiente, mai la chiave",
    "{name}: the declaration says {key} {declared}, the program's own settings say {actual} ({source})":
        '{name}: la dichiarazione dice {key} {declared}, le impostazioni del programma dicono {actual} ({source})',
    '{name} context {ctx} from {source}':
        '{name} contesto {ctx} da {source}',
    "Save the model's settings in Strata or Unsloth Studio, and check {path}":
        'Salva le impostazioni del modello in Strata o Unsloth Studio e controlla {path}',
    "Take those fields out of {path}: the program's own settings are used":
        'Togli quei campi da {path}: valgono le impostazioni del programma',
    'Pins the bot to {model}. Write nothing private to it before this is done.':
        'Fissa il bot su {model}. Non scrivergli niente di privato prima che sia fatto.',
    '{name} ({engine}): context {ctx} tokens, from {source}':
        '{name} ({engine}): contesto {ctx} token, da {source}',
    '{names}: no CLI gets a provider; talk to them in Strata or Unsloth Studio':
        '{names}: nessuna CLI riceve un fornitore; si parla con loro in Strata o Unsloth Studio',
    '{names}: OpenCode only carries the chat (adapter, tools off, never the default); Codex gets none':
        '{names}: OpenCode porta solo la chat (adattatore, strumenti spenti, mai predefinito); Codex non riceve nulla',
    "--ctx, --gpu-layers, --preset and --arg are llama.cpp's: {engine} runs with the settings saved in its own program":
        '--ctx, --gpu-layers, --preset e --arg sono di llama.cpp: {engine} gira con le impostazioni salvate nel suo programma',
    'declare a model served by llama.cpp, Strata or Unsloth on this machine':
        'dichiara un modello servito da llama.cpp, Strata o Unsloth su questa macchina',
    'llama.cpp: the GGUF file; Unsloth: repo:QUANT as Studio lists it; Strata: leave out':
        'llama.cpp: il file GGUF; Unsloth: repo:QUANT come lo elenca Studio; Strata: ometti',
    "port on 127.0.0.1 (llama.cpp: the first free from 8080; Strata: the profile's; Unsloth: 8888)":
        'porta su 127.0.0.1 (llama.cpp: la prima libera da 8080; Strata: quella del profilo; Unsloth: 8888)',
    "Strata, Unsloth: NAME of the variable holding the server's key":
        'Strata, Unsloth: NOME della variabile che contiene la chiave del server',
    'llama-server, strata or unsloth to run (default: the one on PATH)':
        'llama-server, strata o unsloth da eseguire (predefinito: quello nel PATH)',
    ', context {ctx} from {source}':
        ', contesto {ctx} da {source}',
    'Install the engine, or give the full path of llama-server, strata or unsloth in `program`':
        'Installa il motore, oppure indica in `program` il percorso completo di llama-server, strata o unsloth',
    "Open Strata or Unsloth Studio, save the model's settings there, and check `profile` or `model`":
        'Apri Strata o Unsloth Studio, salva lì le impostazioni del modello e controlla `profile` o `model`',
    '{name} is still loaded after Unsloth was asked to unload it':
        '{name} è ancora caricato dopo la richiesta di scaricarlo a Unsloth',
    'Unsloth answered the load but {name} is not loaded':
        'Unsloth ha risposto al caricamento ma {name} non è caricato',
    '{name} could not be loaded by Unsloth: {error}':
        'Unsloth non ha potuto caricare {name}: {error}',
    "Model '{name}': `chat` can only be `{value}`":
        "Modello '{name}': `chat` può essere solo `{value}`",
    "Model '{name}': `bot` must be the name of the bot, as text":
        "Modello '{name}': `bot` deve essere il nome del bot, in testo",
    "Strata profile '{profile}' cannot be read from {path} ({error})":
        "Il profilo Strata '{profile}' non si legge da {path} ({error})",
    'Unsloth Studio has no readable saved settings for {model} in {path} ({error})':
        'Unsloth Studio non ha impostazioni salvate leggibili per {model} in {path} ({error})',
    '`model` is required: the repository and quant as Unsloth Studio lists them, `repo:QUANT`':
        '`model` è obbligatorio: repository e quantizzazione come li elenca Unsloth Studio, `repo:QUANT`',
    'Unsloth refused the load (HTTP {code})':
        'Unsloth ha rifiutato il caricamento (HTTP {code})',
    'The Unsloth server exited with code {code}':
        'Il server di Unsloth è uscito con codice {code}',
    'The Unsloth server did not answer within {seconds} seconds':
        'Il server di Unsloth non ha risposto entro {seconds} secondi',
    '{bot}: the provider rules in {path} let other providers back in':
        '{bot}: le regole sui fornitori in {path} riammettono altri fornitori',
    '{count} local bots, each pinned to a model of this computer':
        '{count} bot locali, ognuno fissato su un modello di questo computer',
    '{bot} answers from the cloud ({model}), not from a model of this computer':
        '{bot} risponde dal cloud ({model}), non da un modello di questo computer',
    '{bot} has no model pinned: it can answer from the cloud instead of the local model':
        '{bot} non ha un modello fissato: può rispondere dal cloud invece che dal modello locale',
    'Put nothing private there.':
        'Non metterci niente di privato.',
    'Declare `chat: opencode-adapter` for its model in local-models.yaml, then run `nexgen sync` (docs/local-models.md)':
        'Dichiara `chat: opencode-adapter` per il suo modello in local-models.yaml, poi esegui `nexgen sync` (docs/local-models.md)',
    '{name}: process {pid} is not the one nexgen started, or cannot be checked: nothing was closed and its record was removed':
        '{name}: il processo {pid} non è quello avviato da nexgen, o non si può verificare: non è stato chiuso niente e la sua riga è stata tolta',
    'Not published, still waiting here: {files}. Publish each one by name: nexgen vault push <file>':
        'Non pubblicati, restano qui in attesa: {files}. Pubblicali uno per uno con il nome: nexgen vault push <file>',
    'Would stay here, publish by name ({count}):':
        'Resterebbero qui, da pubblicare con il nome ({count}):',
    '{name} ({variable} is stored on this computer, but the shell that starts the assistants does not have it)':
        "{name} ({variable} è conservata su questo computer, ma la shell che avvia gli assistenti non ce l'ha)",
    "MCP connector '{name}' reachable and the key is accepted":
        "Connettore MCP '{name}' raggiungibile e chiave accettata",
    "MCP connector '{name}' is reachable but refuses this computer's key (HTTP {status}).":
        "Il connettore MCP '{name}' è raggiungibile ma rifiuta la chiave di questo computer (HTTP {status}).",
    "Ask for a new key, then at this computer's keyboard run: {command}":
        'Fatti dare una chiave nuova, poi alla tastiera di questo computer esegui: {command}',
    "MCP connector '{name}' is reachable, but the key could not be tried ({detail}).":
        "Il connettore MCP '{name}' è raggiungibile, ma non è stato possibile provare la chiave ({detail}).",
    'no answer':
        'nessuna risposta',
    'this computer does not publish from its copy of the Vault, so what was written here reaches nobody: run the same command on a computer that publishes the Vault, then there':
        'questo computer non pubblica dalla sua copia del Vault, quindi ciò che è stato scritto qui non arriva a nessuno: esegui lo stesso comando su un computer che pubblica il Vault, e poi lì',
    "systemd did not reload the user units: {reason}. Run 'systemctl --user daemon-reload' from a login session of this user, then 'nexgen sync'.":
        "systemd non ha ricaricato le unità dell'utente: {reason}. Esegui 'systemctl --user daemon-reload' da una sessione di accesso di questo utente, poi 'nexgen sync'.",
    '{count} configuration variable(s) missing (not secrets):':
        '{count} variabile/i di configurazione mancante/i (non sono segreti):',
    "The engine has no command that sets it: add it to this computer's user environment, then run 'nexgen sync'.":
        "Il motore non ha un comando che la imposta: aggiungila alle variabili d'ambiente dell'utente di questo computer, poi esegui 'nexgen sync'.",
    'If that service runs on this computer: {command}':
        'Se quel servizio gira su questo computer: {command}',
    "At this machine's keyboard, run: {command}":
        'Alla tastiera di questa macchina, esegui: {command}',
    'Within 15 minutes, only if this computer holds notes the server does not have; otherwise skip these three steps.':
        'Entro 15 minuti, solo se questo computer ha note che il server non ha; altrimenti salta questi tre passi.',
    "On the server: the common space refuses a computer's first notes. This opens it for 15 minutes.":
        'Sul server: lo spazio comune rifiuta le prime note di un computer. Questo lo apre per 15 minuti.',
    'On the server, right after the push.':
        "Sul server, subito dopo l'invio.",
    'Orphaned helpers (their session is over)':
        'Aiutanti orfani (la loro sessione è finita)',
    'closed':
        'chiuso',
    'closed by force':
        'chiuso a forza',
    'still running':
        'ancora in esecuzione',
    '{minutes} min':
        '{minutes} min',
    'Terminals idle for more than a day':
        'Terminali fermi da più di un giorno',
    'Projects whose folder is gone (remove them yourself)':
        'Progetti la cui cartella non esiste più (toglili tu)',
    'Idle terminals are only reported. To close them: nexgen orca clean --apply --terminals':
        'I terminali fermi vengono solo segnalati. Per chiuderli: nexgen orca clean --apply --terminals',
    'Programs left running (who started them is over)':
        'Programmi rimasti accesi (chi li ha avviati è finito)',
    'can be closed':
        'si può chiudere',
    'Orca is not here to say who is in it':
        'qui non c\u2019è Orca a dire chi ci sta dentro',
    'something is connected to it':
        'c\u2019è una connessione aperta',
    'its connections could not be read':
        'non ho potuto leggere le sue connessioni',
    'its processor time could not be read':
        'non ho potuto leggere il suo tempo di processore',
    'it is working':
        'sta lavorando',
    'it holds something never closed here: {name}':
        'contiene qualcosa che qui non si chiude mai: {name}',
    'its start time could not be read':
        'non ho potuto leggere quando è partito',
    'started less than an hour ago':
        'è partito da meno di un\u2019ora',
    "'--unattended' goes with '--apply': nexgen orca clean --apply --unattended":
        "'--unattended' va insieme a '--apply': nexgen orca clean --apply --unattended",
    "With --apply, for an automation's precheck: silent, exit 1 when all is well, 0 when something would not close":
        'Con --apply, come controllo di un\u2019automazione: zitto, esce 1 se va tutto bene, 0 se qualcosa non si chiude',
    'The keep list could not be read: {why}':
        'La lista delle cose da lasciare stare non si legge: {why}',
    "Fix {path}, then run 'nexgen orca clean' again.":
        "Correggi {path}, poi rilancia 'nexgen orca clean'.",
    'With --apply, also close the terminals idle for more than a day':
        'Con --apply, chiude anche i terminali fermi da più di un giorno',
    "No cheaper model could be told apart for this agent: it runs on the bot's own.":
        'Per questo agente non si distingue un modello più economico: gira su quello del bot.',
    'Conflict: {files} changed both here and on {remote}/{branch}. Nothing was pushed; the commit stays local.':
        'Conflitto: {files} è cambiato sia qui sia su {remote}/{branch}. Non è stato inviato niente; il commit resta in locale.',
    'Quota of {provider} unknown: the main automation runs, not the reserve.':
        "Quota di {provider} sconosciuta: parte l'automazione principale, non la riserva.",
    '{provider} has quota ({numbers}).':
        '{provider} ha ancora quota ({numbers}).',
    '{provider} is out of quota ({numbers}).':
        '{provider} ha finito la quota ({numbers}).',
    "Exit 0 while a provider has quota, 2 for an unknown name; for an automation":
        "Esce 0 se il fornitore ha quota, 2 se il nome è sconosciuto; per un'automazione",
    'Whose plan to read, such as claude, codex or opencode-go':
        'Di chi leggere il piano, per esempio claude, codex o opencode-go',
    "Unknown provider '{provider}': use one of {names}.":
        "Fornitore '{provider}' sconosciuto: usa uno tra {names}.",
    "Model '{name}': `aliases` must be a list of `provider/model` ids that name no online service":
        "Modello '{name}': `aliases` deve essere un elenco di id `fornitore/modello` che non nomini un servizio online",
    '{bot}: its OpenCode file is out of date, run `nexgen sync`':
        '{bot}: il suo file di OpenCode è vecchio, lancia `nexgen sync`',
    '{bot}: if its chat says "model not found", choose {model} or {short} in Orca':
        '{bot}: se la sua chat dice «model not found», in Orca scegli {model} o {short}',
    "The folder of your own compose file; the source goes where that file builds from":
        "La cartella del tuo file compose; il sorgente va dove quel file costruisce",
    "{compose} could not be read ({error})":
        "{compose} non si legge ({error})",
    "{compose} builds from '{context}', which is not a folder here":
        "{compose} costruisce da '{context}', che qui non è una cartella",
    "{service} answers but names {said}, not the commit {commit} just built: check what {compose} builds":
        "{service} risponde ma dichiara {said}, non il commit {commit} appena costruito: controlla cosa costruisce {compose}",
    "no commit":
        "nessun commit",
    "{agent} has no plan in Orca's list: no quota check, no reserve.":
        "{agent} non ha un piano nell'elenco di Orca: nessun controllo quota, nessuna riserva.",
    'Out of quota when any window reaches this percent (default: 95)':
        'Quota finita quando una finestra arriva a questa percentuale (predefinito: 95)',
    'The opposite: exit 0 only when the provider is out of quota':
        'Il contrario: esce 0 solo se il fornitore ha finito la quota',
    "Record the person's answer for this plan: daily to divide, free to run to the limit":
        'Registra la risposta della persona per questo abbonamento: daily per dividere, free per arrivare in fondo',
    '1 day left':
        'manca 1 giorno',
    '{days} days left':
        'mancano {days} giorni',
    '{provider}: {used}% of the week used, {left}. Divide what remains, about {share}% a day, or run until it is gone?':
        "{provider}: usato {used}% della settimana, {left}. Dividere quello che resta, circa {share}% al giorno, o andare finché ce n'è?",
    '{provider}: {used}% of the month used, {left}. Divide what remains, about {share}% a day, or run until it is gone?':
        "{provider}: usato {used}% del mese, {left}. Dividere quello che resta, circa {share}% al giorno, o andare finché ce n'è?",
    'Quota unknown: Orca has no reading for any plan.':
        'Quota sconosciuta: Orca non ha letture per nessun abbonamento.',
    'Percent kept for you, outside the daily split (default: 0)':
        'Percentuale che resta a te, fuori dalla divisione giornaliera (predefinito: 0)',
    'Excluded days as comma-separated ISO dates, like 2026-12-28':
        'Giorni esclusi come date ISO separate da virgola, per esempio 2026-12-28',
    'The quota state file could not be read; starting from the current reading.':
        'Il file di stato della quota non si legge; si riparte dalla lettura attuale.',
    "Unknown does not mean the plan is used up, nor that it has room: open Orca, check that the plan's "
    "account is signed in there, then run 'nexgen orca quota' again.":
        "Sconosciuta non vuol dire piena né vuota: apri Orca, controlla che l'account dell'abbonamento "
        "abbia fatto l'accesso lì, poi rilancia 'nexgen orca quota'.",
    'Quota unknown: Orca did not answer.':
        'Quota sconosciuta: Orca non ha risposto.',
    '{provider}: quota unknown':
        '{provider}: quota sconosciuta',
    '{provider}: {state}; used {numbers}; renews {renews}':
        '{provider}: {state}; usato {numbers}; rinnovo {renews}',
    'state to ask':
        'stato da chiedere',
    'state divided':
        'stato diviso',
    'state free':
        'stato libero',
    '{days} days to renewal; pace: {pace}':
        '{days} giorni al rinnovo; passo: {pace}',
    'too early to tell':
        'troppo presto per dirlo',
    'runs out before renewal':
        'finisce prima del rinnovo',
    'reaches renewal':
        'arriva al rinnovo',
    "today's cap {cap}%; {left}% left today":
        'tetto di oggi {cap}%; resta {left}% oggi',
    'today is an excluded day':
        'oggi è un giorno escluso',
    '{provider}: today is an excluded day.':
        '{provider}: oggi è un giorno escluso.',
    '{provider}: the share for today is over: {cap}%, used {used}%; tomorrow it reaches {tomorrow}%.':
        '{provider}: la parte di oggi è finita: {cap}%, usato {used}%; domani si arriva al {tomorrow}%.',
    'Day off must be a date like 2026-12-28: {value}':
        'Un giorno escluso deve essere una data come 2026-12-28: {value}',
    '{where}: only {allowed} are understood':
        '{where}: si capiscono solo {allowed}',
    "{where}: 'agent' and 'model' must each be one id, without spaces":
        "{where}: 'agent' e 'model' devono essere un identificativo ciascuno, senza spazi",
    "'{name}' already exists: add this check to it if it has none: {check}":
        "'{name}' esiste già: se non ha questo controllo, aggiungilo: {check}",
    'One line; exit 0 when something needs attention, 1 when nothing does':
        "Una riga; esce 0 se c'è qualcosa da guardare, 1 se non c'è niente",
    "'--check' only reads: run it without '--fix' and '--dry-run'.":
        "'--check' legge soltanto: lancialo senza '--fix' e senza '--dry-run'.",
    '{broken} to fix, {warnings} warnings':
        '{broken} da sistemare, {warnings} avvisi',
    'Rebase failed: {error}':
        'Riallineamento fallito: {error}',
    'The key is saved but not published ({why}): run nexgen vault push {files}':
        'La chiave è salvata ma non pubblicata ({why}): esegui nexgen vault push {files}',
    'MCP bridge':
        'ponte MCP',
    'MCP server':
        'server MCP',
    'headless browser':
        'browser senza testa',
    '{count} orphaned MCP bridges, the oldest {minutes} minutes old':
        '{count} ponti MCP orfani, il più vecchio di {minutes} minuti',
    '{count} orphaned MCP servers, the oldest {minutes} minutes old':
        '{count} server MCP orfani, il più vecchio di {minutes} minuti',
    '{count} orphaned headless browsers, the oldest {minutes} minutes old':
        '{count} browser senza testa orfani, il più vecchio di {minutes} minuti',
    '{name}: no Unsloth API key here: run `nexgen secret set {variable}`':
        "{name}: qui non c'è la chiave API di Unsloth: esegui `nexgen secret set {variable}`",
    'Create an API key in Unsloth Studio, then `nexgen secret set <NAME>` with the name in `api_key_env`':
        'Crea una chiave API in Unsloth Studio, poi `nexgen secret set <NOME>` con il nome scritto in `api_key_env`',
    'No Unsloth API key here for: {names}':
        'Qui manca la chiave API di Unsloth per: {names}',
    'Create an API key in Unsloth Studio, then run `nexgen secret set {variable}`':
        'Crea una chiave API in Unsloth Studio, poi esegui `nexgen secret set {variable}`',
    "The chat bot cannot receive its key, not in this computer's deposit: {names}":
        'Il bot di chat non può ricevere la chiave, non è nel deposito di questo computer: {names}',
    "Run `nexgen sync` (it copies Strata's own key), or `nexgen secret set {variable}`":
        'Esegui `nexgen sync` (copia da sé la chiave di Strata) oppure `nexgen secret set {variable}`',
    'The chat bot cannot receive its key until the next sync: {names}':
        'Il bot di chat non può ricevere la chiave fino al prossimo sync: {names}',
    'Run `nexgen sync`':
        'Esegui `nexgen sync`',
    "{models}: Strata's key was not saved on this computer: {why}":
        '{models}: la chiave di Strata non è stata salvata su questo computer: {why}',
    "{models}: Strata's key saved on this computer as {variable}":
        '{models}: chiave di Strata salvata su questo computer come {variable}',
    '{models} have different Strata keys: give each its own `api_key_env`':
        '{models} hanno chiavi Strata diverse: dai a ciascuno il suo `api_key_env`',
    'The key files of the chat bots were not written: {why}':
        'I file delle chiavi dei bot di chat non sono stati scritti: {why}',
    '{name}: still starting after {seconds} seconds ({state})':
        '{name}: ancora in avvio dopo {seconds} secondi ({state})',
    'no answer yet':
        'ancora nessuna risposta',
    ', last start took {seconds} s':
        ', ultimo avvio in {seconds} s',
    # --- Dreaming ------------------------------------------------------------
    "Dreaming reviews shared Vault notes and bot memory": "Dreaming esamina le note del Vault e la memoria dei bot",
    "Check whether Dreaming has work without a model": "Controlla se Dreaming ha lavoro senza avviare il modello",
    "Show the last Dreaming diary entry": "Mostra l'ultima pagina del diario di Dreaming",
    "Apply the saved Dreaming proposal with this ID": "Applica la proposta di Dreaming con questo ID",
    "Propose only, change nothing": "Salva solo una proposta",
    "Read this config file instead of the Vault's": "Leggi questo file di configurazione al posto di quello del Vault",
    "Dreaming: {rows} bot-memory items and {notes} Vault notes to review.":
        "Dreaming. Da rivedere: {rows} elementi della memoria dei bot e {notes} note del Vault.",
    "Dreaming: nothing to review.": "Dreaming. Nessuna nota o memoria da rivedere.",
    "Dreaming: nothing to change.": "Dreaming. Nessuna modifica.",
    "Dreaming: {error}": "Dreaming. {error}",
    "Unknown Dreaming arguments. See 'nexgen vault dream --help'.":
        "Argomenti di Dreaming sconosciuti. Consulta `nexgen vault dream --help`.",
    "Dreaming proposal {id}": "Proposta Dreaming {id}",
    "Dreaming has no diary entry yet.": "Il diario di Dreaming è ancora vuoto.",
    "Dreaming could not read the last diary entry.": "Dreaming non riesce a leggere l'ultima pagina del diario.",
    "Check model.command in {path}.": "Controlla model.command in {path}.",
    "Dreaming found its model command.": "Dreaming ha trovato il comando del modello.",
    "Dreaming cannot find its model command.": "Dreaming non trova il comando del modello.",
    "The model could not finish the review ({error}).": "Il modello non ha completato la revisione ({error}).",
    "the reply is not JSON ({reason} at line {line})": "la risposta non è JSON (riga {line}: {reason})",
    "the reply must be a JSON array": "la risposta deve essere un array JSON",
    "Only one note matches the missing destination.": "Una sola nota corrisponde alla destinazione mancante.",
    "Commit or stash the Vault's changes before applying Dreaming.":
        "Salva o metti da parte le modifiche del Vault prima di applicare la proposta di Dreaming.",
    "The Vault changed during Dreaming.": "Il Vault è cambiato durante Dreaming.",
    "Dreaming state must be outside the Vault.": "La cartella di stato di Dreaming deve stare fuori dal Vault.",
    "The promotion was blocked.": "La promozione è stata bloccata.",
    "The Dreaming register changed outside its planned commit.":
        "Il registro di Dreaming è cambiato fuori dal commit previsto.",
    "Dreaming could not publish the Vault changes.": "Dreaming non ha potuto pubblicare le modifiche del Vault.",
    "Use 'nexgen vault dream apply --proposal ID' to approve a proposal.":
        "Per approvare una proposta usa `nexgen vault dream apply --proposal ID`.",
    "Promote": "Promuovi",
    "Merge": "Unisci",
    "Archive": "Archivia",
    "Repair link": "Ripara collegamento",
    "Awaiting approval": "In attesa di approvazione",
    "Refused": "Rifiutata",
    "Applied": "Applicata",
    "Skipped": "Saltata",
    "Failed": "Fallita",
    "The fact belongs in the shared Vault.": "Il fatto è utile nel Vault condiviso.",
    "The notes cover the same subject.": "Le note trattano lo stesso argomento.",
    "The note is inactive.": "La nota è inattiva.",
    "The old destination is broken.": "Il collegamento punta a una destinazione mancante.",
    "{status}: {action} {paths}. {reason}": "{status}. {action} {paths}. {reason}",
    "Unknown operation.": "Operazione sconosciuta.",
    "Unknown operation": "Operazione sconosciuta",
    "Unknown row reference.": "Riferimento alla riga sconosciuto.",
    "Append fact": "Aggiungi alla nota",
    "The fact adds information to this note.": "Il fatto aggiunge informazioni a questa nota.",
    "The target note was not shown for this fact.": "La nota di destinazione non è stata mostrata per questo fatto.",
    "An append operation needs text.": "Per aggiungere un fatto serve un testo.",
    "Unknown note reference.": "Riferimento alla nota sconosciuto.",
    "Two operations write the same note.": "Due operazioni scrivono la stessa nota.",
    "{path} already exists": "{path} esiste già",
    "The source and target are the same note.": "Sorgente e destinazione sono la stessa nota.",
    "Two operations write the same archive path.": "Due operazioni scrivono nello stesso percorso di archivio.",
    "The note is already archived.": "La nota è già in archivio.",
    "The old and new destinations must be [[wikilinks]].": "La vecchia e la nuova destinazione devono essere [[wikilink]].",
    "{link} does not appear in {note}.": "{link} non compare in {note}.",
    "{link} does not name an existing note": "{link} non indica una nota esistente",
    "The plan reuses a note or memory reference.": "Il piano usa più volte una nota o un riferimento alla memoria.",
    "The operation limit was reached.": "È stato raggiunto il limite di operazioni.",
    "the usage limit was reached": "il limite d'uso è stato raggiunto",
    "The target is a bot's private memory file.": "Il bersaglio è un file privato della memoria di un bot.",
    "The target path is outside the Vault.": "Il percorso del bersaglio è fuori dal Vault.",
    "This fact only points to a bot's private memory file.": "Questo fatto è solo un rimando a un file privato della memoria di un bot.",
    "The target note could not be read.": "Non è stato possibile leggere la nota di destinazione.",
    "This fact is already in the target note.": "Questo fatto è già presente nella nota di destinazione.",
    "This note is outside the plan.": "La nota è fuori dal piano.",
    "The old link is not broken.": "Il vecchio collegamento funziona.",
    "Unsafe note path: {path}.": "Percorso della nota non consentito ({path}).",
    "{path} changed after the proposal.": "{path} è cambiata dopo la proposta.",
    "The note's frontmatter is not a mapping.": "I metadati della nota non sono una mappa YAML.",
    "From {note}": "Da {note}",
    "Other notes still link to the note being moved.": "Altre note puntano ancora alla nota da spostare.",
    "This change would break a link.": "La modifica renderebbe inutilizzabile un collegamento.",
    "The repair does not resolve a broken link.": "La modifica non ripara alcun collegamento rotto.",
    "The Vault remote points at the public engine repository.": "Il remoto del Vault punta al repository pubblico del motore.",
    "The Vault remote refused the Dreaming commits.": "Il remoto del Vault ha rifiutato i commit di Dreaming.",
    "A Vault mirror refused the Dreaming commits.": "Una copia remota del Vault ha rifiutato i commit di Dreaming.",
    # --- Il passo notturno opzionale (nexgen_core/cli/nightly_cmds.py) ------
    "Run the optional night pass": "Esegui il passaggio notturno opzionale",
    "Look only: say what would move, change nothing": "Guarda soltanto: dì cosa si muoverebbe, non cambiare nulla",
    "Only this duty (repeatable): cli, orca, dream": "Solo questo compito (ripetibile): cli, orca, dream",
    # --- Una CLI in uso (nexgen_core/agent_cli_update.py) -------------------
    "in use, retrying next night": "in uso, riprovo la prossima notte",
    "in use now; the running copy keeps the old file": "in uso adesso; la copia in esecuzione tiene il file vecchio",
    "not verifiable, it updates itself at the next night": "non verificabile, si aggiorna da sé alla prossima notte",
    "Run '{command}' to put the version that worked back, then 'nexgen nightly run --only cli'.":
        "Lancia '{command}' per rimettere la versione che funzionava, poi 'nexgen nightly run --only cli'.",
    "Orca did not say which automatic cleanup rules are on.":
        "Orca non ha detto quali regole di pulizia automatica sono accese.",
    "Update Orca or start it once, then run 'nexgen doctor' again.":
        "Aggiorna Orca o avvialo una volta, poi rilancia 'nexgen doctor'.",
    "Orca removes finished workspaces by itself.":
        "Orca toglie da solo gli spazi finiti.",
    "Orca's automatic cleanup is off for: {rules}.":
        "La pulizia automatica di Orca è spenta per: {rules}.",
    "Run 'nexgen orca plan' and turn each one on after a yes.":
        "Lancia 'nexgen orca plan' e accendile una per una, dopo un sì.",
    "Orca then removes by itself the finished workspaces this rule names; local files and unpushed commits keep them.":
        "Da lì in poi Orca toglie da solo gli spazi finiti che questa regola indica; file locali e commit non spediti li trattengono.",
    "Nothing was closed. To close those that can go: nexgen orca clean --apply":
        "Non ho chiuso niente. Per chiudere quelli che si possono chiudere: nexgen orca clean --apply",
    "Nothing was left running.":
        "Non è rimasto niente di acceso.",
    "helpers {helpers}, programs {programs}, idle terminals {terminals}, missing projects {projects}":
        "aiutanti {helpers}, programmi {programs}, terminali fermi {terminals}, progetti mancanti {projects}",
    "Orca is not installed here, so there are no terminals or projects to look at.":
        "Orca non è installato qui, quindi non ci sono terminali o progetti da guardare.",
    "Not everything could be closed.":
        "Non si è potuto chiudere tutto.",
    "Read the reason of each entry that would not close, then run 'nexgen orca clean' again.":
        "Leggi il motivo di ogni voce che non si chiude, poi rilancia 'nexgen orca clean'.",
    "List what was left running after the work; --apply closes it":
        "Elenca ciò che il lavoro ha lasciato acceso; --apply lo chiude",
    "Close what finished work left running":
        "Chiude ciò che il lavoro finito ha lasciato acceso",
    "One line; exit 0 when there is something to close, 1 when there is nothing":
        "Una riga; esce 0 se c'è qualcosa da chiudere, 1 se non c'è niente",
    "Prepare Orca on this machine, or close what finished work left running":
        "Prepara Orca su questa macchina, o chiude ciò che il lavoro finito ha lasciato acceso",
    "The keep list no longer protects workspaces from removal: {names}.":
        "L'elenco clean-keep non protegge più gli spazi dalla rimozione: {names}.",
    "Pin them in Orca; the list still protects programs.":
        "Fissali in Orca; l'elenco protegge ancora i programmi.",
    "Worker cleanup is off, so what Orca workers create is not removed.":
        "La pulizia dei worker è spenta: ciò che creano i worker di Orca non viene tolto.",
    "Remove `worker_cleanup: false` from the permission manifest.":
        "Togli `worker_cleanup: false` dal manifest dei permessi.",
    "Folders of finished workers are still there: {names}.":
        "Restano cartelle di worker finiti: {names}.",
    "The next Orca worker removes them; see worker-trace.log if they stay.":
        "Le toglie il prossimo worker di Orca; se restano, guarda worker-trace.log.",
    "Run the night pass now": "Esegui ora il passaggio notturno",
    # --- Il primo giorno e l'ultimo (installazione, promemoria) --------------
    "needed for the save reminders, and for MCP connectors or skills installed via npx":
        "serve per i promemoria di salvataggio, e per i connettori MCP o le skill installati con npx",
    "No keyboard and no --yes: the questions were skipped and nothing was set up (memory, profile and first alignment are missing). Run 'sh install.sh --yes' or 'nexgen init --yes' to use the default answers.":
        "Niente tastiera e niente --yes: le domande sono state saltate e non è stato configurato nulla (mancano memoria, profilo e primo allineamento). Esegui 'sh install.sh --yes' o 'nexgen init --yes' per usare le risposte predefinite.",
    "The NeXgen rules are not active in your CLAUDE.md. To add them without touching your text: {command}":
        "Le regole di NeXgen non sono attive nel tuo CLAUDE.md. Per aggiungerle senza toccare il tuo testo: {command}",
    "Save reminders are not active: they need Node.js, which is not on PATH.":
        "I promemoria di salvataggio non sono attivi: serve Node.js, che non è nel PATH.",
    "Keep your text and add the rules after it: {command}":
        "Tieni il tuo testo e aggiungi le regole in fondo: {command}",
    "save reminders not registered: Node.js is not on PATH. Install it, then run 'nexgen sync'.":
        "promemoria di salvataggio non registrati: Node.js non è nel PATH. Installalo, poi esegui 'nexgen sync'.",
    "{clis}: the save reminder is registered but cannot start, because Node.js is not on PATH.":
        "{clis}: il promemoria di salvataggio è registrato ma non può partire, perché Node.js non è nel PATH.",
    "Install Node.js, then run 'nexgen sync'.": "Installa Node.js, poi esegui 'nexgen sync'.",
    'Set this machine up, or remove NeXgen from it (uninstall shows first, --yes does it)':
        'Configura questa macchina, o ne toglie NeXgen (uninstall prima mostra, con --yes lo fa)',
    'Remove NeXgen from this computer; your notes stay':
        'Togli NeXgen da questo computer; le note restano',
    'Do it; without this it only shows what would go':
        'Fallo davvero; senza, mostra solo cosa toglierebbe',
    'Only show what would go':
        'Mostra soltanto cosa toglierebbe',
    'Removed:':
        'Tolto:',
    "This would be removed (run 'nexgen uninstall --yes' to do it):":
        "Questo verrebbe tolto (per farlo, esegui 'nexgen uninstall --yes'):",
    'nothing: the engine has nothing left here':
        'niente: qui il motore non ha più nulla',
    'Kept: {what}':
        'Resta: {what}',
    'Your notes, secrets and profile stay in {vault}. Delete that folder yourself only if you no longer want them.':
        'Note, segreti e profilo restano in {vault}. Cancella tu quella cartella solo se non ti servono più.',
    'engine permission rule removed':
        'tolta la regola dei permessi del motore',
    'the NeXgen rules line removed':
        'tolta la riga con le regole di NeXgen',
    'engine hooks removed':
        'tolti i ganci del motore',
    'engine copy removed':
        'tolta la copia del motore',
    'engine instructions removed':
        'tolte le istruzioni del motore',
    'engine block removed':
        'tolto il blocco del motore',
    'engine connectors removed':
        'tolti i connettori del motore',
    '{cli} connectors, not removed: {error}':
        'connettori di {cli} non tolti: {error}',
    "scheduled task '{name}'":
        "attività pianificata '{name}'",
    'scheduled task \'{name}\': Windows refused; from an administrator terminal run schtasks /Delete /TN "{name}" /F, then uninstall again':
        'attività pianificata \'{name}\': Windows ha rifiutato; da un terminale da amministratore esegui schtasks /Delete /TN "{name}" /F, poi rilancia la disinstallazione',
    '{path}: holds something of yours (logins, or files an update set aside)':
        '{path}: contiene qualcosa di tuo (accessi, o file che un aggiornamento ha messo da parte)',
    '{path}: changed by you':
        '{path}: modificato da te',
    '{path}: holds commits or a stash that exist only here':
        '{path}: contiene commit o uno stash che esistono solo qui',
    '{path}: could not be removed whole, delete it by hand':
        '{path}: non si è riusciti a toglierla per intero, cancellala a mano',
    '{path}: cannot be read, left as it is ({error})':
        "{path}: non si riesce a leggere, resta com'è ({error})",
    '{path}: safety copy of a file that is gone':
        "{path}: copia di sicurezza di un file che non c'è più",
    '{path}: safety copy that may hold something of yours':
        '{path}: copia di sicurezza che può contenere qualcosa di tuo',
    '{path}: {count} file(s) not committed, left as they are':
        '{path}: {count} file senza commit, lasciati come sono',
    # nexgen update: what the person wrote is never lost and never a reason to stop.
    "A previous update was cut off: 'nexgen update --yes' finishes it.":
        "Un aggiornamento precedente è stato interrotto: 'nexgen update --yes' lo porta a termine.",
    "The previous update to {target} was cut off at step '{step}': finishing what it left.":
        "L'aggiornamento precedente a {target} è stato interrotto al passo '{step}': porto a termine quello che ha lasciato.",
    "The new version changes files that you changed too, so nothing was installed and nothing of yours was touched:":
        "La versione nuova cambia dei file che hai cambiato anche tu, quindi non è stato installato niente e niente di tuo è stato toccato:",
    "Move your copy of what is listed out of {folder}, to the Desktop for example, then run 'nexgen update --yes' again: the new version takes its place and you can copy your changes back into it.":
        "Sposta la tua copia di quello che è elencato fuori da {folder}, per esempio sul Desktop, poi rilancia 'nexgen update --yes': la versione nuova prende il suo posto e puoi ricopiarci dentro le tue modifiche.",
    "The update to {target} failed and going back failed too ({reason}). Nothing of yours was lost. Run 'nexgen update --yes' to repair it: it goes on from where this one stopped.":
        "L'aggiornamento a {target} non è riuscito e nemmeno il ritorno indietro ({reason}). Niente di tuo è andato perso. Lancia 'nexgen update --yes' per ripararlo: riparte da dove questo si è fermato.",
    "Another program is still working in {folder}. Wait a minute, then run 'nexgen update --yes' again.":
        "Un altro programma sta ancora lavorando in {folder}. Aspetta un minuto, poi rilancia 'nexgen update --yes'.",
    "{files} changed here, not saved yet, and on another computer too. Move your copy out of {folder}, to the Desktop for example":
        "{files}: cambiato qui, non ancora salvato, e anche su un altro computer. Sposta la tua copia fuori da {folder}, per esempio sul Desktop",
    "kept by the update": "tenuto dall'aggiornamento",
    "{count} unsaved files stay as they are during an update": "{count} file non salvati restano come sono durante un aggiornamento",
    "The update to {target} was cut off before it finished. Your notes and files are safe.":
        "L'aggiornamento a {target} è stato interrotto prima della fine. Le tue note e i tuoi file sono al sicuro.",
    "gpg is not installed: updates still arrive, but nobody checks that they are signed by who makes NeXgen.":
        "gpg non è installato: gli aggiornamenti arrivano lo stesso, ma nessuno controlla che siano firmati da chi fa NeXgen.",
    "Updates are stopped on this machine: the {channel} channel installs only signed versions, and gpg, which checks the signature, is not installed.":
        "Gli aggiornamenti sono fermi su questa macchina: il canale {channel} installa solo versioni firmate, e gpg, che controlla la firma, non è installato.",
    "nexgen: an update was cut off while it replaced the program, and the program could not be put back ({reason}). Your notes are safe. Close the programs that use NeXgen, or restart the computer, then run the same command again.": "nexgen: un aggiornamento si è interrotto mentre sostituiva il programma, e il programma non è tornato a posto ({reason}). Le tue note sono al sicuro. Chiudi i programmi che usano NeXgen, o riavvia il computer, poi lancia di nuovo lo stesso comando.",
    # The texts the whole-engine check found without Italian (test_nexgen_italian_complete).
    "the live config uses an HTTP transport the shared manifest cannot represent.":
        "la configurazione attuale usa un trasporto HTTP che il manifest condiviso non sa rappresentare.",
    "the live config has HTTP headers the shared manifest cannot represent ({headers}).":
        "la configurazione attuale ha intestazioni HTTP che il manifest condiviso non sa rappresentare ({headers}).",
    "the live config carries an entry I refuse to import ({reason}).":
        "la configurazione attuale contiene una voce che non importo ({reason}).",
    "installed by its own installer: update it with '{command} update'":
        "installato dal suo installatore: aggiornalo con '{command} update'",
    "not installed": "non installato",
    "not installed here": "non installato qui",
    "installed by Homebrew: update it with 'brew upgrade {formula}'":
        "installato con Homebrew: aggiornalo con 'brew upgrade {formula}'",
    "the latest version could not be read from npm": "non ho potuto leggere da npm l'ultima versione",
    "the current binary could not be copied aside: {error}":
        "non ho potuto mettere da parte una copia del programma attuale: {error}",
    "the update failed and the previous binary could not be restored: {error}":
        "l'aggiornamento è fallito e non ho potuto ripristinare il programma precedente: {error}",
    "Absorb the {count} Claude Desktop MCP server(s) into the manifest now (review stub, nothing applied)?":
        "Assorbo ora nel manifest i {count} server MCP di Claude Desktop (solo una bozza da rivedere, non applico niente)?",
    "This engine is installed as a package, so there is no repository folder to use as the vault. Pass --root PATH (for example ~/KnowledgeVault).":
        "Questo motore è installato come pacchetto, quindi non c'è una cartella del repository da usare come Vault. Passa --root PERCORSO (per esempio ~/KnowledgeVault).",
    "Claude Desktop app holds {count} MCP server(s) outside the manifest: {names}":
        "L'app Claude Desktop ha {count} server MCP fuori dal manifest: {names}",
    "absorb them with 'nexgen import --from claude-desktop'": "assorbili con 'nexgen import --from claude-desktop'",
    "manifest.yaml STUB below -- review it, adjust it, then place it under 'servers:'.":
        "BOZZA di manifest.yaml qui sotto: rivedila, correggila, poi mettila sotto 'servers:'.",
    "Opting a server into the Desktop app itself is a separate manual 'desktop_allow: true' with 'readonly: true', or 'desktop_allow: write' for a server that writes.":
        "Abilitare un server nell'app Desktop è un passo manuale a parte: 'desktop_allow: true' con 'readonly: true', oppure 'desktop_allow: write' per un server che scrive.",
    "Or run 'nexgen import --from claude-desktop --apply' to add them (backup + re-validation).":
        "Oppure lancia 'nexgen import --from claude-desktop --apply' per aggiungerli (copia di sicurezza e nuova verifica).",
    "the Desktop config is gone: nothing to absorb.": "la configurazione di Desktop non c'è più: niente da assorbire.",
    "skipping {name}: refused by validation.": "salto {name}: la verifica lo rifiuta.",
    "nothing left to absorb.": "non resta niente da assorbire.",
    "{name}: save for this host, all hosts, externally managed, or skip?":
        "{name}: salvo per questo computer, per tutti, lo gestisci da fuori, o salto?",
    "H=host (default) / A=all {hosts} / E=external / S=skip":
        "H=questo computer (predefinito) / A=tutti {hosts} / E=gestito da fuori / S=salto",
    "wired: {names}.": "collegati: {names}.",
    "manual fix needed (secrets cut out, no reference to wire): {names}.":
        "serve una correzione a mano (segreti tolti, nessun riferimento da collegare): {names}.",
    "value for {name} (hidden, empty skips)": "valore per {name} (nascosto, vuoto per saltare)",
    "inactive until wired: {names}.": "inattivi finché non vengono collegati: {names}.",
    "externally managed (not checked): {names}.": "gestiti da fuori (non controllati): {names}.",
    "warning: {name} is referenced by {count} servers ({servers}): one value will serve all of them.":
        "attenzione: {name} è usato da {count} server ({servers}): un solo valore varrà per tutti.",
    "could not store {name}: skipped.": "non ho potuto salvare {name}: saltato.",
    "this host cannot open the secrets store yet (enroll first):":
        "questo computer non può ancora aprire il deposito dei segreti (prima va registrato):",
    "this host cannot open the secrets store yet (enroll first).":
        "questo computer non può ancora aprire il deposito dei segreti (prima va registrato).",
    "every referenced secret is already stored: materialized.":
        "tutti i segreti richiesti sono già salvati: preparati.",
    "use one value anyway?": "uso comunque un solo valore?",
    "Engine, Vault pin and deployed vault-mcp are on {commit}":
        "Motore, pin del Vault e vault-mcp pubblicato sono su {commit}",
    "DeepSeek Harness is installed but its user-global instructions are missing ({pointer_file}).":
        "DeepSeek Harness è installato ma mancano le sue istruzioni globali ({pointer_file}).",
    "DeepSeek Harness's user-global instructions ({pointer_file}) do not point to the canonical AGENTS.md file.":
        "Le istruzioni globali di DeepSeek Harness ({pointer_file}) non puntano al file AGENTS.md canonico.",
    "DeepSeek Harness reads the canonical AGENTS.md": "DeepSeek Harness legge l'AGENTS.md canonico",
    "Vault clone read-only; no remote is configured":
        "La copia del Vault è in sola lettura; non è configurato nessun remoto",
    "{cli}: the guardrail was consulted {count} times, last {minutes:.0f} minutes ago.":
        "{cli}: il guardrail è stato consultato {count} volte, l'ultima {minutes:.0f} minuti fa.",
    "Every guard unit names an engine folder that exists":
        "Ogni unità di guardia indica una cartella del motore che esiste",
    "The user's systemd bus is not reachable from this process, so the guard's timers were not checked.":
        "Il bus systemd dell'utente non è raggiungibile da questo processo, quindi i timer della guardia non sono stati controllati.",
    "Run the doctor as the user who owns the timers, with XDG_RUNTIME_DIR set (for example: XDG_RUNTIME_DIR=/run/user/$(id -u) nexgen doctor).":
        "Lancia il doctor con l'utente proprietario dei timer, con XDG_RUNTIME_DIR impostata (per esempio: XDG_RUNTIME_DIR=/run/user/$(id -u) nexgen doctor).",
    "The personal space declares status '{status}', which is not one of {valid}.":
        "Lo spazio personale dichiara lo stato '{status}', che non è tra {valid}.",
    "Use '{valid}' in the header of {filename}": "Usa '{valid}' nell'intestazione di {filename}",
    "{name}: <hidden> placeholder never replaced by hand": "{name}: segnaposto <hidden> mai sostituito a mano",
    "Run 'nexgen doctor --fix' to drop the modules the catalog no longer has; 'nexgen modules list' shows the supported states.":
        "Lancia 'nexgen doctor --fix' per togliere i moduli che il catalogo non ha più; 'nexgen modules list' mostra gli stati ammessi.",
    "Run '{command}' to see the whole result, then 'nexgen nightly run' to try again.":
        "Lancia '{command}' per vedere il risultato intero, poi 'nexgen nightly run' per riprovare.",
    "The last nightly pass left a problem: {problems}.": "L'ultimo giro notturno ha lasciato un problema: {problems}.",
    "The optional night pass has never run here.": "Il giro notturno facoltativo qui non è mai partito.",
    "The last nightly pass did not fail ({at}).": "L'ultimo giro notturno non è fallito ({at}).",
    "one CLI did not answer": "una CLI non ha risposto",
    "OpenCode {version} cannot parse the V2 `permissions` in {path}: every `opencode` invocation fails there.":
        "OpenCode {version} non riesce a leggere le `permissions` V2 in {path}: lì ogni comando `opencode` fallisce.",
    "Install the OpenCode 2 CLI and make 'opencode' on PATH resolve to it, then run 'nexgen sync'.":
        "Installa la CLI OpenCode 2 e fai in modo che 'opencode' nel PATH sia quella, poi lancia 'nexgen sync'.",
    "The OpenCode config and the installed CLI both speak V2.":
        "La configurazione di OpenCode e la CLI installata parlano entrambe V2.",
    "The OpenCode config uses V2 `permissions` but no `opencode` binary is on PATH.":
        "La configurazione di OpenCode usa le `permissions` V2 ma nel PATH non c'è nessun programma `opencode`.",
    "Install the OpenCode 2 CLI, or make 'opencode' resolve to it.":
        "Installa la CLI OpenCode 2, o fai in modo che 'opencode' sia quella.",
    "(version not readable)": "(versione non leggibile)",
    "The engine's Python environment is missing: {names}.": "All'ambiente Python del motore manca: {names}.",
    "Run 'nexgen runtime ensure' (the guard also provisions it on its next cycle).":
        "Lancia 'nexgen runtime ensure' (anche la guardia lo prepara al prossimo giro).",
    "The engine's Python environment has every essential library.":
        "L'ambiente Python del motore ha tutte le librerie essenziali.",
    "Reinstall the engine with your package manager (uv tool install --force, or pipx reinstall).":
        "Reinstalla il motore con il tuo gestore di pacchetti (uv tool install --force, o pipx reinstall).",
    "The check '{check}' could not run: {error}": "Il controllo '{check}' non è partito: {error}",
    "Run 'nexgen doctor --json' and look at this check; the rest of the report is still valid.":
        "Lancia 'nexgen doctor --json' e guarda questo controllo; il resto del rapporto resta valido.",
    "The check '{check}' had not answered after {seconds:.0f}s, so the summary went on without it.":
        "Il controllo '{check}' non aveva risposto dopo {seconds:.0f}s, quindi il riassunto è andato avanti senza.",
    "Run 'nexgen doctor' without --summary: it waits for every check.":
        "Lancia 'nexgen doctor' senza --summary: aspetta tutti i controlli.",
    "Runtime secrets and provider credentials are properly aligned":
        "Segreti e credenziali dei fornitori sono allineati",
    "The Vault's copy of the leak-scan rules differs from the engine's, so its push gate may be weaker than CI's.":
        "La copia nel Vault delle regole di ricerca fughe è diversa da quella del motore, quindi il suo controllo prima del push può essere più debole di quello della CI.",
    "secrets.env is missing (run 'nexgen secret set <NAME>' for any key to write it)":
        "manca secrets.env (lancia 'nexgen secret set <NOME>' per una chiave qualsiasi per scriverlo)",
    "Secrets or provider credentials drift detected: {issues}":
        "Segreti o credenziali dei fornitori non allineati: {issues}",
    "The Vault's leak-scan rules match the engine's":
        "Le regole di ricerca fughe del Vault coincidono con quelle del motore",
    "The MCP manifest could not be read, so the tokens were not checked ({error}).":
        "Non ho potuto leggere il manifest MCP, quindi i token non sono stati controllati ({error}).",
    "secrets.env has loose permissions ({value}), expected 0600":
        "secrets.env ha permessi larghi ({value}), dovrebbe avere 0600",
    "opencode auth.json has loose permissions ({value}), expected 0600":
        "auth.json di opencode ha permessi larghi ({value}), dovrebbe avere 0600",
    "opencode auth.json root is not an object": "la radice di auth.json di opencode non è un oggetto",
    "opencode auth.json is not valid JSON ({exc})": "auth.json di opencode non è un JSON valido ({exc})",
    "The leak-scan rule copies could not be compared: {error}":
        "Non ho potuto confrontare le copie delle regole di ricerca fughe: {error}",
    "provider key mismatch for '{provider}' between secrets.env and auth.json":
        "la chiave del fornitore '{provider}' è diversa tra secrets.env e auth.json",
    "Some declared skill dependencies are not satisfiable: {problems}":
        "Alcune dipendenze dichiarate dalle skill non si possono soddisfare: {problems}",
    "npx pins need node on the machine; git pins need their pinned workspace provisioned (the first use provisions it).":
        "i pin npx richiedono node sul computer; i pin git richiedono la loro cartella preparata (la prepara il primo uso).",
    "All declared skill dependencies are satisfiable on this machine":
        "Tutte le dipendenze dichiarate dalle skill si possono soddisfare su questo computer",
    "Out-of-manifest skills are all allowlisted ({count})": "Le skill fuori manifest sono tutte ammesse ({count})",
    "Allowlisted (not reported): {names}": "Ammesse (non segnalate): {names}",
    "The skills manifest could not be read, so declared skill dependencies were not checked.":
        "Non ho potuto leggere il manifest delle skill, quindi le loro dipendenze non sono state controllate.",
    "The local lane needs engine dependencies: reinstall the engine.":
        "La corsia locale richiede le dipendenze del motore: reinstalla il motore.",
    "Night pass {at}: {result}": "Giro notturno {at}: {result}",
    "Orca server: {status}": "Server di Orca: {status}",
    "Dreaming: {status}": "Dreaming: {status}",
    "Agent CLIs:": "CLI degli agenti:",
    "none installed": "nessuna installata",
    "Warning: {message}": "Attenzione: {message}",
    "\nTo view diff: nexgen vault quarantine --diff <branch>":
        "\nPer vedere le differenze: nexgen vault quarantine --diff <branch>",
    "To delete after reconciliation: nexgen vault quarantine --delete <branch> --yes":
        "Per cancellare dopo la riconciliazione: nexgen vault quarantine --delete <branch> --yes",
    "{path} could not be read, so it was left unchanged. Fix or remove it, then retry: {error}":
        "Non ho potuto leggere {path}, quindi è rimasto com'era. Correggilo o toglilo, poi riprova: {error}",
    "Run 'nexgen doctor' to see what is wrong with the skills manifest, then run 'nexgen skills list' again.":
        "Lancia 'nexgen doctor' per vedere cosa non va nel manifest delle skill, poi rilancia 'nexgen skills list'.",
    "connector '{name}': not a map, entry skipped": "connettore '{name}': non è una mappa, voce saltata",
    "connector '{name}': neither 'command' nor 'url', entry skipped":
        "connettore '{name}': non ha né 'command' né 'url', voce saltata",
    "connector '{label}': not a safe key (letters, digits, dot, dash, underscore), entry skipped":
        "connettore '{label}': chiave non sicura (lettere, cifre, punto, trattino, trattino basso), voce saltata",
    "connector '{label}': '{unsafe_field}' carries a control character, entry skipped":
        "connettore '{label}': '{unsafe_field}' contiene un carattere di controllo, voce saltata",
    "connector '{name}': both active and retired, entry skipped (stays retired)":
        "connettore '{name}': è sia attivo sia ritirato, voce saltata (resta ritirato)",
    "skill '{name}': not a map, entry skipped": "skill '{name}': non è una mappa, voce saltata",
    "git could not answer ({error})": "git non ha potuto rispondere ({error})",
    "'{command}' could not run ({error})": "'{command}' non è partito ({error})",
    "the source could not be copied into {dir} ({error})": "non ho potuto copiare il sorgente in {dir} ({error})",
    "{origin} is missing from the engine tree": "{origin} manca dall'albero del motore",
    "Refusing to write through a symlink loop at {path}":
        "Mi rifiuto di scrivere attraverso un anello di collegamenti simbolici in {path}",
    "{memory} GB RAM": "{memory} GB di RAM",
    "vault path": "percorso del Vault",
    "{remote}/{branch} moved during publication. The selected commit stays local; resolve the divergence before retrying. Other staged work is unchanged.":
        "{remote}/{branch} si è mosso durante la pubblicazione. Il commit scelto resta in locale; risolvi la divergenza prima di riprovare. L'altro lavoro preparato è invariato.",
    "Data has diverged from {remote}: {reason}": "I dati sono divergenti da {remote}: {reason}",
    "Could not inspect staged changes: {error}": "Non ho potuto ispezionare le modifiche preparate: {error}",
    "mirror {mirror} diverged with {count} unique commit(s); NOT overwritten (primary is safe) -- merge them by hand, then retry":
        "il mirror {mirror} è divergente con {count} commit solo suoi; NON sovrascritto (il principale è salvo): uniscili a mano, poi riprova",
    "mirror {mirror} not updated (could not inspect divergence); primary is safe, retry later":
        "mirror {mirror} non aggiornato (divergenza non ispezionabile); il principale è salvo, riprova più tardi",
    "Refusing unsafe git ref: {error}": "Rifiuto un ref git non sicuro: {error}",
    "Cannot quarantine: git status unreadable ({error})":
        "Non posso mettere in quarantena: lo stato di git non si legge ({error})",
    "Cannot quarantine while there are uncommitted changes":
        "Non posso mettere in quarantena finché ci sono modifiche non salvate in un commit",
    "Unsafe git ref: {error}": "Ref git non sicuro: {error}",
    "Modules realigned ({count})": "Moduli riallineati ({count})",
    "Engine environment provisioned ({detail})": "Ambiente del motore preparato ({detail})",
    "The package environment cannot import: {modules}. Reinstall the engine.":
        "L'ambiente del pacchetto non riesce a importare: {modules}. Reinstalla il motore.",
    "Engine environment not provisioned (host mutations are disabled)":
        "Ambiente del motore non preparato (le modifiche al computer sono disattivate)",
    "Engine environment not provisioned: no pyproject.toml next to {path}":
        "Ambiente del motore non preparato: nessun pyproject.toml accanto a {path}",
    "opencode dead 'instructions' entries removed": "tolte da opencode le voci 'instructions' morte",
    "instruction pointer {path} is a directory, left untouched":
        "il puntatore alle istruzioni {path} è una cartella, lasciato com'è",
    "runtime-permissions: {name} has an unsafe hook filename, guardrail rejected":
        "runtime-permissions: {name} ha un nome di hook non sicuro, guardrail rifiutato",
    "{name}: not mounted in {cli} (a variable it requires is not set)":
        "{name}: non montato in {cli} (manca una variabile che richiede)",
    "the gateway does not offer it": "il gateway non lo offre",
    "Run 'nexgen doctor' to see what is wrong with the MCP manifest, then run 'nexgen mcp plan' again.":
        "Lancia 'nexgen doctor' per vedere cosa non va nel manifest MCP, poi rilancia 'nexgen mcp plan'.",
    "{gateway}: the gateway cannot be behind itself; use exposure: eager":
        "{gateway}: il gateway non può stare dietro sé stesso; usa exposure: eager",
    "{cli}: {value} are routed to the gateway ({gateway}), which is not mounted there":
        "{cli}: {value} passano dal gateway ({gateway}), che lì non è montato",
    "{name}: a server that authenticates with OAuth cannot do it behind the gateway (which can only send a bearer token read from an environment variable), so every call fails with 401 while its tool list still looks healthy ({value}); give it `auth.env`, or mount it where the CLI handles OAuth itself (exposure: eager)":
        "{name}: un server che si autentica con OAuth non può farlo dietro il gateway (che sa solo mandare un token preso da una variabile d'ambiente), quindi ogni chiamata fallisce con 401 mentre l'elenco degli strumenti sembra sano ({value}); dagli `auth.env`, oppure montalo dove la CLI gestisce OAuth da sé (exposure: eager)",
    "{name}: {why} (expected one of {value}); not mounted in {cli}":
        "{name}: {why} (ammessi: {value}); non montato in {cli}",
    "Claude Desktop configuration updated": "Configurazione di Claude Desktop aggiornata",
    "DeepSeek Harness configuration updated": "Configurazione di DeepSeek Harness aggiornata",
    "DeepSeek Harness is not installed: nothing rendered for it":
        "DeepSeek Harness non è installato: non ho scritto niente per lui",
    "DeepSeek Harness profile patch not present: nothing rendered for it":
        "Manca la patch del profilo di DeepSeek Harness: non ho scritto niente per lui",
    "{id}: declares config files but no 'source' to read them from":
        "{id}: dichiara file di configurazione ma nessun 'source' da cui leggerli",
    "{id}: ships a compose file but declares no 'stack' to deploy it as":
        "{id}: porta un file compose ma non dichiara lo 'stack' con cui pubblicarlo",
    "{id}: ships a compose file but has no 'source' to read them from":
        "{id}: porta un file compose ma nessun 'source' da cui leggerlo",
    "{id}: compose file {compose_file} missing from {source}": "{id}: il file compose {compose_file} manca in {source}",
    "{id}: stack '{stack}' deployed to {dest}": "{id}: stack '{stack}' pubblicato in {dest}",
    "{id}: shim '{name}' skipped, target {target} does not exist":
        "{id}: shim '{name}' saltato, la destinazione {target} non esiste",
    "{id}: config file {rel} missing from {source}": "{id}: il file di configurazione {rel} manca in {source}",
    "{id}: compose file unreadable ({exc}); skipped": "{id}: file compose illeggibile ({exc}); saltato",
    "{id}: left '{name}' alone, it was not generated for this module":
        "{id}: ho lasciato stare '{name}', non è stato generato per questo modulo",
    "{id}: config file {rel} unreadable ({exc}); skipped":
        "{id}: file di configurazione {rel} illeggibile ({exc}); saltato",
    "{id}: enabling units failed: {value}": "{id}: l'attivazione delle unità è fallita: {value}",
    "{id}: re-enabled disabled unit(s): {value}": "{id}: riattivate le unità disattivate: {value}",
    "{id}: re-enabling units failed ({detail})": "{id}: la riattivazione delle unità è fallita ({detail})",
    "{id}: declares systemd units but no 'source' to read them from":
        "{id}: dichiara unità systemd ma nessun 'source' da cui leggerle",
    "{id}: unit {rel} missing from {source}": "{id}: l'unità {rel} manca in {source}",
    "{id}: systemctl not found; units written but not enabled":
        "{id}: systemctl non trovato; unità scritte ma non attivate",
    "{id}: unit {rel} is not text ({exc}); skipped": "{id}: l'unità {rel} non è un testo ({exc}); saltata",
    "{id}: unit stop/disable failed, files kept in place until the units actually stop (check `systemctl --user status {present}`)":
        "{id}: l'arresto delle unità è fallito, i file restano al loro posto finché le unità non si fermano davvero (controlla `systemctl --user status {present}`)",
    "no state declared; active via env gates, location assumed local (a tunnel looks local either way)":
        "nessuno stato dichiarato; attivo per le variabili d'ambiente, posizione considerata locale (un tunnel sembra locale comunque)",
    "declared state '{declared}' is invalid; treated as absent":
        "lo stato dichiarato '{declared}' non è valido; lo ignoro",
    "module does not support state '{declared}'": "il modulo non supporta lo stato '{declared}'",
    "declared {declared} but env gates {gates} are not set":
        "dichiarato {declared} ma le variabili {gates} non sono impostate",
    "Dreaming has no model command configured": "Dreaming non ha un comando del modello configurato",
    "Dreaming did not finish": "Dreaming non è arrivato in fondo",
    "the newest release tag is not a version: {tag}": "il tag di rilascio più recente non è una versione: {tag}",
    "the Orca server update runs only on Linux, where a user unit can run it":
        "l'aggiornamento del server di Orca funziona solo su Linux, dove può eseguirlo un'unità utente",
    "no Orca server unit runs on this machine": "su questo computer non gira nessuna unità del server di Orca",
    "the package's sha256 does not match the published one":
        "lo sha256 del pacchetto non coincide con quello pubblicato",
    "the package has no executable bin/orca-ide": "il pacchetto non contiene un bin/orca-ide eseguibile",
    "the package names a file outside its folder: {name}":
        "il pacchetto nomina un file fuori dalla sua cartella: {name}",
    "[mcp] render would create {path} ({cli} never launched)": "[mcp] il render creerebbe {path} ({cli} mai avviata)",
    "[mcp] render would change {path}": "[mcp] il render cambierebbe {path}",
    "[mcp] render fails: {exc}": "[mcp] il render fallisce: {exc}",
    "[skills] '{name}' is not materialized for {cli}": "[skills] '{name}' non è materializzata per {cli}",
    "[{domain}] render currently fails: {exc}": "[{domain}] il render al momento fallisce: {exc}",
    "server '{server}' declares deps.kind '{kind}', which is not one of the supported kinds (npx, git).":
        "il server '{server}' dichiara deps.kind '{kind}', che non è tra i tipi supportati (npx, git).",
    "server '{server}' declares an empty 'deps' block.": "il server '{server}' dichiara un blocco 'deps' vuoto.",
    "server '{server}' declares an unpinned npx dependency '{spec}'. Pin rule: a version is mandatory ('pkg@1.2.3'), never '@latest' or a range.":
        "il server '{server}' dichiara una dipendenza npx senza pin '{spec}'. Regola: la versione è obbligatoria ('pkg@1.2.3'), mai '@latest' o un intervallo.",
    "build step '{cmd}' for server '{server}' needs '{bin}' on the machine.":
        "il passo di build '{cmd}' del server '{server}' richiede '{bin}' sul computer.",
    "build for server '{server}' failed in '{cmd}': {tail}":
        "la build del server '{server}' è fallita in '{cmd}': {tail}",
    "server '{server}' depends on '{repo}' at rev '{rev}', which is not provisioned yet on this machine. The first lazy load will provision it; to check that git can reach it, run nexgen sync.":
        "il server '{server}' dipende da '{repo}' alla revisione '{rev}', non ancora preparata su questo computer. La preparerà il primo caricamento; per controllare che git ci arrivi, lancia nexgen sync.",
    "server '{server}' declares a git dependency without both 'repo' and 'rev'. Pin rule: a commit is mandatory.":
        "il server '{server}' dichiara una dipendenza git senza 'repo' e 'rev'. Regola: il commit è obbligatorio.",
    "server '{server}' declares git rev '{rev}', which is not a commit. Pin rule: an immutable full commit hash (40 hex) is mandatory.":
        "il server '{server}' dichiara la revisione git '{rev}', che non è un commit. Regola: serve l'hash completo e immutabile del commit (40 caratteri esadecimali).",
    "server '{server}' declares a git dependency but git is not on the machine.":
        "il server '{server}' dichiara una dipendenza git ma sul computer git non c'è.",
    "git init failed for server '{server}': {err}": "git init fallito per il server '{server}': {err}",
    "git remote add failed for server '{server}': {err}": "git remote add fallito per il server '{server}': {err}",
    "could not fetch rev '{rev}' of '{repo}' for server '{server}': {err}":
        "non ho potuto scaricare la revisione '{rev}' di '{repo}' per il server '{server}': {err}",
    "git checkout failed for server '{server}': {err}": "git checkout fallito per il server '{server}': {err}",
    "subdir '{subdir}' does not exist in '{repo}' at rev '{rev}' (server '{server}').":
        "la sottocartella '{subdir}' non esiste in '{repo}' alla revisione '{rev}' (server '{server}').",
    "cannot replace '{path}' for server '{server}': something still holds a file inside it, close it and run again.":
        "non posso sostituire '{path}' per il server '{server}': qualcosa tiene ancora un file lì dentro, chiudilo e rilancia.",
    "Timed out waiting for another provisioning run to finish (lock {path}).":
        "Tempo scaduto aspettando che finisse un'altra preparazione (lock {path}).",
    "Publishes the Vault's commits to the authoritative remote": "Pubblica i commit del Vault sul remoto autorevole",
    "manifest updated": "manifest aggiornato",
    "the new entries would break the manifest ({error}); nothing was written.":
        "le nuove voci romperebbero il manifest ({error}); non ho scritto niente.",
    "could not write the manifest ({error}); nothing changed.":
        "non ho potuto scrivere il manifest ({error}); non è cambiato niente.",
    "Save referenced variables with 'nexgen secret' before applying.":
        "Salva con 'nexgen secret' le variabili richiamate prima di applicare.",
    "Remedy for [{id}] did not confirm success (returned {res!r}); check stays broken":
        "Il rimedio per [{id}] non ha confermato il successo (ha risposto {res!r}); il controllo resta rotto",
    "Remedy failed for [{id}]: {exc}": "Il rimedio per [{id}] è fallito: {exc}",
    "hooks registered but `node` is not on PATH: guardrail hooks will never fire until it is installed":
        "hook registrati ma `node` non è nel PATH: gli hook del guardrail non partiranno finché non lo installi",
    "{warn}{name}: guardrail installation refused ({exc})":
        "{warn}{name}: installazione del guardrail rifiutata ({exc})",
    "{warn}{name}: save reminders refused ({exc})": "{warn}{name}: promemoria di salvataggio rifiutati ({exc})",
    "inspection failed at {step}, cannot verify": "ispezione fallita al passo {step}, non posso verificare",
    "cannot clone for inspection": "non posso clonare per ispezionare",
    "inspection failed: {exc}": "ispezione fallita: {exc}",
    "node and npx are not on this machine": "su questo computer non ci sono node e npx",
    "the repository is not written as owner/name": "il repository non è scritto come proprietario/nome",
    "github skill '{name}': source escapes the cloned repository":
        "skill github '{name}': il sorgente esce dal repository clonato",
    "github skill '{name}': missing SKILL.md at the declared path":
        "skill github '{name}': manca SKILL.md nel percorso dichiarato",
    "the scratch directory is not usable: {error}": "la cartella temporanea non è utilizzabile: {error}",
    "github skill '{name}': a full commit pin is required": "skill github '{name}': serve il pin completo di un commit",
    "github skill '{name}': cache is a foreign symlink; preserved":
        "skill github '{name}': la cache è un collegamento estraneo; lasciata com'è",
    "github skill '{name}': updated; old cache cleanup failed at {path}":
        "skill github '{name}': aggiornata; la pulizia della vecchia cache è fallita in {path}",
    "github skill '{name}': cache has local changes; preserved":
        "skill github '{name}': la cache ha modifiche locali; lasciata com'è",
    "github skill '{name}': cache locked by another process, keeping the previous pin and retrying next cycle":
        "skill github '{name}': cache bloccata da un altro processo, tengo il pin precedente e riprovo al prossimo giro",
    "'{name}': upstream origin without 'deps' (the pin the doctor verifies)":
        "'{name}': origine upstream senza 'deps' (il pin che il doctor verifica)",
    "skill '{name}' was skipped: its name cannot become a folder":
        "skill '{name}' saltata: il suo nome non può diventare una cartella",
    "Installed skill '{name}' at version {version}": "Skill '{name}' installata alla versione {version}",
    "the installer for '{name}' ran but left nothing the engine could find":
        "l'installatore di '{name}' è partito ma non ha lasciato niente che il motore trovi",
    "skill '{name}' is installed by its own installer but declares no install command":
        "la skill '{name}' si installa con un proprio installatore ma non dichiara il comando",
    "the installer for '{name}' failed: {reason}": "l'installatore di '{name}' è fallito: {reason}",
    "the installer for '{name}' did not finish within {seconds}s":
        "l'installatore di '{name}' non ha finito entro {seconds}s",
    "Skill '{name}' is lazy again for {target}": "La skill '{name}' è di nuovo a richiesta per {target}",
    "skill '{name}': {error} (the other skills still materialize)":
        "skill '{name}': {error} (le altre skill vengono preparate lo stesso)",
    "the fetched skill is not in {lock}": "la skill scaricata non è in {lock}",
    "the fetch recorded no content hash": "lo scaricamento non ha registrato l'hash del contenuto",
    "the fetch resolved {fetched} instead of the pinned commit":
        "lo scaricamento ha risolto {fetched} invece del commit fissato",
    "the skills CLI failed: {reason}": "la CLI delle skill è fallita: {reason}",
    "the skills CLI ran but left no {skill} skill to take":
        "la CLI delle skill è partita ma non ha lasciato nessuna skill {skill} da prendere",
    "the skills CLI did not finish within {seconds}s": "la CLI delle skill non ha finito entro {seconds}s",
    "computer '{computer}' must have one or more role names":
        "il computer '{computer}' deve avere uno o più nomi di ruolo",
    "write one role or a list such as [lead, reviewer]": "scrivi un ruolo o un elenco come [lead, reviewer]",
    "computer '{computer}' repeats a role": "il computer '{computer}' ripete un ruolo",
    "keep each role once": "tieni ogni ruolo una volta sola",
    "External team folder not found, skipped: {path}": "Cartella di squadra esterna non trovata, saltata: {path}",
    "{where}: external role cannot use the reserved pack 'core'":
        "{where}: un ruolo esterno non può usare il pacchetto riservato 'core'",
    "{where}: external role id '{id}' must start with its pack prefix '{prefix}'":
        "{where}: l'id del ruolo esterno '{id}' deve iniziare con il prefisso del suo pacchetto '{prefix}'",
    "{where}: role id '{id}' collides with an already declared role":
        "{where}: l'id del ruolo '{id}' coincide con un ruolo già dichiarato",
    "unknown pin kind '{kind}'": "tipo di pin sconosciuto '{kind}'",
    "HEAD is not a descendant of the pin: history rewritten": "HEAD non discende dal pin: la storia è stata riscritta",
    "SKILL.md missing at HEAD in the vendored scope": "SKILL.md manca a HEAD nella parte copiata",
    "hook wiring touched: {value}": "toccati i collegamenti degli hook: {value}",
    "non-prose files touched: {value}": "toccati file che non sono testo: {value}",
    "too big to batch blindly ({files} files, {lines} lines)":
        "troppo grande per accettarlo alla cieca ({files} file, {lines} righe)",
    "not a strict x.y.z version, cannot judge the jump": "non è una versione x.y.z, non posso giudicare il salto",
    "upstream is not newer": "a monte non c'è niente di più nuovo",
    "nothing moved or unreachable": "niente è cambiato, o non è raggiungibile",
    "a component of a module: replaced where it runs, after trying it, never rewritten from here":
        "è un componente di un modulo: si sostituisce dove gira, dopo averlo provato, mai riscritto da qui",
    "rev {rev} not reachable, cannot verify": "la revisione {rev} non è raggiungibile, non posso verificare",
    "cannot tell which repo to inspect": "non capisco quale repository ispezionare",
    "judge crashed: {exc}": "il giudizio si è rotto: {exc}",
    "{exe} {value} did not answer": "{exe} {value} non ha risposto",
    "{exe} {value} answered a shape this engine does not know":
        "{exe} {value} ha risposto in una forma che questo motore non conosce",
    "{exe} {value} answered something that is not JSON": "{exe} {value} ha risposto qualcosa che non è JSON",
    "Local: {local_time}\nUTC:   {utc_time}\nTZ:    {timezone}\nNTP:   synchronized={ntp_synchronized} enabled={ntp_enabled} can_ntp={can_ntp} local_rtc={local_rtc}":
        "Locale: {local_time}\nUTC:    {utc_time}\nFuso:   {timezone}\nNTP:    sincronizzato={ntp_synchronized} attivo={ntp_enabled} can_ntp={can_ntp} local_rtc={local_rtc}",
    "context: {note} (hops={hops}, cap={cap})": "contesto: {note} (passi={hops}, limite={cap})",
    " (via {via})": " (passando da {via})",
    "the neighbourhood of one note (read-only graph BFS) instead of the whole map":
        "il vicinato di una nota (visita in sola lettura) invece della mappa intera",
    "graph distance for --context (default 2)": "distanza nel grafo per --context (predefinita 2)",
    "maximum neighbours listed for --context (default 10)":
        "numero massimo di vicini elencati per --context (predefinito 10)",
    "Postponed to the next cycle: {reason}. Nothing was changed.":
        "Rimandato al prossimo giro: {reason}. Non è cambiato niente.",
    "Unattended updates on this machine now take up to a {set_unattended_ceiling} release.":
        "Gli aggiornamenti senza presidio su questo computer ora accettano fino a un rilascio {set_unattended_ceiling}.",
    "\nRedeployed on this server: {value}.": "\nRipubblicato su questo server: {value}.",
    "\nNeXgen Engine {label} installed: doctor reports no failures.":
        "\nNeXgen Engine {label} installato: il doctor non segnala guasti.",
    "\nNeXgen Engine {label} installed with no new doctor failures ({post_fail} pre-existing).":
        "\nNeXgen Engine {label} installato senza nuovi guasti del doctor ({post_fail} c'erano già).",
    "{target} was rolled back after a failed unattended update; unattended updates skip it. Review it, then run 'nexgen update --target {value}' to try again.":
        "{target} è stato annullato dopo un aggiornamento senza presidio fallito; quegli aggiornamenti lo saltano. Controllalo, poi lancia 'nexgen update --target {value}' per riprovare.",
    "Another sync is running on this machine; the unattended update is retried on the next beat.":
        "Su questo computer è in corso un'altra sincronizzazione; l'aggiornamento senza presidio riprova al prossimo battito.",
    "The engine pin is not published from this machine: it reads the Vault, and its notes are written with the vault-library.":
        "Il pin del motore non si pubblica da questo computer: legge il Vault, e le sue note si scrivono con vault-library.",
    "The unattended update to {label} failed; going back to {previous_label}.":
        "L'aggiornamento senza presidio a {label} è fallito; torno a {previous_label}.",
    "The update to {label} failed; going back to {previous_label}.":
        "L'aggiornamento a {label} è fallito; torno a {previous_label}.",
    "Rolled back to {previous_label}. Unattended updates will skip {label}; review it and run 'nexgen update --target {value}' to try again.":
        "Tornato a {previous_label}. Gli aggiornamenti senza presidio salteranno {label}; controllalo e lancia 'nexgen update --target {value}' per riprovare.",
    "Rolled back to {previous_label}; the update starts again from there.":
        "Tornato a {previous_label}; l'aggiornamento riparte da lì.",
    "the engine pin was not restored: {pin_exc}": "il pin del motore non è stato ripristinato: {pin_exc}",
    "  1. git merge {merge_mode} {label}": "  1. git merge {merge_mode} {label}",
    "  {step}. nexgen sync": "  {step}. nexgen sync",
    "  {step}. nexgen doctor --summary": "  {step}. nexgen doctor --summary",
    "  {step}. update 99-INDEX/ENGINE-PIN.txt through nexgen vault push":
        "  {step}. aggiorna 99-INDEX/ENGINE-PIN.txt con nexgen vault push",
    "nexgen vault groom: the propose pass failed (exit {code}), nothing to review -- aborting.":
        "nexgen vault groom: la fase di proposta è fallita (uscita {code}), non c'è niente da rivedere: mi fermo.",
    ", gate on {port}": ", portinaio su {port}",
    "{name}: no tool is allowed, so none is shown": "{name}: nessuno strumento è ammesso, quindi non ne mostro",
    "promoted OID: {head}": "OID promosso: {head}",
    "backlog line: {value}": "riga del backlog: {value}",
    "backlog commit: {value}": "commit del backlog: {value}",
    "publish failed (agent_sync.py exited {returncode}) -- the promotion already landed locally, inspect or revert by hand.":
        "pubblicazione fallita (agent_sync.py è uscito con {returncode}): la promozione è già in locale, controllala o annullala a mano.",
    "push_if_clean requires engine_scripts, skipping publish.":
        "push_if_clean richiede engine_scripts, salto la pubblicazione.",
    "{reason} (expected HEAD {base}, found {real_head}) -- nothing promoted, vault untouched. Clone kept for inspection at {clone}":
        "{reason} (HEAD atteso {base}, trovato {real_head}): non ho promosso niente, il Vault è intatto. La copia resta da controllare in {clone}",
    "AUDIT BLOCKED -- {reason}": "CONTROLLO BLOCCATO: {reason}",
    "your vault is UNTOUCHED -- nothing was promoted or pushed.":
        "il tuo Vault è INTATTO: non ho promosso né pubblicato niente.",
    "the quarantined clone (everything the write pass did) is kept at:":
        "la copia in quarantena (tutto ciò che ha fatto la fase di scrittura) è conservata in:",
    "inspect it by hand, then delete it once you're done with it.":
        "controllala a mano, poi cancellala quando hai finito.",
    "could not remove the promoted clone ({exc}) -- safe to delete by hand: {clone}":
        "non ho potuto togliere la copia promossa ({exc}), la puoi cancellare a mano: {clone}",
    "Removed what an interrupted removal had left: {path}": "Tolto ciò che una rimozione interrotta aveva lasciato: {path}",
    "With the gate down nothing will stop {name}. To have it stopped after {minutes} idle minutes, "
    "run: nexgen local gate start":
        "A portinaio spento nessuno spegnerà {name}. Per farlo spegnere dopo {minutes} minuti di inattività, "
        "lancia: nexgen local gate start",
    "With the gate down nothing will stop {name}, and the gate did not start it: stop it with "
    "nexgen local stop":
        "A portinaio spento nessuno spegnerà {name}, e non l'ha acceso il portinaio: spegnilo con "
        "nexgen local stop",
    'Job {name}: {problem}':
        'Lavoro {name}: {problem}',
    'a job is a mapping with at least a `name`':
        'un lavoro è un oggetto con almeno `name`',
    '`paths` must list the relative paths the model may change':
        '`paths` deve elencare i percorsi relativi che il modello può cambiare',
    '`checks` must be a list of commands, each a list of arguments: without one nothing is proved':
        '`checks` deve essere un elenco di comandi, ciascuno una lista di argomenti: senza, non si prova niente',
    '`words` must be a list of words':
        '`words` deve essere un elenco di parole',
    '`attempts` and `minutes` are whole numbers from 1 to 240':
        '`attempts` e `minutes` sono numeri interi da 1 a 240',
    'The list must be outside the work folder, where the model cannot edit it':
        'La lista deve stare fuori dalla cartella di lavoro, dove il modello non può modificarla',
    '{path} needs a `jobs` list':
        '{path} ha bisogno di un elenco `jobs`',
    'Two jobs have the same name':
        'Due lavori hanno lo stesso nome',
    'each hidden check needs `from`, a relative `to` and `run`, a list of arguments':
        'ogni prova nascosta vuole `from`, un `to` relativo e `run`, una lista di argomenti',
    'the hidden check {path} must be a file outside the work folder':
        'la prova nascosta {path} deve essere un file fuori dalla cartella di lavoro',
    '{path} cannot be read as JSON: {error}':
        '{path} non si legge come JSON: {error}',
    'a stop was asked (`nexgen local work --stop`)':
        'è stato chiesto lo stop (`nexgen local work --stop`)',
    'a game is open ({name})':
        'c’è un gioco aperto ({name})',
    'a person is at the computer (work.idle_minutes: {minutes})':
        'c’è una persona al computer (work.idle_minutes: {minutes})',
    'memory is short: {free} GB free':
        'la memoria è stretta: {free} GB liberi',
    'memory is short: {percent}% of it is promised to programs':
        'la memoria è stretta: il {percent}% è già impegnato dai programmi',
    '`work` in {path} takes only: bot, {names}':
        '`work` in {path} accetta solo: bot, {names}',
    'This system does not say whether a person is at the computer: that stop is off':
        'Questo sistema non dice se c’è una persona al computer: quello stop è spento',
    'This system does not say how much memory is free: that stop is off':
        'Questo sistema non dice quanta memoria è libera: quello stop è spento',
    'There is no Orca bot named {name} on this computer':
        'Su questo computer non c’è un bot di Orca che si chiami {name}',
    'The Orca CLI was not found':
        'La CLI di Orca non è stata trovata',
    'The bot {name} is not denied: {names}. Add the deny rules to {path} (docs/local-models.md)':
        'Al bot {name} non è negato: {names}. Aggiungi le regole di divieto in {path} (docs/local-models.md)',
    'The bot did not finish its turn in time: check its chat':
        'Il bot non ha chiuso il turno in tempo: guarda la sua chat',
    "Written by the local model {model}, judged by the job's checks.":
        'Scritto dal modello locale {model}, giudicato dalle prove del lavoro.',
    'The command took too long.\n{output}':
        'Il comando ci ha messo troppo.\n{output}',
    'Work only in this folder: {path}':
        'Lavora solo in questa cartella: {path}',
    'You may change only: {paths}':
        'Puoi cambiare solo: {paths}',
    'Make the changes with your tools. You have no terminal: the checks are run for you. If the job cannot be done well, change nothing and write {word} and why.':
        'Fai le modifiche con i tuoi strumenti. Non hai un terminale: le prove vengono lanciate per te. Se il lavoro non si può fare bene, non cambiare niente e scrivi {word} e il motivo.',
    'git {verb} failed: {error}':
        'git {verb} non è riuscito: {error}',
    '{path} is not the root of a git folder':
        '{path} non è la radice di una cartella git',
    'The work needs a branch of its own, not the main one or a detached head':
        'Il lavoro vuole un ramo suo, non quello principale né una testa staccata',
    '{path} has changes not yet committed: nothing was started':
        '{path} ha modifiche non ancora salvate con un commit: non è partito niente',
    '{path}: this name is reserved, remove your file':
        '{path}: questo nome è riservato, togli il tuo file',
    'A further check you cannot see failed: some case of the instruction is not handled yet.':
        'Un altro controllo, che non vedi, è rosso: qualche caso dell’istruzione non è ancora gestito.',
    'Red check ({command}):\n{output}':
        'Controllo rosso ({command}):\n{output}',
    'Who uses {words} (file: lines). Look at all of them before saying it is done:\n{places}':
        'Chi usa {words} (file: righe). Guardali tutti prima di dire che è finito:\n{places}',
    'The commit was refused:\n{output}':
        'Il commit è stato rifiutato:\n{output}',
    '  {outcome}, attempts {attempts}, {seconds} s {commit}':
        '  {outcome}, tentativi {attempts}, {seconds} s {commit}',
    '{path} is a new folder of its own: remove it by hand':
        '{path} è una cartella nuova a sé: toglila a mano',
    '{path}: you may not change it':
        '{path}: non andava toccato',
    'No file changed. Make the changes with your tools, or write {word} and why.':
        'Non è cambiato nessun file. Fai le modifiche con i tuoi strumenti, oppure scrivi {word} e il motivo.',
    'Your changes are still in the files: correct those.':
        'Le tue modifiche sono ancora nei file: correggi quelle.',
    'Stopping: {reason}':
        'Mi fermo: {reason}',
    '{path}: links are not allowed':
        '{path}: i collegamenti non sono ammessi',
    'The check {command} cannot start: {error}':
        'La prova {command} non parte: {error}',
    'The branch or its last commit changed during the turn: look at it':
        'Il ramo o il suo ultimo commit è cambiato durante il turno: controllalo',
    'no file changed':
        'nessun file cambiato',
    'A check committed or changed branch: look at the folder':
        'Una prova ha fatto un commit o cambiato ramo: controlla la cartella',
    '{path}: it is now empty':
        '{path}: è rimasto vuoto',
    'the minutes of the job ran out':
        'i minuti del lavoro sono finiti',
    '{done} of {tried} jobs committed, {left} still to do. Results: {path}\nRead every difference before accepting it; nothing was pushed.':
        '{done} lavori su {tried} salvati con un commit, {left} ancora da fare. Esiti: {path}\nLeggi ogni differenza prima di accettarla; non è stato pubblicato niente.',
    'Stop asked: the run ends before its next message':
        'Stop chiesto: il giro finisce prima del prossimo messaggio',
    'Give the list and `--space <folder>`, or `--stop`':
        'Indica la lista e `--space <cartella>`, oppure `--stop`',
    'The results file must be outside the work folder':
        'Il file degli esiti deve stare fuori dalla cartella di lavoro',
    'Say which bot works: `--bot <name>`, or `work.bot` in the models file':
        'Di’ quale bot lavora: `--bot <nome>`, oppure `work.bot` nel file dei modelli',
    'the local model does a list of jobs; only proven work is committed':
        'il modello locale fa una lista di lavori; si salva solo ciò che passa le prove',
    'JSON file with the jobs (docs/local-models.md)':
        'file JSON con i lavori (docs/local-models.md)',
    'clean git folder, on its own branch, where the model writes':
        'cartella git pulita, su un ramo suo, dove il modello scrive',
    'Orca bot of the local model (default: work.bot in the models file)':
        'bot di Orca del modello locale (di base: work.bot nel file dei modelli)',
    'JSON lines file of the outcomes (default: beside the list)':
        'file di righe JSON con gli esiti (di base: accanto alla lista)',
    'ask the run under way to stop':
        'chiede al giro in corso di fermarsi',
    'Another run is already working on this computer':
        'Su questo computer sta già lavorando un altro giro',
    'Bot {bot}; jobs to do: {jobs}':
        'Bot {bot}; lavori da fare: {jobs}',
    'It would stop now: {reason}':
        'Adesso si fermerebbe: {reason}',
    'The bot {name} does not run on OpenCode: its permissions cannot be checked':
        'Il bot {name} non gira su OpenCode: i suoi permessi non si possono controllare',
    '`orca {verb}` failed: {error}':
        '`orca {verb}` non è riuscito: {error}',
    'The bot {name} has no open Home Chat: open it in Orca':
        'Il bot {name} non ha la sua chat principale aperta: aprila in Orca',
    'The message is too long: shorten the instruction of the job':
        'Il messaggio è troppo lungo: accorcia l’istruzione del lavoro',
    "The bot's turn did not succeed ({outcome}): check its chat":
        'Il turno del bot non è riuscito ({outcome}): guarda la sua chat',
    # --- nexgen_local/gate_resume.py ---
    "no answer in {seconds} seconds": "nessuna risposta in {seconds} secondi",
    "the video card is wanted by something else": "la scheda video serve ad altro",
    "{name}: conversation not saved, the disk is almost full": "{name}: conversazione non salvata, il disco è quasi pieno",
    "{name}: conversation not saved ({reason})": "{name}: conversazione non salvata ({reason})",
    "{name}: conversation saved ({tokens} tokens, {seconds} s)": "{name}: conversazione salvata ({tokens} token, {seconds} s)",
    "{name}: conversation not restored ({reason})": "{name}: conversazione non ripresa ({reason})",
    "{name}: conversation restored ({seconds} s)": "{name}: conversazione ripresa ({seconds} s)",
    "{name}: resume_chat is on but the Strata run config does not have slot_save_path set to {folder}": "{name}: resume_chat è acceso ma nel file di avvio di Strata slot_save_path non è impostato a {folder}",
    "cleanup of the saved conversation failed: {error}": "pulizia della conversazione salvata non riuscita: {error}",
    "Model '{name}': `gate.resume_chat` must be true or false": "Modello '{name}': `gate.resume_chat` deve essere true o false",
    "Model '{name}': `gate.resume_chat` works only with `engine: strata`": "Modello '{name}': `gate.resume_chat` vale solo con `engine: strata`",
}
