# Guides

🇮🇹 [Italiano](it/README.md)

Start at the top. Each page is short and written for a person, not for a developer.

1. [First start](first-start.md): install, choose where the memory lives, then write to your bot.
2. [Every day, from the phone](daily-use.md): what to ask the bot, with example sentences and the command it runs.
3. [Updating](updating.md): the engine, skills and servers made by others, approving, going back.
4. [Team and company](team.md): the roles, setting up a company, who may read what in the Vault.
5. [Saving by itself](auto-save.md): the bot writes durable facts into the Vault without being asked.
6. [The browser](browser.md): the assistant works in your own Chrome.
7. [Local models](local-models.md): one model that runs on your computer, one at a time.
8. [The panel in Orca](panel.md): the same things, in two panels.
9. [Keys and passwords](secrets.md): where they are kept, the four commands, what a bot can and cannot do.
10. [Add-ons](addons.md): separate projects that work with NeXgen and Orca; the engine does not install them.

## For whoever works on the engine

- [Architecture contract](architecture-contract.md): what must always be true, component by component.
- [Sync contract](sync-contract.md): pull, lock, exit codes, and what a sync writes.
- [The six assistants](clis.md): what the engine carries to each, the DeepSeek Harness profiles, and DeepSeek Harness next to OpenCode.
- [What gets written, and what is installed](what-gets-written.md): every file the installers and the sync create, and who owns each server and skill.
- [Update details](upgrade.md): channels, the engine's own Python, servers on a server, and the release packages.
- [Lazy servers](lazy-mcp.md) and [lazy skills](lazy-skills.md): how the gateway and the skill library work.
- [Memory spaces](spaces.md): one shared memory and restricted ones, which computers get each, roles.
- [Orca on several computers](orca-alignment.md): one file keeps plugins and bots aligned, and what stays with you.
- [Vault access in a company](vault-company-access.md): one key per computer, spaces, who wrote what.
- [Map of the code](codebase-map.md): its sections; a script prints one line per module.
- [Branches and releases](agent-lanes.md): where work happens and how a release goes out.
- [Uninstall](uninstall.md), [Security](../SECURITY.md), [Contributing](../CONTRIBUTING.md).
