#!/usr/bin/env python3
"""Skill materialization and sync for NeXgen Engine v2.

Handles the 4 skill origins:
1. vault: owned by the user, carried by Git in the private data.
2. engine: owned by the product, read from the installed engine without duplication.
3. github: third-party, pinned to an immutable commit and cloned/fetched.
4. installer: third-party with a dedicated installer, pinned to a version.

Maintains the non-discovered library (~/.agents/skill-library/) and the native views for the 5 CLIs.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import sys
from pathlib import Path

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.action_notes import ERROR, WARN, is_error  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.config import (  # noqa: E402
    SKILL_EXPOSURES,
    SKILL_ORIGINS,
    SKILL_TARGETS,
    load_skills_manifest,
)
from nexgen_core.i18n import t  # noqa: E402
from nexgen_core.marks import safe_mark as _safe_mark  # noqa: E402
from nexgen_core.paths import opencode_skills_dir, resolve_engine_root, resolve_home, resolve_vault_data, skills_manifest  # noqa: E402
from nexgen_core.skill_index import write_index  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.skill_sources import (  # noqa: E402
    COMMIT_SHA_RE,
    SkillEntry,
    SkillFetcher,
    github_skill_source,
    is_safe_skill_name,
    make_link_or_copy,
    same_tree_content,
    unsafe_skill_notes,
)

IS_WINDOWS = platform.system() == "Windows"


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
    except (OSError, yaml.YAMLError, UnicodeDecodeError, ValueError, TypeError, AttributeError):
        return ""
    return ""


class SkillMaterializer:
    """Materializes the skill library and generates the native views for the CLIs."""

    def __init__(
        self,
        vault_data: Path | None = None,
        engine_root: Path | None = None,
        home: Path | None = None,
    ) -> None:
        self.home = resolve_home(home)
        _v = resolve_vault_data(self.home, vault_data)
        self.vault_data = _v
        self.engine_root = resolve_engine_root(self.home, engine_root)
        self.fetcher = SkillFetcher(home=self.home)

        self.library_dir = self.home / ".agents" / "skill-library"
        self.active_dir = self.home / ".agents" / "skills"
        self.claude_dir = self.home / ".claude" / "skills"
        self.gemini_dir = self.home / ".gemini" / "antigravity-cli" / "skills"
        self.gemini_config_dir = self.home / ".gemini" / "config" / "skills"
        self.gemini_legacy_dir = self.home / ".gemini" / "skills"
        # Codex reads user skills from `~/.codex/skills`: `codex debug prompt-input`
        # lists it as its own root (verified on codex-cli 0.155.1, 2026-11-15). The
        # Codex/ChatGPT app is documented to read the shared `~/.agents/skills`, which
        # is why both folders are written: one extra link, and neither version of the
        # app is left with no skill at all.
        self.codex_dir = self.home / ".codex" / "skills"
        self.opencode_dir = self.home / ".opencode" / "skills"
        # OpenCode V2 discovers `~/.config/opencode/skills` natively (plus
        # `~/.agents/skills` and `~/.claude/skills`); the legacy
        # `~/.opencode/skills` stays as a view target so machines that still
        # carry it keep working, but new views land native. The path comes from
        # `paths`, which honors XDG_CONFIG_HOME; this used to ignore it.
        self.opencode_native_dir = opencode_skills_dir(self.home)

        #: Le cartelle da cui i runtime scoprono le skill da soli. Un
        #: installer di terze parti ci lascia la propria copia, e da lì viene
        #: caricata sempre: è il contrario di pigra. Il motore la sposta.
        #: OpenCode, OpenClaw e Codex leggono la stessa `~/.agents/skills`: un
        #: target può quindi condividere la cartella con un altro, e una skill
        #: resta in vita finché almeno uno dei due la nomina.
        self.dirs_by_target: dict[str, tuple[Path, ...]] = {
            "claude": (self.claude_dir,),
            "antigravity": (self.gemini_dir, self.gemini_config_dir, self.gemini_legacy_dir),
            "codex": (self.active_dir, self.codex_dir),
            "opencode": (self.active_dir, self.opencode_dir, self.opencode_native_dir),
            "openclaw": (self.active_dir,),
        }

        #: Every folder a runtime discovers on its own: the pruning pass looks at all
        #: of them, and takes back only the views the engine itself left behind.
        self.discovery_dirs = (
            self.active_dir, self.claude_dir, self.gemini_dir,
            self.gemini_config_dir, self.gemini_legacy_dir,
            self.codex_dir, self.opencode_dir, self.opencode_native_dir,
        )

        #: Claude Code reads its skills from the native plugin (`plugin_claude`) when this
        #: installation opted in: a link here would load every skill twice, so the folder
        #: stops being a Claude target and the pruning pass takes its links back.
        from nexgen_core.plugin_claude import installed as claude_runs_as_a_plugin

        self.claude_plugin = claude_runs_as_a_plugin(self.home, self.vault_data)
        self.dirs_by_target["claude"] = () if self.claude_plugin else (self.claude_dir,)

    def load_manifest(self) -> dict[str, SkillEntry]:
        manifest_file = skills_manifest(self.vault_data)
        if not manifest_file.is_file():
            return {}

        data = load_skills_manifest(manifest_file)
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
                entry.source_path = self.vault_data / "03-INFRA" / "agent-universal-layer" / "skills" / name
            elif entry.origin == "engine":
                entry.source_path = self.engine_root / "agent-universal-layer" / "skills" / name

            # Fallback to SKILL.md frontmatter description when not explicitly declared in manifest
            if not entry.description:
                for candidate in (
                    self.library_dir / name / "SKILL.md",
                    self.library_dir / f"{name}.md",
                    (entry.source_path / "SKILL.md") if entry.source_path else None,
                    entry.source_path if entry.source_path and entry.source_path.suffix == ".md" else None,
                ):
                    if candidate and candidate.is_file():
                        desc = _extract_frontmatter_description(candidate)
                        if desc:
                            entry.description = desc
                            break

            skills[name] = entry

        return skills

    def _belongs_here(self, entry: SkillEntry) -> bool:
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

    def validate_manifest(self) -> list[str]:
        """Checks the manifest without writing anything, and says what's wrong.

        Meant to catch an error before the guard cycle runs into it: a skill
        declared without a source, a pin that isn't a commit, a name that
        can't become a folder.
        """
        problems: list[str] = []
        manifest_file = skills_manifest(self.vault_data)
        if not manifest_file.is_file():
            return [t("The skills manifest doesn't exist: {path}", path=manifest_file)]

        for name, entry in self.load_manifest().items():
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
                        t("'{name}': pin '{commit}' is not a full 40-character commit", name=name, commit=entry.commit)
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

    def _targets_of(self, directory: Path) -> tuple[str, ...]:
        """Which runtimes read this directory.

        A tuple, not one name: `~/.agents/skills` is the native view of more than
        one runtime, so asking "whose view is it" and taking the first answer
        would delete a skill another runtime still declares.
        """
        return tuple(target for target, dirs in self.dirs_by_target.items() if directory in dirs)

    def _view_label(self, directory: Path) -> str:
        """How a view is named in a message: every runtime that reads it."""
        return "/".join(self._targets_of(directory)) or directory.name

    def _remove_stale_views(self, skills: dict[str, SkillEntry]) -> list[str]:
        """Takes back a view that is no longer declared.

        Only views for skills that left the manifest entirely — or that
        never named this runtime in targets — are removed. A declared
        skill keeps its views whatever its exposure: exposure routes
        loading (INDEX.md + on-demand reads), never discovery. Pruning
        declared skills made them silently unreachable, which is how
        skills kept "disappearing" after every sync.
        Only views the engine itself created are touched — a folder that does
        not come from the library is someone else's and stays where it is.
        """
        actions: list[str] = []
        for directory in self.discovery_dirs:
            if not directory.is_dir():
                continue
            for candidate in sorted(directory.iterdir()):
                try:
                    name = candidate.name
                    lib_source = self.library_dir / name
                except OSError:
                    continue
                try:
                    if candidate.is_symlink():
                        try:
                            candidate.resolve()
                        except RuntimeError:
                            # Symlink loop: a single corrupt link must not take
                            # down the whole skills phase.
                            continue
                        try:
                            lib_source.resolve()
                        except (OSError, RuntimeError):
                            pass
                except OSError:
                    continue
                if not lib_source.is_dir() and not lib_source.is_symlink() and not lib_source.is_file():
                    # No library entry at all: a dangling view-symlink that
                    # still points at the library path is ours and safe to
                    # take back (its target is already gone). Anything else
                    # (a real folder, a foreign link) may hold someone's
                    # work: reported by the orphans check, never touched.
                    if candidate.is_symlink():
                        try:
                            raw_target = Path(os.readlink(candidate))
                            target = raw_target if raw_target.is_absolute() else candidate.parent / raw_target
                            points_at_library = target.resolve() == lib_source.resolve()
                        except (OSError, RuntimeError):
                            continue
                        if points_at_library:
                            try:
                                candidate.unlink()
                            except OSError:
                                continue
                            actions.append(t("Skill '{name}' removed with its library entry for {target}",
                                             name=name, target=self._view_label(directory)))
                    continue
                entry = skills.get(name)
                if entry is None:
                    wanted = False
                else:
                    # `any`, not "the one runtime this folder belongs to": a
                    # folder shared by two runtimes stays while either declares
                    # the skill, and pruning on the first match deleted a view
                    # the same cycle had just created for the other.
                    wanted = bool(set(self._targets_of(directory)) & set(entry.targets or []))
                if wanted:
                    continue
                try:
                    ours = candidate.is_symlink() and candidate.resolve() == lib_source.resolve()
                except (OSError, RuntimeError):
                    continue
                if not ours and not same_tree_content(lib_source, candidate):
                    continue  # copia divergente: potrebbe contenere lavoro altrui
                try:
                    if candidate.is_symlink() or candidate.is_file():
                        candidate.unlink()
                    else:
                        shutil.rmtree(candidate)
                except OSError:
                    continue
                if directory == self.claude_dir and self.claude_plugin:
                    actions.append(t("Skill '{name}': the Claude view moved into the plugin", name=name))
                else:
                    actions.append(t("Skill '{name}' is lazy again for {target}",
                                     name=name, target=self._view_label(directory)))
        return actions

    def desired(self) -> dict[str, SkillEntry]:
        """The manifest entries that concern whoever is using this machine, by name.

        The one public name for the filter `_collect_desired` applies: a second component
        that needs to know which skills exist here (the native plugin) must not re-derive
        `scope` and `owner` on its own.
        """
        return self._collect_desired(self.load_manifest())

    def _collect_desired(self, skills: dict[str, SkillEntry]) -> dict[str, SkillEntry]:
        """Which manifest entries concern whoever is using this machine, and can be written.

        The name check lives here, and only here, because this dict is the one
        list every writer reads (`_write_views`, the Claude plugin's `desired()`).
        """
        return {name: entry for name, entry in skills.items()
                if is_safe_skill_name(name) and self._belongs_here(entry)}

    def _write_views(
        self, desired: dict[str, SkillEntry], apply: bool, allow_installer_exec: bool
    ) -> tuple[int, list[str]]:
        """Materializes library entries and native views for the desired skills."""
        actions: list[str] = []
        changes = 0
        for name, entry in desired.items():
            lib_dest = self.library_dir / name

            # If the local source exists, link it into the library
            if entry.source_path and entry.source_path.is_dir():
                if apply:
                    try:
                        linked = make_link_or_copy(entry.source_path, lib_dest)
                    except OSError as exc:
                        actions.append(ERROR + t(
                            "skill '{name}': {error} (the other skills still materialize)",
                            name=name, error=exc,
                        ))
                        continue
                    if linked:
                        changes += 1
                        actions.append(t("Linked skill '{name}' into the library", name=name))
            elif entry.origin == "github" and entry.repo and entry.commit:
                cache_dir = self.home / ".agents" / "cache" / "github-skills" / name
                if not COMMIT_SHA_RE.match(entry.commit):
                    actions.append(ERROR + t(
                        "github skill '{name}': pin '{commit}' is not a full "
                        "40-character commit, skipping the entry",
                        name=name, commit=entry.commit,
                    ))
                    continue

                clone_success = False
                if apply:
                    clone_success, problem = self.fetcher.ensure_github_checkout(cache_dir, entry)
                    if problem:
                        actions.append(problem)

                if clone_success and apply:
                    source = github_skill_source(cache_dir, entry)
                    try:
                        linked = make_link_or_copy(source, lib_dest)
                    except OSError as exc:
                        actions.append(ERROR + t(
                            "skill '{name}': {error} (the other skills still materialize)",
                            name=name, error=exc,
                        ))
                        continue
                    if linked:
                        changes += 1
                        actions.append(t("Linked github skill '{name}' into the library", name=name))
                    # Record the materialized pin even when the link was
                    # already current: without this the doctor cannot tell a
                    # fresh pin from a failed fetch that left stale bytes.
                    try:
                        self.fetcher._record_installed_version(name, entry.commit or "")
                    except OSError as exc:
                        actions.append(ERROR + str(exc))
                        continue

            elif entry.origin == "installer" and apply:
                if not allow_installer_exec:
                    try:
                        recorded = self.fetcher._installed_versions().get(name)
                    except OSError:
                        recorded = None
                    if recorded == (entry.version or "") and lib_dest.is_dir():
                        # Already at this pin: views below are refreshed
                        # silently, no per-cycle warning noise.
                        pass
                    elif not lib_dest.is_dir():
                        actions.append(WARN + t(
                            "skill '{name}': installer execution deferred to explicit skills-sync (version {version})",
                            name=name, version=entry.version,
                        ))
                        continue
                    else:
                        actions.append(WARN + t(
                            "skill '{name}': version {version} needs explicit skills-sync, keeping previous bytes",
                            name=name, version=entry.version,
                        ))
                        # Stale bytes: still refresh views so the skill stays
                        # reachable, but never record the new pin here.
                        pass
                else:
                    installed, note = self.fetcher.install_third_party(entry, lib_dest, self.discovery_dirs)
                    if note:
                        actions.append(note)
                        if installed:
                            changes += 1
                    if not installed:
                        continue

            elif entry.origin == "upstream":
                # Inventoried only, by design: the upstream installer owns
                # the bytes (per-provider rendered variants, not
                # vendorizable). Nothing to materialize; the doctor
                # verifies the declared deps offline-safe.
                continue

            # Active view generation: every declared skill with materialized
            # library content gets native views in the runtimes it names.
            # Exposure does not gate discovery — a declared skill is always
            # reachable; INDEX.md + on-demand reads route the loading, and
            # the updater keeps third-party pins current.
            if lib_dest.is_dir() and apply:
                for target in entry.targets:
                    target_dirs = list(self.dirs_by_target.get(target, ()))

                    for tdir in target_dirs:
                        dest = tdir / name
                        try:
                            linked = make_link_or_copy(lib_dest, dest)
                        except OSError as exc:
                            actions.append(ERROR + t(
                                "skill '{name}': {error} (the other skills still materialize)",
                                name=name, error=exc,
                            ))
                            continue
                        if linked:
                            changes += 1
                            actions.append(t("Created active view '{name}' for {target}", name=name, target=target))
        return changes, actions

    def materialize(self, apply: bool = True, allow_installer_exec: bool = True) -> tuple[int, list[str]]:
        """Materializes every skill into the library and creates the native views."""
        skills = self.load_manifest()
        actions: list[str] = []
        changes = 0

        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.active_dir.mkdir(parents=True, exist_ok=True)

        actions.extend(unsafe_skill_notes(skills))
        desired = self._collect_desired(skills)
        written, write_actions = self._write_views(desired, apply, allow_installer_exec)
        changes += written
        actions.extend(write_actions)

        if apply:
            actions.extend(self._remove_stale_views(skills))

        # Regenerates INDEX.md
        if apply:
            self.generate_index(skills)

        return changes, actions

    def generate_index(self, skills: dict[str, SkillEntry] | None = None) -> Path:
        """Generates the ~/.agents/skills/INDEX.md file with the index of every skill.

        The page itself belongs to `nexgen_core.skill_index`: this method only
        decides which manifest it is built from.
        """
        return write_index(self.active_dir, skills if skills is not None else self.load_manifest())

    def migrate_legacy(self, apply: bool = True) -> list[str]:
        """Quarantines legacy eager views outside the discovery roots.

        Port of skills-sync.py --migrate-legacy from the release: old
        installations put third-party skills directly under the discovery
        roots. The recurring guard must not delete or silently move them;
        --migrate-legacy preserves them in a local, non-indexed quarantine.
        """
        skills = self.load_manifest()
        actions: list[str] = []
        views = {
            "shared": self.active_dir,
            "codex": self.codex_dir,
            "claude": self.claude_dir,
            "opencode": (self.opencode_dir, self.opencode_native_dir),
        }
        legacy_root = self.library_dir / "legacy"
        for scope, roots in views.items():
            if isinstance(roots, Path):
                roots = (roots,)
            for root in roots:
                actions.extend(self._migrate_legacy_root(scope, root, skills, legacy_root, apply))
        return actions

    def _migrate_legacy_root(
        self,
        scope: str,
        root: Path,
        skills: dict[str, SkillEntry],
        legacy_root: Path,
        apply: bool,
    ) -> list[str]:
        """Quarantines one discovery root's unmanaged views (see
        :meth:`migrate_legacy`). Split out so every runtime root --
        including the two OpenCode ones -- shares the exact same rule."""
        actions: list[str] = []
        if not root.is_dir() or root.is_symlink():
            return actions
        for entry in sorted(root.iterdir()):
            if entry.name.startswith(".") or entry.name == "INDEX.md":
                continue
            body = entry / "SKILL.md" if entry.is_dir() else entry
            if not body.is_file():
                continue
            managed = self.library_dir / entry.name
            spec = skills.get(entry.name)
            # One rule per scope, mirroring what materialize() creates: a
            # native view exists for every manifest skill naming that runtime
            # in targets (the shared catalog is the exposure-only exception).
            # The target comes from the folder, so the retired codex root --
            # which no runtime reads any more -- keeps nothing.
            expected = (
                (scope == "shared" and spec is not None)
                or (spec is not None and bool(set(self._targets_of(root)) & set(spec.targets or [])))
            )
            prefix = f"legacy/{scope}/{entry.name}"
            if expected and (managed.exists() or managed.is_symlink()):
                actions.append(t("{prefix}: managed view kept", prefix=prefix))
                continue
            destination = legacy_root / scope / entry.name
            if destination.exists() or destination.is_symlink():
                actions.append(t("{prefix}: destination already exists, view left untouched", prefix=prefix))
                continue
            if not apply:
                actions.append(t("{prefix}: would be quarantined outside the discovery roots", prefix=prefix))
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(entry), str(destination))
            actions.append(t("{prefix}: quarantined outside the discovery roots", prefix=prefix))
        return actions


def main(argv: list[str] | None = None) -> int:
    """Entrypoint for `skills-sync` and `agent-skill`."""
    if argv is None:
        argv = sys.argv[1:]

    mat = SkillMaterializer()

    if not argv or argv[0] in ("-h", "--help"):
        print(t(
            "Usage: agent-skill [list|find|show|path] <arguments>\n"
            "       skills-sync [apply|index|validate] [--migrate-legacy]"
        ))
        return 0

    # Normalizes the release-style flags (--apply, --index, --migrate-legacy)
    # at any position, while also accepting the v2 positional form.
    argv_l = [a.lower() for a in argv]
    flag_apply = any(a in ("--apply", "--sync") for a in argv_l)
    flag_index = "--index" in argv_l
    flag_migrate = "--migrate-legacy" in argv_l
    positional = [a for a in argv if not a.startswith("-")]

    cmd = positional[0].lower() if positional else ""
    ok_mark = _safe_mark("✓")
    err_mark = _safe_mark("✗")

    if cmd in ("apply", "sync") or flag_apply:
        changes, actions = mat.materialize(apply=True)
        failed = [a for a in actions if is_error(a)]
        for act in actions:
            print(f"  {err_mark if is_error(act) else ok_mark} {act}")
        if flag_migrate:
            for act in mat.migrate_legacy(apply=True):
                print(f"  {ok_mark} {act}")
        if failed:
            print(
                t("{failed} of {total} skills were not synced.", failed=len(failed), total=changes + len(failed)),
                file=sys.stderr,
            )
            return 1
        print(t("Skills synced successfully ({count} changes applied).", count=changes))
        return 0

    elif cmd == "validate":
        problems = mat.validate_manifest()
        for problem in problems:
            print(f"  {_safe_mark('✗', sys.stderr)} {problem}", file=sys.stderr)
        if problems:
            print(t("Skills manifest: {count} problems.", count=len(problems)), file=sys.stderr)
            return 1
        print(t("Skills manifest: no problems."))
        return 0

    elif cmd == "index" or flag_index:
        idx = mat.generate_index()
        print(t("Index generated at {path}", path=idx))
        return 0

    elif cmd == "bump":
        from nexgen_core.thirdparty_bump import bump_batch

        return bump_batch()

    elif cmd == "list":
        for name, s in sorted(mat.load_manifest().items()):
            print(f"{name}\t{s.description or '-'}")
        return 0

    elif cmd == "find":
        terms = [term.lower() for term in positional[1:] if term.strip()]
        if not terms:
            print(t("Usage: agent-skill find <term> [term...]"), file=sys.stderr)
            return 2
        found = False
        for name, s in sorted(mat.load_manifest().items()):
            haystack = f"{name} {s.description or ''}".lower()
            if all(term in haystack for term in terms):
                print(f"{name}\t{s.description or '-'}")
                found = True
        if not found:
            print(t("No managed skill matches: {terms}", terms=" ".join(terms)), file=sys.stderr)
            return 1
        return 0

    elif cmd in ("show", "path"):
        if len(positional) < 2:
            print(t("Usage: agent-skill {cmd} <skill-name>", cmd=cmd), file=sys.stderr)
            return 2
        name = positional[1]
        if not is_safe_skill_name(name):
            print(
                t(
                    "'{name}' is not a valid skill name: letters, digits, "
                    "dots, hyphens and underscores are allowed.",
                    name=name,
                ),
                file=sys.stderr,
            )
            return 2
        body_file = mat.library_dir / name / "SKILL.md"
        if not body_file.is_file():
            body_file = mat.library_dir / f"{name}.md"
        if body_file.is_file():
            print(body_file.read_text(encoding="utf-8") if cmd == "show" else body_file)
            return 0
        print(_missing_skill_hint(mat, name), file=sys.stderr)
        return 1

    print(
        t(
            "Unrecognized command: {cmd}\n"
            "Usage: agent-skill [list|find|show|path] or skills-sync [apply|index|validate] [--migrate-legacy]",
            cmd=cmd,
        ),
        file=sys.stderr,
    )
    return 1


def _missing_skill_hint(mat: SkillMaterializer, name: str) -> str:
    """Says why the skill is missing, distinguishing the two cases that matter."""
    manifest = skills_manifest(mat.vault_data)
    if not manifest.is_file():
        return t(
            "Skill '{name}' not available: the skills manifest doesn't exist yet "
            "({path}). Align this machine first.",
            name=name, path=manifest,
        )
    if name in mat.load_manifest():
        return t(
            "Skill '{name}' is declared in the manifest but hasn't been materialized yet. "
            "Run 'skills-sync apply'.",
            name=name,
        )
    return t("Skill '{name}' is not declared in the skills manifest.", name=name)


if __name__ == "__main__":
    sys.exit(main())
