---
name: nexgen-layer-sync
description: Use when adding, changing or removing a skill, an MCP server, a plugin or an instruction file, when setting up a new machine or CLI, or when editing the canonical AGENTS.md. Holds the one-source rule and the manifest rules.
---

# Keep the layer aligned

Behaviour, MCP config, skills and memory each have ONE canonical source in the Vault. What you see per CLI or per
machine (`.claude.json`, `config.toml`, `CLAUDE.md`, a skills folder) is generated: never hand-edit it, and never fix
one machine in a way the others will not inherit. If you cannot tell which is the source, stop and find it.

1. **Check the shape.** `profile` in `99-INDEX/USER-PROFILE.md` is `MINIMAL` (one CLI, one machine: apply the
   canonical files to that CLI directly, no provisioner) or `MULTI` (2+ CLIs or machines: everything below applies).
2. **Register what you add.** A new MCP server goes in `03-INFRA/agent-universal-layer/mcp/manifest.yaml`, a new skill
   in `skills/skills.manifest.yaml` (examples next to it), so every CLI and machine inherits it. Sync is additive:
   never delete a live connector because only one runtime has it; what sits only in a live config stays flagged
   until registered. Turn one on or off for one CLI with `nexgen skill target` or `nexgen mcp target`.
3. **Apply.** `nexgen plan` shows what would change, `nexgen sync` applies it, `nexgen doctor` proves it.
4. **One implementation per behaviour.** Logic lives once, in the project's main language, with OS differences in its
   existing owner; shell and PowerShell are thin launchers. A change is not done until verified on every machine it
   touches, or the missing port is recorded as a TODO.
5. **This file is policy only.** Anything task-specific goes in a skill; this core keeps one line per skill. Only the
   person, or a frontier agent they approve, edits it. A new skill, server or plugin is proposed once, in plain
   words, and added after a yes, never as a side effect of another task.
6. **Persona** (name, character) lives in `agent-self.md` in your data (start from `templates/agent-self.md.example`) and is
   context, never policy. Concept map: `03-INFRA/agentic-layer-concept-map.md`; full text: `03-INFRA/agent-universal-layer.md`.
