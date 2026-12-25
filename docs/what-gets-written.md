# What gets written

🇮🇹 [Italiano](it/what-gets-written.md)

Every file `install.sh`, `install.ps1`, `INIT.md` and the MULTI-profile engine (`nexgen`, formerly `agent-sync` and
`agent-doctor`, whose old names still work as launcher aliases) can create or modify outside this repo. Nothing here
touches files outside your home directory, and nothing runs with elevated privileges.

## `install.sh` / `install.ps1`

Both are thin platform shells that find Python 3.11+ and hand off to `03-INFRA/scripts/nexgen_core/bootstrap.py`,
which does the work identically on every OS.

`install.sh --check` (`install.ps1 -Check` on Windows) is strictly read-only: a missing scaffold folder is reported as
a failed check and never created.

Plain `install.sh`, the default guided mode, writes two things:

- Missing scaffold folders inside the repo itself (`01-NOTES/`, `02-PROJECTS/`, `04-NOW/`, `99-INDEX/`, `99-SECRETS/`,
  each with a `.gitkeep`), and only if your clone lacks them, which normally does not happen on a full clone.
- The command launchers, `nexgen` plus every legacy alias (`agent-sync`, `agent-doctor`, `vault-push`, and the rest),
  into `~/.local/bin`. This is the one thing the script writes outside the repo: small wrappers that locate Python and
  forward to this clone's `nexgen_core`. The guard cycle keeps the same launcher set aligned on later runs.

The four-question guided interview at the end (CLI count, machine count, where services live) only recommends; the
script persists none of your answers. Nothing here needs admin or root.

## `INIT.md` (the guided install an assistant can follow)

- `99-INDEX/USER-PROFILE.md`: your profile, hardware, CLI and machine list, and architecture choice.
- Optionally `04-NOW/current-focus.md` or a note under `01-NOTES/` or `02-PROJECTS/`, if you have it ingest a document
  (CV, project brief, brand rules) during setup.
- `03-INFRA/agent-universal-layer/skills/skills.manifest.yaml` in your own data root, if it does not exist at all.
  INIT.md has the assistant create it by copying the shipped `skills.manifest.yaml.example` from the same folder, so
  the starter commands exist after setup instead of only in the README. The installer does this by hand in either
  profile: the guard and apply cycle does not seed this file, so a missing manifest stays missing until something
  copies it in. Nothing ever rewrites an existing manifest, so emptying it to `skills: {}` is a permanent opt-out.

## Per-CLI bootstrap and MCP config (MINIMAL: the agent writes by hand; MULTI: `nexgen sync` and `nexgen guard`)

| CLI | Bootstrap file | MCP config | Skills folder |
|---|---|---|---|
| Claude Code | `~/.claude/CLAUDE.md` (user-scope pointer to this repo's `AGENTS.md`) | `mcpServers` field in `~/.claude.json` | `~/.claude/skills/`, per skill with `claude` in `targets` |
| Claude Desktop app | none: it keeps its own preferences and window state in the same file, and the engine never touches those keys | `mcpServers` in `%APPDATA%\Claude\claude_desktop_config.json` (Windows), `~/Library/Application Support/Claude/` (macOS), `~/.config/Claude/` (Linux), allowlisted servers only: the manifest must set `desktop_allow: true` with `readonly: true`, or `desktop_allow: write` for a server that writes; the default is deny. The names the engine wrote are listed beside it in `claude_desktop_config.managed.json`, so revoking the flag removes only those | none: the app has no skill folder the engine writes |
| Codex | `~/.codex/AGENTS.md` | `~/.codex/config.toml` | `~/.codex/skills/` (the root `codex debug prompt-input` lists, verified on codex-cli 0.155.1) and the shared `~/.agents/skills/` catalog the Codex/ChatGPT app reads, per skill with `codex` in `targets`. Both views are written: one CLI version reading only the first would otherwise end up with no user skill at all |
| OpenCode v2 | `~/.config/opencode/AGENTS.md`, a symlink to this repo's `AGENTS.md` (V2 accepts the `instructions` array but never resolves it, so it is no longer written; engine-added entries are removed once, user entries stay) | `mcp.servers` in `opencode.jsonc` or `opencode.json`, with the flat V1 layout migrated once, plus the native `plugins` and `permissions` keys (`plugin` and `permission` migrate once, user rules are never overridden) | `~/.config/opencode/skills/` native views and the shared `~/.agents/skills/` catalog, per skill with `opencode` in `targets` |
| Antigravity | `~/.gemini/config/AGENTS.md` | `~/.gemini/config/mcp_config.json`\* | three folders at once, see below |
| OpenClaw | a block between `nexgen:instructions` markers on top of the `AGENTS.md` of every agent workspace in `~/.openclaw/openclaw.json` (your own text below it is kept, a backup is taken first) | `mcp.servers` in `~/.openclaw/openclaw.json`; `${VAR}` references stay references, a URL that carries a secret goes through the engine's HTTP bridge | the shared `~/.agents/skills/` |
| DeepSeek Harness | `$DSH_HOME/AGENTS.md` (`~/.dsh/AGENTS.md`), a symlink to this repo's `AGENTS.md`: the harness reads it first in its user-global chain, before the shared `~/.agents/AGENTS.md` | `mcp-manager.config.servers` in `<dsh_home>/profiles/desktop/cordis.patch.yml`, where `dsh_home` is `$DSH_HOME` or `~/.dsh`; every other entry of that patch is preserved | the shared `~/.agents/skills/` catalog, which DSH discovers itself, per skill with `dsh` in `targets` |

`exposure` does not decide whether a skill gets a view. A declared skill is linked into every runtime named in its
`targets`, whatever its exposure; `lazy`, the default, `eager`, `manual` and `core` only change how the skill is
presented and loaded, through `INDEX.md` and on-demand reads.

Antigravity is the one CLI whose skill views fan out: a skill targeting `antigravity` is written into all three of
`~/.gemini/antigravity-cli/skills/`, `~/.gemini/config/skills/` and `~/.gemini/skills/`, the legacy root, because
different ways of launching Antigravity have been observed reading different folders.

MCP sections are additive by default: a server already in a CLI's config but not in the manifest is preserved,
because it may be yours. A server the engine does manage keeps the keys it does not write, which are the app's own
per-server state: the `disabled` switch, the tool allow and deny lists, the eager flags. Turning a server off in the
Antigravity, Claude or Codex screen therefore survives the next `nexgen sync`; only the launch fields (`command`,
`args`, `env`, the URL and its headers, the timeouts) are rewritten. Two kinds of name leave every generated CLI config anyway: an exact name the manifest lists
under `retired_servers`, an explicit tombstone, and a name this engine declared at an earlier sync that the manifest no
longer declares. The engine remembers the names it declared at its last real render in the machine-local
`mcp-state.json`, so a removal reaches every CLI even when nobody writes a tombstone. A name the engine never declared
is never touched, and a running trial or an `orphans_allowlist` entry keeps its name alive. `nexgen doctor` reports a
stale entry of the second kind as engine debris that the next `nexgen sync` removes, never as something to adopt.
The gateway also notes the tool names of each server it lists in `lazy-mcp-tools.json`, beside its log
`lazy-mcp-audit.jsonl`: names only, machine-local, read by `nexgen mcp plan --inside`, safe to delete.
`mcp-state.json` also keeps this computer's browser mode (see [the browser](browser.md)); a persistent headless profile, when
asked for, is the `browser-profile` folder next to it.
Authenticated Antigravity HTTP entries use the engine-owned `mcp-http-bridge.mjs`; the generated JSON stores only the
bearer environment variable name, never its value. An allowlisted HTTP server on the Claude Desktop app is mounted
through the same bridge, so `claude_desktop_config.json` holds only that variable's name too.

\* `~/.gemini/config/mcp_config.json` is the canonical file the renderer generates: it is the path Google's MCP
documentation names for both the Antigravity app and the `agy` CLI. The same step fans it out, by symlink or by a real
copy on Windows when the symlink privilege is unavailable, to three further paths:
`~/.gemini/antigravity-cli/mcp_config.json`, `~/.gemini/antigravity-ide/mcp_config.json` and
`~/.gemini/antigravity/mcp_config.json`, the folder older releases wrote in. `nexgen doctor` checks every one of them,
and a machine still in the old layout (the real file in `~/.gemini/antigravity/`, `~/.gemini/config/` a link to it) is
migrated at the next render: the content is backed up, republished at the canonical path, and the old folder becomes one
of the copies. Two real files that disagree are never overwritten: the render stops and names both paths.

These are patches to files that must already exist, because each CLI creates its own default config the first time you
open it. Nothing here creates a CLI's config from scratch; if you never opened a chosen CLI, that step is skipped for
it.

### DeepSeek Harness: one patch per profile, and an environment the harness scrubs

The harness composes a profile from its bundle layers and then applies
`<dsh_home>/profiles/<profile>/cordis.patch.yml`, a YAML array of patch entries that the app's Settings page also
writes. The engine patches every served profile that exists (`desktop`, `web`, `acp`, `sdk`, `headless`; the table in
[the six assistants](clis.md) says who uses each). It owns the three privacy switches in all of them, and one more
thing that depends on the profile: `desktop` and `web` mount `mcp-manager`, whose entry the engine owns; `acp`, `sdk`
and `headless` mount none, so it owns the `nexgen-mcp-*` rows of one `insert` entry, one `dsh-mcp-client` row per
server (`headless` has no credential store, so a secret is the expression `!!js process.env.NAME ?? ""`, which the
harness evaluates from its launch environment). Every other entry, and every key of a server the person added in
Settings, is carried over unchanged and in place, a `!!js` expression the person wrote included. Two rules of that
file decide what the renderer writes:

- An `- id: mcp-manager` entry replaces the whole `servers` map. The renderer therefore reads the live table back,
  drops only the names this engine owns (`retired_servers`, and a name the engine declared at an earlier render), and
  mounts the manifest's servers beside everything the person added.
- A stdio child starts with a scrubbed environment. Every inherited variable whose name contains `KEY`, `PASSWORD`,
  `SECRET` or `TOKEN` (case-insensitive), and every `DSH_*`, is removed before the entry's own `env` is applied, and the
  credential provider then resolves `${credential:NAME}` from the host environment. Every such name a server reads is
  written explicitly as `NAME: ${credential:NAME}`; a server behind `lazy-mcp` brings the names of every lazy server
  the gateway starts. No credential value is ever written to the patch.

The three privacy switches are written on every render, and an existing hand-written copy is recognized instead of
duplicated: `session-log-deepseek` with `enabled: false`, `session-telemetry-otel` with `mode: DISABLED`, and
`plugin-package-inventory-deepseek` with `enabled: false`. A machine without the harness gets no file and no `~/.dsh`,
and a profile must already exist: the engine patches one the harness created, never invents one, and serves a new one at
the first sync after it appears.

The same cycle, on the same installed-harness condition, links `$DSH_HOME/AGENTS.md` to the canonical `AGENTS.md`.
The harness reads that file first, then the shared `~/.agents/AGENTS.md`, before the project's own `AGENTS.md`, so the
link is what makes a DSH session start from the canonical rules instead of from no policy at all. It is a symlink and
nothing else: the harness follows it, so a canonical edit needs no second write, and a host that cannot create one
(Windows without the symlink privilege) is reported by the sync and by `nexgen doctor`, with nothing left in its place.
A copy would be a regular file indistinguishable from the person's own instructions, and the next cycle would have to
treat it as theirs. A real file at that path is the person's own user-global instructions, or the private identity
layer's derivative, and is reported and left untouched.

That behaviour, and the discovery it rests on, was checked on 2026-12-06 against the DeepSeek Harness app installed on
Windows, whose own version is 44.7.0 (the app's version, not this engine's, which is in `VERSION`), and against the
`@deepseek-ai/dsh-agent-instructions` package bundled with it: the user-global chain order, the 65,536-byte per-chain
budget and the rule that a symlinked instruction file is resolved and loaded come from that package's own reference.
What was tested here is this engine's side: the link is created when the harness is installed and no `~/.dsh` appears
when it is not; a second sync after a canonical edit writes nothing, because the link already serves the new bytes; a
host that refuses symlinks gets a warning and no file, on that sync and on the next; a real file survives a canonical
edit untouched; and `nexgen doctor` distinguishes a missing pointer, a diverging one, a real file (a warning, never a
fault) and a harness that is not installed (nothing is reported).

OpenClaw carries no save reminder and no guardrail: its guard plugin and everything else the engine once ran for it were removed, and the engine serves it only the way it serves the other CLIs. `nexgen plan` says so in
one line (`[save reminders] openclaw: ...`) while OpenClaw is installed. A machine without it gets no file and no
`~/.openclaw`.

The profiles were checked on 2026-12-07 against DeepSeek Harness 0.2.2-rc.5 (the `dsh` launcher the app ships), on a
made-up home and without a single model call: `dsh --profile web|headless|acp|sdk --dump-config` shows, after a render,
the manifest's servers (`mcp-manager` in `web`, the `nexgen-mcp-*` rows in the others), the `agent-instructions` and
`skill-filesystem` rows the base brings, and the three privacy switches off, with no patch warning;
`--dump-config-schema` lists the fields the rows use. The launcher refuses `desktop` ("managed exclusively by the
Electron application"), so that profile is read from the shared `mcp-manager` row of `web`, not dumped; whether a
server then starts inside the app is not proven without opening it.

DeepSeek Harness carries the save reminders only in a profile where you added its optional hook bridge and the
library the bridge imports (see [clis.md](clis.md)); the engine installs neither. There it writes one `insert` row,
`nexgen-save-reminder`, in the profile's `cordis.patch.yml` (backed up first) and, under `$DSH_HOME/nexgen-hooks/`,
`hooks.json`, the two reminder scripts, the briefing text and their sidecar. `save_reminders: false` together with `worker_cleanup: false`, or removing the
packages, takes the row and the files back at the next sync. Without the packages nothing is written, and
`nexgen plan` says so (`[save reminders] dsh: ...`).

### How much of the bootstrap each CLI reads

Every CLI that loads `AGENTS.md` at session start reads only the first part of the file and drops the rest without
saying so, so a rule written past that point stops existing for that runtime alone.

| CLI | File it reads | Limit, verified 2026-11-14 | Source |
|---|---|---|---|
| Antigravity | `~/.gemini/config/AGENTS.md` | 24,000 bytes, past which the file is truncated | https://antigravity.google/docs/rules/ |
| Codex | `~/.codex/AGENTS.md` | 32 KiB by default (`project_doc_max_bytes`) | https://learn.chatgpt.com/docs/agent-configuration/agents-md |
| DeepSeek harness | `~/.dsh/AGENTS.md` | 65,536 bytes per instruction chain | https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/context/agent-instructions/README.md |
| Claude Code | `~/.claude/CLAUDE.md` | 4 MiB, past which the file is skipped whole | https://code.claude.com/docs/en/memory |

OpenCode documents no byte limit for its `AGENTS.md` (https://opencode.ai/docs/instructions/), so none is enforced for
it. `nexgen doctor` measures the file each installed CLI actually reads, warns at 90% of that CLI's limit, and reports a
broken alignment past it; a CLI that is not installed, or has no instructions file yet, is not reported. The enforced
numbers live in `INSTRUCTION_READERS` in `03-INFRA/scripts/nexgen_core/checks/instruction_limits_checks.py`.

## What an upgrade from 3.x takes away

At the end of every `nexgen sync` and `nexgen guard` cycle the engine removes what older versions installed and 4.0 no
longer has. Each piece is recognised as the engine's own, a machine without it is not touched, and a second run finds
nothing to do.

- OpenClaw: the hourly `nexgen-context-guard` job (with `openclaw cron rm`), `nexgen` in `plugins.allow` and
  `plugins.entries` of `openclaw.json` (a backup first), and `extensions/nexgen` only when its manifest says it is the
  engine's. Restart OpenClaw afterwards.
- Claude Code: the `nexgen@nexgen-engine` plugin 3.x installed with `plugins.claude.enabled`, through `claude plugin`.
- The update notice in `~/.bashrc`, `~/.zshrc`, `config.fish` and the PowerShell profile under `~/.config/powershell`:
  only the exact block, after a copy of the file.
- State files of the retired quota, spend, adoption and notice code, by exact name; a `standalone` or `node` role
  becomes `workstation`.
- A `~/.local/bin/agent-sync` link that points at the deleted `agent-sync.ps1`.

`nexgen doctor` names what was left, with what to do about it. It also names what the engine never changes by itself:
`/etc/sudoers.d/nexgen-agents` (removing it takes root), a manifest that still starts `playwright-human-safe.mjs`, and
a machine whose alerts reach nobody (set `AGENT_ALERT_WEBHOOK_URL`).

## MULTI profile only: additional writes by the guard cycle (`nexgen sync`, `nexgen guard`, aliases `agent-sync apply`, `agent-sync guard`)

- `~/.config/systemd/user/agent-sync.service` and `agent-sync.timer`, plus `agent-heartbeat.service`,
  `agent-heartbeat.timer` and `agent-alert@.service`: recurring user-level timers, only on Linux with systemd.
  `agent-sync.timer` runs `nexgen guard` (pull, regenerate the CLI runtime files, healthcheck, no push) roughly
  every 30 minutes. `agent-heartbeat.timer` runs an hourly liveness, dependency-watch and self-upgrade pass.
  `agent-alert@.service` fires only on `OnFailure` of the guard unit, to raise an alert when the recurring guard itself
  stops running. `nexgen doctor` also fails when the last scheduled run failed or none has completed for more than 2.5
  hours, and warns about a drop-in of yours that replaces a unit's command. The unit names keep their historical `agent-sync`, `agent-heartbeat` and `agent-alert` spelling even
  though the command underneath is `nexgen`: renaming a systemd unit on an installed machine is its own migration.
- Before overwriting the content of a file it merges into (a CLI's instruction pointer, its permissions file, or a
  guardrail hook registration), the cycle copies the previous version alongside, with a
  `.pre-instructions-<timestamp>.bak` suffix for instruction-pointer merges and a `.pre-permissions-<timestamp>.bak`
  suffix for permission and guardrail merges. Instruction-pointer backups are not rotated and accumulate; permission
  backups keep the newest three, as do the `<file>.bak-<timestamp>` copies the MCP renderer writes for
  `~/.claude.json`, the Antigravity MCP config, the OpenCode config and `~/.codex/config.toml`. A third convention
  applies only to skill library and view folders: if a real folder, not a symlink, already occupies a skill's slot
  with different content, your own hand-made folder or a leftover from an older layout, it is renamed aside to
  `<name>.bak-<timestamp>` before the managed symlink takes its place, on any OS, never silently overwritten.
- `~/.local/bin/nexgen-update` on Linux and macOS, or `~/.local/bin/nexgen-update.cmd` on Windows: the real updater
  command, a thin launcher generated like every other command name. It discovers data through `AGENT_VAULT_DATA` or
  `KNOWLEDGE_VAULT_PATH`, or the normal `~/KnowledgeVault` checkout, then fetches public release tags and does not move
  the installed branch until it has shown the plan and received confirmation. In a split topology with an existing
  `99-INDEX/ENGINE-PIN.txt`, the confirmed transaction updates and commits only that pin through `vault-push` before
  provisioning.
- `~/.nexgen-engine/`: the machine-local state directory, overridable with `AGENT_STATE_DIR`, holding files that never
  sync anywhere:
  - `agent-sync.lock`: the host-wide transaction lock, carrying the current holder's PID, command name and timestamp
    as plain text, for diagnosing a stuck lock.
  - `agent-guard-liveness`: a timestamp the guard updates on every successful run; the hourly heartbeat alerts if it
    goes stale.
  - `agent-healthcheck.state`: the alert-debounce ledger (JSON) behind every notification, so the same failure does not
    page you every cycle.
  - `third-party-upgrades.md`: a report of pinned third-party dependencies (GitHub-pinned skills, npm-pinned MCP
    servers) that moved upstream or lost publisher support, plus the third-party components a switched-on module
    declares it carries (`upstream:` in the module catalog). The hourly heartbeat writes it and applies nothing.
- `~/.claude/settings.json`, Claude's own settings file, patched additively, and only if your private vault declares
  `agent-universal-layer/permissions/manifest.yaml`; without that file the whole step is a no-op, which is the default.
  A `hooks` entry registers the engine's `claude-guardrail-adapter.mjs` (copied to
  `~/.claude/` with the shared `nexgen-guardrail-core.mjs`) as a `PreToolUse` hook matching `Bash|PowerShell`, and copies
  the declared guardrail body to `~/.claude/nexgen-guardrail-hooks/<its own declared filename>`, whatever name the private
  manifest gives it, with a sidecar `~/.claude/nexgen-guardrail.config.json` naming it. The matcher names both shell tools
  on purpose: on Windows Claude runs shell commands through the `PowerShell` tool, and a `Bash` matcher never matches it,
  which left every PowerShell command unchecked while the hook looked healthy (https://code.claude.com/docs/en/hooks).
  The adapter exists because a body registered directly fails open: Claude treats any exit code but 2, and any timeout,
  as a non-blocking error and runs the command. The adapter runs the body in a subprocess, turns every abnormal outcome
  (crash, hang, missing file, unreadable answer) into an explicit decision (`ask`, or `deny` under `bypassPermissions`),
  and exits 2 if it fails itself. A registration written by an earlier version, where the body itself was the hook, or
  matching only `Bash`, is migrated in place. The permission mode is **not** written: `permissions.defaultMode` and
  `skipDangerousModePermissionPrompt` belong to Claude and to whoever picks the mode in its settings screen, and an
  earlier engine that re-asserted them on every cycle could revert that choice. A `posture` block left in the private
  manifest is ignored, and `nexgen doctor` says so once.
- OpenCode and Antigravity guardrail hooks, from the same manifest and the same step. A guardrail hook can
  target `opencode` or `antigravity` in addition to, or instead of, `claude`. Each CLI's native hook
  contract differs from Claude's, so a thin engine-owned adapter translates it to and from the stdin and stdout JSON
  shape the guardrail body already speaks; the body stays the same private vault file for every CLI it targets. All
  four adapters share one core (`nexgen-guardrail-core.mjs`, deployed beside each) and record every consultation in
  `~/.local/state/guardrail/<cli>.json`, a count and a time, never the command. That is what `nexgen doctor` reads to
  tell a guardrail the CLI really calls from one that is only registered.
  - OpenCode: the guardrail is a plugin directory, `<opencode config dir>/plugins/nexgen-guardrail/`, which OpenCode
    loads by itself; nothing about it is written into `opencode.json` or `opencode.jsonc`. The directory holds the
    adapter as `index.mjs` (the V2 shape `{ id, setup(ctx) }`), `nexgen-guardrail-core.mjs`, the declared body under
    `hooks/`, and a sidecar `nexgen-guardrail.config.json`. The plugin vetoes a denied command at
    `ctx.shell.hook("create.before")`, whatever the permission rules say, and answers the permission request at
    `ctx.permission.hook("evaluate")`. Earlier engines registered the adapter file in the `plugins` array; OpenCode
    2.0.24 refuses that ("configured plugin path must be a directory") and no longer calls the V1 `permission.ask`
    hook, so that guardrail was never consulted. The first run of the new version takes back that registration and the
    files it deployed, by name, and leaves other plugins alone. The one permission rule the engine writes is
    `shell: ask`, and it is written for the plugin's sake: OpenCode only consults the permission hook for an action it
    is about to ask about. With the rule in place the plugin answers every command, `allow` for what the body permits
    (so there is still no prompt) and `deny` for the rest, and the sidecar records this as `autoAllow` (with `strict`,
    which makes a broken guardrail block instead of asking). If OpenCode did not call the plugin, every shell command
    would prompt visibly instead of going unchecked silently. A `shell: allow` left by an earlier engine is upgraded
    to `ask`; an explicit `deny` on the same pair is never touched. Nothing else about permissions is written: what
    `edit` and the other actions do is OpenCode's own setting. The legacy `permission` object migrates once into
    equivalent rules so the same pair has one source of truth. A person who chose `ask` keeps being asked: the rule is
    left as `ask` and `autoAllow` stays off, so the plugin only vetoes a denied command and the prompt still reaches
    them. The OpenCode event sink is no longer installed, and the code that cleaned up a legacy registration is gone
    too: a machine that still carries one keeps it.
  - Antigravity: `antigravity-guardrail-adapter.mjs` is copied to `~/.gemini/config/antigravity-guardrail-adapter.mjs`
    and registered as a `PreToolUse` entry under the key `nexgen-guardrail` in `~/.gemini/config/hooks.json`. Every
    other top-level hook name in that file, yours or another tool's, is left untouched. The declared body goes to
    `~/.gemini/config/nexgen-guardrail-hooks/`, with the same kind of sidecar beside the adapter. `toolPermission` and
    `artifactReviewPolicy` are the app's own settings and are not written. This step runs when the `agy` CLI has run
    here **or** when the Antigravity App or IDE has: they all read that same global `hooks.json`, so a machine with
    the app and no CLI is guarded too.
  - Codex: `codex-guardrail-adapter.mjs` is copied to `~/.codex/codex-guardrail-adapter.mjs` and registered as a
    `PreToolUse` entry with the matcher `Bash` in `~/.codex/hooks.json`, next to the hooks you wrote yourself: the
    engine finds its own entry by its command and never touches another group, event or file. The declared body goes
    to `~/.codex/nexgen-guardrail-hooks/` with the same kind of sidecar beside the adapter. Codex refuses to run a
    hook before a person accepts that exact hook definition in `/hooks`: the engine writes the registration and never
    the acceptance, so the first cycle prints what you have to confirm, and `nexgen doctor` reports "registered but
    not trusted" (and "changed after it was accepted") until you do. `approval_policy` and `sandbox_mode` are Codex's
    own settings and are not written either.
  - Save reminders (with or without a guardrail body): `nexgen-save-reminder.mjs`, the modules beside it
    (`nexgen-save-scan.mjs`, `nexgen-save-ledger.mjs`, `nexgen-save-due.mjs`, `nexgen-save-resume.mjs`) and their sidecar
    (switch, threshold and the sentences the reminders say, in the engine's language) go to each CLI's own config folder,
    and the
    engine appends its handlers **after** every hook that is not its own, so Codex's positional consent for the other
    hooks is never disturbed. Claude gets `claude-vault-checkpoint.mjs` on `SessionStart`, a reminder on `Stop` and one
    on `UserPromptSubmit` (what an older engine registered on `PreCompact` is taken back); Codex `PreCompact` and `Stop`;
    Antigravity
    `SessionStart` and `Stop` (it has no compaction event), under the key `nexgen-save-reminder` in
    `~/.gemini/config/hooks.json`; OpenCode a plugin directory `nexgen-save-reminder/` that adds a line to its
    compaction. `Stop` speaks only when the session made at least 40 tool calls (`save_reminder_tool_calls` in the
    permission manifest) and no write through `vault-library` succeeded; a write to `MEMORY.md` or to `memory/*.md`
    inside an Orca bot's home counts as one. In the chat of an Orca bot the turn is never held: the sentence waits for
    the next prompt, which Claude Code alone carries. One line, `save_reminders: false` in
    `03-INFRA/agent-universal-layer/permissions/manifest.yaml`, turns them off (the hooks themselves go
    when `worker_cleanup: false` is there too), and `nexgen doctor` says which way it is.
  - The `Stop` reminder also writes in the engine's state directory: `save-reminder/<cli>-<session>` (how many times
    that session was reminded), `save-reminder/<cli>-<session>.pending` (the sentence waiting for the next prompt of a
    bot chat) and `unsaved-sessions/<cli>-<session>.json` (date, assistant, session id, working
    folder, number of tool calls, path of the session's log). Nothing of the conversation is copied.
- Windows only, and only if your private vault ships `03-INFRA/scripts/local-model-agent.ps1` (a bring-your-own
  adapter, never part of the public engine): that script is relinked, or copied when symlink privileges are
  unavailable, to `~/.local/bin/local-model-agent.ps1`, alongside two stable wrappers,
  `~/.local/bin/local-worker.ps1` and `~/.local/bin/local-agent.ps1`.
- Antigravity's four config paths. `~/.gemini/config/mcp_config.json` is the canonical file;
  `~/.gemini/{antigravity,antigravity-cli,antigravity-ide}/mcp_config.json` are links to it, copies where links cannot
  be made. A real file already at one of those three paths is backed up beside itself first, and any servers it holds
  that the canonical file lacks are carried into it. The renderer migrates the layout older releases wrote (the real
  file in `~/.gemini/antigravity/`) once, with the same backup.
- The browser writes nothing. `@playwright/mcp` runs from the manifest in extension mode (`--extension --background
  --no-webmcp`) and attaches to the Chrome you already have open, through the Playwright Extension. The engine opens no
  debug port, keeps no browser profile of its own, patches nothing in npm's cache and never touches a Chrome
  `.desktop` file. See [browser.md](browser.md).

### Windows: scheduled task and hidden wrapper

On Windows, every `nexgen sync` and `nexgen guard` run (`install_scheduler` in `nexgen_core/scheduler.py`) self-heals
the same recurring triggers systemd provides on Linux, using only your own user account, with no admin elevation and no
service:

- Two hidden VBS wrappers, `start-agent-sync-hidden.vbs` and `start-agent-heartbeat-hidden.vbs`, are written under
  `~/.local/state/`. That path is hardcoded for the Windows scheduler and separate from the `~/.nexgen-engine/` state
  directory. Each preserves the resolved engine, vault-data, vault and branch values, then shells out to the installed
  `agent-sync.cmd` shim (`guard` or `heartbeat` mode) through `cmd.exe /c`, with a hidden window so no console flashes
  on each cycle.
- Task Scheduler entries named `KnowledgeVault Agent Sync` (every 30 minutes), `KnowledgeVault Agent Sync Logon` (on
  logon) and `KnowledgeVault Agent Heartbeat` (hourly) are created or updated through `schtasks.exe`. All three invoke
  their VBS wrapper through `wscript.exe`.
- If the logon trigger cannot be registered (`schtasks.exe` failure), a copy of the sync wrapper goes into your Startup
  folder (`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\KnowledgeVault Agent Sync.vbs`) so the recurring
  guard still runs after you log in.

The remote policy is private data, not an engine derivative. In a MULTI vault it may be declared at
`03-INFRA/agent-universal-layer/sync/remotes.yaml`, starting from the public `remotes.yaml.example`. See
[sync-contract.md](sync-contract.md).

## `nexgen doctor`: what it checks, and the one real network call

`nexgen doctor` (alias `agent-doctor`) runs read-only checks against local files by default: Git alignment, MCP
manifest validity, whether each CLI's rendered config carries every server the manifest expects, skill
materialization, instruction-pointer alignment, bootstrap-file hygiene, and whether secret-shaped values leaked into
tracked files. `--fix` (`--remedy`) applies the automatic remedies some checks carry. `--strict` only changes how an
*undetermined* result affects the exit code, where undetermined means a check that could not reach a conclusion, such
as a CLI never launched on this machine; it turns on no additional check.

The one check that reaches the network is the MCP reachability probe. For every connector the manifest marks `tier:
core` (for example `vault-library`) whose `require_env` precondition is satisfied,
it opens a raw TCP connection to that connector's host and port, with a short per-connector timeout, and reports
whether something is listening. That is a plain socket connect, not a CLI session: it starts no `agy`, `opencode`,
`claude` or `codex` process, spends no model quota, and runs on every invocation regardless of `--strict`. No
environment variable skips it.

A connector with no address on this machine gets the other half of the same question. Firecrawl is the vendor's cloud
API, so its key decides whether it exists here: `nexgen doctor` reports whether `FIRECRAWL_API_KEY` is present, and
reads presence alone, never comparing, printing or writing the value into a report, an alert or a log. A machine
without the key gets a warning naming the store command, not a failure: declining the connector is a choice.

## `99-SECRETS/`

Local only. Agents, following the workflow in `99-SECRETS/README.md`, may write `99-SECRETS/secrets-registry.md`
(names and environment variables only, never values, tracked in git). The engine never writes credential values: they
stay in per-machine keyrings and environment stores, outside the vault. Nothing in the engine writes the registry
either; an agent or you populate it by hand when a secret is added.

## What is installed, and who owns it

`nexgen info` lists the MCP servers and the skills on this machine: who owns each one, what it is pinned to, and
whether upstream has moved. It reads local files only. The upstream answer is whatever the hourly dependency watch
last left behind, so `info` returns at once and never touches the network.

### Who owns an item

One word per server and per skill.

| Word | Meaning | What updates it |
| --- | --- | --- |
| `core` | Shipped with the engine. | `nexgen update`: the engine carries it. |
| `yours` | Lives in your Vault or on your disk. | You. Nothing else touches it. |
| `third-party` | Someone else's package, repository or service. | `nexgen mcp update` / `nexgen skills update`, after the guardian has looked at it. |

A server is judged by how it starts. A package launcher (`npx`, `uvx`, `docker`, ...) is third-party whatever it is
handed as arguments; a path under `${AGENT_ENGINE_ROOT}` or a `nexgen-*` command is core; a path in your Vault or an
absolute path on your disk is yours. A skill is judged by its `origin`: `engine` is core, `vault` is yours, and
`github`, `installer` and `upstream` are third-party. One case overrides that: a skill the engine also ships, kept in
the Vault with `origin: vault`, counts as core, and `info` says whether the Vault copy still matches the engine's.
### What each line says

For a server: where it is mounted (`direct`, `lazy` for behind the gateway, `mixed`, `off`, `in prova`/`trial`, with
the CLIs it is limited to in brackets), the version it is pinned to, and notes underneath:

- `upstream X available (pinned Y)`, plus whether the guardian cleared the change or holds it, with the reason in
  plain words;
- `not pinned`: an `npx` server with no `package@version` runs whatever the registry serves today, and the dependency
  watch cannot see it. Pin it in the manifest.
- `N tools hidden`: the entry's `tools_deny` (see [lazy-mcp.md](lazy-mcp.md)).
- why a server is mounted nowhere.

For a skill: its origin and pin, whether upstream moved, whether it is declared but not installed here, and, for a
core skill with a Vault copy, whether the copy differs from the engine's. The copy is what runs, so it does not
follow the engine's updates: identical today, stale after the next release. `nexgen skills adopt` hands it back
(below).

Skills that are simply yours appear as a count; `nexgen info --all` lists them. `nexgen info --json` carries the same
data under `extensions`.
### Skills the engine ships

Older installs copied the engine's starter skills into the Vault and declared the copies `origin: vault`. A copy is
frozen the day it is made: the next release fixes the skill, the copy keeps the old text, and every CLI runs the copy.
`origin: engine` links the engine's own folder instead, so `nexgen update` is the only step.

`nexgen skills adopt` lists the copies and says which are identical to the engine's and which differ.
`nexgen skills adopt --all` switches the identical ones: it changes the entry's `origin` line (nothing else in the
manifest, comments included), moves the Vault's copy to a backup folder under the machine's state directory, and
re-links. A copy that differs is left alone, because it may hold something you wrote; look at what differs, then name
it with `--force` if the engine's text is the one you want. `nexgen doctor` warns while any such copy exists, and
`doctor --fix` adopts the identical ones. Publish the result with `nexgen vault push` so the other machines follow.

A skill you want to keep your own way stays `origin: vault` and is simply yours: nothing touches it, and it stops
being flagged once it no longer shares a name with a skill the engine ships. Rename it to say so.

## What this never does

No sudo, no changes outside your home directory, no telemetry, and no push to a git remote unless you or an agent
explicitly runs a publish step. Every network call reaches a service you set up yourself: Cloud-Server mode reaches
only the VPS you point it at over the SSH tunnel you configured, and the other case is the doctor's TCP reachability
probe described above.
