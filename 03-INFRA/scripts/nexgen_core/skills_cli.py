"""Run the skill CLI while the original module keeps its replaceable facade."""
from __future__ import annotations

from nexgen_core.config import SKILL_TARGETS
from nexgen_core.i18n import t


def cli_apply(mat, flag_migrate, ok_mark, err_mark, facade):
    """Apply the skill materialization and report its actions."""
    changes, actions = mat.materialize(apply=True)
    failed = [a for a in actions if facade.is_error(a)]
    for act in actions:
        print(f"  {err_mark if facade.is_error(act) else ok_mark} {act}")
    if flag_migrate:
        for act in mat.migrate_legacy(apply=True):
            print(f"  {ok_mark} {act}")
    if failed:
        print(facade.t("{failed} of {total} skills were not synced.", failed=len(failed), total=changes + len(failed)),
              file=facade.sys.stderr)
        return 1
    print(facade.t("Skills synced successfully ({count} changes applied).", count=changes))
    return 0


def cli_validate(mat, facade):
    """Validate the skills manifest and report each problem."""
    problems = mat.validate_manifest()
    for problem in problems:
        print(f"  {facade._safe_mark('✗', facade.sys.stderr)} {problem}", file=facade.sys.stderr)
    if problems:
        print(facade.t("Skills manifest: {count} problems.", count=len(problems)), file=facade.sys.stderr)
        return 1
    print(facade.t("Skills manifest: no problems."))
    return 0


def cli_find(mat, positional, facade):
    """Find skills whose names and descriptions match the requested terms."""
    terms = [term.lower() for term in positional[1:] if term.strip()]
    if not terms:
        print(facade.t("Usage: nexgen skill find <term> [term...]"), file=facade.sys.stderr)
        return 2
    found = False
    for name, s in sorted(mat.load_manifest().items()):
        haystack = f"{name} {s.description or ''}".lower()
        if all(term in haystack for term in terms):
            print(f"{name}\t{s.description or '-'}")
            found = True
    if not found:
        print(facade.t("No managed skill matches: {terms}", terms=" ".join(terms)), file=facade.sys.stderr)
        return 1
    return 0


def cli_show(mat, cmd, positional, facade):
    """Show a named skill or the path to its body."""
    if len(positional) < 2:
        print(facade.t("Usage: nexgen skill {cmd} <skill-name>", cmd=cmd), file=facade.sys.stderr)
        return 2
    name = positional[1]
    if not facade.is_safe_skill_name(name):
        print(facade.t("'{name}' is not a valid skill name: letters, digits, "
                       "dots, hyphens and underscores are allowed.", name=name), file=facade.sys.stderr)
        return 2
    body_file = mat.library_dir / name / "SKILL.md"
    if not body_file.is_file():
        body_file = mat.library_dir / f"{name}.md"
    if body_file.is_file():
        print(body_file.read_text(encoding="utf-8") if cmd == "show" else body_file)
        return 0
    print(facade._missing_skill_hint(mat, name), file=facade.sys.stderr)
    return 1


def cli_list(mat):
    """List each managed skill: its name, the CLIs it is on for (as sync writes it) and its description."""
    for name, s in sorted(mat.load_manifest().items()):
        targets = s.targets or []
        on = t("all") if SKILL_TARGETS <= set(targets) else ",".join(targets) or "-"
        print(f"{name}\t{on}\t{s.description or '-'}")
    return 0


def missing_skill_hint(mat, name, facade):
    """Explain whether a missing skill was never declared or just not materialized."""
    manifest = facade.skills_manifest(mat.vault_data)
    if not manifest.is_file():
        return facade.t("Skill '{name}' not available: the skills manifest doesn't exist yet "
                        "({path}). Align this machine first.", name=name, path=manifest)
    if name in mat.load_manifest():
        return facade.t("Skill '{name}' is declared in the manifest but hasn't been materialized yet. "
                        "Run 'nexgen sync'.", name=name)
    return facade.t("Skill '{name}' is not declared in the skills manifest.", name=name)


def _dispatch(mat, cmd, positional, flag_apply, flag_index, flag_migrate, marks, facade):
    """Route the normalized skill command to its original facade functions."""
    ok_mark, err_mark = marks
    if cmd in ("apply", "sync") or flag_apply:
        return facade._cli_apply(mat, flag_migrate, ok_mark, err_mark)
    if cmd == "validate":
        return facade._cli_validate(mat)
    if cmd == "index" or flag_index:
        idx = mat.generate_index()
        print(facade.t("Index generated at {path}", path=idx))
        return 0
    if cmd == "bump":
        from nexgen_core.thirdparty_bump import bump_batch
        return bump_batch()
    if cmd == "list":
        return facade._cli_list(mat)
    if cmd == "find":
        return facade._cli_find(mat, positional)
    if cmd in ("show", "path"):
        return facade._cli_show(mat, cmd, positional)
    print(facade.t("Unrecognized command: {cmd}\n"
                   "Usage: nexgen skill [list|find|show|path|sync|index|validate] [--migrate-legacy]", cmd=cmd),
          file=facade.sys.stderr)
    return 1


def main(argv, facade):
    """Parse the skill CLI arguments and dispatch through the original module."""
    if argv is None:
        argv = facade.sys.argv[1:]
    mat = facade.SkillMaterializer()
    if not argv or argv[0] in ("-h", "--help"):
        print(facade.t("Usage: nexgen skill [list|find|show|path] <arguments>\n"
                       "       nexgen skill [sync|index|validate] [--migrate-legacy]"))
        return 0
    argv_l = [a.lower() for a in argv]
    flag_apply = any(a in ("--apply", "--sync") for a in argv_l)
    flag_index = "--index" in argv_l
    flag_migrate = "--migrate-legacy" in argv_l
    positional = [a for a in argv if not a.startswith("-")]
    cmd = positional[0].lower() if positional else ""
    marks = (facade._safe_mark("✓"), facade._safe_mark("✗"))
    return _dispatch(mat, cmd, positional, flag_apply, flag_index, flag_migrate, marks, facade)
