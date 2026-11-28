---
tags:
  - infra
  - architecture
  - map
status: active
type: map
---

# Agentic Layer Concept Map

Logical map + technical choices and their *why*. For the write flow in detail: `03-INFRA/vault-write-architecture.md`. For the project, register and backlog: `02-PROJECTS/`.

## Principle: one soul, many machines

The user runs one agent system across multiple CLIs and machines that must act as a single soul. Behaviour, MCP config, skills, and memory each have ONE canonical source in the vault; what each CLI or machine sees is a GENERATED, read-only derivative.

## Topology

```
                          ┌─────────────────────────────────────┐
                          │   THE USER (human-in-the-loop)      │
                          └───────────────────┬─────────────────┘
                                              │
        ┌─────────────────────────────────────┴─────────────────────────────┐
        │  MACHINE A (e.g. laptop)              MACHINE B (e.g. desktop)     │
        │  mobile / fallback                    workstation                  │
        │  local worker: on-demand only         local worker: on-demand only │
        └──────────────┬──────────────────────────────────────┬─────────────┘
                       │      (same layer on both)            │
        ┌──────────────┴───────────────┐              ┌───────┴────────────────┐
        ▼              ▼               ▼              ▼        ▼              ▼
   ┌─────────┐  ┌──────────┐  ┌────────────┐  ┌──────────┐  (idem on the other machine)
   │ CLI 1   │  │  CLI 2   │  │   CLI 3    │  │  CLI 4   │
   │frontier │  │frontier  │  │ reasoning  │  │  cheap   │
   └────┬────┘  └────┬─────┘  └─────┬──────┘  └────┬─────┘
        └────────────┴───────┬──────┴──────────────┘
                             │  UNIVERSAL LAYER (source in vault, derivatives read-only)
        ┌────────────────────┼─────────────────────────────┬──────────────────┐
        ▼                    ▼                             ▼                  ▼
   BEHAVIOUR            CONFIG (MCP)                  MEMORY              HOOKS
   AGENTS.md        manifest.yaml +               KnowledgeVault      checkpoint hook
   (1 file,         mcp_render/ dialects          (markdown notes)    (per-CLI, optional)
   every CLI)       (facade: renderer.py)
```

## The three planes

1. **Behaviour** — `AGENTS.md` is the single bootstrap. Every CLI's pointer file references it. One file, every agent, drift impossible.
2. **Config** — `mcp/manifest.yaml` describes every MCP server once; `nexgen_core/mcp_render/` translates it into each CLI's dialect behind the `McpRenderer` facade (resolution, manifest, `render_all` stay central). Unknown live entries stay additive, while a name is removed from every CLI in two cases: an exact name in `retired_servers` (an explicit user-authorized tombstone), or a name the engine itself declared at an earlier render that the manifest no longer declares, which the machine-local MCP state remembers so a retirement does not depend on anyone writing a tombstone. The Claude Desktop app renders from the same manifest through a default-deny allowlist (`desktop_allow: true` with `readonly: true`, or the explicit `desktop_allow: write` for a server the owner accepts as a writer): the app has no guardrail hooks, so it never receives the full CLI toolset, and manifest-known but unflagged servers found live are reported, never removed. Runtime endpoint placeholders are materialized before Node-based clients parse their configuration, but bearer credentials remain environment references. `agent-doctor` resolves and probes that same rendered endpoint, so a healthy tunnel cannot hide a wrong MCP route. Every local MCP package launched through `npx` has an exact version pin, so an upgrade is a tested engine change rather than an implicit upstream update. Antigravity's authenticated HTTP servers pass through an engine-owned Node bridge that derives the header from the named environment variable without writing a token into JSON. On Windows, generated stdio commands resolve to absolute launchers with a bounded Node-safe `PATH`, and Codex aliases are validated after hyphen-to-underscore normalization before any live file is touched. `skills/skills.manifest.yaml` does the same for skills. GitHub skills declare a full commit SHA, and `nexgen_core/skill_sources.py` fetches and checks that exact object before `skills.py` materializes it in `~/.agents/skill-library`. Only explicit `exposure: core` skills enter the discovery-safe `~/.agents/skills`; all other bodies are selected with `agent-skill find|show`. Codex progressive-discloses the bodies it does discover, but the stricter manual policy keeps the initial metadata catalog consistent across CLIs.

The default MCP set stays small: the Vault Library carries versioned memory and semantic retrieval, while Firecrawl and Vault OCR mount when their self-hosted tunnels are configured. Playwright stays available on every CLI through a safety wrapper that preserves the shared browser's native file chooser and Downloads directory. When it attaches to an existing browser over CDP, the wrapper detaches when an MCP client closes instead of closing the user's browser context. It also draws the line between the user's browser and the user's applications: a shared Chrome exposes every installed web app as an ordinary page target, so the wrapper classifies pages by `display-mode` and separates using an app window for its own app from adopting it as a general browser. An app window stays listed and deliberately selectable, is never adopted implicitly as the current tab, and cannot be navigated off its own origin. Calendar, Gmail and Outlook are not on-demand commands: they mount from the canonical manifest like every other connector. NeXgen does not add convenience MCP servers outside the canonical manifest by inference.
3. **Memory** — the KnowledgeVault (markdown notes, Git-backed). Written through one door per type: notes via the `vault-library` MCP, infra files via `vault-push`. A checkout that is only a reader — the gateway's clone on a server, or any clone beside a vault-library serving another worktree — never writes history: `nexgen_core/vault_readonly.py` decides that from the role the machine recorded and from the served worktree, the guard only runs `pull --ff-only` there, whatever is local goes to a `quarantine/diverged-*` branch, `vault-push` refuses it, and the doctor judges it as a reader instead of a misaligned publisher.

## Sync transaction boundary

`agent-sync guard` is a host-wide locked transaction: resolve the data-owned
remote policy, prove the local branch fresh against its authoritative remote,
then regenerate derivatives and run health checks. Dirty, wrong-branch, ahead,
diverged, missing-remote, and failed-fetch states block apply. A network-only manual
override exists as `agent-sync apply --allow-offline`; the recurring guard can
never use it. Each phase returns an explicit result and any required failure
propagates to the process exit code.

`nexgen-update` is the deliberate release transaction that precedes that sync.
It fetches public tags, accepts only semantic-version tags already merged into
`origin/main`, shows the matching changelog, and requires explicit confirmation.
It resolves the data plane from `AGENT_VAULT_DATA`,
`KNOWLEDGE_VAULT_PATH`, or the normal `~/KnowledgeVault` checkout, so a bare
command from a new terminal preserves the installed topology.
Before moving the engine branch it proves that both the engine clone and the
separate data repository are clean, so an update cannot leave the code advanced
while canonical data prevents provisioning. A split consumer must fast-forward.
The default single clone may create a merge commit, because private data commits
legitimately share that branch. In a split install with an existing private
engine pin, the transaction commits only `99-INDEX/ENGINE-PIN.txt` through
`vault-push` before it runs `agent-sync apply`. It then compares the doctor
result before and after. It never stashes, detaches the checkout, or rolls back
automatically.

Manual apply separates installation from readiness.
`BASE` means the available components were installed.
`PARTIAL` keeps that usable base but states that strict consumer or connection checks still fail.
`nexgen doctor --strict` fails on anything it cannot determine, not only on
what it knows is broken: that is the form an installer agent should use before
calling a machine complete.

The `READY`/`PARTIAL` state machine and `--require-ready` were removed; the
severity of each check now carries that information directly.

OpenCode config resolution follows the runtime's current precedence within its active config root: `opencode.jsonc`, then `opencode.json`, then `config.json`.
JSONC comments and host-local model choices survive instruction and MCP reconciliation.
The Linux systemd unit carries both `~/.local/bin` and `~/.opencode/bin` in its PATH, so the recurring doctor sees the same installed OpenCode consumer as the interactive user.

Windows host mutations are a separate transaction boundary. Tests and
sandboxed integrations set `NEXGEN_DISABLE_HOST_MUTATIONS=1`, which makes
registry and Task Scheduler adapters no-op before any external call. Real
scheduled-task wrappers are generated under per-user runtime state and carry
the resolved engine/data topology into the hidden process; machine-specific
paths never belong in the public checkout. Windows command launchers are real
local shims, rather than file symlinks, so PowerShell resolves `$PSScriptRoot`
inside the engine checkout. The PowerShell control plane probes `import yaml`
once and reuses that validated Python runtime across sync and doctor operations.

The authoritative remote and publication mirrors are declared once in the
private data vault at `03-INFRA/agent-universal-layer/sync/remotes.yaml`. Doctor and
publish resolve that same policy. Mirrors may lag without becoming a second
source of truth. Running `agent-sync` without a command is help-only, and the
old implicit `full` operation no longer exists. Full contract:
`docs/sync-contract.md`.

## OpenClaw, the always-on channel bot and agent squad

OpenClaw (npm `openclaw`, pinned in `agent-universal-layer/openclaw/pin.json`) is the engine's always-on channel bot and agent squad, alongside the GUI apps: the interface (web panel, phone app) from which a person uses their own flat subscriptions and the models on their machine. It is a module of its own (`openclaw`, kind `feature`, scope `host`, depends on `memory`) and, technically, the fifth CLI the sync writes. The engine owns five sections of its file and nothing else: `plugins`, `models`, `agents`, `tools`, `gateway`; the MCP table stays with the renderer, the rest belongs to OpenClaw and to the person.

Unit B1 is read-only: `nexgen_core/openclaw/` detects what the machine has (`detect.py`), derives the configuration as a pure function (`profile.py`), renders the three agent manuals (`templates.py`), diffs the proposal against the file in force (`plan.py`) and checks a live file (`doctor.py`). `nexgen openclaw plan` and `nexgen openclaw doctor` expose it, and `nexgen doctor` runs the same checks through `checks/openclaw_checks.py`. B2 adds `setup` and `restart` on the same functions, so the plan cannot promise something the setup does not write.

Unit C2 gives OpenClaw everything Claude Code receives: one plugin `<state dir>/extensions/nexgen/` with two jobs that know nothing about each other (`guardrail.mjs`, `briefing.mjs`, registered by `index.mjs`), and the engine's switches, which travel in `plugins.entries.nexgen.config` because OpenClaw validates that key against the plugin manifest and hands it to `register(api)` as `api.pluginConfig`, and for one more release in the engine-owned `nexgen.config.json` beside the plugin. The guardrail body, the audit file and the strict/autoAllow flags stay in the sidecar; the briefing text is `agent-universal-layer/hooks/vault-briefing.txt`, the same file Claude's checkpoint hook injects. `checks/openclaw_parity_checks.py` compares the five layers against Claude Code (MCP names, instructions, skills, guardrail, briefing) and stays silent unless both CLIs are installed. The permission mode is not one of the layers: each app writes its own, and the engine stopped translating the private manifest's `posture` into it. Details: `docs/openclaw-sync.md`.

Every job of that plugin reads the engine's own files through `hooks/openclaw-guardrail-plugin/engine-files.mjs`, which asks the host first: `api.rootDir` and `api.resolvePath` say where OpenClaw loaded the plugin from (openclaw 2026.11.2, `dist/registry-wjpI9g9x.mjs:740-742`). OpenClaw also runs a build copy of the package under its state folder, and that copy carries the package but never the switches, the briefing, the quota state or the sidecar, so a job that looked only beside itself switched itself off in silence; the deposit search behind the host's answer is what covers a build copy, and it goes away with `nexgen.config.json`.

The pin is a guard phase, not a setup step run by hand: `openclaw/version_align.py` compares the installed release with `openclaw/pin.json`, respects the Node range that release declares (the engine never installs Node), and puts the pin on the machine with OpenClaw's own updater, `openclaw update --tag <pin> --json --yes`. Channels, candidate staging, candidate-owned admission, the database migration (`doctor`), the gateway restart, the health and plugin verification and the rollback of a release that does not come back are native steps of that command, and `openclaw update status` is its run ledger; the engine's own npm invocation and its `gateway_doctor.py` are gone with them. What stays the engine's is what the command cannot know: the pin, `openclaw/align_window.py`'s idle window (below), the verification this machine needs (the existing smoke for a gateway, because the npm path of the updater verifies the package, not a model turn) and the node service restart with its `openclaw node status` check, asked again for about half a minute by `openclaw/align_node.py` because the first start of a release can be busy migrating its state. A release that still does not answer is put back through the same command, and a pin that failed here is not retried for 24 hours, and the doctor's `openclaw.declared` now says a node follows the pin instead of claiming nothing will keep it aligned. When it may touch the machine is a separate decision, `openclaw/align_window.py`: the gateway waits for the local 03:00-06:00 window, for no agent session in a busy state and for no automation executing; a node waits for no window at all, because a PC that is off at night would never update, and only for its own service to be idle, that is for the pid `openclaw node status --json` reports to have no child process, since a command an agent runs on the node is a child of it; a package installed with no service here runs nothing and waits for nothing. A state that cannot be read postpones the cycle instead of passing for idle. A postponement is a plain SKIPPED line, never a warning and never a failed phase.

Three agents exist: `main` (assistant), `capo` (code, Claude with high reasoning and the embedded runtime when Claude is present) and `automazioni` (only when n8n is active). A model is chosen in a fixed order among the subscriptions and local models the machine actually has; an agent with no model is not created. A local model is always caged in `tools.byProvider`, with writing MCP tools denied by pattern. No Google plan is ever written: its terms allow it only inside Google's own clients. Details: `docs/openclaw.md`.

## Why one source

Hand-patching per-CLI configs creates drift: one CLI behaves differently from another, one machine falls behind, a fix on one side does not propagate. The single-source + provisioner model means a change is made once and carries everywhere. The cost is the provisioner machinery; the benefit is a system that stays coherent as it grows.

## Council prompt transport

Council is a local subprocess orchestrator, not an MCP server or an MCP wrapper around provider CLIs. MCP protocol revisions do not change its prompt transport and do not make a vendor CLI stateless; mounted tools, MCP configuration, and persistent vendor state require separate CLI-level isolation. Council keeps the full user brief out of the operating system command line. Claude, Codex, and Antigravity receive it through stdin. OpenCode receives a protected temporary attachment, because that is its documented non-argv interface. The attachment is created inside the private session tree and removed after the seat exits, including on failure. This prevents Windows and POSIX command-line limits from turning a valid large review into an opaque invocation error, while keeping the existing ephemeral-session policy intact. Each seat call has a 300-second conservative default, an optional positive `timeout_seconds` per seat, and a per-command `--timeout-seconds` override. The command line wins over the seat policy, so an urgent invocation can be bounded without editing the data plane.

Council does not require a routing service. With only `seats.yaml`, it presents the declared local allowlist and waits for the user to choose. When the private data plane enables `routing`, Council also reads the declared decision document. The public engine never writes that document and no external workflow writes `seats.yaml`. The in-memory resolver understands the versioned JSON contract, the per-role tables emitted by the public Model Routing Governor, and the older flat table. Governor candidates keep model identity and CLI together, so the same model on two quota lanes does not collapse into one. A candidate that names a channel is matched by that pool rather than by its CLI, so a second harness on the same pool (DeepSeek Harness on a Go route) can answer a row the Governor addressed to OpenCode, while a seat on the Governor's own CLI stays the first choice. A seat's `cli` is validated against the supported set when `seats.yaml` is read, so a typo is refused before it reaches the seat menu. A legacy candidate without a CLI fails closed when it maps to more than one CLI. Council probes the local CLI where possible and presents the document's fallback order as a proposal, never as an automatic invocation. Claude seats enter the proposal when the CLI supports explicit model and effort selection. Each Claude invocation then checks the returned `modelUsage` value against the declared model and stops on a fallback or missing proof. A human must explicitly choose `--seat` or `--sequence`. Missing zero-retention is a visible warning, not an eligibility gate. An unavailable or unverified candidate is skipped with an explanation, and no candidate means a visible stop rather than a guessed substitute.

`agy` (Antigravity) has a Council adapter using `agy --print --model <model> --disable-slash-commands --new-project --sandbox`, with the brief on stdin. Transport, model availability and tool isolation are separate checks; the adapter does not guarantee that the vendor has disabled MCP tools. Isolation limits live in `docs/council.md`.

## Council resumable relay

The sequential relay runs two ways over one set of stage operations (`relay._select_stage_candidate` / `relay._invoke_stage_candidate`): ephemeral (in-memory loop, session removed unless kept) and resumable (`council relay --resumable`, resume with `--resume SESSION`). The resumable path persists progression only — brief hash, approved sequence, data-checked completed records, current step, attempts, quarantine deadlines, call count — as LangGraph checkpoints in SQLite inside the kept session directory. It is working state, not a second memory: TTL cleanup removes checkpoints with the session, and ephemeral modes are untouched. A checkpoint with an invoked-but-uncompleted attempt means the provider may already have responded: resume declares the uncertainty and refuses a silent re-invocation unless `--allow-uncertain-rerun` is passed, so quota is never spent twice without an explicit decision. Graph and checkpoint dependencies are included in the base package; provider endpoints and accounts remain separate configuration. brainstorm, challenge and parallel seats stay on the ephemeral path until measured otherwise.

Relay execution and cleanup share `session.session_run_lock`. Its stable file lives outside the deletable tree, and cleanup holds ownership through removal. Older in-tree locks are honored; Windows can preserve an old session if an open legacy lock prevents deletion.

## Council independent consult

`council consult --seat A --seat B` runs the same brief past several seats independently and concurrently (real fan-out, measured peak == seats), then at most one rebuttal round aimed at the disagreement. Failures abstain with reasons instead of aborting; empty rounds refuse. Caps (5 seats, 1 rebuttal round) are refused before any invocation. The multi-process registry in `session.py` tracks every seat subprocess so shutdown and cancellation stop all of them, sequential or parallel — the old single slot stays as the compatibility view. Consult is ephemeral (no checkpoints); it earns a permanent place only by measured coverage or time wins at equal budget.

## Guardians

- **`agent-sync`** — locks, proves authoritative data freshness, then reconciles live configs with the canonical sources on each machine.
- **`nexgen-update`** — performs an explicitly confirmed, released-tag-only engine upgrade, then delegates provisioning and verification to sync and doctor.
- **`agent-doctor`** — the single diagnostic: git state, MCP reachability at the manifest-rendered endpoint, instruction drift, env tokens, skills, local worker. The only command to run by hand when something seems off.
- **`agent-open-folder`** — generated cross-platform desktop action for revealing a validated absolute local folder after an agent download, without driving the browser UI.
- **healthcheck step (`nexgen_core/megaphone.py`)** — grouped health summary; sends an alert only on FAIL. Was a standalone `agent-healthcheck.sh`, folded into the unified layer. The words of every alert it can send live in `nexgen_core/alerts.py`, in one catalogue the tests measure in both languages, so no rule has to remember how to phrase a sentence a person reads.
- **Windows notification identity (`nexgen_core/windows_toast.py`)** — the engine's own AppUserModelID, a Start-menu entry carrying it and the registration that names it, created by the install lane and removed with the other autostart entries. A toast raised for an application Windows does not know is dropped without a trace, so this identity is what makes a desktop alert appear at all; `notify.py` keeps the tray balloon as the fallback where the notification API is missing.
- **`vault-lifecycle-audit.py`** — read-only heat-map for vault grooming candidates.

One mechanism per job, borrowed from the project that maintains it: the process
table and the stop are psutil's, the host lock is filelock's, Codex's
`config.toml` round-trip is tomlkit's, the stdio MCP wire is the official SDK's
(`nexgen_core/mcp_stdio.py`), the anti-leak scanner is gitleaks', live quota is
tokscale's, spend is ccusage's, the Python environment is uv's when it is on
`PATH`, and the gateway, node, updater and approvals calls are OpenClaw's own
CLI. What stays in the engine is the policy around each of them: which process
may be killed, what the lock protects, which lines of a file the engine owns,
what a failure is phrased as. `CREDITS.md` names the project, its licence and
what each one replaced.

Full guardian map: `03-INFRA/agent-guardians-map.md`.

## Development and publication

The maintainer commits development on `developer` and releases through a PR
from `developer` to `main`.
The previous agent and release branches are retired; existing history remains.
`nexgen_core/lanes.py` owns the CI and doctor branch checks.
The `sync-developer` GitHub workflow requests an atomic merge of `main` back
into `developer` after each main update, stopping on conflicts.
Automatic branch deletion stays disabled so releasing preserves `developer`.
Concurrent sessions use isolated worktrees and one integrator commits on
`developer`; no new published development branch is required.

Whether an installation may run the tools that publish the engine rather than use
it is one question with one owner, `nexgen_core/maintainer.py`: `maintainer: true`
in the private `sync/remotes.yaml` and a git signing key named in the trust anchor
the installed engine pins. `nexgen release`, `nexgen maintainer` itself, and the
leak and discipline gates when they run inside the engine's own repository are
hidden from `--help` and refused in one sentence everywhere else. The lock is
GitHub's permissions, not the flag; a normal installation keeps `sync`, `doctor`,
`update`, the vault tools and the discipline workflow in its own projects.

## Cross-platform definition of done

No architecture change is "done" until it is carried and verified on every machine and CLI it touches. The map is part of "done": if a change alters the architecture, update this map in the same pass.

## Related notes

- `03-INFRA/vault-write-architecture.md`
- `03-INFRA/agent-guardians-map.md`
- `03-INFRA/agent-universal-layer.md`
- `03-INFRA/agent-orchestration-protocol.md`
