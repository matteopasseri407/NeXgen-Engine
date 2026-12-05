# Overlap map: NeXgen Engine and OpenClaw

🇮🇹 [Italiano](it/openclaw-overlap.md)

Where NeXgen Engine ends and OpenClaw begins: which capabilities overlap, and which side keeps each one. The pinned OpenClaw release is the one in `03-INFRA/agent-universal-layer/openclaw/pin.json`.

## The boundary

OpenClaw is the always-on bot: the chat channels a person writes to, and the agents that answer there while the other machines are off. It sits beside the GUI apps a person works in, which the sync configures like any other runtime. NeXgen Engine keeps:

- **Council**: independent multi-model peer review and advice.
- **Supervision (`sup`)**: task harness with independent verification and gatekeeping.
- **The cage**: security guardrails, authorization posture, and the local model containment cage.
- **Model Governor**: routing based on subscription quota and availability, fallback chains.
- **Evidence**: verification of answers against real retrieval receipts.
- **Canonical library of skills and MCP servers**: canonical sources, version pinning, depwatch, propagation.
- **The Vault and canonical memory**: durable persistence on version-controlled Markdown notes, CAS, hygiene, push.
- **Third-party operational services**: containerized auxiliary services (n8n, vault-mcp, OCR).
- **Engine update channels**: self-verification and updates of engine code.
- **Cross-CLI and cross-machine synchronization**: fail-closed rendering and propagation across Linux and Windows for every supported CLI (Claude Code, Codex, Antigravity, OpenCode, OpenClaw).

OpenClaw owns everything else directly:

- Graphical web interface, desktop app and phone app
- Agent execution, interactive loops, prompt dispatch
- Workboard
- Messaging channels (Telegram, WhatsApp, Discord, Slack, Matrix, and the rest)
- Session memory, transcripts, semantic search, dreaming
- Skill Workshop
- Cron, scheduler and planned automations
- Distributed node pairing and management
- Voice and speech synthesis (TTS/STT)
- Detailed usage, token and cost tracking
- Tool search and execution
- Interactive approvals

Engine code that duplicates an OpenClaw capability is retired or delegated.

## Overlap inventory

| Engine component | What the engine does | OpenClaw feature | Verdict | Why |
|---|---|---|---|---|
| `nexgen shell` / `repl` / `interactive`<br>`03-INFRA/scripts/nexgen_core/cli/engine.py` | Interactive terminal REPL (`cmd.Cmd`) with a numbered menu over engine verbs, then a redirect notice. | `openclaw tui` (`openclaw/docs/cli/tui.md`, `openclaw/docs/web/tui.md`), Web Dashboard (`openclaw/docs/cli/dashboard.md`), Control UI (`openclaw/docs/web/control-ui.md`). | **retired** | OpenClaw provides the interactive interfaces. The REPL went first; the redirect notice and the three command names were removed on 2026-11-14, so `nexgen shell` is now an unknown command. |
| `nexgen info -i` / `--interactive`<br>`03-INFRA/scripts/nexgen_core/cli/engine.py` | Launches an interactive shell after printing status. | `openclaw tui`, Control UI. | **retire** | `--interactive` used to launch `nexgen shell`. It now prints a line pointing at the OpenClaw TUI. |
| `nexgen info` / `status`<br>`03-INFRA/scripts/nexgen_core/tools/info.py`<br>`03-INFRA/scripts/nexgen_core/cli/engine.py` | Text dashboard of cross-CLI alignment, sync state and memory health. | `openclaw status` (`openclaw/docs/cli/status.md`), Dashboard (`openclaw/docs/web/dashboard.md`). | **keep** | `nexgen info` monitors the multi-CLI ecosystem (Claude, Codex, Antigravity, OpenCode, OpenClaw). OpenClaw inspects only itself. |
| `nexgen-local run <question>`<br>`03-INFRA/scripts/nexgen_local/cli.py` | Autonomous query-answering loop with local models. | `openclaw agent` (`openclaw/docs/cli/agent.md`), runtime execution (`openclaw/docs/openclaw-agent-runtime.md`), chat TUI and web. | **retired** | OpenClaw is the harness for chatting with agents and models. The verb left the command list on 2026-10-24, and on 2026-12-05 the loop, its tool registry, tiers and evaluation suites were deleted with the lane. |
| Local cage connectors (`drive.py`, `auth.py`, `token_store.py`)<br>`03-INFRA/scripts/nexgen_local/connectors/` | The Drive connector the engine's own MCP server reads with. | Standard MCP servers (`openclaw/docs/cli/mcp.md`) and browser tools (`openclaw/docs/tools/browser/agent-tools.md`). | **keep** | It is the implementation behind `drive-mcp`, not an OpenClaw duplicate. The Gmail, Calendar, Outlook and web-search connectors were deleted on 2026-12-05; those capabilities come from the dedicated MCP servers. |
| Drive upload and MCP (`drive-propose`, `drive-upload`, `drive-mcp`)<br>`03-INFRA/scripts/nexgen_local/cmds/drive.py`<br>`03-INFRA/scripts/nexgen_local/drive_mcp.py` | Staging, upload and a stdio MCP server for Google Drive. | Native file transfer (`openclaw/docs/cli/file-transfer.md`) or a Google Workspace MCP. | **keep** | `drive-mcp` is an engine MCP server distributed by the canonical library to every runtime. |
| Guardian timers and heartbeat (`agent-sync.timer`, `agent-heartbeat.timer`)<br>`03-INFRA/scripts/nexgen_core/scheduler.py` | Registers systemd or Scheduled Task timers for fail-closed sync and engine liveness. | `openclaw cron` / automations (`openclaw/docs/cli/cron.md`, `openclaw/docs/automation/cron-jobs.md`). | **keep** | Engine timers keep machines converged and guardians alive even when OpenClaw is stopped or not installed. |
| User application cron and schedules | The engine has no user cron. | `openclaw cron` (`openclaw/docs/cli/cron.md`, `openclaw/docs/automation/cron-jobs/managing-jobs.md`). | **delegate** | Scheduled automations are entirely OpenClaw's cron subsystem. |
| Notifications and alerts (Megaphone)<br>`03-INFRA/scripts/nexgen_core/megaphone.py`<br>`nexgen notify-failure`<br>`nexgen bootstrap-alerts` | Operational alerts for engine failures (guardians, doctor). Dispatches through the OpenClaw CLI first, with direct transports as fallback. | `openclaw message send` (`openclaw/docs/cli/message.md`), channel routing (`openclaw/docs/channels/channel-routing.md`). | **keep, as fallback transport** | When the gateway is on another machine or unreachable, a host still has to deliver critical alerts. `megaphone.py` already tries OpenClaw first and keeps direct transports as the emergency path. |
| Session briefing (`briefing.mjs`, `vault-briefing.txt`)<br>`03-INFRA/agent-universal-layer/hooks/openclaw-guardrail-plugin/briefing.mjs` | Injects Vault context at session start and after compaction. | Session start hooks, bootstrap prompts, context compaction (`openclaw/docs/openclaw-agent-runtime.md`). | **keep** | The briefing carries the canonical Vault rules across CLIs, as a plugin hook in the harness. |
| Session continuity checkpoint (`checkpoint.mjs`)<br>`03-INFRA/agent-universal-layer/hooks/openclaw-guardrail-plugin/checkpoint.mjs` | Writes `openclaw-checkpoint.json` at session close so Claude Code can resume context. | Session management (`openclaw/docs/cli/sessions.md`), transcripts (`openclaw/docs/cli/transcripts.md`). | **keep / delegate** | OpenClaw manages session state; the checkpoint exists for the cross-runtime handoff to Claude Code. |
| Persistent and semantic memory (`nexgen vault *`)<br>`03-INFRA/scripts/nexgen_core/cli/vault_cmds.py` | Manages the KnowledgeVault (push, map, groom, lifecycle). | `openclaw memory` (`openclaw/docs/cli/memory.md`, `openclaw/docs/concepts/memory.md`). | **keep** | The Vault is the authoritative persistent memory on Git. OpenClaw handles session memory and dreaming. |
| Agent model and auth profile configuration | Generates the baseline in `openclaw.json` (`profile.py`, `setup_agents.py`). | `openclaw models` (`openclaw/docs/cli/models.md`), `openclaw models auth`, `openclaw models scan`, `openclaw secrets`. | **delegate** | Live model configuration, scanning and per-agent auth profiles belong to the native `openclaw models` commands. |
| Model Governor and quota fallback (`governor.py`, `governor.mjs`)<br>`03-INFRA/scripts/nexgen_core/openclaw/governor.py` | Computes and applies fallback chains to protect flat subscriptions and avoid overages. | Static model fallbacks in `openclaw.json` (`openclaw/docs/concepts/models.md`). | **keep** | Engine domain: routing, subscription quota, fallback. |
| Subscription quotas (`nexgen quota`)<br>`03-INFRA/scripts/nexgen_core/quota.py` | Reads utilization and reset windows for flat subscriptions (Claude, OpenAI, Codex, Antigravity) to feed the Governor. | Provider usage windows (`openclaw/docs/concepts/usage-tracking.md`). | **keep** | Feeds the Governor so fallback chains are chosen deterministically, without spending paid tokens. |
| General session token and cost tracking | `nexgen-local sup costi` tracks only supervised unit costs. | `/usage cost`, `/status`, `openclaw status --usage` (`openclaw/docs/concepts/usage-tracking.md`, `openclaw/docs/reference/api-usage-costs.md`). | **delegate** | Broad monitoring of tokens, costs, spend per provider and trends belongs to OpenClaw. |
| Canonical skill management (`nexgen skill *`)<br>`03-INFRA/scripts/nexgen_core/cli/skill_cmds.py`<br>`03-INFRA/scripts/nexgen_core/skills.py` | Cross-platform canonical catalog (`skills.manifest.yaml`), pin verification, depwatch, propagation. | `openclaw skills` (`openclaw/docs/cli/skills.md`), Skill Workshop (`openclaw/docs/tools/skill-workshop/personal-library.md`). | **keep** | The canonical library is an engine responsibility. OpenClaw creates skills interactively; the engine adopts them. |
| Skill adoption from the Workshop (`nexgen openclaw adopt --skills`)<br>`03-INFRA/scripts/nexgen_core/openclaw/adopt.py`<br>`workshop.mjs` | Adopts skills created in the Skill Workshop into the canonical catalog. | Skill Workshop (`openclaw/docs/tools/skill-workshop/personal-library.md`). | **delegate / keep** | OpenClaw provides the authoring environment; the engine promotes adopted skills to the other runtimes. |
| Local model measurement and cage (`nexgen-local eval`, `nexgen-local tier`)<br>deleted on 2026-12-05 | Ran adversarial trap suites (prompt injection, confabulation) to assign containment tiers. | OpenClaw has no adversarial containment suites. | **retired** | The lane's model loop went away with the lane; what is left of `nexgen_local` is the Drive MCP server and the supervisor's task folders. |
| Doctor and system diagnostics (`nexgen doctor`)<br>`03-INFRA/scripts/nexgen_core/doctor.py` | Verifies cross-CLI alignment, git remotes, MCP drift, invariant rules. | `openclaw doctor` (`openclaw/docs/cli/doctor.md`). | **keep** | Each doctor validates its own domain: `openclaw doctor` checks the OpenClaw installation, `nexgen doctor` checks convergence of the whole multi-CLI ecosystem. |
| Node and device pairing (`nexgen openclaw pair`, `node`)<br>`03-INFRA/scripts/nexgen_core/cli/openclaw_cmds.py` | Ergonomic wrappers to pair nodes and phones. | `openclaw nodes` (`openclaw/docs/cli/nodes.md`), `openclaw pairing` (`openclaw/docs/cli/pairing.md`), `openclaw devices` (`openclaw/docs/cli/devices.md`), `openclaw connect --service --target-file` (`openclaw/docs/cli/connect.md`), `openclaw approvals get --node --json` (`openclaw/docs/cli/approvals.md`). | **delegate** | The engine offers a shortcut; device registration, cryptographic pairing, the node service install and the merged node approvals belong to OpenClaw. |
| Engine software updates (`nexgen update`)<br>`03-INFRA/scripts/nexgen_core/updater.py` | Updates NeXgen Engine from the source repository or a release. | `openclaw update` (`openclaw/docs/cli/update.md`). | **keep** | Each updater upgrades its own codebase. |

## Operating decisions for the local `agy` backend

`agy` runs in two places at once: the supervision lane starts it directly, and OpenClaw starts the same CLI through the `google-antigravity-cli` CLI backend plugin. Both must hand it the same posture, the same tools and the same model list.

| Fact | Outside OpenClaw | Inside OpenClaw |
|---|---|---|
| Executor mode | `agy --mode accept-edits` | the plugin owns its own argv |
| Read-only round | `agy --mode plan` | one turn per message: no scout mode |
| Model | `agy --model <id>`, from `sup run --model` | the route `google-antigravity-cli/<id>` |
| MCP servers | `~/.gemini/antigravity-cli/mcp_config.json`, a link to `~/.gemini/config/mcp_config.json` | the same file: the plugin starts `agy` in the user's home |

### `permissionMode` is not `--mode`

The plugin declares three permission modes, and none of them is an execution mode. `skip` is `agy`'s own self-approval (`--dangerously-skip-permissions`), `sandbox` turns on the CLI's terminal sandbox (`--sandbox`), and `settings` leaves approval to `agy`'s settings file. `--mode accept-edits|auto|plan` is a different axis: it says whether the CLI may edit files, not whether a person approves a tool call.

The setup therefore writes `permissionMode: "sandbox"`, keeps a guarded mode already in force (`sandbox` or `settings`), and never writes `skip`. `nexgen openclaw doctor` warns when it finds `skip`, or no mode at all, because `skip` is the plugin's default. The engine never enables or disables the plugin itself: it aligns the one setting inside an entry the owner already approved.

One difference remains, and it is stated rather than hidden. The supervision lane passes `--mode accept-edits` on the tab it opens, while the plugin leaves the execution mode to its own argv, where the engine does not guess. Both sides keep the same rule, that `agy` never approves its own tool calls, and the mode the engine can verify is the one it writes.

### One MCP file, with the gateway left out

`agy` reads `~/.gemini/antigravity-cli/mcp_config.json`, a link to `~/.gemini/config/mcp_config.json`: the file Google's MCP page names for both the app and the CLI, and the one the engine writes from the canonical manifest. The other folders Antigravity reads (`antigravity`, `antigravity-ide`) hold links to it as well.

When OpenClaw drives the local `agy` backend, the antigravity renderer writes the servers OpenClaw mounts directly and leaves `lazy-mcp` out: the gateway entry belongs to OpenClaw and carries its CLI identity (`LAZY_MCP_CLI=openclaw`), which is not the one `agy` would need, and `agy` reaches those connectors directly through this file. The plugin starts the same CLI from the same home, so one file has to serve both lives. This is the one dialect where a server declared `exposure: lazy` is not served by the gateway: of the two contexts reading the file, the one that cannot use this gateway wins.

### The model picker on every agent

`model` on an agent is only its default. `nexgen openclaw setup` registers one wildcard per reachable provider in `agents.defaults.modelPolicy.allow`, and the squad registers each model it names, so every agent's picker lists every model this machine can run, the local `agy` backend included. A CLI runtime is a pin on the model, not a provider in that list: a Claude login gives `anthropic/*` with `agents.defaults.models["anthropic/*"]` pinned to `claude-cli`, and `agents.defaults.model` names the assistant's model as the system primary, so OpenClaw's `doctor --fix` finds the shape it would have migrated to and changes nothing. The rule and its reasons live in `nexgen_core/openclaw/model_policy.py`; what the owner sees is in [Squad as data](squad.md#model-choice-per-agent).

## What was retired

`nexgen shell`, with the aliases `interactive` and `repl`:

- `03-INFRA/scripts/nexgen_core/tools/shell.py` is gone.
- The command names are gone too. After a season in which `nexgen shell` printed a redirect notice, the notice and the three names were removed on 2026-11-14 (`cli/engine.py`): `nexgen shell` now fails as an unknown command. The one redirect that remains is `nexgen info -i`, which prints the OpenClaw pointer after the dashboard.
- The obsolete internal REPL tests (`test_nexgen_toolshellsplit_pinning.py`) were removed; `test_nexgen_info_shell.py` and `test_nexgen_cliengine_pinning.py` now pin that the three names are absent from the parser.

`nexgen-local run <question>`:

- The user-facing command is retired, and its redirect notice was removed on 2026-11-14: the verb is no longer intercepted, so `nexgen-local run` fails as an unknown command.
- `run` left the subcommand list on `nexgen-local --help` (`EXPECTED_COMMANDS` in `test_nexgen_local_help_surface.py`) and is recorded in `RETIRED_COMMANDS`.
- `cmd_run` in `nexgen_local/cmds/run.py` is now unreachable from the command line; it goes with the rest of the retired lane when that step runs.
- `run_lane` stays in `nexgen_local/engine.py` as the internal driver for `eval` and `tier evaluate`.
- The step has run (2026-12-05): `cmds/run.py`, `cmds/tier.py`, `cmds/service.py`, `engine.py`, `llm.py`, `tools.py`, `evidence.py`, `tiers.py`, `source_selection.py` and `evals/` are deleted, so `run_lane` and the evaluation surface no longer exist anywhere.
