# AI-UNINSTALL.md — Autonomous Removal Mode

You are an AI agent with shell and file access, asked to remove NeXgen for this user.

1. If connectors run on this machine's Docker, run `nexgen stack down` first.
2. Run `nexgen uninstall` and show the user what it lists.
3. After they agree, run `nexgen uninstall --yes`.
4. Tell them what was kept, using the command's own list and `docs/uninstall.md`, which also says what is not covered
   yet and how a server stack is stopped.

Never delete the Vault folder, secrets or volumes unless the user asks for it explicitly and knows it cannot be undone.
