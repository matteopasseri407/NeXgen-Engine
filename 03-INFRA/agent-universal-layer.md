---
tags:
  - infra
  - agents
  - state
status: active
type: state
---

# Agent universal layer

The single-source system that makes every CLI and every machine act as one assistant. Architecture and the why of each
choice: `03-INFRA/agentic-layer-concept-map.md`. Write flow: `03-INFRA/vault-write-architecture.md`.

## What it is

Canonical sources in the Vault, plus provisioners that generate the per-CLI, per-machine copies:

- **Instructions:** `agent-universal-layer/instructions/AGENTS.md`, a short core. Each CLI's pointer file references it.
- **MCP config:** `agent-universal-layer/mcp/manifest.yaml` describes every server once; the renderer writes each CLI's dialect.
- **Skills:** `agent-universal-layer/skills/skills.manifest.yaml` lists every chosen skill. `nexgen skill sync` puts the bodies
  in `~/.agents/skill-library` and a small catalog in `~/.agents/skills`; only declared views reach each runtime.
- **Provisioner:** `nexgen sync` reconciles the live CLI configs with the sources, on Linux, macOS and Windows.

## Provisioning flow

1. Change a source (instructions, MCP manifest, skills manifest) and commit it.
2. On each machine run `nexgen sync` (or let the timer-driven guard do it); `nexgen plan` shows first what would change.
3. `nexgen doctor` checks the result: git state, MCP reachability, instruction drift, skills, environment keys.

A new MCP server or skill is registered in its manifest as part of installing it, so every agent on every machine inherits
it. Sync is additive: a live connector that only one runtime has is kept and flagged until it is registered. A change is not
done until it is verified on every machine it touches, or the missing port is recorded as a TODO. The rules an agent follows
are in the `nexgen-layer-sync` skill.

## Skills in practice

Find and read a skill on demand with `nexgen skill find <words>` and `nexgen skill show <name>`; never preload the library.
`targets` in the manifest decides which CLIs get a view (Codex reads both `~/.codex/skills` and the shared `~/.agents/skills`);
`exposure` only labels it. Details: `docs/lazy-skills.md`. An old discovery folder is moved aside only by the explicit,
reversible `nexgen skill sync --migrate-legacy`, never by the recurring guard.

## Without a provisioner (profile MINIMAL)

With one CLI on one machine there is nothing to propagate: apply the canonical files in `03-INFRA/agent-universal-layer/`
directly to that CLI. Do not delete them because only one CLI reads them; a later switch to `MULTI` picks them up unchanged.

## Persona

The assistant's persona (name, character, relationship) is not policy and not in `AGENTS.md`. It lives in `agent-self.md`
under `03-INFRA/agent-universal-layer/` in the data root (start from `templates/agent-self.md.example`); the person's own
preferences live in `USER-PROFILE.md`. There is one identity across models and CLIs; a runtime's personality settings stay
neutral and are never evidence about it. Initialize `agent-self.md` (`status: uninitialized`) only in a fresh conversation
dedicated to it, and update it only when something durable has emerged: replace stale understanding, never keep a diary.

## Related

`03-INFRA/agentic-layer-concept-map.md`, `03-INFRA/vault-write-architecture.md`, `03-INFRA/agent-guardians-map.md`,
`03-INFRA/agent-orchestration-protocol.md`.
