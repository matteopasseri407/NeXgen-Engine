"""vault-groom: one orchestrated grooming pass over the vault.

`preview` (the default) is read-only and never writes anything. `apply` is
the guarded flow: propose (read-only), show the tranche, require "yes",
(or, for a yes given after an earlier preview, take that saved preview without
proposing again: `proposals.py`) execute inside a throwaway clone with no `origin`, and promote into the
real vault only if the audit (`audit.py`) is clean. The safety rules live
in `gate.py`; this module lines them up in the right order.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from nexgen_core import keyboard
from nexgen_core.files import atomic_write_text
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_engine_root, resolve_vault_data
from nexgen_core.vault import audit, gate, prompts, proposals
from nexgen_core.vault.git_utils import GitCommandError, git
from nexgen_core.vault.runner import Runner, RunnerError, get_runner

PLAYBOOK = "03-INFRA/vault-grooming-playbook.md"
DEFAULT_ARCHIVE_ROOT = "99-ARCHIVE"
KEPT_LOGS = 10  #: a person reads the recent ones; the older ones are removed by the next pass
DEFAULT_RUNNER = "claude"
DEFAULT_MODEL = "claude-sonnet-5"

RETIRED_MODES = {
    "plan": "vault-groom: 'plan' is retired -- use 'preview' (or run with no argument, same thing).",
    "run": "vault-groom: 'run'/'guarded' is retired -- use 'apply'.",
    "guarded": "vault-groom: 'run'/'guarded' is retired -- use 'apply'.",
}

def usage() -> str:
    """Built lazily, never as a module-level constant: the reader's language
    is only known once `t()` actually runs, not at import time."""
    return t(
        "usage: nexgen vault groom [preview|apply]\n"
        "\n"
        "  (default / preview)  read-only: proposes one grooming tranche and stops.\n"
        "                        Never prompts, never writes -- always safe to run.\n"
        "  apply                 the guarded flow: propose (read-only), show you the\n"
        "                        tranche, require a typed 'yes', then execute exactly\n"
        "                        that tranche inside a throwaway clone with no\n"
        "                        remote, and promote it into the real vault only if\n"
        "                        the audit afterward is clean.\n"
        "\n"
        "Environment:\n"
        "  GROOM_RUNNER       claude|codex|agy (default: claude)\n"
        "  GROOM_MODEL        model name passed to the runner (default: claude-sonnet-5)\n"
        "  GROOM_NOPUSH=1     after a clean apply, keep the promoted commits local\n"
        "                     (skip the auto-publish step)\n"
        "  GROOM_LOG          override the preview/propose-pass log path\n"
        "  GROOM_STATE_DIR    where clones and audit records land\n"
        "                     (default: ~/.local/state/vault-groom)\n"
        "  AGENT_VAULT_DATA / KNOWLEDGE_VAULT_PATH   where the vault lives\n"
    )


def resolve_archive_root(vault: Path, playbook_rel: str = PLAYBOOK) -> str:
    """Reads it from the vault playbook (`archive_root: <path>` line)."""
    playbook_path = vault / playbook_rel
    if playbook_path.is_file():
        for line in playbook_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("archive_root:"):
                value = stripped.split(":", 1)[1].strip().strip("'\"")
                if value:
                    return value
    return DEFAULT_ARCHIVE_ROOT


def make_log_path(suffix: str) -> Path:
    """An unpredictable log path (mkstemp, not a timestamp name)."""
    fd, name = tempfile.mkstemp(suffix=f"{suffix}.log", prefix="vault-groom-")
    os.close(fd)
    logs = sorted(Path(name).parent.glob("vault-groom-*.log"), key=os.path.getmtime, reverse=True)
    for old in logs[KEPT_LOGS:]:
        old.unlink(missing_ok=True)
    return Path(name)


def _preview_phase(
    *, vault: Path, runner: Runner, log_path: Path | None, log_suffix: str
) -> tuple[str, Path, int]:
    """Propose a tranche and write the propose log. No prompts, no gates, no output."""
    prompt = prompts.build_propose_prompt(PLAYBOOK, str(vault))
    result = runner.run_readonly(prompt)
    resolved = log_path or make_log_path(log_suffix)
    resolved.write_text(result.text, encoding="utf-8")
    return (result.text, resolved, result.exit_code)


def _validate_apply(plan_record: Path, tranche_hash: str, vault: Path, output, approved_head: str | None) -> int:
    """Verify the confirmed plan and the vault before preparing a clone: 0, or the exit code of the refusal."""
    try:
        gate.verify_hash_unchanged(plan_record, tranche_hash)
        gate.require_clean_tree(vault)
    except (gate.GateError, OSError) as exc:
        # No clone exists yet, so nothing needs to be cleaned up here.
        output(str(exc))
        return 1
    if approved_head is not None and git(vault, "rev-parse", "HEAD").strip() != approved_head:
        output(t("nexgen vault groom: the Vault changed since that preview. Nothing was done: run 'nexgen vault groom' for a new preview."))
        return audit.EXIT_STALE
    return 0


def _write_pass(runner: Runner, clone_dir: Path, plan_record: Path, tranche_hash: str, tranche: str) -> tuple[Path, int]:
    """Execute the approved tranche inside the clone; returns the log of the pass and its exit code."""
    prompt = prompts.build_write_prompt(PLAYBOOK, str(plan_record), tranche_hash, tranche)
    log = make_log_path(".execute")
    result = runner.run_write(prompt, clone_dir)
    log.write_text(result.text, encoding="utf-8")
    return log, result.exit_code


def _apply_phase(
    *,
    vault: Path,
    runner: Runner,
    state_dir: Path,
    timestamp: str,
    tranche: str,
    propose_log: Path,
    engine_scripts: Path | None,
    push_if_clean: bool,
    input_func: Callable[[str], str] = keyboard.ask,
    output: Callable[[str], object] = print,
    approved_head: str | None = None,
) -> tuple[dict | None, int]:
    """Confirm, gate, execute inside the clone, and audit. None record = early abort."""
    plan_record = gate.write_plan_record(state_dir, timestamp, tranche)
    tranche_hash = gate.hash_plan_record(plan_record)

    if not gate.confirm_tranche(tranche, tranche_hash, input_func=input_func, output=output):
        output(t("nexgen vault groom: cancelled, no changes to the vault."))
        return (None, 0)

    refused = _validate_apply(plan_record, tranche_hash, vault, output, approved_head)
    if refused:
        return (None, refused)

    base = git(vault, "rev-parse", "HEAD").strip()
    branch = git(vault, "rev-parse", "--abbrev-ref", "HEAD").strip()

    try:
        clone_dir = gate.prepare_clone(vault, state_dir, timestamp)
    except (subprocess.CalledProcessError, GitCommandError) as exc:
        output(t("nexgen vault groom: could not prepare the temp clone: {error}", error=exc))
        return (None, 1)

    archive_root = resolve_archive_root(vault)
    write_log, write_exit = _write_pass(runner, clone_dir, plan_record, tranche_hash, tranche)

    request = audit.AuditRequest(
        vault=vault,
        clone=clone_dir,
        branch=branch,
        base=base,
        archive_root=archive_root,
        state_dir=state_dir,
        timestamp=timestamp,
        runner=runner.name,
        model=runner.model,
        tranche_sha256=tranche_hash,
        plan_record=plan_record,
        propose_log=propose_log,
        write_log=write_log,
        write_exit_code=write_exit,
        push_if_clean=push_if_clean,
        engine_scripts=engine_scripts,
    )
    record, exit_code = audit.run_audit(request, output=output)
    return (record, exit_code)


def _publish_phase(
    *, state_dir: Path, timestamp: str, record: dict, exit_code: int, output: Callable[[str], object] = print
) -> int:
    """Persist the audit report. Publish itself already ran inside the audit when requested."""
    state_dir.mkdir(parents=True, exist_ok=True)
    record_path = state_dir / f"{timestamp}.json"
    atomic_write_text(record_path, json.dumps(record, indent=2) + "\n")
    output(t("audit record: {record_path}", record_path=record_path))
    return exit_code


def preview(
    *, vault: Path, runner: Runner, log_path: Path | None = None, output: Callable[[str], object] = print
) -> int:
    """The default: proposes a tranche, shows it, writes nothing."""
    tranche, resolved, exit_code = _preview_phase(
        vault=vault, runner=runner, log_path=log_path, log_suffix=".preview"
    )
    output(tranche)
    output("")
    output(t("log: {log_path}", log_path=resolved))
    return exit_code


def apply(
    *,
    vault: Path,
    runner: Runner,
    state_dir: Path,
    timestamp: str,
    engine_scripts: Path | None,
    push_if_clean: bool,
    log_path: Path | None = None,
    input_func: Callable[[str], str] = keyboard.ask,
    output: Callable[[str], object] = print,
) -> int:
    """Proposes, shows, confirms, and only then executes -- inside the clone."""
    tranche, propose_log, propose_exit = _preview_phase(
        vault=vault, runner=runner, log_path=log_path, log_suffix=".propose"
    )

    if propose_exit != 0:
        # A failed propose pass prints its error where the tranche would be:
        # showing that as a proposal and executing it once confirmed would turn
        # a timeout into an approved plan for the write pass.
        output(t("nexgen vault groom: the propose pass failed (exit {code}), nothing to review -- aborting.", code=propose_exit))
        output(t("log: {log_path}", log_path=propose_log))
        return propose_exit

    if not tranche.strip():
        output(t("nexgen vault groom: empty proposal, nothing to review -- aborting."))
        return 1

    record, exit_code = _apply_phase(
        vault=vault,
        runner=runner,
        state_dir=state_dir,
        timestamp=timestamp,
        tranche=tranche,
        propose_log=propose_log,
        engine_scripts=engine_scripts,
        push_if_clean=push_if_clean,
        input_func=input_func,
        output=output,
    )
    if record is None:
        return exit_code

    return _publish_phase(
        state_dir=state_dir, timestamp=timestamp, record=record, exit_code=exit_code, output=output
    )


def apply_saved(
    *,
    vault: Path,
    runner: Runner,
    state_dir: Path,
    timestamp: str,
    engine_scripts: Path | None,
    push_if_clean: bool,
    saved: proposals.Proposal,
    input_func: Callable[[str], str] = keyboard.ask,
    output: Callable[[str], object] = print,
) -> int:
    """Executes a preview already shown, as saved: no second propose pass."""
    record, exit_code = _apply_phase(
        vault=vault,
        runner=runner,
        state_dir=state_dir,
        timestamp=timestamp,
        tranche=saved.tranche,
        propose_log=saved.log,
        engine_scripts=engine_scripts,
        push_if_clean=push_if_clean,
        input_func=input_func,
        output=output,
        approved_head=saved.head,
    )
    if record is None:
        return exit_code
    return _publish_phase(
        state_dir=state_dir, timestamp=timestamp, record=record, exit_code=exit_code, output=output
    )


def preview_and_keep(*, vault: Path, runner: Runner, state_dir: Path, log_path: Path | None) -> int:
    """A preview, saved with the commit it was computed on so that a later yes can run exactly it."""
    proposals.forget_latest(state_dir)
    head = proposals.clean_head(vault)
    log = log_path or make_log_path(".preview")
    code = preview(vault=vault, runner=runner, log_path=log)
    tranche = log.read_text(encoding="utf-8") if code == 0 else ""
    if not tranche.strip():
        return code
    if head is None:
        print(t("This preview was not saved: the Vault has uncommitted changes. Commit them and preview again to apply it from a chat."))
        return code
    timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    proposal_id = proposals.save(state_dir, vault=vault, head=head, tranche=tranche, log=log, timestamp=timestamp)
    print(t("proposal: {id}", id=proposal_id))
    print(t("To run exactly this one after a yes: nexgen vault groom apply --yes --proposal {id}", id=proposal_id))
    return code


def _apply_options(options: list[str]) -> tuple[bool, str | None]:
    """`--yes` and `--proposal <id>` (or `--proposal=<id>`) as given after the mode."""
    wanted = None
    for index, option in enumerate(options):
        if option == "--proposal":
            wanted = options[index + 1] if index + 1 < len(options) else ""
        elif option.startswith("--proposal="):
            wanted = option.partition("=")[2]
    return "--yes" in options, wanted


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    mode = args[0] if args else "preview"

    if mode in ("-h", "--help"):
        print(usage())
        return 0
    if mode in RETIRED_MODES:
        print(RETIRED_MODES[mode], file=sys.stderr)
        return 2
    if mode not in ("preview", "apply"):
        print(t("nexgen vault groom: unknown mode '{mode}'\n\n{usage}", mode=mode, usage=usage()), file=sys.stderr)
        return 2

    confirmed, wanted = _apply_options(args[1:])
    if mode == "apply" and not confirmed and not keyboard.present():
        # Checked before the propose pass: without anyone to confirm it, a model call would only be thrown away.
        print(t("nexgen vault groom: nobody can type the confirmation here, nothing was done. "
                "After the person's yes, run: nexgen vault groom apply --yes"), file=sys.stderr)
        return 2

    vault = resolve_vault_data()
    state_dir = proposals.state_dir()
    saved = None
    if mode == "apply" and (confirmed or wanted is not None) and vault.is_dir():
        try:
            saved = proposals.load(state_dir, vault, wanted)
        except proposals.ProposalError as exc:
            print(str(exc), file=sys.stderr)
            return audit.EXIT_STALE
    print(t("nexgen vault groom: vault = {vault}", vault=vault), file=sys.stderr)
    if not vault.is_dir():
        print(t("nexgen vault groom: the vault does not exist or is not a folder: {vault}", vault=vault), file=sys.stderr)
        return 3

    runner_name = os.environ.get("GROOM_RUNNER", DEFAULT_RUNNER)
    model = os.environ.get("GROOM_MODEL", DEFAULT_MODEL)
    log_override = os.environ.get("GROOM_LOG")
    log_path = Path(log_override) if log_override else None

    try:
        active_runner = get_runner(runner_name, model, vault)
    except RunnerError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if mode == "preview":
        return preview_and_keep(vault=vault, runner=active_runner, state_dir=state_dir, log_path=log_path)

    timestamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    engine_scripts = resolve_engine_root() / "scripts"
    push_if_clean = os.environ.get("GROOM_NOPUSH", "0") != "1"
    common = {"vault": vault, "runner": active_runner, "state_dir": state_dir, "timestamp": timestamp,
              "engine_scripts": engine_scripts, "push_if_clean": push_if_clean}
    if saved is None:
        return apply(**common, log_path=log_path)
    return apply_saved(**common, saved=saved, input_func=(lambda _prompt: "yes") if confirmed else keyboard.ask)
