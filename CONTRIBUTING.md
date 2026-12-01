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

### The gate on a real machine: give pytest an empty HOME

The suite is not hermetic with respect to the home directory. A handful of tests read the configuration and the state of the machine they run on: `test_nexgen_update_command.py` (the pin and update cases), `test_nexgen_host_safety.py::test_the_engine_pin_goes_back_with_the_engine`, and `test_nexgen_openclaw_contract_groom.py::test_every_chat_the_groom_lists_can_be_asked_to_compact`. On a development machine with a populated `~/.config/nexgen` they fail; in CI they pass, because the home is empty there. Pointing `HOME` and the XDG config, state and cache directories at a throwaway folder for the pytest step is what makes the gate comparable to CI. Leave `XDG_DATA_HOME` alone: the tests that call the `opencode` CLI find the running service through it, and a throwaway data directory makes every call wait twenty seconds before failing.

```sh
scratch="$(mktemp -d)"
HOME="$scratch" XDG_CONFIG_HOME="$scratch/.config" \
  XDG_STATE_HOME="$scratch/.local/state" XDG_CACHE_HOME="$scratch/.cache" \
  python -m pytest 03-INFRA/agent-universal-layer/tests -q
```

This is a workaround, not the fix: making the tests isolate the home themselves is separate work. Until then, a red gate on those five tests on a real machine is the environment, not the change.

### Where the suite puts its temporary files

On Windows `%TEMP%` is `C:\Users\<you>\AppData\Local\Temp`, inside your home, and OpenClaw's gateway watches the home
with one recursive handle: the thousands of files a suite creates and deletes there are an event storm it cannot fold.
`tests/conftest.py` therefore sets `PYTEST_DEBUG_TEMPROOT` before the first `tmp_path` exists, and pytest keeps its
numbered trees in `%SystemDrive%\Temp\nexgen-<user>`, or in `%PUBLIC%\nexgen-<user>` when that one cannot be written.
Set `NEXGEN_SCRATCH_ROOT` to choose the folder yourself; a `PYTEST_DEBUG_TEMPROOT` already set by the caller is never
overruled, which is what a CI job pointing at a fast disk relies on. pytest rotates the last three numbered trees and
deletes the rest. On Linux the system temporary directory is already outside the home and nothing changes.

### Finding the right module

| Behavior | Owner | Closest tests in `03-INFRA/agent-universal-layer/tests/` |
| --- | --- | --- |
| Atomic writes, backups, private artifacts | `nexgen_core/files.py` | `test_nexgen_foundations.py`, `test_nexgen_quality_regressions.py` |
| Third-party pin updates and rollback | `nexgen_core/thirdparty_bump.py` | `test_nexgen_bump.py`, `test_nexgen_bump_file_contract.py` |
| Sync phase ordering and failure status | `nexgen_core/guard.py` | `test_nexgen_phase3.py`, `test_nexgen_quality_regressions.py` |
| Skill fetch, replacement and pins | `nexgen_core/skill_sources.py` | `test_nexgen_skill_fetch.py`, `test_nexgen_skill_versions.py`, `test_nexgen_lazy_skills.py`, `test_nexgen_quality_regressions.py` |
| Skill catalog page (`~/.agents/skills/INDEX.md`) | `nexgen_core/skill_index.py` | `test_nexgen_skill_deps.py`, `test_nexgen_openclaw_sync_skills.py` |
| OpenClaw's unattended jobs and its configuration watcher | `nexgen_core/openclaw/background.py`, `nexgen_core/openclaw/observation.py` | `test_nexgen_openclaw_background.py`, `test_nexgen_openclaw_observation.py` |
| Where a process puts its scratch files | `nexgen_core/scratch.py`; callers are `tests/conftest.py` and `nexgen_local/supervision_pytest.py` | `test_nexgen_pytest_scratch_root.py` |
| Host locking | `nexgen_core/lock.py` | `test_nexgen_lock.py` |
| Source checkout version fallback | `nexgen_local/version.py` | `test_nexgen_command_surface.py` |
| Local CLI dispatch and shared config/LLM adapters | `nexgen_local/cli.py`, `nexgen_local/cmds/base.py`; domain commands in `cmds/` | `test_nexgen_command_surface.py`, `test_nexgen_local_help_surface.py`, `test_nexgen_cmdsservicesplit_pinning.py` |
| OAuth token persistence and refresh payloads | `nexgen_local/connectors/token_store.py`; provider requests in `auth.py` and `outlook.py` | `test_nexgen_stabilization_contracts.py`, `test_nexgen_smallfamsplit_pinning.py` |
| Update cache, skill notices, prompts and shell/boot hooks | `nexgen_core/tools/notifier_state.py`, `notifier_skills.py`, `notifier_prompt.py`, `notifier_boot.py` | `test_nexgen_update_notifier.py`, `test_nexgen_stabilization_contracts.py` |
| Source paths, text sanitization, search terms | `nexgen_local/source_selection.py` | `test_nexgen_local.py` |
| Tool outcomes and audit receipts | `nexgen_local/tools.py` | `test_nexgen_tool_outcomes.py`, `test_nexgen_toolssplit_pinning.py` |
| Response claims and successful read receipts | `nexgen_local/evidence.py` | `test_nexgen_local.py`, `test_nexgen_quality_regressions.py` |
| Routing and answer pipeline, claim check | `nexgen_local/engine.py` | `test_nexgen_local.py`, `test_nexgen_local_tiers.py` |
| Model requests and deadlines | `nexgen_local/llm.py` | `test_nexgen_llm_deadlines.py` |
| Proposal ids, exclusive approval and durable attempts | `nexgen_local/proposals.py`; the upload gate in `drive_mcp.py` | `test_nexgen_proposal_execution.py`, `test_nexgen_local_drive_mcp.py`, `test_nexgen_gatefamssplit_pinning.py` |
| Council process lifecycle and relay checkpoints | `03-INFRA/agent-universal-layer/council/` | `test_nexgen_council_*.py` |
| Third-party components inside modules (`upstream:` in the module catalog) | `nexgen_core/modules.py` (the declaration), `nexgen_core/depwatch.py` (reading the pin, asking upstream) | `test_nexgen_module_upstream.py`, `test_nexgen_depwatch_abandoned.py`, `test_nexgen_playwright_pin.py` |
| Council seat flags against the installed vendor CLIs (`nexgen council contract`) | `council/cli_contract.py`; the flags come from `_build_seat_command` in `council/seat_process.py` | `test_nexgen_council_cli_contract.py` |
| Owned subprocess cleanup and Windows launch adapters | `nexgen_core/processes.py` | `test_nexgen_council_process_integration.py`, `test_nexgen_mcp_transport.py`, `test_vault_groom.py` |
| Vault publication and selected files | `nexgen_core/git_ops.py` | `test_nexgen_scoped_publish.py` |
| Standalone Vault MCP indexing and note publication | `deploy/vault-mcp/src/vault_mcp_server/vault.py` | `test_deploy_vault_mcp.py` |
| OCR path gates and bounded image reads | `deploy/ocr/mcp/vault_ocr_mcp.py` | `test_deploy_ocr_mcp.py` |
| MCP mount policy and private connector preservation | `nexgen_core/renderer.py`; dialect writers in `mcp_render/` | `test_nexgen_mcp_preservation.py`, `test_nexgen_phase2.py`, `test_nexgen_lazy_mcp.py` |
| Lazy MCP deadlines, framing and reply correlation, concurrency, child environment, read/write split | `03-INFRA/agent-universal-layer/mcp/lazy-mcp.py` (see [lazy-mcp.md](docs/lazy-mcp.md)) | `test_nexgen_mcp_transport.py`, `test_nexgen_lazy_mcp.py`, `test_nexgen_lazy_mcp_serving.py` |
| Released engine update and mechanical pin | `nexgen_core/updater.py` | `test_nexgen_update_command.py` |
| Installed MCP servers and skills: provenance, pins, upstream state (`nexgen info`) | `nexgen_core/extensions.py`; the sections in `nexgen_core/tools/info.py` (see [whats-installed.md](docs/whats-installed.md)) | `test_nexgen_extensions.py` |
| OpenCode guardrail: plugin directory, V2 hooks, legacy cleanup | `agent-universal-layer/hooks/opencode-guardrail-plugin.mjs`, `nexgen-guardrail-core.mjs`; `nexgen_core/runtimes/opencode.py` | `test_nexgen_guardrail_adapters.py`, `test_runtimes.py`, `test_nexgen_opencode_live.py` (real binary, skipped without one) |
| Skills the engine ships, kept as frozen Vault copies (`skills adopt`, `skills.engine_copies`) | `nexgen_core/skill_adopt.py`; `check_skill_engine_copies` in `nexgen_core/checks/skill_checks.py` | `test_nexgen_skill_adopt.py` |
| Where a server's credential comes from (process, `environment.d`, secrets deposit) | `_declared_value` in `agent-universal-layer/mcp/lazy-mcp.py`; `nexgen_core/deposit_env.py` | `test_nexgen_mcp_credentials.py`, `test_nexgen_mcp_trim.py` |
| Raising third-party pins, trying each MCP server before keeping the change | `nexgen_core/thirdparty_bump.py`; `verify_servers` in `nexgen_core/mcp_check.py` | `test_nexgen_bump.py`, `test_nexgen_mcp_check.py` |
| Contributor lanes | `nexgen_core/lanes.py` | `test_nexgen_lanes.py` |
| Size alarm (split queue), shell and PowerShell gate, test integrity, per-commit test proofs; optional review brief and owner's decision | `nexgen_core/discipline/` (`python 03-INFRA/scripts/discipline.py`) | `test_nexgen_discipline_*.py` |

Check the actual filenames before selecting a test. Graph modules drive the existing decision functions; they do not
hold a second implementation. Import helpers from their owner. `engine.py` keeps compatibility exports for older
callers, but new consumers use the owning module.

Internal retrieval uses `ToolRegistry.call_result`: `status` declares `ok`, `empty` or `error`, `usable` determines
whether to consume the result, and `text` holds the content. Never infer an outcome from parentheses or message
wording. Tool implementations, including test doubles, record empty results and errors explicitly. Audit must succeed
before a receipt enters the registry. Serialize receipts with `ToolCall.receipt()` so research checkpoints keep their
status when resumed. Text-only methods remain available for CLI and MCP callers; refusal-text interpretation is limited
to older checkpoints without status.

Pin updates use `nexgen_core/files.py` rather than a second atomic writer. Council artifacts and recovery snapshots use
the same owner; `backup_file` accepts an already-read text snapshot without generating a second filename policy. MCP
dialects share `McpRenderer.unmounted_server_names` for mount decisions. Skill fetch and placement share
`github_skill_source` for repository boundaries. Skill version records must be readable maps of names to version
strings. An invalid record is preserved and reported by doctor. A failed pin write fails the sync; changed bytes alone
cannot certify a completed update. The record's own host lock serializes its read and write, preserving pins from
concurrent writers without nesting the global sync lock.

Council, lazy MCP and Vault grooming share `nexgen_core/processes.py` for terminating owned subprocess trees. Pass only
a process group created by the caller. Lazy MCP applies manifest startup and tool deadlines to RPC I/O, including pipe
writes, and limits received bytes to 8 MiB per exchange. Provisioning has its own deadlines. A helper process the
gateway can reach declares its stdin (`DEVNULL`), because the gateway's own stdin is the protocol stream, and
`test_nexgen_subprocess_stdin_contract.py` fails a launch that omits it. A timed-out tool call has an unknown outcome
and is never automatically retried. Only matching JSON-RPC responses complete a request; notifications and replies to
other requests do not.

Council captures at most 8 MiB across stdout and stderr per invocation and reads at most 8 MiB from the authoritative
result file. Overflow wakes the watchdog even when stdout is silent. `output_limit` and `invalid_output` are terminal
failures and must not trigger automatic retries or a fallback seat. Engine updater commands use the same process owner,
with a 120-second Git budget and a 600-second command budget. Failures after mutation begins retain the previous commit
and the manual recovery instructions. Do not infer a rollback from a failed command; verify the actual ref before
describing the outcome.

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

Council relay execution and cleanup share `session.session_run_lock`, held through removal. Its lock file lives outside
the deletable session tree and is never removed. Older in-tree locks are also honored. Windows may preserve an older
session when its open legacy lock prevents removal.

`cmds/base.py` owns the local CLI configuration and model adapter, including the compatibility boundary for older
callers that patch `cli._config` or `cli._llm`. Domain commands import those helpers directly. `update_notifier.py`
keeps the command entry points; cache, skill notices, prompts and boot hooks each have their own owner. Shell hook
templates live only in `notifier_boot.py`. Google and Outlook share token publication and refresh-payload merging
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
- **Do not hand-edit generated files.** `render.py`, `agent_sync.py` and `skills-sync.py` generate per-CLI configuration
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
