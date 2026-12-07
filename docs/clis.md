# The six assistants, and what the engine carries to each

🇮🇹 [Italiano](it/clis.md)

The engine puts the same rules, servers and skills on six assistants. This page says, for each one, what it gets and
what it does not. A blank is a thing the engine does not do for that assistant, not an oversight.

| Assistant | Instructions | MCP servers | Skills | Save reminder | Not carried |
|---|---|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` points to the canonical rules | `~/.claude.json` | `~/.claude/skills` | start, before compaction, end of session | |
| Codex | `~/.codex/AGENTS.md` | `~/.codex/config.toml` | `~/.codex/skills` and the shared folder | before compaction, end of session | |
| Antigravity | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json` | three folders it reads | end of session | no compaction event to hook |
| OpenCode | `~/.config/opencode/AGENTS.md` | `mcp.servers` of its config | shared `~/.agents/skills` | before compaction | no end-of-turn hook |
| OpenClaw | a marked block on top of each agent workspace's `AGENTS.md` | `mcp.servers` in `~/.openclaw/openclaw.json` | shared `~/.agents/skills` | none | its guard plugin and everything else the engine once ran for it |
| DeepSeek Harness | `$DSH_HOME/AGENTS.md`, a link to the canonical rules | one patch per profile, see below | shared `~/.agents/skills` | none | its Claude Code hook bridge is an optional package the app does not install |

Nothing is written for an assistant that is not installed, and `nexgen plan` says in one line why an installed one
carries no save reminder.

## DeepSeek Harness has profiles

A profile is an ordered stack of bundles under the person's own `cordis.patch.yml`. The engine reads and writes that
file in each profile the harness has created on this machine:

| Profile | Who uses it | How servers are mounted | Credentials |
|---|---|---|---|
| `desktop` | the app | the `mcp-manager` entry (the app's own table) | `${credential:NAME}` |
| `web` | `dsh web` | the same `mcp-manager` entry | `${credential:NAME}` |
| `acp` | what Orca starts for a chat | one `dsh-mcp-client` row per server | `${credential:NAME}` |
| `sdk` | the TypeScript and Python SDKs | one `dsh-mcp-client` row per server | `${credential:NAME}` |
| `headless` | `dsh --profile headless "task"`, one task and exit | one `dsh-mcp-client` row per server | read by name from the launch environment, the profile has no credential store |

Instructions and skills come with the base every one of these profiles stacks, so one link at `$DSH_HOME/AGENTS.md`
and the shared skills folder serve all of them. The three privacy switches are written in every profile. `sdk-minimal`
owns a complete tree of its own and is not served; a profile the harness has not created yet is served at the first
sync after it does.

## DeepSeek Harness and OpenCode, seen from the engine

This is what the engine carries and what the products document. It is not a measure of which answers better or costs
less: nobody ran a model to write it.

| | OpenCode | DeepSeek Harness |
|---|---|---|
| MCP servers from the manifest | yes | yes, in every served profile |
| Canonical instructions | yes | yes |
| Shared skills | yes | yes |
| The engine's guardrail | yes, a native plugin | no |
| Save reminder | before compaction | none |
| One task, no screen, for a worker | `opencode run` | `dsh --profile headless "task"`: `--json` event stream, `--session-id` to resume, exit code 0 or 1 |
| Listed by Orca as an agent | yes (`opencode`, `opencode2`) | yes (`dsh`), started as `dsh --profile acp` |
| Secrets for a server | the config's own references | `${credential:NAME}`, or the launch environment in `headless` |

What this does not settle: model quality, speed and what a task costs on the prepaid balance.
