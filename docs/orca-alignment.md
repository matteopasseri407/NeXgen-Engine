# Orca on several computers

🇮🇹 [Italiano](it/orca-alignment.md)

An Orca account copies nothing between computers: bots, memory, MCP servers, plugins and projects stay on each one.
NeXgen compares plugins and bots with one file in the Vault, `orca.yaml`, beside the MCP manifest
(`03-INFRA/agent-universal-layer/mcp/`). Start from
[`orca.yaml.example`](../03-INFRA/agent-universal-layer/mcp/orca.yaml.example).

## The commands

- `nexgen orca plan [--json]`: what is missing, extra or different on this computer.
- `nexgen orca apply [--dry-run] [--json]`: offers the missing bots and prints the command for the rest.
- `nexgen sync` adds one line when this computer differs, and `nexgen doctor` has one too.

Without `orca.yaml`, or without Orca, nothing happens. It works on a server with no screen.

## What stays with a person

- **Installing, updating or enabling a plugin**, on each computer: that is your approval. The engine runs none of
  those commands, it prints them.
- **Creating a bot.** The engine only offers the card, and Orca takes an offer from a bot's chat only. Running
  `apply` twice before you answer a card offers it twice. The model is set by you: Orca has no option for it.
- **Removing** anything extra, and changing the agent of a bot that exists.

The engine's own panel does not go in `orca.yaml`: `nexgen orca plan` and `nexgen doctor` already say when Orca runs
an older one. Finished workspaces are another command, `nexgen orca clean`.

## A server whose Orca keeps its own configuration folder

If the service that runs Orca sets `XDG_CONFIG_HOME`, its bots read that folder instead of `~/.config`: they miss
your GitHub sign-in (`gh`), your git and OpenCode configuration and the files in `environment.d`. `nexgen doctor`
names what is missing and prints the links that give it to them. It creates none: you chose that folder.

A bot's own memory is never copied between computers: what must be shared goes in the Vault. The file holds no secret.
