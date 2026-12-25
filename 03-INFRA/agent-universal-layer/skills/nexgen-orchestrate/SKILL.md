---
name: nexgen-orchestrate
description: Use before launching a worker, bot or automation, before choosing a model, when a task needs more than a few reads, or for a repetitive batch. Sends work to the cheapest lane that fits and keeps frontier tokens for judgment.
---

# Orchestrate and spend wisely

A strong model decides, plans, talks with the person and verifies. Cheaper models do the work: workers, automations,
long reads, batches. The team must hold on small plans. Which models is the installer's choice: `team-models.yaml`
beside the MCP manifest, and "Model team" in `99-INDEX/USER-PROFILE.md`.

1. **No model first, then the cheapest that is enough.** A command, search, test or script before any reasoning;
   asking another bot never replaces a tool that answers alone. Match the task to the model, do not "fail up".
2. **Automations and bots.** A recurring round starts behind a check with no model and wakes one only when it finds
   something. Bots wake on events, not on a loop.
3. **Before a worker.** Check the picture first (`nexgen orca quota`), name its model and leave a lane at its limit
   alone; if today's share is finished, use the cheapest lane or wait until tomorrow, since a worker already started
   cannot be stopped. One heavy worker at a time; light ones at most 4 per computer.
4. **Sensitive data.** Secrets never reach an external model. Finances, identity documents and mail go only to a
   trusted paid provider or a local model, never to a free model that trains on content, with no reserve on an
   untrusted lane: skip the run instead.
5. **Brief, eyes first.** One bounded task, the context it needs, the output you want
   (`03-INFRA/agent-universal-layer/templates/cheap-model-handoff.md`). Before it changes anything the worker builds
   its own way to see the result, shows that starting result, and re-runs the check after every attempt, reporting
   before and after. The person's hints go in as suggestions, not constraints; random debug prints mean it lacks the
   right observation tool, so stop it and have it build one. It drafts, you write to the Vault. It tests only the
   files it touched, with at most 2 processes. It reports once, at the end, in two lists: *verified* (each external
   fact it checked from the real thing, and how) and *presumed* (each one it did not check). A presumed fact the
   result rests on comes first.
6. **Accept on evidence,** not on the worker's word: check results, the diff, commit signatures. A closed task names
   what proves it worked. Read the result once, at delivery and before the work leaves (release, send, merge); read
   midway only for a red check, a blocker, or a stop point agreed before irreversible work or personal data.
7. **Batches** with no tools (translate, extract, classify, sweep logs) go to a cheap direct API
   (`03-INFRA/batch-vs-go-routing.md`). Ask before an expensive crawl or a long run.
8. **A bigger model** only after a cheaper one failed on judgment, or for a high-impact or irreversible decision.
9. **Local models** serve offline, private or tiny mechanical work. Run `nexgen local status` first
   (`docs/local-models.md`, `03-INFRA/agent-universal-layer/instructions/LOCAL-WORKER.md`).
10. **End-of-work cleanup,** without being asked: `nexgen orca clean`, then `--apply`; say what stayed and why, and
    save to the Vault what stays true. Finished workspaces are Orca's Workspace Cleanup: `nexgen doctor` says if a rule is off.

Routing detail: `03-INFRA/agent-orchestration-protocol.md`, `03-INFRA/model-routing-cost-strategy.md`.
