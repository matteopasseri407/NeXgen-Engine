---
tags:
  - infra
  - vault
  - hygiene
  - agent-layer
status: active
type: runbook
last_reviewed: 2026-12-07
archive_root: 99-ARCHIVE
---

# Vault grooming playbook: the gardener's run

The procedure the Vault gardener follows. The command is `nexgen vault groom`; it feeds this file to a runner (Claude
Code by default; `GROOM_RUNNER=codex|agy` and `GROOM_MODEL` change it). Swapping the runner never changes this file.

**Role.** The gardener tends the *content*: it reads the notes with a whole-Vault view and prunes them. It does not watch
the infrastructure; that is the doctor's job.

**Governing rule** ("Keep the garden" in `vault-write-rules`). Grooming is semantic judgment, not a threshold sweep:
size and age are never the verdict. Every action is conservative and reversible: compress, merge or archive, never
delete; in doubt, archive; every change is a git commit the person can revert.

## The run, step by step

1. **Orient cheaply.** Read `99-INDEX/note-index.md` for the shape and `99-INDEX/vault-cleanup-backlog.md` for the
   decisions already made: do not reopen a closed call. Run the heat-map
   `python3 03-INFRA/scripts/vault-lifecycle-audit.py --today <DATE>` and treat its output as a list of suspects to
   open, never as a verdict or a deletion list.
2. **Find the real candidates.** Use `semantic_search` to surface overlaps and near-duplicates that thresholds cannot
   see, cross the hits with the heat-map, and pick **one tranche** for this run: one coherent cluster. Never sweep the
   whole Vault in one run.
3. **Judge each candidate semantically.** Superseded by a newer note? Contradicted? Overlapping another (merge)? A
   brick of debug diary (compress to the outcome)? A finished plan with dead TODOs (collapse)? Orphaned or broken
   links? A 400-line runbook can be perfect, a six-month-old decision can be settled truth, a note from yesterday can
   already be dead. Judge value, not size.
4. **Act, from safest to riskiest.**
   - **Compress** in place per `knowledge-vault-hygiene` (keep the operative facts: commands, endpoints, paths,
     decisions).
   - **Merge** duplicates into one canonical home and leave a link from any surviving pointer.
   - **Archive** heavy history to `99-ARCHIVE/<NAME>-archive-<DATE>.md` with `status: archive` and `type: archive`, and
     link it from the slimmed note. `archive_root` in this file's frontmatter names the archive the audit knows; a note
     archived anywhere else counts as out of scope.
   - **Fix** frontmatter and status to match reality.
   - **Delete only** cache, test files, temporary exports, or a duplicate already fully absorbed. Never a real note.
5. **Keep coherence.** Update `99-INDEX/note-index.md`, repair the links you touched, and record the tranche in
   `99-INDEX/vault-cleanup-backlog.md` (what you decided and why: that memory stops the next run redoing it).
6. **Commit, never push.** Atomic commits per tranche, in the throwaway clone the command made for you (no `origin`
   remote, so a push has nowhere to go). Do not append your own summary line: once you return,
   `03-INFRA/scripts/vault_groom_audit.py` audits the clone (clean tree, linear history, every approved target touched
   and nothing unplanned) and only then promotes the exact commit into the real Vault and records it from the git
   history. **Before you finish, re-read the approved tranche row by row and end with an explicit DONE / NOT DONE
   checklist covering every actioned row**; the audit checks it mechanically. If anything is dirty, or the real Vault
   moved while you ran, nothing you did reaches it and the clone is kept, marked quarantined, for a person to inspect.

**Writing convention.** When you describe a wikilink in prose, write the word, never a bare double-bracket example,
not even inside backticks: the Vault map does not strip code spans, so an example becomes a permanent phantom broken
link in every install's doctor.

## Budget

One tranche per run. If the heat-map is huge, do the highest-signal cluster and leave the rest for the next run: steady
grooming, not a big-bang pass. Reading is cheap (index, semantic search, targeted opens); do not read notes you will
not act on.

## Hard guardrails

- Never touch `99-SECRETS/**`, never read decrypted secrets, never commit a token, key or password, even while
  compressing a note that mentions one: strip it, do not move it.
- Never hand-edit `AGENTS.md`, generated configs or anything under `agent-universal-layer/`: the gardener grooms
  knowledge notes, not the agent layer.
- Never delete a real note: archive it.
- If a write fails on `expected_hash`, re-read and re-apply only your delta.
- In doubt whether something is superseded, leave it and note it in the backlog. A missed prune costs nothing; a wrong
  delete costs trust.

## How it is run

- **On demand, by a person or on their behalf.** `nexgen vault groom` (same as `nexgen vault groom preview`) is always
  read-only: it proposes one tranche and stops. `nexgen vault groom apply` is the guarded flow: it proposes, prints the
  tranche in full and waits for a typed `yes`; anything else aborts with zero changes. Only then does it run the write
  pass, and it hands that pass the exact approved text with its hash. A "yes" relayed on the person's behalf is valid
  only for the exact tranche shown in that turn. `--dry-run`, `--yes` and `--json` exist for a bot. A preview is saved
  with an id and the Vault commit it was computed on; `apply --yes` (`--proposal <id>`) runs exactly that saved text,
  with no second proposal, and refuses once the Vault has moved.
- **The temp-clone gate is the only route to the real Vault.** The command records the Vault's HEAD as `BASE`, clones it
  into the state directory (`GROOM_STATE_DIR`, default `~/.local/state/vault-groom/`), removes the clone's `origin`
  and runs the write pass there. The audit then checks the clone against `BASE`; if the Vault moved meanwhile the run
  is stale and promotes nothing. Only a clean audit fast-forwards the real Vault onto the audited commit, appends the
  structured backlog record and, unless `GROOM_NOPUSH=1`, publishes. Any failure leaves the real Vault untouched.
- **Schedule.** The pass itself never starts alone: two machines grooming one shared Vault would collide on git, and an
  unattended writer is the risk to avoid. The fortnightly rhythm is the `automations` role's proposed "Vault grooming
  round", which runs the read-only preview and tells the person (`team/roles/automations.yaml`). An optional n8n
  reminder template is in `03-INFRA/deploy/n8n/workflows/`.
- Related: `knowledge-vault-hygiene`, `vault-write-rules`, `vault-groom`.
