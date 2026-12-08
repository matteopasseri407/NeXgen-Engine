---
name: vault-groom
description: Run one Vault grooming pass (preview first, guarded apply on request) to consolidate stale, oversized, or duplicated notes. Use for periodic memory maintenance or when the user says the vault needs cleaning.
---

# Groom the vault

Any text after the command is the request, not an argument: a focus area or
note to prioritize is context for you, and the command itself takes only a
mode, `preview` (the default) or `apply`. Any other word is refused with
exit 2. The command is `nexgen vault groom`.

1. Start read-only, always: run `nexgen vault groom` (bare = preview). It
   proposes one grooming tranche and writes nothing into the vault -- a
   bare invocation can never modify it (it writes only its own log in the
   system temp directory and, in the machine's state, the saved proposal
   whose id it prints).
2. Explain the proposed tranche in plain language: which notes it would
   compress, merge, or archive, or whose frontmatter or links it would
   fix, and why. Deletion is not one of its actions: in doubt it archives.
   Flag anything that looks risky (recovery notes, recent material) before
   the user decides.
3. Only if the user explicitly asks to proceed, run `nexgen vault groom apply`.
   Its own guardrails stay in charge: it re-shows the tranche, requires a
   typed "yes", executes in a throwaway clone with no remote, audits the
   result, and only then promotes it into the real vault. Never work
   around any of that, and never edit vault notes by hand to "help" the
   groomer. With no keyboard (a chat), run
   `nexgen vault groom apply --yes --proposal <id>` with the id of the preview
   the user read, only after their yes: it executes exactly that saved text,
   without proposing again, and refuses if the Vault changed since (then
   preview again and ask again).
4. Report what actually changed (or that nothing did), and whether a
   follow-up pass looks worthwhile.
