---
name: nexgen-orchestrate
description: Use before launching a worker, bot or automation, before choosing a model, when a task needs more than a few reads, or for a repetitive batch. Sends work to the cheapest lane that fits and keeps frontier tokens for judgment.
---

# Orchestrate and spend wisely

Goal: the most verified, good work per scarce frontier token. Never ship mediocre work to save tokens, and never burn
frontier quota on what a command, a test, a script or a cheaper worker can do safely.

1. **Cheapest tool first.** `rg`, bounded reads (`head`, `tail`, line ranges), targeted queries and deterministic
   commands before model reasoning. Search first, then read narrowly; never open whole trees "to be thorough".
2. **Match the task to the model, not "start cheap and fail up".** Design and hard debugging go to a frontier model;
   component writing to a mid-tier one; bulk, mechanical or sorting work to the cheapest. The person's model team is
   in `99-INDEX/USER-PROFILE.md`; use only models they actually have. Routing plan and evidence:
   `03-INFRA/agent-orchestration-protocol.md`, `03-INFRA/model-routing-cost-strategy.md`.
3. **Delegate with a brief.** A worker gets one bounded task, the exact context it needs and the output you want
   (`03-INFRA/agent-universal-layer/templates/cheap-model-handoff.md`). It does not write to the Vault: it drafts, you
   apply. Read its result before you trust it, and delete a temporary handoff note once its result is saved.
4. **Batches.** A repetitive, high-volume job with no tools (translating, extracting or classifying many items,
   sweeping many files or logs) is offloaded to a cheap direct API, not run in the interactive session
   (`03-INFRA/batch-vs-go-routing.md`).
5. **Ask before an expensive operation:** many web fetches, a large crawl, a long run.
6. **A bigger model** only when a cheaper one failed on judgment, or the decision is high-impact or irreversible.
7. **Local models** are a fallback, not the normal lane: offline, private or NDA work, tiny mechanical transforms.
   Check `nexgen local status` first and never load a large model while the machine is busy. The worker's own
   adapter is `03-INFRA/agent-universal-layer/instructions/LOCAL-WORKER.md`; `docs/local-models.md` has the setup.
