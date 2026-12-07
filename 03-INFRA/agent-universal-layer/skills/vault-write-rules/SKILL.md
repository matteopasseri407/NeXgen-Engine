---
name: vault-write-rules
description: Use when creating, updating, retrieving or tidying Vault notes, when a write fails on a hash, when a Vault change must be committed, or before cleaning up the Vault. The detail behind the core memory rules.
---

# Writing to the Vault

The one-fact flow is `vault-save`; closing a session is `vault-close`; a pruning pass is `vault-groom`. This is the
rest of the write discipline.

1. **Probe, then read narrowly.** One lexical (`search_notes`, `rg`) or semantic (`semantic_search`) lookup; if the
   first lane is weak switch once. Semantic hits are leads, not evidence. Read the single strongest note. Routing and
   call limits: `99-INDEX/agent-retrieval-protocol.md`.
2. **Check before you write.** Search for an existing note first. Update, compact or link it rather than adding a
   note or a long append. One topic, one canonical home. If persisting would bloat a note, compress it or split a
   stable procedure into its own note with a one-line pointer.
3. **Right door.** Notes go through the `vault-library` MCP write tools; infrastructure files (scripts, manifests,
   configuration) go through `nexgen vault push`. Direct git for notes is legitimate only in Local-Only mode
   (`03-INFRA/vault-write-architecture.md`).
4. **Concurrent writes.** If `update_note` fails on `expected_hash`, another agent just wrote: re-read, re-apply only
   your delta (or `append_note`), never resend your stale copy. Under one heading prefer `update_section`; the same
   rule applies if it fails on its own hash.
5. **Push.** A durable change is not done until committed. Where git is the door, commit AND push in one step after
   the checks pass; if the remote moved, `git pull --rebase` then push. If you must stop with work dirty, say so.
6. **Keep the garden.** Whenever you touch a note, leave it better: compress what is superseded, close finished
   TODOs, replace stale details instead of appending contradictions. A dedicated pass is `nexgen vault groom`, never
   freehand (`03-INFRA/vault-grooming-playbook.md`).
7. **Store the outcome, not the diary.** No secrets, raw logs, temporary noise or whole conversations. A temporary
   handoff note is deleted by its receiver once the result is saved.
8. **Native memory** your CLI keeps outside the Vault is a second, unreviewed channel. Never persist a durable fact
   there instead of the Vault; read it only as a degraded fallback when the Vault is unreachable
   (`03-INFRA/offline-emergency-mode.md`) and reconcile it afterwards.
