# The six assistants, and what the engine carries to each

🇮🇹 [Italiano](it/clis.md)

The engine puts the same rules, servers and skills on six assistants. This page says, for each one, what it gets and
what it does not. A blank is a thing the engine does not do for that assistant, not an oversight.

| Assistant | Instructions | MCP servers | Skills | Save reminder | Not carried |
|---|---|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` points to the canonical rules | `~/.claude.json` | `~/.claude/skills` | start, before compaction, end of session | |
| Codex | `~/.codex/AGENTS.md` | `~/.codex/config.toml` | `~/.codex/skills` and the shared folder | before compaction, end of session | |
| Antigravity | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json` | three folders it reads | start (new session) and end of session | no compaction event to hook |
| OpenCode | `~/.config/opencode/AGENTS.md` | `mcp.servers` of its config | shared `~/.agents/skills` | before compaction, end of turn | no start hook |
| OpenClaw | a marked block on top of each agent workspace's `AGENTS.md` | `mcp.servers` in `~/.openclaw/openclaw.json` | shared `~/.agents/skills` | none | its guard plugin and everything else the engine once ran for it |
| DeepSeek Harness | `$DSH_HOME/AGENTS.md`, a link to the canonical rules | one patch per profile, see below | shared `~/.agents/skills` | start (resumed session) and end of session, only where the profile has the optional hook bridge | no guardrail; no line before compaction (the bridge has no such event) |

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

## DeepSeek Harness: the save reminders need two packages

The app ships no hook of its own. Add the bridge to each profile you want reminded, with the exact version that
`dsh --version` prints (npm's `latest` tag is an old release):

```sh
dsh plugin --profile headless add @deepseek-ai/dsh-hooks-claude-code@<v> @deepseek-ai/dsh-hook-protocol@<v>
nexgen sync
```

The second package is not optional: the bridge imports it and does not bring it. The engine installs neither. It
adds one row to the profile's patch that points the bridge at `$DSH_HOME/nexgen-hooks/hooks.json`, and takes it back
with `save_reminders: false` or when the packages are gone. `nexgen plan` says which profiles are linked. Three limits,
all measured on 0.2.2-rc.5 on Windows:

- A hook runs inside the agent's sandbox and cannot write outside the workspace, so the reminder keeps no state: it
  reads the session's own log. That needs a `node` on `PATH` with zstd (22.15 or later); an older one stays silent.
- The end-of-session hook took 3 to 7 seconds to answer.
- In `headless` the reminder is one more model turn, so the final answer printed is the reply to the reminder. A
  caller that needs the task's answer reads the earlier `text` event of `--json`.

## DeepSeek Harness through an OpenCode Go subscription

The harness ships an `opencode-go` provider. This patch uses it and switches off every route that would spend the
DeepSeek prepaid balance; pass it with `--patch`, or put the same entries in a profile's `cordis.patch.yml`:

```yaml
- id: llm-pi-ai
  config:
    providers:
      opencode-go:
        apiKeyEnv: OPENCODE_GO_API_KEY
- id: agent-default-model
  config: {provider: opencode-go, model: deepseek-v4.1-flash}
- {id: llm-deepseek, disabled: true}
- {id: llm-deepseek-account, disabled: true}
- {id: web-search-deepseek, disabled: true}
- {id: web-deepseek-api, disabled: true}
- {id: session-title-llm, disabled: true}
```

The key is read by name from the environment (`headless`) or the credential store (the other profiles). Unset
`DEEPSEEK_API_KEY` too: without the patch the default model is the prepaid one. On Windows, give a headless task on
standard input (`dsh --profile headless - < task.txt`): the launcher is a `.cmd`, and a quoted argument broke it.

Orca starts the harness as `dsh --profile acp`, so a worker needs those entries in the `acp` profile's patch; a model
is chosen with `--model opencode-go/deepseek-v4.1-flash`, which Orca documents for Chat mode only. This was read from
Orca's help and bundle, not tried: no worker was started.

## DeepSeek Harness and OpenCode, measured

One run each on 2026-12-07, Windows, `deepseek-v4.1-flash` through OpenCode Go in both, made-up home and project, the
engine's own render, a harmless stand-in MCP server. It shows what works, not which answers better.

| | OpenCode 2.4.5 | DeepSeek Harness 0.2.2-rc.5 |
|---|---|---|
| Canonical instructions reach the model | yes | yes |
| A shared skill is visible | yes | yes |
| An MCP tool is really called | yes, in two steps (it searches the tool first) | yes, directly |
| One task, no screen | yes, `opencode run --standalone` | yes, `dsh --profile headless` |
| Time and model requests for the three checks above | 40 s, 3 requests (the time includes starting a private server) | 14 s, 2 requests |
| Save reminder fires | yes, at a compaction asked through its API (11 s, 1 request); a short worker never compacts | yes, at the end of the session (26 s, 3 requests), after the two packages above |
| What it needed | `-m opencode-go/deepseek-v4.1-flash`, key already stored | the patch above, task on standard input |
| Without the right setting | a `deepseek/...` model spends the prepaid balance | the default model spends the prepaid balance |
| The engine's guardrail | yes, a native plugin | no |
| Listed by Orca as an agent | yes (`opencode`, `opencode2`) | yes (`dsh`) |

**For cheap workers, use OpenCode**, always naming an `opencode-go/` model.
The subscription is built in, the engine's guardrail applies, and Orca passes the model without extra files.
The harness was quicker here, but one missing patch entry sends it to the prepaid balance.
