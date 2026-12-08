# The panel in Orca

🇮🇹 [Italiano](it/panel.md)

On a computer with a screen, NeXgen adds two panels to the right-hand bar of Orca. They show the same things your bot
tells you, in one place, and they use the same commands: nothing the panel does is hidden from the engine.

## Install it

`nexgen orca plan` has a `panel` step. It is the one step you approve yourself: Orca asks, you decide. The plugin is the
`orca-plugin/` folder of the engine. It needs `nexgen` installed on the same computer; if the panel cannot find it,
write its path in the plugin setting "nexgen path".

An engine update does not update the panel inside Orca. When Orca runs an older one, the `panel` step is to do again and
`nexgen doctor` warns, both with the command to run.

## NeXgen: stato

- The engine version, the last alignment, the doctor's verdict and how many items each CLI sees.
- **Updates**: whether a newer engine exists, with an Update button that shows the steps as they go. Third-party skills
  and servers are listed as updated, waiting or withdrawn; for a waiting one you see what changes, then approve.
- **Preparing Orca**: the steps of `nexgen orca plan`, each done, to do or not needed here, with the line to copy
  when a step is yours. No button creates a bot: a bot appears only from its card in Orca.

## NeXgen: strumenti

One list of servers and skills, with a switch for each CLI the engine serves. Orca shows the same server once per CLI; here
it appears once, with the CLIs in columns. A click asks the engine what would change (`--dry-run`), says it in one
sentence, waits for your yes, and only then writes.

The `lazy-mcp` card opens into a group with every server behind the gateway: what it is for, its calls and last use
on this machine, the variables it lacks by name, the tool names already known, and a switch that mounts it directly
(with a preview and your yes). Opening it starts no server.

## What the plugin may run

It opens no network connection and uses no shell. It runs only `nexgen`, with fixed arguments, and only these commands:

- Read only: `nexgen info --json`, `nexgen doctor --json --summary`, `nexgen plan --json`, `nexgen mcp plan --json`,
  `nexgen mcp plan --inside --json`, `nexgen update --check --json`, `nexgen skills update --check --json`, `nexgen mcp update --check --json`,
  `nexgen orca plan --json`, and the `--show` and `--dry-run` forms of the commands below.
- After your confirmation in the panel: `nexgen mcp exposure`, `nexgen mcp target`, `nexgen skill target`, `nexgen skills update --approve`
  and `nexgen mcp update --approve`, each with `--json`.

Names from the engine are checked before they become an argument. The list is in `orca-plugin/src/commands.ts`, and a
test keeps the list and the file the same.
