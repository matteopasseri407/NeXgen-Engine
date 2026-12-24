# Every day, from the phone

🇮🇹 [Italiano](it/daily-use.md)

You write to a bot in Orca, on the phone or on the computer. The bot is the Machine bot of that computer. It runs the
engine's commands, which never ask questions and answer in a form a bot reads, and it tells you the result in a few lines.

These commands manage servers in your private manifest; add a third-party server with `nexgen mcp add` first.

## What to ask, and what the bot runs

| You write | The bot runs |
|---|---|
| "How is this computer?" | `nexgen doctor --json --summary` |
| "Is anything out of line?" | `nexgen plan --json` |
| "Fix it." | `nexgen sync` |
| "Is there a new version?" | `nexgen update --check --json` |
| "Are the third-party skills up to date?" | `nexgen skills update --check --json` |
| "Are the third-party servers up to date?" | `nexgen mcp update --check --json` |
| "Which servers does Codex have?" | `nexgen mcp plan --json` |
| "What is inside lazy-mcp?" / "What do I never use?" | `nexgen mcp plan --inside --json` |
| "Mount that server directly." | `nexgen mcp exposure <name> eager --dry-run --json`, then without; `lazy` puts it back |
| "Turn the filesystem server off for Codex." | `nexgen mcp target filesystem --cli codex off --json` |
| "Which skills are installed?" | `nexgen skill list --json` |
| "Turn that skill off for OpenCode." | `nexgen skill target <name> --cli opencode off --json` |
| "Add this skill." | `nexgen skill add <name> --source vault` or `--source <owner/repo>`, with `--dry-run` first; a held one only after your yes: `--approve` |
| "Remove that skill." | `nexgen skill remove <name> --json` |
| "Add this server." | `nexgen mcp add ...`, with `--dry-run` first |
| "Remove that server." | `nexgen mcp remove <name> --json` |
| "Try this server first." | `nexgen mcp try <name> --command <program> --dry-run --json`, then without |
| "Keep the server on trial." | `nexgen mcp promote <name> --json` |
| "End the trial." | `nexgen mcp drop <name> --json` |
| "Do the servers really answer?" | `nexgen mcp check --json` |
| "Put the skills back in place." | `nexgen skills sync --json` |
| "Rebuild the skill index." | `nexgen skills index --json` |
| "Follow the engine for its own skills." | `nexgen skills adopt --all --dry-run --json`, then without |
| "Stop the connector services." | `nexgen stack down --json` |
| "Take over Codex's own servers." | `nexgen import --from codex --json`, then with `--apply` |
| "What did the sync set aside?" | `nexgen vault quarantine --json`; to delete one, `--delete <branch> --yes` |
| "Use that remote for the Vault." | `nexgen config authoritative_remote <name> --dry-run --json`, then without |
| "Set up Orca." | `nexgen orca plan --json`, then each step |
| "Do the end-of-work cleanup." | `nexgen orca clean --json`, then `nexgen orca clean --apply --json` (helpers and programs left running; `--terminals` also closes idle terminals; finished workspaces are Orca's own Workspace Cleanup) |
| "Propose the team." | `nexgen team plan --json`, then `nexgen team offer --run` from a bot's chat; you press **Create** |
| "Use the local model." | `nexgen local use <name> --json` |

## How a change goes

Anything that writes goes in four moves, and you only do the second:

1. The bot shows what would change, with `--dry-run` or `nexgen plan`.
2. You say yes, or no.
3. The bot runs it.
4. The bot checks with the doctor and tells you.

These need a yes every time: updating the engine, removing a server, creating a bot. A bot is created only when you
press **Create** on its card in Orca.

## A real exchange

> **You:** turn the filesystem server off for Codex
> **Bot:** I will turn `filesystem` off for Codex only. Claude, OpenCode and Antigravity keep it. Do it?
> **You:** yes
> **Bot:** Done. Doctor: all fine. Codex sees the change the next time it starts.

Behind it the bot ran `nexgen mcp target filesystem --cli codex off --dry-run`, then without `--dry-run`, then the doctor.

## Secrets

If a key is missing, the bot says which one by name. It never asks for the value in the chat: you type it at that
computer's keyboard. The Vault does not keep secrets in clear text, see [SECURITY.md](../SECURITY.md).

## Without the bot

Every line above works in a terminal. Add `--help` to see the options of a command.
