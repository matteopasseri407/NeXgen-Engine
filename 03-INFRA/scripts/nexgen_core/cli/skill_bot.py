"""`skills sync`, `index` and `adopt` with a preview and one JSON object.

One job: without `--json` or `--dry-run` the command runs exactly as before; with either it answers in the
shared machine shape.
"""
from __future__ import annotations

from nexgen_core.action_notes import is_error, is_warning
from nexgen_core.cli import machine_out
from nexgen_core.i18n import t


def _remedy() -> str:
    return t("Run 'nexgen doctor' to see what is wrong with the skills manifest, then run the command again.")


def _say(args, code: int, payload: dict, lines: list[str], error: str = "", remedy: str = "") -> int:
    if getattr(args, "json", False):
        return machine_out.finish(code, payload, error=error, remedy=remedy or _remedy())
    for line in lines:
        print(f"  {line}")
    if error:
        print(error)
    return code


def _guarded(args, work) -> int:
    """Run `work`; an unreadable manifest or disk becomes the one failure object."""
    from nexgen_core.config import ConfigError

    try:
        return work()
    except (ConfigError, OSError, ValueError) as exc:
        return _say(args, 1, {"changed": False, "dry_run": bool(args.dry_run)}, [], error=str(exc))


def _materializer():
    from nexgen_core.skills import SkillMaterializer

    return SkillMaterializer()


def _preview(args, lines: list[str]) -> int:
    payload = {"changed": False, "dry_run": True, "would_change": bool(lines), "actions": lines}
    return _say(args, 0, payload, lines or [t("Nothing would change.")])


def cmd_sync(args) -> int:
    migrate = args.migrate_legacy
    if not (args.json or args.dry_run):
        from nexgen_core.skills import main as skills_main

        return skills_main(["apply"] + (["--migrate-legacy"] if migrate else []))
    return _guarded(args, lambda: _sync(args, migrate))


def _sync(args, migrate: bool) -> int:
    from nexgen_core import skill_preview

    mat = _materializer()
    if args.dry_run:
        return _preview(args, skill_preview.preview(mat, migrate_legacy=migrate))
    index_was_stale = skill_preview.index_is_stale(mat)
    changes, actions = mat.materialize(apply=True)
    legacy = mat.migrate_legacy(apply=True) if migrate else []
    failed = [a for a in actions if is_error(a)]
    # A warning or an error is something the sync reported, not something it changed.
    done = [a for a in actions if not (is_error(a) or is_warning(a))]
    payload = {"changed": bool(changes or done or legacy or index_was_stale), "dry_run": False,
               "actions": actions + legacy}
    error = t("{count} skill(s) were not synced: see 'actions'.", count=len(failed)) if failed else ""
    return _say(args, 1 if failed else 0, payload, [], error=error)


def cmd_index(args) -> int:
    if not (args.json or args.dry_run):
        from nexgen_core.skills import main as skills_main

        return skills_main(["index"])
    return _guarded(args, lambda: _index(args))


def _index(args) -> int:
    from nexgen_core import skill_preview

    mat = _materializer()
    stale = skill_preview.index_is_stale(mat)
    if args.dry_run:
        return _preview(args, [t("would regenerate the skill index")] if stale else [])
    path = mat.generate_index()
    return _say(args, 0, {"changed": stale, "dry_run": False, "path": str(path)}, [])


def cmd_adopt(args) -> int:
    if not args.json:
        from nexgen_core import skill_adopt

        return skill_adopt.main(args.names, all_=args.all, force=args.force, dry_run=args.dry_run)
    return _guarded(args, lambda: _adopt(args))


def _adopt(args) -> int:
    """The rules of `skill_adopt.main`, answered as one object."""
    from nexgen_core import skill_adopt
    from nexgen_core.paths import resolve_engine_root, resolve_home, resolve_vault_data

    home = resolve_home()
    engine = resolve_engine_root(home)
    found = skill_adopt.candidates(resolve_vault_data(home), engine)
    listed = [{"name": c.name, "status": c.status,
               "difference": "" if c.status == skill_adopt.SAME else skill_adopt.describe_difference(c)}
              for c in found]
    payload = {"changed": False, "dry_run": bool(args.dry_run), "candidates": listed, "outcomes": []}
    see_list = t("See the list with 'nexgen skills adopt --json', then run the command again.")
    unknown = [name for name in args.names if name not in skill_adopt.shipped_skills(engine)]
    if unknown:
        error = t("The engine ships no skill named {names}.", names=", ".join(unknown))
        return _say(args, 1, payload, [], error=error, remedy=see_list)
    if args.all and args.names:
        return _say(args, 2, payload, [], error=t("Name skills or use --all, not both."), remedy=see_list)
    if not found or not (args.names or args.all):
        return _say(args, 0, payload, [])
    chosen = None if args.all and not args.force else (args.names or [c.name for c in found])
    outcomes = skill_adopt.adopt(chosen, include_changed=args.force, dry_run=args.dry_run)
    payload["outcomes"] = [{"name": o.name, "adopted": o.adopted, "note": o.note} for o in outcomes]
    payload["changed"] = any(o.adopted for o in outcomes)
    broken = [o.note for o in outcomes if o.name == "*"]
    return _say(args, 1 if broken else 0, payload, [], error=broken[0] if broken else "")
