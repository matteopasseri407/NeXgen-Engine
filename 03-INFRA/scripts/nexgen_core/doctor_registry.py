"""The registry of the doctor's checks: which check runs under which name.

Moved out of `doctor.py` unchanged. Every function takes the doctor module
view first (`u`) and reaches the checks through it, so a test that patches
`doctor.check_x` still changes what runs here.
"""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from nexgen_core.checks import dreaming, retired_leftover_checks

if TYPE_CHECKING:
    from nexgen_core.doctor import Doctor



def _orca_checks(run, home, vault, apply_remedies: bool) -> None:
    """What this machine's Orca does and does not carry."""
    run("orca", lambda: __import__("nexgen_core.checks.orca_checks", fromlist=["check_orca"]).check_orca(home, vault))
    # An Orca account copies no plugin and no bot between computers: one line compares this one with `orca.yaml`.
    run("orca.alignment", lambda: __import__("nexgen_core.orca_align",
                                             fromlist=["check_orca_alignment"]).check_orca_alignment(vault))
    run("orca.config_home", lambda: __import__("nexgen_core.checks.orca_config_home",
                                               fromlist=["check_orca_config_home"]).check_orca_config_home(home))
    # The unit Orca runs as never loads `~/.config/nexgen/secrets.env` by itself:
    # the bots it starts then answer 401 from the Vault. Linux/systemd only.
    run("orca.secrets_deposit",
        lambda: __import__("nexgen_core.checks.orca_checks",
                           fromlist=["check_orca_secrets_deposit"]).check_orca_secrets_deposit(
            home, vault, fix=apply_remedies))


def _memory_passes(run, vault, state) -> None:
    """The two passes that keep memory: whether Dreaming can start, and how the last night went."""
    run("dreaming", lambda: dreaming.check_dreaming(vault))
    # The optional night pass reads its own record: a failed or undone update is not silent.
    run("nightly.last", lambda: __import__("nexgen_core.checks.nightly_checks",
                                           fromlist=["check_nightly"]).check_nightly(state))


def environment_checks(u, run, doc: Doctor, apply_remedies: bool = False) -> None:
    """The machine itself: its folders, its launchers, its last cycle, and the
    CLIs that read what a render wrote."""
    vault, home, state = doc.vault_data, doc.home, doc.state_dir
    run("env.state_dir", lambda: u.check_state_dir(state))
    run("env.vault_path", lambda: u.check_vault_path(vault))
    _memory_passes(run, vault, state)
    run("env.runtime", lambda: u.check_engine_runtime(home, doc.engine_root))
    # A config written in a dialect the installed CLI refuses stops OpenCode from
    # starting at all, and no guard phase asks this: only the doctor does.
    run("opencode.config_dialect", lambda: u.check_opencode_config_dialect(home))
    run("guardrail.consulted", lambda: u.check_guardrail_consulted(home))
    # Claude Code syncs the account's claude.ai plugins at every startup unless its settings turn that off.
    run("claude.ai_plugins", lambda: u.check_claude_ai_plugins(home))
    # Codex runs no hook before a person accepts it in `/hooks`: a registration it skips looks
    # exactly like a working guardrail, so the doctor says which of the two this machine is in.
    run("guardrail.codex_trust", lambda: u.check_codex_guardrail_trust(home))
    # One setting turns the save reminders off; the doctor says which way it is and who carries them.
    run("save_reminders", lambda: u.check_save_reminders(home, vault))
    # Speaks only where Orca lists a bot whose agent gets no reminder at the end of a turn.
    run("save_reminders.bots", lambda: __import__("nexgen_core.checks.bot_reminder_checks",
                                                  fromlist=["check_bot_reminders"]).check_bot_reminders(home, vault))
    _orca_checks(run, home, vault, apply_remedies)
    # A `posture:` block in the private manifest is no longer applied: one line says so
    # instead of failing, because the value left in the manifest is the owner's to remove.
    run("permissions.posture", lambda: u.check_permission_posture(vault))
    # Speaks only on a machine that declares local models: the file, the start programs, two answering at once.
    run("local.models", lambda: __import__("nexgen_core.checks.local_models_checks",
                                           fromlist=["check_local_models"]).check_local_models())
    # Speaks only where an Orca bot is named or roled as local: it must not be answered by a cloud model.
    run("local.bots", lambda: __import__("nexgen_core.checks.local_bot_checks",
                                         fromlist=["check_local_bots"]).check_local_bots(home))
    run("secrets.own_manager", lambda: __import__("nexgen_core.checks.secrets_manager_checks",
                                                  fromlist=["check_own_manager"]).check_own_manager(vault))
    run("host.timers", u.check_timers_armed)
    run("host.unit_engine_root", lambda: u.check_unit_engine_root(home))
    # Armed and pointing at a real folder is not the same as working: how the last run ended, and any override.
    run("host.scheduled_run", lambda: __import__("nexgen_core.checks.scheduled_run",
                                                 fromlist=["check_scheduled_run"]).check_scheduled_run(home, state))
    run("host.unit_override", lambda: __import__("nexgen_core.checks.scheduled_run",
                                                 fromlist=["check_unit_override"]).check_unit_override(home))
    run("host.launchers", lambda: u.check_launchers(home))
    # What an upgrade could not clean by itself.
    run("host.retired_launcher_links",
        lambda: __import__("nexgen_core.checks.retired_checks",
                           fromlist=["check_retired_launcher_links"]).check_retired_launcher_links(home))
    run("host.retired_update_task",
        lambda: __import__("nexgen_core.checks.retired_checks",
                           fromlist=["check_retired_update_task"]).check_retired_update_task())
    run("host.windows_forms", lambda: __import__("nexgen_core.checks.windows_forms",
                                                 fromlist=["check_windows_forms"]).check_windows_forms(home))
    # Which engine last completed a cycle here: the per-machine answer to
    # "are all my machines migrated?".
    run("takeover.engine_version", lambda: u.check_engine_version_recorded(state))
    run("guard.last_cycle", lambda: u.check_last_cycle_phases(state))
    # Speaks only when the newest update that moved the engine was undone.
    run("update.last", lambda: __import__("nexgen_core.checks.update_checks",
                                          fromlist=["check_last_update"]).check_last_update(state))
    # Green on every normal installation; a warning only on a machine that asked for the
    # maintainer tools and cannot use them, which is the half-registration nothing else names.
    run("maintainer.registration",
        lambda: u.check_maintainer_registration(vault, doc.engine_root))


def git_checks(u, run, doc: Doctor) -> None:
    """The vault's own repository, and the engine checkout's lane."""
    vault = doc.vault_data

    def alignment():
        """A clone that may only read is judged as a reader, not as a publisher."""
        reason = u.readonly_reason(vault, home=doc.home, engine_root=doc.engine_root)
        if reason:
            return u.check_readonly_clone(vault, reason)
        return u.check_git_alignment(vault)

    # The two that fetch share one repository lock: run together they contend
    # for `.git/FETCH_HEAD.lock`, and one fails for no reason.
    run("git.alignment", alignment, "vault-git-remote")
    run("git.remotes_config", lambda: u.check_remotes_config(vault))
    run("git.vault_remote_privacy", lambda: u.check_vault_remote_privacy(vault))
    run("git.engine_lane", lambda: u.check_engine_lane(doc.engine_root))
    run("git.quarantine", lambda: u.check_quarantine_branches(vault))
    run("git.mirror_alignment", lambda: u.check_mirror_alignment(vault), "vault-git-remote")


def mcp_and_module_checks(u, run, doc: Doctor) -> None:
    """The connectors, the modules, and the harness with the interface."""
    vault, home, state, engine_root = doc.vault_data, doc.home, doc.state_dir, doc.engine_root
    manifest_mcp = vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "manifest.yaml"
    run("mcp.manifest", lambda: u.check_mcp_manifest(manifest_mcp))
    run("mcp.rendered_configs", lambda: u.check_mcp_configs_rendered(vault, home))
    run("mcp.placement", lambda: u.check_mcp_placement(vault))
    run("mcp.trials", u.check_mcp_trials)
    # Speaks only where a spaces registry exists: this computer's keys against the spaces it is given.
    run("spaces", lambda: u.check_spaces(vault))
    run("mcp.antigravity_fanout", lambda: u.check_antigravity_fanout(vault, home))
    run("mcp.rendered_content", lambda: u.check_mcp_content_drift(vault, home, engine_root))
    run("mcp.commands", lambda: u.check_mcp_commands(vault, home))
    run("mcp.orphans", lambda: u.check_mcp_orphans(vault, home))
    run("mcp.desktop_allowlist", lambda: u.check_desktop_allowlist(vault, home))
    run("mcp.desktop_extensions", lambda: u.check_desktop_extensions(vault, home))
    run("mcp.unresolved_refs", lambda: u.check_mcp_unresolved_refs(vault, home))
    run("mcp.reachability", lambda: u.check_mcp_reachability(vault, home))
    # The cloud connector has no port to probe: its key decides whether it exists here.
    run("mcp.cloud_key", lambda: u.check_cloud_connector_key(manifest_mcp))
    run("mcp.deps", lambda: u.check_mcp_deps(manifest_mcp, state))
    run("modules.catalog", lambda: u.check_modules_catalog(engine_root, vault))
    # Installed is not working: a module says so itself, and only the doctor
    # asks, never the guard cycle.
    run("modules.ready", lambda: u.check_modules_ready(engine_root, vault))
    # The other half of a Cloud-Server install: the containers under deploy/
    # do not move when the engine does, so their commit is measured here.
    run("deploy.alignment", lambda: u.check_deploy_alignment(home, vault, engine_root))
    u._run_harness_checks(run, home, engine_root, vault)


def skill_checks(u, run, doc: Doctor) -> None:
    """The skills: declared, installed, materialized, and on the pinned commit."""
    vault, home, state, engine_root = doc.vault_data, doc.home, doc.state_dir, doc.engine_root
    manifest_skills = vault / "03-INFRA" / "agent-universal-layer" / "skills" / "skills.manifest.yaml"
    run("skills.manifest", lambda: u.check_skills_manifest(manifest_skills))
    run("skills.engine_undeclared", lambda: __import__("nexgen_core.checks.engine_skill_declarations",
                                                       fromlist=["x"]).check_engine_skills_declared(vault, engine_root))
    run("skills.deps", lambda: u.check_skill_deps(manifest_skills, state))
    run("skills.library_and_index", lambda: u.check_skill_library_and_index(vault, home))
    run("skills.library_symlinks", lambda: u.check_skill_library_symlinks(home))
    run("skills.not_materialized", lambda: u.check_skills_not_materialized(vault, home))
    run("skills.pin_freshness", lambda: u.check_skills_pin_freshness(vault, home))
    run("skills.out_of_manifest", lambda: u.check_skills_out_of_manifest(vault, home))
    run("skills.engine_starter_views", lambda: u.check_engine_starter_views(vault, home))
    run("skills.engine_copies", lambda: u.check_skill_engine_copies(vault, home, engine_root))
    run("skills.view_drift", lambda: u.check_skill_view_drift(vault, home))
    run("skills.manifest_semantics", lambda: u.check_skills_manifest_semantics(vault, home))


def thirdparty_checks(u, run, doc: Doctor) -> None:
    """What the update guardian decided, in one line, where the owner looks.

    Its own group because it spans both manifests: a third-party skill and a third-party MCP server
    are judged together, and the owner's question ("what is waiting for me?") is not per kind.
    """
    run("thirdparty.updates", lambda: u.check_thirdparty_updates(
        doc.vault_data, doc.home, doc.engine_root, doc.state_dir))
    run("thirdparty.last_update", lambda: u.check_thirdparty_last_update(doc.state_dir))
    run("manifest.duplicate_entries", lambda: u.check_duplicate_entries(doc.vault_data))


def identity_and_secret_checks(u, run, doc: Doctor) -> None:
    """Who the machine is, what it keeps secret, and the apps beside it."""
    vault, home, engine_root = doc.vault_data, doc.home, doc.engine_root
    run("identity.agent_self", lambda: u.check_agent_self(vault))
    run("identity.agent_self_metadata", lambda: u.check_agent_self_metadata(vault))
    run("identity.native_memory_boundary", lambda: u.check_native_memory_boundary(home))
    run("bootstrap.rules_guard", lambda: u.check_required_rules(vault, engine_root))
    run("bootstrap.rules_newer", lambda: u.check_engine_rules_newer(vault, engine_root))
    run("env.tokens_in_env", lambda: u.check_tokens_in_env(vault, home))
    run("security.secrets_materialized", lambda: u.check_secrets_materialized(home, vault))
    run("security.leak_patterns_twin", lambda: u.check_leak_patterns_twin(vault, engine_root))
    # Desktop apps that share a config with their CLI.
    run("desktop.codex_version_skew", u.check_codex_desktop_skew)
    run("desktop.browser_extension", lambda: u.check_browser_extension_token(vault, home))
    retired_leftover_checks.register(run, doc)


def run_harness_checks(u, run, home: Path, engine_root: Path, vault: Path) -> None:
    """What the plans this machine pays for say.

    Split out of `_diagnose` so the coordinator does not grow with every plan reading.
    """


def run_instruction_checks(u, run, vault: Path, home: Path) -> None:
    """Every check about the canonical bootstrap and the pointers to it.

    Split out of `_diagnose`: the group grows every time a CLI learns to read
    instructions, and the coordinator is not where that belongs.
    """
    run("instructions.canonical_present", lambda: u.check_canonical_instructions_present(vault))
    run("instructions.claude_pointer", lambda: u.check_claude_pointer(vault, home))
    run("instructions.cli_pointers", lambda: u.check_cli_instruction_pointers(vault, home))
    run("instructions.dsh_pointer", lambda: u.check_dsh_instructions(vault, home))
    run("instructions.opencode", lambda: u.check_opencode_instructions(vault, home))
    run("instructions.bootstrap_size_budget", lambda: u.check_bootstrap_size_budget(vault))
    # What each installed harness will truncate the bootstrap at, so the rules
    # keep reaching all of them instead of stopping at a byte count.
    run("instructions.reader_limits", lambda: u.check_bootstrap_reader_limits(vault, home))
    run("instructions.bootstrap_notes_size", lambda: u.check_bootstrap_notes_size(vault))
    run("instructions.bootstrap_pointer_integrity", lambda: u.check_bootstrap_pointer_integrity(vault))
