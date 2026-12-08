---
name: vault-close
description: Close a working session the NeXgen way, distilling durable outcomes into the KnowledgeVault and verifying they landed. Use at the end of a work session or when the user asks to wrap up.
---

# Close the session

Any text after the command is an optional hint about what mattered most in
the session.

1. Distill the session into durable outcomes only, following the vault
   hygiene rules in AGENTS.md: current state, decisions taken, verified
   commands, rollback notes, open risks. No transcripts, no raw logs, no
   play-by-play history.
2. Write through the `vault-library` MCP: prefer updating the existing
   canonical note on the topic (`update_section` with its per-section hash
   when the change fits one heading, `update_note` with `expected_hash` for
   whole-note rewrites, or `append_note` for additive updates). Create a
   new note only for a
   genuinely new stable topic, and then add an inbound pointer to it in
   `00-START-HERE.md` so it stays discoverable. In Local-Only mode (no
   remote, no MCP) there is no `vault-library` to write through: edit the
   Markdown note directly and commit it with plain `git` instead — that is
   the correct and only path there, not a fallback
   (`03-INFRA/vault-write-architecture.md`).
3. Make the contradiction round: for each outcome, search the vault for
   notes it makes wrong, then correct them or mark them superseded with a
   pointer to the canonical note. Archive, never delete.
4. If the session touched infra files (scripts, manifests, instructions),
   publish them with `nexgen vault push`; notes written through
   `vault-library` are already committed.
5. Verify the writes landed (read the note back or check
   `recent_activity`), then report what was saved as one short list.
6. If this machine is yours to look after, run `nexgen vault unsaved`: for each
   session listed, read its log, write to the Vault what is durable and
   missing, then close it with `nexgen vault unsaved --done <id>`.
7. If `nexgen doctor` reports a quarantine branch (`quarantine/*`), read its
   diff with `nexgen vault quarantine --diff <branch>`, reconcile the intended
   changes into the canonical files, publish with `nexgen vault push`, and remove
   the branch with `nexgen vault quarantine --delete <branch> --yes`.

In Cloud-Server mode, if the `vault-library` MCP is genuinely unreachable,
say so and stop: durable facts must not be persisted anywhere else in the
meantime (report the outage, do not fall back to raw git). In Local-Only
mode there is no server to be unreachable — the vault is a local folder;
write and commit it directly as in step 2.
