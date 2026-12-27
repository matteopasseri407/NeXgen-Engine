"""The sync plan: what an apply would change, computed without changing it.

One object, three views. `nexgen plan` prints it for a human, `nexgen plan
--json` dumps it with provenance for a machine, and `nexgen sync
--dry-run/--check` is the same object reached from the verb people already
know. Before this module, "what would sync do" was answerable only by
running sync, and previewing a repair meant performing it.

Two honest limits, printed in the plan rather than hidden:
- no network: the upstream (behind/ahead) state is unknowable without a
  fetch, so plan mode says so instead of pretending. Preview and apply are
  therefore not perfectly equivalent for the Git domain — the plan declares
  the gap instead of papering over it.
- probes, not simulation: drift is detected by the same read-only checks the
  doctor runs, not by executing the writers with writes disabled. The
  idempotent self-repair phases (shims, scheduler, modules) are declared,
  not enumerated, because they have no pre-state worth probing: on an
  aligned machine they write nothing.
"""
from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from nexgen_core import __version__
from nexgen_core.git_ops import (
    check_conflicts_or_rebase,
    get_current_branch,
    get_uncommitted_files,
    resolve_remotes,
)
from nexgen_core.i18n import t
from nexgen_core.mcp_placement import CLIS
from nexgen_core.memory import status as memory_status
from nexgen_core.paths import (
    antigravity_config,
    claude_config,
    claude_desktop_config,
    codex_config,
    resolve_engine_root,
    resolve_home,
    resolve_vault_data,
)
from nexgen_core.processes import no_window_kwargs
from nexgen_core.report import Severity


@dataclass
class SyncPlan:
    """What an apply would do on this machine, right now."""

    engine_version: str
    vault: str
    branch: str | None
    commit: str | None
    git_notes: list[str] = field(default_factory=list)
    planned_actions: list[str] = field(default_factory=list)
    in_sync: list[str] = field(default_factory=list)
    needs_attention: list[str] = field(default_factory=list)
    not_checked: list[str] = field(default_factory=list)
    #: Per CLI: whether its own files match, and the lines that say what differs (`nexgen plan --json`).
    per_cli: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: Which CLIs get this machine's local models; empty when none is declared.
    local_models: list[str] = field(default_factory=list)
    #: The form of the memory of this computer and what it lacks (`nexgen_core.memory.status`).
    memory: dict[str, Any] = field(default_factory=dict)
    #: This computer's memory spaces, or None where there is no spaces registry (then the key is absent).
    spaces: list[dict] | None = None

    @property
    def drift(self) -> bool:
        """True when an apply would change something, or be blocked."""
        return bool(self.planned_actions)

    def to_dict(self) -> dict:
        """Machine-readable dump, with the provenance of where it came from."""
        extra = {} if self.spaces is None else {"spaces": self.spaces}
        return {
            **extra,
            "engine_version": self.engine_version,
            "vault": self.vault,
            "branch": self.branch,
            "commit": self.commit,
            "drift": self.drift,
            "git_notes": list(self.git_notes),
            "planned_actions": list(self.planned_actions),
            "in_sync": list(self.in_sync),
            "needs_attention": list(self.needs_attention),
            "not_checked": list(self.not_checked),
            "per_cli": self.per_cli,
            "memory": self.memory,
            **({"local_models": list(self.local_models)} if self.local_models else {}),
        }


def _git_probe(vault_data: Path) -> tuple[list[str], list[str]]:
    """Local-only Git findings: (notes, planned actions).

    Deliberately no `fetch`: a plan that touched the network would be a
    preview with side effects on remote state and on rate limits, and it
    would be slow. Local drift (conflicts, wrong branch, uncommitted work)
    is what blocks an apply; the upstream comparison is declared unchecked.
    """
    notes: list[str] = []
    actions: list[str] = []

    if not (vault_data / ".git").exists():
        notes.append(t("The vault is not a Git repository."))
        return notes, actions

    auth_remote, _ = resolve_remotes(vault_data)
    if auth_remote in ("local", "none"):
        notes.append(t("Local-Only mode: no remote to compare against."))
    else:
        notes.append(t(
            "Upstream state not checked (a plan never touches the network); "
            "'nexgen sync' fetches and fast-forwards if behind."
        ))

    conflict = check_conflicts_or_rebase(vault_data)
    if conflict:
        notes.append(t("Git conflict or pending operation: {msg}", msg=conflict))
        actions.append(t("Resolve the Git conflict (apply is blocked until then)."))

    branch = get_current_branch(vault_data)
    if not branch:
        notes.append(t("Detached HEAD: apply would refuse to run."))
        actions.append(t("Check out a branch before applying."))

    uncommitted = get_uncommitted_files(vault_data)
    if uncommitted:
        notes.append(t(
            "Uncommitted changes on {count} tracked files (apply auto-commits "
            "the engine's own files, everything else blocks it).",
            count=len(uncommitted),
        ))
        actions.append(t("Commit or stash the pending changes."))

    # New infra files nobody staged: never committed, never pushed, while
    # every other report says aligned. Listed, not auto-committed.
    from nexgen_core.git_ops import get_untracked_infra_files

    untracked_infra = get_untracked_infra_files(vault_data)
    if untracked_infra:
        shown = ", ".join(untracked_infra[:5])
        if len(untracked_infra) > 5:
            shown += t(" and {count} more", count=len(untracked_infra) - 5)
        notes.append(t(
            "{count} new infra files never committed ({files}): stage and publish them, or they stay local-only.",
            count=len(untracked_infra), files=shown,
        ))
        actions.append(t("Stage the new infra files with nexgen vault push."))

    return notes, actions


def _probe(outcome) -> tuple[str, str] | None:
    """A check outcome becomes (bucket, line): planned, in_sync, attention or unchecked."""
    if outcome is None:
        return None
    line = outcome.message
    if getattr(outcome, "action", ""):
        line += " -> " + outcome.action
    if outcome.severity == Severity.BROKEN:
        return "planned", line
    if outcome.severity == Severity.WARN:
        # A warning is never "aligned". One that apply repairs on its own
        # (a remedy) is drift an apply would change; one that waits on the
        # user (a secret to wire) is neither, and says so.
        return ("planned", line) if getattr(outcome, "remedy", None) else ("attention", line)
    if outcome.severity == Severity.UNDETERMINED:
        # "Could not check" is not "nothing to do": the plan must say so,
        # because apply may well write there.
        return "unchecked", line
    return "in_sync", line


def _per_cli_alignment(vault: Path, home: Path, engine: Path) -> dict[str, dict[str, Any]]:
    """Whether each CLI's own files match, with the lines that say what would change.

    Read-only through the same writers apply would run: `pending_changes` for
    the MCP configuration, and the declared skill views for the views. One row
    per CLI, so a bot can answer "is Codex aligned" instead of reading the whole
    plan.
    """
    from nexgen_core.renderer import McpRenderer
    from nexgen_core.skills import SkillMaterializer

    renderer = McpRenderer(vault_data=vault, engine_root=engine, home=home)
    mat = SkillMaterializer(vault_data=vault, engine_root=engine, home=home)
    desired = mat.desired()
    rows: dict[str, dict[str, Any]] = {}
    for cli in CLIS:
        diff: list[str] = []
        try:
            for path in sorted(renderer.pending_changes(cli)):
                diff.append(t("[mcp] render would change {path}", path=path))
        except Exception as exc:  # noqa: BLE001 - a plan reports, never raises
            diff.append(t("[mcp] render fails: {exc}", exc=exc))
        dirs = mat.dirs_by_target.get(cli, ())
        for name, entry in sorted(desired.items()):
            if cli not in (entry.targets or []):
                continue
            if not any((directory / name).exists() or (directory / name).is_symlink() for directory in dirs):
                diff.append(t("[skills] '{name}' is not materialized for {cli}", name=name, cli=cli))
        rows[cli] = {"aligned": not diff, "diff": diff}
    return rows


def _plan_probes(vault: Path, home_dir: Path, engine: Path) -> list[tuple[str, object]]:
    """Build the ordered read-only checks used by the sync plan."""
    # The probes are a subset of the doctor's read-only checks, reused
    # rather than reimplemented. Subset, not all: reachability and anything
    # needing the network stay doctor-only, and the plan says so below
    # instead of printing a "no drift" that nobody verified.
    from nexgen_core.checks.dsh_instructions import check_dsh_instructions
    from nexgen_core.checks.instructions_checks import (
        check_claude_pointer,
        check_cli_instruction_pointers,
        check_opencode_instructions,
    )
    from nexgen_core.checks.mcp_manifest_checks import check_mcp_orphans, check_mcp_unresolved_refs
    from nexgen_core.checks.mcp_render_checks import check_mcp_configs_rendered, check_mcp_content_drift
    from nexgen_core.checks.mcp_runtime_checks import check_desktop_allowlist
    from nexgen_core.checks.skill_checks import (
        check_engine_starter_views,
        check_skill_library_symlinks,
        check_skills_not_materialized,
        check_skills_out_of_manifest,
        check_skills_pin_freshness,
    )

    return [
        ("mcp", lambda: check_mcp_configs_rendered(vault, home_dir)),
        ("mcp", lambda: check_mcp_content_drift(vault, home_dir, engine)),
        ("mcp", lambda: check_mcp_orphans(vault, home_dir)),
        ("mcp", lambda: check_desktop_allowlist(vault, home_dir)),
        ("mcp", lambda: check_mcp_unresolved_refs(vault, home_dir)),
        ("skills", lambda: check_skills_not_materialized(vault, home_dir)),
        ("skills", lambda: check_skills_pin_freshness(vault, home_dir)),
        ("skills", lambda: check_skills_out_of_manifest(vault, home_dir)),
        ("skills", lambda: check_skill_library_symlinks(home_dir)),
        ("skills", lambda: check_engine_starter_views(vault, home_dir)),
        ("instructions", lambda: check_claude_pointer(vault, home_dir)),
        ("instructions", lambda: check_cli_instruction_pointers(vault, home_dir)),
        ("instructions", lambda: check_opencode_instructions(vault, home_dir)),
        ("instructions", lambda: check_dsh_instructions(vault, home_dir)),
    ]



def _apply_plan_probes(plan: SyncPlan, probes: list[tuple[str, object]]) -> None:
    """Run each probe and place its findings in the plan in order."""
    for domain, probe in probes:
        try:
            result = probe()
        except Exception as exc:  # noqa: BLE001 - plan error is reported, never raises
            # A probe that cannot run means an apply would fail the same
            # way (same code path): that is drift by definition, and the
            # plan states the reason instead of dying.
            plan.planned_actions.append(t("[{domain}] render currently fails: {exc}", domain=domain, exc=exc))
            continue
        outcomes = result if isinstance(result, list) else [result]
        buckets = {
            "planned": plan.planned_actions,
            "in_sync": plan.in_sync,
            "attention": plan.needs_attention,
            "unchecked": plan.not_checked,
        }
        for outcome in outcomes:
            probed = _probe(outcome)
            if probed:
                bucket, line = probed
                buckets[bucket].append(f"[{domain}] {line}")


def _plan_revision(plan: SyncPlan, vault: Path) -> None:
    """Record the local branch and commit without contacting the network."""
    if (vault / ".git").exists():
        plan.branch = get_current_branch(vault)
        head = subprocess.run(
            ["git", "-C", str(vault), "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, check=False,
            **no_window_kwargs(),
        )
        if head.returncode == 0:
            plan.commit = head.stdout.strip()


def _build_sync_plan_impl(
    home: Path | None = None,
    vault_data: Path | None = None,
    engine_root: Path | None = None,
) -> SyncPlan:
    """Computes the plan. Read-only and network-free by construction."""
    home_dir = resolve_home(home)
    vault = resolve_vault_data(home_dir, vault_data)
    engine = resolve_engine_root(home_dir, engine_root)

    plan = SyncPlan(
        engine_version=__version__,
        vault=str(vault),
        branch=None,
        commit=None,
    )

    _plan_revision(plan, vault)
    found = memory_status.read(vault, engine, home_dir)
    plan.memory = {**found.as_dict(), "message": found.line()}

    plan.git_notes, git_actions = _git_probe(vault)
    plan.planned_actions.extend(git_actions)

    if not vault.is_dir():
        plan.not_checked.append(t("The vault directory does not exist; nothing else was probed."))
        plan.per_cli = {
            cli: {"aligned": False, "diff": [t("not checked: the vault directory does not exist")]}
            for cli in CLIS
        }
        return plan

    _apply_plan_probes(plan, _plan_probes(vault, home_dir, engine))
    from nexgen_core.checks.save_reminder_checks import reminder_actions, reminder_gaps

    plan.planned_actions.extend(reminder_actions(home_dir, vault))
    plan.not_checked.extend(f"[save reminders] {line}" for line in reminder_gaps(home_dir, vault))
    from nexgen_core.mcp_render.dsh_profiles import profile_note

    if note := profile_note(home_dir):
        plan.not_checked.append(f"[profiles] dsh: {note}")

    # A config file that does not exist yet, for a CLI the manifest expects
    # to configure, is the clearest planned action there is: the renderer
    # would create it. The rendered-configs check reports this as
    # undetermined (it cannot verify alignment), but the plan can — and
    # must — state it as what an apply would do.
    plan.planned_actions.extend(_missing_config_actions(vault, home_dir))
    plan.per_cli = _per_cli_alignment(vault, home_dir, engine)
    plan.local_models = _local_model_coverage(home_dir)
    plan.spaces = _spaces_here(plan, vault)

    plan.not_checked.extend(_plan_limits(home_dir, vault))
    return plan


def _local_model_coverage(home: Path) -> list[str]:
    """Which CLIs get this machine's local models, said by their writer."""
    from nexgen_core.mcp_render.local_providers import coverage

    return coverage(home)


def _spaces_here(plan: SyncPlan, vault: Path) -> list[dict] | None:
    """Spaces, access and whether each key is here (names only); None with no registry."""
    from nexgen_core.spaces import node
    from nexgen_core.spaces.reader import SpacesError

    try:
        registry = node.registry_of_vault(vault)
    except SpacesError as exc:
        plan.planned_actions.append(f"[spaces] {exc}")
        return []
    return None if registry is None else node.status(registry)


def _plan_limits(home: Path, vault: Path) -> list[str]:
    """Static and per-harness coverage limits that a plan always declares honestly."""
    from nexgen_core.checks.save_reminder_checks import unsupported_event_notes

    return [
        t(
            "Launcher shims, scheduler units and modules: idempotent self-repair "
            "phases; on an aligned machine they write nothing."
        ),
        t(
            "MCP reachability, upstream versions and secrets drift: doctor-only, "
            "they need the network or live credentials a plan never touches."
        ),
        *unsupported_event_notes(home, vault),
    ]


def build_sync_plan(
    home: Path | None = None,
    vault_data: Path | None = None,
    engine_root: Path | None = None,
) -> SyncPlan:
    """Delega a :func:`_build_sync_plan_impl`; firma e comportamento invariati."""
    return _build_sync_plan_impl(home=home, vault_data=vault_data, engine_root=engine_root)


def _missing_config_actions(vault: Path, home: Path) -> list[str]:
    """CLIs the manifest expects to configure whose config file is absent."""
    from nexgen_core.renderer import McpRenderer

    renderer = McpRenderer(vault_data=vault, home=home)
    cli_paths = {
        "claude": claude_config(home),
        "claude-desktop": claude_desktop_config(home),
        "antigravity": antigravity_config(home),
        "codex": codex_config(home),
        "opencode": renderer.opencode_config_path(),
    }
    actions: list[str] = []
    for cli, path in cli_paths.items():
        try:
            expected = renderer.load_resolved_servers(cli)
        except Exception:  # noqa: BLE001 - plan error is reported, never raises
            continue  # a manifest the renderer cannot resolve is reported
                          # by the probes above; nothing more to add here
        if expected and not path.is_file():
            if cli == "claude-desktop" and not path.parent.is_dir():
                continue  # no app directory: never launched here, nothing to propose
            actions.append(t("[mcp] render would create {path} ({cli} never launched)", path=path, cli=cli))
    return actions
