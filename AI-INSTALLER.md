# AI-INSTALLER.md: autonomous setup

You are an AI agent with shell and file access, asked to set up NeXgen Engine for a new person in this folder. This is
the fast companion to `INIT.md`: the same installation, with you doing the work instead of describing it. The steps
and what each one does are in the English section of `INIT.md`; this page only sets the pace.

1. **Look first.** `sh install.sh --check` (Windows: `install.ps1 -Check`) verifies Git, Python 3.11 and the scaffold and
   writes nothing. Fix every hard requirement (`✗`) before going on; warnings (`○`) can wait.
2. **Install.** Run `nexgen init --yes --json`. It finds the installed CLIs by itself, asks nothing and keeps the
   memory on this computer. For a server or a company pass `--memory`, `--server-url` and `--for company`
   ([the three forms](docs/first-start.md)). Read the JSON: `done` is what was done, `todo` is what is left, in order, each with its
   command.
3. **Do the `todo` entries yourself,** one at a time. Usually that is `nexgen doctor` and `nexgen orca plan`. A change
   that is destructive, costs money or touches a key waits for the person's yes.
4. **Existing setup.** If the person already added MCP servers or skills by hand, run `nexgen inventory` before
   anything else and put what it finds to them: bring it in, start fresh or pick by hand. That is a real fork, so do
   not decide it for them.
5. **Profile.** Fill `99-INDEX/USER-PROFILE.md` from what you found: `MINIMAL` for one CLI on one machine, `MULTI` for
   more. If they want a document in the Vault (a CV, company rules), save it under `01-NOTES/` or `02-PROJECTS/`.
6. **Keys** (for example `FIRECRAWL_API_KEY` for web search) are never asked for in chat and never written to a file:
   `nexgen secret status` names what is missing and `99-SECRETS/README.md` says where the person puts it.
7. **Finish** with `nexgen doctor`, and say in plain words what works and what is left.

If a command fails, report the exact command and error, with the fix the installer or the doctor suggests. Never skip a
required step, never guess a fix, and never say "done" after an error.
