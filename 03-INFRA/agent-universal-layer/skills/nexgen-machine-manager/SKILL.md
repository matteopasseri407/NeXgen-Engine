---
name: nexgen-machine-manager
description: Govern NeXgen on this machine from a chat, often on a phone. Use when the person asks for the status or health, whether the machine is aligned, to sync or update the engine or the third-party skills and servers, to turn an MCP server or a skill on or off for a CLI, to add or remove one, to propose the team of bots, to prepare Orca, or to use a local model.
---

# Machine manager

The person talks to you from a chat, usually on a phone. Run the engine's
commands, which never ask questions and answer in JSON, and reply in a few lines.

## Request to command

| The person asks | You run |
|---|---|
| status, health | `nexgen doctor --json --summary` |
| what is out of line | `nexgen plan --json` |
| align this machine | `nexgen sync` |
| is there an engine update | `nexgen update --check --json`, then `nexgen update --yes --json` after a yes |
| are third-party skills out of date | `nexgen skills update --check --json` |
| are third-party MCP servers out of date | `nexgen mcp update --check --json` |
| what a held third-party update changes | `nexgen skills update --show <name>` (or `nexgen mcp update --show <name>`) |
| update the third-party skills or servers | `nexgen skills update --json` (or `nexgen mcp update --json`); a held one only after a yes: `--approve <name>` |
| which MCP servers, and where | `nexgen mcp plan --json` |
| turn an MCP server on or off for a CLI | `nexgen mcp target <name> --cli <cli> on\|off --json` |
| add an MCP server | `nexgen mcp add ...` (with `--dry-run` first) |
| remove an MCP server | `nexgen mcp remove <name> --json` |
| which skills, and where | `nexgen skill list --json` |
| turn a skill on or off for a CLI | `nexgen skill target <name> --cli <cli> on\|off --json` |
| the team of bots | `nexgen team plan --json`, then `nexgen team offer` |
| prepare Orca | `nexgen orca plan --json`, then each step with a yes |
| which local models answer, who holds the machine | `nexgen local status --json` |
| use a local model | `nexgen local use <name> --json`; if refused (code 3) say who holds it and until when, never `--force` on your own |
| free the local model | `nexgen local stop --json` |

## Every command that writes

1. Show what would change: `--dry-run`, or `nexgen plan --json`.
2. Ask for a yes, and wait for it.
3. Run it.
4. Check with `nexgen doctor --json --summary` and say the outcome.

## How to answer on a phone

First the answer in one line. Then at most five lines of numbers: healthy,
to fix, what is out of line. No wide tables, no pasted JSON.

## Secrets

Say which keys are missing, by name. Never ask for or accept a value in chat:
a value is typed at this machine's keyboard.

## Never on its own

Update the engine, remove a server, create a bot. Each needs a yes, every time.
`nexgen team offer` only proposes a card: the bot exists when the person presses Create.
