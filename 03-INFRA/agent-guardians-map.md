# Agent layer guardians map

Who executes, who diagnoses, who alerts. Companion to [[agentic-layer-concept-map]].

**Golden rule:** one place decides whether something is broken, one place tells the person, everything else executes silently.

## The three roles

- **A brain: `nexgen doctor`.** The only judge, and the command to run by hand when something seems off (`--summary` gives
  one `PASS/WARN/FAIL` line, `--strict` also fails on what it cannot determine, `--json` is for a bot). It checks git
  against the authoritative remote, MCP reachability at the endpoint the manifest renders, MCP drift, the canonical
  instructions (size budget, required rules, `bootstrap.rules_newer`), environment keys, skills, the local model, the CLI
  hooks, and how much of the bootstrap each installed CLI really reads (`instructions.reader_limits`).
- **A megaphone: `nexgen_core/megaphone.py`.** The only thing allowed to notify. It speaks on FAIL only, immediately when the
  problem is new and once a day while it persists. Every title and sentence lives in `nexgen_core/alerts.py`, and a test
  measures them in English and Italian. Channels, in order: webhook, desktop (`notify-send`, `osascript`, a Windows toast
  through `nexgen_core/windows_toast.py`), log. `nexgen notify --test` shows whether this machine displays anything.
- **A clock: the guard timer** (every 30 minutes on Linux, a scheduled task on Windows) runs `nexgen guard`: take the host
  lock, prove the data fresh against its authoritative remote, apply the derived configs, run the healthcheck. It never
  publishes. An hourly heartbeat does the liveness check and the dependency watch, and applies only what the guardian judged safe.

## Automatic run

1. Resolve `sync/remotes.yaml` and take the host-wide lock.
2. Fetch the authoritative remote and classify the local state.
3. Only for a fresh or local-only state: render the MCP configs, then reconcile skills. MCP is additive, except for names in
   `retired_servers` and names the engine declared at an earlier render that the manifest no longer declares.
4. Required phase failures become the exit code.
5. The megaphone notifies on FAIL only.

A manual `nexgen sync` runs the same transaction once. Full contract: `docs/sync-contract.md`.

## Inventory

| Guardian | Role | What it does |
|---|---|---|
| `nexgen update` | release gate | A confirmed, released-tag-only engine upgrade, then sync and doctor. Neither recurring nor a notifier (`docs/upgrade.md`). |
| `nexgen sync` and the guard timer | clock | Locked run: freshness, configs, skills, healthcheck. Never publishes. |
| `nexgen doctor` | brain | Full diagnosis; the only judge. |
| `nexgen_core/megaphone.py`, `alerts.py`, `windows_toast.py` | megaphone | The only alert, its words, and the Windows desktop channel. |
| `nexgen_core/renderer.py`, `mcp_render/` | executor | MCP configs from the manifest, one dialect per CLI; keeps unknown entries; computes drift. |
| `nexgen_core/skills.py`, `skill_sources.py` | executor | Validates the skills manifest, materializes bodies, writes only declared views; a GitHub skill needs a full commit SHA. |
| tunnels to a remote server | executor | Persistent SSH tunnels for n8n, OCR and the Vault MCP, when the person has a server. |

## Extension principle

A new check goes inside `nexgen doctor`, not in a new script that notifies by itself. Anything that must reach the person
goes through the megaphone: never add another `notify-send`. Example: the missing Playwright Extension reminder is a doctor
check (`desktop.browser_extension`), silent on a server with no screen, and reaches the person through the one megaphone.
