---
name: nexgen-doctor
description: Run the NeXgen alignment doctor and explain the result in plain language. Use when the user asks whether the agent layer is healthy or aligned, after a sync or engine cutover, or when something feels misconfigured.
---

# NeXgen doctor

Any text after the command is an optional specific concern to focus on.

1. Run the read-only doctor: `nexgen doctor`, or `nexgen doctor --json` when
   you read the answer yourself (it lists every check, nothing folded). If
   `nexgen` is not on PATH, fall back to
   `python3 03-INFRA/scripts/agent_sync.py doctor` from the engine root on
   Linux/macOS, or `py -3 03-INFRA\scripts\agent_sync.py doctor` on Windows.
   It never writes anything, so running it is always safe. `--verbose` lists
   every check, passed ones too; `--summary` is the counts on one line.
2. The first line of `nexgen doctor` is the verdict: `N things to fix, M
   notices`, or that nothing is wrong. Say it in one plain sentence, with the
   count of checks that passed (the last line). The exit code is non-zero as
   soon as one thing needs fixing.
3. Each problem under "To fix" is one entry, worst first, and identical ones are
   folded with how many times they happened and their first three names. An
   entry gives what happened, `Why:` when the check knows, and `Fix:` with the
   command. Explain it in simple terms and offer that command ready to paste.
   Do not apply fixes without explicit confirmation (`--fix` exists for the
   ones with an automatic remedy, but only run it on request).
4. "Worth knowing" and "Could not be checked right now" are notices: say them
   briefly (things the doctor could not verify from this machine, e.g. an
   unreachable server, or ones that need action, e.g. a retired assistant
   still named in the manifest); expand only the ones that need a decision.
5. If the user gave a specific concern, address it explicitly against the
   doctor output.
6. When a check says third-party updates are waiting (`thirdparty.updates`)
   or something was put back (`thirdparty.last_update`), look before you
   propose anything. These commands never ask a question and answer in JSON:
   - `nexgen skills update --check --json` and `nexgen mcp update --check --json`
     show what is pending and write nothing. Report `updated`, `waiting` (name,
     from, to, the reason in one sentence), `retired` and `rolled_back` in a few
     lines.
   - `nexgen skills update --show <name>` (or `nexgen mcp update --show <name>`)
     prints what changes for one item: versions, files, lines and the text of
     the change. Read it before you suggest approving.
   - `nexgen skills update --approve <name>` (or `nexgen mcp update --approve <name>`)
     applies a held item. Run it only after the person gave an explicit yes to
     that item, in this conversation. An item with `approvable: false` is
     refused even with the yes: tell the person why and stop.
   Plain `nexgen skills update` / `nexgen mcp update` apply only what the
   guardian already cleared, and `--undo <name>` takes an item back to the
   version it had before its last update.
