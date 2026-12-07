"""Align what a manifest edit touched, right after the edit.

One job: after `mcp target`, `skills target`, `mcp remove` or `mcp add` changed a manifest, write the one
thing that change affects (one CLI's connector file, or the skill views) instead of leaving it to the next
`nexgen sync`, and report the result in the same small shape every time: `applied`, and when it is false, the
`reason` and the `remedy`. The manifest edit has already succeeded when this runs, so a failure here never
turns the command into an error: the change is real, only its alignment is pending.
"""
from __future__ import annotations

from nexgen_core.i18n import t

#: The renderer method of each CLI the engine writes connector files for.
_RENDER = {
    "claude": "render_claude", "claude-desktop": "render_claude_desktop", "antigravity": "render_antigravity",
    "opencode": "render_opencode", "codex": "render_codex",
    "openclaw": "render_openclaw", "dsh": "render_dsh",
}


def _remedy() -> str:
    return t("Run 'nexgen sync' to align it now.")


def _done(scope: str) -> dict:
    return {"applied": True, "scope": scope, "needs_sync": False}


def _pending(reason: str) -> dict:
    return {"applied": False, "needs_sync": True, "reason": reason, "remedy": _remedy()}


def skipped(reason: str, *, needs_sync: bool) -> dict:
    """Nothing was aligned on purpose (a dry run, `--no-sync`, no change): `applied` is false, with the why."""
    outcome = {"applied": False, "needs_sync": needs_sync, "reason": reason}
    if needs_sync:
        outcome["remedy"] = _remedy()
    return outcome


def align_mcp(cli: str | None, *, home=None, vault_data=None) -> dict:
    """Write the connector file of one CLI (or of every CLI when `cli` is None, as a removal needs)."""
    from nexgen_core.lock import host_mutation
    from nexgen_core.paths import resolve_home, resolve_state_dir
    from nexgen_core.renderer import McpRenderer

    if cli is not None and cli not in _RENDER:
        return _pending(t("'{cli}' has no connector file the engine writes.", cli=cli))
    try:
        home_dir = resolve_home(home)
        with host_mutation("mcp-switch", state_dir=resolve_state_dir(home_dir), timeout=30):
            renderer = McpRenderer(vault_data=vault_data, home=home_dir)
            if cli is None:
                failed = sorted(name for name, ok in renderer.render_all(write=True).items() if not ok)
                if failed:
                    return _pending(t("could not write: {clis}", clis=", ".join(
                        f"{name} ({renderer.last_errors[name]})" if renderer.last_errors.get(name) else name for name in failed)))
                return _done("all")
            ok, detail = getattr(renderer, _RENDER[cli])(write=True)
            return _done(cli) if ok else _pending(detail or t("{cli} was not written", cli=cli))
    except Exception as exc:  # noqa: BLE001 - the manifest change stands; the alignment is reported, never raised
        return _pending(str(exc))


def align_skills(*, home=None, vault_data=None) -> dict:
    """Write the skill views again from the manifest, the way a sync does, without installers."""
    from nexgen_core.action_notes import is_error
    from nexgen_core.lock import host_mutation
    from nexgen_core.paths import resolve_engine_root, resolve_home, resolve_state_dir
    from nexgen_core.skills import SkillMaterializer

    try:
        home_dir = resolve_home(home)
        with host_mutation("skills-switch", state_dir=resolve_state_dir(home_dir), timeout=30):
            _changes, actions = SkillMaterializer(
                vault_data=vault_data, engine_root=resolve_engine_root(home_dir), home=home_dir,
            ).materialize(apply=True, allow_installer_exec=False)
        errors = [a.split("] ", 1)[-1] for a in actions if is_error(a)]
        return _pending(errors[0]) if errors else _done("skills")
    except Exception as exc:  # noqa: BLE001 - the manifest change stands; the alignment is reported, never raised
        return _pending(str(exc))


def sentence(outcome: dict, *, what: str) -> str:
    """The line a person reads after the change: what was aligned, or why not and what to run."""
    if outcome["applied"]:
        return t("Aligned: {what}.", what=what)
    if outcome.get("remedy"):
        return t("Not aligned yet ({reason}). {remedy}", reason=outcome["reason"], remedy=outcome["remedy"])
    return ""
