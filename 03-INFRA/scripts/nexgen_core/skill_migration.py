#!/usr/bin/env python3
"""Quarantine of legacy eager skill views that sit in the discovery roots.

Old installations put third-party skills directly under the folders a runtime
discovers on its own. The recurring guard must not delete or silently move
them, and must not take back a view the manifest still justifies: this module
owns that one rule and preserves everything else in a local, non-indexed
quarantine. It knows nothing about how views are created.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.i18n import t  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.skill_sources import SkillEntry, is_foreign_skill  # noqa: E402


def migrate_legacy(
    *,
    library_dir: Path,
    active_dir: Path,
    codex_dir: Path,
    claude_dir: Path,
    opencode_dirs: tuple[Path, ...],
    dirs_by_target: dict[str, tuple[Path, ...]],
    entries: dict[str, SkillEntry],
    apply: bool,
) -> list[str]:
    """Quarantines legacy eager views outside the discovery roots.

    Port of skills-sync.py --migrate-legacy from the release: old
    installations put third-party skills directly under the discovery
    roots. The recurring guard must not delete or silently move them;
    --migrate-legacy preserves them in a local, non-indexed quarantine.
    """
    actions: list[str] = []
    views = {
        "shared": (active_dir,),
        "codex": (codex_dir,),
        "claude": (claude_dir,),
        "opencode": opencode_dirs,
    }
    legacy_root = library_dir / "legacy"
    for scope, roots in views.items():
        for root in roots:
            if not root.is_dir() or root.is_symlink():
                continue
            # Which runtimes read this folder: a tuple, because one directory
            # can be the native view of more than one runtime.
            targets = tuple(target for target, dirs in dirs_by_target.items() if root in dirs)
            for candidate in sorted(root.iterdir()):
                if candidate.name.startswith(".") or candidate.name == "INDEX.md":
                    continue
                if is_foreign_skill(candidate.name):
                    # Orca's skill lives in the same discovery root and is Orca's to update:
                    # quarantining it here would silently uninstall it.
                    continue
                body = candidate / "SKILL.md" if candidate.is_dir() else candidate
                if not body.is_file():
                    continue
                managed = library_dir / candidate.name
                spec = entries.get(candidate.name)
                # One rule per scope, mirroring what materialize() creates: a
                # native view exists for every manifest skill naming that runtime
                # in targets (the shared catalog is the exposure-only exception).
                # The target comes from the folder, so the retired codex root --
                # which no runtime reads any more -- keeps nothing.
                expected = (
                    (scope == "shared" and spec is not None)
                    or (spec is not None and bool(set(targets) & set(spec.targets or [])))
                )
                prefix = f"legacy/{scope}/{candidate.name}"
                if expected and (managed.exists() or managed.is_symlink()):
                    actions.append(t("{prefix}: managed view kept", prefix=prefix))
                    continue
                destination = legacy_root / scope / candidate.name
                if destination.exists() or destination.is_symlink():
                    actions.append(t("{prefix}: destination already exists, view left untouched", prefix=prefix))
                    continue
                if not apply:
                    actions.append(t("{prefix}: would be quarantined outside the discovery roots", prefix=prefix))
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(candidate), str(destination))
                actions.append(t("{prefix}: quarantined outside the discovery roots", prefix=prefix))
    return actions
