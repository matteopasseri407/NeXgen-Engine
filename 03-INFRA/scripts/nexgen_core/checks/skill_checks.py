"""Consistency checks for the skill catalog and its views."""
from __future__ import annotations

from pathlib import Path

from nexgen_core.checks.mcp_shared import _allowlist_from_raw, _collect_dep_problems
from nexgen_core.config import load_skills_manifest
from nexgen_core.i18n import t
from nexgen_core.paths import skills_manifest
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.skill_manifest import belongs_here
from nexgen_core.skill_sources import is_foreign_skill
from nexgen_core.skills import SkillMaterializer, is_safe_skill_name


def check_skills_manifest(manifest_path: Path) -> CheckOutcome:
    """Check that skills.manifest.yaml is present and valid."""
    if not manifest_path.is_file():
        return CheckOutcome(
            id="skills.manifest_present",
            severity=Severity.BROKEN,
            message=t("The skills manifest '{manifest_path}' does not exist.", manifest_path=manifest_path),
            action=t("Create or restore skills.manifest.yaml from the templates."),
        )

    try:
        data = load_skills_manifest(manifest_path)
        skill_count = len(data.get("skills", {}))
        return CheckOutcome(
            id="skills.manifest_valid",
            severity=Severity.OK,
            message=t("Skills manifest valid with {count} skills declared", count=skill_count),
        )
    except Exception as exc:  # noqa: BLE001 - check failure is reported, never raises
        return CheckOutcome(
            id="skills.manifest_valid",
            severity=Severity.BROKEN,
            message=t("The skills manifest contains errors: {error}", error=exc),
            action=t("Fix the syntax of skills.manifest.yaml."),
        )


def check_skill_library_and_index(vault_data: Path, home: Path) -> CheckOutcome:
    """Check that the skill library and the INDEX.md index exist."""
    index_file = home / ".agents" / "skills" / "INDEX.md"
    mat = SkillMaterializer(vault_data=vault_data, home=home)

    def remedy() -> bool:
        mat.materialize(apply=True)
        return True

    if not index_file.is_file():
        return CheckOutcome(
            id="skills.index_present",
            severity=Severity.BROKEN,
            message=t("The skill catalog (~/.agents/skills/INDEX.md) is not present."),
            action=t("Run 'nexgen sync' to materialize the skills and regenerate the index."),
            remedy=remedy,
        )

    return CheckOutcome(
        id="skills.index_present",
        severity=Severity.OK,
        message=t("Skill catalog present and aligned"),
    )


#: Map of target -> SkillMaterializer attributes that hold the active view
#: for that runtime. Reuses exactly the same attributes that
#: SkillMaterializer.materialize() populates, so this map can't diverge
#: from where the views are actually written.
_TARGET_VIEW_ATTRS: dict[str, tuple[str, ...]] = {
    "claude": ("claude_dir",),
    "antigravity": ("gemini_dir", "gemini_config_dir", "gemini_legacy_dir"),
    # Codex reads user skills in `~/.codex/skills` (`codex debug prompt-input` lists it
    # as its root in codex-cli 0.155.1) and the shared `~/.agents/skills` for the app:
    # both hold its view, so both are checked.
    "codex": ("active_dir", "codex_dir"),
    "opencode": ("active_dir", "opencode_dir", "opencode_native_dir"),
    "openclaw": ("active_dir",),
    "dsh": ("active_dir",),
}


def _library_skill_entries(library_dir: Path) -> list[Path]:
    """Only the library entries that are actually skills: a safe name and
    (a symlink or a folder with SKILL.md). Excludes quarantine/legacy and
    accessory files like INDEX.md."""
    if not library_dir.is_dir():
        return []
    entries = []
    for p in sorted(library_dir.iterdir()):
        if not is_safe_skill_name(p.name):
            continue
        if p.is_symlink() or (p / "SKILL.md").is_file():
            entries.append(p)
    return entries


def check_skill_library_symlinks(home: Path) -> CheckOutcome:
    """Skill library entries must not be broken or self-referential
    symlinks. They are never removed automatically (the sync is additive by
    contract), so they must be reported for manual cleanup."""
    library_dir = home / ".agents" / "skill-library"
    entries = _library_skill_entries(library_dir)

    broken = [p.name for p in entries if p.is_symlink() and not p.exists()]
    if broken:
        return CheckOutcome(
            id="skills.library_symlinks",
            severity=Severity.BROKEN,
            message=t(
                "Skill library entry/entries with a broken or self-referential symlink: {entries}.",
                entries=", ".join(broken),
            ),
            action=t("Run 'nexgen sync' to regenerate the library; remove the entries manually if they stay broken."),
        )
    return CheckOutcome(
        id="skills.library_symlinks",
        severity=Severity.OK,
        message=t("No broken symlinks in the skill library"),
    )


def check_skills_out_of_manifest(vault_data: Path, home: Path) -> CheckOutcome:
    """Skills materialized in the library but absent from the manifest.

    They are never deleted (the sync is additive by contract) and they
    never block: the mismatch is reported as a WARN so an agent picks it
    up, while the human report stays quiet. A skill that is legitimately
    outside the manifest goes into the manifest's own `orphans_allowlist`
    rather than being reported forever.
    """
    mat = SkillMaterializer(vault_data=vault_data, home=home)
    library_dir = home / ".agents" / "skill-library"
    materialized = {p.name for p in _library_skill_entries(library_dir)}
    declared = set(mat.load_manifest().keys())

    stray = sorted(name for name in materialized - declared if not is_foreign_skill(name))
    if stray:
        allowed = _skills_orphans_allowlist(vault_data)
        visible = [name for name in stray if name not in allowed]
        if not visible:
            return CheckOutcome(
                id="skills.out_of_manifest",
                severity=Severity.OK,
                message=t("Out-of-manifest skills are all allowlisted ({count})", count=len(stray)),
            )
        return CheckOutcome(
            id="skills.out_of_manifest",
            severity=Severity.WARN,
            message=t("Skills materialized but not declared in the manifest: {skills}.", skills=", ".join(visible)),
            action=t("Adopt the useful skills by adding them to skills.manifest.yaml, or remove them manually from the library (the sync won't delete them on its own)."),
            detail=t("Allowlisted (not reported): {names}", names=", ".join(sorted(set(stray) - set(visible)))) if len(visible) != len(stray) else None,
        )
    return CheckOutcome(
        id="skills.out_of_manifest",
        severity=Severity.OK,
        message=t("No out-of-manifest skills to reconcile"),
    )


def _skills_orphans_allowlist(vault_data: Path) -> set[str]:
    """Skill names the manifest declares as legitimate outside itself."""
    path = skills_manifest(vault_data)
    if not path.is_file():
        return set()
    try:
        data = load_skills_manifest(path)
    except Exception:  # noqa: BLE001 - check failure is reported, never raises
        return set()
    return _allowlist_from_raw(data.get("raw"), path, coerce=True)


def check_skills_not_materialized(vault_data: Path, home: Path) -> CheckOutcome:
    """Every skill declared in the manifest must be materialized in the non-discovered library."""
    mat = SkillMaterializer(vault_data=vault_data, home=home)
    library_dir = home / ".agents" / "skill-library"

    def remedy() -> bool:
        mat.materialize(apply=True)
        return True

    declared = mat.load_manifest()
    # An upstream skill is inventoried only: its own installer owns the bytes,
    # so the engine never materializes it and must not report it missing.
    # A personal skill of another member belongs to that member's machine: the
    # one rule that decides this is `belongs_here`, the same one materialize() uses.
    missing = sorted(
        name for name, entry in declared.items()
        if entry.origin != "upstream" and belongs_here(entry)
        and not (library_dir / name / "SKILL.md").is_file()
    )

    if missing:
        return CheckOutcome(
            id="skills.declared_but_not_materialized",
            severity=Severity.BROKEN,
            message=t("Skills declared in the manifest but not materialized: {skills}.", skills=", ".join(missing)),
            action=t("Run 'nexgen sync' to materialize them."),
            remedy=remedy,
        )
    return CheckOutcome(
        id="skills.declared_but_not_materialized",
        severity=Severity.OK,
        message=t("All skills declared in the manifest are materialized"),
    )


def check_engine_starter_views(vault_data: Path, home: Path) -> CheckOutcome:
    """The manifest's starter commands (`origin: engine`, eager/core
    exposure) must exist as an active view in every CLI target they
    declare, not only in the library: they are the commands the user
    invokes directly (e.g. '/nexgen-doctor')."""
    mat = SkillMaterializer(vault_data=vault_data, home=home)

    def remedy() -> bool:
        mat.materialize(apply=True)
        return True

    starters = {
        name: entry
        for name, entry in mat.load_manifest().items()
        if entry.origin == "engine" and entry.exposure in ("eager", "core")
    }
    if not starters:
        return CheckOutcome(
            id="skills.engine_starter_views",
            severity=Severity.OK,
            message=t("No engine starter commands declared in the manifest"),
        )

    missing: list[str] = []
    for name, entry in starters.items():
        for target in entry.targets:
            for attr in _TARGET_VIEW_ATTRS.get(target, ()):
                view_dir = getattr(mat, attr) / name
                if not (view_dir / "SKILL.md").is_file():
                    missing.append(f"{name} ({target})")
                    break

    if missing:
        return CheckOutcome(
            id="skills.engine_starter_views",
            severity=Severity.BROKEN,
            message=t(
                "Engine starter command(s) not materialized as an active view: {commands}.",
                commands=", ".join(missing),
            ),
            action=t("Run 'nexgen sync' to regenerate the views."),
            remedy=remedy,
        )
    return CheckOutcome(
        id="skills.engine_starter_views",
        severity=Severity.OK,
        message=t("All engine starter commands are materialized as an active view"),
    )


def check_skill_engine_copies(vault_data: Path, home: Path, engine_root: Path) -> CheckOutcome:
    """A skill the engine ships must not live on as a frozen copy in the Vault.

    The copy is what every CLI runs, so the engine's next fix never reaches it and nothing says so. Identical
    copies are harmless today and wrong tomorrow: `--fix` hands them back to the engine. A copy that differs is
    reported by name and never touched without a person looking (it may hold something they wrote).
    """
    from nexgen_core import skill_adopt

    found = skill_adopt.candidates(vault_data, engine_root)
    if not found:
        return CheckOutcome(
            id="skills.engine_copies",
            severity=Severity.OK,
            message=t("No skill the engine ships is kept as a frozen copy in the Vault"),
        )
    same = [c.name for c in found if c.status == skill_adopt.SAME]
    changed = [c.name for c in found if c.status == skill_adopt.DIFFERS]

    def remedy() -> bool:
        outcomes = skill_adopt.adopt(None, home=home, vault_data=vault_data, engine_root=engine_root)
        return bool(same) and all(o.adopted for o in outcomes if o.name in same)

    parts = []
    if same:
        parts.append(t("identical to the engine's: {names}", names=", ".join(same)))
    if changed:
        parts.append(t("different from the engine's: {names}", names=", ".join(changed)))
    return CheckOutcome(
        id="skills.engine_copies",
        severity=Severity.WARN,
        message=t("Skills the engine ships are kept as copies in the Vault, so engine updates do not reach them ({parts}).", parts="; ".join(parts)),
        action=t("Run 'nexgen skills adopt --all' (identical ones) and look at the others with 'nexgen skills adopt'."),
        remedy=remedy if same else None,
    )


def check_skills_manifest_semantics(vault_data: Path, home: Path) -> CheckOutcome | None:
    """Semantic validation of the manifest (safe names, known origins,
    complete pins, source SKILL.md present): reuses
    SkillMaterializer.validate_manifest() instead of rewriting the same
    rules here."""
    manifest_file = skills_manifest(vault_data)
    if not manifest_file.is_file():
        return None  # already reported by check_skills_manifest

    mat = SkillMaterializer(vault_data=vault_data, home=home)
    problems = mat.validate_manifest()
    if problems:
        return CheckOutcome(
            id="skills.manifest_semantics",
            severity=Severity.BROKEN,
            message=t("{count} problem(s) in the skills manifest.", count=len(problems)),
            action=t("Fix the entries listed: {entries}", entries="; ".join(problems[:5])),
            detail="; ".join(problems),
        )
    return CheckOutcome(
        id="skills.manifest_semantics",
        severity=Severity.OK,
        message=t("Skills manifest is semantically valid"),
    )


def _compare_skill_pins(mat: SkillMaterializer, recorded: dict[str, str]) -> tuple[list[str], list[str]]:
    """Find stale and unrecorded pins in manifest order."""
    stale: list[str] = []
    unknown: list[str] = []
    for name, entry in mat.load_manifest().items():
        if entry.origin == "github":
            pin = entry.commit or ""
        elif entry.origin == "installer":
            pin = entry.version or ""
        else:
            continue
        if not pin:
            continue
        seen = recorded.get(name)
        if seen is None:
            unknown.append(name)
        elif seen != pin:
            stale.append(f"{name} (manifest {pin[:12]}, materialized {seen[:12]})")
    return stale, unknown


def check_skills_pin_freshness(vault_data: Path, home: Path) -> CheckOutcome:
    """The library must hold the manifest's pin, not a stale fetch's bytes.

    A failed github clone or installer leaves the previous version in the
    library while the manifest moved on; the presence check above still sees
    SKILL.md and reports green. The materializer records every successfully
    materialized pin, so a mismatch here names the stale skill instead.
    WARN, never a block: the old version still works, it is just not the
    declared one. `--fix` re-materializes.
    """
    from nexgen_core.skill_sources import SkillFetcher

    mat = SkillMaterializer(vault_data=vault_data, home=home)

    def remedy() -> bool:
        mat.materialize(apply=True)
        return True

    try:
        recorded = SkillFetcher(home=home)._installed_versions()
    except OSError:
        return CheckOutcome(
            id="skills.pin_freshness",
            severity=Severity.BROKEN,
            message=t("The skill version record cannot be read or is invalid."),
            action=t("Inspect and repair installed-skill-versions.json before syncing skills."),
        )
    stale, unknown = _compare_skill_pins(mat, recorded)

    if stale:
        return CheckOutcome(
            id="skills.pin_freshness",
            severity=Severity.WARN,
            message=t("Third-party skills materialized at an older pin than the manifest: {skills}.", skills=", ".join(sorted(stale))),
            action=t("Run 'nexgen sync' to fetch the declared pins."),
            remedy=remedy,
        )
    if unknown:
        return CheckOutcome(
            id="skills.pin_freshness",
            severity=Severity.WARN,
            message=t("Third-party skills with no recorded pin (freshness unknown until the next sync): {skills}.", skills=", ".join(sorted(unknown))),
            action=t("Run 'nexgen sync' once to record the materialized pins."),
            remedy=remedy,
        )
    return CheckOutcome(
        id="skills.pin_freshness",
        severity=Severity.OK,
        message=t("All pinned third-party skills match the manifest"),
    )


def check_skill_view_drift(vault_data: Path, home: Path) -> CheckOutcome:
    """A view must still hold the library's bytes, and the lock hash is how that is known.

    A view is a link to the library wherever the machine allows one, and a copy
    where it does not, so only a copy can drift: a skill edited in one runtime's
    folder, or a copy a failed sync left behind, still exists and still looks
    like the skill. Each library entry is hashed once, its copies beside it are
    compared, and a link is skipped without reading a byte because it is the
    library. The hash itself is the published `computedHash` of
    vercel-labs/skills (`skill_hash.py`): the same bytes are the same string on
    every machine, which is what makes the comparison portable.
    """
    from nexgen_core.skill_hash import skill_folder_hash

    mat = SkillMaterializer(vault_data=vault_data, home=home)
    # One folder for every view the materializer writes: `~/.agents/skills` is the
    # view of three runtimes at once, and hashing it three times would only make the
    # same answer slower. `_view_label` names all of them in the finding.
    view_dirs = sorted({directory for dirs in mat.dirs_by_target.values() for directory in dirs})
    drifted: list[str] = []
    for entry in _library_skill_entries(mat.library_dir):
        library_hash: str | None = None
        for directory in view_dirs:
            view = directory / entry.name
            if view.is_symlink() or not view.is_dir():
                continue
            if library_hash is None:
                library_hash = skill_folder_hash(entry)
            if skill_folder_hash(view) != library_hash:
                drifted.append(f"{entry.name} ({mat._view_label(directory)})")

    if drifted:
        return CheckOutcome(
            id="skills.view_drift",
            severity=Severity.WARN,
            message=t("Skill views that no longer hold the bytes of their library entry: {views}.",
                      views=", ".join(sorted(drifted))),
            action=t("Run 'nexgen sync': it rewrites the view from the library, and a copy "
                     "with an edit of yours is set aside with a backup first."),
        )
    return CheckOutcome(
        id="skills.view_drift",
        severity=Severity.OK,
        message=t("Every skill view holds the bytes of its library entry"),
    )


def check_skill_deps(manifest_path: Path, state_dir: Path) -> CheckOutcome:
    """Offline-safe check of the deps declared by skills (e.g. upstream ones).

    Same contract as MCP server deps: pins mandatory, verification local,
    provisioning lazy (the first load installs nothing here — skills are
    instruction sheets; their deps are CLIs and workspaces the model calls).
    A missing dependency is a WARN: it says what to install, it never fails
    the doctor.
    """
    try:
        data = load_skills_manifest(manifest_path)
    except Exception:  # noqa: BLE001 - check failure is reported, never raises
        return CheckOutcome(
            id="skills.deps",
            severity=Severity.UNDETERMINED,
            message=t("The skills manifest could not be read, so declared skill dependencies were not checked."),
        )

    problems = _collect_dep_problems(
        data.get("skills"), state_dir, label=lambda name: f"skill {name}"
    )

    if not problems:
        return CheckOutcome(
            id="skills.deps",
            severity=Severity.OK,
            message=t("All declared skill dependencies are satisfiable on this machine"),
        )
    return CheckOutcome(
        id="skills.deps",
        severity=Severity.WARN,
        message=t("Some declared skill dependencies are not satisfiable: {problems}", problems="; ".join(problems)),
        detail=t("npx pins need node on the machine; git pins need their pinned workspace provisioned (the first use provisions it)."),
    )
