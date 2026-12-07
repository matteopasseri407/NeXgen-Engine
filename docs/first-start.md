# First start

🇮🇹 [Italiano](it/first-start.md)

Four lines of commands, one question. Everything else is decided for you and can be changed later from a bot's chat.

## What you do

```bash
git clone https://github.com/matteopasseri407/NeXgen-Engine.git ~/KnowledgeVault
cd ~/KnowledgeVault
sh install.sh        # Windows PowerShell: .\install.ps1
nexgen orca plan
```

`install.sh` (or `install.ps1`) runs `nexgen init`. Git and Python 3.11 or later must be there; if one is missing, the
installer says which and how to get it.

## The one question

`nexgen init` asks: "Do you also use other computers, or a phone, with the same assistants?" Answer `y` or press Enter.
That is all it asks. It finds the assistants installed on this computer by itself (Claude Code, Codex, OpenCode,
Antigravity, OpenClaw, DeepSeek Harness), writes your profile, sets up the commands, aligns every assistant and checks the result.

To ask nothing at all, use `nexgen init --yes`. A bot with no keyboard should use that, or `nexgen init --json`, which
prints what it did and what is left, in order, with the command of each step. For the detailed questions (how many
assistants, how many computers, where the services live), use `nexgen init --advanced`.

## What it leaves for you

The last lines say "Ready." when the doctor finds nothing wrong. If something is left, the line says what and which
command fixes it. Then:

1. `nexgen orca plan` lists the steps that set Orca up here: the bot, the panel, the team. Your bot can walk them.
2. Write to your bot in Orca. It runs the rest, and asks before it changes anything. The bot exists only after you press **Create** on its card in Orca.
3. For the team of bots, `nexgen team plan` shows what would be proposed, and `nexgen team offer --run` sends the cards to Orca. See [team.md](team.md).

## Other ways to install

- **As a package**: `uv tool install git+https://github.com/matteopasseri407/NeXgen-Engine` (or `pipx install`). A
  package has no folder for the Vault, so clone one and point at it: `nexgen init --root ~/KnowledgeVault`.
- **Looking first**: `nexgen init --check` writes nothing and says what is missing.
- **Only one computer, no questions**: `nexgen init --yes`.

## Another computer

On each further computer, install the same way. If you answered yes to the question, `nexgen init` on the first
computer set the profile for several computers. Publish your notes with `nexgen vault push` and clone the same Vault
on the other one. See [team.md](team.md) for the roles of each computer.

## If something goes wrong

`nexgen doctor` says what is wrong in plain words, one line each, with the command that fixes it. `nexgen init` already
aligns the computer the first time. Run `nexgen sync` again only after something changes, such as a new server or a new skill;
it is safe to run twice. To take everything out, see [uninstall.md](uninstall.md).
