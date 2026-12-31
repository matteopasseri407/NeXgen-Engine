# Dreaming

[Italiano](../it/dreaming.md)

Dreaming reviews shared Vault notes and bot memory. It starts with changed notes and a rotating sample of older notes, up to 10 old notes per pass by default.
Dreaming repairs unambiguous wikilinks before consulting the model.
For each memory candidate, it searches the whole text of every eligible note and supplies the sentences that talk about the same thing, from up to three notes.
The model compares the fact with what is already saved and proposes adding it to a note, creating a note for a new topic, or leaving it alone.
Without the model, Dreaming refuses a proposal that points to bot memory or outside the Vault, that only points to a private bot memory file, or that repeats a fact already written in any eligible note; the diary records the reason.
A fact counts as repeated when a sentence has the same subject and the same dates and numbers.
When the subject matches and a date or number differs, the proposal is reported as a conflict: the diary shows both sentences and the note, and nothing is written.
This check compares words, so a rewording that shares none of them can still pass: read the proposal before approving it.
When the model fails, the diary keeps the exit code and a short, redacted tail of the error text, and says in plain words when the usage limit was reached.
Before a note is merged or archived, the model is asked again with the whole text of the notes involved, in parts of 12,000 characters, at most four; every part must say yes. A longer note, or no clear yes, and nothing is proposed; the diary says why.
An operation on a note that was already proposed or refused does not come back until one of its notes changes. The saved proposals are the record: to run one you left pending, use its ID.
Identical rows appear once with all their authors.
Bot memory is read-only. Dreaming copies approved facts into the Vault and leaves the originals in place.
The engine excludes sensitive folders and tags before constructing the prompt.

## Set up

Copy the [configuration template](../../03-INFRA/agent-universal-layer/dreaming.yaml) to `03-INFRA/agent-universal-layer/dreaming.yaml` in your Vault, or pass `--config PATH` for a file local to this computer.
Set `model.command` to an argument list for your model runner.

```yaml
model:
  command: [claude, -p, --model, claude-haiku-5-5, --output-format, json, --tools=, --disable-slash-commands, --strict-mcp-config, --no-session-persistence, --system-prompt, "You answer with one JSON array only."]
```

In the live trial, this example ran without tools and used about 1,500 tokens in addition to the collected text.
Any command that reads the prompt on stdin and returns one JSON array on stdout works.
Dreaming stays off when that list is empty.
`nexgen doctor` checks that the executable can be found when a command is configured.

The default mode, `proponi`, saves proposals for approval.
If several computers share a Vault, enable Dreaming on **one computer only**, the one hosting the writable checkout.
Use a local config file or `NEXGEN_DREAM_CONFIG` when the Vault configuration is shared across computers.
The Automations role proposes a nightly check and runs Dreaming only when the check finds work.

| Command | Behavior |
|---|---|
| `nexgen vault dream --check` | Tests for work without starting a model. Exits 0 when there is work, 1 when there is nothing to do or Dreaming is off, 2 when the check fails. A failure also goes in the diary. |
| `nexgen vault dream --dry-run` | Saves a proposal, even on a computer configured for automatic application. |
| `nexgen vault dream` | Runs one pass in the configured mode. |
| `nexgen vault dream --last` | Prints the latest diary entry, including decisions, refusals and pending approvals. |
| `nexgen vault dream apply --proposal ID` | Approves a saved plan without calling a model. Each operation refuses notes that changed since the proposal. |

Add `--json` for machine-readable output.
The diary records the model calls of each pass and the tokens in and out when the command prints them: `--output-format json` with `claude -p`, or an OpenAI-style reply. Otherwise they read as not reported.
The diary and proposals stay in the local engine state under `dreaming/`.
Set `limits.backlog_notes` to tune rotation, `limits.notes` to cap changed notes, and `limits.operations` and `limits.rows` to cap work and memory input.
The default is 20 memory candidates per pass.
Use `archive_root` and `promote_folder` to select the destination folders, and `exclude.folders`, `exclude.prefixes`, `exclude.tags` and `exclude.bots` to configure the input exclusions.

## What applying does

The engine writes in an isolated Git clone without an `origin`, with one commit per operation and one for the Vault's cleanup register.
It audits that the clone is clean, the history is linear and only the planned files changed.
Dreaming refuses moves with inbound links and changes that introduce broken links.
When publication is configured, Dreaming pushes the audited commits to the configured Vault remote without rewriting history, then fast-forwards the local Vault if its branch and working tree still match the starting point.
Set `GROOM_NOPUSH=1` to keep the audited commits local.
A merge is refused when a sentence of the absorbed note that carries a date, a figure, a path, a command or a link would not be in the note that stays; the diary lists the sentences.
When adding to an existing note, Dreaming appends one line with the date and the bot authors.
