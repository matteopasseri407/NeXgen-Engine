#!/usr/bin/env python3
"""The Judge (Doctor): universal alignment verifier for NeXgen Engine v2.

Single implementation shared across Linux and Windows:
- Eliminates the duplication between Bash and PowerShell entirely.
- Returns structured outcomes with automatic remedies (no false alarms).
- Respects operational silence: counts successes and reports only what needs attention.
"""
# ruff: noqa: F401 - the check functions are imported here and reached by doctor_registry through the module, so tests can patch them
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import doctor_registry  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.memory import status as memory_status  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.updater_view import ModuleView  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks import schedule  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.engine_skill_declarations import companion_skill_notes  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.deploy_checks import check_deploy_alignment  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.env_checks import check_state_dir, check_vault_path  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.git_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_engine_lane,
    check_git_alignment,
    check_mirror_alignment,
    check_quarantine_branches,
    check_readonly_clone,
    check_remotes_config,
    check_vault_remote_privacy,
)
from nexgen_core.checks.desktop_checks import check_browser_extension_token, check_codex_desktop_skew  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.dsh_instructions import check_dsh_instructions  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.identity_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_agent_self,
    check_agent_self_metadata,
    check_native_memory_boundary,
)
from nexgen_core.checks.instruction_limits_checks import check_bootstrap_reader_limits  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.instructions_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_bootstrap_notes_size,
    check_bootstrap_pointer_integrity,
    check_bootstrap_size_budget,
    check_canonical_instructions_present,
    check_claude_pointer,
    check_cli_instruction_pointers,
    check_opencode_instructions,
)
from nexgen_core.checks.desktop_extensions import check_desktop_extensions  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.mcp_manifest_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_mcp_manifest,
    check_mcp_orphans,
    check_mcp_unresolved_refs,
)
from nexgen_core.checks.mcp_render_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_antigravity_fanout,
    check_mcp_configs_rendered,
    check_mcp_content_drift,
)
from nexgen_core.checks.mcp_runtime_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_desktop_allowlist,
    check_mcp_commands,
    check_mcp_deps,
    check_mcp_placement,
    check_mcp_trials,
)
from nexgen_core.checks.maintainer_checks import check_maintainer_registration  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.module_checks import check_modules_catalog, check_modules_ready  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.opencode_checks import check_opencode_config_dialect  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.reachability_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_cloud_connector_key,
    check_mcp_reachability,
)
from nexgen_core.checks.save_reminder_checks import check_save_reminders  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.space_checks import check_spaces  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.security_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_engine_rules_newer,
    check_leak_patterns_twin,
    check_required_rules,
    check_secrets_materialized,
    check_tokens_in_env,
)
from nexgen_core.checks.skill_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_engine_starter_views,
    check_skill_engine_copies,
    check_skill_deps,
    check_skill_library_and_index,
    check_skill_library_symlinks,
    check_skill_view_drift,
    check_skills_manifest,
    check_skills_manifest_semantics,
    check_skills_not_materialized,
    check_skills_out_of_manifest,
    check_skills_pin_freshness,
)
from nexgen_core.checks.guardrail_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_codex_guardrail_trust,
    check_guardrail_consulted,
    check_permission_posture,
)
from nexgen_core.marks import safe_mark, safe_text  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.host_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_launchers,
    check_timers_armed,
    check_unit_engine_root,
)
from nexgen_core.checks.runtime_checks import check_engine_runtime  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.takeover_checks import (  # noqa: E402 - sys.path shim for cloned checkout
    check_engine_version_recorded,
    check_last_cycle_phases,
)
from nexgen_core.checks.manifest_duplicates import check_duplicate_entries  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.checks.thirdparty_checks import check_thirdparty_last_update, check_thirdparty_updates  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import t  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.lock import LockTimeoutError, host_mutation  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.modules import external_paths, load_catalog, load_state_file, prune_undeclared_modules  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.paths import (  # noqa: E402 - sys.path shim for cloned checkout
    resolve_engine_root,
    resolve_home,
    resolve_state_dir,
    resolve_vault_data,
)
from nexgen_core.doctor_logs import capture_log_warnings  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.report import CheckOutcome, Report, Severity  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.vault_readonly import readonly_reason  # noqa: E402 - sys.path shim for cloned checkout

#: How long `doctor --fix` waits for the host lock before giving up on remedies.
REMEDY_LOCK_WAIT_SECONDS = 10.0


class Doctor:
    """Judge of the agent layer's alignment state."""

    def __init__(
        self,
        vault_data: Path | None = None,
        state_dir: Path | None = None,
        home: Path | None = None,
        engine_root: Path | None = None,
    ) -> None:
        self.home = resolve_home(home)
        _v = resolve_vault_data(self.home, vault_data)
        self.vault_data = _v
        self.state_dir = resolve_state_dir(self.home, state_dir)
        self.engine_root = resolve_engine_root(self.home, engine_root)
        #: How long a read-only run may take before it reports what is still
        #: missing. `None` means "wait for everything", which is what the full
        #: doctor does: someone reading it wants the whole answer. `diagnose`
        #: sets it from the flags rather than the constructor, so every caller
        #: that builds a `Doctor` keeps the plain signature it already used.
        self.deadline_seconds: float | None = None

    def run_diagnostics(self, apply_remedies: bool = False) -> Report:
        """Runs every registered check (read-only by default).

        With ``apply_remedies`` the whole run happens under the host lock: a
        remedy rewrites generated configs and the skill library, which is what
        a guard cycle does, and the two used to be free to interleave. If the
        lock stays busy the checks still run, read-only, and say that the
        remedies were skipped, instead of waiting behind a long cycle.
        """
        if not apply_remedies:
            return self._diagnose(False)
        lock = host_mutation("doctor-fix", state_dir=self.state_dir, timeout=REMEDY_LOCK_WAIT_SECONDS)
        try:
            lock.acquire()
        except LockTimeoutError:
            report = self._diagnose(False)
            report.add(CheckOutcome(
                id="doctor.fix.skipped",
                severity=Severity.WARN,
                message=t("Automatic remedies were skipped: another sync is running on this machine."),
                action=t("Wait for it to finish, then run 'nexgen doctor --fix' again."),
            ))
            return report
        try:
            return self._diagnose(True)
        finally:
            lock.release()

    def _prune_module_state(self) -> list[str]:
        """`--fix`: the state file still names modules this engine dropped (`council` before 4.0).

        The declaration outlived the module: nothing reads it and the catalog check warns on every run. The file
        is the Vault's, so this happens only when someone asked to fix the machine. A file that cannot be read or
        written is left to the catalog check, which reports it: a repair must never end the run before it speaks.
        """
        try:
            return prune_undeclared_modules(self.vault_data, self.engine_root)
        except Exception:  # nexgen: allow reason="an unreadable or unwritable state file is reported by the modules catalog check; --fix must still print its report"
            return []

    def manifest_repairs(self, *, dry_run: bool) -> list[dict]:
        """`--fix`: what retired leaves the person's manifests, and the engine skills they lack are added.

        Returns one record per line or row (`file`, `line` or `name`, and what went). With `dry_run` nothing is
        written. A manifest that cannot be read is left to the checks that report it.
        """
        from nexgen_core import manifest_repairs

        try:
            return [
                *manifest_repairs.repair_retired_targets(self.vault_data, dry_run=dry_run),
                *manifest_repairs.repair_retired_skill_rows(self.vault_data, self.engine_root, dry_run=dry_run),
                *manifest_repairs.add_missing_engine_skills(self.vault_data, self.engine_root, dry_run=dry_run),
            ]
        except Exception:  # nexgen: allow reason="an unreadable manifest is reported by its own check; --fix must still print its report"
            return []

    def preview_fix(self) -> tuple[list[dict], list[dict]]:
        """What `--fix` would do, read without writing: the edits to the person's files, then the remedies."""
        repairs: list[dict] = []
        if not readonly_reason(self.vault_data, home=self.home, engine_root=self.engine_root):
            repairs = [{"file": "modules.state.yaml", "module": name} for name in self._undeclared_modules()]
            repairs += self.manifest_repairs(dry_run=True)
        report = self._diagnose(False)
        remedies = [
            {"id": item.id, "message": item.message} for item in report.outcomes
            if (item.remedy and item.severity == Severity.BROKEN)
            or (item.id == "orca.secrets_deposit" and item.severity in (Severity.WARN, Severity.BROKEN))
        ]
        return repairs, remedies

    def _undeclared_modules(self) -> list[str]:
        """The names `--fix` would drop from modules.state.yaml."""
        try:
            catalog = load_catalog(self.engine_root, external=external_paths(self.vault_data))
            return sorted(name for name in load_state_file(self.vault_data) if name not in catalog)
        except Exception:  # nexgen: allow reason="an unreadable state file is reported by the modules catalog check"
            return []

    def _diagnose(self, apply_remedies: bool) -> Report:
        """The checks themselves (read-only unless ``apply_remedies``).

        This method says *what* is checked, family by family; `checks.schedule`
        decides *how*: in order when remedies are applied, together inside a
        deadline when this is the summary. A check that raises becomes a
        finding of its own and the report goes on: the doctor exists to
        describe a damaged machine, so a damaged file must never be able to
        end it before it has said anything (a corrupt manifest used to stop it
        with no report, and the alert that depends on it with it).
        """
        # Before the checks, so this same run already reads the file as it now is. A clone that may only read the
        # Vault does not write it: there the declaration waits for the machine that owns the worktree.
        pruned = (
            self._prune_module_state()
            if apply_remedies
            and not readonly_reason(self.vault_data, home=self.home, engine_root=self.engine_root)
            else []
        )
        repaired = (
            self.manifest_repairs(dry_run=False)
            if apply_remedies
            and not readonly_reason(self.vault_data, home=self.home, engine_root=self.engine_root)
            else []
        )
        checks: list[schedule.Check] = []

        def run(check_id: str, produce, resource: str | None = None) -> None:
            """Register one check. Nothing runs here: the schedule runs it."""
            checks.append(schedule.Check(check_id, produce, resource))

        _environment_checks(run, self, apply_remedies)
        if self.vault_data.is_dir():
            _git_checks(run, self)
            _mcp_and_module_checks(run, self)
            _skill_checks(run, self)
            _thirdparty_checks(run, self)
            _identity_and_secret_checks(run, self)
            _run_instruction_checks(run, self.vault_data, self.home)

        # A repair must never race the checks that judge the same machine, so
        # `--fix` keeps its one-at-a-time run. Everything else is read-only and
        # independent, and the summary runs it all at once inside its deadline.
        if apply_remedies:
            report = schedule.run_in_order(checks, apply_remedies=True)
        else:
            report = schedule.run(checks, deadline_seconds=self.deadline_seconds)
        for name in pruned:
            report.note(t("Removed '{name}' from modules.state.yaml: the module catalog does not declare it.",
                          name=name))
        for item in repaired:
            report.note(describe_repair(item))
        return report


_host = ModuleView(globals())


def _environment_checks(run, doc: Doctor, apply_remedies: bool = False) -> None:
    return doctor_registry.environment_checks(_host, run, doc, apply_remedies)


def _git_checks(run, doc: Doctor) -> None:
    return doctor_registry.git_checks(_host, run, doc)


def _mcp_and_module_checks(run, doc: Doctor) -> None:
    return doctor_registry.mcp_and_module_checks(_host, run, doc)


def _skill_checks(run, doc: Doctor) -> None:
    return doctor_registry.skill_checks(_host, run, doc)


def _thirdparty_checks(run, doc: Doctor) -> None:
    return doctor_registry.thirdparty_checks(_host, run, doc)


def _identity_and_secret_checks(run, doc: Doctor) -> None:
    return doctor_registry.identity_and_secret_checks(_host, run, doc)


def _run_harness_checks(run, home: Path, engine_root: Path, vault: Path) -> None:
    return doctor_registry.run_harness_checks(_host, run, home, engine_root, vault)
    # What is left of each plan, as far as a few kilobytes can say.


def _run_instruction_checks(run, vault: Path, home: Path) -> None:
    return doctor_registry.run_instruction_checks(_host, run, vault, home)


def describe_repair(item: dict) -> str:
    """One line for a manifest repair: what changed in which file, in the language of the person."""
    if "module" in item:
        return t("Would remove '{name}' from modules.state.yaml: the module catalog does not declare it.",
                 name=item["module"])
    if "added" in item:
        return t("Added the engine skill '{name}' to {file}, with the targets of the example.",
                 name=item["added"], file=item["file"])
    if "removed" in item:
        return t("Removed {names} from '{key}' in {file}, line {line}: the engine no longer supports them.",
                 names=", ".join(item["removed"]), key=item["key"], file=item["file"], line=item["line"])
    return t("Removed the row '{name}' from {file}: this engine no longer ships that skill.",
             name=item["name"], file=item["file"])


def summary_budget(*, summary: bool, fix: bool) -> float | None:
    """The deadline a run gets: the summary's, or none at all.

    A repair keeps the old, unhurried behaviour: it changes files, and cutting
    it off half way is worse than waiting. A reading that someone is waiting on
    from a git hook is the case the deadline exists for.
    """
    return schedule.SUMMARY_DEADLINE_SECONDS if summary and not fix else None


def _report_memory(report: Report, memory: memory_status.Status) -> None:
    """A memory never set up is a thing to fix; any other form is one line beside the checks."""
    if memory.memory.form != memory_status.record.NONE:
        report.note(memory.line())
        return
    report.add(CheckOutcome(
        id="memory.form", severity=Severity.BROKEN, action=memory_status.SETUP_COMMAND,
        message=t("Memory: {form}.", form=t("not set up"))))


def diagnose(*, summary: bool = False, fix: bool = False) -> Report:
    """Run every check the way the caller asked: no deadline, or the summary's."""
    doctor = Doctor()
    doctor.deadline_seconds = summary_budget(summary=summary, fix=fix)
    with capture_log_warnings() as logged:
        report = doctor.run_diagnostics(apply_remedies=fix)
    if not summary:  # the summary line is parsed by hooks and the updater: nothing goes before it
        for line in companion_skill_notes(doctor.vault_data, doctor.engine_root):
            report.note(line)
        home = getattr(doctor, "home", None)  # absent means the home of whoever runs it
        _report_memory(report, memory_status.read(doctor.vault_data, doctor.engine_root, home))
    for message, count in logged:
        shown = message if count < 2 else t("{message} ({count} times)", message=message, count=count)
        report.add(CheckOutcome(id="log.warning", severity=Severity.WARN, message=shown, shown=True))
    return report


def _print_timings(report: Report) -> None:
    """How long each check took, slowest first.

    The pre-push hook and the verification of a collection run `--summary`
    under a budget, so the one number that has to stay inside it is the run's
    own duration. This is the table that says which check spent it.
    """
    if not report.timings:
        return
    slowest = sorted(report.timings, key=lambda item: item[1], reverse=True)
    print("\n" + t("Check timings (slowest first): {count} checks", count=len(slowest)))
    for check_id, seconds in slowest:
        print(f"{seconds:8.3f}s  {check_id}")


def render_report(
    report: Report,
    *,
    as_json: bool = False,
    summary: bool = False,
    verbose: bool = False,
    timings: bool = False,
    strict: bool = False,
) -> int:
    """Print one report and return the exit code. The only renderer there is.

    `nexgen doctor` and this module's own entry both come here: the command the
    hooks run is the `nexgen` one, and while it kept its own copy of this
    function a flag added here (a timing table, a new count) silently existed on
    one path and not on the other. The signature is keyword-only on purpose, so
    a caller reads as what it asks for rather than as six booleans in a row.
    """
    if not as_json:
        # A repair that changed a file says so even without `-v`: the person asked for it and has to know which
        # entries went. Check verdicts stay where they were.
        for note in report.notes:
            print(safe_text(note))
    if as_json and summary:
        # The short object: the counts of the summary line and the broken checks, not the whole report.
        print(json.dumps({
            "ok": not report.has_failures,
            "fail": len(report.broken), "passed": report.ok_count, "warn": len(report.warnings),
            "undetermined": len(report.undetermined), "skipped": len(report.skipped),
            "problems": [{"id": item.id, "message": item.message, "action": item.action} for item in report.broken],
        }, indent=2, ensure_ascii=False))
    elif as_json:
        print(report.format_json())
    elif summary:
        fail_count = len(report.broken)
        ok_count = report.ok_count
        undet_count = len(report.undetermined)
        print(f"FAIL={fail_count} OK={ok_count} WARN={len(report.warnings)} UNDETERMINED={undet_count} SKIPPED={len(report.skipped)}")
        if fail_count > 0:
            for b in report.broken:
                print(f"  {safe_mark('✗')} {safe_text(b.message)}")
    else:
        print(safe_text(report.format_human(verbose=verbose)))

    if timings:
        _print_timings(report)

    return report.exit_code(strict=strict)


def _render_report(report: Report, args: argparse.Namespace) -> int:
    """Render phase (no checks): prints the report and computes the exit code."""
    return render_report(
        report,
        as_json=args.json,
        summary=args.summary,
        verbose=args.verbose,
        timings=getattr(args, "timings", False),
        strict=args.strict,
    )


def main(argv: list[str] | None = None) -> int:
    """CLI entry point for the agent-doctor command."""
    parser = argparse.ArgumentParser(description=t("NeXgen Engine Doctor (v2) - Alignment diagnostics and verification"))
    parser.add_argument("-v", "--verbose", action="store_true", help=t("Show every check run, including the ones that passed"))
    parser.add_argument("--strict", action="store_true", help=t("Strict mode: treat undetermined states as non-compliant too"))
    parser.add_argument("--json", action="store_true", help=t("Print the output in JSON format"))
    parser.add_argument("--summary", action="store_true", help=t("Print the summary with FAIL=N OK=N counts"))
    parser.add_argument("--fix", "--remedy", action="store_true", help=t("Apply automatic remedies for fixable problems"))
    parser.add_argument("--timings", action="store_true", help=t("Print how long each check took, slowest first"))

    args = parser.parse_args(argv)

    report = diagnose(summary=args.summary, fix=args.fix)

    return _render_report(report, args)


if __name__ == "__main__":
    sys.exit(main())
