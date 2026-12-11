# Dreaming

[Italiano](../it/dreaming.md)

Dreaming reviews shared Vault notes and bot memory. It starts with changed notes and a rotating sample of older notes, up to 10 old notes per pass by default.
Dreaming repairs unambiguous wikilinks and prepares one Vault note for identical facts saved by different bots.
When a decision needs judgment, the configured model receives a limited set of excerpts and returns a plan.
Facts corroborated by multiple bots move to the top of the prompt, including matches that differ in dates, case or punctuation.
By default, Dreaming considers a fact for promotion only after two different bots have recorded it.
Set `promote.min_bots: 1` to include single-bot facts and topic notes.
The engine excludes sensitive folders and tags before constructing the prompt.

## Set up

Copy the [configuration template](../../03-INFRA/agent-universal-layer/dreaming.yaml) to `03-INFRA/agent-universal-layer/dreaming.yaml` in your Vault, or pass `--config PATH` for a file local to this computer.
Set `model.command` to an argument list for your model runner.

```yaml
model:
  command: [claude, -p, --model, claude-haiku-5-5, --tools=, --disable-slash-commands, --strict-mcp-config, --no-session-persistence, --system-prompt, "You answer with one JSON array only."]
```

In the live trial, this example ran without tools and used about 1,500 tokens in addition to the collected text.
Any command that reads the prompt on stdin and returns one JSON array on stdout works.
Dreaming stays off when that list is empty.
`nexgen doctor` checks that the executable can be found when a command is configured.

The default mode, `proponi`, saves proposals for approval.
Enable `mode: applica` on **one computer per Vault**, the computer hosting its writable checkout.
If the configuration is shared with other computers, use a local config file or `NEXGEN_DREAM_CONFIG` to select `applica` only there.
The Automations role proposes a nightly check and runs Dreaming only when the check finds work.

| Command | Behavior |
|---|---|
| `nexgen vault dream --check` | Tests for work without starting a model. Exits 0 when there is work. |
| `nexgen vault dream --dry-run` | Saves a proposal, even on a computer configured for automatic application. |
| `nexgen vault dream` | Runs one pass in the configured mode. |
| `nexgen vault dream --last` | Prints the latest diary entry, including decisions, refusals and pending approvals. |
| `nexgen vault dream apply --proposal ID` | Approves a saved plan without calling a model. Each operation refuses notes that changed since the proposal. |

Add `--json` for machine-readable output.
The diary and proposals stay in the local engine state under `dreaming/`.
Set `limits.backlog_notes` to tune rotation, `limits.notes` to cap changed notes, and `limits.operations` and `limits.rows` to cap work and memory input.
Use `archive_root` and `promote_folder` to select the destination folders, and `exclude.folders`, `exclude.prefixes`, `exclude.tags` and `exclude.bots` to configure the input exclusions.

## What applying does

The engine writes in an isolated Git clone without an `origin`, with one commit per operation and one for the Vault's cleanup register.
It audits that the clone is clean, the history is linear and only the planned files changed.
Dreaming refuses moves with inbound links and changes that introduce broken links.
When publication is configured, Dreaming pushes the audited commits to the configured Vault remote without rewriting history, then fast-forwards the local Vault if its branch and working tree still match the starting point.
Set `GROOM_NOPUSH=1` to keep the audited commits local.
The engine asks Orca to forget a promoted row only after the local promotion has succeeded, within the row removal limit for that pass.
The diary records if Orca could not confirm a removal.
