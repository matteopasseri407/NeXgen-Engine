---
tags:
  - infra
  - architecture
  - map
status: active
type: map
---

# Agentic layer concept map

The logical map and the why of each choice. Write flow: `03-INFRA/vault-write-architecture.md`. Guardians:
`03-INFRA/agent-guardians-map.md`. Sync contract: `docs/sync-contract.md`.

## Principle: one assistant, many machines

The person runs one agent system across several CLIs and machines. Behaviour, MCP config, skills and memory each have ONE
canonical source in the Vault; what a CLI or a machine sees is a generated, read-only derivative. Hand-patching a per-CLI
config makes one CLI behave differently, lets a machine fall behind, and a fix on one side never reaches the others. The
cost of the single-source model is the provisioner; the benefit is a system that stays coherent as it grows.

```
   THE PERSON
       |
   MACHINE A            MACHINE B            (the same layer on each)
   CLI 1  CLI 2  CLI 3  CLI 4
       \     |     |     /
        UNIVERSAL LAYER (sources in the Vault, derivatives read-only)
   BEHAVIOUR            CONFIG (MCP)              MEMORY            HOOKS
   AGENTS.md            mcp/manifest.yaml         the Vault         guardrail, save reminders
   (core + skills)      + skills manifest         (Markdown, Git)   (per CLI)
```

## Orca fleet alignment

`mcp/orca.yaml` is the Vault's desired inventory for Orca plugins and bots; `nexgen orca plan` compares it with Orca's
public command results. The service CLI owns bot and automation state, while the installed desktop CLI owns plugin
state and the displayed Orca version. Desktop detection follows the installed app, not the environment of a headless
service. Existing bots with one unambiguous role, marker, exact name or unique local-model name are adopted; uncertain
matches stay as creation proposals. Equivalent automations already listed are not proposed again.

## The three planes

1. **Behaviour.** `AGENTS.md` is the single bootstrap, a short core; the rest is skills loaded on demand. Every CLI's pointer
   file references it.
2. **Config.** `mcp/manifest.yaml` describes every MCP server once and `nexgen_core/mcp_render/` writes each CLI's dialect
   behind the `McpRenderer` facade. Unknown live entries stay (additive); a name is removed only when listed in
   `retired_servers` or when the engine declared it at an earlier render and the manifest no longer does. The Claude Desktop
   app renders from the same manifest through a default-deny allowlist, because it has no guardrail hooks. Bearer
   credentials stay environment references, never values in a JSON file. Every `npx` package has an exact version pin, so an
   upgrade is a tested engine change. `skills/skills.manifest.yaml` does the same for skills (a GitHub skill needs a full
   commit SHA); bodies are selected with `nexgen skill find` and `nexgen skill show`.
   The default MCP set is small: the Vault Library, and Playwright in extension mode (it attaches to the person's own
   Chrome, who approves the connection). Search, automations, calendar and mail mount only from the canonical manifest,
   when their key or tunnel is configured. The engine adds no convenience server by inference.
3. **Memory.** The Vault, written through one door per type: notes through the `vault-library` MCP, infrastructure files
   through `nexgen vault push`. A checkout that is only a reader (a server's clone, or a clone beside a Vault MCP serving
   another worktree) never writes history: `nexgen_core/vault_readonly.py` decides that, the guard only fast-forwards it,
   local work goes to a `quarantine/diverged-*` branch, and `nexgen vault push` refuses it.

## Sync and release

`nexgen guard` is a host-wide locked transaction: resolve the remote policy, prove the branch fresh, then regenerate
derivatives and run the health checks. A dirty, ahead, diverged, missing-remote or failed-fetch state blocks apply, and
every required failure reaches the exit code. `nexgen sync --allow-offline` is the manual network-only override; the
guard never uses it. `nexgen update` is the deliberate release transaction before it: released tags merged into
`origin/main` only, the changelog shown, a confirmation, both repositories clean first, then sync and a before/after
doctor comparison. It never stashes, detaches the checkout or rolls back silently. `nexgen doctor --strict` fails on what it
cannot determine, which is the form an installer should run before calling a machine done. The authoritative remote and
mirrors are declared once in the private `sync/remotes.yaml`. Full contract: `docs/sync-contract.md`.

Windows host changes are a separate boundary: tests set `NEXGEN_DISABLE_HOST_MUTATIONS=1`, which turns registry and Task
Scheduler adapters into no-ops; scheduled tasks use generated wrappers in per-user state; command launchers are real shims
so `$PSScriptRoot` resolves inside the engine checkout. OpenCode config resolves `opencode.jsonc`, then `opencode.json`,
then `config.json`, and its comments survive reconciliation.

## One mechanism per job

The host lock is filelock's, the Codex `config.toml` round-trip is tomlkit's, the stdio MCP wire is the official SDK's, the
leak scanner is gitleaks', the Python environment is uv's when present. What stays in the engine is the policy around them.
`CREDITS.md` names each project and what it replaced.

## Development and publication

Development happens on `developer` and releases merge it into `main` (`docs/agent-lanes.md`); `nexgen_core/lanes.py` owns the
branch checks. Whether an installation may run the tools that publish the engine is one question with one owner,
`nexgen_core/maintainer.py`; those commands are hidden and refused everywhere else. A normal installation keeps `sync`,
`doctor`, `update`, the Vault tools and the discipline workflow in its own projects.

## Done means everywhere

No architecture change is done until it is carried and verified on every machine and CLI it touches, and this map is
updated in the same pass when a component, a flow or a structural rule changes.
