"""`nexgen skill target`: one skill on or off for one CLI, in the skills manifest.

The same switch as `mcp target`, on the other manifest: a person writes to a
bot "turn this skill off for Codex" and the bot runs one command that answers
without a prompt. Only the entry's `targets` list changes; comments, the
`origin` line and every other entry keep their bytes. A skill that declares no
`targets` applies to every CLI (`skill_manifest.load_entries`), so switching it
off for one writes the explicit list of the others.

Nothing is materialized here: the views are rewritten by the next sync, which
is why the answer says `needs_sync`.
"""
from __future__ import annotations

import os

from nexgen_core.config import RUNTIMES, SKILL_TARGETS, load_skills_manifest
from nexgen_core.i18n import t
from nexgen_core.paths import resolve_home, resolve_state_dir, resolve_vault_data, skills_manifest


def _edit_manifest(manifest, state_dir, edit):
    """Read-modify-write the skills manifest under one lock, with a backup and a validated candidate."""
    from nexgen_core.files import atomic_write_text, backup_file
    from nexgen_core.lock import HostLock

    lock = HostLock(lock_path=state_dir / "skill-target.lock", timeout=30, command_name="skill-target")
    try:
        lock.acquire()
    except Exception as exc:  # noqa: BLE001 - config error is reported, never raises
        return False, t("could not lock the skills manifest for writing ({error}).", error=exc), None
    try:
        try:
            raw_text = manifest.read_text(encoding="utf-8")
        except OSError as exc:
            return False, t("could not read the skills manifest ({error}).", error=exc), None
        new_text, refusal = edit(raw_text)
        if new_text is None:
            return False, refusal, None
        backup = backup_file(manifest, tag="skill-target")
        candidate = manifest.with_name(f"{manifest.name}.{os.getpid()}.candidate")
        try:
            atomic_write_text(candidate, new_text)
            load_skills_manifest(candidate)
        except Exception as exc:  # noqa: BLE001 - config error is reported, never raises
            candidate.unlink(missing_ok=True)
            return False, t(
                "the new skills manifest would not load ({error}); nothing was written.", error=exc,
            ), backup
        try:
            os.replace(candidate, manifest)
        except OSError as exc:
            candidate.unlink(missing_ok=True)
            return False, t("could not write the skills manifest ({error}); nothing changed.", error=exc), backup
        return True, t("skills manifest updated"), backup
    finally:
        lock.release()


def _skill_edit_context(name: str, cli: str, enabled: bool, home, vault_data):
    """The skills manifest and the new list for one target edit, or why it is refused."""
    if cli not in SKILL_TARGETS:
        return 2, t(
            "unknown CLI '{cli}' (known: {known})", cli=cli, known=", ".join(sorted(SKILL_TARGETS)),
        ), None
    home_dir = resolve_home(home)
    vault = resolve_vault_data(home_dir, vault_data)
    manifest = skills_manifest(vault)
    try:
        data = load_skills_manifest(manifest)
    except Exception as exc:  # noqa: BLE001 - config error is reported, never raises
        return 2, t("cannot read the skills manifest ({error}); fix it first", error=exc), None
    skills = data.get("skills") or {}
    if name not in skills:
        return 2, t("no skill named '{name}' in the skills manifest", name=name), None
    entry = skills[name]
    if not isinstance(entry, dict):
        return 2, t("'{name}' is not a skill entry; fix the manifest by hand", name=name), None
    raw_targets = entry.get("targets")
    targets = list(RUNTIMES) if raw_targets is None else [str(item) for item in raw_targets]
    updated = [item for item in targets if item != cli]
    if enabled:
        updated.append(cli)
    return 0, "", {
        "manifest": manifest,
        "state_dir": resolve_state_dir(home_dir),
        "before": cli in targets,
        "updated": updated,
    }


def set_skill_target(
    name: str,
    cli: str,
    enabled: bool,
    *,
    dry_run: bool = False,
    home=None,
    vault_data=None,
) -> tuple[int, str, dict | None]:
    """Turns one skill on or off for one CLI: only its `targets` list changes.

    No prompt, so a bot can call it. A missing skill or CLI is an error with a
    non-zero code, an already-satisfied request writes nothing, and `--dry-run`
    answers with the same payload without touching the file.
    """
    from nexgen_core.manifest_text import set_entry_list

    code, message, context = _skill_edit_context(name, cli, enabled, home, vault_data)
    if context is None:
        return code, message, None
    before, updated = context["before"], context["updated"]
    changed = before != enabled
    payload = {
        "name": name,
        "cli": cli,
        "before": before,
        "after": enabled,
        "changed": changed,
        "needs_sync": changed,
        "dry_run": dry_run,
    }
    state = "on" if enabled else "off"
    if not changed:
        return 0, t("skill '{name}' is already {state} for {cli}: nothing written.", name=name, state=state, cli=cli), payload
    if dry_run:
        return 0, t(
            "dry run (nothing written): skill '{name}' would be {state} for {cli} (targets: {targets}).",
            name=name, state=state, cli=cli, targets=", ".join(updated),
        ), payload

    def edit(raw_text: str):
        new_text = set_entry_list(raw_text, name, "targets", updated)
        if new_text is None:
            return None, t(
                "cannot edit '{name}' safely: its 'targets' field is not a list this command owns; edit it by hand.",
                name=name,
            )
        return new_text, ""

    ok, message, backup = _edit_manifest(context["manifest"], context["state_dir"], edit)
    if not ok:
        return 2, message, None
    done = t(
        "skill '{name}' is now {state} for {cli} (targets: {targets}). Backup: {backup}. "
        "Run 'nexgen sync' to write the views.",
        name=name, state=state, cli=cli, targets=", ".join(updated) or t("(none)"), backup=backup,
    )
    return 0, done, payload
