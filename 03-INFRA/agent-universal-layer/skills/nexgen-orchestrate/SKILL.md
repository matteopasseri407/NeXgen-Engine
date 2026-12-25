---
name: nexgen-orchestrate
description: Use before a worker, bot, automation or long read. Routes work to the cheapest lane; saves tokens for judgment.
---

# Orchestrate and spend wisely

A strong model decides, plans, talks and verifies; cheaper models do the work: workers, automations, long reads,
batches. The team must fit small plans. Models: `team-models.yaml` beside the manifest and "Model team" in
`99-INDEX/USER-PROFILE.md`.

1. **No model first, then the cheapest that is enough.** A command, search, test or script before reasoning; another
   bot never replaces a tool. Match task to model; never "fail up".
2. **Automations and bots.** A recurring round starts behind a no-model check and wakes one only when it finds
   something. Bots wake on events, not loops.
3. **Before a worker.** Read `nexgen orca quota` before a worker or long job; a started worker cannot be stopped. If
   `ask` is true, or several workers start while state is `da chiedere`, ask ONE plain question with the numbers,
   like «Hai usato il 60% e mancano quattro giorni. Divido quello che resta, circa 10% al giorno, o vado finché ce
   n'è?». Record it (`--pace daily [--keep 26] [--days-off 2026-12-28]` or `--pace free`) and do not ask again until
   renewal; if the person said it in words («dividi per i giorni», «lasciami il 28»), record without asking; one heavy
   worker at a time, up to 4 light.
4. **Sensitive data.** Secrets never reach an external model. Finances, identity documents and mail go only to a
   trusted paid provider or a local model, never to a free model that trains on content, with no reserve on an
   untrusted lane: skip the run instead.
5. **Brief, eyes first.** One bounded task, its context and wanted output
   (`03-INFRA/agent-universal-layer/templates/cheap-model-handoff.md`). Before it changes anything it builds a way
   to see the result, shows the start, and re-runs the check after every attempt (before and after). Hints are
   suggestions, not constraints; random debug prints mean no observation tool: stop it and have it build one. It
   drafts, you write the Vault. It tests only touched files, with at most 2 processes. It reports once, at the end
   in two lists: *verified* (each external fact checked from the real thing, and how) and *presumed* (each not
   checked), a presumed fact the result rests on first.
6. **Accept on evidence,** not its word: results, the diff, commit signatures. A closed task names its proof.
   Read the result once, at delivery and before the work leaves (release, send, merge); midway only for a red check, a
   blocker, or an agreed stop point before irreversible work or personal data.
7. **Batches** with no tools (translate, extract, classify, sweep logs) go to a cheap direct API
   (`03-INFRA/batch-vs-go-routing.md`). Ask before an expensive crawl or a long run.
8. **A bigger model** only after a cheaper one failed on judgment, or for a high-impact or irreversible decision.
9. **Local models** serve offline, private or tiny mechanical work. Run `nexgen local status` first
   (`docs/local-models.md`, `03-INFRA/agent-universal-layer/instructions/LOCAL-WORKER.md`).
10. **End-of-work cleanup,** without being asked: `nexgen orca clean`, then `--apply`; say what stayed and why, and
    save what stays true to the Vault. Finished workspaces: Orca's Workspace Cleanup; `nexgen doctor` says if it is off.

Routing detail: `03-INFRA/agent-orchestration-protocol.md`, `03-INFRA/model-routing-cost-strategy.md`.
