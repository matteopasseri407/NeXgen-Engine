"""Writing the two manifests for a bump, and putting them back.

One job: back the manifests up, write the new text atomically, revalidate, and restore from the backups when
anything fails; then regenerate what is derived from them. `thirdparty_bump` re-exports every name here, and
the names tests replace (`_restore`, `_atomic_write`, `_revalidate`, `_rematerialize`) are looked up on that
module at call time, so a replacement there still takes effect.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from nexgen_core.action_notes import ERROR
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, skills_manifest


def _facade():
    from nexgen_core import thirdparty_bump

    return thirdparty_bump


def _backup(path: Path) -> Path | None:
    if not path.is_file():
        return None
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.name}.bak-{stamp}")
    n = 2
    while backup.exists():
        backup = path.with_name(f"{path.name}.bak-{stamp}-{n}")
        n += 1
    try:
        shutil.copy2(path, backup)
        return backup
    except OSError:  # nexgen: allow reason="a failed backup is reported by the caller as 'cannot back up', nothing is written"
        return None


def _restore(path: Path, backup: Path) -> bool:
    """Restores path from backup without ever truncating it.

    Goes through a temp file plus rename like every other write here:
    with a full disk a plain copy could truncate the manifest mid-restore
    and destroy the only good copy left.
    """
    try:
        content = backup.read_text(encoding="utf-8")
    except OSError:  # nexgen: allow reason="False tells the caller the restore failed and it reports that loudly"
        return False
    try:
        _facade()._atomic_write(path, content)
        return True
    except OSError:  # nexgen: allow reason="False tells the caller the restore failed and it reports that loudly"
        return False


def _write_bump(
    skills_path: Path,
    mcp_path: Path,
    skills_text: str,
    mcp_text: str,
    new_skills: str,
    new_mcp: str,
    vault_data: Path,
    home: Path | None,
) -> tuple[int, list[str], dict[str, Path]]:
    facade = _facade()
    backups: dict[str, Path] = {}
    if new_skills != skills_text:
        backup = _backup(skills_path)
        if backup is None:
            return 0, [ERROR + t("cannot back up {path}, nothing written", path=skills_path)], {}
        backups["skills"] = backup
    if new_mcp != mcp_text and mcp_path.is_file():
        backup = _backup(mcp_path)
        if backup is None:
            return 0, [ERROR + t("cannot back up {path}, nothing written", path=mcp_path)], {}
        backups["mcp"] = backup
    try:
        # Atomic writes: temp file plus rename, so a failure (full
        # disk included) leaves the original intact instead of truncated.
        # If the second write fails, the first is restored: half a plan
        # is never left applied.
        if "skills" in backups:
            facade._atomic_write(skills_path, new_skills)
        if "mcp" in backups:
            try:
                facade._atomic_write(mcp_path, new_mcp)
            except OSError as exc:
                restore_notes = []
                if "skills" in backups and not facade._restore(skills_path, backups["skills"]):
                    restore_notes.append(t("could not restore {path} from {backup}",
                                           path=skills_path, backup=backups["skills"]))
                return 0, ([ERROR + t("write failed ({error}), manifests restored from backups",
                                            error=exc)]
                           + [f"{ERROR}{note}" for note in restore_notes]), {}
    except OSError as exc:
        return 0, [ERROR + t("write failed ({error}), manifests untouched",
                                   error=exc)], {}
    problems = facade._revalidate(vault_data, home)
    if problems:
        restore_failures = []
        for key, backup in backups.items():
            if not facade._restore(skills_path if key == "skills" else mcp_path, backup):
                restore_failures.append(t("could not restore {path} from {backup}",
                                          path=skills_path if key == "skills" else mcp_path,
                                          backup=backup))
        restored = t("edits rolled back, manifests restored from {backups}",
                     backups=", ".join(str(b) for b in backups.values()))
        return 0, [ERROR + restored, *problems,
                   *(f"{ERROR}{note}" for note in restore_failures)], {}
    return 1, [t("Backups kept next to the manifests: {backups}",
                 backups=", ".join(str(b) for b in backups.values()))], backups


def _rollback_bump(skills_path: Path, mcp_path: Path, backups: dict[str, Path]) -> list[str]:
    """Restores both manifests from backup. A failed restore is
    reported loudly: claiming a rollback that did not happen would
    be worse than the failure itself."""
    failures = []
    for key in ("skills", "mcp"):
        backup = backups.get(key)
        if backup is not None and not _facade()._restore(
                skills_path if key == "skills" else mcp_path, backup):
            failures.append(t("could not restore {path} from {backup}",
                              path=skills_path if key == "skills" else mcp_path,
                              backup=backup))
    return failures


def _revalidate(vault_data: Path, home: Path | None) -> list[str]:
    from nexgen_core.config import ConfigError, load_mcp_manifest, load_skills_manifest
    from nexgen_core.skills import SkillMaterializer

    problems: list[str] = []
    try:
        load_skills_manifest(skills_manifest(vault_data))
    except ConfigError as exc:
        problems.append(str(exc))
    try:
        load_mcp_manifest(mcp_manifest(vault_data))
    except ConfigError as exc:
        problems.append(str(exc))
    if not problems:
        mat = SkillMaterializer(vault_data=vault_data, home=home)
        problems.extend(mat.validate_manifest())
    return problems
