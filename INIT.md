# NeXgen Engine: primo avvio / first start

> Questo file è per un assistente (Claude Code, Codex, OpenCode, Antigravity) che guida l'installazione al posto tuo.
> Non ti serve per installare: `nexgen init` fa lo stesso da solo. / This file is for an assistant that guides the
> install for you. You do not need it to install: `nexgen init` does the same on its own.

NeXgen Engine è distribuito con licenza **PolyForm Noncommercial 1.0.0** (testo in `LICENSE`): uso libero per scopi non
commerciali. Per l'uso commerciale vedi `COMMERCIAL.md`. / It is licensed under **PolyForm Noncommercial 1.0.0** (see
`LICENSE`): free for noncommercial use. For commercial use see `COMMERCIAL.md`.

---

# Versione italiana

Sei l'installer. La persona non è tecnica: parla con parole semplici, fai una cosa alla volta, e non chiederle niente che
il motore può decidere da solo.

## Il percorso

1. Nella cartella del Vault lancia `nexgen init --json`. Trova da solo le CLI installate, lascia i moduli come sono e prepara
   la macchina. Prima chiedi tu alla persona le due cose della memoria (qui sotto) e passale come opzioni; se non vuole
   rispondere, `nexgen init --yes --json` non chiede niente e tiene la memoria su questo computer.
2. Leggi l'oggetto JSON che stampa. `done` dice cosa è stato fatto. `todo` dice cosa resta, nell'ordine giusto, con il
   comando di ogni passo.
3. Per ogni voce di `todo`: dì alla persona in una riga cosa fai, chiedi il sì, lancia il comando. In genere sono
   `nexgen doctor` (se c'è qualcosa da sistemare) e `nexgen orca plan` (i passi che preparano Orca qui).
4. Chiudi dicendo: "Adesso scrivi al tuo bot in Orca. Fa lui il resto."

Se un comando fallisce, riporta l'errore com'è e il comando da lanciare dopo. Non dire mai "fatto" se è finito con un errore.
Prima di cominciare, `nexgen init --check` guarda cosa manca senza scrivere niente.

## La memoria, in tre forme

Per chi è (solo per la persona, o per un'azienda) e dove vive. `--dry-run` mostra il piano senza scrivere.

- **Su questo computer** (nessun server): `nexgen init --yes --json`. Controllo: `nexgen memory status`.
- **Su un suo server**: `nexgen init --memory server --server-url https://memory.example.com/mcp --json`. Il token lo
  scrive la persona alla tastiera: `nexgen secret set VAULT_LIBRARY_TOKEN --this-host`. Server da preparare:
  `nexgen init --memory new-server --json` dice i passi.
- **Azienda**: `nexgen init --for company --memory server --server-url https://memory.example.com/mcp --company-role office --spaces administration --json`.

## Scelte fini, per chi le vuole

Solo se la persona le chiede. Tutto si può cambiare anche dopo, dalla chat di un bot.

- **Le domande di dettaglio** (quante CLI, quante macchine, dove vivono i servizi): `nexgen init --advanced`.
- **I moduli** (memoria, OCR, automazioni, browser, modello locale): `nexgen modules list` mostra gli stati, `nexgen modules set <modulo> <stato>` ne cambia uno. Il comando rifiuta uno stato che il catalogo non permette: non inventarne altri.
- **Un setup già esistente** (server MCP e skill messi a mano nelle CLI): `nexgen inventory` guarda senza toccare. Per portare dentro i server dell'app Claude Desktop: `nexgen import --from claude-desktop --dry-run`, poi `--apply`. Per ogni altra cosa: `nexgen mcp add`, `nexgen skill list`.
- **I servizi**: tutto locale (predefinito), sulla stessa macchina con Docker (`nexgen stack up`), oppure su un server (`03-INFRA/deploy/`). Un server è un computer sempre acceso che si affitta online.
- **I documenti della persona** (un CV, le regole dell'azienda, il marchio): chiedi se vuole portarli dentro il Vault e salvali in `04-NOW/current-focus.md`, `01-NOTES/` o `02-PROJECTS/`.
- **I segreti** (chiavi, token): restano sulla macchina, mai in git e mai in chat. Si scrivono alla tastiera di quella macchina. Il percorso è in `99-SECRETS/README.md`.
- **Prerequisiti**: Git e Python 3.11 con il suo pacchetto venv (`sudo apt install python3-venv` su Ubuntu). Node.js serve solo per i server e le skill che partono con `npx`.
- **Più persone sullo stesso Vault**: leggi `docs/it/team.md` e `SECURITY.it.md` prima. Il Vault ha un solo profilo e un solo token.

---

# English version

You are the installer. The person is not technical: use plain words, do one thing at a time, and do not ask anything the
engine can decide for itself.

## The path

1. In the Vault folder run `nexgen init --json`. It finds the installed CLIs by itself, leaves the modules as they are
   and prepares the machine. First ask the person the two things about the memory (below) and pass them as options; if
   they would rather not answer, `nexgen init --yes --json` asks nothing and keeps the memory on this computer.
2. Read the JSON object it prints. `done` says what was done. `todo` says what is left, in the right order, with the
   command of each step.
3. For each `todo` entry: tell the person in one line what you will do, ask for a yes, run the command. Usually these are
   `nexgen doctor` (if something needs fixing) and `nexgen orca plan` (the steps that set Orca up here).
4. Close with: "Now write to your bot in Orca. It runs the rest."

If a command fails, report the error as it is and the command to run next. Never say "done" if it ended with an error.
Before starting, `nexgen init --check` looks at what is missing and writes nothing.

## The memory, in three forms

Who it is for (only the person, or a company) and where it lives. `--dry-run` shows the plan and writes nothing.

- **On this computer** (no server): `nexgen init --yes --json`. Check: `nexgen memory status`.
- **On their server**: `nexgen init --memory server --server-url https://memory.example.com/mcp --json`. The person types
  the token at the keyboard: `nexgen secret set VAULT_LIBRARY_TOKEN --this-host`. A server still to prepare:
  `nexgen init --memory new-server --json` says the steps.
- **Company**: `nexgen init --for company --memory server --server-url https://memory.example.com/mcp --company-role office --spaces administration --json`.

## Fine choices, for whoever wants them

Only if the person asks. Everything can also be changed later, from a bot's chat.

- **The detailed questions** (how many CLIs, how many machines, where the services live): `nexgen init --advanced`.
- **The modules** (memory, OCR, automations, browser, local model): `nexgen modules list` shows the states, `nexgen modules set <module> <state>` changes one. The command refuses a state the catalog does not allow: do not invent another.
- **An existing setup** (MCP servers and skills added by hand to the CLIs): `nexgen inventory` looks without touching. To bring in the servers of the Claude Desktop app: `nexgen import --from claude-desktop --dry-run`, then `--apply`. For anything else: `nexgen mcp add`, `nexgen skill list`.
- **The services**: all local (the default), on the same machine with Docker (`nexgen stack up`), or on a server (`03-INFRA/deploy/`). A server is an always-on computer you rent online.
- **The person's documents** (a CV, company rules, the brand): ask whether they want them in the Vault and save them in `04-NOW/current-focus.md`, `01-NOTES/` or `02-PROJECTS/`.
- **Secrets** (keys, tokens): they stay on the machine, never in git and never in chat. They are typed at that machine's keyboard. The path is in `99-SECRETS/README.md`.
- **Prerequisites**: Git and Python 3.11 with its venv package (`sudo apt install python3-venv` on Ubuntu). Node.js is only needed for servers and skills that start with `npx`.
- **Several people on one Vault**: read `docs/team.md` and `SECURITY.md` first. The Vault has one profile and one token.
