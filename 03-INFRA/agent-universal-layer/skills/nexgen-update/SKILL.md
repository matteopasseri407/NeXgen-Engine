---
name: nexgen-update
description: Update NeXgen Engine itself. Check whether a newer engine release exists and, on explicit confirmation, upgrade this machine to it and verify the result. Use when the user asks to update or upgrade the engine, or after a release announcement.
---

# Update the engine

Use the real cross-platform `nexgen update` command and keep its confirmation
gate intact. `--dry-run` is `--check` (look, change nothing), `--yes` is the
confirmation, `--json` the answer for a machine. It never asks a question
without a keyboard: without `--yes` and without a terminal it stops at once
with the line to type, so run it from a chat bot or a terminal nobody types in
without fear of it hanging.

1. Run `nexgen update --check --json`. It prints one JSON object and changes
   nothing: `from`, `to`, `available` (true when a newer release exists),
   `notes` (the first lines of the release notes) and `error` (null, or
   `step`, `message`, `remedy`).
   If `error` is set, tell the person its `remedy` and stop.
   If `available` is false, say the engine is already current and stop.
   Add `--target vX.Y.Z` to look at a specific release.
2. Say in one line what would change: `from` to `to` and the notes.
   Call out every `### Changed` or `### Removed` entry explicitly (the full
   text is in `nexgen update --check`, without `--json`).
3. Stop and ask for a yes before touching anything.
   State the exact target tag and that the command will merge it, run
   provisioning and compare the doctor before and after.
   In a split install, mention that an existing private engine pin is committed
   through `nexgen vault push`; no other data file is staged.
4. On an explicit yes, run `nexgen update --yes --json`. It prints a numbered
   line before each step on stderr (for example `3/6 Installing v4.0.0...`)
   and one JSON object on stdout when it ends.
   Do not stash, commit, reset or clean user work to make its preflight pass.
   Only one update runs at a time on a machine: a second one exits at once
   (code 75, or 0 for the hourly automatic one) and names the process that
   holds the lock. An update that was cut off (terminal closed, power cut) is
   repaired by the next run: it puts the machine back on the version it left
   and starts again.
5. Report in five lines or fewer, from the object: `from` to `to` and the
   seconds the steps took, what changed for the person (`notes`), the doctor
   before and after (`doctor.before` and `doctor.after`, with `fail`, `ok`
   and `warn`), and the result: `updated` true, or false with `rolled_back`
   (the machine is back on the previous version) and `error.step`,
   `error.remedy`. The exit code is 0 only when it worked or there was
   nothing to do.
   A step that ran out of time stops the update and goes back to the previous
   version; `NEXGEN_UPDATE_TIMEOUT_SCALE=3` makes every limit three times
   longer for a machine that is only slow.
6. If `nexgen` is not on this machine because it predates the release that
   introduced the command, follow the manual bootstrap in `docs/upgrade.md` once.
   The provisioning pass then installs the command for future releases.
7. Reconcile the skills the release brought with it.
   The engine's own commands are `origin: engine`, so they travel with the
   upgrade and need nothing: whatever the release changed in them is already
   live. What needs a look is the manifest, when a release renamed or removed a
   command. Run `nexgen doctor` and read its line about engine-owned skills: a
   rename that ships a deprecated stub resolves silently, a removal is reported
   by name. Only then decide with the user whether to update or drop the entry.
   Skills the user owns (`origin: vault`) are never touched by an upgrade.
8. Remind the user that every other machine must run the same update.
9. A second install is upgraded by this command only where the machine runs it.
   On Cloud-Server that is the VPS: an update on a machine with the server role
   rebuilds `vault-mcp` itself when the release moved `03-INFRA/deploy/vault-mcp`,
   and `nexgen deploy vault-mcp` is the same rebuild by hand (it probes the
   service and rolls back if the probe fails). What stays manual is the OCR API
   and n8n, redeployed by `bootstrap-vps.sh` as `03-INFRA/deploy/README.md`,
   section "Upgrading the server side", describes.
   Do not run that by hand for the user because restarting those containers
   interrupts every agent using the vault.
   On Local-Full the same connectors run in Docker on this machine, and they
   are not restarted: `nexgen stack up` re-applies the current compose
   definitions, and `nexgen stack status` says what is actually running.
