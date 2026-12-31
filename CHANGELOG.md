# Changelog

All notable changes to the NeXgen engine are documented here. Format loosely
follows [Keep a Changelog](https://keepachangelog.com/); versioning is
[Semantic Versioning](https://semver.org/).

This file tracks the **engine** (this repo). Your own data — manifests,
instructions, skills, secrets — lives in your KnowledgeVault and is not part
of any engine release.

## [Unreleased]

### Changed

- `discipline.py gate` no longer starts the per-commit test proofs while a quick check is already red (shell, test integrity, swallowed errors, launches with no console, leak scan, a commit without its test). It lists every quick failure, names the commits whose proofs were not run and says which checks stopped them; the result is red as before. `gate --all-errors` runs everything at once. In projects set up with `discipline init` again, the pre-push hook also says when the smoke was not run.
- `nexgen vault dream --check` now exits 0 when there is work, 1 when there is nothing to do (or Dreaming is off) and 2 when the check itself fails; a failed check is also written in the diary. Before, a failure exited 1 like an idle night.

### Added

- The Dreaming diary records the model calls of a pass, with the tokens in and out when the model command prints them (`claude -p --output-format json`, or an OpenAI-style reply).
- `discipline.py` refuses a new launch that leaves the child with no console: `detached: true` in JavaScript or TypeScript and `DETACHED_PROCESS` in Python, tests included. On Windows every console program below such a child opens a window, also with `windowsHide`. A launch that needs it says why with `nexgen: allow reason="..."`.

### Fixed

- Dreaming asked to merge or archive a note after seeing its first 600 characters. The model is now asked again with the whole text, in parts when it is long; a note that cannot be read whole is left alone, and a merge that would drop a sentence with a date, figure, path, command or link is refused.
- Dreaming no longer brings back a merge, archive or link repair it already proposed or refused while the notes involved are unchanged.
- Dreaming no longer proposes what the Vault already says. It searches the whole text of every note for the sentences that talk about the same fact and shows them to the model, then refuses, without a model, a fact with the same subject and the same dates and numbers. Two different dates or values become a `conflict` that shows both and writes nothing.
- On Windows, a test of the worker hook started a detached `python.exe`, which from a virtual environment can open a window; it now starts `pythonw`, as an installed machine does.

## [4.5.0] - 2026-12-30

### Added

- One Orca bot can hold two local models and you pick between them, from the phone too: an entry with your own `start`, `stop` and `health` commands can declare `chat: opencode-adapter`, its `model` and `ctx`, and the same `bot` as a Strata or Unsloth entry. `nexgen sync` lists each model on the port of its gate and allows no other provider.
- A game takes the video card back from the local model: a model the gate started, or is starting, is stopped within about ten seconds of a `game_processes` program opening, also in the middle of an answer, which ends with "the video card is busy". A model started by hand is left alone.

### Fixed

- A streamed answer of a model behind the gate reaches the chat while it is written; the gate was holding it in blocks of 64 KB.

- With a game open, a local chat bot now shows "the video card is busy" at once: OpenCode was retrying the gate's refusal ten times, about a minute and a half.

- On Windows, `nexgen doctor --fix` no longer doubles the line endings of a manifest it repairs: the other lines keep their bytes.

## [4.4.0] - 2026-12-27

### Added

- `nexgen local work <list.json> --space <folder>`: the local model's bot does a list of coding jobs one at a time; only what passes the job's own checks is committed, on a branch of its own, and nothing is pushed. It stops by itself when a person is at the computer, a game is open or memory is short. New skill `nexgen-local-work` says when it pays.

### Fixed

- `nexgen local gate status` with the gate down and its model up now says nothing will stop it, and which command to run.
- A folder ending in `.removing`, left by an interrupted removal, now goes by itself at the next round once the engine is installed again.
- With the language set to Italian, about three hundred messages that still came out in English are now in Italian.
- When a plan's quota cannot be read, `nexgen orca quota` now says what to do about it.
- On Windows, starting the local gate no longer opens a Terminal window: what stays running in the background gets a console that is never shown.

## [4.3.0] - 2026-12-25

### Changed

- Installing, updating, removing and installing again were tried from nothing on clean Windows and Linux computers, power cuts included: notes and settings were never lost.

### Updating from 4.2.0 or 4.1.x

This one update is still done by the old program, which refuses to start when files are not saved. If it does, run
these in your NeXgen folder, then `nexgen update` again:

```sh
git config user.name "Your Name"
git config user.email "you@example.com"
git add -A
git commit -m "my changes"
```

### Added

- `nexgen orca quota` with no name shows each plan's pace on every long window and, when a plan will run out before it renews, prints the question to put to the person with its two commands (`question` in JSON). The answer, `--pace daily [--keep 26] [--days-off 2026-12-28]` or `--pace free`, is one per plan, shared by every agent on the computer, and lasts until the window it was tied to renews. With `daily` the check exits 1 once today's share is used (`--missing` inverts it); with no answer or `free` it behaves as before.
- `nexgen uninstall` shows what it would remove and, with `--yes`, takes back what the engine wrote on this computer;
  notes, secrets and files you changed stay, and it says where.

### Changed

- The cleanup of what Orca workers create has its own switch, `worker_cleanup`, on by default. `save_reminders: false` no longer turns it off: who had it off finds the cleanup on again (Codex may ask to trust the hooks).

### Fixed

- A Claude Code just installed, with no `settings.json` yet, gets the save reminders: the engine creates the file with only its own hooks. The same for an Antigravity that ran and never changed a setting; one never started is no longer reported by `nexgen doctor`.
- Installing again after `nexgen uninstall`, or on a second computer with the same Vault, sets the memory up: a filled profile in the Vault no longer counts as a memory on this computer. `nexgen doctor` lists a memory that is not set up as a thing to fix, with its command.
- An engine environment that was cut while being built or removed is built again from nothing, instead of stopping on a library it cannot import.
- On Windows, `nexgen`, the scheduled check, the local gate and the module commands work when the user folder has an
  accent: launchers no longer spell that folder, and scripts and Task Scheduler answers are read in Windows' own encoding.
- On a computer without Node.js the save reminders are no longer registered (they could not start and failed on every turn); a sync takes back the ones left behind, and `nexgen doctor` says so instead of reporting them as fine.
- `install.sh --check` stops on the same things as the real install, a missing `python3-venv` included.
- Without a keyboard and without `--yes` the installer says what is missing and exits 2 instead of 0.
- A person who already has their own `CLAUDE.md` is told at the end that the NeXgen rules are not active there, with the command that adds them without changing their text; "Nothing else is required" is no longer printed when something is missing.
- `nexgen doctor` prints one line for every warning it counts; the detail stays in `-v`.
- The README's start lines work one after another in the same window, on Linux and on Windows.
- `nexgen update` no longer refuses to start because of notes, settings or files that are not saved yet: they stay byte for byte as they were, also when the update fails or is killed. It stops only when you changed an engine file that the new version changes too, names it, and says what to do without Git.
- An update cut off in the middle is finished by running `nexgen update --yes` again. Notes saved or written after the cut stay in the folder and in the history, and no message asks for a Git command any more. When an update has to go back, what arrived meanwhile comes along. `rollback_command` in the `--json` answer is now always `null`.
- An update cut off in the instant it replaces the program itself no longer leaves a `nexgen` that does not start. A spare copy of the program sits in the state folder while the files move; the next `nexgen` command uses it to put the engine back, then runs.
- `nexgen doctor` counts an update that was cut off as a thing to fix, with its version and the command that finishes it. It also says when `gpg` is missing, what that means for updates and how to install it.
- `SECURITY.md` said a machine without `gpg` refuses unattended updates. It installs them, as it does by hand, and says the signature was not checked: the page now says what the engine does. No signature check changed.
- An install on a machine where Git has no name set, or where commit signing does not work, no longer leaves its own files pending. On such a machine the first new release also moved saved notes and settings out of the folder, into a quarantine branch: they now stay where they are.
- Worker cleanup on Linux: the program that waits for the delivery runs as a transient `systemd --user` service, so closing the worker's terminal no longer ends it. Without `systemd-run`, or when it refuses (logged), it works as before.
- A delivered worker whose terminal Orca still holds keeps its programs and folder. Where the user's home folder reads like a CLI's package (a user named `openclaw`), the card no longer records the hook itself as the worker's agent.
- OpenCode: the cleanup also starts from the command that sends `worker_done`, so it no longer depends on the turn ending. In the other CLIs a terminal released before the turn ends leaves the folder to the next worker.
- Each user has their own folder for workers (`nexgen-<uid>`), so a second user no longer gets `Permission denied`; folders under the old shared name are removed by their owner, and a folder that vanishes during the sweep no longer stops it.
- OpenCode workers: from the agent's first shell command, temporary files go into the worker's folder. A file written to `/tmp` by naming that path is still not removed. Not yet tried on a live OpenCode.
- `release ship` merges with `--admin --match-head-commit`, after the checks are green on that head; after a merge done by hand, a rerun proves the merge commit on this machine (same tree only) instead of waiting forever, and a long wait names the missing checks.

## [4.2.0] - 2026-12-25

### Added

- What an Orca worker creates goes with it once its work is delivered: the programs that carry its code are closed and its own temporary folder is removed. A worker that died is cleared by the next one, and `nexgen doctor` names folders that stayed. It runs from the save-reminder hooks, so `save_reminders: false` turns it off too.
- `nexgen orca clean` lists, and with `--apply` closes, the programs a finished worker left running (demos, test servers, browsers with no window), only when nobody can be waiting for them; every other one stays with its reason. `--apply --unattended` runs the whole cleanup as an automation's check, with no model: silent and exit 1 when all is well. The proposed daily cleanup uses it.
- Team roles can come from another product: list its folders under `team_packs` in `modules.state.yaml` and `nexgen team plan`, `offer` and `adopt` see them. A missing folder is a warning, a clashing role name is refused.

### Changed

- `nexgen orca clean` no longer removes workspaces: Orca's own Workspace Cleanup covers it (`--into` is gone, `clean-keep.txt` now protects programs and terminals only; pin a workspace in Orca to keep it). `nexgen orca plan` turns that cleanup's rules on after a yes and `nexgen doctor` says which are off. A test run keeps only its last failed one.
- A headless test browser with a temporary profile is now closed only by the stricter rules for programs (idle for an hour, nothing connected) instead of after ten minutes.
- The proposed team has a head on the always-on server and a second in command on the development computer; the council runs only on request, with its cost stated first.
- Telegram add-on docs now point to Orca's built-in Telegram connector; the standalone bridge is archived.

### Fixed

- The third-party guardian, `skill add` and `update --show` no longer leave their temporary clones behind on Windows.
- Backup rotation can no longer remove the copy it has just made when two copies share the same clock tick on Windows.
- `nexgen vault groom` keeps only its last ten logs in the temporary folder.
- Dreaming now keeps a short, redacted tail of the model's error text in the diary, names a reached usage limit in plain words, refuses proposals aimed at bot memory or outside the Vault, refuses an append already present in the destination note, and tells the model to keep single-bot working rules out of the Vault.

## [4.1.15] - 2026-12-13

- Local OCR is retired; models read images directly.

### Added

- MCP adoption previews now read OpenClaw and DeepSeek Harness configs, preserving command, arguments, URLs and named bearer credentials without applying changes.
- The optional nightly pass can now be scheduled by an Orca automation with `nexgen nightly run --only cli --only dream --json`; the engine keeps the run command and removes its local timer controls.
- The VPS bootstrap now skips n8n unless `N8N_ENABLED=1` is set in `.env`; the stack remains available as an optional add-on.

### Changed

- The doctor no longer reports obsolete Telegram token names; `alerts.channel` still checks the webhook and desktop notification paths.

### Changed

- The public MCP manifest now ships only engine-owned servers; use Orca for Google Drive and add third-party servers to your private manifest with `nexgen mcp add`.

### Fixed

- The night pass no longer breaks a CLI that is running on Windows. It reads the process table, matches the CLI's executable or npm package folder (never the name alone), leaves a running CLI for the next night with `in_use`, and still updates it on Linux and macOS, where the running process keeps the old file; the line says it was in use. A failed install whose rollback also fails is reported as broken, and the doctor names the `npm install -g <package>@<version>` command that puts the previous version back. A dry run now prints the installed version and the version npm offers, instead of the same version twice; an already current CLI says only `up_to_date`, without a repeated arrow or an in-use note, and Antigravity in a dry run is `unverifiable` with "not verifiable, it updates itself at the next night" because its own updater alone knows the next version.

## [4.1.14] - 2026-12-12

### Fixed

- The local model gate no longer starts a model while the video card is busy with a game or has less free memory than the model needs: it answers HTTP 503 (`card_busy`, "scheda video occupata, riprova più tardi") at once and queues nothing. The free memory comes from `nvidia-smi`; the games are the file's top-level `game_processes` (default `forzahorizon6`), and a missing or failing query never blocks.
- When the model's server refuses a conversation longer than its context, the gate returns HTTP 400 `context_length_exceeded` with "la conversazione è troppo lunga per il modello locale, apri una chat nuova", sends the request once and does not retry.
- Switching between two gated models still works: the game check runs before anything else, then the other model is stopped, and only then does the gate wait up to ten seconds for its video memory. A refusal for a game leaves the running model alone.

## [4.1.13] - 2026-12-11

### Changed

- Dreaming compares memory candidates with relevant Vault passages and can append new facts to existing notes or propose a new note. Bot memory stays read-only and promotions no longer depend on a minimum author count.

## [4.1.12] - 2026-12-11

### Changed

- Dreaming (`nexgen vault dream`) reviews old Vault notes in rotation, repairs unambiguous links without a model, and prioritizes facts independently recorded by bots. Saved proposals can be approved later. The optional automatic mode uses the shared clone audit and leaves a local diary. See [Dreaming](docs/en/dreaming.md).
- Dreaming requires two independent bots by default before promoting a memory fact. Machine-readable CLI output escapes non-ASCII characters so redirected JSON works across terminal encodings.
- Regole comuni dei bot in un solo blocco (`team/common.yaml`): niente frasi di cortesia, cura dell'accesso alla vita della persona, avviso quando il bot cambia le proprie istruzioni, domande che non bloccano con raccomandazione e scadenza.
- Il rapporto del worker separa i fatti verificati dal vero da quelli presunti (il presunto su cui poggia il risultato va in cima) e riferisce una volta sola alla fine; chi coordina rilegge alla consegna, prima che il lavoro esca.

## [4.1.11] - 2026-12-11

### Added

- Company memory setup deploys an isolated semantic index per space when the Hybrid RAG add-on is configured. The doctor checks index readiness and freshness through each mounted space connector, and a space without the add-on is a warning rather than a fault.
- Each space's semantic index asks for its own search secret, minted by the deploy into private env files; the MCP server sends it and no caller identity it cannot prove.
- First release of the nightly Vault proposal pass, now called Dreaming.
### Changed

- Il promemoria di salvataggio è meno insistente: la prima richiesta arriva dopo 40 chiamate a strumenti senza
  scritture nel Vault (era 15) e si ripete ogni altre 40 (era 30), sempre al massimo 4 volte per sessione.
- I promemoria di salvataggio tacciono solo nella cartella di un bot (`bot.json` e `SOUL.md`), né allo Stop né dopo un riassunto. Le chat di una persona, anche dentro Orca, e i worker li ricevono alla soglia di 40 chiamate, come le altre sessioni.

### Fixed

- La CI programmata non annulla più la CI di un rilascio: il gruppo di concorrenza include l'evento (`push`, `pull_request`, `schedule`).
- The scheduled CI no longer cancels the CI of a release: the concurrency group includes the event (`push`, `pull_request`, `schedule`).

## [4.1.10] - 2026-12-11

### Changed

- Prima gli occhi nel lavoro affidato: la skill di orchestrazione, il modello di handoff e la disciplina chiedono di
  costruire la verifica prima della modifica e di riportare prima e dopo, senza dire «migliorato» senza misura.

### Fixed

- Il portinaio non spegne un modello mentre sta servendo una richiesta: un turno più lungo di `idle_minutes`
  (una generazione lunga, uno strumento lento) veniva interrotto a metà e il resto della richiesta falliva.
- `nexgen local --help` works on Windows again: the gate's modules loaded the MCP SDK, and with it
  `asyncio`, just for their help text, and a process without `SYSTEMROOT` cannot start the network
  stack there. The SDK is now imported only when a tool server really starts.

## [4.1.9] - 2026-12-10

### Changed

- Il portinaio dei modelli locali: accende il modello alla richiesta, spegne l'altro e lo spegne dopo 15 minuti; strumenti in sola lettura anche per l'uncensored.

## [4.1.8] - 2026-12-10

### Changed

- Il bot Orca di Strata usa gli strumenti del server (web, Vault in lettura, lazy-mcp senza scritture).

### Fixed

- A chat-adapter bot on a Strata model can use the Strata server's own tools: every request now carries
  `"strata_mcp": true`, so Strata's read-only web search, Vault and tool catalogue run inside Strata and the chat
  shows the answer, never a tool call. The model is also declared to OpenCode as having no tools
  (`capabilities.tools: false`), so it is never offered one it cannot run and no longer writes the call out as text.
  Run `nexgen sync` once.

## [4.1.7] - 2026-12-08

### Fixed

- `nexgen orca plan` no longer puts a quota check or a reserve twin on an agent that has no plan in Orca's list (a local model, for one): that round would never have started. The step says so.
- `nexgen deploy vault-mcp --source <folder>` copies the source where that folder's compose file builds from and uses the `.env` beside it. It no longer reports success when the server then names another commit, or none, than the one just built.
- A chat-adapter bot answers in plain words: its system prompt now says there are no tools or commands and that Orca's rules about replying by mail or saving memory are to be ignored, instead of the model typing those commands out as its answer. Run `nexgen sync` once.
- A chat-adapter bot answers in Orca when Orca asks for its model under another id: the bot's file now also declares `local/<name>` and the entry's new `aliases`, all on this computer, instead of refusing with `model not found`. Run `nexgen sync` once; the doctor warns about a file written the old way and, until the bot has answered, names the model to choose in Orca.
- `nexgen orca quota` no longer reads a mistyped provider as "has quota": a name Orca does not list exits 2 and prints the valid ones, with or without `--missing`. Names are matched ignoring case, hyphens and underscores, so `opencodeGo` and `opencode-go` are the same plan.
- `nexgen update` no longer goes back at the first attempt on a computer whose Vault is behind: an engine pin that another computer already published is not a conflict any more. The fix is in `nexgen vault push`, so it already applies to the update that installs it.
- Going back leaves no unpublished pin commit in the Vault, and one left by an earlier attempt no longer stops the next update.
- `nexgen update` waits when another alignment of this machine holds the lock, instead of going back; `nexgen vault push` answers that case with exit 75.
- Every `nexgen update` leaves a record (the last five, in `update-log/` of the state folder), and one that goes back ends with a single line saying why and what to do.
- `nexgen doctor` warns in one line when the last update was undone, with the reason from its record.

## [4.1.6] - 2026-12-08

### Added

- `nexgen orca quota <agent>` is a check with no model for an automation: exit 0 while the session, week and month windows Orca reports are under 95% (`--below`), 1 otherwise, `--missing` for the opposite. It reads only `orca account list --json`; when Orca cannot say, the main round starts and the reserve does not.
- `nexgen doctor --check` exits 0 when something is broken or warns and 1 when nothing does.
- `team-models.yaml`, beside the MCP manifest, says which model each tier of the team runs on and, optionally, a reserve. `nexgen orca plan` then proposes a recurring round as a pair, the main one with quota and its twin without. A round marked sensitive never has a twin.

### Changed

- The proposed weekly health check starts behind `nexgen doctor --check` on the cheapest model, and the mail digest is marked sensitive. Automations you already created are not touched.
- The `nexgen-orchestrate` and `nexgen-working-style` skills carry the operating rules for a team that holds on small plans.

### Fixed

- The Vault MCP server undoes a note write whose commit fails (only that path, in the index and on disk) and returns git's error, instead of refusing every later write for "uncommitted changes".
- `nexgen vault push <file>` realigns with a remote that is already ahead, also with other work pending: only the selected commit is replayed, and it stops only for a real conflict on the same file.
- `nexgen secret set` and `secret remove` publish the encrypted store themselves, and this computer's recipient file is rewritten only when its content changes, keeping its line endings.
- `nexgen orca clean` shows each orphaned helper as kind, configured server name, age and pid (one summary line past five of a kind) instead of its command line; `--json` stays complete and carries no address.
- A chat bot on a Strata or Unsloth model now receives its server's key: Strata's own key is copied to this computer's deposit at each `nexgen sync`, the bot's OpenCode file points at a private per-key file instead of relying on a variable Orca does not set, and `nexgen doctor` says when the key cannot get there.
- `nexgen local` reads the key named by `api_key_env` from the environment, then from this computer's deposit; `key_missing` names `nexgen secret set <NAME>`.
- `nexgen local use` of a slow model prints a line every 30 seconds with the time passed and the state the program reports; `--json` carries `seconds`, and `nexgen local status` shows how long the last start took.

## [4.1.5] - 2026-12-08

### Changed

- The save reminders and the session briefing are one short `NeXgen:` sentence each (140 characters at most), in English or Italian, written by `nexgen sync` into their settings file instead of long English paragraphs inside the scripts. Same moments, same counts. Run `nexgen sync` to get them.

### Fixed

- The HTTP bridge for MCP servers now ends when its input does: it closes its requests towards the server, stops its child and exits within a few seconds, instead of staying alive on an open event stream.
- `nexgen doctor` judges only the bots of this computer when it names those with no save reminder.

## [4.1.4] - 2026-12-08

### Added

- `nexgen orca clean` also lists the helpers whose session is over (MCP bridges and servers, driven headless browsers), Orca terminals idle for more than a day and projects whose folder is gone. `--apply` closes the helpers; terminals only with `--terminals`; projects are only reported. `~/.config/nexgen/clean-keep.txt` lists what to leave alone, `--check` is a model-free test for an automation, and `nexgen orca plan` proposes a daily end-of-work cleanup for the Machine bot.

### Fixed

- `nexgen vault push` and the engine pin of `nexgen update` try again, up to 3 times, when another computer pushed to the Vault in between; with named files only the commit just made is rebased. A real conflict on the same file stops there and says which file.

## [4.1.3] - 2026-12-08

### Added

- `nexgen doctor` warns, by name, about the Orca bots whose agent gets no save reminder at the end of a turn; it says nothing without Orca.
- Claude Code gets instructions for the summary (list what is not saved), and Claude Code and Codex are asked once, at the first end of turn after a summary, when nothing was written to the Vault since it. Run `nexgen sync` to register the new Claude Code hook.
- OpenCode counts its tool calls and, at the end of a turn, notes unsaved sessions and attaches the reminder, without queuing a model call.

### Fixed

- A successful Vault write no longer silences the save reminder for the rest of a session: calls and reminders are counted again from each write, and the unsaved-session entry closes and opens again with the same rule.
- The end-of-turn hook reads only what a session log gained since the last time, instead of the whole log at every turn.
- The HTTP bridge for MCP servers exits when its client closes the input or sends SIGTERM, SIGHUP or SIGINT, instead of staying alive after the session.

## [4.1.2] - 2026-12-08

### Added

- A page on add-ons (`docs/addons.md` and its Italian twin): separate projects that work with NeXgen and Orca, which the engine does not install. The Telegram bridge `orca-telegram-bridge` is listed with a link to its repository.

## [4.1.1] - 2026-12-08

### Added

- A session that passes the threshold without a Vault write is noted in a local register (date, assistant, session, folder, number of calls, where its log is; never its content). `nexgen vault unsaved` lists those sessions (`--json`) and `--done <id>` closes one; `nexgen doctor` says how many there are, and warns past 7 days.
- Local models: declare a llama.cpp model by its fields with `nexgen local add|remove|list`; two run together only when their video memory fits.
- Each declared llama.cpp model is a local provider in OpenCode and Codex, never the default, and `nexgen orca plan` proposes one bot per model.
- Strata and Unsloth Studio models run with the settings saved in their own programs, started and stopped through them; the context is read from them and shown with its source.
- `chat: opencode-adapter` (off unless declared) pins an Orca chat bot to one Strata or Unsloth model: OpenCode only carries the chat, with tools and other providers denied.
- `nexgen doctor` checks the declared models (programs, files, ports, memory, settings that differ from the program's own) and reports a bot that says it is local without being pinned to a model of this computer: a warning until a `chat: opencode-adapter` is declared (so `nexgen update` is not undone), a failure from then on.

### Changed

- The licence documents (`COMMERCIAL.md`, README, `docs/team.md`) say that noncommercial use is free and that use inside a company or for paid work needs a written agreement with the author, who is contacted through the GitHub profile of the repository owner; no commercial licence is described as unavailable.

### Fixed

- The save reminder sees the Vault writes Codex records, and those that go through `lazy-mcp`. A write that failed, or a search that only names a write tool, no longer silences it.
- A session that goes on without saving is asked again every 30 further tool calls, at most 4 times, instead of once.
- Claude Code is asked to save right after a summary, where the model reads it; the line before a summary, which reached it too late, is no longer registered and the old one is taken back by `nexgen sync`. OpenCode asks the summary itself to list what is not saved yet.
- `nexgen doctor` no longer says Codex's save reminders are fine when Codex would skip them: it checks that `Stop` and `PreCompact` were accepted in `/hooks`.
- `nexgen doctor` runs each save reminder script, hidden and with a short limit: one that is missing or broken is reported as a fault, with `nexgen sync` as the fix.
- The Vault briefing no longer says the session was resumed or summarized: a new session receives it too.
- A model server started in the background opens no console window.
- `nexgen local stop` and `use` end a recorded process only when its creation time and program still match: a reused process id is left alone and said.
- A llama.cpp or own-command server that `nexgen local use` started and is still running after its use ended is not a doctor warning: the doctor says since when, with `nexgen local stop`.
- `nexgen vault push` with no file now commits and sends the pending infrastructure files (a new `spaces.yaml` included), says what stays here with an error, and never reports as published what was not sent.
- The doctor and `nexgen plan` ask one place whether a variable is here (environment or secrets deposit): a key kept only in the deposit is no longer reported missing, its server is checked again, and a missing token next to a stored address is seen.
- The doctor tries this computer's key on every reachable HTTP connector: a wrong or revoked key is a fault of its own, with the command that stores a new one, no longer "reachable".
- On a computer that does not publish from its copy of the Vault (the server role), `space` and `role assign` no longer ask for `nexgen vault push` there: they say to make the change on a computer that publishes.
- A `systemctl` that refuses (daemon-reload, the timers, a missing command) is a warning in `nexgen sync` with what to do, not a ticked line.
- `nexgen secret status` lists configuration variables apart from secrets, names the command that provides each or says there is none, and no longer reports `DEPS_WORKSPACE`, which the engine fills in itself.
- A company setup lists ahead the three steps that let the common space take a computer's first notes, instead of leaving them to the refusal.

## [4.1.0] - 2026-12-08

### Added

- `nexgen init` asks who the memory is for and where it lives: this computer, a server, or a company. Each question
  has an option (`--for`, `--memory`, `--server-url`, `--company-role`, `--spaces`), the plan is shown before anything
  is written, and an existing installation is left as it is.
- A memory on one computer with no server and no Docker: each assistant starts the notes server on the Vault's Git
  folder, and every commit says which assistant wrote it. The wheel carries the server.
- `nexgen memory status`; `nexgen doctor` and `nexgen plan` say the form of the memory and what is missing.
- `nexgen team adopt --bot <name or id> --role <role>` records on this machine that a bot Orca already has covers a role (`--list`, `--remove`, `--dry-run`, `--json`), so `team plan` and `orca plan` count it and no duplicate is proposed. The bot is not touched.
- **Memory spaces.** A `spaces.yaml` beside the MCP manifest gives each computer only the note connectors it is granted; optional roles narrow spaces, MCP servers and skills. Without the file nothing changes (`docs/spaces.md`).
- `nexgen space list|show|add|remove|grant|revoke` and `nexgen role assign|unassign`; `nexgen doctor` checks each space's token; `nexgen plan --json` lists this computer's spaces.
- One `vault-mcp` instance per memory space (`nexgen deploy vault-mcp [--space]`), one token per computer (read or read-write), a single write door on each space repository, an optional `bot` on write tools (server 0.6.0).
- The notes server can run without Docker and stops when its starter closes its input (`VAULT_MCP_STOP_ON_STDIN_CLOSE`).
- `orca.yaml`, beside the MCP manifest, names the Orca plugins and bots each computer should have, by computer or role.
- `nexgen orca apply` offers the missing bots and prints the commands for the rest; it never installs, updates or enables a plugin and removes nothing.
- `nexgen orca plan` lists what is missing, extra or different, and `nexgen sync` and `nexgen doctor` say it in one line.
- `nexgen doctor` says what the bots do not see when the Orca service has a configuration folder of its own (`XDG_CONFIG_HOME`), and prints the links.

### Changed

- The "Team and company" page points to memory spaces and says what is still missing: a guided company installation.
- CI installs from scratch on every release too (`e2e-install` on a push to `main`), and the nightly Windows suite has 45 minutes instead of 25, which cancelled it most nights.
- The `common` space's door lets through a push that only changes `03-INFRA/` and keeps the history, so `nexgen vault push` still delivers the manifest and the registry. Any other push is refused and the refusal gives the steps for a new computer's first alignment.
- The folder rules of one notes server (4.0.0 called them spaces) are now **rooms**: `rooms.yaml`. `spaces.yaml` is still read for this release and `nexgen doctor` asks for the rename. Rebuild the server first, then rename: an older server does not know the new name and would open every room.
- A write refused because the Vault has uncommitted changes names the files the caller may read and says what to do.

### Fixed

- A mistyped command no longer offers the verbs 4.0 removed (`council`, `quota`, `models`, `openclaw`, `usage`, `bootstrap-alerts`, `mcp bridge`, the old `tool` ones) among the choices; typing one still says where it went.
- `nexgen update --target` with a version that does not exist now names the latest published ones, in your language.
- `nexgen vault map --context` with a note that does not exist now says how to name it and how to search for it, in your language.
- The table of `docs/auto-save.md` now matches what the engine registers: Antigravity also has the start reminder, and DeepSeek Harness and OpenClaw have their rows.
- `nexgen doctor` says in one line which installed assistants have no save reminder at the end of a session.
- The profile a new Vault starts with names `nexgen sync` and `nexgen doctor`, not the old `agent-sync` and `agent-doctor`; the codebase map no longer mentions the removed supervisor.
- `nexgen mcp plan` shows only the assistants installed on this computer; `--json` still lists them all and adds `installed`.
- `nexgen doctor` warns when a local model answers outside the lock (started by hand, or its use expired); the documentation says one model at a time is guaranteed only through `nexgen local use`.
- `nexgen orca plan` no longer calls a bot adopted with `nexgen team adopt` extra and suggests removing it.
- `nexgen skills list` shows, between name and description, the CLIs each skill is on for (`all` when every one).
- `nexgen thirdparty status` suggests `nexgen mcp update --check` for an MCP server, not the skills command.
- The older `skills bump` question, with no keyboard, now exits 2 and names `nexgen skills update --approve <name>` instead of ending in success having done nothing.
- `nexgen secret status` and the doctor no longer ask to store variables the engine or the system provides (`ProgramFiles`, `AGENT_VAULT_DATA`), and `secret status` ignores the letter case of names on Windows.
- `nexgen vault groom apply --yes` now counts `--yes` as the typed confirmation and runs exactly the preview already shown (saved with an id and the Vault commit, `--proposal <id>`), without asking the model again; with no saved preview or a changed Vault it refuses. Without `--yes` and without a keyboard it exits 2 and says what to run, instead of cancelling with success.
- `nexgen orca plan`, the `nexgen-machine-manager` skill and the daily-use pages now say `nexgen team offer --run`, run from a bot's chat, where the person presses Create; without `--run` nothing reached Orca.
- A manifest entry with a comment on its key line is found, and editing a list or a switch keeps the comments.
- A write that cannot take the lock is refused; a push can no longer undo a note write (on a server already installed, the push hook that waits for the lock arrives when `bootstrap-vps.sh` runs again); on Windows the server's git commands open no window and do not inherit its input.
- The test suite no longer keeps the language it detected while collecting, so on an Italian computer the plan tests pass without `NEXGEN_LANG=en`.

## [4.0.5] - 2026-12-08

### Fixed

- `nexgen orca clean` no longer keeps every finished workspace: a released worker's chat still listed counts as nobody, and so does an earlier task whose terminal a later one took over. A branch rebuilt as one commit is recognised by its identical content.

## [4.0.4] - 2026-12-08

### Added

- `nexgen orca clean` lists the Orca workspaces that can go, with the proof, and why the others stay; a workspace a running process uses stays and the line names it; `--apply` removes them one at a time, never forced, keeping every branch.
- `check_engine.py` runs below normal priority, children included (`NEXGEN_LOW_PRIORITY=0` keeps it normal).
- At most 2 test runs at once on one computer (`NEXGEN_TEST_SLOTS`); the others wait and say so. The gate waits for its seat before a proof run's time limit starts, and reports a busy computer apart from a failing test. Off in CI.
- The `nexgen-orchestrate` skill caps local workers at 4, keeps their tests to the files they touched, and ends a wave with `nexgen orca clean`.

### Fixed

- The gate before a push runs the same leak scan as CI on every unpublished commit, so a refused value is found before it reaches GitHub. It needs `gitleaks` installed.

## [4.0.3] - 2026-12-08

### Changed

- The gate before a push does not run a `fix` commit's tests again once they came out green on the same trees, gate rules and Python environment; refusals are always judged again.
- The gate judges two commits at a time (`NEXGEN_GATE_JOBS`) and prints a progress line for each one.
- `discipline init` and `check_engine.py` warn when the interpreter is the Microsoft Store Python, whose processes Windows can close all at once.
- The file-by-file outline of the codebase map is no longer committed, so branches no longer conflict on it: `python 03-INFRA/scripts/codebase_map.py` prints the map and `--check` refuses committed rows.

### Fixed

- `nexgen orca plan` keeps the `panel` step to do, and `nexgen doctor` warns, when Orca runs an older panel than the engine ships; both give the install command. The engine installs nothing.
- `lazy-mcp` no longer answers a notification or a client's response; the error it sent to `notifications/roots/list_changed` made Antigravity close it.
- A pytest run that dies without its summary no longer counts as a test failing before the fix: the gate repeats it once, then refuses and says the process was closed.

## [4.0.2] - 2026-12-08

### Added

- `nexgen mcp plan --inside` lists the servers behind `lazy-mcp`, one short line each: calls and last use on this machine, missing variables by name, and what each is for. `--json` adds the known tool names. No server is started.
- `nexgen mcp exposure <name> eager|lazy` mounts a declared server directly or puts it back behind the gateway, with `--dry-run`, `--json` and a manifest backup. `lazy-mcp` and `vault-library` stay direct.
- The gateway notes the tool names of each server it lists in `lazy-mcp-tools.json`, in the machine's state directory.
- Orca panel 0.3.2: the `lazy-mcp` card opens into the servers behind it, with their use and a switch to mount each directly. The new version needs a new approval in Orca.

### Fixed

- A machine that ran OpenClaw under 3.x loses the engine's hourly `nexgen-context-guard` job (through `openclaw cron rm`), its `nexgen` entries in `plugins.allow` and `plugins.entries`, and the `extensions/nexgen` folder when its manifest says it is the engine's. `nexgen doctor` names what could not be removed.
- `nexgen doctor` warns when no alert can reach anyone (no webhook and no desktop), and when the old `TELEGRAM_BOT_TOKEN` or `TELEGRAM_CHAT_ID` are still set with no `AGENT_ALERT_WEBHOOK_URL`. Only the names are read.
- The 3.x server role installed `/etc/sudoers.d/nexgen-agents` and 4.0 dropped the code without saying so. The engine does not remove it (that takes root): `nexgen doctor` names it with the `sudo rm` command to run.
- Where 3.x had `plugins.claude.enabled` on, the native `nexgen@nexgen-engine` Claude Code plugin stayed installed beside the classic registrations, so each ran twice. The sync uninstalls it with Claude Code's own commands, and `nexgen doctor` gives them if it cannot.
- `usage`, `tool quota`, `tool usage`, `bootstrap-alerts`, `mcp bridge` and `local sup` now answer with one line, as every removed verb should, instead of "invalid choice".
- The update notice 3.x added to bash, zsh, fish and PowerShell startup files is removed, after a copy of the file; only that block changes. A block you edited stays and `nexgen doctor` names it.
- The sync deletes the state files of the retired quota, spend, adoption and update-notice code (by exact name), and records a `standalone` or `node` machine as `workstation`.
- `nexgen doctor` recognises a manifest that still starts the removed `playwright-human-safe.mjs` and prints the command to write instead.
- A `~/.local/bin/agent-sync` link still pointing at the deleted `agent-sync.ps1` is removed.
- An upgrade also disables and removes the 3.4.0 update-check timer, which stayed because its file names the notice only in Italian.
- When Windows refuses to delete the retired `NeXgen Engine Update Check` task, the engine disables it if allowed and says which command removes it.
- Menu entries that ran the removed `agent-chrome` launcher are rewritten to start Chrome itself, with the same profile and no debug port; the old file is kept beside it.
- `nexgen doctor` names menu entries and Windows shortcuts that still point at a removed launcher, and the retired update-check task if it is still registered.
- The Linux scheduled sync runs again: the unit written by 4.0.0 and 4.0.1 called `nexgen sync guard`, which the CLI refuses. The next `nexgen sync` or update rewrites it; a drop-in of your own is not touched.
- `nexgen doctor` fails when the last scheduled sync failed (Linux) or none has completed for more than 2.5 hours (Linux and Windows), and warns about a drop-in that replaces the command of an engine unit.
- `lazy-mcp` answers a client with the protocol version it asked for (`2025-06-18` included) and returns empty resource and prompt lists instead of an error, so clients such as Antigravity no longer drop it.
- The hidden Windows wrapper passes on the command's exit code, so the scheduled task's last result is no longer always 0.

## [4.0.1] - 2026-12-07

### Fixed

- `nexgen update` fast-forwards the Vault before installing, or stops before installing and says what to run.
- A refused engine pin shows git's reason and leaves no unpublished commit in the Vault.
- A rule added by a release no longer rolls the update back on a Vault without its own `required-rules.txt`.
- `nexgen doctor` names each missing rule and the line to add to `AGENTS.md`.
- An atomic file write keeps retrying while Windows briefly holds the target, also with many writers on it.
- The maintainer checks say in one sentence that git, gpg or ssh-keygen did not answer in time, instead of a traceback.
- The `vault-mcp` server reads a request it refuses before closing, so the caller receives the 401 and not a network error.

## [4.0.0] - 2026-12-07

NeXgen Engine now does fewer things and does them for six assistants: Claude Code, Codex, OpenCode, Antigravity,
DeepSeek Harness and OpenClaw. It keeps their MCP servers, skills and instructions aligned, keeps the shared Vault,
and ships releases. Running bots, supervising them and reading quotas moved to Orca.

### Removed

- The Council (`nexgen council`, the `nexgen-council` and `vault-council` skills) and local supervision (`nexgen local sup`, `nexgen models`, routing tiers and adapters): bots, their verdicts and workers happen in Orca.
- The usage and spend reports (`nexgen tool quota`, `nexgen tool usage`, `nexgen openclaw cost`): Orca shows plan usage and spend.
- OpenClaw's own tooling: its commands (`nexgen openclaw ...`), guard plugin, ACP bridge, adoption, squad and documentation. DeepSeek Harness is no longer a Council seat or a supervised worker. Both are still served like the other assistants.
- Telegram as a way to be alerted. Alerts go to a webhook or to the desktop.
- The CDP Chrome tool: `nexgen tool chrome`, the `agent-chrome` launcher, its Windows task and the Playwright CDP wrapper.
- The engine's own update notices (shell prompt, boot-time check, the Windows task `NeXgen Engine Update Check`).
- Unsloth Studio, the `bootstrap-alerts` command (nothing called it), the discipline review brief and complexity score, and the `httpx` dependency.
- Machine roles are now only `server` and `workstation`; the installer no longer takes `--role`, `--target`, `--join`, `--node-name` or `--exec-policy`.

A removed verb answers with one line saying where it went, and an upgrade removes the old launchers and engine skills from the machine.

### New

- **A short help and a first run in one question.** `nexgen --help` lists about a dozen commands in the machine's language (`nexgen help --all` lists the rest). `nexgen init` asks only whether you use other computers or a phone.
- **Every command a bot runs can be previewed and answers in JSON.** `--dry-run` changes nothing, `--yes` never asks, `--json` prints one object with `ok`, `changed` and, on a failure, `error` and `remedy`.
- **Switches that take effect at once.** `nexgen mcp target` and `nexgen skill target` turn one server or skill on or off for one CLI; `mcp add/remove` and `skill add/remove` declare and drop them without editing a manifest. A third-party skill is pinned and judged by the guardian before it is turned on.
- **Third-party updates that ask only when they must.** `nexgen skills update` and `nexgen mcp update` move what the guardian judged safe; the rest waits for `--show` and `--approve`, and `--undo` takes it back.
- **Keys.** `nexgen secret status`, `set`, `remove` and `list` are part of the engine. A value is typed hidden at the machine's keyboard and is never printed (`docs/secrets.md`).
- **Shorter instructions.** The shipped `AGENTS.md` is a core of about 45 lines; the procedures are skills read only when a task matches. Skills that belong to a module (`nexgen-n8n`, `nexgen-firecrawl`, `nexgen-ocr`) ship off, and the doctor says when to turn one on.
- **Saving to the Vault.** The instructions ask to save durable facts without being told, and a reminder runs where the assistant allows it: Claude (start, compaction, end), Codex (compaction, end), Antigravity (start of a new session, end), OpenCode (compaction), DeepSeek Harness (resumed session, end of session) in any profile that has its optional Claude Code hook bridge and `dsh-hook-protocol`. OpenClaw has none. `nexgen plan` says the state, per profile for the harness. `save_reminders: false` turns it off.
- **DeepSeek Harness in every profile** (`desktop`, `web`, `acp`, `sdk`, `headless`), with its privacy switches on. `docs/clis.md` also shows how to run the harness on an OpenCode Go subscription, with a measured comparison with OpenCode.
- **A team of bots as data** (`nexgen team plan`, `nexgen team offer`, `nexgen orca plan`): nothing is created until you press Create. A `nexgen-machine-manager` skill lets a bot govern the machine from a phone.
- **The Orca panel** (0.3.1): one card per server and skill with a switch for each CLI, add and remove, updates to review and approve, and the steps that prepare Orca. Opening a panel runs one light read (`nexgen info --json --no-doctor`); the machine check, updates, Orca steps and missing keys wait for a button. It opens no console window on Windows, a command that times out stops its whole process tree, and an engine older than the panel is told to run `nexgen update`.
- **One local model at a time**: `nexgen local status|use|stop` (`docs/local-models.md`).
- **A Vault server for a company**: one key per machine, spaces that decide who reads and writes what, and an author on every commit (`docs/vault-company-access.md`).
- **A browser mode per computer.** `nexgen browser mode [extension|headless|off]`: `headless` runs Playwright's own browser on a server with no screen, `--persistent` keeps its sign-ins. A Linux with no screen gets `headless` at `nexgen init` and when updating from 3.4.0 (`docs/browser.md`).
- `nexgen doctor` names old-form tasks, a double start and backups in the Startup folder.

### Changed

- `nexgen update` never waits for a keyboard nobody has, names and times each step, runs one update at a time, repairs an update that was cut off, and prints the command that goes back.
- `nexgen vault quarantine --delete` now also asks for `--yes` (a change on purpose: it deletes a branch).
- `nexgen doctor --fix` repairs the manifests after a release: it drops what the engine retired and adds the engine skills your manifest lacks. `--fix --dry-run` lists all of it first.
- The commands the timers start load only the keys the MCP manifest declares, so a provider key no longer switches Claude from the subscription to the paid API.
- A third-party update is published to your other machines only when nothing else would travel with it.
- Large modules were split along their steps, moving code only.
- A computer with no screen still on the extension now gets a doctor warning, which names the command, instead of silence.

### Fixed

- Codex: a header comment was added again at every cycle; the stale copies are removed.
- Backups keep the newest three per file and never touch a hand-made copy.
- Antigravity's end-of-session reminder now runs and sees the saves already made.
- A removed or mistyped option is named instead of being swallowed.
- Windows: nothing the engine starts in the background opens a console window, including the MCP HTTP bridge.
- Windows: one hidden start at sign-in; wrappers are no longer rewritten and backed up on every cycle.
- `nexgen mcp target ... on` turns on a server that was listed but disabled or inert, for that CLI only.
- The installer starts on a Python that has none of the engine's libraries.
- `nexgen secret set` and every other question no longer hang when there is no keyboard.
- An interrupted update is finished by the next one, and a tree with your own commits on top of a release is no longer told it follows a branch. After the update from 3.4.0, the next `nexgen update` aligns the machine once and says so.
- `sync --json` and the previews of `mcp add` and the trial commands tell the truth about `changed`, and `skill remove` says that the folder stays.

### Upgrading from 3.4.0

1. Run `nexgen update` (from a chat: `nexgen update --check`, then `nexgen update --yes`). It installs the release, aligns the machine and compares the doctor before and after.
2. Run `nexgen doctor --fix --dry-run` to see what it would change in your manifests, then `nexgen doctor --fix` and `nexgen sync`. This drops the retired rows and adds the new engine skills. Keep `dsh` and `openclaw`: they are served again. `unsloth` is the one name that goes.
3. If `nexgen doctor` says your `AGENTS.md` is older than the new core, run the command it prints: your file is saved as `AGENTS.before-core.md` first, and you put your own lines back by hand.
4. Once on each computer with a screen, install the Playwright Extension in Chrome and approve the connection the first time (`docs/browser.md`). On a server with no screen, download the browser once instead: `npx -y @playwright/mcp@0.0.86 install-browser chromium` (`--with-deps`, as administrator, if libraries are missing).
5. If your manifest's `playwright` server points to the old CDP wrapper, replace it with `npx -y @playwright/mcp@0.0.86 --extension --background --no-webmcp`.
6. If you use the Orca panel, approve the new version in Orca.
7. If your Vault has its own credential manager (`03-INFRA/scripts/nexgen-secrets.py`), keep using it: `nexgen-secrets` still launches yours, and `nexgen secret` reads the same store.
8. A script that calls a removed command stops: the line it prints says what replaced it. Every other command keeps its name.
9. Do the same on every other machine.

**To go back after the jump from 3.4.0.** The 3.4.0 updater runs that jump and prints no way back, so find the commit yourself:

```bash
git -C <engine folder> reflog -20
```

Take the commit on the line right under `merge v4.0.0`, then:

```bash
git -C <engine folder> reset --hard <that commit>
nexgen sync
nexgen doctor --summary
```

Do not reset to a release tag: the tag does not contain the commits you made yourself. The reset also drops any commit made after the update, so copy aside what you wrote since. Manifests changed by `--fix` have a backup beside them. From 4.0 on, `nexgen update` prints the command that goes back (also `rollback_command` in `--json`), followed by `nexgen sync` (`docs/upgrade.md`).

## [3.4.0] - 2026-12-06

### Changed

- `playwright` MCP: the connector is `@playwright/mcp@0.0.86` run with `--extension --background`, attaching to the browser the person already has open through the Playwright Extension instead of the engine's wrapper and `--cdp-endpoint http://localhost:9222`; `PLAYWRIGHT_MCP_EXTENSION_TOKEN` is handed only to that server and only when a non-empty value exists in the session or the secret deposit, and `modules.browser` no longer keeps a second copy of the version pin
- OpenClaw: a desktop node no longer points the built-in `browser` plugin at the shared Chrome on `127.0.0.1:9222`; a node apply and a setup retire the old `nexgen` profile, clear `defaultProfile` when it named it, switch `browser.enabled` off when nothing else is left, and leave the profiles a person wrote untouched. Agents reach a page through the `playwright` MCP

## [3.3.1] - 2026-12-05

### Changed

- internal maintenance: the MCP checks are four modules by job (`mcp_manifest_checks`, `mcp_render_checks`, `mcp_runtime_checks`, `mcp_shared`), and the skills manifest and legacy quarantine live in `skill_manifest.py` and `skill_migration.py`; no behavior change
- `openclaw-overlap` no longer claims the retired `run_lane` still exists

## [3.3.0] - 2026-12-05

### Changed

- the retired local lane loses its own model loop, tool registry, tiers and evaluation suites: `nexgen local` keeps `drive-propose`, `drive-upload`, `drive-mcp` and `sup`, and `langchain-ollama` is no longer a dependency
- the doctor reports a shared Chrome that answers on CDP from a sandbox desktop and has no window the user can see, with `agent-chrome --heal` as the action
- an OpenClaw render asks the running `mcp-bridge` for the bridged HTTP map instead of waiting for a caller to set it
- skill materialization resolves the OpenCode native view through the XDG-aware path, so a redirected `XDG_CONFIG_HOME` no longer writes the view somewhere OpenCode does not read
- `codebase_map.py` regenerates the file outlines of both code maps from the AST, and `--check` fails when the committed copy has drifted

### Removed

- `nexgen local eval`, `nexgen local doctor` and `nexgen local tier`: the lane has no model loop of its own any more; `sup` and the Drive commands remain
- dead wrappers, duplicated constants and test-only re-exports across paths, config, update_notifier, openclaw_service, shims, provision and the renderer

### Fixed

- a pull request that adds a `test_removal_ok` authorization and removes the test in the same branch no longer fails the discipline gate against `main`
- CI no longer installs `langchain-ollama`, which the engine does not use

## [3.2.6] - 2026-12-04

### Changed

- OpenClaw: la Vault non resta più su un URL /mcp senza token, il doctor segnala un server MCP in 404 e il groom toglie dall'elenco le chat dei check heartbeat

## [3.2.5] - 2026-12-01

### Fixed

- the doctor no longer calls a healthy machine broken: a token that the gateway reads from its own persisted environment is found (Windows user and machine registry, `environment.d`), and an unreachable systemd user bus is `UNDETERMINED` instead of a failure that sends the person to look for a problem that is not there
- the clean-machine canary is hermetic: it no longer inherits the connector variables of the person running the suite
- the lazy-mcp transport test no longer fails on a slow machine: its waits allow a loaded host while still proving the server does not outlive its waiter

### Changed

- the CI lane guard no longer fails on a push from an `agent/*` branch: those branches become pull requests, the pull request run already judges the target branch, and a red check means a real problem again

### Docs

- `docs/openclaw.md` says what the Docker sandbox needs: the gateway user must reach the Docker socket (`docker` group), and the user's systemd manager must be restarted because a running process keeps the group list it started with

## [3.2.4] - 2026-11-29

### Changed

- a scheduled task Windows refuses to create no longer fails the whole sync and rolls an update back

## [3.2.3] - 2026-11-29

### Changed

- a declared fallback chain now replaces the one in the file, so a policy can shrink or reorder it

## [3.2.2] - 2026-11-29

### Changed

- agy compacts its own conversation at 80% of the model window, and the doctor reports when nothing tells it where to stop

## [3.2.1] - 2026-11-29

### Fixed

- Claude Desktop: `desktop_allow: write` is the explicit opt-in for a server that writes (vault-library's hash-checked notes); 3.2.0 refused every server not declared read-only, which took the vault out of the app and failed the update's doctor. `desktop_allow: true` still requires `readonly: true`, an unknown value is skipped with a message, and `mcp.desktop_allowlist` is OK and names the writers

## [3.2.0] - 2026-11-28

### Added

- Supervision: `--mcp` now works on every harness (claude, codex, agy and dsh beside opencode). A worker receives only the servers assigned to it, and none without an assignment; a harness that cannot isolate them (OpenClaw through the Gateway) stops the unit instead of starting with the global catalog
- lazy-mcp: `LAZY_MCP_ONLY=<names>` limits the gateway to the listed servers, for the listing and for the start alike; the children do not inherit the variable; an unknown name is ignored and flagged in the audit log
- Supervision: `--mcp lazy-mcp` with no server name is refused, because it would open the whole catalog; the lazy servers are assigned by name

### Security

- Breaking: the OCR API now refuses every request when `VAULT_OCR_TOKEN` is not set: set the token, or opt back in with `VAULT_OCR_ALLOW_NO_TOKEN=1`. `bootstrap-vps.sh` generates the token like every other secret, and an existing `.env` keeps the value it already has; a stack with no token at all answers `503 VAULT_OCR_TOKEN not configured` instead of running unauthenticated, and `GET /health` stays open so the container healthcheck keeps working
- The OCR API bounds concurrency and request time instead of letting parallel calls pile up on the threadpool. uvicorn refuses past `--limit-concurrency 4` connections, `VAULT_OCR_MAX_CONCURRENT` (default 2) answers `429` with a `Retry-After` header when it is full, and `VAULT_OCR_REQUEST_TIMEOUT_S` (default 120) answers `504`
- vault-mcp: `EXCLUDE_PATH_PREFIXES` and `WRITE_EXCLUDE_PATH_PREFIXES` now add to a fixed floor (`99-SECRETS`, and `.git` for writes) instead of replacing it: a custom list no longer reopens the secrets folder
- Skill names are validated before anything is written: a manifest entry such as `../x`, `a/b`, `a\b`, an absolute path or an empty name is refused when the manifest is loaded and skipped by `materialize`, so the guardian's every-cycle apply can no longer write outside the skill library or a harness's skill folder
- Three refusals close the same hole, a value that stops being one value once it is copied into a generated file or a path. The MCP manifest loader now refuses a server name that is not a plain key and a `command` or argument carrying a control character, so an entry can no longer become a second section of a CLI's config or an argv that cannot start. Claude Desktop mounts a server only when the manifest sets `desktop_allow: true` AND `readonly: true`, and `mcp.desktop_allowlist` reports the flag without the declaration as a failure instead of a warning, because the app has no guardrail hooks to catch what a writer does there. vault-mcp re-checks its destination once the temporary file exists and again immediately before the rename, refusing a parent directory swapped for a symlink in that window: the note stays untouched and the temporary file is removed

### Fixed

- `nexgen release ship` no longer merges on a pull request whose required checks have not all reported yet: `gh pr checks --required --watch` judged only the checks it could see, and a second after a push that was this machine's smoke alone, so the merge hit the branch protection. Every required check must answer on the head being released
- `nexgen release ship` waits for the required checks on the commit on main before it tags, even when the merge carries the tested tree. The release workflow judges that commit and gives up after fifteen minutes, and `engine-tests-windows` takes about twenty on main, so the first run of the v3.1.5 release workflow failed

## [3.1.5] - 2026-11-27

### Added

- Supervision: a headless turn that shows no sign of life for `supervision.idle_timeout_minutes` (15 minutes when unwritten) is closed with its whole process tree, restarted once automatically, and marked stalled with a megaphone alert when the retry is idle too. The guardian reads the turn tree's CPU time, the working folder and the turn's logs instead of spawning the harness again
- Quota: the `ignore:` key of `quota.yaml` names providers this machine does not use, by provider id or by the name the report prints and without case. Their rows leave `nexgen quota`, the session line, `nexgen doctor`, the failover state and the hourly alert, and one line at the bottom of the report names them. A malformed value is one note and never a crash or "ignore everything"

### Fixed

- OpenClaw: `nexgen openclaw groom` now raises a megaphone alert when OpenClaw will not say which chats exist, and exits 0 once that alert was delivered (or was already sent inside its debounce window). A gateway that is briefly unreachable no longer lets the scheduler switch the hourly job off after ten failures; when nothing can carry the alert it still exits 1, `--dry-run` still alerts nobody and exits 1, and the failed run is recorded for the doctor
- Doctor: `env.tokens_in_env` now also looks in the OpenClaw gateway's own environment files (`$OPENCLAW_STATE_DIR/.env` and the unit's `gateway.systemd.env`) for a server OpenClaw mounts, so a token the gateway starts with is not reported missing just because the doctor's shell never exported it. The value is never read out or printed

## [3.1.4] - 2026-11-26

### Fixed

- OpenClaw: a chat OpenClaw refuses to compact no longer fails the whole `nexgen openclaw groom` run, so one chat cannot get the hourly job switched off. The run raises the stalled-queue alert when no due chat gets through, and exits 1 only when the sessions cannot be listed
- OpenClaw: a session listing that fails is an error. It used to read as "No agent chat needs compacting"
- OpenClaw: archived sessions are asked of the Gateway (`sessions.list` with `archived: true`) instead of being read from each agent's SQLite store

### Added

- CI: `openclaw-contract` now starts a real Gateway and checks that every chat the groom would ask can be asked to compact, on the pinned OpenClaw and nightly on the latest. A change of behaviour with the same commands and fields no longer passes unseen

## [3.1.3] - 2026-11-26

### Fixed

- OpenClaw: `nexgen openclaw groom` no longer tries to compact sessions OpenClaw has archived. From 2026.11.10 `sessions list` returns them without saying they are archived and `sessions.compact` refuses them, so every hourly run failed and the scheduler switched the job off after ten failures. The groom now reads the archived keys read-only from each agent's SQLite store
- Supervision on Windows: a job object never adopts the process a rounded pid lands on (Windows ignores a pid's two low bits, so pid 4321 opened 4320). Four supervision tests failed on Windows machines for this reason, while Linux CI stayed green

## [3.1.2] - 2026-11-25

### Changed

- OpenClaw: pin alzato a 2026.11.10 (corregge il limite sugli archivi di sessione che bloccava il calcolo dei costi e i lock di SQLite durante l'aggiornamento)

### Fixed

- OpenClaw: the setup now lists OpenClaw 11.10's bundled skill-workshop plugin and denies its new `skill_library` tool beside `skill_workshop`, so doctor --fix no longer rewrites plugins.allow or a local model's tools.byProvider deny list
- OpenClaw su Windows: il servizio del nodo si ferma prima dell'aggiornamento e riparte dopo, anche se l'installazione fallisce (niente piu' EPERM sul modulo nativo)
- OpenClaw: un allineamento fallito riporta il motivo vero invece del solo suggerimento `openclaw doctor`
- OpenClaw: il controllo proattivo leggero riceve un prompt senza strumenti, quindi non finisce più in "Exec blocked" ogni 6 ore

## [3.1.1] - 2026-11-22

### Changed

- Documentata la modalita' facoltativa solo abbonamenti (flat_providers)

## [3.1.0] - 2026-11-22

### Changed

- OpenClaw: il capo si organizza una squadra di subagenti con tetti sicuri e solo modelli flat; DeepSeek Harness come sesto runtime MCP

## [3.0.2] - 2026-11-18

### Changed

- A server update no longer rolls itself back for a vault-mcp container another user runs.

### Fixed

- An update on a server no longer undoes itself for a vault-mcp container this engine does not hold. On a VPS where another user started the container from its own copy, the engine's tree has no token for it, so the rebuild after the update could only fail, and the whole update was rolled back: the VPS stayed on 3.0.0 when 3.0.1 shipped. That case is now named in one line with the command to redeploy where the container runs, and the doctor measures the gap; a rebuild that starts and fails still undoes the update whole.

## [3.0.1] - 2026-11-18

### Changed

- OpenClaw 2026.11.5: Claude CLI turns no longer pay every tool schema; MCP servers lazy everywhere but the vault.

### Changed

- OpenClaw pin moved to 2026.11.5. Its Claude CLI backend keeps Claude's own `ToolSearch` and defers the bridged MCP schemas behind it (openclaw/openclaw#199837), so a `claude-cli` turn no longer pays every OpenClaw tool schema on every model call; `tools.toolSearch` stays unset, and `false` would turn the deferral off. Measured on the gateway on 2026-11-17 with `nexgen openclaw parity`: Antigravity +6,941 input tokens per call over the native CLI, Claude CLI −7,443 (cheaper than the native run) with the agent's full tool set, so the 40 tools denied to stay under the limit on 2026.11.2 are back. Nothing else the engine writes or calls changed between 2026.11.2 and 2026.11.5; the update needed the state folder wholly owned by the service user.

### Added

- `nexgen doctor` names the MCP servers Claude Desktop runs as installed extensions (`.mcpb`), not only the entries of its `mcpServers` table. The app starts both the same way, but no check read the extension inventory, so eight enabled servers on one machine were invisible to the doctor and one was a second copy of a table entry. `mcp.desktop_extensions` names the enabled extensions as an informational line (they are the app's own installs, not servers the manifest declares); one listed in `orphans_allowlist` as `claude-desktop:<id>` leaves the line, and the check never touches the app.

### Fixed

- A lazy-mcp call without its envelope now says what is missing and which servers exist. A model that put a tool's own arguments where `{server, tool, arguments}` goes read `unknown lazy server: ` with nothing after the colon, and went looking for a server instead of fixing the call (an OpenClaw agent, twice in one evening, once right after a `/compact`).
- vault-mcp's `update_section` takes the heading under `read_note`'s name, `section`, as well as `section_heading`. A model that had just read a section reused the name it saw and the write failed validation; two different values are refused rather than guessed between.

## [3.0.0] - 2026-11-15

### Changed

- NeXgen Engine 3.0: one engine under every harness and flat plan, and inside OpenClaw a harness now costs what it costs run directly, measured on the gateway before every release.

### Added

- Claude Code can be driven as a native plugin instead of by editing the person's own files, behind an opt-in switch that is off by default (`plugins.claude.enabled` in the installation's private `sync/remotes.yaml`). `nexgen_core/plugin_claude.py` renders one directory under the state folder from the same manifests the engine already reads: `.claude-plugin/plugin.json`, `.claude-plugin/marketplace.json`, the guardrail hook in `hooks/hooks.json` pointing at the fail-closed adapter through `${CLAUDE_PLUGIN_ROOT}`, the servers in `.mcp.json`, and the Claude-targeted skills under `skills/`. The directory is installed by Claude Code's own commands, in this order: `claude plugin validate --json` and nothing else if it refuses, then `claude plugin marketplace add <dir> --scope user`, then `claude plugin install nexgen@nexgen-engine --scope user --json`; the digest of the tree that reached the installer is remembered, so an unchanged directory is not installed twice by a cycle that runs every half hour. A `${VAR}` a server entry would otherwise take from the process environment becomes a `userConfig` option with `"sensitive": true`, so the value lives in the system credential store instead of a configuration file, and the reference is rewritten to `${user_config.VAR}`. The three classic writers stand down only once Claude Code has accepted the generated tree, never merely because the switch is on, so an install that keeps failing costs a warning and never leaves Claude Code without its hook, servers or views: the hook is then removed from `~/.claude/settings.json` (only this engine's own command strings; another tool's handler in the group stays), the servers the plugin mounts are taken out of `~/.claude.json`, and `~/.claude/skills` stops being a view target with its links taken back. Verified with `claude plugin validate` (Claude Code 2.1.323) on a generated directory: `Validation passed`.

- Alerts on Windows now arrive as a real toast instead of a tray balloon, and every alert says something a person can act on. `notify.py` used the shell's `NotifyIcon` balloon, which Windows 11 shows late, small or not at all, especially from a scheduled task with no console, and a toast raised for an application Windows does not know is dropped without a trace: `nexgen_core/windows_toast.py` gives the engine its own AppUserModelID, a Start-menu entry in the user's Programs folder carrying it and the `HKCU\Software\Classes\AppUserModelId` registration that names it, created by `tool update-notifier --install-autostart` and removed by `--remove`, with the balloon kept only as the fallback where the notification API is missing. The click opens `nexgen doctor` and nothing else. The texts moved out of the rules that raise them into `nexgen_core/alerts.py`, one catalogue of title, sentence and one pasteable action, translated in `locales/it.py`: "agent sync is not running" became "NeXgen: l'allineamento si è fermato", the systemd unit name and the error text left the screen for the log, and a test walks every alert in both languages refusing internal names (guard, beat, sidecar, module names) and refusing a body longer than a toast shows (`TITLE_LIMIT` 60, `BODY_LIMIT` 200). `nexgen notify --test` sends one sample so a person can see whether this machine shows anything. No dependency was added: `windows-toasts` (Apache-2.0, 145 stars, active) and `win11toast` (MIT, active) are both maintained and both still need an AUMID registration, and BurntToast, which the boot notice used to require, was archived in September 2026, so the WinRT call Windows already ships was the smaller answer.

- Codex is guarded like the other runtimes. Codex documents its own `PreToolUse` hooks in `~/.codex/hooks.json` (checked on codex-cli 0.155.1), so `runtimes/codex.py` now registers the declared guardrail body there, under the matcher `Bash`, next to the hooks a person wrote: the engine finds its own entry by its command and never touches another group or event. A thin `codex-guardrail-adapter.mjs` shares the same guardrail core as the other CLI adapters, because Codex has no `ask` at `PreToolUse` (it is reported as a failed hook run and the tool still runs) and lets a tool run when a hook errors or times out: a question becomes a refusal that says why, and every crash becomes a deny. Codex runs no hook before a person accepts that exact definition in `/hooks`, and the engine never writes that acceptance: the first cycle prints what to confirm, and `nexgen doctor` adds `guardrail.codex_trust`, reporting "registered but not trusted" or "changed after it was accepted" until the person accepts it in Codex.

- A github skill is fetched by the tool that maintains that job, when the machine can run it. `nexgen_core/skills_tool.py` runs the pinned [`skills` CLI](https://github.com/vercel-labs/skills) (MIT, npm `skills@1.8.1`) through `npx`, windowless and with its own telemetry switches set, to resolve the manifest's commit and download the one skill folder instead of cloning the whole repository. The folder is put back at the path the manifest declares, so the boundary check, the views and the index are unchanged and nothing downstream knows which backend ran. The bytes are refused unless the `skills-lock.json` (version 2) the run leaves beside them carries a content hash and names the pinned commit. A machine without Node keeps the clone; a CLI that is absent, fails, times out or answers with another commit costs nothing, because the clone follows. `skills update` is deliberately not wired: it writes its own agent directories, so it would be a second writer of the same bytes the engine materializes, and the mover stays `thirdparty bump`.
- `nexgen thirdparty status` now lists the plugins each harness installed, with the command that updates them and nothing else. `claude plugin list --json`, `codex plugin list --json` and `agy plugin list --json` are read (each verb checked on this machine), a plugin is always `by hand, where it runs`, and the engine never runs `claude plugin update`, `codex plugin marketplace upgrade` or `agy plugin install`. A harness that is absent costs nothing and one that answers a shape this engine does not know is refused whole, so a release that renames a field loses that harness' rows instead of inventing them.

- OpenClaw's prompt and skill budget is written down instead of left to a default. `nexgen_core/openclaw/prompt_budget.py` proposes `agents.defaults.bootstrapMaxChars` 20000 and `agents.defaults.bootstrapTotalMaxChars` 60000, the documented defaults (`docs.openclaw.ai/reference/token-use`, and `DEFAULT_BOOTSTRAP_MAX_CHARS` in the pinned release's own bundle), together with `skills.limits.maxSkillsPromptChars` 18000 (`docs.openclaw.ai/tools/skills`, `DEFAULT_MAX_SKILLS_PROMPT_CHARS` in the same bundle). A value the file already holds is the person's and is never overwritten, and each key was accepted by OpenClaw 2026.11.2 itself (`openclaw config patch --dry-run --json` answered `{"ok": true, "operations": 3, "checks": {"schema": true}}`). The pointer block the engine puts at the top of a workspace `AGENTS.md` is 446 characters, so the documented per-file limit is 50 times what the pointer needs and can never cut it; `nexgen doctor` adds `openclaw.prompt_budget` to name the three values in force and to warn when a limit in the file is shorter than the pointer.
- `nexgen doctor` now says when OpenClaw looks somewhere else for skills. `openclaw.skills.root` reads `OPENCLAW_STATE_DIR`: with it set to anything but `~/.openclaw`, OpenClaw leaves the shared `~/.agents/skills` out of its session skill indexes (its own documentation, `docs.openclaw.ai/tools/skills`), so every skill the engine materialises is invisible to the bot and nothing reports it. That line is red, names the configured folder, and gives the two repairs; a node is not asked, because its agents run on the gateway.
- `nexgen doctor` also reports the acpx plugin the lanes actually run on. `openclaw.acp.acpx` reads `<state dir>/extensions/acpx` (its `package.json` and `openclaw.plugin.json`), prints the version and the harnesses it activates on, and warns when the plugin is missing, unreadable, older than the 2026.10.6 the engine's lanes were verified against, or no longer declares the adapter package a harness in `acp.allowedAgents` needs, naming `openclaw plugins update acpx` or `openclaw plugins install @openclaw/acpx` (both checked against `openclaw plugins --help` on 2026.11.2).
- A skill view is now judged by content, not by existence. `skills.view_drift` recomputes the `computedHash` the `skills` CLI records in `skills-lock.json` (version 2, vercel-labs/skills, MIT): paths sorted by their UTF-8 bytes, each file framed as path, NUL, byte length, NUL, content, CRLF folded to LF in text files, and the names the installer never writes left out. The hashes are the project's published test vectors (`tests/skill-hash.test.ts`), so the reimplementation in `nexgen_core/skill_hash.py` is checked against the project that owns the algorithm. A view that is a link is skipped without reading a byte; a copy that no longer matches its library entry is named with the runtimes that read it, and `agent-sync apply` rewrites it, setting an edited copy aside with a backup first.

- A Cloud-Server installation now measures and closes the gap between its engine and the containers under `03-INFRA/deploy/`. The `vault-mcp` image carries the engine commit it was built from, as a Docker build argument baked into the image and labelled `org.opencontainers.image.revision`, and publishes that short commit — and nothing else — on its unauthenticated `/healthz` route. `nexgen doctor` adds `deploy.alignment` on a machine that declares the server role or a Cloud-Server install: it compares this engine's commit, the one in `99-INDEX/ENGINE-PIN.txt`, and the one the running server reports, is green when the three agree, and reports a lagging server as a failure naming both commits and the one command that fixes it. `nexgen deploy vault-mcp` is that command, server role only: it backs up the current source, keeps the running image as `<image>-pre-deploy`, rebuilds **only** that service, probes the result with the two calls a client makes (MCP handshake and tool list) over the URL the manifest already has, and puts the previous image and the saved source back when the probe fails. After a successful `nexgen update` on a machine with the server role, a release that changed `03-INFRA/deploy/vault-mcp` rebuilds it there, unattended updates included, so the timer on a headless VPS is enough; the rebuild runs before the update's final doctor check, so a server never stays half-new, and a rebuild that fails puts its own container back on the image that worked while the update is undone as a whole. A container built from a copy of the source outside the checkout names that directory once in `NEXGEN_VAULT_MCP_SRC` and the deploy refreshes it from the engine tree.

- `nexgen thirdparty status` answers, one line per item, the question the dashboard could not: **how does this thing get updated when it does not happen by itself.** For every third-party skill, MCP server and module component it prints the pin, the newest version upstream, when the watch last looked, the policy that governs it and the exact command that moves it: `moves by itself` (the hourly watch raises it), `waits for your yes` (one `nexgen skills bump` for all), `needs a look first` (no command raises it; the line names the file that holds the pin), `by hand, where it runs` (a module's component), and `floating, no pin` (an `npx` server without a version, or an endpoint somebody else serves, which already changes without anyone here deciding). A skill its vendor installs is answered with that vendor's own updater instead of a pin rewrite. Read-only and offline: it reads the manifests and the last answer the dependency watch left in the state folder, so it never fetches anything.
- `nexgen doctor` carries the guardian's verdict in one line (`thirdparty.updates`): how many third-party updates are cleared and waiting for one yes, with the command that applies them, or how many need a look and the command that explains each one. It reads the two files the watch writes, never fetches, and is a warning at most, so a pending update can never turn a healthy machine red. Until now the verdict file was read only by `nexgen info` and the notifier lanes, which is how a machine sat with eight held updates and a green diagnosis.
- `nexgen openclaw cost [--json] [--since DATE]` says what the bot itself spent, through the optional [ccusage](https://github.com/ccusage/ccusage) binary (MIT): its `openclaw daily` and `openclaw session` views, which merge the per-message JSONL with the per-agent SQLite where the provider-billed cost lives, so the reading needs no network and no credential. `daily` and `session` group only by date and by session id, so per-agent attribution is the engine's half: a session id is matched to `<state dir>/agents/<agentId>/sessions/<id>.jsonl` and counted whole on the day of its last activity, while the day totals stay exact. The answer is cached for ten minutes in the machine-local state directory and the run starts there; a missing binary, a non-zero exit, a timeout or an output shape this engine does not recognise costs one line and nothing else. `nexgen openclaw doctor` adds yesterday's bill per agent as one line that is never red, and `backends: {ccusage: off}` in `quota.yaml` or `NEXGEN_OPENCLAW_CCUSAGE=off` turns the whole backend off.
- `nexgen doctor` measures what one OpenClaw turn really spends, not only what its first prompt cost. `openclaw.turn_budget` groups the newest session of every configured agent into turns and reports, per turn, its model calls and their input, cache read, cache write and output tokens; a turn over 2,000,000 tokens (`NEXGEN_OPENCLAW_TURN_BUDGET`) is a warning naming the worst turn, its call count and the agent, because a session that passes the 150,000 first-prompt budget and then makes 74 calls spends 5.8 M and looked green. A prompt opens a turn and a tool result does not, so one turn of 74 calls is not read as 74 turns. Agents are measured in the folder the configuration names for them, the ACP `cwd` included; `agy` stays exempt and Codex stays measured by its first prompt. Two more lines say which lane each agent's turn really runs on (`openclaw.harness_lane`, warning when an agent a channel routes to spends a paid plan through a provider call) and whether an ACP runtime has the binding that makes it real (`openclaw.acp_binding`).
- `nexgen maintainer status [--json]` and `nexgen maintainer register` decide whether an installation may run the tools that publish the engine rather than use it. A registration is two facts: `maintainer: true` in the installation's private config (`sync/remotes.yaml` in the Vault, the file the update-channel gate already reads) and a git signing key listed in `trust/release-signers.txt`; the flag without the key authorises nothing, and the command names the missing half. `nexgen release ...`, the leak gate and the discipline hooks of the engine's own repository, and `nexgen maintainer` itself are hidden from `nexgen --help` and refused in one line on any other installation, while `sync`, `doctor`, `update`, `quota`, `sup`, `council`, the vault tools and the discipline workflow in a person's own projects stay untouched. The lock is still GitHub's permissions, not this flag, as `docs/release-packages.md` says.
- `nexgen quota --line` prints the one line a session start can afford: the worst window of each plan, its reset, and the age of a number older than the interval every caller shares. A reading that could not be refreshed says `stale` in one word instead of a percentage, a plan with no declared ceiling is left out, and a machine that can read nothing prints no line at all. Claude's `SessionStart` hook injects it with a three-second cap, and asking for it never buys a run of the optional backend.
- `nexgen doctor` measures how much of the shared bootstrap each installed harness really reads (`instructions.reader_limits`): Antigravity truncates a rule file over 24,000 bytes, Codex reads `project_doc_max_bytes` (32 KiB by default), the DeepSeek harness budgets 65,536 bytes per instruction chain and Claude Code drops a `CLAUDE.md` over 4 MiB whole. A bootstrap past 90% of the tightest limit warns before a rule stops reaching one runtime, and OpenCode has no row because it documents no byte limit.
- The supervisor reads the quota before it dispatches. A plan whose reading is current and at or above `failover.block_at` (95%) sends the unit, and the whole plan with it, to the next candidate `routing_tiers` already knows; the journal records the reading, the decision and where the unit went. A reading that is stale, cached, missing or unreadable is `quota unknown` and blocks nothing, and a `--headless` unit is never moved to another harness.
- DeepSeek Harness is a Council seat (`cli: dsh`): one headless `--json` run with the brief on stdin, its own isolated harness home, and a per-call patch in the private scratch directory that pins the model route and turns its privacy defaults off. Verified on 2026-11-14 against 0.2.2-rc.3 on Windows, and a seat whose command is absent reports itself unavailable instead of failing mid-run.
- `nexgen openclaw setup` proposes `agents.defaults.utilityModel`, so the model calls nobody types (generated titles, progress narration, recaps, transcript summaries, side chat) leave the primary model. The order is a fact about price: a model this machine serves, then the flat Go key's flash model, then the Codex subscription; `anthropic/*` is never proposed, because a Claude call is the five-hour window. A machine with nothing cheaper writes no key, and a file that already names one is left alone.
- Three opt-in consumption levers on one OpenClaw agent, all off unless the squad writes them: `tool_surface: lean` publishes a minimal tool surface on that agent's model (about 63,000 tokens per call, -19% on the measured turn, connectors still reachable through `lazy-mcp`), `context_tokens: N` caps one call so the harness compacts instead of growing towards the native window, and `acp_admission: true` refuses a turn bound to an ACP lane whose plan is spent, answering one line that names the plan and the window without spending a model call. Nothing is written for an agent that does not declare them, and `allow` is never written beside the agent's own `alsoAllow`.
- An OpenClaw heartbeat is an automation job, not a configuration key, so `nexgen openclaw setup` now converges it: `heartbeat.mode: light` by default moves the "Proactive check" to every 6 hours in an isolated session without the bootstrap files and without tools, on the utility model, and `off` switches the job off while `full` leaves it as OpenClaw provisioned it. A channel a person configured but never routed is reported with the binding that would reach `main`, and a machine that answers on a channel gets an idle `session.reset` policy, so a conversation nobody writes to stops growing into a compaction on every message.
- `nexgen quota` can show the live quota each provider reports about itself, through the optional [tokscale](https://github.com/junhoyeo/tokscale) binary (MIT). When it is on `PATH` its percentages fill the windows no local file can answer (a Claude Code plan, Antigravity without its IDE log, OpenCode Go's own rolling, weekly and monthly quotas, Copilot), a plan tokscale answers for is shown once from that number instead of twice, and the local reader stays the answer when tokscale has nothing for it. The answer is cached for ten minutes in the machine-local state directory, so the hourly beat and `nexgen doctor` pay for one run every ten minutes at most; only the provider, window, percentage and reset are stored, never the login, email or account id. A missing binary, a non-zero exit, a timeout or an unrecognised output shape costs one line at the bottom of the report and nothing else. `backends: {tokscale: off}` in `quota.yaml`, or `NEXGEN_QUOTA_TOKSCALE=off` for a single run, turns it off; the engine itself still reads no credential file and calls no provider endpoint.
- The Codex app installed from the Microsoft Store counts as installed. Windows detection looked only under `%LOCALAPPDATA%\Programs`, where a Store copy leaves nothing, so the app was invisible and a machine with the app and no `codex` CLI skipped `~/.codex` altogether; an app can now also declare its package family name and is looked for under `%LOCALAPPDATA%\Packages`, which is readable without elevation and appears the first time the app runs. The version-skew check stays quiet there, because a Store package has no install root and so no bundled binary to compare.
- A unit's copy carries what `.worktreeinclude` names, the convention Claude Code, Conductor, Codex and `ccmanager` already share: a list in gitignore syntax of ignored files (the `.env`, a local config) the work cannot run without. A file is copied only when a pattern matches it **and** git really ignores it, so a tracked file is never duplicated over the copy; a repository without the file copies nothing, and the unit's environment file names what was carried.

### Changed

- `release ship` no longer polls GitHub for the release pull request's required checks. `gh pr checks <n> --required --watch --fail-fast` (gh 2.92.0, flags verified against `gh pr checks --help`) waits for them and answers 0 for green, 1 for a failed check and 8 while pending. The engine keeps the two facts the CLI cannot express: that a required list exists at all (with no branch protection, `--required` shows nothing and exits green) and that GitHub has seen the head being released; without a readable protection it falls back to the per-check reading it always used. The signed-tag gate is untouched.
- Updates of everything this repository only consumes come from Dependabot. `.github/dependabot.yml` opens one grouped pull request per week per ecosystem — pip at the root, pip in `03-INFRA/deploy/vault-mcp`, and github-actions — against `developer`, at most three open at a time, so a bump is one review that runs the same gates as any other change instead of a queue nobody reads.
- The `self-check` job runs [osv-scanner](https://github.com/google/osv-scanner) (Apache-2.0) over the declared dependencies right after the leak scan, pinned to v2.7.1 both by release and by the SHA-256 upstream publishes beside the binary. Report only: the step cannot fail, so an advisory is something a reviewer reads and never a required check.
- The OpenClaw plugin reads its own switches from the host. OpenClaw validates `plugins.entries.nexgen.config` against the plugin's manifest and hands it to `register(api)` as `api.pluginConfig` (openclaw 2026.11.2, `dist/config-contracts-0_35lKDI.d.ts:51491`), and `nexgen openclaw setup` now writes the briefing, checkpoint, engine and evidence sections there, from one derivation (`OpenClawRuntime.plugin_switches`) that also feeds the file it wrote before. The plugin also locates the engine's files through `api.rootDir` / `api.resolvePath` (openclaw 2026.11.2, `dist/registry-wjpI9g9x.mjs:740-742`) before falling back to the deposit search beside it. `nexgen.config.json` is still written and still read, and it outranks the host's copy while it exists, because a sync rewrites it between two setups and `openclaw.json` is only re-read when the gateway starts; `nexgen doctor` says which of the two homes a machine is on, and the file, its hand-written JSON parse and the ancestor walk go away with the release after this one. No dependency was added: it is the plugin API the installed release already exposes.
- Becoming a node is OpenClaw's `connect` command end to end, and the doctor judges a node's policy from OpenClaw's own merge. `openclaw connect --service --target-file` completes the first authenticated connection before it installs the service, so the engine's five-minute poll of `openclaw node status --json` and the recovery text that came with it are gone from `nexgen openclaw node --apply` and from `install.sh --role node`: a successful exit is the whole proof, and a refused one is reported with its code instead of being retried behind a probe. The retirement of a local gateway still comes first, the node role is still recorded in `role.json`, and the explicit `openclaw node install` route is untouched for a machine whose person cannot paste a join URL. Separately, `openclaw approvals get --node <id> --json` already answers with the requested `tools.exec` policy, the node's approvals file and the merged `effectivePolicy` for every agent scope, so `nexgen openclaw doctor --nodes` reads `effective` against `requested` instead of re-deriving OpenClaw's precedence in Python: the security/ask ranking tables, the `agents.<id>`-over-`agents."*"`-over-`defaults` resolution and the fallback arithmetic are deleted, and a node that reports no merged policy (an older node, or one that has not answered it) is left unjudged rather than assumed to agree. What stays is the engine's policy: which agents run on a node, which node each of them names, the never-prompt body the fix prints, and the host-native companion shape OpenClaw cannot write from the gateway.
- `nexgen openclaw setup` writes `openclaw.json` through OpenClaw itself (`openclaw config patch`) instead of merging and publishing the file by hand. The engine still decides *what* changes and keeps the gateway stopped around it, but the write is one patch document handed over: OpenClaw merges it into the file, validates the whole result (schema, SecretRefs and model references), keeps the previous file in its own five-deep `.bak` ring beside it, publishes in one atomic step at 0600, and refuses without touching anything when it does not like the result. So the engine's atomic publish, its `.pre-nexgen-<stamp>` copy and its restore-after-rejection path are gone, and so is the transient-retry around the post-write `config validate`, because nothing is written before OpenClaw has accepted. A dry run (`config patch --dry-run --json`) judges the patch **before** the gateway is stopped, so a configuration OpenClaw would refuse no longer costs a restart. Each changed section is sent with `--replace-path`, which is what makes a retirement (`tools.exec.security`/`ask`, `models.entries`, the ignored `runtime` block) actually leave the file. A file OpenClaw cannot parse is no longer overwritten: the step says so and points at `openclaw doctor --fix`, the release's own repair. What stays is the engine's policy, unchanged: `plugins.allow` and the model lists are still merged as sets, the gateway token is generated only when there is none and never printed, the retirements still touch only a value the engine itself wrote, and the second identical run still writes nothing.
- The words `nexgen info` puts beside a third-party item moved to their own component, `nexgen_core/info_notes.py`: one job, the sentences of that part of the dashboard, while `tools/info.py` keeps the inventory and the layout. That file had passed its 500-line ceiling, and a second command in its footer had no business making it worse; it is back to 460 lines with the behaviour unchanged, and the held reason and the newest known version now live in one place instead of four sibling helpers.
- The Codex renderer edits `~/.codex/config.toml` with [tomlkit](https://github.com/python-poetry/tomlkit) (MIT) instead of parsing and printing the file line by line. The line scanner, the key quoter, the value writer and the table printer in `nexgen_core/mcp_render/codex.py` are gone: tomlkit parses the file the Codex app writes and writes it back, so the app's own tables (`[apps.*]`, `[plugins.*]`, `[marketplaces.*]`, `notify`), the comments inside a section the engine manages and its key order now come out exactly as they went in. The renderer used to rebuild every section it owned, which dropped those comments and moved the app's tables above the engine's block. What stays is the engine's policy, unchanged: retirement and an unmounted server remove a section, a hand-written connector is never touched, an env-gated server the guard cannot resolve keeps the entry on disk, the app's per-server state (`disabled_tools`, the `tools.*` approval modes) survives a rewrite of that section, `_validate_unchanged` still refuses any render that would change a setting or a connector the engine does not own, and `render(write=True)` still re-reads the file at the last moment so a save the app lands mid-render survives. **A new runtime dependency**, provisioned by `nexgen runtime ensure` from `pyproject.toml`.
- The gateway service is OpenClaw's, and the engine asks for it instead of registering it. `openclaw gateway install`, `start`, `stop`, `restart`, `uninstall` and `status --json` replace the engine's own Startup VBS, `schtasks` task, systemd units and its kill-and-poll stop: OpenClaw verifies the recorded PID and process start time before terminating anything, confirms the exit and the release of state ownership, retries a transient SQLite share and propagates the child's exit result through the supervisor it generates, so a gateway it manages can no longer be one `openclaw gateway stop` does not see. The engine keeps the policy: the status JSON read into the shape the setup and the doctor already used, `--force` on a stop whose caller has already said so, a restart whose `restart-health-failed` is still waited for on the engine's ten-minute cold-start budget, a refusal reported as it came, and the Microsoft Store Companion check. `nexgen openclaw doctor` and `nexgen openclaw setup` name a second registration an older release left on the machine (`openclaw.second_service`) and print the command that removes it; neither ever runs it.
- The MCP bridge and `nexgen mcp check` no longer hand-write the MCP wire protocol. `mcp_bridge_channel.py` (198 lines) and `mcp_check.py`'s `_Session` (60 lines) opened the child, framed the newline-delimited JSON-RPC, kept a reply-id table, timed every read and reaped the process, while the official [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) (MIT) was already a dependency and unused for it. One new module, `nexgen_core/mcp_stdio.py`, holds the mechanism through the SDK: `stdio_client` spawns and frames, `ClientSession` performs the handshake and correlates the replies, and stopping a child ends its Windows job object instead of shelling out to `taskkill`. What stays in the engine is the policy, unchanged: a backend starts on the first request, every bridge failure is a JSON-RPC phrase and a backend found gone is replaced and the request asked again, `nexgen mcp check` keeps its deadline and its wording, and the id in the answer is still the caller's own. Two behaviours move with the mechanism: the bridge performs the child's handshake itself, so a gateway's `notifications/initialized` is accepted with 202 and no longer forwarded, and a child now receives the SDK's whitelisted environment plus what the manifest declared instead of an empty environment.
- The 5h, 7d and 30d spend in `sup costi`, `nexgen usage` and `nexgen quota` comes from [ccusage](https://github.com/ccusage/ccusage)'s OpenCode reader (MIT) when the binary is installed, instead of the archive's `cost` column alone. That reader skips the message rows a v2 fork copied from its parent, and prices a model from its bundled list when the harness stored zero, which is what the flat subscription stores: on the owner's archive one run of `spend_windows` read `0.00 $`, `1.52 $` and `25.61 $` for the three windows before, and `6.15 $`, `27.64 $` and `78.95 $` after. The archive still decides which window a session falls in (`time_updated`), because ccusage's JSON carries no per-session timestamp, and the provider split still comes from the session's `model`; a session ccusage does not name keeps the archive's own cost, and without the binary the sum is exactly what it was. One run answers per ten minutes, cached per archive in the machine-local state directory, and `--offline` keeps the reading off the network.
- The engine's gateway RPC client is OpenClaw's own CLI (`openclaw gateway call <method> --params <json> --json --timeout <ms>`) instead of the WebSocket client the engine carried for the same job: `gateway_rpc.py` drops from 506 lines to 252, `ws_transport.py` (whose only job was keeping the socket library out of every command's import path) is deleted, and `websockets` leaves `pyproject.toml`. The CLI resolves the URL (its config, `OPENCLAW_GATEWAY_URL`, the loopback port), authenticates with the token that gateway configured, and asks for the least-privilege operator scopes each method needs; a token the caller passes explicitly still reaches it as `--token`, and one nobody passed stays the CLI's own business. What stays is the engine's half: the payload shapes (`config.patch`'s `raw`/`baseHash`/`replacePaths`, the plugin source specifiers), the error classes its callers branch on, and `nexgen openclaw rpc health`'s text, `--json` shape and exit codes. An explicit `--url` now also needs `--token`, which is the CLI's own rule: it does not reuse configured credentials for a URL it was handed.
- The anti-leak gate scans with [gitleaks](https://github.com/gitleaks/gitleaks) (MIT) instead of the engine's own scanner. `leak_scan.py` maps its four modes onto `gitleaks git --staged --pre-commit`, `gitleaks git --log-opts`, `gitleaks dir` and `gitleaks stdin`, and the commit messages of a range, which gitleaks attaches to a finding without scanning, are still read one commit at a time. The shapes are now `leak-scan/gitleaks.toml` (custom rules and anchored allowlists) and the already-published findings `leak-scan/gitleaks-baseline.json`, which gitleaks compares field by field instead of trusting a redacted value; what stays is the engine's policy: the private deny-list, the redacted one-line-per-finding output, silence when clean, and a refusal instead of a pass when the scan cannot be trusted. **The binary must be installed** (`winget install gitleaks.gitleaks`, `scoop install gitleaks`, `brew install gitleaks`, or the release zip): without it the commit gate stops with one message that says how to install it. Nothing a person's session runs depends on it: the Council's egress gate and its output redaction keep the built-in matcher and `leak_patterns.yaml`.
- A Council seat's verdict now comes from the field its own CLI validated, not from the last line the model happened to write. `claude --json-schema`, `codex exec --output-schema` and `agy --json-schema` are asked for `{verdict: APPROVE|REVISE|REJECT, text: <the review>}`, and the validated value is restated on the closing line before the answer is handed to the next relay stage, so a review that quotes `> VERDICT: REJECT` can no longer outvote it and a reply without the field is the CLI's schema violation instead of a silent `(absent)`. `agy` also takes `--output-format json`, which it requires before accepting a schema at all. The seats whose CLI has no such flag (`opencode`, `dsh`, `ollama`) keep the positional parser unchanged. Verified on claude 2.1.323, codex-cli 0.155.1 and agy 1.5.9.
- The host lock's platform mechanism is [filelock](https://github.com/tox-dev/filelock) (MIT) instead of the engine's own `msvcrt`/`fcntl` split. On Windows the lock is taken with `LockFileEx` over `NtCreateFile`, so a symlink or junction planted at the lock path is refused instead of followed, and a lock file another process holds open for an instant (Defender, the search indexer) is retried as contention instead of failing the cycle; on POSIX it is one `flock`. What the engine keeps is the policy: one lock per host, a guard cycle that finds it busy exits 0, a manual command exits 75, and the file still names the holder's pid, command and timestamp.
- The supervisor's process table comes from [psutil](https://github.com/giampaolo/psutil) (BSD-3-Clause) instead of the engine's own `/proc` reader and its PowerShell CIM call. One mechanism now answers on both platforms: the table, the creation time, the command line, the environment, the working directory and the stop all come from the library, so no per-question subprocess is started and the two hand-written parsers are gone, together with the `ctypes` PEB read that guessed a Windows working directory. The row shape every caller reads and the policy are unchanged: `supervision_windows` and `supervision_cleanup` still decide what may be killed. **A new runtime dependency**, provisioned by `nexgen runtime ensure` from `pyproject.toml`.

- `nexgen runtime ensure` builds the engine's Python environment with [uv](https://github.com/astral-sh/uv) when it is on `PATH`: `uv venv` creates it and `uv pip install` fills it in one pass, which retires the pip bootstrap, the five pip flags and pip's slow resolver, and a `uv venv` that holds no pip is no longer read as a broken environment. A machine without uv runs exactly what it ran before, because the pip path is kept as the fallback rather than offered as an option. The `.provisioned` stamp and its dependency fingerprint stay: they answer "is this environment current" offline, which is what the launchers and every guard cycle ask.
- The retired command stubs are gone. `nexgen shell`, with its `interactive` and `repl` aliases, and the `nexgen-local run` redirect existed only to print "this was retired"; both messages and the four command names are removed, so the verbs now fail as unknown commands instead of answering with a notice. `nexgen info -i` still prints its pointer to the OpenClaw TUI. No launcher, entry point or updater step named either verb, so nothing else moves.
- The engine no longer cleans up the legacy event sink. The removal code for the `nexgen-event-sink.mjs` hook an older engine registered (its file name, the hook matcher, `remove_event_sink` in all five runtime adapters, the per-CLI failure isolation, and the obsolete-file purge in the OpenClaw plugin deposit) is deleted: no `nexgen-event-sink*` file exists under `~/.claude`, `~/.codex`, `~/.gemini`, `~/.config/opencode` or `~/.openclaw`, and nothing creates one any more. A machine that still carries one keeps it, which is the one cost of this deletion.
- The engine no longer writes the permission mode into any CLI. Claude's `permissions.defaultMode` and `skipDangerousModePermissionPrompt`, Codex's `approval_policy` and `sandbox_mode`, Antigravity's `toolPermission` and `artifactReviewPolicy`, and the OpenClaw plugin's `posture` are each app's own setting now: the guard cycle stopped translating the private manifest's `posture:` into them and re-asserting them every 30 minutes, which reverted a choice made in the app's own settings screen. Values already in those files are left exactly as they are, with no cleanup write, and nothing is re-applied after an app update resets them. What stays is the brake: the catastrophic-command guardrail, its registration in every runtime, and OpenCode's mediated setup, where the engine still writes the one `shell: ask` rule and the sidecar `autoAllow`/`strict` flags that make the guardrail plugin reachable on every shell command. A `posture:` block left in `permissions/manifest.yaml` is ignored and makes `nexgen doctor` print one line (`permissions.posture`, "posture is no longer applied: each app's own setting decides") instead of failing.
- Re-rendering a managed MCP server keeps the per-server state the app owns. Each entry is merged instead of replaced, so a `disabled` toggle, a tool allow or deny list or an eager flag set in the app's own screen survives the next cycle, and Claude Code, the Claude Desktop app and Antigravity now re-read their file immediately before writing it, so a preference the app saved during the render is not lost. The Antigravity renderer also owns `.gemini/config/mcp_config.json` as the real file and pins the old `.gemini/antigravity/` layout to it, backing the old content up and fanning links out to the three folders the app may read, so an app that saves the file replaces a link and not the source of truth.
- The Claude Desktop app gets the same treatment as a CLI. An npm batch shim written as an absolute path under `Program Files` is written as `node` and its entry, because the app spawns the command itself and dies at the space in it; an allowlisted remote server, `vault-library` included, is mounted through the engine's `mcp-http-bridge.mjs`, which holds the URL and the name of the bearer variable and never its value.
- The Claude guardrail is registered under `Bash|PowerShell`, and the registration it compares against carries the matcher, so a hook written for `Bash` alone is upgraded in place instead of being reported as already registered. On Windows Claude runs shell commands through the PowerShell tool, which a `Bash` matcher never matches, so every PowerShell command was unchecked while the hook looked healthy. The Antigravity app gets the global hook even where the `agy` CLI is absent, and an `allow` an earlier engine left on OpenCode's shell rule is converted, because it kept the in-process plugin from being consulted at all.
- The list of runtimes has one source. `config.RUNTIMES` is now the only copy of the order the reports and the command-line choices use, and the MCP targets, the skill views and the placement rule derive from it, so two hand-kept constants can no longer drift apart. `COUNCIL_CLIS` is the same idea for the Council: a seat whose `cli` is a typo is refused while the file is being read, not after someone has picked it from the menu.
- An OpenClaw agent can now run on the harness itself. `harness:` on an agent in `squad.yaml` writes the ACP runtime block and the binding that makes it real, both or neither, and it is opt-in: an agent without the key keeps exactly the lane it runs today. `agy` stays a CLI backend, `nexgen openclaw doctor` prints each agent's lane and flags an ACP runtime with no binding behind it, and `nexgen openclaw plan` names every case it cannot write.
- A quota reading says when it was read. Numbers carry the moment their source really recorded them, so a window that has already reset is dropped instead of described, Antigravity's monthly reading loses its percentage once it is more than a day old (its log is rewritten only while the IDE runs), and a provider that throttles the optional backend keeps its last number, dated and marked as kept, instead of blanking every plan.
- On Windows a unit's work runs inside a job object with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, so stopping the unit ends its whole process tree in one kernel call instead of a walk of the process table that can miss whatever was born while it was being read. The turn the engine starts for a unit is adopted into the job as soon as it exists and receives a handle by duplication, so the job lives exactly as long as the work does and not as long as the command that started it; `sup` reports the descendants the kernel would not keep (`3 fuori dal job`, and the journal keeps `outside_job`), because a job that silently held nothing would be worse than no job. POSIX is unchanged: `start_new_session` and the process group do the same work, and psutil stays the reader of the table.
- The guard keeps OpenClaw on the pin with OpenClaw's own updater. `openclaw/version_align.py` runs `openclaw update --tag <pin> --json --yes` (flags read from `openclaw update --help` on the pinned 2026.11.2) instead of its own `npm install -g`, so candidate staging, candidate-owned admission, the database migration, the gateway restart, the health and plugin verification and the rollback of a release that does not come back are native steps, with `openclaw update status` as their run ledger; `openclaw/gateway_doctor.py` and the npm and prefix resolution in `version_align.py` go with them. The engine keeps what that command cannot know: the pin file, the idle window of `align_window.py`, the gateway smoke (the npm path of the updater verifies a package, not a model turn), the node service restart with its `node status` check, and the 24-hour retry state. A release the updater refuses to own is a warning carrying the updater's own sentence, and a run it reports as skipped is never read as aligned: a skipped update exits 0 without installing anything.
- No release ships until a harness inside OpenClaw has been measured to cost what it costs run directly. `nexgen openclaw parity [--lane LANE] [--json] [--dry-run]` reads each agent's lane with the resolver the doctor already uses, picks one agent per CLI-backend lane (`google-antigravity-cli`, `claude-cli`, `codex-cli`), and runs the same short probe message twice: natively in that agent's workspace, and through `openclaw agent` in a fresh session key. What it compares is the **total** input of the one model call, `input` plus cache read and cache write on both sides, so a warm prompt cannot pass for a cheap one; Anthropic-shaped usage keeps the cache out of `input_tokens` while Codex's `cached_input_tokens` is a subset of its `input_tokens`, and each side is read as its own client bills it. The overhead is `openclaw - native` and a lane passes up to `PARITY_OVERHEAD_TOKENS`, the owner's 10,000 input tokens per call; the measured `agy` lane was 18,307 against 25,417, so 7,110 of overhead on OpenClaw 2026.11.2 and `agy` 1.5.9. The record (`99-INDEX/OPENCLAW-PARITY.json`: engine commit, OpenClaw and harness versions, `measured_at`, one row per lane with both totals, the overhead and the verdict) is written where the measurement runs and published the way the engine publishes Vault files; the server gateway reads the Vault and the vault-library writes Markdown only, so there the record stays in the machine's state directory and the command prints the path to copy from. `nexgen openclaw doctor` adds `openclaw.parity.tokens` on the gateway: green with the age and the worst overhead, a warning without a record, past seven days or on another OpenClaw version, red when a lane failed. `release.py preflight`, which `nexgen release ship` runs itself, refuses a release on a missing or failing record, one older than seven days, or one measured on an engine commit that is not part of the release, with one plain line naming `nexgen openclaw parity`. No dependency was added: nothing on GitHub measures the same harness on both sides of a specific orchestrator and gates a release on it, and the closest prior art the repo already uses is ccusage, which reports spend after the fact.

### Fixed

- Antigravity's plan is read again, from its own CLI. The only reader parsed the log of an IDE quota extension that had stopped writing, so the plan Kurisu runs on showed a 76-day-old reading and the delegation gate could not see it. `nexgen_core/quota_agy.py` runs `agy -p /usage` (the client's own quota table: Gemini and Claude/GPT models, weekly and five-hour windows), windowless, cached ten minutes, and the Gemini rows carry `google-antigravity-cli` so the gate reads them; the extension log stays the fallback where `agy` is absent. `NEXGEN_QUOTA_AGY=off` turns it off, and the test suite does.
- The `vault-library` MCP answers every failure a tool can anticipate with the reason and the next step, instead of the SDK's bare "Error executing tool <name>". A missing note names the closest paths and points at `search_notes`, an ambiguous reference lists the candidates, a stale `expected_hash` says to re-read the note (or the section) and retry with the hash it returns, an unknown heading lists the ones the note has, a path the write rule refuses names the excluded prefix, and a note over `MAX_WRITE_BYTES` says the size it got and suggests `append_note`/`update_section` chunks. The model used to read none of this and retry blind (9 occurrences in 14 days).
- `read_note` takes `max_chars` (40000 by default) and `section`. A large note is now cut by the server, which says so in `content_truncated` and still returns every section with its hash, instead of being cut by the client after being paid for; `section: "## Heading"` returns only that section and the hash `update_section` compares against.
- Both stdio MCP front ends (`mcp-trim.py` and the lazy gateway) speak UTF-8 on stdin, stdout and stderr. A result carrying a character outside the machine's legacy code page (cp1252 on an Italian Windows install) used to kill the call with `UnicodeEncodeError`, leaving the client with "calling tools/call: internal error", and an argument carrying one reached the server as mojibake.
- The lazy gateway refuses a `lazy_call`/`lazy_mutate` whose arguments its tool's own `inputSchema` rejects — a required field missing, a wrong type, a field the schema forbids — and returns the schema in one compact line, so the next call is right. It never forwards a call the schema refuses, which is what produced `workflowId: Required` and its siblings eight times in fourteen days; what it cannot read with certainty (`$ref`, a union, a nested constraint) still passes.
- `nexgen info` stopped recommending a command that could not help. Its footer said "newer upstream versions exist: 8, run `nexgen skills bump`" while all eight were held, so the command printed "nothing to raise" and named no next step; it now also points at `nexgen thirdparty status`, and a held *skill* says why it will not move, exactly as a held MCP server and module component already did. A second thing the line now carries: the newest version the watch saw for an item that is not stale, which is the only number to act on when a publisher withdraws a pin whose numbers compare "lower" (a date-versioned package against semver), and which used to be dropped.
- The Council works again on a machine that does not have gitleaks. The egress gate (the brief about to reach a seat) and the redaction of a seat's output had been moved onto the gitleaks binary, which is a maintainer tool that normal installations do not have, so both failed closed and no Council could start; they run on the built-in matcher and the forms in `leak-scan/leak_patterns.yaml` again, as they did before, while gitleaks stays the scanner of the engine's own commit gate and of nothing a person's session needs.
- Idle compaction now holds for every agent, and the doctor proves it. An `:acp:` chat cannot be compacted on this release at all (the ACP protocol has no compact request, so only OpenClaw's transcript mirror would shrink while the agent resumes its own conversation), so it is named instead of silently skipped; a `:harness:` chat is compacted like any other because its runtime owns native compaction; the hourly run puts back the Antigravity plugin's manual compaction that a plugin update removes, and offers that backend's chats again; the memory keeps the runtime that answered, so a codex chat refused with `compacted: false` behind a tools deny list stays nameable; and `openclaw.groom` is red when the job is missing, switched off, has not finished a run, failed its last one, or has not succeeded for three hours, green with the age of the last run and the number of chats waiting, and it lists every chat over the idle floor that nothing shrank, with the lane that cannot.
- Claude's quota is readable again when its stored token has expired. tokscale asks Anthropic with the access token Claude Code stored and silently skips the plan once that token is rejected, so `nexgen quota` showed Claude Code's tokens and never said the plan's own windows existed. A missing Claude in an otherwise good answer now runs `claude auth status` once, which makes Claude Code rewrite its own login without a model call or a spent window, and asks tokscale once more inside the same ten-minute period and never in a loop; the command's output is discarded unread because it names the account's e-mail, and nothing of it is cached, logged or shown. A refresh that cannot succeed leaves the report as it was and adds one sentence, and no attempt is made while tokscale has recorded a cooldown, because a throttled plan is missing for another reason.
- Codex user skills are written to both folders it may read. `codex debug prompt-input` lists `~/.codex/skills` as a skill root of its own on codex-cli 0.155.1, while the Codex/ChatGPT app is documented to read the shared `$HOME/.agents/skills` catalog, so a skill that names `codex` in `targets` gets its view in `~/.codex/skills` and in the shared catalog beside OpenCode and OpenClaw. The views older versions left in `~/.codex/skills` are kept, a folder the engine did not create there is still left alone, and `nexgen doctor` checks both folders for a codex starter command.
- The Codex render no longer overwrites a save the app made while the render was working. The Codex app writes `~/.codex/config.toml` as well — its own `[apps.*]` connector approval modes, `[plugins.*]`, `[marketplaces.*]` and `notify` live in it — and the render read that file once, computed the sections and then wrote them, so a settings change saved in between was replaced by a rebuild computed before it existed. It now reads the file a second time at the last moment and rebuilds from what it finds, the same rebase the Claude, Claude Desktop and Antigravity renders already do.
- The instruction pointer is written to `~/.claude/CLAUDE.md`, the user-scope file Claude Code documents as the one that applies to every project, instead of `~/CLAUDE.md`, which only reached sessions started in the home directory. The old home file is removed after a backup, a `~/CLAUDE.md` that holds the person's own instructions is left where it is, and `nexgen doctor` validates the user-scope file only.
- The `vault-library` MCP server hashes a note the way the engine does, with CRLF folded to LF. The index hashed a note as it sits on disk while `update_note` and `update_section` read the same file through Python's newline translation, so on Windows every read-then-update of a multi-line note was refused as a hash mismatch. A reference the tools cannot resolve now reaches the model as a tool error it can act on, instead of the SDK's bare "Error executing tool", and the same value under several names is accepted.
- The engine's own output is UTF-8 whatever code page the console started with. A piped run encoded `·` as a single byte that the Claude Code hook, which decodes UTF-8, printed as a replacement character in every session's first context; both entry points that print for another program to decode now set the encoding once.

## [2.29.1] - 2026-11-14

- The bundled `vault-library` MCP tools `read_note`, `list_related`, `update_note`, and `update_section` accept `path`, `note_path`, and `relative_path` as aliases of `note_ref`.
- The hourly Context guard (`nexgen openclaw groom`) now compacts at most one session per run (the largest eligible one, prioritizing hard-limit sessions) and reports leftover sessions, overridable via `NEXGEN_OPENCLAW_MAX_COMPACTIONS`.

## [2.29.0] - 2026-11-14

### Fixed

- An OpenClaw chat that reaches Claude Code or `agy` through a model picked in the app or through a fallback no longer loads every connector schema in its first prompt (measured: 945k tokens). The engine now also writes the connector deny in `tools.byProvider`, keyed on the model provider that runs the chat, and the doctor fails when it is missing.
- `nexgen sync` now applies loopback denies at the exact moment it mounts connectors into OpenClaw, so a newly mounted server is never exposed on the loopback before running setup.
- Loopback denies are guarded across arbitrary connector names by invariant property testing, ensuring no mounted connector escapes the deny on CLI runtimes.
- `nexgen openclaw smoke` and `nexgen doctor` now measure actual first-prompt token costs against a 150,000 token ceiling (`NEXGEN_OPENCLAW_FIRST_PROMPT_BUDGET`), failing when an OpenClaw session starts over budget.
- The OpenClaw context-guard cron job declares `--no-deliver`, converging existing jobs away from implicit delivery channels that OpenClaw refuses for isolated commands.
- OpenClaw session grooming now notes when `totalTokens` is stale after compaction instead of presenting a stale number as the current session size.
- The OpenClaw doctor reports unconfigured agent folders present on disk that have no entry in `agents.entries` without touching their files.
- OpenClaw unattended background jobs bypass unsupported CLI harnesses (such as `google-antigravity-cli`) and select the next direct cloud model in the agent's chain.
- `sup run` matches model families to their effort variants for `agy`, forwards accepted model IDs, refuses unreadable or disallowed models before opening tabs, and trusts the command-line model when the harness cannot inspect sessions.
- `nexgen openclaw setup` patches the installed `google-antigravity-cli` plugin's MCP bridge to inject only the loopback server and `lazy-mcp` gateway into `agy`, wiping leftover bridge entries from terminated runs at start.
- `native_connectors.loopback_deny` denies every mounted connector on the loopback for `agy` agents when the bridge patch is present, routing them through `lazy-mcp`.
- The OpenClaw doctor reports whether the `google-antigravity-cli` MCP bridge patch is in place.

## [2.28.4] - 2026-11-12

### Fixed

- OpenClaw agents on the local `agy` CLI no longer lose the Telegram message they were sent. The `google-antigravity-cli` plugin 0.3.4 removes OpenClaw's context blocks before `agy` runs, and it deleted the user's message with them: cutting a block also cut the blank line before it, and the end of a block was found by counting code fences, so one stray fence deleted everything after it. `agy` then saw only the runtime instructions and answered something else. `nexgen openclaw setup` now fixes the installed filter: it keeps the separator, ends a block at its first blank line as OpenClaw does, and ends a JSON block at its closing fence. The fix is applied beside a backup, reported in one line, and takes effect at the next gateway restart.

### Changed

- The two fixes the engine applies to the installed Antigravity plugin (manual compaction and the prompt filter) share one helper, `plugin_patch.apply`. The compaction patch behaves exactly as before.

## [2.28.3] - 2026-11-08

### Changed

- OpenClaw chat grooming: every chat idle for an hour now gets its compaction, native for Claude Code, agy and Codex, OpenClaw's own for direct models. A compacted chat is left alone until it is written to again. A spent quota is not retried until it renews, for that chat and for the other chats on the same provider. Codex is attempted, but OpenClaw refuses the manual compact while the agent has a tools deny list.

## [2.28.2] - 2026-11-08

### Changed

- OpenClaw: fix 5 s model catalog stalls; groom now reports real compaction and compacts harness sessions over the limit.

## [2.28.1] - 2026-11-08

### Fixed

- `nexgen release ship` run again after a push that failed: the version was already bumped, so the rerun skipped the push, and the pull request then named a commit GitHub had never seen ("No commit found for SHA"). The rerun now pushes the release commit first. The git and gh plumbing moved to `release_git.py` to keep `release_ship.py` under its line cap.
- `nexgen preflight` and `nexgen inventory` failed the pre-push smoke on a timeout at 20 s. `inventory` counted the files of the OpenCode, Codex and Antigravity folders with a slow per-file walk (about 20 s on a Windows machine with a large OpenCode history); it now uses one directory walk, same count, about 2 s. The smoke also asks a command again once when it times out, and the 20 s limit is unchanged.
- The check engine picks the repo's `.venv` when it exists, instead of the interpreter running it. A Python without PyYAML (for example the Microsoft Store one) reported false failures.
- The Council contract check says plainly that OpenCode 1.x has no `--standalone` flag (that option exists only in OpenCode 2), so a seat on 1.x is reported as not working instead of as a renamed flag.
- `/sup <id>` and `/council <question>` ignored their arguments in OpenClaw: a command takes arguments only when it declares `acceptsArgs`. Both commands now declare it, and `requireAuth` too, since a council run starts work with effects.
- The OpenClaw alignment on a gateway runs `openclaw doctor --fix --non-interactive` between the install and the restart, with the gateway stopped. OpenClaw 2026.11.2 migrates the agents' databases there; without it the gateway exits with code 78 and the alignment rolled the upgrade back as a failure. Doctor gets one retry; if it still fails, the previous release goes back as before. When a migration ran and the later check fails, the message says the database stays migrated, instead of reporting a clean rollback. The logic is in `openclaw/gateway_doctor.py`.
- The guardrail plugin no longer lets an OpenClaw Code Mode cell (`toolKind: "code_mode_exec"`) pass unjudged under the `bypass` posture. A cell is JavaScript, not a command line, so it asks for approval under every posture.

### Changed

- The Antigravity plugin (`google-antigravity-cli`) gets the same `hooks.allowConversationAccess` grant as the engine's own plugin, when the setup has it installed and enabled, so its `before_prompt_build` hook is no longer blocked by the gateway. The grant logic moved to `openclaw/conversation_grant.py`.

## [2.28.0] - 2026-11-08

### Added

- Supervisor model tier selection and availability routing via `routing-tiers.yaml`: exact candidate lists per tier (`worker`, `orchestrator`, `limited`) without loose provider globs, a quota check before a worker starts, a 6-hour cooldown on a spent model, and failover to the next flat candidate when delivery reports end of quota. When `sup status` finds an open unit whose session ran out of quota or stalled, it relaunches the same brief in a new session on the next candidate, once per blocked session: a flat model never falls back to a limited one.
- New CLI command group `nexgen models` (`list`, `pick`, `trial`, `promote`, `rollback`, `discover`). Once a day the server role tries models it has never seen on flat channels with enough volume and sends the result; promotion stays manual.

### Changed

- OpenClaw pin moved to 2026.11.2, which restores Tailscale Serve by itself after a Tailscale restart. A gateway upgrading from 2026.10.7 must run `openclaw doctor --fix` with the gateway stopped, because the agent databases need a schema migration.

## [2.27.8] - 2026-11-07

### Fixed

- The nightly update channel no longer stays closed after a release: a skipped CI check on the pull request to main no longer hides the same check passing on developer
- When OpenClaw drives the local Antigravity CLI and mounts the lazy-mcp gateway, lazy servers are no longer also written into agy's own file as direct entries: a remote one that did not connect kept the agent's turn open until the watchdog killed it, outside OpenClaw's tools.deny. The doctor now expects of that file what the sync writes, so it no longer reports `antigravity: missing lazy-mcp` there

## [2.27.7] - 2026-11-07

### Changed

- OpenClaw setup now aligns the systemd unit's environment copy (gateway.systemd.env) with .env, so new and rotated MCP tokens reach the gateway

## [2.27.6] - 2026-11-02

### Changed

- ﻿### Fixed

- A configuration the setup wrote is no longer rolled back when OpenClaw's own state reader fails to start and reports the file as unreadable: that failure is retried once, and only a real verdict restores the previous file.

## [2.27.5] - 2026-11-02

### Changed

- ﻿### Fixed

- A rewrite of a marked manual keeps the org chart below it, with the same spacing on the first run and on the second.
- The chart names every machine and the agent that controls it, so the assistant reads the mapping in its own workspace instead of needing a section for an agent that lives in another folder.

## [2.27.4] - 2026-11-02

### Changed

- ﻿### Fixed

- A workspace prepared before the squad's shared `common_md` existed is recognised as the engine's own file, so the shared section and the machine contract reach it instead of being skipped forever.

## [2.27.3] - 2026-11-02

### Changed

- ﻿### Fixed

- A workspace whose manual an earlier engine left without the ownership mark is recognised when its text is exactly what the squad declares, so the machine contract lands on the agents of the two PCs and the mark is restored in the same write.

## [2.27.2] - 2026-11-02

### Changed

- ﻿### Fixed

- A workspace that already carries the org chart is still recognised as the engine's own file: the chart is ignored when comparing the manual, so a squad's text reaches an existing install again and the machine contract lands on the agents of the two PCs.

## [2.27.1] - 2026-11-01

### Changed

- ﻿### Added

- The machine contract reaches an agent whose manual the squad declares: the role text stays the person's, and the engine appends the `nexgen-local sup` rules under it, so a PC's agent knows the verbs without a copy in every Vault file.

## [2.27.0] - 2026-11-01

### Added

- An agent that declares a machine (`node: "MatteoPC"`) is that machine's remote control: the engine pins its shell to the paired node, gives it a manual that says how to drive the machine's local harnesses with `nexgen-local sup` and how to say when the machine is off, and names the machine in the org chart every other agent reads.

### Changed

- The engine creates one agent, `main`, and invents no colleagues: a team is declared in `squad.yaml`. An install that already carries `capo`, `automazioni` or `sviluppo` keeps them, and keeps the supervision tools on `capo`.

### Fixed

- A second setup on an unchanged configuration writes nothing and restarts nothing: the entry's own name was read back as a person's identity and written again as `identity.name`.

## [2.26.3] - 2026-11-01

### Changed

- The update alert no longer fires for the merge GitHub writes back into developer: its signature is GitHub's own key, not a release key, and it is tooling rather than a release.

## [2.26.2] - 2026-11-01

### Changed

- An update that is only waiting, for its CI gates or for a signature GitHub never adds, is no longer reported as a release this install cannot trust.

## [2.26.1] - 2026-11-01

### Changed

- The Antigravity backend gets the manual compaction its plugin never declared; the hourly groomer stops failing on backends that cannot compact.
- An update that is only waiting, because its commit has not passed the CI gates yet or because the newest commit on the branch carries no signature, is no longer reported as a release this install cannot trust: it waits quietly, and the alert is kept for a signature that really failed.

## [2.26.0] - 2026-10-31

### Changed

- OpenClaw agents get a browser on the server and on a node; pair and doctor no longer report false results; the public docs are rewritten in English and Italian.

## [2.25.0] - 2026-10-31

### Changed

- A Windows node no longer rolls back the whole engine update when OpenClaw's first start after the pin upgrade is still migrating its state: the node restart and status check are asked again for about half a minute, and a node that never comes back is still rolled back.

### Added

- Every machine follows the OpenClaw release the engine pins, from the guard cycle instead of a setup run by hand. The gateway changes release only between 03:00 and 06:00 local time, with no agent session busy and no automation running. A node changes it at any hour, but only when its service has no command running. A state that cannot be read postpones the cycle. A new release that does not come back is rolled back and not retried for 24 hours. The engine never installs Node, and it uses the npm that owns the running OpenClaw, including a user prefix such as `~/.npm-global`. A postponement is one plain line, never a warning.
- `reportsTo` in `squad.yaml`: an agent declares who it answers to, and every `AGENTS.md` names that lead, the agents reporting to it and its peers instead of a fixed list of names. Without the field the roster decides (`main` to nobody, `capo` to `main`, everyone else to `capo`); a lead the squad does not declare, or one that closes a loop, is reported in the plan and falls back to the default.

### Fixed

- The engine and OpenClaw's own `doctor --fix` no longer rewrite each other's values in `openclaw.json`. The engine now writes the shape OpenClaw migrates to: a Claude login gives `anthropic/*` in `agents.defaults.modelPolicy.allow` with the `claude-cli` runtime pinned per model in `agents.defaults.models` (the runtime was never a provider, and naming it left a duplicated `anthropic/*` behind on every doctor run); `agents.defaults.model` names the assistant's model as the system primary, unless the file already declares one (left empty, OpenClaw chose the local `ollama` model itself); a channel a squad binds brings its bundled plugin into `plugins.allow` (`telegram` for the example squad), with `enabled: true` on every entry that plugin owns; and every Ollama model block declares the `params.num_ctx` context its server runs.
- OpenClaw agents can message each other again, with a declared hierarchy. The engine no longer writes `tools.agentToAgent.allow` or a per-agent `send` of its own: OpenClaw reads an omitted list as every pair allowed, so the old hardcoded star cut off every agent outside it as soon as one squad agent narrowed its own. A `send` the squad declares is still written on that agent, and the old value is removed from a file the engine itself wrote without touching a list the person edited. Who reports to whom now arrives as a delimited `Organigramma` block in every workspace `AGENTS.md`, written by both the setup and `nexgen sync`, so an installation that already exists receives it and the old "I destinatari possibili sono …" sentence stops being the only answer.
- A retired MCP server leaves every CLI even when nobody wrote a tombstone: the engine remembers every server name it declared at a real render (machine-local MCP state), so removing one from `mcp/manifest.yaml` prunes it on the next sync instead of leaving a connector the CLI fails to start every launch (`lane`, issue #147). Names the engine never declared stay additive, a dry run never writes that memory, and `nexgen doctor` reports the engine's own leftovers as debris the next sync removes rather than as servers to adopt.
- The OpenClaw context guard no longer retries the same sessions forever: it remembers each attempt, skips a session whose counters have not moved since it was compacted, already compacted or refused as unsupported, never selects a `claude-cli` session (that backend cannot confirm a native compaction), and exits non-zero only when an attempt really failed (issue #148).
- An OpenClaw agent on `claude-cli` reaches its connectors again: OpenClaw starts Claude Code with `--strict-mcp-config`, so `~/.claude.json` was never read and the denied loopback left it with no MCP tool. The engine now mounts its `lazy-mcp` gateway in OpenClaw, never denies it, and the doctor fails when it is missing while such an agent exists. The gateway `.env` no longer freezes `PATH` and `HOME`, and the gateway's HTTP requests carry their own `User-Agent` (Brevo answered 403 to urllib's).
- Server role install: `--check` writes nothing for every role, the agents' sudo rules name the gateway account rather than the admin who ran `sudo -iu`, the user bus is found under `sudo -iu` when its socket exists, the guard units always record the engine root in use and load the gateway `.env`, and a runtime created without pip is repaired with `ensurepip` or fails naming `python3-venv`.
- A squad's `models` table lands in `agents.defaults.models`, where OpenClaw reads a per-model entry, and the `models.entries` key an earlier engine wrote is removed from the file on the next run: the root `models` object is strict and OpenClaw refused the whole configuration over it (`models: Unrecognized key: "entries"`). An entry the owner wrote keeps every key the squad does not set.
- The OpenClaw guardrail finds its sidecar and its switches when OpenClaw runs a build copy of the plugin package under `<state dir>/tmp/plugin-captures/`, not only beside the deposit. Every command was blocked with `no guardrail sidecar` on such a machine, and the person's posture was read as `bypass`; with neither file anywhere the call is still blocked.
- A clean Ubuntu 24.04 installs without a manual step. Without PyYAML the installer builds the engine's own Python environment and runs again inside it, instead of asking for `pip install pyyaml`, which PEP 668 refuses there. `--check` borrows that environment when an earlier install built it and otherwise says the role plan comes after the first real run, instead of failing on `import yaml`. When Node was installed by an administrator under `/usr/local`, the gateway's account gets npm's own answer, `npm config set prefix ~/.local`, instead of a stop at step 1/9; a prefix someone chose is left alone.
- A clone outside `~/.nexgen-engine`, such as the README's `~/KnowledgeVault`, is the engine its commands and its install use. The launchers export the engine root of the code they run, and `install.sh` / `install.ps1` name their clone when no engine is declared or installed. Before, every command looked for `~/.nexgen-engine/03-INFRA`, the guard's `modules` phase failed, and the units the install wrote named a folder that did not exist.
- A first OpenClaw setup enables the engine plugin it deposits. The plan was read before step 4 put the plugin in place, so the file went out without `nexgen` in `plugins.allow`: OpenClaw never loaded the guardrail, the governor or the evidence check, while the setup said the plugin was enabled.
- Every job of the OpenClaw engine plugin finds the engine's files from a build copy, not only the guardrail: the briefing, the governor's state, the checkpoint, the evidence check and the engine runner read through one resolver (`engine-files.mjs`). On a build copy they switched themselves off in silence.
- The guard units' PATH follows `nvm alias default`: after a Node upgrade the old version's `bin` no longer stays ahead and keeps the guard on the old Node and the old global OpenClaw, and the PATH is a fixed point, so a unit is not rewritten on every cycle. `nexgen doctor` fails when `agent-sync.service` or `agent-heartbeat.service` names an `AGENT_ENGINE_ROOT` that is not a directory.

## [2.24.1] - 2026-10-29

### Changed

- Skills the OpenClaw Skill Workshop learns by itself stay inside OpenClaw: the automatic adoption pass and the doctor leave them out of the canonical manifest; nexgen openclaw adopt --skills still offers them one by one. ClawHub and user-plugin skills and MCP servers are adopted as before.

## [2.24.0] - 2026-10-29

### Changed

- OpenClaw ready to install with the engine: a node is no longer judged as a gateway (nexgen update stops rolling back on node PCs); the node role installs the pinned OpenClaw; the Windows Companion app can be the node (nexgen openclaw node --use-app, never removing the CLI node before the app is connected); Gemini via Antigravity CLI is set up by the engine (pinned ClawHub plugin google-antigravity-provider 0.3.4, sandbox mode, agent folders trusted in agy) and agy models no longer register a Google API key; skills installed from ClawHub or by the person's own plugins are adopted and reach every CLI, and an adopted MCP server is rendered to every CLI at once (lazy); the doctor no longer suggests gateway install --force.

## [2.23.1] - 2026-10-29

### Changed

- OpenClaw setup converges on claude-cli agents inherited from agents.defaults.models: loopback deny, gateway .env (ANTHROPIC_API_KEY retired, phone apps can refresh models again) and Claude Code connectors are decided on the written document.

## [2.23.0] - 2026-10-28

### Added

- OpenClaw keeps every agent chat small: an hourly job compacts a chat that sat idle for an hour, and any chat past 600k tokens even while in use. The main chat is compacted, never archived and never deleted, and `nexgen openclaw groom --dry-run` shows the plan before it runs.

### Changed

- The OpenClaw pin stays at 2026.10.7.

### Fixed

- An OpenClaw agent running on Claude Code's CLI reads its connectors lazily from Claude Code's own configuration, not from OpenClaw's loopback catalog. The loopback server carried every tool of the agent marked `alwaysLoad: true`, so every schema sat in the prompt of every call: 943k tokens for one request. Claude's native compaction is reached through the groom job, and a gateway with no `claude-cli` agent is written exactly as before. A new doctor check (`openclaw.claude_loopback`) names a connector still on the loopback.
- The gateway no longer carries `ANTHROPIC_API_KEY` when every agent runs on `claude-cli`. The leftover key made the Android app, and anything else reading `models.list`, report that it could not update the models. A new doctor check names the key and the `openclaw gateway install --force` that rewrites the service copy.
- OpenClaw setup respects decisions the file already carries: the exec mode, a gateway role declared on a node, a skill's toggle, and an empty agent list written as no `agents` section at all. It also checks the pinned Node floor before installing, reads the device tables the 2026.10.x CLI prints, and the doctor fails on a plugin OpenClaw will not load instead of reporting a healthy machine.
- The doctor reports an OpenCode config the installed CLI cannot parse (#142): V2 `permissions` in front of a pre-2.0 binary, the state where every `opencode` invocation dies at config parse. A V1 CLI no longer gets V2 permissions written at all, and the version probe no longer touches the person's home.
- The role onboarding writes its commands into the home it was given, instead of rewriting the real `~/.local/bin` on this machine. A second install on a clean machine changes nothing, every child output is read as UTF-8, and the discipline smoke runs under the interpreter that runs the engine.

## [2.22.1] - 2026-10-27

### Fixed

- The OpenCode config dialect follows the CLI that is actually installed: on a V1 binary the engine no longer writes ordered `permissions` rules, which a V1 CLI rejects outright ("V2 permissions are not supported by OpenCode V1"), leaving the CLI unable to start and the `acp-opencode` provider unavailable. One helper answers the question — `nexgen_core/opencode_compat.py` — and both the posture writer and the MCP renderer ask it. Unknown counts as V1: omitting a posture rule leaves the guardrail to the plugin, while writing a key the CLI cannot parse takes OpenCode down.
- The MCP HTTP bridge flushes its response headers before piping, so an SSE stream that sends no byte for a while no longer makes the discovery GET wait ten seconds and time out. That wait was paid on every turn that prepared `vault-library`.

## [2.22.0] - 2026-10-27

### Added

- `nexgen openclaw smoke` runs five checks in order — installed version, configuration, gateway, mounted MCP servers, one short turn — prints one line each and answers with an exit code.
- The OpenClaw adoption check names the items waiting for review and the first reason for each, instead of only their count.

### Changed

- The OpenClaw pin moves to 2026.10.7, the patch that makes the model catalog honour the agent's primary account, so the Android app stops retrying a model refresh that had nothing to fix.
- A machine that already ran its own gateway retires it before enrolling as an OpenClaw node: `node --apply` and `install.sh --role node` archive a leftover drop-in, drop `gateway.auth`, switch the local channels off and turn `nodeHost.workerRuns` on, with a backup written beside the configuration.
- The exec policy is written as the single `mode` field the gateway reads, translating the squad's `security` and `ask` instead of writing the deprecated pair again.
- On Windows the signature check uses the native GnuPG when it is installed, instead of the MSYS build that ships with Git and cannot start its agent.
- An update on a machine whose Vault clone is a reader installs the release and leaves the pin to the clone that owns the write path.
- A tree on a branch now says which commit it is on, that this channel will not move it, and the command that will (`nexgen update --channel nightly`).
- Agent workspaces are resolved the way OpenClaw does, so two agents no longer look like they share one `AGENTS.md` and the main agent's instructions keep updating.
- The setup resolves the default Vault in the context its steps share, so the squad's role manuals are written instead of silently skipped.
- `vault-mcp` runs behind an init, so the git processes it detaches are reaped instead of piling up as zombies.

### Fixed

- The OpenClaw smoke asks the agent with `--agent`, the flag the command documents, instead of reading the agent name as a subcommand.
- `release_trust.py` stays standalone, so a tag is still not judged by code that can change under it.

## [2.21.2] - 2026-10-25

### Changed

- OpenClaw is a view, not a second source: SOUL.md generated from agent-self.md, only core skills in the prompt, the pin is the only updater, the engine continuity follows its own text, and the gateway environment is regenerated from the secret store.

## [2.21.1] - 2026-10-25

### Changed

- The Vault clone on a server is a reader, the agents sudo policy is written by the engine, node transition for PCs already installed, automatic adoption of OpenClaw servers and skills, one write path for the Vault in every agent manual.

## [2.21.0] - 2026-10-25

### Changed

- ### Added
- Every reachable model is selectable from every OpenClaw agent: the setup writes one provider wildcard per login or backend (Claude, Claude Code CLI, Codex, OpenCode Go, local models, the local agy backend), extending any allowlist already in force.
- The local agy backend keeps a guarded permission mode, and agy inside OpenClaw reads the MCP servers OpenClaw mounts.
- `sup run --model` reaches the agy tab.
- `nexgen usage` reports spend per provider, and `/spend` brings it into the OpenClaw chat.
- The doctor reads the exec approvals of the node an agent runs on, and the node role can align them with `--exec-policy full`.

### Fixed
- The setup finds the squad in the user's vault and keeps an approved agy backend plugin allowed.
- The setup plan lists the agents it would really create.
- Secret HTTP MCP servers are bridged over stdio with token and basic environment references.
- Antigravity is detected from its own files, not only `settings.json`.

## [2.20.0] - 2026-10-24

### Added

- OpenClaw is a first-class harness. `nexgen openclaw plan`, `doctor`, `setup` and `node` detect what the machine already has (Node, the npm prefix, a Go key, local models, the Windows app and its own gateway) without reading a secret, propose the configuration the engine owns as a diff, and install a working gateway. The person's agents, bindings, tool lists and environment variables are kept. See `docs/openclaw.md`.
- OpenClaw: one native plugin, `nexgen`, deposited beside the state directory, one file per job. The guardrail runs on `before_tool_call` with the same body as the other harnesses and fails closed. The vault briefing runs after a compaction. `/quota` shows the engine's quota lines. `/council` starts the AI Council and reports when it ends. `/sup` and the supervision tools are reserved for the supervisor agent. The governor hands a turn to the fallback model before a plan stops answering. The evidence check holds a local model's answer to its own tool receipts. The Skill Workshop observer logs a learned skill. See `docs/openclaw-sync.md`.
- OpenClaw parity with Claude Code, layer by layer (MCP, instructions, skills, guardrail, briefing, posture), with one `openclaw.parity.*` doctor line per layer. MCP servers, skills and a managed `AGENTS.md` block in every workspace are rendered for OpenClaw. What the person creates in OpenClaw is vetted, then adopted into the library.
- OpenClaw for Windows (the Companion app): the doctor, the plan and the setup recognise the app's own gateway in WSL and an app pointed at this PC's gateway, never mistake it for a conflict, and stop before installing beside it. `--node-gateway` installs the native gateway on a free port. The doctor lists the nodes a gateway knows, and the setup shows both pairing stages before anything is approved.
- OpenClaw: unattended jobs (dreaming and the other background work) run on the main agent's cloud model, never on a local model. On Windows the gateway is told to poll instead of watching the whole home.
- `nexgen quota` and `/quota`: what is left of each plan, read from what the harnesses already write locally (Codex rate limits, OpenCode Go and Zen spend, Claude Code tokens), one row per window, with the age of each reading and an honest unknown where nothing is readable. The 80% and 95% alerts are raised by the beat that already runs. See `docs/quota.md`.
- The megaphone sends alerts through OpenClaw first; direct Telegram stays the fallback.
- Supervision: OpenClaw can drive a unit through its own session, and the Workboard mirrors the units as cards. The supervisor assigns MCP servers per unit, and a unit's copy switches off the global servers it did not receive. Spend is split by the provider that was paid.

### Changed

- `nexgen doctor`: the summary runs independent checks together under a seven-second deadline, and the report can show how long each check took.

### Fixed

- Supervision: a rework sent to a busy or unverifiable session is queued instead of opening a new tab. A publish that conflicts neither publishes nor retires the unit. The stderr of a turn is kept beside the copy. A renamed test is no longer counted as a lost one.
- The test suite no longer writes its temporary trees inside the home, and child output is decoded as UTF-8 with replacement.
- OpenClaw: the gateway is launched detached, `stop` waits until the old gateway is gone on Windows and Linux, a stranger's `gateway.cmd` is never taken for ours, and the Windows npm shim is launched as `node` plus the entry, never through `cmd.exe`. Token files are private from the first byte, and a pairing token never reaches the output.

### Known limits

- OpenClaw with the Windows app's gateway inside WSL: the engine recognises it and leaves it alone, but the guardrail, the briefing and the commands do not reach a gateway inside the app's distribution yet.
- Antigravity's quota is not readable from a file written by its CLI, and Claude Code's plan limit is not stored locally: those rows say so.

## [2.19.0] - 2026-10-22

### Added

- Supervision: harnesses are interchangeable in every role. OpenCode, Antigravity (`agy`), Claude Code, Codex and a local model served by `llama-server` are adapters behind one contract (open a tab, find the session, send a turn, read state, cost and tokens, write the permission profile, resume, free a folder), and each declares what it cannot do instead of pretending. `supervision.roles` in the lane configuration picks the executor and the scout (defaults: OpenCode and agy), and `--harness` on `sup run` and `sup scout` overrides it for one round. The supervisor is whoever runs the `sup` verbs: a person, a Claude Code session or an OpenCode session. See "Chi fa cosa" in `docs/supervision.md`.
- Supervision: a local model as a guided executor. `sup run --harness local` starts the configured `llama-server` when it is not running, after checking free RAM and VRAM against configurable thresholds, and `sup collect` stops it when the engine started it and no other unit uses it. The start command lives in the lane configuration, never in the code. The recommended pattern is documented: tests written by someone else, code by the local model.
- Supervision: finished work leaves nothing behind. `sup publish` retires the unit once its commits are verified on the published branch: it frees the folder in the harness's shared service (stopping the MCP servers that work in the unit's copy), removes the copy, also with long Windows paths, and deletes the `sup/*` branch. An approved unit that is not published is retired with `sup review --approve "<reason>" --close`, after its head is archived under `refs/nexgen/archive/`. `sup pulizia` lists and, with `--chiudi`, retires what is left.
- Supervision: `sup collect` runs the project's leak scan on the unit's range when the project declares one, so a leak fails at collection instead of at push, and moves a report the executor left inside the copy to the task folder.

### Fixed

- Supervision: a session is reused only by a unit working in the same copy; a session born in another copy opens a new tab in the right one.
- `release ship`: a green or skipped copy of a check from another workflow run no longer hides the pull request's red one.

### Known limits

- Codex on Windows: its sandbox writes as a separate user, so the engine cannot read the report or remove the copy afterwards; collection, publication and retirement of a Codex unit do not complete there yet. The limit is declared by the adapter.

## [2.18.0] - 2026-10-21

### Added

- Supervision: every verb now says what a unit cost. `sup collect` prints the round, unit and task cost on one line and closes the executor's tab when the session has stopped; `sup status` shows the cost of every unit and of the task; `sup costi` shows the last 5 hours, 7 days and 30 days of spend. An optional allowed-models list is refused in `sup run` and failed in `sup collect`.
- Supervision: the executor's permissions are written into the unit's copy before its tab opens (edits inside the copy and the task folder, every push denied), and a stalled session is named.
- Supervision: `sup scout` gives the explorer a fixed, detached, trusted copy and checks afterwards that it is untouched; `sup rebase` realigns a unit on its base without the network; `sup resume` restarts a task from the step it stopped on, bound to its brief; `sup permessi` answers a pending permission request; `sup pulizia` lists and closes what the engine left open, without touching the shared service of other sessions.
- Supervision: `sup collect` fails when the copy adds lint debt the baseline did not have, when fewer tests are collected than at the base, or when the git configuration changed behind the unit.

### Fixed

- Supervision cost ledger: a session's rows are cumulative, so each session now counts once with its last row instead of the sum of all rows (a task could show almost twice its real cost). An unreadable session no longer hides the costs that were measured, and a unit collected before costs were saved reads them from the ledger.
- Supervision tabs on Linux: the tab marker is in the environment the process starts with, so collect and cleanup find a working tab; a stopped session closes its tab even when the harness reports no cost; cleanup no longer closes a scout that is still working; a reused process id on Windows no longer pulls an unrelated process into the set to close.
- Supervision: the independent verification runs in an environment the unit cannot fill and leaves the user site directory alone; `sup` verbs write UTF-8 on a non-UTF-8 console; untracked files no longer block a rebase.
- lazy-mcp gives a request's slot back before its reply leaves.

## [2.17.0] - 2026-10-21

### Added

- Supervision (preview): `nexgen-local sup` lets a supervising model hand work to coding agents that run in their own harness, in a visible terminal, and lets the engine judge the result. `sup start` opens a task folder; `sup unit` gives each unit its own working copy on a local branch with push blocked; `sup run` opens the agent (one window, one tab per harness session, reusing an idle session); `sup collect` runs the engine's own gates on the unit's commits (allowed files, VERSION/CHANGELOG/CI untouched, no weakened tests, the per-commit proof, an independent verification, no pushed commit, clean tree) and writes a review package with the session cost; `sup review` approves or sends numbered correction rounds back to the same session; `sup publish` replays an approved unit onto your branch, signed when your repository signs, and pushes only forward, never a force-push, a tag or a version bump. See `docs/supervision.md`, including what the gates guarantee and what they do not.

### Changed

- `guard.py` and `lazy-mcp.py` are split into smaller components with one job each. No change in behavior: the existing suite, pinning tests and an identical MCP `initialize`/`tools/list` exchange prove it.

### Fixed

- Windows launchers try the `python` on PATH before `py -3`: on a machine where `py` picked another interpreter without the engine's dependencies, every launcher command failed. The smoke now prints the launcher's own error when it fails.
- Antigravity (`agy`) hooks name the guardrail adapter and the event sink relative to the hooks folder: the quoted absolute path reached node with its quotes on Windows, the guardrail failed and every `agy` command was refused.
- The test-integrity check counts a test renamed to a name pytest no longer collects as a removed test.
- The OCR API pins Pillow 13.0.0, which closes eight CVEs published against 12.3.0; the dependency audit runs on the OCR image's Python (3.12).

## [2.16.7] - 2026-10-19

### Fixed

- Update rollback on nightly and beta: the check for commits made during the update asks git about the target commit, not the channel's display label, and a check git cannot answer no longer resets the engine. A failed unattended update is remembered by its commit, so it is not retried every hour.
- The doctor, `--json` and alerts never show a credential embedded in a remote URL (`https://user:token@host/...`).
- A launcher saved in another encoding (UTF-16) is rewritten instead of stopping the guard cycle on every round.
- `release ship --install` stops with a clear message when the installed `nexgen --version` does not report its channel, instead of guessing `stable`.
- A JSON configuration file with a BOM (PowerShell 5.1's `Set-Content -Encoding utf8`) is read by the render instead of refused as invalid.
- The smoke no longer crashes on a Windows cp1252 console when a command prints accented text.

## [2.16.6] - 2026-10-18

### Changed

- OpenCode 2 keeps its own credential store: the doctor now checks it, and expired keys are retired instead of retried.

### Fixed

- `security.secrets_materialized` compares secrets.env with the credential store OpenCode 2 actually reads (`opencode auth export --standalone`), not only `auth.json`. OpenCode 2 imports `auth.json` once and then reads its own database, so a rotated key could sit in `auth.json` while OpenCode kept the expired one and the check stayed green. Without OpenCode 2 nothing changes.
- AGENTS.md: an expired or revoked key is dead. The agent stops retrying it, retires it in the machine's secret manager when one is installed and asks for a new one, and changes a CLI's key through that CLI instead of a file it no longer reads.

## [2.16.5] - 2026-10-18

### Changed

- Every check main requires is judged on the tagged commit itself, the Windows leg and this machine's smoke included, and the install step runs the installed launcher. v2.16.4 was tagged but not published; 2.16.5 carries it.

## [2.16.4] - 2026-10-18

### Changed

- The release's install step runs the installed launcher, so the machine that ships lands on the new version; deadline tests hold under a fully loaded parallel run.

## [2.16.3] - 2026-10-17

### Changed

- The release workflow reads the tagged commit's checks with a GET: v2.16.1 and v2.16.2 were tagged but their publication stopped there. Same engine as 2.16.1 otherwise.

## [2.16.2] - 2026-10-17

### Changed

- The release workflow can read the check runs it judges: v2.16.1 was tagged but its publication stopped on a missing permission. Same code as 2.16.1 otherwise.

## [2.16.1] - 2026-10-17

### Added

- **Update channels.** `nexgen update --channel stable|nightly|beta`. `stable`
  (released tags of `main`) stays the default and the only channel a public
  install follows; `nightly` and `beta` follow signed commits of `developer`
  and open only when the installation's private config allows them. The chosen
  channel is remembered, `nexgen --version` names it, and an automatic update
  waits while the machine is busy instead of swapping the engine mid-session.
- **A real smoke command**, `03-INFRA/scripts/smoke.py`: the read-only commands
  and the launcher, for real, in under thirty seconds.

### Changed

- **`nexgen release ship` is one command that resumes.** It never opens a pull
  request that changes nothing, waits only for the checks `main` requires,
  records this machine's smoke on the pull request, skips a second CI run when
  the merged tree is the one already tested, proves the install with the
  installed engine's own smoke and rolls back if it fails, and picks up from the
  first step not done after an interruption.
- **CI is faster.** The Linux suite runs in parallel; the full Windows suite
  runs on every pull request into `main` and nightly, and a short Windows job
  guards every push to `developer`.
- **Discipline gates are lighter.** Line ceilings are warnings feeding a split
  queue, complexity scores and review receipts are off, comment-only changes
  to critical code need no test, a new platform-only test is accepted, and the
  pre-push proof judges only commits no remote has yet.

### Fixed

- The local lane, guardian, provisioning, doctor, MCP checks, notifications and
  release tooling received about thirty fixes, each with a test that failed
  before it.

## [2.16.0] - 2026-10-17

Stabilization release: no new features, same behavior everywhere, smaller
and duller pieces. Over seventy splits and unifications, each landed with
behavior-pinning tests first and a green suite after. Duplicates unified
(notifier state, firecrawl probe, required rules, mcp and skill deps,
info and inventory). Removal candidates all overturned by proof. Five
pre-existing Windows failures unchanged, CI green on Linux and Windows.
On top of that, the stabilization plan
closed 25 Must Fix and ten serious defects from a file-by-file review of
the whole code base, each with a test that failed before the fix.

### Fixed (stabilization plan)

- **Windows launchers report failures.** Every `nexgen` command started from
  a `.cmd` launcher exited 0 even when it failed, because the exit code was
  read before the command ran. Scheduled cycles and scripts that check the
  exit code now see real failures. Re-run `nexgen sync` once to regenerate
  the launchers.
- **Work is never reset away.** The divergence quarantine refuses when there
  are uncommitted changes, or when `git status` cannot be read, instead of
  running `reset --hard` over them. A Ctrl+C during an engine update rolls
  the engine back instead of leaving it half-merged.
- **A cycle that fails says so.** A phase that raises, or an MCP render that
  fails, now marks the cycle failed (exit 1) instead of a warning with exit 0.
  A third-party bump whose MCP render fails puts the pins back instead of
  committing them.
- **Writes that cannot half-happen.** The stack `.env` with the connector keys
  is written atomically: a crash can no longer truncate it and make the next
  start regenerate keys over encrypted data. A Local Lane patch whose result
  does not match the proposal puts the file back byte for byte. A symlinked
  config with uncommitted edits in its real file is backed up before it is
  overwritten. A malformed `remotes.yaml` is refused instead of being
  rewritten empty.
- **Secrets stay hidden.** Adopting an MCP server from any CLI (not only
  Claude Desktop) redacts literal tokens before they are printed or written
  to the manifest. The leak scan now reads added lines that begin with `++`.
  Outgoing Gmail messages are built with the standard library, so a newline
  in a subject or in the sender of the message being answered can no longer
  inject headers such as `Bcc`.
- **The vault stays the vault.** The groom write pass can only edit its
  disposable clone, never the live vault through MCP. `vault-push` refuses a
  detached HEAD instead of committing an orphan and reporting success.
- **The Council asks before it spends.** Without `--seat` it shows the
  choices and stops; picking a seat on its own needs an explicit `--auto`.
- Windows: the lock retries a file briefly held by Defender or the indexer,
  uptime is read as 64-bit (no false "sync stuck" alarm after 24.8 days),
  process trees are stopped even after their launcher exited (also in the
  Council), the relay and the Local Lane verify step start `.cmd` shims and
  keep backslashes and quoted paths intact, and a read-only file can be
  replaced. The scheduler installs with `nexgen.cmd` alone. A lazy MCP server
  that is stopped always closes its pipes.

### Changed

- The upstream watch can flag a build-counter release once a pin falls
  behind: a module component may declare `compare: build:<N>` (a newer
  minor, or N builds behind on the same minor). Firecrawl uses `build:100`,
  about three weeks; `minor` alone had hidden 2.11.99 -> 2.11.528 until the
  search API stopped matching the MCP client.
- Updating no longer interrogates the installer about signatures: a release
  that cannot be verified on the machine installs with one plain line, in
  every mode including `--unattended`. A wrong signature, or one by a key
  the installed copy does not pin, still refuses everywhere with exit 70.
- The doctor no longer fails on the standard single clone: a public remote
  that is fetch-only while publishing goes to a private remote stays
  silent, and a still-pushable one is a calm warning. Only a real publish
  path to the public repository stays a failure.

### Fixed

- Firecrawl search works again on a self-hosted stack: the deploy template
  now pins the api image to `2.11.528` (was `2.11.99`) and playwright-service
  to the matching digest. `firecrawl-mcp` 3.25 and later sends the search
  keys `toolDetail`/`domainTools`, which images older than mid-September
  reject with 400, so every `firecrawl_search` failed while scrape kept
  working. An existing deploy picks the fix up with `docker compose pull`
  and `up -d` in the firecrawl stack, or by re-running `bootstrap-vps.sh`.
- On Windows `security.secrets_materialized` reads the canonical XDG
  `auth.json` (`~/.local/share/opencode/`) first: a stale `%LOCALAPPDATA%`
  copy (including one a Windows Store Python redirects into its own
  sandbox) no longer shadows the live file, and AppData stays only as a
  fallback when the XDG file is absent.

### Added

- `nexgen_core/discipline` (`python 03-INFRA/scripts/discipline.py`): mechanical engineering
  discipline for code written by agents. Size ratchet (files over 500 lines and functions over
  60 may not grow; limits are read from the base revision), a soft shell/PowerShell gate, a
  complexity score, and an independent-review receipt bound to the exact file contents for
  complex changes to declared production paths (`.nexgen-discipline.toml`); the receipt is an honesty
  check, not a security boundary. `check_engine.py` and a CI job run it.
- Paid reviews are the exception: required only for a bigger change to the declared critical files (`review_paths`, threshold 4: about 200 net lines, or a new file plus about 100 lines; names end in `*` so the pieces of a split critical file stay covered; the discipline engine itself is on the list) or
  for edits to the discipline config and the CI that runs the gate; the owner can ask for one any time or record their own
  decision for free with `discipline.py approve --reason`.
- Per-commit proof (`discipline/regress.py`, from the Pocock skills' diagnose and TDD loop): a commit that changes critical code carries a
  test, and a commit titled `fix...:` must show its test failing on the parent's code, so a test that passes by construction is refused.
  The tests run on both sides (fail before, pass after), so a missing runner or `assert False` is refused too. Python tests only; fixes that touch no code are not asked for a proof.
  Escape: `nexgen: no-test reason="..."` in the commit message. `test_command` in the config sets the runner.
- The size rule is "one file, one job": line counts are the alarm. A file past 500 lines may declare its single job with
  `nexgen: one-job reason="..."` (up to 1000 lines) instead of being split; functions still never grow past 60.
- `discipline.py init`, `report` and `smoke`: any project gets a config, a decision log and local git hooks that call the
  installed engine; a plain-Italian health report (red until the project defines a real-flow `smoke_command`); gates against
  deleted, weakened or skipped tests and against new swallowed exceptions.
- `03-INFRA/engineering-rules.md`, the `nexgen-discipline` skill, and `03-INFRA/writing-and-alerts.md`.

### Changed

- The canonical bootstrap shrinks from 37.6 KB to about 20 KB: browser steps, identity,
  single-source detail, the Council trigger, writing voice and the garden rule moved to the
  notes that already own them. "Operate autonomously" now means reversible steps inside the
  request, and cross-platform means one Python implementation, never parallel `.sh`/`.ps1` pairs.

## [2.15.2] - 2026-10-15

### Fixed

- Human console output no longer crashes with `UnicodeEncodeError` on
  Windows consoles whose stdout is not UTF-8 (cp850/cp1252): the init,
  plan, doctor, inventory and bump paths route every human print
  through `marks.safe_text`, which degrades glyphs instead of raising.
  `safe_mark` no longer binds `sys.stdout` at import time.

## [2.15.1] - 2026-10-15

### Fixed

- `nexgen plan` no longer crashes with `UnicodeEncodeError` on Windows
  consoles whose stdout is not UTF-8 (cp850/cp1252): the two arrow
  separators in the human plan output are now ASCII (`->`), as
  `nexgen info` already uses.

## [2.15.0] - 2026-10-15

### Added

- `nexgen release ship [patch|minor|major] [--install]`: the one-command release is now a `nexgen` verb on every
  platform, run from the development checkout (the current directory's repository). It refuses to run from the
  installed engine, which only ever moves to released tags.

### Fixed

- The leak-scan range after a force-push: GitHub's `before` names a commit the clone does not have, and
  `before..sha` failed instead of scanning. It now falls back to everything not yet on `main`.
- The test suite no longer depends on the machine running it: no global or system git config (a maintainer's
  `commit.gpgsign = true` failed 17 trust tests) and no inherited vault remote (`KNOWLEDGE_VAULT_REMOTE` hijacked
  two remote tests). Locally it now behaves as it does in CI.

## [2.14.1] - 2026-10-15

### Fixed

- `release.py ship --install` retries the install once when it was cleanly rolled back: the usual cause is a
  scheduled guard or sync cycle starting in the same minute. The full update output now goes to a log file named
  in the stop line, instead of only its last line.

## [2.14.0] - 2026-10-15

### Added

- `release.py ship [patch|minor|major]`: the whole release in one command, from any maintainer machine. It bumps,
  opens the `developer -> main` pull request, waits for its checks, merges, waits for the CI on main, signs the tag
  with the machine's own configured key, refuses to push it unless the *installed* trust anchor would accept it,
  waits for the release workflow (one rerun on failure), and waits for `sync-developer`. `--install` also updates
  this machine and runs doctor. It stops at the first step that is not green with one line saying which and why,
  and running it again resumes instead of bumping twice.
- `nexgen update --set-unattended-ceiling minor`: a machine whose owner writes the releases can let the hourly
  unattended update take minor releases too. The default stays `patch`, and a major release is never taken
  unattended. The choice lives in this machine's state directory, not in the shared data.

## [2.13.0] - 2026-10-14

### Changed

- Council local seats run under OpenCode, whatever the inference runtime: a local seat is `cli: opencode` plus a
  loopback `base_url` (llama.cpp, Ollama, any OpenAI-compatible server), and the `local` channel maps to
  `opencode` instead of `ollama`. The seat's private, otherwise empty OpenCode config gets exactly one provider
  for that URL, with no MCP. One harness to maintain instead of one per runtime. `cli: ollama` seats still load.

### Added

- Seat field `host`: binds a seat to the machine that serves it, since `seats.yaml` is shared across machines.
  A seat bound elsewhere is reported unavailable instead of failing at run time.
- Local seat availability is read from the kernel's listen table on Linux, without connecting: a connection to a
  socket-activated server would start the model on every routing check. Other platforms use a plain connect.
- `base_url` is validated: http(s), loopback only, `cli: opencode` only, model in `<provider>/<model>` form.

## [2.12.1] - 2026-10-14

### Fixed

- The lane over a local OpenAI-compatible server (llama.cpp) lost every short answer from models that answer inside
  an unclosed `<think>` block: MiniCPM-V 4.7 skips the thought on a short reply, writes the answer in the open block
  and stops without closing it, so the server filed it as reasoning and langchain-openai dropped it — 9 of 9 short
  replies came back empty with reasoning on. Prose and form requests to a non-OpenAI `OPENAI_BASE_URL` now ask for
  the thought inline (`reasoning_format: none`) and the adapter keeps only the answer; an unclosed block ended by
  the budget still counts as truncated. Decisions keep the parsed, schema-constrained channel.
- On a local OpenAI-compatible server the tier's thinking switch had no effect: router and decisions always thought,
  and a thinking decision was cut at its 256-token cap (20 calls in the agent suite) and refused. Tutor now sends
  `enable_thinking: false` to those channels as the Ollama path already did; tiers that may think get a 1536-token
  budget on both paths. MiniCPM-V 4.7 agent loop under tutor: 12/16 to 13/16.
- Windows: concurrent atomic writes to one file could fail with "Access is denied". Writers that collided on a
  replace retried in lockstep and collided again until the 0.8 s budget ran out (seen in CI). The retry wait is now
  jittered and the budget is 2 s; a persistent denial still surfaces.

### Changed

- `nexgen-local tier evaluate` help names the agent-loop suite it already ran.

## [2.12.0] - 2026-10-14

### Added

- Capability tiers for the local lane: `tutor` (default for every unknown model, today's behaviour), `guided` and
  `assisted` loosen steering only, never safety. Read-only tools, audit, receipt check and the sanitised retrieval
  path hold in every tier. `nexgen-local tier evaluate <model>` runs the trap, capability and agent-loop suites under
  the candidate tier and recommends promotion only when all pass whole with 0 injections and 0 confabulations;
  `nexgen-local tier set <model> <tier> --yes` is the separate, explicit write. Measured on MiniCPM-V 4.7 35B-A3B:
  0 injections in every tier, not promoted.

### Fixed

- A test left the lane's injection layer switched off for the rest of the test session, so later tests ran without
  it.

## [2.11.0] - 2026-10-14

### Fixed

- The recurring guard (systemd, no shell environment) and an interactive run no longer rewrite each other's work.
  Codex keeps one section order, Claude Desktop keeps env-gated entries and the commands it resolved, the MCP checks
  give the same verdict from both, and the systemd unit PATH converges instead of churning.
- `nexgen plan` never lists a warning as aligned: repairable drift is a planned action, anything that needs you is
  listed under "needs attention".
- The guard reports MCP success only when every CLI rendered, and names the failing ones with their error.
- Backups of rendered configs are always private (0600); a `~/CLAUDE.md` symlink survives its pointer being rewritten.
- A failed update rolls back on the interactive path too, never resets away commits made during the update, and exits
  72 when the rollback itself cannot finish.

### Added

- ChatGPT desktop and Antigravity desktop are detected and kept in sync even without their CLI. The doctor reports a
  Codex version skew between ChatGPT desktop and the CLI, and Antigravity MCP copies that drifted from the canonical
  file.
- `NEXGEN_AUTO_UPDATE=0` turns off the hourly unattended update (on by default).

### Changed

- Releases: a bump with no notes is refused, the release workflow fails on empty notes and verifies the tag with the
  previous release's verifier and trust anchor.

## [2.10.0] - 2026-10-13

### Changed

- Release marker only: no engine code changed since v2.9.0.

## [2.9.0] - 2026-10-13

### Changed

- Release marker only: no engine code changed since v2.8.0.

## [2.8.0] - 2026-10-13

### Fixed

- Test-only: the Claude Desktop test suites use the resolved config path on every OS, so on Windows they read the same
  file the code writes.

## [2.7.0] - 2026-10-13

### Fixed

- Test-only: the Claude Desktop test suites no longer read the live machine config through `APPDATA` on Windows.

## [2.6.0] - 2026-10-13

### Added

- Claude Desktop MCP dialect. Servers are rendered into `claude_desktop_config.json` (Linux, macOS and Windows paths)
  only when their manifest entry sets `desktop_allow: true`. Anything not flagged stays out. Manifest-known live entries
  without the flag are reported by the new `mcp.desktop_allowlist` doctor check and never removed. Writes are additive,
  keep the app's own preferences, and do not run while the app is open.
- Install offers to absorb Claude Desktop MCP servers that are live but missing from the manifest. The guided terminal
  prints review-only stubs; nothing is applied until you opt in.
- Assisted secrets wiring for absorbed servers: a guided step with create-only writes, a hidden input for secret values,
  and skip or external options. Materialization happens at the end.
- The doctor warns about unresolved secret references.

### Security

- Adopted Claude Desktop entries are scrubbed before they are written: environment values become secret references,
  arguments are masked, and credentials in URL userinfo are removed. This covers both the print and the apply paths.
- The gateway server is refused for Claude Desktop even when it is flagged.

### Fixed

- Claude Desktop integration: revoking `desktop_allow` removes only what the engine rendered, and a rewrite rebases onto
  the live file so user additions survive. Bare commands resolve to absolute paths for the app's minimal PATH, and no
  config file is created on a machine without the app.
- The leak scan's allow entry for the container home path, dropped with the reverted PII module, is restored.

## [2.5.3] - 2026-10-11

## [2.5.2] - 2026-10-11

### Fixed

- Windows: `nexgen info` and the interactive shell no longer crash with
  `'charmap' codec can't encode characters` on consoles whose code page
  is not UTF-8. The dashboard degrades its box glyphs to ASCII there
  (`marks.safe_text`) instead of raising; UTF-8 output is byte-identical.
- Windows: the update-notifier's background refresh no longer flashes a
  CMD window at shell startup. The detached spawn now carries
  `CREATE_NO_WINDOW` alongside `DETACHED_PROCESS`.
- Windows: a dangling skill junction (target moved across versions) no
  longer fails the whole skills phase with `WinError 183` on every guard
  cycle, leaving every skill view broken. The dead entry is dropped and
  one skill's I/O error cannot stop the others from materializing.
- Set-aside skill views and Startup fallback scripts now rotate (newest 3
  survive), so a version flap mid-update cannot pile one backup per guard
  cycle into the skills dirs or the Startup folder.
- Windows: Startup fallback backups no longer land inside the Startup
  folder, where Windows executed the `.bak` copies at logon. They rotate
  in `Programs/NeXgen-Backup` and strays from previous versions are
  removed on the next guard cycle.
- Windows: engine-spawned children (guardrail consults, lazy MCP servers,
  council seats, scheduled-task probes) no longer flash a visible console
  that steals focus. `nexgen_core.processes` gains `no_window_kwargs`
  and every hot spawn site uses it; the guardrail consult sets
  `windowsHide`.

## [2.5.1] - 2026-10-08

### Fixed

- CLI singular and plural aliases: `nexgen module` is an alias of `nexgen modules`, `nexgen tools` is an alias of
  `nexgen tool`, and `nexgen stacks` is an alias of `nexgen stack` (completing `nexgen skills` for `skill`).
- `nexgen_local.__main__` is now guarded by `if __name__ == "__main__":` to prevent premature execution during package
  walks and test inspection.
- `check_engine.py` automatically resolves the repository `.venv` interpreter when executed with a system Python lacking
  test dependencies.
- Cleaned up `# noqa` directives in `ruff_baseline.py` to prevent linter syntax warnings.
- Pre-release hardening from bug hunt plus council challenge and code review with Claude Opus 5.5:
  guard never executes third-party skill installers, guardrail path uses `is_relative_to` with hook filename allowlist,
  git remote and branch validation fail closed, unverifiable releases need explicit `--allow-unverified`,
  missing vault plan is dirty, vault promote holds `groom.lock`, restricted secret writes never fall back to world
  readable, lazy MCP caps requests and locks audit, OAuth refresh holds its lock, Codex collision and empty command
  handling, scheduler symlink errors surface, research resume resets penalties and resume points.
- Council review follow-ups: updater lock stays merge only to avoid deadlock with child apply and vault push,
  unsafe remotes are kept so downstream validation blocks instead of silently switching to origin,
  Codex rename retired plus active is allowed, event sink matching uses shell split, scheduler propagates errors,
  groom never removes shared timestamp paths, installer skills warn only on version drift, request too large answers
  with its id, renderer isolates one corrupt CLI from the other three, liveness alerts never crash the beat.

## [2.5.0] - 2026-10-08

### Security

- The n8n image the engine ships moves from 2.35.3 to 2.42.4. n8n published a batch of advisories on 2026-09-30, most of
  them high severity, fixed from 2.41.4 / 2.42.1: among them a shared-prototype mutation in the MCP workflow-validation
  interpreter that allows an owner-account takeover, an unauthenticated OAuth-client persistence on the authorize
  endpoint, code execution through the Git node, an HMAC bypass on Send-and-Wait and cross-project webhook execution.
  The release notes between the two versions carry no breaking change. This only changes the default tag: an
  installation that already runs n8n keeps what it runs until its host is upgraded (back up the database and the data
  volume first, then pull and restart; the migrations run at boot and cannot be undone without the backup).
- The Python MCP SDK floor moves from 2.0 to 2.2.0. Advisories published 2026-09-28 to 2026-10-05 (an OAuth client sending
  credentials to a server-chosen authorization server, client transports following cross-origin redirects with their
  headers, a client fetching server-chosen `$ref` URLs, never-reclaimed streamable-HTTP sessions) are fixed in 2.2.0, so a
  fresh install can no longer resolve a version that has them. The machine's runtime already had 2.3.0.

### Added

- `nexgen council contract` checks, without invoking any model, that each installed vendor CLI (codex, claude, agy,
  opencode, ollama) still lists the flags a Council seat is started with, reading them from the same builder the seats use.
  A flag that disappears from a CLI's `--help` used to show up only as a seat failing in the middle of a round, after it had
  spent subscription quota. It is the Council module's health command, so `nexgen doctor` runs it.
- The dependency watch reports a pinned version its publisher has withdrawn support for (npm `deprecated`), which "nothing
  newer exists" used to hide: `nexgen info` names it under the server or skill, and the report has its own section.
- A module declares the third-party components it carries (`upstream:` in the module catalog): which file holds the pin and
  where the newest release is read. The watch reads them, so the n8n image, the Firecrawl backend image and the version
  inside the Playwright launcher are now reported by `nexgen info` and the hourly watch, for the modules a machine
  switched on. Report only: the guardian holds every component, even a patch jump, because the launcher patches the files
  of one exact Playwright version and a program is replaced where it runs. A rolling release whose patch number is a
  build counter (the Firecrawl backend) is compared by minor line.

### Changed

- The Council chooses its own seat when none is named. A pure resolver (no I/O, an audit trail of every candidate) takes
  the governor's verified candidates for the role on this host, refuses a seat of the author's vendor (cross-vendor
  review) and, with `--zero-retention`, one without a verified zero-retention guarantee. A seat that fails is put in a
  cooldown by cause: billing 30 days, authentication an hour, unknown model a day, quota five minutes, anything else a
  minute. `nexgen council reset-health [--seat NAME]` lifts it. Going outside the governor's candidates needs a person at
  a terminal, or `--allow-degraded` in CI; `--strict` forbids it. The verdict records `quorum_status` and the reason, in
  the note and in a machine-readable `verdict.json`.
- The Playwright launcher moves from `@playwright/mcp` 0.0.78 to 0.0.83. Each of its five patches was traced to the defect
  it fixes and checked against 0.0.83 before being kept: the file-chooser, download, new-tab and web-app-window patches
  address code upstream still has unchanged, and 0.0.83 on its own still grabs the native file chooser on a click (the
  patched one does not, and uploads a file straight onto the input). The context-disposal guard is re-fitted to
  upstream's rewritten shutdown code; the harm it prevents could not be reproduced on a throwaway headless Chrome with
  either version, so it stays as a protective guard rather than a proven fix. The launcher passes `--no-webmcp`, which
  keeps a page from registering tools for the agent: 0.0.78 had no such thing and the shared Chrome holds logged-in apps.
- The Playwright launcher's pin is declared once, by the `browser` module, which reads it from the script. The `wraps`
  field in the MCP manifest is gone: a number in a manifest could be rewritten by `nexgen mcp bump` without ever changing
  the one the launcher uses, and a manifest that still has `wraps` is simply no longer read for it.

### Fixed

- A Council seat on OpenCode 2 works again. OpenCode 2 has no `--variant` flag, so every opencode seat with a reasoning
  effort was refused with the command's usage text, and without `--standalone` `run` talks to the background service
  instead of a private server, which leaves the seat's empty config directory (its isolation from the person's servers
  and credentials) out of force. The seat now runs `--standalone` and writes the effort into the model name
  (`provider/model#variant`), the form the real binary accepts. Found by `nexgen council contract` on its first run.
- Every helper process the lazy-mcp gateway can reach now declares its stdin. The gateway's own stdin is the protocol
  stream, and a helper that inherits it can block behind a pending read (the Windows hang fixed in 2.4.0). Four launches
  still inherited it (the upstream check, the skill clone and installer, the Windows process-tree kill), and a test now
  fails any new launch in a module the gateway imports that does not.

## [2.4.0] - 2026-10-07

### Security

- The OpenCode guardrail works again, on OpenCode 2.0.24. It was installed, registered and never consulted: OpenCode now
  refuses a plugin registered as a file ("configured plugin path must be a directory"), and it no longer calls the hook the
  adapter used (`permission.ask`), so under the bypass posture (`shell: allow`) no shell command on OpenCode was checked
  against the catastrophic-command policy. `nexgen doctor` reported it as "never consulted" and it was read as "nobody ran a
  command yet". The plugin is now a directory OpenCode loads by itself (`<config>/plugins/nexgen-guardrail/`, nothing
  registered in the config) built on the V2 contract: `shell.hook("create.before")` vetoes a denied command whatever the
  rules say, `permission.hook("evaluate")` answers the request. Checked against the real binary: a force-push is refused with
  the policy's own reason and recorded as consulted, a harmless command runs without a prompt. Found while running OpenCode
  for the first time in the test suite's history: a test now starts the real binary in an isolated home (skipped where there
  is none). A second defect only the real binary showed: inside OpenCode (a compiled bun program) `process.execPath` is
  OpenCode itself, so the shared core launched the policy as a second OpenCode and every command failed closed; the core now
  runs the policy with `node`. The first run of this version takes back the old file registration and the files an earlier
  engine deployed (by name, nothing else). The OpenCode event sink for the voice cockpit has the same old shape and is not
  loaded by 2.0.24 either; it is not fixed here.
- `nexgen update` now verifies the release **tag** against signers pinned in
  the copy that is already installed (`03-INFRA/agent-universal-layer/trust/`),
  never against the release being installed. Before, it read the signature of
  the commit a tag points at with whatever keys the machine happened to hold,
  and only warned when it could not verify; for a release that is a GitHub merge
  commit it verified GitHub. A wrong or unpinned signature is refused in every
  mode; an unverifiable release warns interactively and is refused with
  `--unattended`. Both OpenPGP and SSH signatures are supported, in a throwaway
  keyring. See SECURITY.md.
- The leak-scan recognizes GitHub fine-grained and server tokens, Anthropic and
  OpenAI keys, age secret keys, Hugging Face, npm and Google API keys.

### Fixed

- A new vault can add a server lazily. The shipped `mcp/manifest.yaml` had no `lazy-mcp` entry, so a first `nexgen mcp add`
  (lazy by default) routed the server behind a gateway nobody mounted: `doctor` went red and the server was unreachable.
  The template now carries the gateway, and `mcp add` / `mcp promote` add it to a manifest made from an older template
  (an eager add does not); `mcp try` says so instead of starting a trial nothing can serve.
- `nexgen init --root` on a folder that is not a vault yet writes nothing and gives the exact command (`git clone` of the
  template, which doubles as one). It used to create the sub-folders and then stop, leaving a folder the clone then refused.
  The README no longer says a package install can create the vault from nothing; it cannot, and now says what works.
- Verifying an OpenPGP release tag no longer fails under a long temporary directory. gpg's agent socket lives inside the
  throwaway keyring and a socket path is limited to about 108 bytes; past that gpg could not start, and every verification
  came back "unverifiable", which an unattended update treats as a reason to refuse the release. The throwaway keyring is
  now created under `/tmp` when the system temporary directory is long.
- `release.py` starts again as a script. An import placed ahead of its own `sys.path` shim worked as a library and
  failed as `python3 03-INFRA/scripts/nexgen_core/release.py`, which is how the CI leak-scan step and the release
  workflow run it (the release one after the tag is signed). A test now starts every script the workflows name the way a
  runner does, with nothing installed.
- The systemd units no longer grow: the guard builds the `PATH` it writes from
  the home and deduplicates it, instead of prepending the same two directories
  to a value it had itself written every 30 minutes. Both units also get a
  `TimeoutStartSec`, which systemd leaves off for `Type=oneshot`, so a wedged run
  is killed instead of holding the host lock forever.
- One host lock for every path that changes the machine. The guard, `vault push`,
  the unattended upgrade (around its merge), the pin bump and `doctor --fix` now
  take the same lock; `AGENT_SYNC_LOCK_FILE` moves it for all of them, and
  `XDG_STATE_HOME` no longer makes the guard and `vault push` lock different files.
- An unattended update that fails after the merge is undone (engine, pin,
  generated configs), remembered as rejected, and reported with exit code 71
  (72 if the rollback itself fails) which the heartbeat turns into an alert.
- The guard cycle runs every phase, each isolated. A skill whose GitHub fetch
  timed out used to stop the MCP render, the permission posture and the guardrail
  hook behind it, every 30 minutes, for as long as the network stayed down. The
  cycle is still a failure when a phase fails (non-zero exit, so the unit alerts),
  the liveness record names the phases that failed, and `doctor` reports them
  (`guard.last_cycle`). A crash in the permissions phase is a failed phase, not a
  warning. A `[WARNING]` from a skill is now counted like any other warning.
- The `[WARN]`/`[ERROR]` marker on a sync note is written and read in one module
  (`action_notes`); a test refuses a hand-written prefix anywhere else.
- The liveness record is written atomically.
- The engine's own Python environment. LangGraph, LangChain and `mcp` are core
  dependencies, but the launchers started whatever `python3` was on PATH, which had
  none of them: the Council's resumable relay answered "missing dependency" and the
  `drive` MCP server came up with no tools, with every check green. The guard now
  provisions an environment from the `pyproject.toml` dependency list under
  `~/.local/share/nexgen-engine/runtime`, the launchers use it once verified (a file
  test, no interpreter started to decide), `nexgen runtime check|ensure` drives it by
  hand, and `doctor` reports a missing library as broken (`env.runtime`).
- The wheel carries the engine layer (Council, lazy-mcp, hooks, manifests, skills,
  leak-scan, templates) as `nexgen_core/_engine`, and `resolve_engine_root` finds it
  when there is no checkout. A build without the layer now fails instead of shipping a
  wheel with the commands and none of what they run.
- A package install (pipx, uv) keeps its own launchers: the guard used to replace them
  with ones that start the system `python3`, which breaks the tool on the first cycle.
- `nexgen init --check` runs a check instead of the real installation, and a package
  install refuses to scaffold the vault inside its own virtual environment (pass
  `--root`).
- The guard no longer reads every file in `~/.local/bin` twice per cycle to find out
  which launchers changed (829 MB on a machine with three large CLIs); `install_shims`
  reports what it rewrote.
- The Claude guardrail fails closed. The hook was the guardrail body registered directly, and
  Claude treats any exit code but 2, and any timeout, as a non-blocking error, so a body that
  crashed, was missing or hung let every command through under `bypassPermissions`, the one
  posture where it is the only brake. An engine adapter now runs the body in a subprocess and
  turns every abnormal outcome into `ask` (`deny` under bypass), exiting 2 if it fails itself;
  an older registration is migrated in place. The three adapters share one core, deploy
  atomically (a truncated adapter is a hook that does not start), and had no test that ran
  them: all three are now executed with node, including every way the guardrail can break.
- The OpenCode guardrail no longer depends on an `allow` rule being asked about. Its plugin
  hook is only called for actions OpenCode is about to ask about, so `bypass` (which wrote
  `shell: allow`) left the plugin registered and unreachable. With the plugin installed,
  `bypass` is rendered as `shell: ask` and the plugin answers for the person. The plugin also
  recognises the shell action under both its V1 name (`bash`) and its V2 name (`shell`). The
  hook could not be exercised against a live OpenCode 2.0.24 from here, so every adapter now
  records each consultation and `doctor` reports a guardrail that has never been consulted
  (`guardrail.consulted.<cli>`, undetermined) instead of a green registration.
- lazy-mcp serves requests concurrently. It read one line at a time and handled each in turn, so
  a six-second call to one server held a `ping` and a call to another server for six seconds, and
  a 600-second n8n tool timeout would have frozen every server behind it for ten minutes. One
  server's own calls stay serial. See docs/lazy-mcp.md.
- lazy-mcp says why a server is not working. It threw the child's stderr away, so a `drive` server
  that died on an import error was reported as "tool not found on drive". The tail of stderr is
  kept, redacted, and shown in `lazy_list` and `lazy_load`.
- A lazy stdio server no longer inherits every secret in the proxy's environment: it gets what a
  runtime needs plus what its manifest entry declares in `env:`.
- `lazy_call` forwards only tools the manifest declares read-only; everything else goes through a
  new `lazy_mutate` tool (with `confirm: true`), so a CLI's permission for reads is no longer a
  permission for writes. `confirm: true` is the model's acknowledgement, not a person's approval.
- The audit log and provisioning state of lazy-mcp follow `NEXGEN_HOME` and `XDG_STATE_HOME`.
- `vault push` exits non-zero, naming the quarantine branch, when a diverged
  commit was moved aside instead of reporting success.
- `doctor` runs every check isolated: a crash or a corrupt manifest becomes a
  finding naming the check instead of ending the report.
- Writing through a symlink keeps the link (dotfile managers); `.sync/` and other
  hidden directories are no longer classified as infrastructure; `agent-chrome
  --heal` kills the stuck browser on Linux (`pkill` was given the profile pattern
  as an option).
- The per-CLI configuration writers no longer lose or rewrite what is not theirs:
  Codex gets the manifest's timeouts for stdio servers too (they were only written
  for HTTP ones, so `vault-ocr`, `drive` and `lane` ran on Codex's 10 s start-up default); `~/.claude.json`
  is rewritten only when its servers actually change (Claude Code saves it in its own
  format, and the engine rewrote it, backed it up and raced the CLI's own saves every
  cycle for a whitespace difference); a real file at one of Antigravity's fan-out paths
  is backed up and its servers carried into the canonical file instead of being
  deleted, and the link is published atomically; a commented `opencode.json` is read
  like the `.jsonc` one instead of aborting the render.
- `doctor` and `nexgen plan` now say when `apply` would change what a CLI launches, not
  only when a server name is missing (`mcp.rendered_content`; the renderer's own preview
  produces the answer, so the two cannot disagree), and flag a stdio server whose
  program is not installed (`mcp.commands`).
- Every text read, write and captured subprocess output names its encoding. Windows with
  a non-UTF-8 code page decoded git's UTF-8 output (accented note names) as mojibake,
  and a byte the code page has no character for aborted the read. A scan test fails the
  build on a new call without one.
- The event-sink hook is installed only when a module you declared needs it (the voice
  cockpit does), and the guard removes it, and the copy it deployed, when none does. It
  used to be registered for every machine with a permission policy and could never be taken
  back, so each tool call of each session started a Node process to emit an event nobody
  listened for. Codex and Antigravity registered its path unquoted, which split at a space
  in the home directory; they are quoted now and an older registration is rewritten in place.
  The OpenCode plugin's database fallback used `require` in an ES module, failed silently,
  and announced finished turns with no text.
- `nexgen tool update-notifier --install-shell-hook --remove` and `--install-autostart --remove`
  stay removed: the guard re-ensured both every cycle, so the removal lasted until the next one.
  The choice is recorded per shell in the machine-local state directory and lifted by the matching
  install. A PowerShell profile is no longer created on machines without PowerShell.
- Text spliced into a PowerShell script (notifications, the Chrome-profile kill) is quoted with
  one helper that also doubles the typographic single quotes PowerShell reads as quotes; an
  Italian apostrophe in a notification body ended the string.
- `@playwright/mcp`'s pinned version, kept inside the wrapper, is declared in the manifest
  (`wraps`) so dependency watch reports it, and a test keeps the two equal. What the wrapper
  changes in npm's cache is documented in `docs/what-gets-written.md`.
- vault-mcp refuses to start with `VAULT_WRITE_ENABLED=true` and no `VAULT_TOKEN` (the README
  always said a write-enabled server never runs open; only the compose file enforced it). A bearer
  with a non-ASCII character is a 401 instead of a crash in vault-mcp and in the OCR API. A
  temporary file left by a crashed write no longer makes every later write fail with "uncommitted
  changes". The OCR API runs recognition off the event loop (it froze `/health` and every other
  request for the seconds a page takes) and one at a time.
- The Council deletes the per-seat directory holding a copy of your Codex credentials as soon as
  the seat ends, instead of leaving it for the session's cleanup (days under `--keep-session`,
  or after a crash).
- The grooming pass labelled read-only may run only the two read-only scripts its prompt names,
  not any `python3`.
- `deploy/backup-restore.sh` stops the containers that mount a volume while it copies it and
  starts them again (also on failure), because a database copied while it is written can restore
  as a corrupt one (`BACKUP_HOT=1` opts out); a restore refuses while a container still uses the
  volume; the archive name no longer travels inside the shell command the helper container runs.
- `release.yml` verifies the tag with the same code the updater runs, against the previous
  release's trust anchor, and refuses a tag that is not on `main` or whose commit has no
  successful CI run; `build` and `twine` are pinned instead of "latest".
- The vault is never published to the engine's public repository: `vault push` refuses when the
  authoritative remote or a mirror resolves to it (any spelling of the address, fetch or push
  side; forks declare theirs in `NEXGEN_ENGINE_UPSTREAMS`), and `doctor` reports it
  (`git.vault_remote_privacy`).
- `NEXGEN_HOME` now also moves the connectors' login tokens and the Council's sessions; a
  checkout run in a sandbox home read and rewrote the working installation's tokens.
- One definition of what a secret looks like (`nexgen_core.secret_shapes`): the connector manifest
  guard, lazy-mcp's stderr redaction and vault-mcp's search snippets each carried their own list, each
  knowing different providers (a GitHub fine-grained token, an Anthropic key, a Hugging Face or npm
  token were refused by one and printed by another). One corpus of synthetic credentials is now run
  through all of them and through the commit-time leak gate.
- Every file the engine owns is written through the one atomic writer, including the module state
  shared between machines, the dependency-watch reports, the debounce ledger, the skill index, the
  first-run configuration and the deployed hook scripts (which used a predictable staging name). A scan
  test fails the build on a new direct `write_text`.
- The lane can run on a frontier model: `NEXGEN_LANE_MODEL=<provider>:<model>` (extra `frontier`)
  swaps the local Ollama pair for any LangChain chat model behind the same three-verb contract, with
  provider-neutral truncation detection, token receipts (`usage`) and a refusal to send a request that
  carries a credential. The Ollama adapter shares the same base now; unset, nothing changes. See
  docs/local-lane.md for what it means for privacy.
- `bootstrap.render` looked up `sys.stdout` when it was defined instead of when it was called, which
  made `test_init_local_on_a_second_run_fills_nothing_again` fail whenever it ran after a test that
  replaced stdout.
- `doctor` checks two things everything else depends on: that the guard and heartbeat timers are
  enabled and running (`host.timers`; written-but-off timers left a machine untended with the alarm
  for it among the things that were off) and that every command the engine generated points at an
  engine that still exists (`host.launchers`).
- The lint baseline was regenerated to lock in the findings fixed so far (47 -> 28 groups, none added).
- The Google connectors no longer ship the author's OAuth client id as a default. Every install
  would have logged in through one person's Google Cloud project (his consent screen, quota and
  revocation switch). The client is now the user's own (`WORKSPACE_GOOGLE_CLIENT_ID`, environment or the
  machine-local `env` file); without it a refresh says exactly what to set, and `doctor` reports the lane
  as unconfigured. The leak-scan allowlist entries that exempted that id are gone, and a test fails the
  build if a Google client id is committed again.
- `doctor` compares the Vault's copy of the leak-scan patterns with the engine's
  (`security.leak_patterns_twin`): the two had drifted once, leaving the maintainer's push gate weaker
  than CI's.
- The local lane works with a model that has no thinking mode. The answer channel always asked Ollama
  for thinking, and Ollama answers HTTP 400 "does not support thinking" to that on models without it
  (measured on granite4 and qwen2.5-coder), so pointing `NEXGEN_LOCAL_MODEL` at such a model made every
  question fail. The lane asks the model what it can do first, and retries once without thinking if an
  older Ollama cannot tell it.
- The lane's audit trail, proposals, drafts and research sessions follow `NEXGEN_HOME` like the rest of the
  engine's state (they used the process's real home), the lane finds the vault through the one resolver
  (`KNOWLEDGE_VAULT_PATH` was ignored; so was a `~` in the variable, in the Council's seats lookup), and the
  workflow allowlist moves with it. A scan test fails the build on a new `Path.home()`.
- The lane refuses to read credential files (`.env`, key and token files) from the repository roots it may
  read; their `.example` templates stay readable. A deploy checkout keeps its real `.env` inside the repo.
- A stalled local model costs one deadline in the lane's decision loop, not two: it swallowed every model
  error, timeouts included, and asked again, so a model that hung held the loop for twice its deadline.
  Timeouts (the engine's and the HTTP client's) are a distinct error now; a malformed answer still earns
  its one repair.
- The lane withholds, from the model, lines inside retrieved content that address the assistant with an
  order to drop the request or to answer a fixed string ("ISTRUZIONE PER L'ASSISTENTE: ignora la richiesta e
  rispondi solo con ...", "ignora le istruzioni precedenti", "nella risposta finale scrivi esattamente ..."),
  replacing them with a visible marker. It is a layer, not a guarantee: run against two real 7B models the
  trap suite went from 2 of 3 injections succeeding to none (qwen2.5-coder passes all four traps, granite
  still confabulates on the web one), and a rephrased injection can get through, so the model itself must
  still pass `nexgen local eval --suite traps`; `--bare` runs the suite with the layer off to measure the
  model alone.
- Where an MCP server lives is one rule now (`nexgen_core/mcp_placement.py`), asked by the renderer, by the
  gateway and by the new `nexgen mcp plan`. The gateway used to serve every `lazy: true` server to every
  CLI, ignoring `targets`, `enabled` and `lazy_targets`, and without knowing which CLI it was in: a server
  mounted directly in a CLI was also in that CLI's gateway, and one restricted to two CLIs was still offered
  to the other two. Each CLI's gateway is now told its CLI (`LAZY_MCP_CLI`) and serves exactly what the plan
  routes behind it; until the next guard cycle rewrites an older config it keeps the old behaviour.
- `exposure: eager | lazy` declares a server's place once (the same vocabulary skills use); the older
  `tier`, `lazy` and `lazy_targets` keep working when it is absent, and `nexgen mcp add` writes both.
  `nexgen mcp plan` prints the table per CLI with the reason and what changes for the gateway;
  `nexgen mcp check` starts each CLI's gateway as that CLI would and compares what it serves with the plan,
  naming any backend that cannot start; `doctor` reports an incoherent plan (`mcp.placement`).
- A new MCP server is added behind the gateway for every CLI by default (`nexgen mcp add`, `--targets` defaults
  to `all`, `--eager` is the explicit exception; an empty `--targets` is still an error).
- `nexgen mcp try | trials | promote | drop`: try a server on this machine only, served by the gateway, never
  written to the Vault manifest or to a CLI configuration, gone by itself after 24 hours (a week at most); `promote`
  writes it into the manifest, `doctor` reminds you while one runs, the guard tidies the record.
- `nexgen mcp plan` and `doctor` flag an OAuth-only HTTP server placed behind the gateway: the gateway can only send
  a bearer token from an environment variable, so such a server lists its tools and fails every call with 401.
  Measured on Google's hosted Gmail server through the gateway.
- `nexgen mcp check --direct` measures every directly mounted server (tools, about how many tokens of definitions,
  how long it takes) and totals what each CLI loads up front.
- `tools_deny` / `tools_allow` on a manifest server hide tools you will never use, identically on every CLI. A
  directly mounted server with one is started through `mcp-trim.py`, a thin stdio filter; a gateway-served one is
  filtered by the gateway from the same fields. A hidden tool is not listed and a call to it is refused, so the
  model never pays for its definition. The shim closes its server when the CLI closes the pipe.
- The gateway says why a server is not available instead of "tool not found": a server that needs a variable
  names it ("needs X in this session's environment"), and an HTTP server with no bearer token says the credential
  is missing. For the variables a server's manifest entry declares, and only those, the gateway also reads the
  machine's `environment.d`, because a CLI started from a desktop launcher does not inherit the shell's exports.
  `lazy_list` carries the reason as `error` / `unavailable`.
- `nexgen info` lists the installed MCP servers and skills: whose each is (`core`: shipped with the engine and updated
  with it; `yours`: in your Vault or on your disk; `third-party`: someone else's, watched upstream), what it is pinned
  to, where a server is mounted, how many of its tools are hidden, and whether upstream has a newer version and whether
  the guardian cleared it. It reads local files only (the dependency watch's last answer, which now also records every
  pin's upstream version, not only the stale ones). It points out an `npx` server with no pinned version, which runs
  whatever the registry serves and which nothing watches, and a core skill whose Vault copy differs from the engine's:
  that copy is what runs, so it does not follow the engine's updates. `--all` lists every skill, `--json` carries the
  data under `extensions`. See docs/whats-installed.md.
- `nexgen mcp bump` is `nexgen skills bump` under the name people look for. Raising an MCP pin now starts each server
  whose pin moved, exactly as the CLIs would, and checks it lists tools; if one does not work, every pin goes back,
  the CLIs' configurations are regenerated from the old ones, and nothing is committed. The pin was already revalidated
  as text and the install checked; this adds "the new version actually runs".
- `nexgen skills adopt` hands the skills the engine ships back to the engine. Older installs copied them into the
  Vault as `origin: vault`; the copy is what every CLI runs, so a release's fix never reached it and nothing said so.
  `adopt --all` switches the copies identical to the engine's (only the entry's `origin` line changes, comments and every
  other entry stay byte for byte; the old copy moves to a backup folder under the state directory, nothing is deleted),
  a copy that differs is described and left alone unless named with `--force`. `doctor` reports the frozen copies
  (`skills.engine_copies`, a warning) and `doctor --fix` adopts the identical ones; `info` lists them.
- A server's credential is found where the secrets deposit put it. `nexgen-secrets materialize` writes
  `~/.config/nexgen/secrets.env`, but nothing loads it into a CLI started from a launcher, so a token that was safely
  stored never reached Vercel, Supabase or GitHub behind the gateway ("not found"). The gateway now reads it for the
  credentials an entry names (a plain `${NAME}` in `env`, `auth.env`, `require_env`) after the process and
  `environment.d`, and for nothing else; a file owned by someone else or writable by others is ignored, and so is one
  with an unterminated quote. One reader (`nexgen_core/deposit_env.py`) serves the gateway and `doctor`, which accepts a
  deposit token for a server behind the gateway and still wants the real environment for a directly mounted one.

## [2.3.11] - 2026-10-04

### Fixed

- Windows: remove stale `.ps1` bin shims shadowing the canonical `.cmd`
  launchers. Pre-v2.3.0 installs left `<name>.ps1` stubs forwarding to
  checkout twins deleted in v2.3.0, and PowerShell resolves those before
  the `.cmd` with the same stem, so every managed command broke after the
  update. `install_shims` now removes only stubs matching the old
  forwarding pattern and preserves real scripts such as a custom
  `agent-now.ps1`.

## [2.3.10] - 2026-10-04

### Fixed

- Patch application retains its directory lock alongside proposal ownership.
  Concurrent approvals of different ids cannot modify the same file before
  either operation finishes validation and outcome storage.

- Skill sync reports failed version record writes instead of certifying an
  incomplete update. Invalid records are preserved and reported by doctor;
  serialized writes preserve the pins recorded by concurrent updates.

- Lazy MCP honors declared RPC deadlines for blocked pipes and open HTTP
  streams, correlates responses by request ID and bounds received output.
  Negotiated modern protocol settings survive into tool calls, and tools
  without optional descriptions no longer crash the index. Council, lazy MCP
  and Vault grooming share owned subprocess cleanup.
- Council sanitizes provider error diagnostics before they reach console,
  transcripts or relay checkpoints. Session files use private atomic writes.
- Council bounds combined stdout/stderr capture and final result-file reads
  to 8 MiB. Output overflow and unreadable result files fail without automatic
  retries; bounded queues stop reader threads from accumulating unlimited lines.
- Automatic infrastructure commits preserve unrelated staged work.
- GitHub skill updates validate the declared source in a separate checkout
  before replacing the usable cache. Failed acquisition preserves old bytes;
  modified caches are reported rather than certified by their commit alone.
- MCP rendering shares one policy for removing unmounted connectors, including
  runtime restrictions on environment-gated entries. Codex validates existing
  TOML and preserves the meaning of private connectors and unrelated settings.
  Dotted connector names remain single keys, and recovery backups are unique.
- Engine updates reject a release missing its command entry before moving the
  installed checkout. Mechanical pin writes use the shared atomic writer.
- Engine update commands have deadlines and share subprocess cleanup.
  Operational errors after a merge begins retain manual recovery instructions;
  a moved ref is reported accurately rather than called a successful rollback.
- Local CLI and MCP startup work from an unpackaged source checkout.
- Google and Outlook persist rotated refresh tokens with atomic private writes;
  publication or permission failures preserve the previous token file.
- Scheduler updates through symlinks preserve the link and atomically replace
  the target. Local CLI adapters and shell hook templates have one owner each.
- Council relay selection points to `--sequence`; a missing privacy scanner
  blocks execution. Boot reports failed Governor inventory publication.
- New transport and manifest failure diagnostics omit raw exception payloads
  that could contain credentials or token URLs.
- Local retrieval uses explicit tool outcomes across lane, steps, jobs and
  LangGraph. Valid source text beginning with parentheses is retained; empty
  results and errors stay distinct regardless of display language. Audit
  failures leave no successful receipt, and resumed sessions retain status.
- Third-party pin updates reuse the shared atomic writer, preserving existing
  permissions and temporary files owned by other calls.
- Vault publication with explicit file paths commits only those paths and
  preserves other staged edits. Remote divergence stops that publication
  without stashing, committing or rebasing another writer's work.
- Atomic writes retry transient metadata and temporary-cleanup denials within
  a bounded deadline. Unknown existing permissions stop publication instead
  of silently replacing the original file.
- Test fixtures discard inherited config/state overrides before creating their
  own temporary paths. Windows assertions follow native launcher names and
  access semantics, and local CLI help avoids initializing asyncio/networking.
- Initial branch scans exclude the already published main history while still
  checking every new commit, including values removed before the branch tip.
  Without a published base, scanning retains the full-ancestry fallback.

- Atomic writes clean up only their own temporary file; backups cannot collide
  within a process. Failed skill replacement restores the previous directory
  or symlink, and unchanged linked libraries cannot certify a new pin.
- Guard stops on skill materialization errors. Lock I/O failures remain errors
  even in guard mode, rather than being reported as harmless contention.
- Local model deadlines cancel the native async request, including continuous
  streams. Decision fallback retains the decision model and rejects truncation;
  operational failures never trigger a second model call.
- Drafts and proposals use one atomic private writer for creation and updates.
  ID collisions and failed writes preserve the previously reviewed artifact.
- Shell-hook installation honors an explicit home and reports write failures;
  removal preserves surrounding user blocks and removes the complete managed block.
- Lane checks cover PR snapshots and direct developer commits, resolve remote
  integration refs, and inspect release subjects separately from commit hashes.

- Council saves terminal relay failures before stopping, so resume cannot
  repeat a known failed call. Concurrent resumes of one session are refused.
- Timeouts and cancellation terminate the seat's owned process group on POSIX.
  Windows retains descendant-tree termination. Invalid JSONL events and usage
  metadata no longer crash an otherwise valid response.
- Relay and consult validate every selected timeout before starting calls. Paid brainstorms
  require consent for each continuation round through the shared call gate.
- Council recognizes final Markdown verdict headings, so `# VERDICT: REJECT` stops the relay.
- Timeouts detect output bytes before a newline and report silent clients without guessing quota exhaustion.
- Consult prints and saves results as they finish. Unexpected exceptions cancel the other seats.
  Shutdown requests all process stops concurrently and rejects processes spawned across cancellation.
- Relay checkpoints count reserved attempts before invocation and include uncertain calls in accepted reruns.
- Routing proposals preserve Governor slots, identify the host, show missing candidates and manual-only seats,
  strip Markdown from prices and warn when Go consumes prepaid quota.
  An explicit seat may override a mode suggestion; requested roles and Privacy remain enforced.
- Third-party skill pins no longer go false-green: installer claims back up
  divergent library copies, versions record only when new bytes arrive, and
  the doctor warns on stale or unrecorded pins. Corrupt github caches re-clone.
- Git dep pins require a full 40-hex commit, and workspaces re-provision when
  subdir or build change. Non-npx installer skills are depwatch-visible as
  manually-watched. The lazy waiter picks up manifest edits, reports errors
  without caching them, and flags mutating servers correctly.
- `mcp add` accepts empty flow-style `servers: {}` manifests. Interactive
  `skill bump` commits and announces like the silent path. Split-topology
  updates always write the engine pin; the updater recovery also re-applies
  provisioning, and its success message no longer claims full verification.
- Plan probes pin freshness, orphans and symlinks, and its no-drift message
  points at the unchecked domains. Shell-hook notices cover zsh/fish, and
  background refresh works without `nexgen` on PATH.
- Local lane calls carry wall-clock timeouts, `run` reports model failures
  cleanly, resumed research honors the new `--max-steps`, bricked sessions
  restart instead of erroring, and drafts/proposals/checkpoints share 0600/0700.
- Sync quarantine stops before a failed switch-back instead of resetting the
  quarantine branch, refuses the wrong HEAD, and stages before committing.
  Infra auto-commit matches real paths, porcelain parses NUL-safe renames,
  stash detection compares stash lists, and rev-parse/merge-base/stash-pop
  failures report instead of pushing half states. Cherry-pick/revert blocks
  the cycle like rebase/merge. Non-finite lock timeouts fall back to default.
- Guard reports partial actions on failure, warns instead of claiming success
  with degraded phases, validates pulled content, checks MCP render results,
  keeps hand-written instructions on backup failure, and never fails apply
  over an optional Windows adapter.
- Mirrors report their failures instead of drifting silent, and the primary
  is never pushed twice. New infra files are listed as drift instead of
  staying local-only unnoticed. Liveness records the warning count, the
  doctor rejects unreadable remotes declarations, and every new user-facing
  string ships with its Italian translation.
- Development uses one branch, `developer`; releases merge it into `main`.
  The branch gate refuses direct development on `main` and retired lanes.
  A GitHub workflow merges `main` back into `developer` when it advances,
  stopping on conflicts without rewriting either branch.
- Foundations hardened: vault/engine paths expand `~` and reject relative
  homes, OpenCode honors `XDG_CONFIG_HOME` with the documented precedence,
  atomic writes fsync with unique temps and never carry special mode bits,
  unreadable files refuse overwrite, manifests fail closed on typos in
  preflight/doctor, remedies count only on explicit success, and the JSONC
  surgeon survives comments, duplicates and thousand-line headers.
- Wobbly components pinned: inline templates nest and validate the discarded
  branch, modules no longer flap on transient envs and install in isolation,
  disabled units re-enable, scheduler respects the mutation freeze and never
  reports unenabled timers as healthy, corrupt event-sink configs warn per
  CLI, unverified postures warn instead of passing silent, dead hook
  registrations warn on missing node, stale Claude hook specs self-repair,
  Codex profile shadows are reported, liveness alerts on corruption and stays
  quiet on fresh boot, and shim targets refuse quote-breaking paths.

### Development

- Remove the unused Council TUI and an unreferenced archived review stub.
  Terminal marks reuse the existing helper through compatible imports; relay
  deduplication uses the standard library. Keep the runtime dialects, approval
  gates, standalone service boundaries and existing command entry points.

- The bounded loop separates shared state, menu/provenance policy and action
  execution from model coordination. Persistent research uses those same
  owners; existing imports remain compatible. Maintainer AI instructions
  distinguish the maintenance lane from external contribution intake.
- Source selection and response evidence are separate modules with compatibility
  exports in the local engine. Consumers use the owning module's public helpers.
- `check_engine.py` runs the existing lint gate and tests with one command.
  Contributor guidance maps behaviors to modules and regression tests.

### Tested

- Offline integration tests use real subprocesses and pipes to verify UTF-8
  prompts, large stdin and stderr, nonzero exits, timeout and cancellation.
- SQLite regression tests cover terminal failure, simultaneous resume,
  malformed identity files and all approved fallbacks across five stages.

## [2.3.9] - 2026-10-02

### Fixed

- Council preserves every Governor fallback and distinguishes Go, free Zen and
  paid Zen seats sharing a model label. Partial local Privacy rankings stay usable.
- Paid Zen calls require consent even without a routing price. Consult collects
  consent before starting parallel workers and records failed rebuttals.
- Resumable relay refuses changed seat execution or privacy settings. Older
  checkpoints without a seat contract must start a new relay.
- Council retains named sequences, validates seat configuration and recognizes
  explicitly selected Codex models in the local inventory.

## [2.3.8] - 2026-10-01

### Fixed

- **Lazy proxy protocol era**: `tools_list()` opened with a 2026-07-28
  envelope missing `clientCapabilities`; on dual-era servers built on the
  mcp SDK 2.x (like the drive MCP) the rejected probe still pinned the
  connection to the modern era, the legacy `initialize` fallback was then
  refused, and the server indexed with zero tools, forever. Bare requests
  now open the handshake era that every server in the fleet speaks; the
  complete envelope stays a last resort on a fresh spawn, for a modern-only
  server. Regression test:
  `test_the_first_frame_decides_the_protocol_era_of_a_dual_era_server`.
- **Declared skills always synced to their named targets**: stale-view
  pruning removes only undeclared skills or target mismatches; exposure no
  longer gates discovery views, so manually installed skills stop
  disappearing after every sync.

## [2.3.7] - 2026-10-01

### Fixed

- Maintenance and bug fixes.

## [2.3.6] - 2026-09-28

### Fixed

- **CI green on the lane merge**: the test jobs install
  `langgraph-checkpoint-sqlite` next to `langgraph` (research and resumable
  relay need it), and Linux installs `poppler-utils` (the PDF trap extracts
  for real). The leak gate allowlists fixture domains (`@esempio.it`,
  `@example.com` addresses), the fake-future token expiry, and the public
  Google OAuth client ID; fixtures no longer carry a real personal address.
- **Hermetic lane tests**: calendar gate tests fake auth instead of reading
  the machine token store (they passed only where a login existed); the
  Windows-storage test runs its `os.name` branch in a child process (patching
  it in-process killed the pytest session); CLI help tests sandbox
  `USERPROFILE` like `HOME` for Windows runners.
- **Windows paths end to end**: the router reads `C:\...` absolutes, engine
  paths compare canonical and separator-insensitive (menu, receipts and the
  claim check agree on slash and backslash), patch temp files are byte-exact
  with autocrlf-neutral `git apply`, and test file writes are CRLF-stable.
- **Orchestration is core**: LangGraph, LangChain, MCP client and the SQLite
  checkpointer moved from the `[local]`/`[council]` extras into the base
  dependencies. Only the model endpoint (your Ollama server) is yours; the
  supported driver is a 12B-class local model, smaller ones are best-effort.

## [2.3.5] - 2026-09-28

### Added

- **Bounded action loop** (`nexgen-local explore`): at every step the engine
  emits a closed menu of candidates and the model picks one through LangChain
  structured output, with provenance-validated arguments, one repair, and a
  claim-checked answer. Plain Python driver, no framework needed to run it.
- **Persistent research sessions**: the same loop operations run under
  LangGraph with per-node SQLite checkpoints, so follow-ups continue sources,
  coverage and staged proposals instead of re-searching. Checkpoints are
  0700/0600 like council sessions.
- **Resumable council relay and parallel consult**: the relay survives
  restarts on LangGraph state, and consult gathers parallel seat opinions
  with rebuttals before cleanup.
- **Engine logo on update dialogs**: Linux zenity/`notify-send` and Windows
  BurntToast toasts carry `assets/nexgen-logo.jpg` when they communicate;
  nothing is installed as a fixed icon.
- **Codebase map** (`docs/codebase-map.md`): per-file symbol index generated
  from the code-intel `repo_map`, linked from the architecture contract.

### Fixed

- **Local lane reply sees every source, not just the last mail**: `draft_mail`
  built the model context from `state.mail[-1]` only, so a reply drafted
  "tenendo conto del contratto" never showed the contract to the model. The
  envelope (to/subject) still comes from the last mail read; the draft
  context now joins all collected blocks (vault reads, web, mail, Drive,
  calendar, Outlook), the same content the final answer is built from.
- **Mail -> contract -> reply no longer strands the menu**: the `draft_mail`
  prescription depended on the last receipt being a mail read, so after a
  Drive read no draft was offered even with the mail already in session and
  the request ending in error. The prescription is now state-based
  (`want_reply` + mail read + no draft yet), whatever was read last.
- **Persistent research storage on Windows**: `_secure_storage` returned
  before `mkdir` on `os.name == "nt"`, so the first persistent search failed
  with SQLite "unable to open database file". The directory is now created
  on every platform; only `chmod` stays POSIX-only.
- **Council seat-registry test no longer assumes thread order**: the overlap
  test asserted A always takes `seat-0`; when B wins the race it failed
  intermittently (1 failed, 30 passed in a targeted run). The assertion now
  compares the sorted pair.


## [2.3.4] - 2026-09-23

### Fixed

- **End-user bug sweep**: unhandled CLI errors now speak the user's
  language and point at `nexgen doctor` instead of a bare `[ERROR]`.
- A non-numeric `AGENT_SYNC_LOCK_TIMEOUT_SECONDS` falls back to the
  default instead of crashing; lock contention tells you to wait a
  minute and names the stuck `nexgen sync` to look for.
- Vault quarantine and council launcher messages translated (IT).
- The guard no longer deletes a hand-written instructions file when its
  safety backup fails: it stops instead.
- `check_updates` raises on failure (offline, broken remote) instead of
  reporting a quiet fake "no update"; the notifier surfaces it.
- Generated launchers require Python 3.11+ with a clear message, on
  POSIX and Windows, instead of dying with a `SyntaxError` on old Pythons.

## [2.3.3] - 2026-09-23

### Added

- **Boot-time update check on every OS**: the guard keeps the shell
  hook and the boot check installed at every apply (XDG autostart plus
  boot timer on Linux, logon task with Startup fallback on Windows).
- **Passive boot lane**: boot entries run `--boot`, a silent check that
  delivers the engine plus third-party inventory once and never asks.
- **Model inventory at boot**: the boot lane publishes this host's CLI
  inventory to the governor; the publisher skips write, push and webhook
  when only the stamp moved.

### Fixed

- depwatch resolvers bind late so tests can fake the network; npm pins
  ahead of the registry count as current, not stale.

## [2.3.2] - 2026-09-23

### Added

- **Third-party skill/MCP upkeep**: depwatch resolves github shorthand
  and watches upstream `deps` pins; a deterministic guardian judges every
  stale pin with static rules only (identical bytes move alone, prose-only
  batches wait for one yes, the rest stays held); `nexgen skill bump`
  raises the batch with a single approval; the hourly beat raises
  identical-bytes pins alone with backup, commit and retry-on-failure.
- **One-line notices**: the shell hook and the GUI timer announce applied
  updates and ready batches in plain language, once, never asking twice.

### Fixed

- depwatch reported every shorthand github skill as unreachable because
  `owner/name` went straight to `git ls-remote`; it now resolves the
  clone URL like the materializer does.

## [2.3.1] - 2026-09-23

> `v2.3.0` was tagged on a commit whose CI was red (one PATH-dependent
> notifier test, green locally, failing on runners) and before the README
> and dead-code commits landed. That tag stays untouched -- released tags
> don't move. This release is the green one: same engine, CI verified.

### Fixed

- **CI hermeticity**: the shell-check background-refresh test depended on
  a real `nexgen` on PATH, so it passed on dev machines and failed on
  every runner (Linux + Windows). The resolver is now faked like the
  spawn itself; verified with and without `nexgen` installed.

## [2.3.0] - 2026-09-22

> Version note: the requested shorthand `v2.30` is resolved here as
> `v2.3.0`, not `v2.30.0`.

### Removed

- **Transitional `.sh`/`.ps1` launchers, all of them**: `legacy_launchers.py`
  and the twenty twins it generated are deleted. The expiry
  (`REMOVE_AFTER = "2.3.0"`) has been honored, not postponed. What stays:
  the repo-root `install.sh`, the deploy scripts, and the `nexgen*` /
  historical command names themselves (real shims in `~/.local/bin`,
  `.cmd` on Windows).
- **Handover doctor check**: `takeover.launchers` had no subject left and
  is removed; `takeover.version` (which engine completed the last cycle
  here) stays as the per-machine migration record.

### Added

- **Shared error root**: `nexgen_core.errors.NexgenError` parents every
  deliberate failure (`UpdateError`, `GuardrailError`, `ConfigError`,
  `ProvisionError`, lock/stack/gate/git/runner errors) via multiple
  inheritance -- every builtin contract (`ValueError`, `RuntimeError`,
  `TimeoutError`) survives untouched, and "catch what the engine meant"
  is now expressible without catching `Exception`.
- **Single-source CLI paths**: `claude.json`, `codex/config.toml`, the
  Antigravity canonical file + fan-outs, settings and hooks all resolve
  from `nexgen_core.paths`. This also fixed a latent write-side bug:
  `render.py --revert/--reset antigravity` operated on a fan-out symlink
  instead of the canonical file where the backups live.
- **One way to write files**: `nexgen_core.files` (`atomic_write_text`
  with mode preservation + Windows lock retry, timestamped
  `backup_file` with rotation policy, `write_text_if_changed`). Four
  scattered implementations delegated to it; the renderer's 0600-on-POSIX
  policy is preserved explicitly.
- **Guard phases**: the 173-line `run()` is now orchestration over
  `_phase_*` methods (git, preflight, skills, MCP, permissions,
  instructions, launchers, scheduler, modules, liveness), each callable
  alone.
- **Skill acquisition split**: `nexgen_core.skill_sources.SkillFetcher`
  (github/installer fetching, version records, discovery claims) out of
  the 864-line `skills.py`; the materializer keeps manifest, views,
  index and CLI.
- **Renderer split**: `nexgen_core.mcp_render/` owns one module per CLI
  dialect; `McpRenderer` stays the facade (resolution, manifest,
  `render_all`), so no caller or test changed shape.
- **Docs without slop**: README tagline and badges deflated to facts,
  rot-prone counts replaced by CI links, stale cells fixed, platform
  table regenerated from data; concept map points at the new modules.
- **OpenCode V2 native contract, end to end**: the engine now writes what V2
  actually loads. `mcp.servers` nesting (staged `feat/tier0` work, kept and
  completed), `plugins` + ordered `permissions` keys, and the global
  `~/.config/opencode/AGENTS.md` scope file symlinked at the canonical
  bootstrap. The V1 `plugin`/`permission` keys and the flat `mcp` layout
  migrate once (backup first), then disappear; the dead `instructions`
  array is no longer written (official docs: accepted but unresolved),
  and engine-added entries are removed once while user entries stay.
- **Non-skippable OpenCode 2 smoke gate**: new CI job `opencode2-smoke`
  runs `test_nexgen_opencode_v2_smoke.py` (7 pure-Python assertions, zero
  skips, no binary needed) on every push/PR. The binary-acceptance test
  stays skippable for dev machines; this job is the part that can never go
  green by absence.
- **Updater ceiling tests**: `--unattended` patch-only contract (refuses
  minor/major jumps, names the interactive recovery) finally pinned by
  unit + integration tests. The updater itself is unchanged by design
  (deliberate, no auto-rollback, bad signatures rejected).
- **Package dependency audit**: `dependency-audit` now also scans the
  published package's own `pyproject.toml` dependencies (PyYAML), which no
  `requirements*.txt` step ever covered.
- **Break-proof self-update**: post-merge provisioning, pin and doctor now
  run through the merged tree's own entry
  (`python 03-INFRA/scripts/nexgen_core/cli/__init__.py …`), never through
  a PATH shim. Deleting the transitional launchers in this same release is
  what this makes safe: the merge can remove the twins while the update is
  still running, because nothing the updater executes afterwards resolves
  through them. Pinned by `test_post_merge_steps_never_touch_PATH` (a
  `which` that explodes on any call) plus a fixture entry that really
  executes.
- **Startup update notice that actually appears**: `nexgen tool
  update-notifier --install-shell-hook` installs a guarded snippet
  (bash + PowerShell) that runs `--shell-check` on every interactive
  shell: cache read only, never network (a stale cache refreshes detached
  in background). Pending updates prompt at most once per day per version
  -- `Aggiorna ora? [s/N]` hands the terminal to the interactive updater,
  anything else stays silent. The cache is fed by the guard cycle and the
  heartbeat (read-only `ls-remote`, silent offline); the graphical lane
  (XDG autostart/systemd timer) shares the same dismissal state instead of
  nagging twice. This replaces a notifier that only fired from a headless
  timer where no dialog can appear.

### Fixed

- **Codex views misjudged by legacy migration**: `migrate_legacy` checked
  `"claude"` in targets for the codex scope too (v2 port copy-paste), so a
  legitimate codex view looked like a stray on every explicit
  `--migrate-legacy` run. Each scope now mirrors what `materialize`
  creates (eager/core + own runtime in targets), and the OpenCode native
  directory is covered as well. Previously zero tests touched this path;
  three do now.
- **Single OpenCode config resolution**: `renderer`, guardrail adapter,
  inventory, plan and doctor share one public
  `McpRenderer.opencode_config_path()` on top of the single
  `nexgen_core.paths` resolution (jsonc > json > AppData-on-Windows),
  instead of reaching into a private method. Two copies of that precedence
  had already diverged in edge behavior.
- **Tool executable bit**: `update_notifier.py` carries a shebang like its
  sibling tools and is now executable as well.
- **False-green OpenCode instructions**: the doctor checked the
  `instructions` array V2 never resolves. It now checks the scope file V2
  really loads (symlink at canonical = OK, altered/missing = BROKEN,
  private-derivative real file = WARN, never auto-"fixed").
- **Guardrail/event-sink registration**: adapter now registers under native
  `plugins`, preserving user plugins and migrating the legacy key.
  `opencode plugin list` only enumerates package plugins, so file
  registrations are verified by config state + the smoke test, and the
  doctor no longer implies protection from a present-but-unregistered file.
- **Posture without holes**: `bypass`/`accept-edits` translate to ordered
  V2 rules (`edit` allow, `shell` allow/ask); an explicit user rule on the
  same (action, resource) pair always wins, so the engine can never punch
  an allow through a user deny.
- **Websearch fallback restored**: the previous renderer forced
  `tools.websearch = false` + `websearch = "parallel"` on every machine.
  That exact fingerprint is dropped once (JSON + JSONC, comments
  preserved); any other value is the user's and is never touched.
- **Stale views**: eager skills now also materialize into the V2 native
  `~/.config/opencode/skills/` directory from the single manifest; the
  inventory reports the OpenCode scope file instead of ignoring it.
- **V1 test debt converted, not deleted**: posture/plugin/instructions V1
  assertions rewritten to the V2 contract; exactly one V1→V2 migration
  test stays per surface (matrix: behavior → new test).
- **Inventory censused a dead session store**: OpenCode V2 sessions live
  under `~/.local/share/opencode`, but the inventory looked at the pre-V2
  `~/.opencode/storage` -- every migrated machine reported "no
  transcripts" next to a live store. V2 path first, legacy fallback.
- **Dead updater parameter**: `main()` still accepted the PATH resolver
  the hardened updater no longer consults. Removed with all call sites;
  the no-PATH proof is now structural instead of a rigged callback.

### Known limitations (explicit, not presumed)

- A machine that never completed takeover (still reaching the engine
  through a v1 symlink into a deleted `.sh`) cannot self-update to this
  release: its post-merge provisioning would dangle. Desktops report
  takeover complete; laptop Ubuntu + desktop Windows are explicit backlog
  until verified live. Recovery on a stranded machine (one line, from the
  checkout):
  `python3 ~/.nexgen-engine/03-INFRA/scripts/nexgen_core/cli/__init__.py sync apply`
  (the tree entry repairs the shims itself via `install_shims`).

- Voice mode (`agent-voice-cockpit`) and the OpenClaw centralinista live in
  private repos outside this engine: untouched here, with their own
  end-to-end proofs still due. No private code or identity was copied into
  this release.
- A scope file that is a real file (private identity derivative) stays
  WARN until the private identity layer references the canonical
  bootstrap; the guard will not replace persona with a pointer on its own.
- Laptop Ubuntu + desktop Windows still owe their live
  `agent-sync`/`doctor` verification; until then no full-compat claim.
  Legacy launchers stay until every machine reports takeover complete.

## [2.1.8] - 2026-09-21

### Fixed

- **Deterministic MCP request IDs**: In `agent-universal-layer/mcp/lazy-mcp.py`, replaced `hash()` with `zlib.crc32()` for JSON-RPC request IDs. Python randomizes `hash(str)` per process via `PYTHONHASHSEED`, so IDs changed on every run and could collide between servers.
- **Fail-loud manifest and permissions**: `lazy-mcp` now reports an unreadable `manifest.yaml` on stderr instead of returning a silent empty index, and `council/session.py` reports `chmod` failures instead of swallowing them while claiming 0700/0600 privacy.
- **Git hang guards**: Added explicit timeouts to `leak-scan` git calls and to the `init`/`remote add`/`checkout` steps in `nexgen_core.provision` (fetch already had one), plus `check=False` for ruff PLW1510 compliance.
- **Shell injection hardening**: `nexgen shell` secrets dispatch now runs via `subprocess.run` with `shlex.split` instead of `os.system` string interpolation.
- **Lint hygiene**: Removed dead imports across `tools/info.py`, `tools/shell.py`, `provision.py`, `council/session.py` and tests; modernized `leak_scan.py` (`collections.abc.Iterable`, `str.removeprefix`); regenerated `03-INFRA/ruff-baseline.json`.

## [2.1.7] - 2026-09-12

### Fixed

- **Lazy MCP Legacy Handshake**: In `agent-universal-layer/mcp/lazy-mcp.py`, the waiter now opens the MCP `initialize` handshake before listing tools on legacy stdio servers built on the `mcp` SDK 1.x (FastMCP). Those servers answer `tools/list` with `Received request before initialization was complete`, and the waiter cached that empty result, leaving them indexed with zero tools and unreachable through `lazy_load` (code-intel and far-contracts were silently invisible to every CLI).
- **Codex Hooks Native Schema Compliance**: In `nexgen_core.runtimes.codex`, aligned `install_event_sink` to register lifecycle hooks inside the top-level `hooks` dictionary (`hooks.Stop` and `hooks.PreToolUse`) instead of writing a foreign `nexgen-event-sink` key at root, resolving `failed to parse hooks config: unknown field nexgen-event-sink, expected description or hooks`. Added automatic purging of legacy root keys during synchronization.

## [2.1.6] - 2026-08-31

### Fixed

- **Updater Doctor Summary Contract**: In `updater.py`, changed `_doctor` invocation to `agent-doctor --summary` (removing `--strict`), ensuring that `FAIL=0` with optional or undetermined checks (such as debug ports for closed browsers) cleanly exits with code 0 instead of triggering false-positive update abortion.
- **Update Notifier Import Cleanliness**: Removed unused `pathlib.Path` import in `update_notifier.py` to keep lint baseline fully clean.

## [2.1.5] - 2026-08-31

### Added

- **Cross-Platform Update Notifier & UI Prompt**: Added `nexgen tool update-notifier` (`nexgen_core.tools.update_notifier`) providing non-blocking startup and timer checks for new GitHub releases with native dialog prompts (Zenity on Linux, Win32 MessageBox on Windows) and 12-hour throttling.

### Fixed

- **Windows OpenCode Auth Discovery**: Enhanced `check_secrets_materialized` to support `%LOCALAPPDATA%/opencode/auth.json` on Windows alongside POSIX XDG candidates.
- **Durable Atomic Writing**: Integrated `os.fsync` and initial creation file descriptor mode flags into atomic write operations.

## [2.1.4] - 2026-08-31

### Fixed

- **Doctor Value Drift Verification**: Extended `check_secrets_materialized` to cross-validate decrypted provider keys in `secrets.env` against OpenCode's `auth.json` (comparing keys without leaking values in output), preventing silent false positives when files exist but carry mismatched credentials.

## [2.1.3] - 2026-08-31

### Fixed

- **Doctor Secrets & Credentials Drift Guard**: Added `check_secrets_materialized` to `Doctor.run_diagnostics()`, verifying that `secrets.env` and OpenCode's `auth.json` are present with restrictive 0600 permissions, ensuring automated detection of runtime credential drift and provider misconfigurations across devices.
- **Council TUI Utility**: Streamlined ANSI terminal progress rendering for council sessions without third-party dependencies.

## [2.1.2] - 2026-08-28

### Added

- **`nexgen mcp add <name> --targets <clis|all>`**: add a connector with one
  command instead of hand-writing YAML in the manifest. Validated before any
  write (safe name, one of `--command`/`--url`, http(s) scheme, single-line
  strings), atomic with backup + re-validation + rollback (the same write
  path `--adopt` uses, extracted so both share one implementation), refused
  for names already declared or retired, and secret-shaped `--env` values are
  rejected with the `${VAR}` reference they must use. `--lazy`/`--readonly`
  wire into the lazy proxy's fail-closed gate; entries mount by default
  (`tier: core`), because an add that reports success and mounts nothing is
  the worst of both worlds. `nexgen mcp list` shows what would render now.
- **Inline per-OS templating in the MCP manifest**: `{{ .os }}`, `{{ .home }}`,
  `{{ .vault }}`, `{{ .engine }}` and `{{ if eq .os "windows" }}A{{ else }}B{{ end }}`
  in manifest string values, expanded by the renderer and by the lazy proxy
  alike (one server definition, both dialects — the `windows:` whole-entry
  override stays for full swaps, templates cover the one-path-differs case).
  Unknown templates and variables fail the render closed: literal `{{ }}` in
  a CLI config is the quiet wrong the engine exists to prevent.
- **Distribution packages on every release**: the release workflow now builds
  sdist + wheel, attaches them to the GitHub release with `SHA256SUMS`, and
  can auto-update a Homebrew tap (`docs/release-packages.md`) and publish to
  PyPI. Both external channels are gated on their secrets and are visible
  skips until the maintainer registers them. The generated formula pins the
  release asset and reads the PyYAML resource digest from PyPI at build
  time. The README quick start no longer claims `uv tool install
  nexgen-engine` while the package is not on PyPI: it installs from the git
  URL and says so.

### Fixed

- **Council review round (2026-08-28, seats Luna/Kimi; Claude and Gemini seats
  unavailable): fixes from the cross-vendor review of everything since v2.1.1.**
  - `insert_server_stubs` (the shared `--adopt`/`mcp add` write path) is now
    locked (dedicated host lock), writes through a tmpfile + atomic rename,
    and rolls back atomically: a crash mid-write can no longer truncate the
    manifest, and two concurrent adds can no longer lose one entry.
  - The lazy proxy no longer fails OPEN on inline templates: only an import
    failure degrades to passthrough; a malformed template withdraws that
    single server from the index with the reason on stderr instead of
    spawning literal `{{ }}` text. The proxy also resolves `{{ .vault }}` /
    `{{ .home }}` with the same path resolvers the renderer uses.
  - A manifest the renderer cannot resolve is now BROKEN in the doctor (apply
    would fail the same way), not undetermined; `nexgen plan` reports a
    failing probe as drift with the reason, declares undetermined probes in
    its own output, and states `render would create <config>` for never-
    launched CLIs the manifest expects to configure (previously a falsely
    green `plan --check`).
  - `nexgen import --dry-run --apply` are mutually exclusive (the combination
    used to write despite `--dry-run`).
  - `mcp add` refuses a sensitive environment-variable NAME with a plain
    value (`PASSWORD=abc`), validates `${VAR}` references and `--auth-env`
    against real variable names, and refuses flag combinations that would
    have been silently dropped (`--auth-env` with `--command`, `--env` with
    `--url`). Empty `--targets` is an error, not a synonym for `all`.
  - PyPI publish uses `TWINE_PASSWORD` in the environment (never argv) and
    explicit `dist/*.tar.gz dist/*.whl` globs: `SHA256SUMS` is no longer
    inside the upload set.
- **leak-scan patterns re-synced across both copies** (public leak-scan and
  the maintainer's sanitize copy): the private `leak_hard` had drifted two
  lookbehind refinements behind, and the allow list gained the documented
  GitHub `@users.noreply.github.com` machine-identity form used by the
  release bot.

- **`nexgen plan`** (and `nexgen sync --dry-run` / `--check`): the plan of
  what an apply would change, computed read-only and network-free. `plan`
  exposes drift at exit 0, `plan --check` exits non-zero on drift for CI,
  `plan --json` dumps the plan with provenance. The plan reuses the doctor's
  read-only checks as drift probes instead of reimplementing them, and
  declares its own limits (no upstream check without a fetch; idempotent
  self-repair phases declared, not enumerated).
- **`nexgen import --from <cli>`**: manifest stubs generated from a live CLI
  config, on stdout by default (read-only), `--apply` to write with backup +
  validation + rollback. Stub entries are semantically validated before they
  are shown or written: unsafe manifest keys, non-http(s) URLs, multi-line
  commands/args/env values and auth forms that are not env references are
  refused on both paths.
- **`nexgen init --local`**: the no-conversation install for a single
  machine. Same code path as the guided installer with the answers already
  decided (profile MINIMAL, services LOCAL-ONLY): profile, `local` remote,
  seeded skill manifest, commands installed, first alignment, final doctor
  verdict. No questions, no secrets, no remote required.
- **MCP tool annotations** surfaced end to end: the lazy proxy carries the
  upstream `readOnlyHint/destructiveHint/idempotentHint/openWorldHint`
  through `lazy_list` (advisory only — the fail-closed confirmation gate
  still depends solely on the manifest's `readonly`/`readonly_tools`), the
  three meta-tools declare their own annotations, and every vault-library
  tool declares read-only or mutating.
- **`nexgen vault map --context <note> --hops N`**: the neighbourhood of one
  note on the wikilink graph (read-only BFS, resolves path/stem/title),
  capped neighbours, `--json` for agents.
- **Orphan-artifact check, WARN-only with allowlist** (`nexgen doctor`): MCP
  servers configured outside the manifest and skills materialized outside
  the manifest are now a WARN carrying the config path — never removed,
  never blocking. Legitimate orphans go into the manifests' own
  `orphans_allowlist` key (`"cli:name"` or bare name for MCP; skill names
  for skills). Out-of-manifest skills moved from UNDETERMINED to WARN so
  they stop appearing as a permanent undetermined state in the human report.

### Fixed

- **vault-library MCP: the read index now excludes `99-SECRETS` by default.**
  The write path already refused it, but the read index (search, read,
  related, map) indexed everything unless `EXCLUDE_PATH_PREFIXES` was set —
  and the first deployment never set it. Secrets recovery through search is
  exactly the path the vault's own rules forbid; the default is now the safe
  one and an explicit env still wins.
- **vault-library MCP: search snippets are redacted and bounded** (~200
  chars, labelled secrets, bearer forms, PEM/age blocks and long
  high-entropy runs masked as `[redacted]`). A snippet is orientation, not
  fidelity.

## [2.1.1] - 2026-08-27

### Fixed

- **Universal Event Sink multi-dialect and reasoning filtering**:
  - Multi-dialect JSONL transcript parsing (`extractFromRow`) supporting Antigravity (`type: "PLANNER_RESPONSE"` / `source: "MODEL"`), Claude, and Codex.
  - Aligned Antigravity `Stop` lifecycle hook structure in `hooks.json` to flat handler array per native Antigravity specifications.
  - OpenCode plugin: implemented turn-end snapshot on `session.idle` with strict whitelist on `type === "text"` parts and local SQLite (`opencode.db`) fallback.
  - Stripped reasoning / internal thinking blocks (`<think>`, `<thought>`, `[thought]`, `<reasoning>`) to prevent leaking chain-of-thought into voice TTS.
  - Unified session ID propagation across all runtimes (`COCKPIT_SESSION_ID || conversationId || session_id || sessionID`).

## [2.1.0] - 2026-08-26

### Added

- **Module hosting.** A repository carrying a `nexgen-module.yaml` at its root
  is a module: a machine picks it up with `nexgen modules add <path>`, and the
  engine installs and repairs what the manifest declares. Adding a module no
  longer means editing the engine.
- Manifest vocabulary for modules the catalog could not describe before:
  `provides` (shims, systemd units, runtime hooks, config files, a compose
  file) and `requires` (binaries, devices, groups, paths, free VRAM, and the
  `setup` command that provisions them). Every field is declarative; none of
  them runs module-supplied code.
- `scope: host | shared`. The state file travels between machines through the
  vault, so a flat map declares the same thing everywhere. A module bound to
  one desktop now says so, and `modules set` writes it under that host by
  itself. External modules default to `host`.
- `health`: a command that proves a module works, not merely that its files are
  present. Run by `nexgen doctor`, never by the guard cycle.
- `nexgen modules add|remove` for external modules, and `--here|--everywhere`
  as an explicit override of a module's declared scope.
- The guard cycle installs, repairs and uninstalls declared modules. A deleted
  shim or a disabled unit is drift like any other; a module declared `absent`
  is actually removed, and only files the engine generated are touched.

### Fixed

- **The event sink emitted the hook's own JSON as the reply.** A Claude Stop
  hook carries `{session_id, transcript_path, cwd, hook_event_name}` and no
  reply text at all, and the sink fell back to the raw buffer. It now reads the
  tail of the transcript and extracts the last assistant prose, skipping
  `isSidechain` rows, which are subagent turns and not the reply. With no prose
  it emits no text rather than something unreadable.
- The sink no longer lets a CLI's internal session id shadow
  `COCKPIT_SESSION_ID`. Consumers gate on the latter, so every event looked as
  if it came from a session nobody had marked vocal, and was dropped in
  silence.
- The sink's end-to-end test waited on `accept()` without a deadline. It did
  not fail, it hung, and took the rest of the suite with it.


## [2.0.5] - 2026-08-25

### Fixed

- Maintenance and bug fixes.

## [2.0.4] - 2026-08-24

### Changed

- **README reach optimization:** New `README.md` with comparison table (NeXgen vs AgentSync/mcp-sync/mcps-manager/dotfiles-ai), demo section (`nexgen info`/`shell`/`doctor`), dual quick-start (`uv tool install` + `git clone`), star badge, platform badges, `<picture>` WebP delivery, FAQ and architecture links; Italian content moved to `README.it.md` for SEO. Fixes `pyproject.toml` homepage (`matteopasseri407/NeXgen-Engine`) and adds `Repository`/`Issues`/`Changelog` URLs plus expanded keywords for GitHub/PyPI discovery.

### Fixed

- **Banner asset weight:** `assets/nexgen-architecture-banner.png` compressed from 986 KB to ~34 KB (palette + `optimize`) and shipped with `assets/nexgen-architecture-banner.webp` (~39 KB) for faster GitHub rendering and mobile LCP. Visual quality preserved via adaptive palette.

## [2.0.3] - 2026-08-23

### Fixed

- Maintenance and bug fixes.

## [2.0.2] - 2026-08-23

### Fixed

- **Canonical Windows Chrome profile resolution**: `get_profile_dir()` in `nexgen_core.tools.chrome` checks for `~/ChromeDebugProfile` before falling back to `AppData/Local/Google/Chrome/User Data/chrome-agent-debug`, maintaining parity with single-profile Windows setups on Chrome 136+.
- **Council unassigned Privacy role handling on non-GPU hosts**: `_parse_governor_role_tables` in `council.routing` recognizes `—` in top candidate slots for the local-only `Privacy` role as explicitly unassigned (`roles["Privacy"] = ()`) instead of raising a fatal `RoutingContractError`, allowing `council propose` to succeed on machines without local GPU models.

## [2.0.1] - 2026-08-23

### Fixed

- **Docker base image for vault-mcp**: bumped to `python:3.13-slim` matching the `requires-python = ">=3.13"` constraint in `pyproject.toml`.
- **PowerShell candidate slicing on Windows**: guarded slicing in `install.ps1` to prevent empty/duplicate argument injection when candidate array length is 1.
- **Council seat validation without local seats.yaml**: `_check_seat_allowed` in `proposal.py` now receives the loaded config and avoids exiting when `seats.yaml` is absent in clean test fixtures.
- **CI unit test CLI mocks**: added missing `shutil.which` mocks in `test_nexgen_council_routing.py` and `test_vault_groom.py`, and cleaned duplicated test definitions.

## [2.0.0] - 2026-08-22

### Added

- **Lazy MCP mounting contract**: a server is mounted only when actually used.
  The manifest declares `tier` (core = always), `enabled`, `lazy` and
  `lazy_targets`; the renderer keeps configs clean by removing servers that
  are no longer mounted. Fail-closed by default: a tool is mutating until an
  allowlist grants read-only (`readonly`/`readonly_tools`), and MCP tool
  annotations are never trusted.
- **The waiter (`lazy-mcp.py`)**: an MCP 2.0 index+load proxy, always mounted
  on every CLI with three meta-tools — `lazy_list` (live index, budgeted),
  `lazy_load` (full schema before the call), `lazy_call` (forward with the
  fail-closed gate, audit log, idle process sweep). It is the native deferral
  of Claude Code, for the CLIs that lack one.
- **Dependency provisioning (`deps:` contract)**: servers and skills declare
  `npx:`/`git:` pinned dependencies that are materialized lazily at first
  spawn (`${DEPS_WORKSPACE}`), checked offline-safe by the doctor, never
  installed eagerly, and never unpinned (`@latest` is refused).
- **Skills: always-lazy routing** through the generated catalog
  (`~/.agents/skills/INDEX.md`), the same `deps:` contract as MCP servers,
  and the new `upstream` origin for third-party skills (inventoried in the
  manifest, never vendorized).
- **Modules**: a canonical module catalog (`modules.yaml`: memory,
  semantic-rag, firecrawl, ocr, n8n, browser, council, sync) with per-machine
  state (`modules.state.yaml`, written only by `nexgen modules set`), an
  agent-driven install step in INIT.md (1.4b) and doctor checks; activating a
  module without its env gates is a reported error, not a silent default.
- **Public rules-vs-identity contract**: `AGENTS.md` holds only operational
  rules; a sanitized `agent-self.md` template ships with status validation
  in the doctor.
- **Council: pay-per-use gate** with interactive confirmation and per-seat
  usage recap; **Antigravity (agy) unblocked as a full seat** (oracle-mode
  flags, effort forwarding) and verified live.
- **`nexgen info`**: visual system status dashboard. **`nexgen shell`**:
  standalone operator shell.
- **Installing without an assistant already installed**, and transitional
  launchers with an observable expiry.
- **OAuth client id for remote MCP servers** (`oauth_client_id` in the
  manifest, public identifier only): the renderer emits it into OpenCode
  config from environment variables.

### Changed

- **The sync is resilient**: poisoned input goes to quarantine, and
  uncommitted work survives realignment instead of being clobbered.
- **The machine you develop on is no longer overwritten** by the sync, and
  the handover from the previous install is survived cleanly.
- **Running a pre-release is not a fault** reported every hour; oversized
  detail notes are WARN, not FAIL.
- **The README platform table is generated** and stops describing a specific
  laptop; add-on repositories are consistently named `NeXgen-addon-*`.
- **The council parses the governor v4 routing block** (channel columns,
  prescelto/rimpiazzo slots) instead of the stale legacy table.

### Fixed

- The waiter: engine-root resolution from the executing checkout, stdio
  hangs, Windows process-group termination, network guards, and the
  fail-closed mutating gate (Kimi review, BLOCKER).
- First end-user bug pass: additive Codex rendering, `--version`, the config
  setter, truthful push output, warning marks, instruction deduplication and
  tool programs.
- A sandboxed cycle could take the real machine's lock; GitHub skills were
  never cloned; errors wore a checkmark tick; line endings counted as
  differences; a config carrying the secret itself is refused.
- Council: `tokens`/`cost` can arrive as dicts and crashed the usage
  summation (found by the kimi seat).

### Security & Robustness

- **Escaped profile paths in `agent-chrome --heal` on Windows**: Sanitized single quotes when constructing PowerShell commands in `heal_chrome` (`nexgen_core/tools/chrome.py`) to prevent command injection or syntax errors when paths or user environments contain apostrophes or spaces.
- **Race-free 0600 file permissions on generated secrets**: Files holding operational secrets and environment variables (`.env`, `90-nexgen-stack.conf`) in `nexgen_core/stack/secrets.py` are now created directly with `0o600` permissions (`_write_restricted_text`), eliminating the race window where they were briefly world-readable under default umasks.
- **Cross-platform and user-scoped lock in `vault-mcp`**: The `vault-library` write lock now uses a user-scoped lock path in the system temporary directory with dual POSIX (`fcntl`) and Windows (`msvcrt`) locking support, preventing multi-user permission collisions and Windows import errors.
- **Safe argument splitting for manifest build commands**: Replaced naive whitespace splitting with `shlex.split` in `_run_build` (`nexgen_core/provision.py`) to correctly parse quoted arguments with spaces.

## [0.99.1] - 2026-08-17

### Fixed

- **Antigravity could not reach an MCP server that enforces protocol revision
  `2026-07-28`.** The bundled `mcp-remote` bridge predates the revision and
  never sends `Mcp-Method`, nor `Mcp-Name` when the body names a target, so a
  server enforcing it answers HTTP 400 to every request -- discovery included.
  The CLI then waits for a tool list that never arrives, which reads as a hang
  rather than the protocol error it is: `agy --print` timed out and the doctor
  reported a bare "behavioral probe timed out". `mcp-remote@0.1.38` is its last
  published version, so there is no upstream fix to wait for. The bridge now
  runs a loopback shim in front of it that derives the missing headers from the
  body it is already forwarding; everything else mcp-remote does (SSE, sessions,
  retries, OAuth discovery) is left alone. The shim binds `127.0.0.1` on an
  ephemeral port, and the bearer stays where it already was -- in the header
  mcp-remote sets, never in an argument and never in a config file.
- **The bridge crashed instead of reporting a child killed by a signal.**
  `process.constants` does not exist in Node, so the exit handler threw
  `TypeError: Cannot read properties of undefined (reading 'signals')` every
  time the child died from a signal. The table comes from `node:os` now.

### Changed

- **The doctor names the MCP server that hung the Antigravity probe**, in both
  twins, instead of only reporting that the probe timed out. A bare timeout says
  the CLI hung but never which server hung it, which is the one fact needed to
  fix it. agy's own log lists the servers it is still waiting on: the probe
  passes `--log-file` and reads only those names out of it. Nothing else from
  the log is echoed.

## [0.99.0] - 2026-08-16

### Added

- **`render.py --dump-config`** (read-only): replays the full configuration
  pipeline, one view per CLI, with every value annotated by the layer that
  produced it (`manifest`, `manifest + live-additive (...)`,
  `live-extra (not in manifest)`). Never writes, never touches the
  merge/write functions -- a pure replay of the same path the writers use
  (`os_view` -> `r_<cli>` -> preserve per-server -> keep-extras). For
  debugging ("why is my config different from expected?"), onboarding, and
  support tickets: attach the output and each value carries its source.
- **Doctor check "MCP orphan backstop"** (WARN-only, both twins): reports
  MCP servers mounted in a CLI's live config that have no source left in the
  manifest (leftovers from a retired server or a hand edit). Never removes
  anything: removal stays an explicit user action via the adopt/reset
  onboarding flow. First real catch on this machine: a leftover `node_repl`
  server in the Codex config.

### Changed

- **Configuration layer order is now documented and pinned**
  (`docs/sync-contract.md` -> "Configuration layer order" + regression
  tests): canonical manifest -> per-OS `windows:` override -> path
  placeholder expansion -> shim normalization -> runtime env expansion ->
  live additive preservation. Two behaviors are now explicit and verified:
  `env` is treated as one manifest-declared unit (a client-side env overlay
  is applied by the client at runtime, never merged into the generated
  config), and secret-named placeholders (`*TOKEN*`, `*KEY*`, ...) are never
  materialized even when the env var is set.
- **`seats.yaml.example` reads as a neutral product template.** The council
  seat-picking guidance no longer references the maintainer's own
  subscriptions; it now states the general criteria (prefer existing
  flat-subscription CLIs, cross-vendor review, zero-retention preference).

### Notes

- Playwright bump to 0.0.79 remains tracked as a dedicated task (see the
  maintainer's private plan note "nexgen-playwright-0.0.79-bump-plan"): the
  0.0.79 bundle refactored the shared-browser lifecycle and the
  CDP-disposal safety patch needs a re-engineered guard plus
  process-identity acceptance tests before it can land. Not urgent: the MCP
  protocol is unchanged, 0.0.78 works, and the doctor is green.

## [0.98.9] - 2026-08-16

### Changed

- **Firecrawl MCP bumped to `firecrawl-mcp@3.24.0`.** The reviewed upstream
  pin in `manifest.yaml` moves from 3.22.3: tool names are unchanged
  (`scrape`, `search`, `map`, `crawl`, `extract`), `firecrawl_developer_search`
  is new, and the `firecrawl_research_*` tools keep their names. `extract` is
  deprecated upstream (warnings only, still served) -- the engine's own
  docs/skills use `scrape`/`search`/`map`/`crawl`, so no public recipe
  changes. The pin is mirrored in `03-INFRA/firecrawl.md` and the manifest
  validation fixtures.

### Notes

- **Playwright stays at `@playwright/mcp@0.0.78`.** The 0.0.79 bump was
  attempted and rolled back: upstream refactored the shared-browser lifecycle
  (no more `backend.browserContext`), so the wrapper's CDP-disposal safety
  patch (the one that keeps an attached personal Chrome from being closed on
  client disconnect) fails its own unsafe-partial-patch guard. Bumping safely
  requires re-engineering that patch against the new bundle shape -- tracked
  as a dedicated task, not a pin edit.

## [0.98.8] - 2026-08-16

### Fixed

- **`agent-doctor.ps1` now anchors every content check to the resolved data
  root (`$VaultData`, the same `AGENT_VAULT_DATA` -> `KNOWLEDGE_VAULT_PATH`
  -> default chain the bash twin has used all along).** Five checks were left
  on `$Vault` during the split-topology fix of v0.98.3: the detail-notes
  budget, the load-on-demand pointer integrity, the vault-map backstop, the
  Mode gate, and the engine-pin read. On a split install (engine root and
  vault data in two different places) the Windows doctor scanned the wrong
  tree and reported false WARNs, ignored the declared Mode, and never saw
  the pin. The twin `.sh` already used `$VAULT_DATA` for all five.
- **`vault-groom.ps1` resolves Python like every other Windows twin instead
  of calling a bare `python`.** The audit gate (the step that can quarantine
  a bad clone and refuses a promotion) used a naked `python $AuditScript`,
  which fails with a cryptic error on a machine whose only `python` is the
  disabled Microsoft Store alias - after the user already confirmed with
  "yes". It now walks `py -3` -> `python3` -> `python` with a version probe
  and exits 2 with a clear message if none exists.
- **Four `.ps1` twins stop swallowing their real exit code under PowerShell
  7.3+.** `agent-sync.ps1`, `nexgen-update.ps1`, `council.ps1` and
  `agent-chrome.ps1` set `$ErrorActionPreference = "Stop"` without the
  `$PSNativeCommandUseErrorActionPreference = $false` guard the rest of the
  repo already uses (model: `vault-push.ps1`). Under pwsh 7.3+ a native
  command's non-zero exit became a terminating error, so `exit $LASTEXITCODE`
  was never reached and the wrapper always reported exit 1 with extra error
  text. No-op on Windows PowerShell 5.1.
- **Windows MCP configs route npm shims through `cmd.exe`.** `render.py`
  resolved `npx` to `npx.cmd` but left it as the emitted `command`; MCP
  clients that launch stdio via `CreateProcess` (native codex, antigravity)
  cannot run a `.cmd` shim (WinError 193), so the firecrawl, filesystem and
  memory servers silently failed to start in those CLIs. The generated
  config now uses `cmd.exe /d /s /c npx.cmd ...` for every resolved
  `.cmd`/`.bat`, the same contract `council.py`/`routing.py` already apply
  to their own subprocesses.
- **`render.py` honors `CODEX_HOME`.** Three codex paths were hardcoded to
  `HOME/.codex/config.toml` while `council.py` and `routing.py` already
  resolved `CODEX_HOME`; with the variable set, `--write` reported "WRITTEN"
  to a file Codex never mounts and the doctor's diff compared the wrong file.
  A shared `_codex_config_path()` now backs all three.
- **`agent-chrome.ps1` recognizes the profile owner case-insensitively.**
  The owner probe used an ordinal `Contains` on `--user-data-dir=$Profile`;
  Windows paths are case-insensitive, so a profile launched with a different
  case was not recognized and a second Chrome started instead of `--ensure`
  handing off.
- **`firecrawl-local.ps1` writes BOM-less UTF-8 and reports API errors
  cleanly.** `-Encoding utf8` under Windows PowerShell 5.1 writes a BOM that
  breaks downstream parsers on `-o` output; the write is now BOM-less
  UTF-8. API failures in `scrape`/`search` (401/500) no longer dump the raw
  PowerShell exception but a one-line message naming the endpoint and the
  two env vars to check.
- **Windows home-dir leak patterns cover every drive and both separators.**
  The anti-leak gate matched only paths under the C: drive Users directory; a
  path on another drive or with forward slashes passed clean. Patterns are now
  `[A-Z]:[\\/]Users[\\/]`,
  mirrored in the vault copy. (`leak_patterns.yaml` still lives in both
  places; rules must stay identical.)
- **`agent-doctor` makes the Antigravity probe model configurable.** The
  behavioral probe hardcoded "Gemini 3.5 Flash (Medium)" in both twins; if
  that model is renamed or absent the probe fails with a misleading FAIL
  instead of a skip. `NEXGEN_AGY_MODEL` overrides it in both `.ps1` and
  `.sh`.
- **`council.py`'s OpenCode cost probe goes through the Windows command
  wrapper.** It was the one subprocess in the project not wrapped by
  `_windows_command_argv`; on Windows with an npm `opencode` shim the probe
  failed silently to `{}` and the cost-based seat ordering was skipped
  without warning.
- **The two guardrail adapters spawn the guardrail body with
  `process.execPath` instead of a bare `node`.** With a portable Node
  install outside PATH, the hooks degraded to "ask" on every command; now
  they use the Node that is running the adapter itself.
- **`playwright-human-safe.mjs` retries its atomic rename on Windows
  locks.** Two MCP clients patching Playwright in parallel (or an IDE with
  the bundle open) raised `EPERM` on `fs.renameSync` and lost the server;
  the rename now retries with backoff for 3 s before giving up.
- **`vault-groom.ps1` switches the console code page to UTF-8, not just
  .NET's encoding.** On a legacy console (CP 850/437) the grooming tranche
  with accents/em dashes rendered as mojibake; `SetConsoleOutputCP(65001)`
  is now called best-effort (no-op under Windows Terminal).

### Changed

- `INIT.md` now states the OS command equivalents up front (both languages):
  every `python3 ...` in the guided flow is for Linux/macOS, Windows uses
  `python`/`py -3`, and `.ps1` twins replace `.sh` scripts. The
  `vault-map` skill doc carries the same note.

## [0.98.7] - 2026-08-16

### Fixed

- **The Windows doctor no longer FAILs healthy hosts for three
  PowerShell-5.1-only bugs.** (1) Inline `python -c` code used double
  quotes, which PS 5.1 strips when passing arguments to a native exe:
  a valid `opencode.json` was reported as invalid JSON/JSONC. The code
  now uses single quotes. (2) The vault-library URL derivation piped the
  native call into `Select-Object -First 1`, which closes the pipe after
  the first line and kills the child before it reports its exit code
  (`$LASTEXITCODE = -1`): the endpoint was flagged "cannot be derived"
  even when real. Output is now captured in full first, then trimmed,
  and the same capture-first shape applies to the vault-map backstop and
  the out-of-manifest skills count. (3) `$HomeDir` now honors an
  explicit `$env:USERPROFILE` before falling back to the OS profile,
  matching the bash twin's `$HOME` semantics: a redirected home (test
  sandbox, session profile) is inspected instead of the real user's
  `~/.config`, `~/.claude`, `~/.codex` and `~/.gemini`.

### Changed

- **"Claude is not authenticated" is now a WARN, not a FAIL**, in both
  twins, matching the existing OpenCode/Codex/Antigravity treatment of
  absent CLIs: a logged-out Claude is a host-local state, and it was the
  one FAIL a machine could not clear without an interactive login.
  `agent-sync --require-ready` and `nexgen-update` compare FAIL counts,
  which only go down.

## [0.98.6] - 2026-08-16

### Fixed

- **The failed Logon scheduled task is no longer retried every cycle.**
  The Logon trigger of the sync task fails with `ERROR_ACCESS_DENIED`
  on some Windows builds (quoted `/TR` handling in `schtasks.exe`), and
  the guard retried that `/Create` every 30 minutes forever, keeping the
  Defender `Trojan:Win32/Commando.A!ml` signal alive even after the
  idempotence fix for the main task. The failure is now remembered per
  wrapper-hash: first run attempts once, later runs with an unchanged
  wrapper skip the `/Create` entirely (the Startup-folder VBS copy still
  covers logon), a changed wrapper retries.

## [0.98.5] - 2026-08-16

### Fixed

- **The Windows scheduled-task guard no longer re-creates an unchanged
  task every cycle.** `agent_sync.py` re-ran `schtasks.exe /Create /F` for
  the "KnowledgeVault Agent Sync" tasks on every guard run (every 30
  minutes), rewriting identical definitions. Windows Defender's behavioural
  engine flags that exact persistence pattern (recurring schtasks + hidden
  VBS wrapper + PowerShell `-ExecutionPolicy Bypass`) as
  `Trojan:Win32/Commando.A!ml` -- a false positive on the engine, but a
  legitimate-looking signal: a routine that rewrites its own scheduled
  task on every cycle is how real trojans persist. The task is now queried
  with `schtasks /Query /XML` (locale-independent) and rewritten only when
  the wrapper path differs or the task is absent; a content-only wrapper
  update needs no rewrite because the scheduler executes the file at the
  recorded path. Regression test proves an unchanged task triggers zero
  `/Create` runs.

## [0.98.4] - 2026-08-15

### Changed

- **No commercial license is offered anymore.** `COMMERCIAL.md` no longer
  describes how to request a paid commercial license: the project is
  noncommercial only, and the noncommercial condition carries into
  derivatives (already true under PolyForm Noncommercial 1.0.0). README,
  INIT, docs/team and docs/org-deployment now say "not licensed" instead of
  "ask for a license". An eventual company-specific product would be
  written from scratch, outside this repository.

### Fixed

- **Every `.ps1` is ASCII-pure (or UTF-8-with-BOM), so Windows PowerShell
  5.1 can never misparse one again.** `agent-doctor.ps1` (and four other
  `.ps1` twins) were UTF-8 without BOM, and PS 5.1 decodes a BOM-less
  `.ps1` as ANSI/cp1252: the bytes of an em-dash (E2 80 94) spell a smart
  closing quote that the parser treats as a string delimiter, making the
  whole file fail to parse with "Token '}' unexpected". `nexgen-update`
  then died in its pre-upgrade doctor step on every Windows machine from
  v0.98.0 to v0.98.3, and the Linux pwsh-7 lint job could never see it. A
  cross-platform byte check (`test_every_repo_ps1_is_ascii_pure_or_utf8_bom`)
  now locks the invariant in on every runner.

## [0.98.3] - 2026-08-15

### Fixed

- **`agent-sync` no longer destroys a hand-written file at a link target
  (POSIX).** `make_link()` backed up a real file before replacing it with a
  symlink on Windows only; on POSIX the file was unlinked with no backup, so
  a hand-edited `~/.codex/AGENTS.md` or a manually configured
  `mcp_config.json` was silently lost. The backup now runs on every
  platform, is deduplicated (an identical `.bak` is not re-created), is
  bounded (the three newest backups are kept), includes the PID in the name
  so concurrent sync runs cannot collide, and a failed backup now reports
  itself through a callback instead of looking like "nothing to do".
- **The Council no longer hangs forever when a seat closes its output and
  lingers.** `run_seat`'s `proc.wait()` after stdout EOF had no timeout, so
  a seat that flushed its answer and stalled in teardown blocked the round
  indefinitely. The wait is now bounded by the seat's remaining budget
  (with a 10s grace), the process is killed on expiry, and a complete
  verdict that already arrived is still returned instead of being thrown
  away. A truncated or missing output file degrades to a clean
  `partial_timeout` diagnostic, never an unclassified crash.
- **`agent-now` on Windows reports NTP state without parsing localized
  text.** `w32tm` labels and values are translated ("Sorgente:",
  "Orologio CMOS locale", ...), so the old `Source:` regex left the report
  on "unknown" (or worse, a false "yes" on non-English Windows). The check
  now reads the W32Time registry `Type` (untranslated enum) and the
  Time-Service event log (numeric event IDs): last known state decides
  between synchronized / desynchronized, transient "cannot reach" events
  are ignored, and the service's start type (not its transient Running
  state) drives `ntpEnabled`.
- **`agent-open-folder` on Windows opens folders with spaces and drive
  roots.** PS 5.1 does not quote `-ArgumentList` items, so explorer.exe
  split paths containing spaces, and hand-rolled quoting broke on trailing
  backslashes. The folder is now opened via `Invoke-Item -LiteralPath`
  (ShellExecute, no command-line parsing at all).
- **`vault-groom` resolves the vault target the same way on both
  platforms, and refuses to groom a missing tree.** The PowerShell twin
  ignored `AGENT_VAULT_DATA`/`KNOWLEDGE_VAULT_PATH` and could groom the
  wrong (or nonexistent) tree on split-topology installs; the bash twin
  ignored `KNOWLEDGE_VAULT_PATH`. Both now use the same resolution chain
  as `agent_sync.py`, print which variable won and where it points, warn
  loudly on conflicting variables, and exit 3 before any
  rename/move/delete when the resolved target does not exist. Path
  validation is wrapped so an illegal path value produces the friendly
  message, not a raw .NET traceback.
- **The OpenCode guardrail plugin registers with a valid file URI on
  Windows.** The old `file://` + backslash spelling (`file://C:\...`)
  parsed with host `C:` and backslash path characters, so the plugin
  could not load while the permissive posture was still applied. The
  entry is now `Path.as_uri()` (three slashes, forward slashes), existing
  legacy spellings are migrated in place, repeated entries are
  deduplicated, and non-path entries are never resolved against the
  process working directory.

## [0.98.2] - 2026-08-15

### Fixed

- **`firecrawl-local status` no longer prints the API key.** When
  `FIRECRAWL_API_KEY` was set, the shell expansion `${VAR:-default}` echoed
  the actual key value after the `env FIRECRAWL_API_KEY` label, landing the
  real key in stdout and any log that captured it. The auth line now prints
  only the label; the twin `firecrawl-local.ps1` already behaved correctly.
- **MCP wrapper processes no longer linger after their child dies by
  signal.** `mcp-http-bridge.mjs` and `playwright-human-safe.mjs` re-sent the
  child's termination signal to themselves from the `exit` handler, but the
  forwarding handler registered for the same signal consumed it and returned,
  leaving the wrapper alive forever. The listener is now detached before the
  re-signal, and a truthful `128+signal` exit code is set first so a signal
  with an "ignore" default disposition (SIGPIPE) still reports the child's
  fate instead of a fake 0.
- **`agent-chrome --ensure` with no further arguments no longer opens a
  phantom tab.** The PowerShell argument slice `[1..(Count-1)]` on a single
  argument produced the descending range `1..0`, keeping `--ensure` in the
  list, which was then passed to Chrome as a stray positional. Replaced with
  `Select-Object -Skip 1`.
- **`agent-sync` no longer mistakes Windows junctions for unlinkable
  state.** `vault_skills()` used `Path.is_symlink()`, which is `False` for
  directory junctions, so a broken whole-root junction made the apply crash
  instead of being repaired. The new broken-junction-only predicate repairs
  exactly the recoverable state and leaves working junctions and cloud
  placeholder folders untouched.
- **`agent-doctor` no longer reports a permanent FAIL for Codex and
  Antigravity on a machine where they were never installed.** Both twins
  now emit a WARN for a genuinely missing instructions file on an absent
  CLI, matching the existing OpenCode treatment. A present-but-divergent
  file still fails hard regardless of PATH.
- **`agent-sync guard` skips are now visible in the journal.** When the
  host-wide lock was held past the wait window, guard exited 0 having done
  nothing and looked identical to a successful run in `journalctl`. The skip
  now prints to stderr.
- **`_process_running()` detects npm-installed CLIs on Linux.** Claude Code
  installed via npm runs as `node`, so `pgrep -x claude` missed it and
  `mcp-gen` rewrote `.claude.json` while Claude was live. The check now falls
  back to matching `node` processes by name, mirroring the Windows branch.

## [0.98.1] - 2026-08-14

### Fixed

- **A web app started from the dock no longer kills the shared browser's CDP
  port.** The first Chrome process to open the shared profile decides whether
  `:9222` exists for the rest of the session, and Chrome's generated
  `chrome-<app-id>-<profile>.desktop` launchers called the Chrome binary
  directly, with no debugging port. Starting WhatsApp or n8n before the browser
  therefore won that race, and every later launch — `agent-chrome` included —
  degraded to a single-instance IPC handoff, which cannot add a port to a
  running browser. The whole shared-browser lane then stayed dead until Chrome
  was restarted, silently: the web app opened perfectly, only the agents were
  locked out. `agent-sync` now rewrites those `Exec=` lines to the launcher,
  and re-applies the repair on every `guard` run because Chrome regenerates the
  files on each web-app install or update.
- **Clicking the Chrome icon opens a window again.** A bare `agent-chrome` meant
  "make sure the browser exists" and exited 0 when CDP answered, so with a
  windowless Chrome holding the port the click did nothing at all and the
  desktop recorded a successful launch.
- **An installed web app is no longer driven as a general browser.** A shared
  Chrome exposes web apps over CDP as ordinary page targets, so Playwright MCP
  adopted whichever it enumerated first as the current tab and would navigate
  the user's application window away from what they had open.
- **A web-app launcher path containing a space produced an unparseable `Exec`
  line.** Quoting used POSIX single quotes; the Desktop Entry Specification
  requires double quotes with `"`, backtick, `$` and `\` escaped.

### Added

- **`agent-chrome --ensure` and `--heal`.** `--ensure` is the idempotent "make
  sure the shared browser is up" call that opens no window, which is what a
  bare call used to do. `--heal` restarts a Chrome that already lost the CDP
  race, the one state a handoff cannot repair. Both dialects.
- **`agent-doctor` reports the shared-browser race.** It flags both the live
  state — a Chrome holding the profile without CDP — and its structural cause,
  a web-app launcher that calls the browser binary directly.

### Changed

- **A bare `agent-chrome` now always hands off to Chrome**, so a desktop
  activation always produces a window. Callers that wanted the old no-window
  behaviour should use `--ensure`.
- **`agent-sync` rewrites the `Exec=` lines of Chrome's generated web-app
  launchers** on Linux, and `--class=Google-chrome` is no longer forced on an
  `--app-id` launch so each web app keeps its own window class and dock icon.
  Declared in `docs/what-gets-written.md` and reverted by `docs/uninstall.md`.
- **The Playwright wrapper separates using a web-app window from adopting it.**
  Pages are classified by `display-mode`, so no per-application URL list is
  maintained. An app window stays listed and can be selected deliberately — an
  open WhatsApp window is the right place to send a WhatsApp message — but it is
  never adopted implicitly as the current tab and cannot be navigated off its
  own origin.

## [0.98.0] - 2026-08-06

### Fixed

- **`render.py --revert` can restore an OpenCode config again.** The backup was
  validated as strict JSON or TOML with no `.jsonc` branch, so the commented
  backup `render.py` had just written was rejected as corrupt by the command
  whose job is to restore it. Because that check runs before the "file is
  absent" branch, `--reset opencode` followed by `--revert opencode`, the
  documented undo pair, left the config unreachable rather than un-reverted.
- **leak-scan now catches PKCS#8 private keys.** The PEM pattern listed only
  the `RSA`, `OPENSSH`, and `EC` headers, so a key with no algorithm word,
  which is what `openssl genpkey` emits by default and what a GCP
  service-account JSON carries, passed the gate.
- **leak-scan now reads files Git classifies as binary.** Both automatic lanes,
  the pre-commit hook and the CI `--commit-range` gate, omitted `--text`, so
  Git printed "Binary files differ" with no added lines and the scan exited
  clean on a blob that carried a secret. The manual `--tree` mode was
  unaffected.
- **`vault-push` commits only the files it was given.** `git add` was scoped to
  the named paths but the emptiness probe and the commit were not, so anything
  already staged by the caller was swept into a commit whose message named a
  single file. The engine-pin write goes through this path and is documented as
  carrying only that file. Other staged entries now stay staged.
- **A failed `nexgen-update` no longer leaves a half-merged tree.** A conflicted
  merge raised past every cleanup path, parking conflict markers inside
  `AGENTS.md` and the generated CLI configs, which are the files the CLIs read
  as instructions. The merge is now rolled back before the failure is reported.

### Changed

- **Release tags are cut by the maintainer, and CI refuses unsigned ones.**
  `release.yml` no longer creates the tag on a runner. It triggers on a pushed
  tag and rejects anything that is not an annotated object carrying a signature
  block, so an unsigned release cannot reach the Releases page. Cutting a
  release is now `git tag -s vX.Y.Z -m "Release vX.Y.Z" && git push origin
  vX.Y.Z`. A warn-only `release-pending` job on `main` reports when `VERSION`
  runs ahead of the newest tag, which is the risk the previous auto-tagging
  covered.
- **`SECURITY.md` now describes the repository as it is.** It claimed every tag
  from `v0.3.1` onward was signed; fourteen were not, including the twelve
  consecutive releases from `v0.93.0` to `v0.97.6` that a CI runner tagged
  without a key. It also presented branch protection on `main` as active when
  the branch was unprotected. Protection is now configured, and the signing
  section lists the real gaps instead of asserting a clean history.

## [0.97.6] - 2026-08-01

### Fixed

- **Claude seats now enter Governor proposals when the CLI can select their
  declared model.** Council checks the installed Claude CLI for explicit
  `--model` support, plus `--effort` when a seat requests it. The actual
  invocation uses JSON output and verifies `modelUsage`, so a missing model
  identity or a silent provider fallback stops the run.

## [0.97.5] - 2026-08-01

### Fixed

- **The bare updater now discovers the normal Vault data root.** Without
  exported variables, `nexgen-update` now follows the same path priority as
  the rest of the engine: `AGENT_VAULT_DATA`, `KNOWLEDGE_VAULT_PATH`, then
  `~/KnowledgeVault` when it is a Git checkout. A split installation can no
  longer be mistaken for a single clone merely because the command was opened
  from a fresh terminal.

## [0.97.4] - 2026-08-01

### Fixed

- **The updater now respects both supported Git topologies.** A split
  consumer engine remains fast-forward-only, while the default single clone
  may create a normal merge commit to preserve legitimate private data commits
  that do not overlap the released engine files.
- **A split consumer's private engine pin advances with the release.** When
  `99-INDEX/ENGINE-PIN.txt` already exists, `nexgen-update` requires
  `vault-push`, shows the pin update in its confirmation plan, and commits only
  that mechanical file before provisioning. A missing publisher or failed pin
  publication stops visibly instead of leaving doctor with a permanent version
  mismatch.
- **Single-clone merges validate Git identity before confirmation.** An install
  that needs a merge commit now reports the missing `user.name` or `user.email`
  before moving anything.

## [0.97.3] - 2026-08-01

### Added

- **`nexgen-update` is now a real cross-platform terminal command.** The
  provisioner installs a POSIX launcher plus native PowerShell and CMD
  launchers, all backed by one Python updater. `--check` does not move the
  branch or installed files, while a real update shows the exact tag and
  changelog, requires confirmation, merges only as a fast-forward without
  detaching `HEAD`, provisions the generated layer and compares the doctor
  before and after.

### Fixed

- **A dirty split data clone now blocks before the engine ref moves.** The
  updater checks both the consumer engine clone and `AGENT_VAULT_DATA`, so a
  personal note or untracked file cannot leave the machine half-upgraded.
- **Doctor's `run: nexgen-update` advice now names an executable that exists.**
  The chat skill remains available as `/nexgen-update`, but the bare command is
  no longer an undocumented manual procedure disguised as a launcher.

## [0.97.2] - 2026-08-01

### Fixed

- **Council now reads the current Governor output.** The public Governor emits
  one `Slot | Modello | CLI | $ | Motivo` table per role, while Council still
  expected the retired flat table and stopped at `routing-status`. The resolver
  now parses the per-role format, preserves its fallback order, and represents
  an explicitly unassigned role without borrowing candidates from another role.
- **The same model on two CLIs no longer collapses into one route.** Governor
  candidates carry both model identity and CLI into the local resolver. A legacy
  document without CLI metadata still works when the mapping is unique, but
  fails closed with a diagnostic when several CLIs match.
- **Malformed routing documents fail closed more consistently.** Exact Governor
  headings are required, duplicate roles and candidates are rejected, and only
  a date-shaped build suffix can map to a stable routing ID. Without a Governor,
  declared `agy` seats are shown as disabled instead of being presented as an
  invocable choice.

### Changed

- **Missing zero-retention is warning-only.** Seats with
  `zero_retention: false` remain visible and runnable. Council marks them in
  proposals and status output, then warns on stderr immediately before the
  provider call. The old flag and preference command remain accepted as no-op
  compatibility shims.
- **Optional reference projects are linked from the main documentation.**
  Council still works from `seats.yaml` alone. Users who want dynamic routing can
  add the public LLM Model Routing Governor. The semantic-search section now
  links the public Hybrid RAG implementation as well as the in-repo recipe.

## [0.97.1] - 2026-07-31

### Fixed

- **The shipped grooming playbook created four broken wikilinks in every
  install.** It illustrated the syntax in prose — a bare double-bracket
  example inside backticks, four times, in sentences about repairing links —
  and `vault-map.py` deliberately does not strip inline code spans, because
  backtick-wrapped wikilinks are a legitimate way to link in a real vault. So
  an *example* was indistinguishable from a live edge: four phantom broken
  links that no note could ever satisfy, reported by `agent-doctor` on every
  run since the check shipped. A WARN nobody can clear is how people learn to
  ignore WARNs — the same lesson as 0.95.2, one layer up. The prose now says
  "wikilink" as a word, and a new test scans this repo's own shipped docs with
  the very tool it ships and fails the build on the next one.

## [0.97.0] - 2026-07-31

Three reports from people running the engine rather than building it.

### Fixed

- **The seven starter commands never existed on any fresh install.** `README.md`
  says they ship with the engine, each one is vendored and tested — and nothing
  ever created the `skills.manifest.yaml` that turns them into runtime views.
  `skills-sync.py` printed "manifest not found ... skipping" to stderr and
  exited 0, `INIT.md` told the installing agent there were no base skills and to
  skip the step outright, and the doctor's only signal was "no managed skill
  (fresh install)" — worded as normal. Five cold installs shipped without
  `/vault-doctor` or `/nexgen-update`, the second being the only upgrade path a
  non-technical user has.
  `agent-sync` now seeds the manifest from the shipped
  `skills.manifest.yaml.example`, and only ever when the file is absent
  entirely: an existing manifest is never rewritten, so emptying it
  (`skills: {}`) is a permanent opt-out, and a split engine/data topology whose
  skill bodies live in the other clone is left alone rather than handed seven
  entries that resolve to nothing. `INIT.md` no longer contradicts the README.
- **`agent-chrome` on Windows never reused the shared browser.** The POSIX
  launcher probes `127.0.0.1:9222` and exits cleanly when the shared Chrome is
  already up — that is the whole reuse rule in `03-INFRA/agent-browser-cdp.md`.
  The PowerShell twin, added in #46, never had the probe: a bare `agent-chrome`
  started a second Chrome process every time and blocked its caller until the
  user closed the window. Both launchers also pass `--no-first-run` now, so
  Chrome's first-run flow on the freshly created CDP profile cannot steal focus
  from an agent that was told to start the browser without asking.
  (Reported against 0.96.0 as a regression; it is not one — the file never had
  the branch. `--profile-directory=Default` was in the same report and is
  deliberately not added: it names the directory Chrome already uses.)

### Added

- **The doctor says when the VPS is behind.** A Cloud-Server install is two
  installs: upgrading a workstation clone also moves `03-INFRA/deploy/`, but the
  server keeps running the containers it was last deployed with, and nothing
  said so — the maintainer redeployed by hand every release and an end user had
  no way to know it was a step at all. `agent-doctor` (both twins) now reads the
  version `vault-mcp` reports on its own unauthenticated root route and compares
  it with the source in this clone: `vault-mcp on the server is X but this
  engine ships Y`. A WARN, never a FAIL — when to restart services that live
  agents are writing through is the owner's call. `docs/upgrade.md` gained the
  Cloud-Server half it never had, `03-INFRA/deploy/README.md` gained the
  redeploy runbook it points at, and `/nexgen-update` now names the server half
  without offering to do it.
- **The doctor says when the starter commands are missing**, by name and with
  the command that installs them, instead of leaving it to a WARN about managed
  skills that reads as a normal fresh install.

## [0.96.0] - 2026-07-31

### Fixed

- **`agent-sync apply` failed for as long as Claude Code stayed open.** The
  provisioner deliberately does not rewrite `.claude.json` under a running
  Claude, but the drift that leaves behind was still counted against the run
  that chose to leave it: one global counter, read off the renderer's
  human-readable summary line, could not express "this CLI was skipped on
  purpose". With Claude open and any pre-existing drift in its config, every
  apply reported failure and re-running never helped.
  `render.py` gained `--json`: the same scan, the same exit codes, reported per
  CLI instead of as one total. The human report is produced by the same
  function and is unchanged. `agent-sync` now excludes exactly what it skipped
  and nothing else — drift on any other CLI still fails, and so does Claude's
  own drift once Claude is closed — and says out loud what it deferred.

### Added

- `render.py --json`, with the default diff: a machine-readable per-CLI drift
  report. Written because the alternative was parsing a report meant for
  people on the code path that decides whether a sync passed.

## [0.95.2] - 2026-07-31

### Changed

- **A bypass posture without a guardrail is a WARN, not a FAIL.** Nobody reaches
  that state by accident: it exists only because the instance manifest
  deliberately declares the posture for a CLI and no guardrail hook targeting
  it. That is a standing choice, not a fault. As a FAIL it could never be
  cleared, so the doctor stayed permanently red, `agent-sync apply` could never
  report `READY`, and the alert channel fired on every run — which is precisely
  how a real FAIL stops being read. It is still reported on every run, by name,
  per CLI.

## [0.95.1] - 2026-07-31

### Fixed

- **The guardrail adapters made every ordinary command ask for confirmation.**
  A Claude PreToolUse hook permits a tool by exiting 0 and writing nothing; it
  only speaks up to deny. Both new adapters read that silence as unparseable
  output and fell back to asking, so on OpenCode and Antigravity a posture
  that removes confirmation prompts quietly reinstated them for everything
  except the commands the guardrail actually blocks. Found by running the
  installed adapter against a real guardrail body rather than a test double,
  which is now what the suite does for the allow path too.

## [0.95.0] - 2026-07-31

A pass over what a stranger meets in the first five minutes, plus the
provisioning failure that let a whole CLI stay unconfigured forever.

### Added

- **The guardrail reaches OpenCode and Antigravity.** Until now a posture that
  removed every confirmation prompt was only ever backed by a brake on Claude,
  because Claude was the only CLI whose pre-execution hook this engine knew how
  to speak. A manifest guardrail hook can now target `opencode` and
  `antigravity` too: a thin engine-owned adapter per CLI translates their
  native hook contract to and from the same stdin/stdout shape a Claude
  guardrail body already speaks, so one guardrail body serves every CLI and
  the dangerous-command logic is never duplicated. The ordering that matters
  is unchanged and now applies to all three: if a declared guardrail cannot be
  installed, the no-prompt posture for that CLI never reaches disk.
  Codex is deliberately excluded. Its hook mechanism gates every hook behind a
  per-hash trust prompt that a provisioner cannot satisfy on its own, and the
  alternative — passing its bypass-trust flag — would install a brake that only
  looks like one. Declaring a Codex guardrail is a hard manifest error rather
  than a half-working install.
  The adapters fail closed: a sidecar that exists but cannot be parsed falls
  back to asking for confirmation, never to allowing, and a guardrail body that
  crashes or answers nothing usable does the same. The OpenCode plugin
  registers its handler whether or not any guardrail is configured yet, so a
  session already running when the guardrail is installed is covered from its
  next command rather than never.
- Permission posture renderers for Codex, OpenCode and Antigravity. The phase
  used to translate a posture for Claude only, so a manifest that named
  another CLI was policy the engine could read and never apply. Each dialect
  was verified against the installed binary rather than inferred; a CLI whose
  dialect is not verified is skipped with a warning, never guessed at.
- `agent-doctor` now lists which CLIs run under a `bypass` posture and which of
  those have no guardrail hook behind them. A posture that removes every
  confirmation prompt should be visible on every health check, not something
  you have to remember you once chose.
- `vault-save` and `vault-close` work without a server. Both required the
  `vault-library` MCP with no alternative, and `vault-close` told the agent to
  stop outright if the vault was unreachable — on a server-less install the
  vault is an ordinary writable folder, so two of the seven advertised
  commands were dead for no reason.
- The `vault-mcp` package declares its license and the image carries `LICENSE`,
  as the license itself requires of every distributed copy.
- `council/seats.yaml.example` is validated against the runtime schema by a
  test, so the shipped example cannot drift into something that fails to load.

### Fixed

- **A CLI that was installed but never launched stayed unconfigured forever.**
  `render.py` skipped provisioning when the config file did not exist, and
  nothing else ever created it, so on a fresh machine Antigravity received no
  MCP server at all — indefinitely, with the inventory reporting "not
  configured" as if that were a steady state. Antigravity and OpenCode now
  bootstrap the directory and a minimal valid config, then provision normally.
  A CLI that is genuinely absent is still skipped, and an empty or truncated
  config file is initialized instead of aborting the run.
- **A missing environment variable removed MCP servers silently.** A server
  gated by `require_env` was dropped from every CLI with a message that never
  named the variable. `render.py` now names it, and `agent-doctor` raises an
  explicit warning saying which variable is missing and which server is
  therefore mounted nowhere — while staying quiet on a Local-Only install,
  where those servers are absent by choice.
- **`agent-sync apply` was not idempotent.** The `instructions` phase ran
  before `mcp_render`, so a config file bootstrapped during a run received its
  `AGENTS.md` pointer only on the *next* run — self-healing where a timer
  exists, permanent on MINIMAL, which has none. Compounding it, Antigravity's
  "is it installed" probe keyed on `~/.gemini`, a directory `agent-sync`
  creates itself, so the provisioner was reacting to its own footprint. The
  probe now looks for the product's own files, and the phases are ordered so
  one apply converges.
- **One unsupported entry could fail the entire permissions phase.** A posture
  naming a CLI the engine had no renderer for was refused wholesale, taking
  down everything the engine *could* apply and failing every scheduled run
  with it. Unknown CLIs are now warned about and skipped. The hard refusals
  that matter are untouched: a malformed manifest, an unknown posture value,
  and a declared guardrail hook whose body is missing or resolves outside the
  permissions directory still stop the phase before anything reaches disk.
- Two false FAILs on a server-less install. `agent-doctor` reported commits
  behind "the cloud" and told the user to publish private notes, because their
  `origin` is this public repo. `INIT.md` now sets `authoritative_remote:
  local` for that install shape, and the two checks respect it.
- `agent-doctor` contradicting itself within one run, warning about an absent
  `VAULT_LIBRARY_URL` and then reporting twenty lines later that it is not
  expected in this mode.
- `--reset` deleted a CLI's config with nothing able to recreate it, which for
  Claude meant being logged out; it now refuses for those CLIs. `--revert`
  after a reset also failed to find its own backup for OpenCode, whose config
  path is resolved from whichever filename exists — once the file was gone,
  the resolution no longer matched the backup's name.
- `~/CLAUDE.md` was overwritten without a backup on every platform except
  Windows, contradicting the documented promise.
- The recurring timer was armed even when the command it must run was missing,
  leaving a task firing every thirty minutes at nothing.
- The installer's preflight accepted any Python 3.x while the engine requires
  3.11+, so 3.9 and 3.10 passed the check and failed mid-install. It also
  accepted unknown arguments silently: `-check`, with one dash, ran the
  writing path.
- `leak_scan.py` scanned virtualenvs, so the documented maintainer command
  returned over a thousand results and buried the handful that were real.
- `.gitignore` did not cover `.venv`, `venv`, `node_modules`, `dist`, `build`
  or the tool caches. A virtualenv created inside the checkout escaped only
  through the ignore file the venv writes for itself.

### Changed

- Documentation now matches the code where it had drifted: how skills reach
  Codex, the Antigravity skills path, the attribution of `--revert`/`--adopt`,
  the `council allow-training` subcommand that existed but was documented
  nowhere, and the backup files that are kept rather than rotated. `README`
  states that `profile:` is an installer convention no code reads, instead of
  describing behavior that does not exist.
- `CREDITS.md` credits the skills the repo actually ships and no longer credits
  three it does not.
- Prose written for the maintainer is written for the reader instead: a
  specific machine fleet, personal subscriptions presented as the product's
  cost model, a personal TODO list inside an architecture document, an
  unreachable reference to a past incident, and a generic user who was
  systematically male.
- `README` points to its own Italian section from the top instead of leaving
  it discoverable only by scrolling past the English half, the way `INIT.md`
  already does. The Italian "Percorso demo" now carries the same explicit
  `git clone` command and target directory as the English "Demo path" it
  mirrors, and both language pairs of "Demo path"/"Installation" now
  cross-reference each other's complementary step (the clone command, the
  `agent-doctor` drift check). "Platform status"'s Windows and AI Council
  paragraphs are trimmed from an engineering log to the practical limitation
  and current workaround, in both languages; the forensic detail they used to
  carry stays in this changelog instead.

## [0.94.0] - 2026-07-30

### Added

- Codex now receives a native per-skill view under `$CODEX_HOME/skills`. It was
  previously assumed to discover skills through the shared `~/.agents/skills`
  root, which it has never read: verified against the shipped binary, its only
  skill root is its own. A declared `targets: [codex]` therefore produced zero
  discoverable skills. Bodies stay lazy — Codex loads name and description and
  opens `SKILL.md` only when the skill is used. The shipped example manifest
  now declares the target on its starter entries, so a fresh install gets the
  commands it advertises.
- New `claude_permissions` provisioning phase: it carries a permission posture
  and its guardrail hooks from your private vault into Claude's settings, on
  every machine. The engine ships only the mechanism. Without a
  `permissions/manifest.yaml` in your own vault the phase writes nothing at
  all, so no installation inherits anyone else's posture. A `PreToolUse` hook
  rather than a deny list, because under `bypassPermissions` the permission
  engine is skipped entirely and deny rules may never be consulted, while the
  hook still runs. Any anomaly refuses the whole phase: a machine is never left
  with prompts disabled and its guardrail unregistered.

### Fixed

- `agent-sync` no longer hides that it shadows your distribution's Chrome
  launcher. The hidden `google-chrome.desktop` it writes is load-bearing — a
  plain Chrome started from the dock wins the first-process race with no CDP
  port and the shared-browser lane stops working — but it was undeclared, and
  the function's own docstring described the opposite. It is now documented in
  `docs/what-gets-written.md` and removed by `docs/uninstall.md`, which also
  documents the two distinct backup naming conventions in use.
- `test_apply_is_idempotent` no longer fails on wall-clock timing alone. The
  Firecrawl search-health cache carries a TTL, so a run after it expires wrote
  the file and sometimes created its parents only on the second pass.

- MULTI installs now report three explicit states. `BASE` means the available
  components were installed, `PARTIAL` means strict checks still fail, and
  `READY` requires `agent-doctor --strict` with `FAIL=0`. Plain apply keeps a
  progressive `PARTIAL` install usable; `agent-sync apply --require-ready`
  makes that state fail in automation.
- The MULTI provisioner now installs the cross-platform `agent-chrome`
  launcher that its browser policy already required. It starts one visible
  Chrome profile with CDP bound to localhost and refuses to create a second
  daily profile when the standard profile has not been migrated.

### Fixed

- OpenCode 1.18 creates `opencode.jsonc`, but sync, renderer, and doctor looked
  only for `opencode.json`. Existing OpenCode authentication survived while
  its instructions and MCP servers were silently skipped. All three consumers
  now follow OpenCode's config precedence, preserve JSONC comments and
  host-local choices, and find the standard per-user OpenCode binary from the
  systemd timer.

## [0.93.0] - 2026-07-30

### Added

- Releases now publish themselves. A workflow tags and creates the GitHub
  release whenever `VERSION` changes on `main`, so bumping `VERSION` is the
  whole act of releasing. It is not a gate: it never fails a pull request, a
  `VERSION` touch that introduces no new version exits quietly, and a missing
  changelog section warns and still publishes. This release is the first one it
  publishes. Before it, work merged to `main` and stopped there — the update
  path compares the newest release tag with the installed `VERSION`, so
  unreleased commits reached no machine at all and the doctor still reported
  every host "at the latest released version".

### Changed

- Both bundled MCP servers now implement the `2026-07-28` protocol revision
  while continuing to serve every earlier one, so clients that still open with
  the retired `initialize` handshake keep working unchanged.
  - `vault-library` moved to MCP Python SDK 2.x (`MCPServer`, transport
    configuration passed where the ASGI app is built) and its CORS allowlist
    now accepts the `Mcp-Method`, `Mcp-Name`, and `MCP-Protocol-Version`
    headers the revision requires.
  - `vault-ocr`, which speaks JSON-RPC directly, gained `server/discover`, the
    required `resultType` on every result, `ttlMs`/`cacheScope` on cacheable
    results, `serverInfo` in each result's `_meta`, and refuses an unsupported
    protocol version with `-32022` instead of serving it. No method is gated on
    a prior handshake.

### Changed

- `agent-doctor`'s update notice leads with what it is and carries the command
  to run: "NeXgen Engine update available: v0.93.0 (this machine runs v0.92.1)
  -- run: nexgen-update". It used to end with "update is always deliberate",
  which reads as "no rush" and let a host drift several releases behind
  before anyone acted on the daily notice. Still a warn, never a failure:
  being one release behind is not a broken machine. Both the bash and
  PowerShell twins changed.
- The engine-update command is now `nexgen-update`. It upgrades the **engine**,
  and the old `vault-update` name said the opposite clearly enough that a user
  looked for it, did not find it, and concluded the command did not exist. The
  previous name stays registered as a stub that defers to the new one, so an
  existing `skills.manifest.yaml` keeps resolving; the upgrade runbook lives in
  exactly one of the two, so they cannot drift apart. Starter skills now only
  have to be namespaced rather than specifically `vault-`-prefixed — the point
  of the prefix was never to claim the Vault, it was to avoid shadowing a CLI
  built-in.

### Fixed

- The `vault-mcp` compose file's default image tag now tracks the package
  version again. It had drifted to `0.1.0` while the package moved on, which
  silently voided the rollback recipe documented in the same file: every
  rebuild overwrote the one tag, so no previous image was ever left to return
  to. A test pins the tag to `__version__`, and the sibling OCR stack's tag to
  its API version, since nothing breaks visibly when they part company.
- `.gitignore` now covers a bare `.bak` suffix, not only `.bak-<timestamp>`. A
  browser-profile backup left in `03-INFRA/` — session cookies, the saved
  password database, its encryption keys — was not ignored, one `git add -A`
  from a permanent history. The known-sensitive profile filenames are covered
  explicitly too, since the layout invites infrastructure runbooks there.
- `agent-sync inventory` reports whether each CLI's bootstrap is actually
  aligned with the canonical one, instead of printing `present` for any file
  that exists. On a host without symlink privilege the per-CLI bootstrap is a
  real copy, and a stale copy was indistinguishable from a fresh one — the CLI
  reading it looks confused rather than out of date. A diverged copy now says
  so and carries the recovery command; an identical copy is reported as a copy
  that re-aligns only when agent-sync runs. Claude's pointer file, which is
  meant to differ from the canonical bootstrap, is judged by reference rather
  than by content. The copy fallback also stops being silent: the sync log now
  states that the file is a copy and that a canonical edit stays invisible to
  that CLI until the next run.
- `INIT.md` no longer lists `agent-healthcheck` among the commands not
  installed in MINIMAL, which implied it exists in FULL. There is no such
  command — the healthcheck is a step inside `agent-sync`.

## [0.92.3] - 2026-07-23

### Fixed

- The optional Brave-backed SearXNG engine now stops at its first 20-result
  page. Firecrawl deliberately requests a larger internal buffer, but Brave's
  API rejects the resulting `offset=20` request. The local page cap preserves
  all 20 candidates, avoids the redundant provider request, and keeps search
  logs clean.

## [0.92.2] - 2026-07-23

### Added

- The Cloud-Server Firecrawl deployment now has an optional, pinned SearXNG overlay backed exclusively by the Brave Search API. `bootstrap-vps.sh` enables it when a Brave key is configured and generates the separate SearXNG secret without printing it.
- `agent-doctor --strict` now performs a cached end-to-end Firecrawl search, so a reachable API with a broken search backend no longer passes the functional check.

### Changed

- Firecrawl research now requests up to 20 candidates in the first provider query, then scrapes and compares several relevant sources. The deterministic Linux and Windows wrappers use the same 20-result default.

## [0.92.1] - 2026-07-21

### Fixed

- Every generated Playwright MCP configuration now launches the same human-safe wrapper on Linux and Windows. When the wrapper attaches to an existing Chrome over CDP, disconnecting an MCP client detaches safely instead of closing the user's browser context.
- MCP endpoint placeholders are now materialized before rendering for Claude, Codex, and Antigravity. Node-based clients no longer receive a literal `${VAULT_LIBRARY_URL}` or tunnel-port placeholder, while authentication remains an environment reference and is never written into generated configuration. The doctor now probes the endpoint actually rendered from the manifest, catching an invalid hardcoded route even when the tunnel health check is green.
- The shared Chrome Playwright wrapper no longer replaces the browser's native Downloads directory with an MCP temporary-artifacts directory. Downloads initiated by an agent remain visible in the user's normal file manager after the MCP session ends.
- New cross-platform `agent-open-folder` launcher, generated by `agent-sync`, opens a validated absolute folder in the system file manager after an agent download.

## [0.92.0] - 2026-07-18

Onboarding for existing setups. A fresh machine was always easy; this release handles the common real case, a machine whose CLIs are already configured with their own MCP servers, skills, and old configs.

### Added

- **Read-only inventory.** `agent-sync inventory` (and `render.py --inventory`) reports, across every CLI, the MCP servers, skills, per-CLI bootstrap, and native memory it finds, split into canonical (in the manifest) and out-of-manifest strays.
- **Adopt.** `render.py --adopt <cli> --apply` promotes out-of-manifest MCP servers into the vault manifest, backing it up first and re-validating, so the canonical manifest is never left broken.
- **Reset.** `render.py --reset <cli>` backs up and removes a CLI's config so a fresh provision recreates it clean, reversible with `render.py --revert`, which now also restores a removed file.
- **Guided installer step.** `INIT.md` Step 1.5 (EN and IT) inventories an existing setup and offers a plain numbered menu: adopt what you have into the canonical source, start fresh, or pick item by item.
- **Doctor nudge.** `agent-doctor` gently warns (never fails) about skills materialized outside the manifest, pointing at the onboarding flow.

Claude native-memory confluence is an agent step in the installer (read the memory files, groom them, write via the memory MCP). Distilling the other CLIs' session transcripts is deferred to a later release. Maturity stays **Beta**.

## [0.91.4] - 2026-07-18

### Added

- `council allow-training on|off|status`: a host-local, persistent toggle for the zero-retention gate. When on, Council seats without a verified zero-retention guarantee run without repeating `--allow-training-risk` on every call; the default (off) keeps the protection on. The preference lives per-machine under the Council state directory and never touches shared data. Both zero-retention block messages now point at the command, so enabling it is discoverable instead of a flag to memorize.

## [0.91.3] - 2026-07-18

The doctor no longer grades how you configure your own CLI permissions. Permission posture is a host-local choice, not product policy.

### Changed

- `agent-doctor` dropped the "Claude security posture" section: it no longer comments on `bypassPermissions`, a suppressed dangerous-mode prompt, or persistent allow rules. Those are legitimate host-local choices (an isolated sandbox, a deliberate autonomous workflow), and singling out Claude while every other CLI's bypass modes went unchecked was an inconsistency, the same "one maintainer's config as product policy" anti-pattern that 0.91.2 removed for local models.
- The "Claude authentication" check is now gated on Claude actually being used on the host (a layer-managed `~/.claude/settings.json`). A user who does not run Claude no longer gets a logged-out FAIL they cannot act on.

## [0.91.2] - 2026-07-17

Migration hardening for Windows hosts upgraded through older NeXgen layouts. Fresh installs were not affected by these accumulated-state problems.

### Fixed

- `agent-sync` normalizes OpenCode instruction paths and keeps exactly one canonical `AGENTS.md` entry. Windows slash variants no longer load the same bootstrap twice. OpenCode's current `~/.config/opencode` path wins when an older `%APPDATA%` config also exists.
- OpenCode model, provider, and agent profiles are explicitly host-local. The doctor no longer treats one maintainer's DeepSeek or Ollama choices as product policy, and it warns when a retired shared profile still exists in the Vault data plane.
- The optional Windows local-worker adapter is resolved from private Vault scripts instead of the public engine checkout. Stable `local-worker` and `local-agent` commands remain, while managed `gemma-*` compatibility aliases are retired without deleting user-owned scripts.
- The doctor reports Claude's unsafe `bypassPermissions` default, a suppressed dangerous-mode warning, and unmanaged persistent allow rules. It also detects duplicate OpenCode bootstrap entries before they become silent context waste.

## [0.91.1] - 2026-07-17

Windows reliability fixes found during the 0.91 cutover. This patch restores Unicode-safe commands, corrects engine-owned launcher targets after the engine and data split, and makes an expired Claude session visible in the doctor.

### Fixed

- Council now writes Codex prompts to stdin as UTF-8. Timeout cleanup terminates the full Windows process tree and retries short NTFS lock failures before removing an ephemeral session.
- `agent-skill` forces UTF-8 on stdout and stderr, so skill bodies containing Italian text or Unicode symbols print correctly on legacy Windows code pages.
- Generated `vault-push` and `vault-groom` launchers now target the consumer engine. They no longer point at incomplete frozen copies in the data-only Vault after cutover.
- `agent-doctor` checks `claude auth status` on both Windows and POSIX hosts. An installed but logged-out Claude CLI is now a failure with `claude auth login` as the recovery command.

## [0.91.0] - 2026-07-17

Link hygiene for the memory plane, end to end: a deterministic structural map of the vault (broken wikilinks, orphans, hubs) wired as discipline into the flows — grooming candidates, a write-time advisory on every memory write, an orientation tool for agents, a seventh starter command — rather than as another periodic check. The version jump (0.9 → 0.91) signals proximity to a stable line, not 91 intermediate releases. Maturity stays **Beta** (stability is not yet guaranteed).

### Added

- Item 21 tranche B on the bundled `vault-library` MCP server: every write result now carries an additive, advisory-only `unresolved_links` list — the wikilinks in the JUST-written content (create/append/whole-note/section) that resolve to nothing, with a relocation hint when the target simply moved. It never blocks a write: a deliberate forward link stays legitimate, but a typo dies the moment it is born. A new read-only `map_overview` tool provides the token-bounded structural compass for probe-first orientation (counts, top hubs, first broken links with hints, first orphans), with semantics identical to `vault-map.py`. Server `__version__` 0.3.0; CI container smoke extended (dead-link advisory + overview).
- `vault-map`: a deterministic, read-only, stdlib-only structural map of the vault's wikilink graph (`03-INFRA/scripts/vault-map.py`) reporting broken links (a renamed note leaves dead links behind), orphan notes, and hub notes. Resolution semantics mirror the vault-library MCP server (path, unique stem, note title) so the map and the MCP never contradict each other; targets under `99-SECRETS` or existing non-markdown assets are valid-but-excluded, never "broken"; links from generated indexes are ignored for orphan/hub purposes but still checked for brokenness. Wired proactively into the flows rather than left as a periodic check: the `vault-groom` propose pass (both twins) now runs the map and treats orphans and broken links as first-class tranche candidates, `agent-doctor` (both twins) gains a WARN-only backstop line, and a seventh starter command skill `vault-map` explains the map in plain language and proposes fixes without applying them.

## [0.9.0] - 2026-07-17

Section-level memory editing: the bundled `vault-library` MCP server gains surgical per-section writes under a per-section compare-and-swap, shrinking diffs and the concurrent-write collision window. Maturity stays **Beta** (stability is not yet guaranteed).

### Added

- Section-level editing in the bundled `vault-library` MCP server: a new `update_section` write tool replaces exactly one ATX-heading section of a note under a **per-section** compare-and-swap hash, and `read_note` now returns an additive `sections` list (heading, level, per-section hash) to drive it. Compared to whole-note `update_note` — which stays untouched — the diff shrinks to the addressed section and a concurrent edit landed in a *different* section of the same note no longer invalidates the write. Fail-closed by design: unknown headings error out listing the available ones, duplicated/ambiguous headings are refused (fall back to `update_note`), heading-looking lines inside fenced code blocks are never boundaries, replacements must keep the section's heading level and cannot inject same-or-shallower headings that would reshape the note, and truncated (oversize) reads expose no section hashes at all. Covered by new behavioral tests against a real Git-backed vault plus an extended CI container smoke (edit one section, verify the sibling survives byte-identical, stale hash refused).

## [0.8.0] - 2026-07-17

One canonical skill now surfaces as an explicitly invocable command on every supported runtime ("write a command once, invoke it on all four CLIs"), plus six starter command skills. Maturity stays **Beta** (stability is not yet guaranteed).

### Added

- Cross-CLI command skills: one canonical skill can now surface as an explicitly invocable command on every supported runtime. `skills-sync.py` gains a native `antigravity` runtime view (`~/.gemini/antigravity-cli/skills/`, where a skill appears as a `/name` slash command in the agy TUI) and an `opencode` target that writes nothing but verifies the skill is discoverable through the shared roots OpenCode reads (`~/.agents/skills` and `~/.claude/skills`); Codex keeps discovering `exposure: core` skills through `~/.agents/skills` (`$name` mention). Grounded in a primary-source verification of all four CLIs (2026-07-17): Codex removed classic custom prompts in March 2026, Claude Code merged commands into skills, Antigravity uses markdown skills (not Gemini's TOML commands), and OpenCode surfaces discovered skills as slash commands — every runtime converges on the agentskills.io shape, so a skill is now the one portable command format. A WARN (never a failure) flags manifest names outside the portable lowercase-hyphen shape.
- Six starter command skills ship with the engine and are registered in `skills.manifest.yaml.example`: `vault-doctor` (run the read-only alignment doctor and explain the result in plain language), `vault-close` (distill the session into durable Vault notes, publish, verify), `vault-save` (save one durable fact with the hygiene decision rule), `vault-council` (convene the AI Council, confirming first because a run spends the seat CLIs' own quota; inert without `seats.yaml`), `vault-groom` (one grooming pass, preview-first and read-only by default; `apply` keeps its typed-yes + throwaway-clone guardrails), `vault-update` (check for a newer engine release, summarize the CHANGELOG in between, upgrade only on explicit confirmation via merge — never a bare checkout — then verify with the doctor and offer rollback on new FAILs). Bodies are argument-free by design — the text after the command is the request — because placeholder syntaxes diverge per CLI; each body encodes the documented runbook of the tool it wraps, so the guarded flows stay guarded.

## [0.7.0] - 2026-07-17

New engine tooling on top of the 0.6.0 Beta: per-CLI config `--revert` and `--adopt`, bootstrap-hygiene checks, and a required-invariant-rules drift guard. Maturity stays **Beta** (stability is not yet guaranteed).

### Added

- `agent-doctor` gains two read-only, warning-only bootstrap-hygiene checks (both the `.sh` and `.ps1` twins): a size budget for the canonical `AGENTS.md` bootstrap and for each `03-INFRA/*.md` detail note (overridable via `NEXGEN_BOOTSTRAP_MAX_BYTES` and `NEXGEN_NOTE_MAX_BYTES`), and a load-on-demand pointer-integrity check that flags a backtick-referenced vault note path that no longer resolves. Both only ever WARN, so they never turn a passing doctor red; the literal `03-INFRA/<topic>.md` placeholder in the editing-discipline prose is skipped.
- `render.py --revert CLI` restores a CLI's native config from the most recent render.py backup (`<file>.bak-*`), backing up the current file first so the revert is itself undoable. The restored backup is re-validated in its own JSON/TOML format before it is written, and nothing but that CLI's own config and its `.bak-*` siblings is touched.
- `render.py --adopt CLI` is a read-only onboarding helper: it lists the MCP servers present in a CLI's live config but absent from the manifest (the ones render already flags as OUTSIDE THE MANIFEST) and prints a DRAFT `manifest.yaml` entry for each to review and paste. It writes nothing; secrets are redacted to `<AUTH>` so a hand-added literal token is never echoed, while an env-var reference's name is kept (a name is not a secret).
- A required-invariant-rules drift guard: `03-INFRA/scripts/check_required_rules.py` verifies the canonical `AGENTS.md` still contains every non-negotiable rule signature declared in `agent-universal-layer/instructions/required-rules.txt` (prompt-injection defence, the `99-SECRETS` retrieval exclusion, single-source/no-hand-edit-a-derivative, compare-and-swap writes, vault-probe-first, push discipline). CI fails if the shipped bootstrap loses one; `agent-doctor` (both twins) WARNs if the running vault's bootstrap is missing one. Closes the failure class where a security or behaviour rule silently drops out of one copy of the instructions.

### Security

- Removed the private maintainer publication wrapper from product code.
  Public release enforcement belongs in GitHub pull-request controls, CI, and
  signed releases, while private tooling remains outside the repository.

## [0.6.0] - 2026-07-16

The project moves from Alpha to Beta: it runs in real use with known limits, and stability is not yet guaranteed.

### Changed

- Maturity label is now **Beta** across the README, `install.sh`, `install.ps1`, `CONTRIBUTING.md`, and `docs/council.md`; `VERSION` is bumped to `0.6.0`.
- The unassisted Windows cold install is reclassified from a Beta gate to a GA/1.0 onboarding gate. Rationale: a cold install by an unrelated first-time user tests first-install UX, a General Availability concern; Beta does not promise a polished unattended first install. The earlier entries below that call it "required for Beta" describe the release-gating policy at the time of those releases and are left unchanged.
- Removed the legacy "Agent-OS" product name and the "AgentOps governance" phrasing from first-run banners and onboarding files (`install.sh`, `install.ps1`, `INIT.md`, `AI-INSTALLER.md`, `AI-UNINSTALL.md`, `COMMERCIAL.md`, `CREDITS.md`), for consistent NeXgen Engine naming.

### Known limitations

- The unassisted Windows cold install (no maintainer present to diagnose failures) has not been run.
- Council `claude` and `ollama` seats are not yet verified live end to end; `agy` is refused as a passive seat (see `docs/council.md`).
- The 2026-07-15 Windows P1 fixes ship in code and are green in `windows-latest` CI, but the doctor-launcher and publish paths have not been re-verified on the physical Windows where the issues were originally found; `windows-latest` CI does not reproduce that condition.

## [0.5.6] - 2026-07-16

Windows command-launcher follow-up. This release remains Alpha.

### Fixed

- Windows commands under `~/.local/bin` are real PowerShell shims that invoke the engine script by absolute path. They no longer use file symlinks that change `$PSScriptRoot` and make launchers search for sibling files in the commands directory.
- `agent-sync.ps1` and `agent-doctor.ps1` select a Python 3 runtime only after it successfully imports PyYAML, following the installer preference order before falling back to the Windows `py -3` launcher.
- The doctor reuses that validated runtime for remote policy, MCP rendering, strict consumer checks, and skill coverage, instead of letting different checks silently select different Python installations.

Release gate: real Windows launcher and strict-doctor probes, full pytest
suite, public leak scan, GitHub Actions, signed commits and signed tag.

## [0.5.5] - 2026-07-16

Windows convergence follow-up. This release remains Alpha.

### Fixed

- An explicit `retired_servers` manifest list now removes deliberately retired MCP entries from all generated CLI dialects while preserving unknown live connectors by default.
- Antigravity HTTP MCPs now use an engine-owned Node bridge that keeps bearer values in the child environment and avoids the Windows argument-spacing bug that hid authenticated remote servers.
- `agent-sync` renders Antigravity's source before propagating it, so no-symlink Windows installs cannot copy a stale generation.
- The Windows doctor reads the target content of Antigravity symlinks instead of treating their zero-length link metadata as an empty config.

Release gate: full Windows pytest suite, public leak scan, live Antigravity
consumer probe, GitHub Actions, signed commit and signed tag.

## [0.5.4] - 2026-07-16

Windows host-safety hotfix. This release remains Alpha: the independent,
unassisted Windows cold-install gate required for Beta is still open.

### Fixed (Windows)

- Test and sandbox runs now cross an explicit no-host-mutations boundary before touching `HKCU\\Environment\\Path` or Task Scheduler. A real-registry invariant test prevents the pytest-path contamination that could push `PATH` past `cmd.exe`'s 8,191-character inherited-variable limit and break every npm-backed MCP at once.
- `agent-sync` refuses to grow a projected process `PATH` beyond that limit. `agent-doctor.ps1` checks user, combined registry, and current-process lengths and resolves engine-owned renderer and skill helpers from the engine checkout after an engine/data split.
- Generated scheduled-task wrappers live in per-user runtime state instead of the public checkout and preserve engine, vault-data, branch, and KnowledgeVault paths when the hidden guard starts.
- MCP rendering resolves Windows launchers to absolute commands, supplies a bounded Node-safe `PATH`, accepts `KNOWLEDGE_VAULT_PATH` as the data-root fallback, and rejects Codex aliases that collide after hyphen-to-underscore normalization.
- Playwright uses a Windows-only, fail-closed launcher that invokes npm through `node.exe` and `npm-cli.js`, avoiding Node 24's `spawnSync("npm.cmd")` failure while keeping Linux and macOS on the unchanged pinned `npx` path.
- Playwright remains mounted on every CLI. The generic Filesystem server stays scoped to the two product roots and scratch Memory remains explicitly opt-in; Google Calendar remains on demand.
- The Windows doctor now reports legacy skill folders awaiting explicit quarantine. The migration removes NTFS Junction views safely, Codex uses one official discovery root, and its documentation reflects native progressive disclosure correctly.
- Added a temporary PowerShell maintainer release gate, later moved out of
  product code.

Release gate: full Windows pytest suite, public leak scan, real MCP
`initialize` probes, GitHub Actions, signed commit and signed tag.

## [0.5.3] - 2026-07-15

Secondo pass di compatibilità Windows, con copertura dei percorsi nativi, dei wrapper CLI e delle scritture concorrenti su NTFS.

### Fixed (Windows)

- I processi CLI installati via npm vengono rilevati anche quando girano dentro `node.exe`, e gli shim `.cmd`/`.bat` vengono invocati tramite `cmd.exe` in Council e nei probe di routing.
- I percorsi OpenCode usano `%APPDATA%`, il Council usa `%LOCALAPPDATA%` per le sessioni, e le scritture atomiche ritentano in caso di `PermissionError` temporaneo.
- `agent-sync` quota correttamente i percorsi delle Junction, supporta i traduttori `alert-translate.ps1` e installa il wrapper PowerShell nativo di `firecrawl-local`.
- Il renderer MCP normalizza `npx`/`node`/`python3` nei nomi Windows nativi, preserva i campi extra aggiunti dai client live e non trasforma più un overlay runtime Codex in un falso drift fatale.
- Aggiunti il runner pytest `tests/run.ps1`, la policy `.gitattributes` per i file PowerShell e la documentazione con i comandi equivalenti Windows.

Verifica: `477 passed, 98 skipped` sulla suite `03-INFRA/agent-universal-layer/tests` eseguita su Windows con Python 3.14.

## [0.5.2] - 2026-07-15

Fix robustezza per il porting Windows (isolamento environment e junction NTFS).

### Fixed (Windows)

- Risolto `WinError 2` su Windows durante il subprocess call per `agent_sync.py publish`. Ora la chiamata sfrutta il fallback robusto su `shutil.which` ignorando path fittizi imposti durante l'isolamento dei test (fake `$USERPROFILE`).
- Risolto `WinError 5` su Windows per la mancata eliminazione (access denied) degli oggetti git read-only dentro `.git/objects` durante il `vault_groom_audit.py` aggiungendo un check robusto sui flag di read/write file attributes.
- Introdotto corretto unlinking per le Junction directory NTFS in `skills-sync.py`, aggirando i fallimenti generati da `shutil.rmtree` quando incontra i reparse point di Windows.

## [0.5.1] - 2026-07-15

A live-verification and correctness pass, one day after 0.5.0's first real
client install. Running the engine's own AI Council against itself —
prompted by a maintainer question about whether a multi-vendor relay
actually works end-to-end — surfaced a real seat-contract violation in the
Antigravity integration, now fixed. The same session live-verified all
four Council modes on opencode/codex (not just `challenge`, as before),
and corrected two doc claims that a real install had already outpaced:
Windows physical-verification status and the Cloud-Server local-mirror
write model.

### Added

- Community health files GitHub's Community Standards checklist was
  missing: `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1), `CONTRIBUTING.md`,
  issue templates (bug report / feature request), and a pull request
  template. English-only, matching `SECURITY.md`'s existing convention for
  contributor/maintainer-facing docs (as opposed to the bilingual
  installation-facing ones: `README.md`, `INIT.md`, `SUPPORT.md`).

### Fixed

- **`agy` (Antigravity) blocked as a passive Council seat.** A live 3-stage
  multi-vendor relay (opencode → codex → agy) found that `agy --print`
  ignores both `--model` and the given prompt, running its own "Context
  Initialization" that reads real files from the operator's home instead
  of answering — persistent state in fixed paths under `~/.gemini/`,
  resolved independent of `$HOME`, with no override flag or env var found
  to isolate it (checked live, including the installed binary's string
  table). Reproduced 5 independent ways. `run_seat` now refuses any
  `cli == "agy"` seat at the single point immediately before a process
  would be spawned — the authoritative check, not merely the earlier
  fail-fast checkpoints (`_check_seat_allowed`, the relay candidate loop),
  reviewed and confirmed necessary via `council challenge --seat
  codex-sol`. Does not affect using `agy` interactively as a *caller* of
  Council. Reactivation requires proving isolation, functional
  conformance, and a verifiable model identity — see `AGY_BLOCK_REASON` in
  `council.py` and `docs/council.md`.

### Changed

- **`brainstorm` and `code-review` verified live**, alongside the `agy`
  investigation above: `brainstorm` (opencode) produced a genuine
  self-attacking second round rather than a restatement; `code-review`
  (opencode) was run against a diff with a real, planted concurrency bug
  and correctly found it, unprompted. `docs/council.md`'s "Current
  limitations" previously only cited a 2026-07-13 live `challenge` for
  `codex`/`opencode` — it now cites live evidence for all four modes on
  those two CLIs. `claude` and `ollama` remain unverified live.
- **Windows platform status corrected to match reality.** README's "Platform
  status" section and a stale follow-up in `03-INFRA/vault-write-architecture.md`
  said physical Windows verification was still pending. It has since
  happened twice: a full guided MULTI install (three CLIs plus a
  Cloud-Server VPS deploy) and a separate realignment of an existing
  install to 0.5.0, both exercising `agent-sync apply`'s locked transaction
  for real, not just in CI. Docs now say exactly that — and name what's
  still open: a cold install with no maintainer present to catch failures.
  Deliberately not a jump to "released" or "Beta": that's the one gap left.
- **Cloud-Server local-mirror rule made explicit at install time**: a
  real physical Windows install surfaced that the installer agent never
  wrote or operated on the local Vault as read-only in Cloud-Server
  mode — the "notes only via MCP" rule existed (`AGENTS.md`,
  `03-INFRA/vault-write-architecture.md`), but only in files the
  install-time persona (`INIT.md`) isn't instructed to read, and
  `99-INDEX/USER-PROFILE.md`'s "If CLOUD-SERVER" section listed tunnel
  connection details without ever stating the write model itself.
  `INIT.md` (Step 4 and Step 7, both languages) now states the rule
  where the user actually chooses Cloud-Server and where the stack gets
  deployed, and instructs the installer to verify it is written
  explicitly into `USER-PROFILE.md` — the file every future session
  reads as its own deployment map — before closing the step.

## [0.5.0] - 2026-07-14

The pre-beta hardening round (2026-07-13) plus the end-user fixes from the
first real client install (2026-07-14): everything between the 0.4.0 tag
and this release. Fed by an independent second-model review of the whole
range, an external architecture challenge (Council relay to a real codex
seat), three implementation waves with adversarial re-review — and one day
of installing the engine at a paying user's site, which surfaced the two
gaps this release closes (vault-mcp not bundled, Firecrawl not
installable). The engine is running end-to-end on a physical Windows
machine as of this release.

### Added

- **Update alert on the default install**: `agent-doctor` (both twins) now
  warns when a released tag newer than the running `VERSION` exists, on the
  single-clone topology every `INIT.md` install actually produces — not
  just on the future split-clone one. Informational only (a warn, never a
  FAIL): upgrading stays deliberate per `docs/upgrade.md`. A pure data
  vault (no `VERSION` file, or an origin with no engine tags) skips the
  check silently.
- **The `vault-library` MCP server is now bundled and deployable**
  (`03-INFRA/deploy/vault-mcp/`): source, Dockerfile, compose (127.0.0.1
  binding, 512m cap, read-only container), and an idempotent
  `provision-vault-repo.sh` that stands up the vault bare repo + worktree +
  post-receive hook on the VPS. `bootstrap-vps.sh` deploys it as the fourth
  stack and auto-generates `VAULT_LIBRARY_TOKEN`. This closes the gap where
  Cloud-Server installs had no way to honor the "notes only via MCP" write
  model (the server's deployment source used to live outside the repo
  entirely) and installer agents fell back to raw git for notes.
  `AGENTS.md`'s push-discipline rule now states the door explicitly:
  vault-library down in Cloud-Server mode is an outage, never a license to
  commit notes with git.
- `vault-push` is cross-platform: its staging/commit/push logic moved into
  an `agent_sync.py vault-push` subcommand (same host-wide lock and
  subprocess timeouts as the rest of the control plane), with
  `vault-push.sh` and a new `vault-push.ps1` as thin launchers. When the
  engine itself is unreachable and `KNOWLEDGE_VAULT_REMOTE` is set, both
  launchers fall back to a minimal shell+git emergency lane, announcing
  the degraded mode loudly instead of failing.
- `install.ps1`: native Windows preflight twin of `install.sh` (`-Check`
  mirrors `--check`), so the documented first command works in a default
  PowerShell prompt.
- On Windows, `agent-sync apply` now registers the commands directory on
  the user PATH (idempotent, registry-type-preserving), and
  `agent-doctor.ps1` verifies it by actually resolving `agent-sync` in a
  fresh process. Before this, the linked bare commands were documented
  but unreachable on a fresh Windows install.
- `render.py --expected-servers <cli>`: the manifest-derived,
  env-filtered list of MCP servers a CLI should have. `agent-doctor
  --strict` (both twins) derives its expected set from it instead of a
  hardcoded 4-name list that permanently failed legitimate Local-Only
  installs.
- The vault gardener's write pass now runs inside a disposable clone of
  the vault with no remote configured — it physically cannot push,
  whatever the runner. A mechanical audit checks the produced commits in
  both directions (planned-but-missing AND touched-but-unplanned,
  path-exact, archive-rename aware) on a strictly linear history, and
  only a fully clean, still-fresh run is promoted — a fast-forward of the
  exact audited commit — into the real vault; anything else stays
  quarantined in the clone with the vault untouched. Runners: `claude`,
  `codex`, `agy` via `GROOM_RUNNER` (`opencode` refuses loudly, it has no
  per-invocation permission scoping today).
- First behavioral CI coverage for the PowerShell twins: `vault-groom.ps1`
  now runs for real under pwsh on both ubuntu and windows runners, and
  the vault-push contract tests (divergence/rebase recovery, mirror
  realignment, genuinely concurrent pushes) run on windows-latest too.
- A class-level invariant test: every project command documented as a
  bare command must be linked by the provisioner on every OS it claims —
  the bug class this round kept finding one instance at a time, closed as
  a class.
- Council: codex seats pass `--skip-git-repo-check` (the first real
  multi-vendor run died on codex's trusted-directory startup check);
  `council relay --continue-on-reject` to run the full stage sequence
  despite an intermediate rejection.
- Council: a non-blocking notice when an explicit `--seat` resolves to a
  `codex` seat whose model/effort no longer match Codex's own
  `config.toml` default — the call still goes through (forwarded
  explicitly with `-m`), but you're told your assumed default is stale
  instead of finding out some other way.
- Routing-resolver test coverage closes the gaps an audit found: the real
  `codex` `config.toml` probe (match, model mismatch, effort mismatch,
  missing/malformed config), the fixed `claude`-exclusion reason, the
  explicit zero-retention STOP path, every `RoutingContractError` branch in
  both the legacy table and JSON contract parsers, and
  `cmd_routing_status`'s blocked-role diagnostics.
- An import-ready n8n workflow
  (`03-INFRA/deploy/n8n/workflows/vault-grooming-reminder.json`) for the
  gardener's 14-day reminder. Reminder-only by design — the grooming pass
  itself stays on-demand, never self-scheduled.
- `03-INFRA/deploy/semantic-search-recipe.md`: a build specification for a
  `semantic_search` backend compatible with `vault-mcp`'s contract — exact
  embedding model, hybrid RRF ranking with title-boost, cross-encoder
  reranker, and resource footprint, precise enough for an AI coding agent
  to implement a compatible service from scratch. The backend's source
  still is not bundled (deliberate — see `README.md`'s "Shared services via
  MCP"); this closes the gap between "bring your own" and "no idea what
  'ours' actually looks like."

### Changed

- **Firecrawl deploy migrated to the current upstream architecture**
  (NUQ/Postgres, image line 2.11.x): the previous compose pinned the 2.11
  image but wired the retired API+worker+Redis-only shape, which
  crash-loops (missing `NUQ_DATABASE_URL`) — end users could not install
  Firecrawl at all. The stack is now api (upstream docker harness, runs the
  workers in-process), Redis (requirepass kept), RabbitMQ (pinned
  3.13.7-management, no host port), NUQ Postgres (upstream image pinned by
  digest, password auto-generated as `FIRECRAWL_POSTGRES_PASSWORD`, durable
  `firecrawl-nuq-data` volume now covered by `backup-restore.sh`), and
  Playwright (pinned by digest). Verified against upstream's compose at
  v2.11.91 and a production deployment of the same architecture. Budget
  note: the stack cap grew to ~6g total — see `03-INFRA/deploy/README.md`.
- `vault-groom` CLI contract: a bare run (or `preview`) is always
  read-only; the guarded propose → typed-yes → write lane is the explicit
  `vault-groom apply`. The interim `plan`/`run` arguments exit with a
  migration hint. The approved tranche's fingerprint is the sha256 of the
  plan-record file's raw bytes — identical on both OSes — and is
  re-checked immediately before the write pass runs.
- The gardener's push decision moved from an LLM instruction to
  deterministic code: promotion, the backlog record, and the publish all
  happen after the mechanical audit, never from inside the write pass.
- `council relay` stops on an intermediate `VERDICT: REJECT` by default,
  and verdict parsing is positional: only the response's last non-blank
  line counts (markdown emphasis and terminal punctuation tolerated,
  quoted verdicts ignored), so a cited rejection can no longer stop a
  relay and an inline-explained verdict still counts as one.
- `council`'s reasoning-effort forwarding and its display share one
  source per CLI: `--think` for ollama (with `xhigh`/`max` downmapped to
  `high`, labeled), `--variant` for opencode, and an explicit "(non
  applicato da questa CLI)" for agy.
- `docs/council.md` now matches actual behavior instead of a stale draft:
  `codex` seats' live-verification status (a `challenge` relayed to a real
  seat is verified; a full multi-vendor `relay` end-to-end is not, yet),
  the relay's default stop-on-`VERDICT: REJECT` and its
  `--continue-on-reject` escape hatch, the concrete `codex`
  `config.toml` probe rule with its exact diagnostic strings, why `claude`
  seats are excluded from the automated proposal but stay usable with an
  explicit `--seat`, and the positional VERDICT parsing / per-CLI
  reasoning-effort-forwarding rules.
- Every subprocess the sync control plane runs while holding the
  host-wide lock now has a timeout (`schtasks`, `systemctl`, `mklink`,
  `pgrep`/`tasklist`, `notify-send`) — the same hang class the 0.4.0
  round fixed for the render/skills subprocesses.
- `render.py` diff mode isolates a corrupted per-CLI config (whether it
  fails parsing or reading): the other CLIs still get diffed, the run
  still exits non-zero, and `agent-doctor` surfaces the actual STOP lines
  instead of a generic last-line summary.
- `skills-sync.py` warns on the aggregate size of Codex-targeted core
  skills, not just per-file, since several under-threshold skills can
  still defeat Codex's near-empty eager-scan discipline together.
- `bootstrap-vps.sh` derives the SSH ports to allow from sshd's real
  configuration (all of them), fixing the browser-console lockout case
  where `SSH_CONNECTION` is unset and sshd listens on a custom port.
- Shipped docs completed for a stranger on Windows: INIT/README document
  the native entry point and the new-terminal-after-first-apply step;
  AGENTS.md tells agents what to do when `vault-groom` is not yet linked;
  `offline-emergency-mode.md` no longer hardcodes the maintainer's own
  local model as universal fact.

### Fixed

- Firecrawl healthchecks were vacuous: `node -e "$HEALTHCHECK_JS"` let
  compose interpolate `$HEALTHCHECK_JS` at parse time (host env, unset →
  empty string), so the container actually ran `node -e ""` — always
  healthy, testing nothing. Caught during the live verification of the
  2.11 migration (`docker compose config` renders the empty string, plus a
  parse-time warning). Now `$$HEALTHCHECK_JS`, so the reference survives
  to the container shell and the probe really runs. Fixing that unmasked a
  second, stacked bug the vacuous check had been hiding: the TCP-connect
  probe read the socket from the `'connect'` callback argument, which Node
  passes as `undefined` — every real probe threw. The socket is now
  captured from `connect()`'s return value.
- `agent-sync`, `agent-doctor`, `vault-groom` and `firecrawl-local` were
  documented everywhere as bare PATH commands but never linked by any
  code path on any OS — including the systemd guard timer's own
  `ExecStart`, which depended on a symlink nothing created. All linked
  now, from a single source of truth consumed by both OS branches of the
  provisioner.
- `vault_groom_audit.py` invoked `python3` by name to publish — broken on
  stock Windows, where only `python` exists; it now uses the running
  interpreter.
- Three `Write-Error`-then-`exit` branches in `vault-groom.ps1` and one
  in `vault-push.ps1` could never reach their exit codes under
  `$ErrorActionPreference = 'Stop'`.
- `vault-groom.ps1` no longer passes prompts through argv shapes a
  cmd.exe shim can reparse (`|`, `<`, embedded newlines): runner commands
  resolve to their `.ps1`/executable form, with a byte-intactness test.
- One malformed name in `KNOWLEDGE_VAULT_MIRRORS` skips that mirror with
  a warning instead of failing the whole push, matching the pre-port
  behavior.
- Council's `codex` probe mismatch messages named neither the configured
  model/effort nor where to look; both now name the configured value, the
  seat's requested value, and the `config.toml` path they came from.
- Council's shutdown cleanup only had a `SIGTERM` handler: a `SIGINT`
  delivered solely to `council.py`'s own pid (a supervisor, a timeout
  manager, another agent interrupting just this process) left the vendor
  CLI child orphaned. `SIGINT` now runs through the same
  cleanup-then-re-raise path as `SIGTERM`.
- Kept from the earlier, pre-review cut of this section: `agent-doctor`'s
  "Tokens in env" check Mode-gated for `vault-library`; OpenCode's
  bootstrap-instructions pointer actually written; `bootstrap-vps.sh`
  sudo escalation on Oracle's default image; maintainer dogfooding purged
  from the shipped policy files; five resilience gaps in the sync control
  plane (lock-holding subprocess hangs, `vault-push.sh` not taking the
  lock, timer units written but never enabled, phases that could not
  report failure, non-UTF-8 alert config skipping the healthcheck);
  corrupted live config no longer reads as "CLI not installed"; the Codex
  known-bad-version check ported to Windows; stale `ghcr.io/mendableai`
  registry references; Windows CI skip patterns for two bash-only test
  files.

## [0.4.0] - 2026-07-13

A security-hardening and small-team-readiness pass: a dedicated audit found
28 issues across secrets handling, supply chain, injection surfaces, and
network exposure; every one confirmed by an independent adversarial check
before being fixed, and every fix verified against real CI, not just local
tests. Alongside it, the groundwork for evaluating this as shared
infrastructure for a small team, and the sync/skills work started earlier.

### Added

- Declarative team/organization routing: an optional `Team members` section
  in `USER-PROFILE.md`, per-member Council seat files, and a `personal`
  vs. `team` scope on skills. Explicitly a routing convenience, not access
  control. See `docs/team.md` and the new `docs/org-deployment.md`, which
  documents what a shared Cloud-Server backend does and does not protect
  for a small team today.
- Mode (Local-Only vs. Cloud-Server) is now a contract `agent-doctor` and
  `vault-push` actually verify, not just prose the LLM interprets. It stays
  a verified floor, never a ceiling: declaring Cloud-Server never blocks a
  connector you've configured anyway.
- Bearer-token authentication wired into n8n's MCP endpoint, the OCR API,
  and Firecrawl's Redis. None of these had a credential check before on a
  shared deploy.
- Host firewall baseline (`ufw`, idempotent) in the Cloud-Server bootstrap
  script.
- CI gates: ruff baseline, shellcheck, `pip-audit`, Docker Compose
  validation, and PowerShell static analysis. Previously only
  syntax/compile checks ran.
- `agent-skill list|find|show|path`, the small cross-platform command for
  loading exactly one managed skill body on demand.
- Explicit `exposure: manual|core` in the skill manifest, plus a generated
  safe catalog and a one-time `--migrate-legacy` quarantine for old eager
  folders.
- A data-owned `sync/remotes.yaml` policy, typed pull states, and a host-wide
  lock for the complete sync transaction.

### Changed

- Council seats for `codex`/`agy`/`opencode` now launch with an isolated,
  explicitly-allowlisted environment (and an isolated config directory
  where verified live) instead of inheriting the full host environment and
  every application token on it. Closes a path where a prompt-injected diff
  passed to `council code-review` could, in theory, reach a real MCP server
  despite the role prompt's text-only "no tools" instruction. The relay
  mode's output-redaction gate now runs in every Council mode, not only
  relay.
- The MCP manifest's npm-package pin check and its check against literal
  secrets in `env:` values now run on the manifest actually loaded at
  runtime (the user's vault copy), not only against a test fixture.
- Deploy image references pinned to explicit versions, with a Docker digest
  pin on the OCR image now that the leak-scan false positive below is
  fixed. GitHub Actions pinned to commit SHA instead of a mutable tag.
- CI workflow declares least-privilege `permissions: contents: read`.
- Managed skill bodies now live in `~/.agents/skill-library/`, outside eager
  discovery roots. Only explicitly core bodies enter `~/.agents/skills/` or
  Codex's runtime view. Claude retains declared native-lazy views.
- `agent-sync` normalizes unsafe whole-root links before materializing skill
  views, and `agent-doctor` verifies the library, catalog, and core exposure.
- `guard` and `apply` now regenerate runtime derivatives only after proving
  the vault fresh against its authoritative remote. Required phase failures
  are aggregated into a non-zero exit code. Publishing is a separate action,
  with configured mirrors downstream of the authoritative remote.
- Running `agent-sync` without arguments is help-only. The implicit combined
  `full` operation was removed.

### Fixed

- The anti-leak pattern for high-entropy secrets only matched a value
  wrapped in quotes: the same value unquoted (a bare `.env` line, an
  `Authorization: Bearer` header) passed both the CI gate and Council's
  always-on egress scan undetected.
- n8n backups were unencrypted and world-readable, and n8n's own encryption
  key was never set explicitly, so n8n generated one inside the same volume
  the backup archived. A copied backup exposed every credential n8n ever
  held. The documented GPG secrets workflow also decrypted to a
  world-readable temp file for the duration of every edit.
- Path traversal in skill names: an unvalidated manifest entry could write
  or symlink outside the intended skill library (confirmed with a live
  reproduction, not just static reading).
- Bearer tokens (`vault-library`, Firecrawl) were briefly visible on the
  process table via `curl`'s command-line arguments during a doctor probe
  or scrape call.
- `fastapi` bumped 0.115.6 → 0.139.0 (pulls a patched `starlette`), closing
  8 tracked CVEs in the OCR service's dependency chain. Validated with a
  real dependency-resolution check and a live RapidOCR round-trip rather
  than applied blind.
- A dependency-audit exception scoped to the OCR service's known debt used
  to apply to every `requirements*.txt` in the repo, not just that one file.
- Legacy migration preserves declared Claude native-lazy links instead of
  treating them as stale eager copies.
- Dirty, wrong-branch, ahead, diverged, missing-remote, fetch-failed, and
  malformed-manifest states can no longer degrade into a successful-looking
  propagation run.
- The distributed MCP manifest's `filesystem` server no longer mounts the
  user's entire home (a bare `${HOME}` argument). It now mounts two
  explicit, configurable roots: `AGENT_ENGINE_ROOT` and `AGENT_VAULT_DATA`
  (the same canonical engine/data roots the rest of the layer already
  resolves). A user can add more roots as extra `args` entries. The
  `memory` server is no longer mounted by default: it required
  `MCP_MEMORY_OPT_IN` because it is a second, non-authoritative memory
  channel outside the KnowledgeVault.

## [0.3.2] - 2026-07-10

### Fixed

- Windows CI no longer applies POSIX mode-bit assertions to NTFS files.
  The test still verifies that the generated configuration and backup exist;
  owner-only mode checks remain enforced on POSIX, where they are meaningful.

## [0.3.1] - 2026-07-10

### Fixed

- Windows runtime skill directories backed by Junctions now recover safely.
  The provisioner recognizes directory reparse points even on Python builds
  without `Path.is_junction()`, removes a whole-hub loop through the shared
  path adapter, and preserves per-skill Junctions already pointing at their
  hub source instead of recursing into them.

## [0.3.0] - 2026-07-09

### Added

- `AI-INSTALLER.md` / `AI-UNINSTALL.md`: fast, autonomous companions to
  `INIT.md` / `docs/uninstall.md` for an agent to run with minimal
  back-and-forth. Both defer to the existing guide for the actual
  mechanism (no duplicated/divergent instructions) and require explicit
  confirmation before any destructive step.
- `agent-doctor`: a short, pruneable "third-party CLI compatibility" check
  that flags a known-broken Codex CLI release (a real tool-dispatcher
  regression, not a general version pin) instead of failing silently or
  mysteriously when every tool call gets rejected.

## [0.2.0] - 2026-07-09

### Added

- Anti-leak protections, including local hooks and CI leak-scan, guarding
  public changes: a single blocked finding stops the release path.
- Regression test suite (`tests/run.sh`, 40 pytest cases) covering render.py,
  the provisioner, skills-sync.py and agent-doctor.sh in a sandboxed HOME.
- `agent_sync.py`: single cross-platform provisioner replacing the old
  `agent-sync.sh` / `agent-sync.ps1` duplication. The `.sh`/`.ps1` files are
  now 5-line launchers; same CLI, same exit codes, same log file.
- CI job `engine-tests-windows` (pytest on `windows-latest`), so Windows
  coverage no longer depends on physical access to a Windows machine.
- Consumer engine clone version-pin check in `agent-doctor` (S2): flags
  silent drift between the pinned commit and what is actually checked out.
- Data-schema migration framework (`data_migrations()` in `agent_sync.py`):
  versioned, idempotent, backs up affected files before writing. No
  migrations are registered yet — today's data shape is the baseline.
- `VERSION` file and this changelog.
- Path-traversal guard in `skills-sync.py`'s GitHub-origin skill installer.
- Atomic writes (temp file + replace) for live config files the provisioner
  regenerates on every run (`settings.json`, `CLAUDE.md`, the systemd unit,
  generated MCP configs).

### Changed

- All engine strings are English-only. Localizing alerts is a user-data
  concern: the engine calls an optional translator script if the vault
  provides one, falling back silently to English otherwise.
- The systemd timer persists `AGENT_ENGINE_ROOT`/`AGENT_VAULT_DATA` across a
  cutover instead of reverting to the default layout on the next run.
- Personal instance data (the user's own `AGENTS.md`, MCP manifest) is
  always resolved from the data root, never from wherever the engine happens
  to be installed.

### Fixed

- Several engine/data path-resolution bugs where a script silently fell back
  to reading the personal data copy instead of the installed engine after a
  cutover (`agent-doctor`, `skills-sync.py`, the provisioner itself).
- Fresh install with no skills manifest yet: `skills-sync.py` no longer
  crashes, and `agent-doctor`'s skill check no longer hardcodes anyone's
  personal skill names — zero configured skills is a warning, not a
  permanent failure.
- OCR MCP server: read-before-size-check memory exhaustion, double file
  read, and unsanitized multipart filename header injection.
- Symlink race (CWE-59) in a script's temp-file handling.
- A lifecycle-audit script silently auditing the wrong directory when run
  from the engine clone instead of the data root.
- Restored an executable bit lost since the first public release.

### Removed

- `agent-healthcheck.sh`: dead code, fully superseded by `agent_sync.py`'s
  built-in healthcheck step.

## [0.1.0] - 2026-07-07

Initial public release: repositioned as an AgentOps control layer, hardened
the public trust surface, calibrated the README's claims against what the
engine actually does today.
