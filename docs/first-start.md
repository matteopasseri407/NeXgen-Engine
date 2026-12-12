# First start

🇮🇹 [Italiano](it/first-start.md)

Four lines of commands, two questions about your memory. Everything else is decided for you and can be changed later from a bot's chat.

## What you do

```bash
git clone https://github.com/matteopasseri407/NeXgen-Engine.git ~/KnowledgeVault
cd ~/KnowledgeVault
sh install.sh        # Windows PowerShell: .\install.ps1
nexgen orca plan
```

`install.sh` (or `install.ps1`) runs `nexgen init`. On a clean Linux machine, install Git, Python 3.11 or later, and
Python's `venv` support first (`sudo apt install git python3 python3-venv` on Ubuntu). `curl` is not required for this
clone-and-install route; it is used only by the optional `uv` installation command if Python is missing. Node.js/npm
are optional and are needed only for MCP connectors or skills installed through `npx`. The installer says if a required
prerequisite is missing.

The commands are installed in `~/.local/bin`. When that directory is not on `PATH`, the installer prints the exact
line to add to your shell's startup file; add it, then open a new shell. It never edits shell files for you.
If this computer has no screen, run Orca on it as a remote server with `orca-ide serve`; see [Orca's remote server guide](https://orca.dev/docs/remote-servers).

## The questions

`nexgen init` asks who the memory is for (only you, or a company) and where it lives (this computer, a server you
have, or a server you are preparing). Press Enter twice and the memory stays on this computer. It then shows what it
will do. It finds the assistants installed here by itself (Claude Code, Codex, OpenCode, Antigravity, OpenClaw,
DeepSeek Harness), writes your profile, sets up the commands, aligns every assistant and checks the result.

Every question has an option, for a bot or an installer with no keyboard: `--for me|company`,
`--memory local|server|new-server`, `--server-url`, and for a company `--company-role`, `--spaces` (`--computer-name` only checks the hostname).
`nexgen init --yes` asks nothing and keeps the memory on this computer. `--dry-run` shows the plan and writes nothing,
`--json` answers with one object. For the detailed questions use `nexgen init --advanced`.

## The three forms of the memory

**On this computer.** No server and no Docker. The Vault folder is a Git repository, every assistant writes into it
through the same program, and each change is a commit that says which assistant made it.

```bash
nexgen init --yes
nexgen memory status
```

**On your own server**, for several computers. The server is an always-on computer you rent.

```bash
nexgen init --memory server --server-url https://memory.example.com/mcp
nexgen secret set VAULT_LIBRARY_TOKEN --this-host
```

The second line is typed by you: the installation never asks for the token and never writes it in a readable file.
It needs the `age` program. No server yet? `nexgen init --memory new-server` prints the command to run on it and keeps
the memory here meanwhile.

**For a company**, with a server, several memory spaces and a role for each computer. The common space is always
there; the others are chosen by you.

```bash
nexgen init --for company --memory server --server-url https://memory.example.com/mcp \
  --company-role office --spaces administration,staff
```

The installation writes `spaces.yaml` in the Vault and gives this computer the spaces it creates, under its
hostname. A space that already exists is never granted by the installation: it prints `nexgen space grant` for whoever
decides. A role is assigned only if `spaces.yaml` already declares it, otherwise it is left as an open step. Tokens and
server instances are listed too. See [spaces.md](spaces.md).

**Changing form later.** Run `nexgen init` again: it shows the current form and changes nothing unless you ask. Going
from one computer to a server, your notes stay where they are and become the content of the common space when you push
them to the empty server: the installation prints the two commands. A computer installed before these questions keeps
working as it does today. `nexgen doctor` and `nexgen plan` say the form in one line and what is still missing.

## What it leaves for you

The last lines say "Ready." when the doctor finds nothing wrong. If something is left, the line says what and which
command fixes it. Then:

1. `nexgen orca plan` lists the steps that set Orca up here: the bot, the panel, the team. Your bot can walk them.
2. Write to your bot in Orca. It runs the rest, and asks before it changes anything. The bot exists only after you press **Create** on its card in Orca.
3. For the team of bots, `nexgen team plan` shows what would be proposed, and `nexgen team offer --run` sends the cards to Orca. See [team.md](team.md).

## What is ready, and your one choice

Ready without configuring anything:

- The operating rules, as skills every assistant can load: `nexgen-orchestrate` and `nexgen-working-style`.
- The save reminder at the end of a work session, and the rule to save durable facts without being asked.
- Two automations proposed by `nexgen orca plan`, each behind a check with no model: the weekly health check and the
  daily end-of-work cleanup. They start nothing until the Machine bot exists and you accept them; run the plan again
  after creating it, and the commands name the cheaper model.

The one choice is yours: **which model decides and which ones do the work**. Pick a strong model for the bots that
plan and check, and cheaper ones for the rounds. To write it down once, with an optional reserve, copy
`03-INFRA/agent-universal-layer/mcp/team-models.yaml.example` to `team-models.yaml` in the same folder. See
[team.md](team.md).

## Other ways to install

- **As a package**: `uv tool install git+https://github.com/matteopasseri407/NeXgen-Engine` (or `pipx install`). A
  package has no folder for the Vault, so clone one and point at it: `nexgen init --root ~/KnowledgeVault`.
- **Looking first**: `nexgen init --check` writes nothing and says what is missing.
- **Only one computer, no questions**: `nexgen init --yes`.
- **From a package**: the memory on this computer works there too.

## Another computer

On each further computer, install the same way. If you chose a server, `nexgen init` on the first
computer set the profile for several computers. Publish your notes with `nexgen vault push` and clone the same Vault
on the other one. See [team.md](team.md) for the roles of each computer.

## If something goes wrong

`nexgen doctor` says what is wrong in plain words, one line each, with the command that fixes it. `nexgen init` already
aligns the computer the first time. Run `nexgen sync` again only after something changes, such as a new server or a new skill;
it is safe to run twice. To take everything out, see [uninstall.md](uninstall.md).
