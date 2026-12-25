# NeXgen Engine

<p align="center">
  <picture>
    <source srcset="assets/nexgen-architecture-banner.webp" type="image/webp">
    <img src="assets/nexgen-architecture-banner.png" alt="NeXgen Engine, AI operating layer" width="100%" loading="eager">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/matteopasseri407/NeXgen-Engine/actions/workflows/ci.yml"><img src="https://github.com/matteopasseri407/NeXgen-Engine/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/matteopasseri407/NeXgen-Engine/releases/latest"><img src="https://img.shields.io/github/v/release/matteopasseri407/NeXgen-Engine?display_name=tag&label=latest%20version" alt="Latest version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue" alt="License"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-00E5B8?logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/platform-linux%20%7C%20windows-lightgrey" alt="Linux and Windows">
</p>

<p align="center">
  <a href="README.it.md">🇮🇹 Italiano</a> · <a href="docs/README.md">Guides</a> · <a href="CHANGELOG.md">Changelog</a>
</p>

NeXgen Engine is the kit under Orca. Orca is the front door: bots, chats, workers and an app for your phone. NeXgen
puts the same skills, MCP servers, instructions, secrets and memory (the Vault) on every CLI and every computer you use.

It is for people who pay for several AI subscriptions, and for small companies that want the same setup on every
computer without doing it by hand. Orca does not do this part: it keeps Claude Code, Codex, OpenCode, Antigravity, OpenClaw and DeepSeek Harness
configured the same way, checks that they still are, keeps the secrets in one place, and remembers in plain files you
can read.

## Start

Linux, line by line in one window:

```bash
git clone https://github.com/matteopasseri407/NeXgen-Engine.git ~/KnowledgeVault
cd ~/KnowledgeVault
sh install.sh                          # runs nexgen init, which asks about your memory
export PATH="$HOME/.local/bin:$PATH"   # so this window finds the new nexgen command
nexgen orca plan                       # the steps that set Orca up here
```

Windows PowerShell:

```powershell
git clone https://github.com/matteopasseri407/NeXgen-Engine.git "$HOME\KnowledgeVault"
cd "$HOME\KnowledgeVault"
.\install.ps1
$env:Path = "$HOME\.local\bin;$env:Path"
nexgen orca plan
```

Then write to your bot in Orca. The bot exists only after you press **Create** on its card in Orca. `nexgen init --yes` asks nothing and keeps the memory on this computer.
The memory can also live on your server, or be shared by a company: the three forms, and other ways to install, are in [docs/first-start.md](docs/first-start.md).

On a clean Linux install, you need Git and Python 3.11 or later. The installer also needs Python's `venv` support; on Ubuntu, install it with `sudo apt install git python3 python3-venv`. `curl` is not required for the clone-and-install steps above (it is only used by the optional `uv` bootstrap command when Python is missing). Node.js/npm are optional: they are needed for the save reminders (without Node none is registered and `nexgen doctor` says so) and for MCP connectors or skills installed through `npx`.

The installer puts commands in `~/.local/bin` and does not edit shell files: the line above covers the window you are in. For new windows, add the line the installer prints to the file it names. For a computer without a screen, run Orca as a remote server with `orca-ide serve`; see [Orca's remote server guide](https://orca.dev/docs/remote-servers).

## Three things to know

1. **Write to your bot.** Say what you want in your own words. The bot runs the engine's commands and answers in a few lines.
2. **Look at the cards.** When the bot proposes something, such as a new bot or an update, Orca shows it as a card.
3. **Answer yes or no.** Nothing that changes your setup happens before you say yes.

## The commands, by what you want

Your bot runs these. You can run them too.

| You want to | Command |
|---|---|
| Know if everything is fine | `nexgen doctor` |
| See what is out of line | `nexgen plan` |
| Fix it | `nexgen sync` |
| See what is installed and who owns it | `nexgen info` |
| Update the engine | `nexgen update` |
| Update third-party skills or servers | `nexgen skills update`, `nexgen mcp update` |
| Turn a server or a skill off for one CLI | `nexgen mcp target`, `nexgen skill target` |
| Add or remove a server | `nexgen mcp add`, `nexgen mcp remove` |
| Set up Orca and the team of bots | `nexgen orca plan`, `nexgen team plan` |
| Use a model that runs on this computer | `nexgen local status`, `nexgen local use` |
| Share your notes with your other computers | `nexgen vault push` |

`--dry-run` shows without changing anything and `--json` is for a bot. `--yes` is command-specific: use it with `nexgen init`, `nexgen update`, `nexgen vault quarantine --delete`, or `nexgen vault groom apply` where those commands' help lists it. It is not a general option for every command. Add `--help` to any command.

## Guides

[Start](docs/first-start.md) · [Every day, from the phone](docs/daily-use.md) · [Updating](docs/updating.md) ·
[Team and company](docs/team.md) · [Saving](docs/auto-save.md) · [Browser](docs/browser.md) ·
[Local models](docs/local-models.md) · [The panel in Orca](docs/panel.md) · [All pages](docs/README.md) ·
[Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Uninstall](docs/uninstall.md)

## Where it runs

<!-- platform-status:start -->

| System | Status | On what evidence |
|---|---|---|
| Linux | **released** | the platform this is developed and used on daily; the full cycle (install, alignment, doctor, grooming, update) runs here and in CI |
| Windows | **released** | verified on real hardware and in CI; full native Python execution, native command shims, and complete CLI alignment |
| macOS | **untested** | shares the POSIX paths with Linux and should work, but nobody has run it end to end; treat a failure here as expected, and reporting it as useful |

| Assistant | Status | What is covered |
|---|---|---|
| Claude Code | **complete** | instructions, MCP connectors, skills, guardrails |
| Codex | **complete** | instructions, MCP connectors, skills |
| OpenCode | **complete** | scope-file instructions, MCP connectors, native plugins/permissions, skills |
| Antigravity | **complete** | instructions, MCP connectors, skills |
| OpenClaw | **complete** | instructions, MCP connectors, skills; no save reminder and no guardrail, its plugin was removed |
| DeepSeek Harness | **complete** | instructions, MCP connectors, skills; save reminders where its optional hook bridge is added to a profile |

<!-- platform-status:end -->

## License

PolyForm Noncommercial License 1.0.0: free to use, change and self-host for noncommercial purposes. Use inside a company
or for paid work needs a written agreement with the author; [COMMERCIAL.md](COMMERCIAL.md) says how to ask. The terms are in [LICENSE](LICENSE).
