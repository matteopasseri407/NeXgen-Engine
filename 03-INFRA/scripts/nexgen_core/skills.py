#!/usr/bin/env python3
# nexgen: one-job reason="the skill materializer, the views it writes and the CLI that drives it: one object owns the library and its native views"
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
import shutil
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import skill_manifest as _manifest  # noqa: E402 - reading the manifest is its own job
from nexgen_core import skill_migration as _migration  # noqa: E402 - the legacy quarantine is its own job
from nexgen_core.action_notes import ERROR, WARN, is_error  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import t  # noqa: E402
from nexgen_core.marks import safe_mark as _safe_mark  # noqa: E402
from nexgen_core.paths import is_inside, opencode_skills_dir, resolve_engine_root, resolve_home, resolve_vault_data, skills_manifest  # noqa: E402
from nexgen_core.skill_index import write_index  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.skill_sources import (  # noqa: E402
    COMMIT_SHA_RE,
    SkillEntry,
    SkillFetcher,
    github_skill_source,
    is_foreign_skill,
    is_safe_skill_name,
    make_link_or_copy,
    same_tree_content,
    unsafe_skill_notes,
)

IS_WINDOWS = platform.system() == "Windows"


def _link_target(link: Path) -> Path | None:
    """Where a link points, as written, without requiring the target to exist.

    Windows answers `readlink` with the extended-length form (`\\\\?\\C:\\...`), which no path comparison here
    would match; the plain form is what the caller needs.
    """
    try:
        target = Path(os.readlink(link))
    except (OSError, ValueError):  # nexgen: allow reason="a file that is not a link has no target: the caller treats it as not ours"
        return None
    target = target if target.is_absolute() else link.parent / target
    text = str(target)
    return Path(text[4:]) if text.startswith("\\\\?\\") else target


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
        #: OpenCode, OpenClaw, DeepSeek Harness e Codex leggono la stessa `~/.agents/skills`: un
        #: target può quindi condividere la cartella con un altro, e una skill
        #: resta in vita finché almeno uno dei due la nomina.
        self.dirs_by_target: dict[str, tuple[Path, ...]] = {
            "claude": (self.claude_dir,),
            "antigravity": (self.gemini_dir, self.gemini_config_dir, self.gemini_legacy_dir),
            "codex": (self.active_dir, self.codex_dir),
            "opencode": (self.active_dir, self.opencode_dir, self.opencode_native_dir),
            "openclaw": (self.active_dir,),
            # `<agentsHome>/skills` is the user root DSH reads (rank 500, with `<dshHome>/skills` at 400).
            "dsh": (self.active_dir,),
        }

        #: Every folder a runtime discovers on its own: the pruning pass looks at all
        #: of them, and takes back only the views the engine itself left behind.
        self.discovery_dirs = (
            self.active_dir, self.claude_dir, self.gemini_dir,
            self.gemini_config_dir, self.gemini_legacy_dir,
            self.codex_dir, self.opencode_dir, self.opencode_native_dir,
        )

    def load_manifest(self) -> dict[str, SkillEntry]:
        """The declared skills, read from the manifest and resolved to their sources.

        The reading itself belongs to `nexgen_core.skill_manifest`: this is the
        class face that the checks and the CLI already call.
        """
        return _manifest.load_entries(self.vault_data, self.engine_root, self.library_dir)

    def validate_manifest(self) -> list[str]:
        """Checks the manifest without writing anything, and says what's wrong.

        Meant to catch an error before the guard cycle runs into it: a skill
        declared without a source, a pin that isn't a commit, a name that
        can't become a folder.
        """
        return _manifest.validate_entries(self.load_manifest(), self.vault_data)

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
                if is_foreign_skill(name):
                    # Orca installed it into the same discovery folder: pruning it here
                    # would take a skill away from the tool that owns it.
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
                actions.append(t("Skill '{name}' is lazy again for {target}",
                                 name=name, target=self._view_label(directory)))
        return actions

    def desired(self) -> dict[str, SkillEntry]:
        """The manifest entries that concern whoever is using this machine, by name.

        The one public name for the manifest filter: a second component that
        needs to know which skills exist here (the native plugin) must not
        re-derive `scope` and `owner` on its own.
        """
        return _manifest.desired(self.load_manifest())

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
                            "skill '{name}': its installer was not run (version {version}). Run 'nexgen skill sync' to install it",
                            name=name, version=entry.version,
                        ))
                        continue
                    else:
                        actions.append(WARN + t(
                            "skill '{name}': version {version} is not installed yet and the old one is kept. Run 'nexgen skill sync' to install it",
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

    def retire_engine_skills(self, skills: dict[str, SkillEntry]) -> list[str]:
        """Takes back the leftovers of an engine skill this engine no longer ships.

        A machine seeded by an older release still declares, links and shows `nexgen-council` or `vault-council`
        after the release that dropped them: the link in the library dangles, the views keep telling the agent to
        run a verb that is gone, and the doctor turns three checks BROKEN, which is what makes an update undo its
        own merge. `skills` is the manifest as read, so the retired names are already left out of it; here their
        views go first (the same rule the pruning uses, so a copy on Windows goes and a folder that is not ours
        stays), then the library entry, and only when it is a link into this engine's own skills folder: a folder
        or a link that points somewhere else may hold someone's work and is never touched.
        """
        engine_skills = _manifest.shipped_skills_root(self.engine_root)
        if engine_skills is None:
            return []
        retired = _manifest.retired_engine_entries(self.vault_data, self.engine_root)
        try:
            entries = sorted(self.library_dir.iterdir())
        except OSError:  # nexgen: allow reason="an unreadable library holds no leftover to take back: the doctor already reports it"
            entries = []
        retired |= {
            entry.name for entry in entries
            if entry.is_symlink() and not entry.exists() and is_inside(_link_target(entry), engine_skills)
        }
        if not retired:
            return []

        self._remove_stale_views({name: entry for name, entry in skills.items() if name not in retired})
        actions: list[str] = []
        for name in sorted(retired):
            destination = self.library_dir / name
            if not (destination.is_symlink() and is_inside(_link_target(destination), engine_skills)):
                continue
            try:
                destination.unlink()
            except OSError:  # nexgen: allow reason="one link that cannot go must not stop the sync of the others: the doctor still reports it"
                continue
            actions.append(t("Skill '{name}' retired: this engine no longer ships it", name=name))
        return actions

    def materialize(self, apply: bool = True, allow_installer_exec: bool = True) -> tuple[int, list[str]]:
        """Materializes every skill into the library and creates the native views."""
        skills = self.load_manifest()
        actions: list[str] = []
        changes = 0

        self.library_dir.mkdir(parents=True, exist_ok=True)
        self.active_dir.mkdir(parents=True, exist_ok=True)

        actions.extend(unsafe_skill_notes(skills))
        desired = _manifest.desired(skills)
        written, write_actions = self._write_views(desired, apply, allow_installer_exec)
        changes += written
        actions.extend(write_actions)

        if apply:
            actions.extend(self.retire_engine_skills(skills))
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

        The rule itself belongs to `nexgen_core.skill_migration`: this method is
        the class face the CLI (`--migrate-legacy`) already calls.
        """
        return _migration.migrate_legacy(
            library_dir=self.library_dir,
            active_dir=self.active_dir,
            codex_dir=self.codex_dir,
            claude_dir=self.claude_dir,
            opencode_dirs=(self.opencode_dir, self.opencode_native_dir),
            dirs_by_target=self.dirs_by_target,
            entries=self.load_manifest(),
            apply=apply,
        )


def _cli_apply(mat: SkillMaterializer, flag_migrate: bool, ok_mark: str, err_mark: str) -> int:
    """Handle this skill command."""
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




def _cli_validate(mat: SkillMaterializer) -> int:
    """Handle this skill command."""
    problems = mat.validate_manifest()
    for problem in problems:
        print(f"  {_safe_mark('✗', sys.stderr)} {problem}", file=sys.stderr)
    if problems:
        print(t("Skills manifest: {count} problems.", count=len(problems)), file=sys.stderr)
        return 1
    print(t("Skills manifest: no problems."))
    return 0




def _cli_find(mat: SkillMaterializer, positional: list[str]) -> int:
    """Handle this skill command."""
    terms = [term.lower() for term in positional[1:] if term.strip()]
    if not terms:
        print(t("Usage: nexgen skill find <term> [term...]"), file=sys.stderr)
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




def _cli_show(mat: SkillMaterializer, cmd: str, positional: list[str]) -> int:
    """Handle this skill command."""
    if len(positional) < 2:
        print(t("Usage: nexgen skill {cmd} <skill-name>", cmd=cmd), file=sys.stderr)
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




def _cli_list(mat: SkillMaterializer) -> int:
    """List the managed skills."""
    for name, s in sorted(mat.load_manifest().items()):
        print(f"{name}\t{s.description or '-'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entrypoint for `skills-sync` and `agent-skill`."""
    if argv is None:
        argv = sys.argv[1:]

    mat = SkillMaterializer()

    if not argv or argv[0] in ("-h", "--help"):
        print(t(
            "Usage: nexgen skill [list|find|show|path] <arguments>\n"
            "       nexgen skill [sync|index|validate] [--migrate-legacy]"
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
        return _cli_apply(mat, flag_migrate, ok_mark, err_mark)

    elif cmd == "validate":
        return _cli_validate(mat)

    elif cmd == "index" or flag_index:
        idx = mat.generate_index()
        print(t("Index generated at {path}", path=idx))
        return 0

    elif cmd == "bump":
        from nexgen_core.thirdparty_bump import bump_batch

        return bump_batch()

    elif cmd == "list":
        return _cli_list(mat)

    elif cmd == "find":
        return _cli_find(mat, positional)

    elif cmd in ("show", "path"):
        return _cli_show(mat, cmd, positional)

    print(
        t(
            "Unrecognized command: {cmd}\n"
            "Usage: nexgen skill [list|find|show|path|sync|index|validate] [--migrate-legacy]",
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
            "Run 'nexgen sync'.",
            name=name,
        )
    return t("Skill '{name}' is not declared in the skills manifest.", name=name)


if __name__ == "__main__":
    sys.exit(main())
