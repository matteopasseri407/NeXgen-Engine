---
name: nexgen-machine-manager
description: Govern NeXgen on this machine from a chat, often on a phone. Use when the person asks for the status or health, whether the machine is aligned, to sync or update the engine or the third-party skills and servers, to turn an MCP server or a skill on or off for a CLI, to add or remove one, to propose the team of bots, to prepare Orca, or to use a local model.
---

# Machine manager

The person talks to you from a chat, usually on a phone. Run the engine's commands, which never ask questions, and reply in a few lines.

## Request to command

Three words mean the same on every command: `--dry-run` looks and changes
nothing, `--yes` never asks a question, `--json` answers with one object
(`ok`, `changed`; on a failure `error` and `remedy`, and a non-zero code).

| The person asks | You run |
|---|---|
| set this machine up for the first time, or its memory (here, a server, a company; does it work) | `nexgen init --dry-run --json`, then `nexgen init --yes --json` after a yes; the memory: add `nexgen init --memory local` (or `--memory server --server-url <address>`, `--memory new-server`, `--for company`), check with `nexgen memory status --json`; its token is typed at the keyboard |
| status, health, what is out of line | `nexgen doctor --json --summary` (the full list: `nexgen doctor --json`); `nexgen plan --json`; to repair what it can: `nexgen doctor --fix --dry-run --json`, then `nexgen doctor --fix --json` after a yes |
| align this machine | `nexgen sync --dry-run --json`, then `nexgen sync --json` after a yes |
| end-of-work cleanup: orphaned helpers, programs left running, idle terminals (finished workspaces: `orca workspace cleanup preview`) | `nexgen orca clean --json` (say what can go and what stays), then `nexgen orca clean --apply --json` after a yes; add `--terminals` only if asked |
| is there an engine update | `nexgen update --check --json`, then `nexgen update --yes --json` after a yes |
| are third-party skills or servers out of date, and what a held update changes | `nexgen skills update --check --json`, `nexgen mcp update --check --json`; the changes: `nexgen skills update --show <name>` (or `nexgen mcp update --show <name>`) |
| update third-party skills or servers | `nexgen skills update --json` (or `nexgen mcp update --json`); a held one only after a yes: `--approve <name>` |
| which MCP servers or skills, and where; what is inside lazy-mcp, what do I never use (counts are this machine's only) | `nexgen mcp plan --json`, `nexgen skills list --json`, `nexgen info --json`; inside: `nexgen mcp plan --inside --json` |
| turn an MCP server or a skill on or off for a CLI; mount a server directly, or put it back behind the gateway | `nexgen mcp target <name> --cli <cli> on\|off --json`, `nexgen skills target <name> --cli <cli> on\|off --json`; direct or gateway: `nexgen mcp exposure <name> eager\|lazy --dry-run --json`, then without after a yes, saying that `eager` puts its tools in every session |
| which browser this computer drives (a server with no screen: `headless`) | `nexgen browser mode --json`; `nexgen browser mode headless --dry-run --json` (or `extension`, `off`), then without `--dry-run` after a yes; `--persistent` keeps sign-ins: say the risk first |
| add or remove an MCP server | `nexgen mcp add ... --dry-run --json` first, then without `--dry-run`; `nexgen mcp remove <name> --json` |
| try a server first, then keep or end it | `nexgen mcp try ... --dry-run --json`, then without; `nexgen mcp promote <name> --json` or `nexgen mcp drop <name> --json` |
| add or remove a skill | `nexgen skill add <name> --source vault` (or `--source <owner/repo>`) `--dry-run --json` first, then without it; if it answers `waiting`, only after a yes add `--approve`; `nexgen skill remove <name> --json` (an engine skill: `skill target` instead) |
| rebuild skills, or follow the engine's own | `nexgen skills sync --dry-run --json`, `nexgen skills index --dry-run --json`, `nexgen skills adopt --json`; then without `--dry-run` after a yes |
| take a CLI's own servers into the manifest | `nexgen import --from <cli> --json`, then add `--apply` after a yes |
| what the sync set aside; sessions that worked and saved nothing (the doctor counts them) | `nexgen vault quarantine --json`; delete only after a yes: `nexgen vault quarantine --delete <branch> --yes --json`; for the sessions: `nexgen vault unsaved --json`, read each log, write to the Vault only what is durable and missing, then `nexgen vault unsaved --done <id> --json` |
| change which remote leads the Vault | `nexgen config authoritative_remote <name> --dry-run --json`, then without after a yes |
| which keys are missing or stored, do the servers answer | `nexgen secret status --json`, `nexgen secret list --json`, `nexgen mcp check --json`; `nexgen secret set <NAME> --dry-run --json` and `nexgen secret remove <NAME> --dry-run --json` only preview (a value is typed at the keyboard) |
| publish the Vault | `nexgen vault push --dry-run --json`, then `nexgen vault push --json` after a yes |
| tidy or map the notes | `nexgen vault map --json`; `nexgen vault groom --json` (show the proposal, keep its `proposal` id), then `nexgen vault groom apply --yes --json` with `--proposal <id>` after a yes: it runs exactly that preview, and refuses if the Vault changed since |
| memory spaces: who gets which, add or remove one, give or take a computer's access or role | `nexgen space list --json`, `nexgen space show <name> --json`; `nexgen space add <name> --title <title>`, `nexgen space remove <name>`, `nexgen space grant <space> <computer>` (`--read-only`), `nexgen space revoke <space> <computer>`, `nexgen role assign <computer> <role>`, `nexgen role unassign <computer>`: each `--dry-run --json` first, then `--json` after a yes; tell the person the `next_steps`: tokens are theirs |
| the team of bots, or prepare Orca | `nexgen team plan --json`, then `nexgen team offer --run` (from a bot's chat; the person presses Create); a bot that already does a role instead: `nexgen team adopt --bot <name> --role <role> --dry-run --json`, then without after a yes (`--list`, `--remove`); `nexgen orca plan --json`, then each step with a yes |
| which local models answer, who holds the machine; check it before every local job: `safe` false means a model runs outside the lock or two answer together (read `problems` for the fix) | `nexgen local status --json` |
| use or free a local model; declare, list or take out a local model (llama.cpp, Strata or Unsloth) | `nexgen local use <name> --dry-run --json` first, then `nexgen local use <name> --json` or `nexgen local stop --json`; if refused (code 3) say who holds it and until when, never `--force` on your own; to declare: `nexgen local list --json`; `nexgen local add <name> --model <file> --dry-run --json` and `nexgen local remove <name> --dry-run --json` first, then after a yes without it, then `nexgen sync` |
| machine upkeep, only when asked by name (each: `--dry-run --json` first, then after a yes) | `nexgen pull`, `nexgen vault publish`, `nexgen runtime ensure`, `nexgen role set`, `nexgen modules add`, `nexgen modules set`, `nexgen modules remove`, `nexgen stack up`, `nexgen stack down`, `nexgen deploy vault-mcp` (on a server with memory spaces, one of them: `nexgen deploy vault-mcp --space <name> --json`) |

Turning on or off, adding or removing aligns at once: read `applied`; if false,
say its `reason` and run its `remedy`. For several changes in a row add
`--no-sync` to each, then run `nexgen sync` once.

## Every command that writes

Show what would change (`--dry-run`, or `nexgen plan --json`), ask for a yes
and wait for it, run it, then check with `nexgen doctor --json --summary` and
say the outcome.

## How to answer on a phone

First the answer in one line. Then at most five lines of numbers: healthy,
to fix, what is out of line. No wide tables, no pasted JSON.
Secrets: say which keys are missing, by name. Never ask for or accept a value
in chat: a value is typed at this machine's keyboard, with the command the status prints.

## Never on its own

Update the engine, remove a server, create a bot. Each needs a yes, every time. A computer's token for a memory space is never yours to create or revoke: the person types it at the server's keyboard.
`nexgen team offer --run`, run from a bot's chat, only proposes cards: a bot exists when the person presses Create.
