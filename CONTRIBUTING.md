# Contributing

🇮🇹 [Italiano](CONTRIBUTING.it.md)

This is a solo-maintainer project. Contributions are welcome, so set expectations accordingly: review can take a while,
and not every pull request fits the project's scope even when it is well built (see "Design boundaries" and "Scope and
limitations" in [README.md](README.md)).

## Before you write code

For an external contribution bigger than a small fix, open an issue describing the problem and your proposed approach.
That saves you from building something that does not fit the project's direction. For a small, obvious fix such as a
typo, a broken link or a clear bug with a one-line fix, a pull request alone is fine.

For AI-assisted maintainer work, start with [AGENTS.md](AGENTS.md), then the owner table below. An authorized
maintenance task uses `developer` and an isolated worktree; it does not need a new issue or a per-fix branch. Read the
affected callers and tests before editing. Change the owner, keep compatibility at the existing boundary, and integrate
after verification.

## Dev setup

Use Python 3.11 or newer and install the development dependencies:

```sh
python -m venv .venv
# Activate .venv using your shell's activation command.
python -m pip install -e '.[dev]'
python 03-INFRA/scripts/check_engine.py
```

The last command runs the committed Ruff baseline gate, the discipline size and shell gate (an oversized file or
function may exist but never grow) and the full pytest suite. It stops on the first failing gate and never invokes sync
or release. For a bounded change, pass the relevant test file first and run the full command before integration. Fix
new lint findings rather than regenerating the baseline.

The gate before a push runs the tests of each unpublished `fix` commit, two commits at a time, and prints a line as each
one is settled. A green proof is remembered outside the repository, so the next push does not run it again. Set
`NEXGEN_GATE_JOBS` to change the number of commits judged together, and `NEXGEN_GATE_MEMORY=0` to run every proof again.
On Windows, prefer a Python that is not from the Microsoft Store: Windows can close all of the Store Python's processes at
once, and `check_engine.py` and `discipline init` warn about it.

Before any proof, the gate runs the leak scan CI runs on every unpublished commit, merges included. A value that a
later commit removes is still refused, so remake the commit that added it. It needs `gitleaks` and refuses without it.

### Sharing the computer

`check_engine.py` runs below normal priority, and so do ruff, the gate, pytest and their children;
`NEXGEN_LOW_PRIORITY=0` keeps it normal. Every pytest run, typed by hand too, takes one of 2 seats on this computer
(`NEXGEN_TEST_SLOTS`, 0 for no limit) and says when it is waiting for one; if the lock files cannot be created, or none
frees up within an hour, it runs anyway. Both are off in CI. The gate takes the seat itself before each proof run, so the
wait does not count in the run's 10 minutes; if no seat frees up in an hour it refuses and says the computer was busy.

### Where the suite puts its temporary files

On Windows `%TEMP%` is `C:\Users\<you>\AppData\Local\Temp`, inside your home, and anything that watches the home with one
recursive handle sees the thousands of files a suite creates and deletes there as an event storm it cannot fold.
`tests/conftest.py` therefore sets `PYTEST_DEBUG_TEMPROOT` before the first `tmp_path` exists, and pytest keeps its
numbered trees in `%SystemDrive%\Temp\nexgen-<user>`, or in `%PUBLIC%\nexgen-<user>` when that one cannot be written.
Set `NEXGEN_SCRATCH_ROOT` to choose the folder yourself; a `PYTEST_DEBUG_TEMPROOT` already set by the caller is never
overruled, which is what a CI job pointing at a fast disk relies on. pytest rotates the last three numbered trees and
deletes the rest. On Linux the system temporary directory is already outside the home and nothing changes.

### Finding the right module

| Behavior | Owner | Closest tests in `03-INFRA/agent-universal-layer/tests/` |
| --- | --- | --- |
| Atomic writes, backups, private artifacts | `nexgen_core/files.py` | `test_nexgen_foundations.py`, `test_nexgen_quality_regressions.py` |
| Third-party updates (`nexgen skills update`, `nexgen mcp update`): what moves, what waits, approval, undo, rollback | `nexgen_core/thirdparty_update.py`; approval in `thirdparty_approve.py`, rollback in `thirdparty_snapshot.py`, undo in `thirdparty_undo.py` | `test_nexgen_tpupdate*.py` |
| Raising one pin and the guardian that judges it | `nexgen_core/thirdparty_bump.py`, `thirdparty_guard.py` | `test_nexgen_bump.py`, `test_nexgen_bump_file_contract.py` |
| Sync phase ordering and failure status | `nexgen_core/guard.py` | `test_nexgen_phase3.py`, `test_nexgen_quality_regressions.py` |
| Skill fetch, replacement and pins | `nexgen_core/skill_sources.py` | `test_nexgen_skill_fetch.py`, `test_nexgen_skill_versions.py`, `test_nexgen_lazy_skills.py`, `test_nexgen_quality_regressions.py` |
| Skill catalog page (`~/.agents/skills/INDEX.md`) | `nexgen_core/skill_index.py` | `test_nexgen_skill_deps.py` |
| Where a process puts its scratch files | `nexgen_core/scratch.py`; caller is `tests/conftest.py` | `test_nexgen_pytest_scratch_root.py` |
| Host locking | `nexgen_core/lock.py` | `test_nexgen_lock.py` |
| Seats for heavy test runs, low priority | `nexgen_core/heavy_slots.py`, `nexgen_core/processes.py` | `test_nexgen_heavy_slots.py`, `test_nexgen_low_priority.py` |
| Removing finished Orca workspaces | `nexgen_core/orca_clean.py`; Orca reads in `orca_workspaces.py`; processes using a folder in `folder_users.py` | `test_nexgen_orca_clean.py`, `test_nexgen_folder_users.py` |
| Source checkout version fallback | `nexgen_local/version.py` | `test_nexgen_command_surface.py` |
| Local CLI dispatch and lane configuration | `nexgen_local/cli.py`, `nexgen_local/cmds/base.py`, `nexgen_local/config.py`; commands in `cmds/` | `test_nexgen_command_surface.py`, `test_nexgen_local_help_surface.py` |
| Local models: declaration, engines, one-at-a-time lock, memory | `nexgen_local/models_config.py`, `llama_cpp.py`, `strata_engine.py`, `unsloth_engine.py`, `own_config.py` (settings read from Strata and Unsloth), `model_slot.py`, `video_memory.py`; providers in `nexgen_core/mcp_render/local_providers.py`, bots in `nexgen_core/local_bots.py`, the chat adapter's pin in `nexgen_core/local_chat.py` | `test_nexgen_local_*.py` |
| OAuth token persistence and refresh payloads | `nexgen_local/connectors/token_store.py`; provider requests in `auth.py` and `drive.py` | `test_nexgen_stabilization_contracts.py`, `test_nexgen_google_client.py` |
| Proposal ids, exclusive approval and durable attempts | `nexgen_local/proposals.py`; the upload gate in `drive_mcp.py` | `test_nexgen_proposal_execution.py`, `test_nexgen_local_drive_mcp.py`, `test_nexgen_gatefamssplit_pinning.py` |
| Third-party components inside modules (`upstream:` in the module catalog) | `nexgen_core/modules.py` (the declaration), `nexgen_core/depwatch.py` (reading the pin, asking upstream) | `test_nexgen_module_upstream.py`, `test_nexgen_depwatch_abandoned.py`, `test_nexgen_playwright_pin.py` |
| Owned subprocess cleanup and Windows launch adapters | `nexgen_core/processes.py` | `test_nexgen_mcp_transport.py`, `test_vault_groom.py` |
| Vault publication and selected files | `nexgen_core/git_ops_publish.py` (`git_ops.py` re-exports it) | `test_nexgen_scoped_publish.py` |
| Standalone Vault MCP indexing and note publication | `deploy/vault-mcp/src/vault_mcp_server/vault.py` | `test_deploy_vault_mcp.py` |
| OCR path gates and bounded image reads | `deploy/ocr/mcp/vault_ocr_mcp.py` | `test_deploy_ocr_mcp.py` |
| MCP mount policy and private connector preservation | `nexgen_core/renderer.py`; dialect writers in `mcp_render/` | `test_nexgen_mcp_preservation.py`, `test_nexgen_phase2.py`, `test_nexgen_lazy_mcp.py` |
| Lazy MCP deadlines, framing and reply correlation, concurrency, child environment, read/write split | `03-INFRA/agent-universal-layer/mcp/lazy-mcp.py` (see [lazy-mcp.md](docs/lazy-mcp.md)) | `test_nexgen_mcp_transport.py`, `test_nexgen_lazy_mcp.py`, `test_nexgen_lazy_mcp_serving.py` |
| Released engine update and mechanical pin | `nexgen_core/updater.py`; the numbered steps and their limits in `updater_steps.py`, the one-at-a-time lock and the repair of a cut-off update in `updater_lock.py` | `test_nexgen_update_command.py`, `test_nexgen_update_json.py`, `test_nexgen_update_lock.py`, `test_nexgen_update_interrupted.py` |
| Installed MCP servers and skills: provenance, pins, upstream state (`nexgen info`) | `nexgen_core/extensions.py`; the sections in `nexgen_core/tools/info.py` (see [what-gets-written.md](docs/what-gets-written.md#what-is-installed-and-who-owns-it)) | `test_nexgen_extensions.py` |
| OpenCode guardrail: plugin directory, V2 hooks, legacy cleanup | `agent-universal-layer/hooks/opencode-guardrail-plugin.mjs`, `nexgen-guardrail-core.mjs`; `nexgen_core/runtimes/opencode.py` | `test_nexgen_guardrail_adapters.py`, `test_runtimes.py`, `test_nexgen_opencode_live.py` (real binary, skipped without one) |
| Skills the engine ships, kept as frozen Vault copies (`nexgen skill adopt`, `skills.engine_copies`) | `nexgen_core/skill_adopt.py`; `check_skill_engine_copies` in `nexgen_core/checks/skill_checks.py` | `test_nexgen_skill_adopt.py` |
| Where a server's credential comes from (process, `environment.d`, secrets deposit) | `_declared_value` in `agent-universal-layer/mcp/lazy-mcp.py`; `nexgen_core/deposit_env.py` | `test_nexgen_mcp_credentials.py`, `test_nexgen_mcp_trim.py` |
| Trying each MCP server before keeping a pin change | `verify_servers` in `nexgen_core/mcp_check.py`, called by `thirdparty_update.py` | `test_nexgen_tpupdate.py`, `test_nexgen_mcp_check.py` |
| Contributor lanes | `nexgen_core/lanes.py` | `test_nexgen_lanes.py` |
| Size alarm (split queue), shell and PowerShell gate, test integrity, per-commit test proofs | `nexgen_core/discipline/` (`python 03-INFRA/scripts/discipline.py`) | `test_nexgen_discipline_*.py` |

Check the actual filenames before selecting a test. Graph modules drive the existing decision functions; they do not
hold a second implementation. Import helpers from their owner.

Pin updates use `nexgen_core/files.py` rather than a second atomic writer. Recovery snapshots use
the same owner; `backup_file` accepts an already-read text snapshot without generating a second filename policy. MCP
dialects share `McpRenderer.unmounted_server_names` for mount decisions. Skill fetch and placement share
`github_skill_source` for repository boundaries. Skill version records must be readable maps of names to version
strings. An invalid record is preserved and reported by doctor. A failed pin write fails the sync; changed bytes alone
cannot certify a completed update. The record's own host lock serializes its read and write, preserving pins from
concurrent writers without nesting the global sync lock.

Lazy MCP and Vault grooming share `nexgen_core/processes.py` for terminating owned subprocess trees. Pass only
a process group created by the caller. Lazy MCP applies manifest startup and tool deadlines to RPC I/O, including pipe
writes, and limits received bytes to 8 MiB per exchange. Provisioning has its own deadlines. A helper process the
gateway can reach declares its stdin (`DEVNULL`), because the gateway's own stdin is the protocol stream, and
`test_nexgen_subprocess_stdin_contract.py` fails a launch that omits it. A timed-out tool call has an unknown outcome
and is never automatically retried. Only matching JSON-RPC responses complete a request; notifications and replies to
other requests do not.

Engine updater commands use the same process owner, with a 120-second Git budget and a 600-second command budget, and each numbered step of an update has its own limit (`updater_steps.py`). No updater command waits for a keyboard: a child gets `stdin=DEVNULL`, and a question without a terminal is refused with the line to type.
Failures after mutation begins retain the previous commit and the manual recovery instructions. Do not infer a rollback
from a failed command; verify the actual ref before describing the outcome.

Router JSON field types are validated before paths or keywords are used; malformed forms use deterministic routing
without another model request. The upload gate holds `proposals.proposal_lock` before loading the artifact through
final storage. A refusal to acquire the lock releases any earlier acquisition without consuming the proposal. After
validation and the intent receipt, `record_attempt` persists `attempted_at` before calling the provider. A prior
attempt with no saved completion is uncertain and cannot be replayed, including after an exception or interruption.
Check its real outcome before preparing a new proposal, and never clear the attempt field to retry. `applied_at`
remains evidence of a returned and saved completion; an attempt alone must not be described as success or as ready for
approval. Older artifacts omit `attempted_at` and load with its empty default. Proposal ids belong to `proposals.py`,
which `drive_mcp.py` imports for ids, hashes and attempt records. Drive proposal creation and updates use the private
atomic writer. The older `sending_at` marker is read as `attempted_at`, including in lists. Upload metadata is bound at
staging with a versioned fingerprint. Missing fingerprints require a fresh proposal; old unambiguous fingerprints
remain readable. Fingerprints detect changed fields; they are not signatures against a writer controlling the whole
JSON. The artifact id must match the locked filename before loading the gate, and changing an id must never redirect
the durable attempt into a different file.


`cmds/base.py` owns the local CLI configuration and model adapter, including the compatibility boundary for older
callers that patch `cli._config` or `cli._llm`. Domain commands import those helpers directly. Google and Outlook share token publication and refresh-payload merging
through `token_store.py`, while each provider keeps its endpoint and scopes. Failure diagnostics around credentials and
manifests log the operation and the exception type; raw exception messages can include token URLs or configuration
contents, so keep those payloads out of logs.

For a bug, first add a test that fails for the reported behaviour. Check the failure path as well as success: a failed
write must preserve the old bytes, a failed replacement must restore the active source, and an operational model error
must not cause an unrequested retry. Re-run the relevant tests after the fix, inspect the diff, then run the complete
gate before merging. Record any untested platform or live provider; a synthetic endpoint proves the driver's behaviour,
not a provider's production availability.

### Working beside an installed engine

Follow the developer and main contract in [AGENTS.md](AGENTS.md). If another session uses the same checkout, create a
separate Git worktree; switching branches in a shared directory does not isolate the two sessions' files.

Prefer the regression suite's synthetic fixtures for runtime changes. Tests redirect the affected paths and disable
host mutations. The shared fixture removes inherited config and state overrides, and override tests supply temporary
locations explicitly. A manual sync is a live write operation unless you deliberately isolate it: `NEXGEN_HOME` changes
the default home, but `CODEX_HOME`, `XDG_CONFIG_HOME`, `AGENT_STATE_DIR` and `AGENT_VAULT_DATA` can still select
explicit locations. Use disposable locations for all of them and set `NEXGEN_DISABLE_HOST_MUTATIONS=1` before a manual
experiment. Never point a development sync at an installed configuration to see what happens.

### Before tagging a release

```sh
python3 03-INFRA/scripts/nexgen_core/release.py preflight
```

It checks the things that have each been forgotten at least once: that `VERSION` is a real version and newer than the
newest tag, that the launchers the previous release's symlinks point at match the table that generates them, that no
private maintainer tooling reached the public tree, and that the lint gate passes rather than having been regenerated.

`nexgen release ship` runs this preflight itself, so a maintainer needs it on its own only to check a release before
starting one.

## What CI checks on every PR

All of these run automatically (`.github/workflows/ci.yml`) and must pass:

- Python, YAML and shell syntax checks, plus `install.sh --check`
- A leak scan over every commit the PR adds (secrets, hardcoded personal paths; see [SECURITY.md](SECURITY.md))
- `ruff` against a committed baseline (`03-INFRA/ruff-baseline.json`), failing only on a new finding or an existing one
  getting worse, not on pre-existing debt
- `shellcheck` on every `.sh` file
- `pip-audit` on every `requirements*.txt`
- `docker compose config` validation for every deploy stack
- `PSScriptAnalyzer` static analysis on every `.ps1` file
- A live smoke test of the bundled `vault-mcp` server: build, run, real MCP write path, commit verification
- The full pytest regression suite, on both `ubuntu-latest` and `windows-latest`

A pull request with red CI will not be merged. If a check fails and you believe it is wrong, a false positive in the
leak scan for instance, say so in the pull request instead of working around the gate.

## Scope guardrails worth knowing before you start

- **Notes and infrastructure have separate write paths.** If your change touches how the vault is written to, preserve
  the documented write boundary in [README.md](README.md) and test the real MCP commit path.
- **Cross-platform is part of "done".** A runtime change needs the Linux and Windows test gates, or an explicit
  documented limit. Put shared behaviour in Python and keep shell launchers thin. See the "Definition of done
  cross-platform" rule in `03-INFRA/agent-universal-layer/instructions/AGENTS.md`.
- **Do not hand-edit generated files.** `render.py`, `agent_sync.py` and `nexgen skill sync` generate per-CLI configuration
  from canonical manifests. If a generated dialect is wrong, fix the generator, not the output.

## Publishing

Commit development on `developer`, following [AGENTS.md](AGENTS.md), with the release notes under `## [Unreleased]` in
`CHANGELOG.md`. A maintainer publishes from the development checkout with one command:

```sh
nexgen release ship minor --install   # or patch / major / X.Y.Z
```

It opens the pull request from `developer` to `main`, merges it only after the required checks pass, signs the release
tag on the verified merge with that machine's own key (refusing it if installed copies would not accept the signer),
and waits for the release workflow and for `main` to be merged back into `developer`. Both branches are kept. The steps,
and how a stopped run resumes, are in [docs/agent-lanes.md](docs/agent-lanes.md#releasing).

## License

By submitting a pull request, you agree that your contribution may be included in this project under its existing
license ([PolyForm Noncommercial 1.0.0](LICENSE)).
