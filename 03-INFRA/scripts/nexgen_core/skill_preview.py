"""What `skills sync` would do, read from disk: nothing is created, fetched or removed.

It follows the order of `SkillMaterializer.materialize`: library entries, native views, views no longer
declared, the index. A download is named, never made, so the content a new pin brings is not compared.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core import skill_manifest as _manifest
from nexgen_core.i18n import t
from nexgen_core.skill_index import render_index
from nexgen_core.skill_sources import is_foreign_skill, same_tree_content


def index_is_stale(mat) -> bool:
    """Whether INDEX.md differs from what the manifest would write."""
    index = mat.active_dir / "INDEX.md"
    return not index.is_file() or index.read_text(encoding="utf-8") != render_index(mat.load_manifest())


def _differs(source: Path | None, destination: Path) -> bool:
    if not destination.exists():
        return True
    if source is None or destination.is_symlink():
        return False
    return not same_tree_content(source, destination)


def _library_line(mat, name: str, entry) -> str:
    """The step the library needs for one skill, or an empty string."""
    destination = mat.library_dir / name
    if entry.source_path and entry.source_path.is_dir():
        wanted = _differs(entry.source_path, destination)
    elif entry.origin in ("github", "installer"):
        pin = (entry.commit if entry.origin == "github" else entry.version) or ""
        wanted = not destination.is_dir() or mat.fetcher._installed_versions().get(name) != pin
    else:
        return ""
    return t("would materialize '{name}' into the library", name=name) if wanted else ""


def _view_lines(mat, name: str, entry) -> list[str]:
    if entry.origin == "upstream":
        return []
    return [
        t("would create the view of '{name}' for {target}", name=name, target=target)
        for target in entry.targets
        if any(not (folder / name).exists() for folder in mat.dirs_by_target.get(target, ()))
    ]


def _stale(mat, candidate: Path, folder: Path, skills: dict) -> bool:
    """Whether this view is the engine's own and no longer declared for the folder."""
    if is_foreign_skill(candidate.name):
        return False
    source = mat.library_dir / candidate.name
    if not source.exists() and not source.is_symlink():
        return candidate.is_symlink() and not candidate.exists()
    entry = skills.get(candidate.name)
    if entry is not None and set(mat._targets_of(folder)) & set(entry.targets or []):
        return False
    if candidate.is_symlink() and candidate.resolve() == source.resolve():
        return True
    return candidate.is_dir() and same_tree_content(source, candidate)


def _removal_lines(mat, skills: dict) -> list[str]:
    return [
        t("would remove the view of '{name}' from {folder}", name=candidate.name, folder=folder)
        for folder in mat.discovery_dirs if folder.is_dir()
        for candidate in sorted(folder.iterdir()) if _stale(mat, candidate, folder, skills)
    ]


def preview(mat, *, migrate_legacy: bool = False) -> list[str]:
    """One line per change `skills sync` would make; empty when there is nothing to do."""
    skills = mat.load_manifest()
    lines: list[str] = []
    for name, entry in _manifest.desired(skills).items():
        library = _library_line(mat, name, entry)
        lines.extend([library] if library else [])
        lines.extend(_view_lines(mat, name, entry))
    lines.extend(_removal_lines(mat, skills))
    if migrate_legacy:
        lines.extend(mat.migrate_legacy(apply=False))
    if index_is_stale(mat):
        lines.append(t("would regenerate the skill index"))
    return lines
