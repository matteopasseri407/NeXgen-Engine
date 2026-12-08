#!/usr/bin/env python3
"""What the skills manifest declares: reading it, filtering it, checking it.

`skills.py` decides HOW a declared skill materializes (library, views, pruning);
this module owns WHAT is declared. It is the one place that turns the YAML into
`SkillEntry` objects, the one rule that says whether an entry concerns the person
using this machine, and the one list of every way a declaration can be wrong.
A second component that needs to know which skills exist here (the guard checks,
the Claude plugin) reads it through here instead of re-deriving `scope`, `owner`
or a source path on its own.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.config import (  # noqa: E402 - sys.path shim for cloned checkout
    SKILL_EXPOSURES,
    SKILL_ORIGINS,
    SKILL_TARGETS,
    load_skills_manifest,
)
from nexgen_core.i18n import t  # noqa: E402
from nexgen_core.paths import skills_manifest  # noqa: E402
from nexgen_core.skill_sources import (  # noqa: E402
    COMMIT_SHA_RE,
    SkillEntry,
    is_safe_skill_name,
)
from nexgen_core.spaces import node as spaces_node  # noqa: E402


def _extract_frontmatter_description(path: Path) -> str:
    """Extracts the description field from YAML frontmatter in a skill file."""
    if not path.is_file():
        return ""
    try:
        content = path.read_text(encoding="utf-8")
        match = re.match(r"\A---\s*\n(.*?)\n---\s*\n?", content, re.DOTALL)
        if match:
            loaded = yaml.safe_load(match.group(1))
            if isinstance(loaded, dict) and loaded.get("description"):
                desc = str(loaded["description"]).strip().replace("\n", " ")
                return " ".join(desc.split())
    except (OSError, yaml.YAMLError, UnicodeDecodeError, ValueError, TypeError, AttributeError):  # nexgen: allow reason="a skill file that cannot be read has no description: the caller keeps the manifest text"
        return ""
    return ""


def _engine_skill_dir(engine_root: Path, name: str) -> Path:
    """Where the installed engine keeps the folder of the skill it ships under this name."""
    return Path(engine_root) / "agent-universal-layer" / "skills" / name


def shipped_skills_root(engine_root: Path) -> Path | None:
    """The folder the installed engine ships its skills from, or None when that tree has none.

    None means "this is not an engine tree" (a wrong root, a half install), not "it ships nothing": retiring every
    `origin: engine` entry on a guess would hide a broken install behind a clean doctor.
    """
    root = Path(engine_root) / "agent-universal-layer" / "skills"
    return root if root.is_dir() else None


def retired_engine_entries(vault_data: Path, engine_root: Path) -> set[str]:
    """The `origin: engine` entries this engine no longer ships: its folder is gone from the installed tree.

    A release that drops a starter skill leaves every machine seeded before it declaring that skill: an update
    would then fail its own doctor on a manifest the engine itself wrote, and undo the merge. The manifest is the
    person's file and a machine that only reads the Vault may not commit to it, so the entry is never rewritten:
    it is left out when the manifest is read (`load_entries`) and the sync takes its library link and views back.
    One rule, in one place: a second reader deciding "is it shipped" is how the two answers drift apart.
    """
    if shipped_skills_root(engine_root) is None:
        return set()
    manifest_file = skills_manifest(vault_data)
    if not manifest_file.is_file():
        return set()
    declared = load_skills_manifest(manifest_file).get("skills") or {}
    return {
        name for name, raw in declared.items()
        if isinstance(raw, dict) and raw.get("origin") == "engine" and is_safe_skill_name(name)
        and not (_engine_skill_dir(engine_root, name) / "SKILL.md").is_file()
    }


def load_entries(vault_data: Path, engine_root: Path, library_dir: Path) -> dict[str, SkillEntry]:
    """The declared skills, resolved to a source path and a description."""
    manifest_file = skills_manifest(vault_data)
    if not manifest_file.is_file():
        return {}

    data = load_skills_manifest(manifest_file)
    shipped_root = shipped_skills_root(engine_root)
    role_skills = spaces_node.skills_allowed(vault_data)
    skills: dict[str, SkillEntry] = {}
    for name, raw in data.get("skills", {}).items():
        entry = SkillEntry(
            name=name,
            origin=raw.get("origin", "vault"),
            exposure=raw.get("exposure", "lazy"),
            scope=raw.get("scope", "shared"),
            owner=raw.get("owner"),
            targets=raw.get("targets", ["claude", "codex", "antigravity", "opencode"]),
            repo=raw.get("repo"),
            commit=raw.get("commit"),
            version=raw.get("version"),
            install=list(raw.get("install") or []),
            path=raw.get("path") or raw.get("sub"),
            description=raw.get("description", ""),
            deps=raw.get("deps") if isinstance(raw.get("deps"), dict) else None,
        )
        # Source path resolution
        if entry.origin == "vault":
            entry.source_path = vault_data / "03-INFRA" / "agent-universal-layer" / "skills" / name
        elif entry.origin == "engine":
            entry.source_path = _engine_skill_dir(engine_root, name)
            if (shipped_root is not None and is_safe_skill_name(name)
                    and not (entry.source_path / "SKILL.md").is_file()):
                # A skill this engine no longer ships: retired, not a manifest error (see
                # `retired_engine_entries`). Reporting it as missing is what used to stop an update.
                continue

        # Fallback to SKILL.md frontmatter description when not explicitly declared in manifest
        if not entry.description:
            for candidate in (
                library_dir / name / "SKILL.md",
                library_dir / f"{name}.md",
                (entry.source_path / "SKILL.md") if entry.source_path else None,
                entry.source_path if entry.source_path and entry.source_path.suffix == ".md" else None,
            ):
                if candidate and candidate.is_file():
                    desc = _extract_frontmatter_description(candidate)
                    if desc:
                        entry.description = desc
                        break

        if role_skills is not None and name not in role_skills:
            entry.targets, entry.withheld = [], True
        skills[name] = entry

    return skills


def belongs_here(entry: SkillEntry) -> bool:
    """Does this skill concern whoever is using this machine?

    `scope` and `owner` used to be read from the manifest and applied to
    nothing: a field you can set that has no effect is worse than a
    missing field, because it makes you think something was decided.

    On a single-operator install — no `AGENT_TEAM_MEMBER` declared —
    everything belongs to whoever is there, and nothing gets skipped.
    """
    if entry.scope != "personal":
        return True
    member = os.environ.get("AGENT_TEAM_MEMBER", "").strip()
    if not member:
        return True
    return entry.owner is None or entry.owner == member


def desired(entries: dict[str, SkillEntry]) -> dict[str, SkillEntry]:
    """Which manifest entries concern whoever is using this machine, and can be written.

    The name check lives here, and only here, because this dict is the one
    list every writer reads (`_write_views`, the Claude plugin's `desired()`).
    """
    return {name: entry for name, entry in entries.items()
            if is_safe_skill_name(name) and belongs_here(entry)}


def list_payload(home=None, vault_data=None, engine_root=None) -> dict[str, Any]:
    """The declared skills in the one shape a bot reads: origin, exposure, targets, library, pin.

    The rows come from `extensions`, which already answers provenance and pin
    for `nexgen info`, so the JSON list cannot drift from the dashboard. Sorted
    by name, as the human list is.
    """
    from nexgen_core import extensions
    from nexgen_core.config import ConfigError
    from nexgen_core.paths import resolve_engine_root, resolve_home, resolve_state_dir, resolve_vault_data

    resolved_home = resolve_home(home)
    vault = resolve_vault_data(resolved_home, vault_data)
    engine = resolve_engine_root(resolved_home, engine_root)
    upstream = extensions._Upstream(resolve_state_dir(resolved_home))
    rows, skills_error, _outside = extensions.skill_rows(vault, engine, resolved_home, upstream)
    if skills_error:
        raise ConfigError(skills_error)
    keys = ("name", "origin", "exposure", "targets", "in_library", "pin")
    return {"skills": [{key: row[key] for key in keys} for row in sorted(rows, key=lambda row: row["name"])]}


def validate_entries(entries: dict[str, SkillEntry], vault_data: Path) -> list[str]:
    """Checks the manifest without writing anything, and says what's wrong.

    Meant to catch an error before the guard cycle runs into it: a skill
    declared without a source, a pin that isn't a commit, a name that
    can't become a folder.
    """
    problems: list[str] = []
    manifest_file = skills_manifest(vault_data)
    if not manifest_file.is_file():
        return [t("The skills manifest doesn't exist: {path}", path=manifest_file)]

    for name, entry in entries.items():
        if not is_safe_skill_name(name):
            problems.append(t("'{name}': the name can't become a folder", name=name))
        if entry.origin not in SKILL_ORIGINS:
            problems.append(t("'{name}': unknown origin '{origin}'", name=name, origin=entry.origin))
        if entry.exposure not in SKILL_EXPOSURES:
            problems.append(t("'{name}': unknown exposure '{exposure}'", name=name, exposure=entry.exposure))
        unknown = [target for target in entry.targets if target not in SKILL_TARGETS]
        if unknown:
            problems.append(t("'{name}': unknown runtimes {runtimes}", name=name, runtimes=", ".join(unknown)))
        if entry.origin == "github":
            if not entry.repo:
                problems.append(t("'{name}': github origin without 'repo'", name=name))
            if not entry.commit:
                problems.append(t("'{name}': github origin without 'commit'", name=name))
            elif not COMMIT_SHA_RE.match(entry.commit):
                problems.append(
                    t(
                        "'{name}': the pin '{commit}' is not a full 40-character commit. "
                        "Put the full commit id in skills.manifest.yaml.",
                        name=name, commit=entry.commit,
                    )
                )
        if entry.origin == "installer" and not entry.version:
            problems.append(t("'{name}': installer origin without 'version'", name=name))
        if entry.origin == "upstream":
            # Inventoried only: the upstream installer owns the bytes.
            # The deps: block is the contract the doctor verifies.
            if not entry.deps:
                problems.append(t("'{name}': upstream origin without 'deps' (the pin the doctor verifies)", name=name))
            else:
                try:
                    from nexgen_core.provision import validate_deps
                    validate_deps(entry.deps, name)
                except Exception as exc:  # noqa: BLE001 - skill error is reported, never raises
                    problems.append(str(exc))
        if entry.origin in ("vault", "engine"):
            src = entry.source_path
            if src is None or not (src / "SKILL.md").is_file():
                problems.append(t("'{name}': missing SKILL.md file under {path}", name=name, path=src))
    return problems
