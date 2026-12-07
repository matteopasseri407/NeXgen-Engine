"""After the pins are written: install the new bytes, try them, and undo everything if either fails.

One job: the last steps of `apply_plan`. Each returns the failed result (`0, notes, []`) or None to go on.
`_rematerialize` is looked up on `thirdparty_bump` at call time, so a test that replaces it there still
takes effect; `thirdparty_bump` re-exports every name here.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from nexgen_core.action_notes import ERROR, is_error
from nexgen_core.i18n import t

Failed = tuple[int, list[str], list[dict]]


def _facade():
    from nexgen_core import thirdparty_bump

    return thirdparty_bump


def _rematerialize(vault_data: Path, home: Path | None, skills: bool, mcp: bool) -> list[str]:
    from nexgen_core.paths import resolve_engine_root as _engine_root

    notes: list[str] = []
    engine_root = _engine_root(home)
    if skills:
        from nexgen_core.skills import SkillMaterializer

        mat = SkillMaterializer(vault_data=vault_data, engine_root=engine_root, home=home)
        _, actions = mat.materialize(apply=True)
        notes.extend(actions)
    if mcp:
        from nexgen_core.renderer import McpRenderer

        rend = McpRenderer(vault_data=vault_data, engine_root=engine_root, home=home)
        from nexgen_core.guard import _mcp_would_change

        changing = _mcp_would_change(rend)  # as the guard does: nothing to announce when no file differs
        results = rend.render_all(write=True)
        # Same rule as the guard: success only when every target made it.
        failed = sorted(cli for cli, ok in results.items() if not ok)
        if failed:
            notes.append(ERROR + t("MCP render failed for: {clis}", clis=", ".join(
                f"{cli} ({rend.last_errors[cli]})" if rend.last_errors.get(cli) else cli for cli in failed
            )))
        elif changing:
            notes.append(t("MCP configurations regenerated for every CLI"))
    return notes


def _touches(planned: dict, manifest: str) -> bool:
    return any(w == manifest for _, w, _, _, _ in planned)


def install_pins(vault_data: Path, home: Path | None, planned: dict, notes: list[str],
                 rollback_pins: Callable[[], list[str]]) -> Failed | None:
    """Step 6: materialize the new pins; if that fails the pins go back too.

    A manifest claiming a version nobody installed would never retry the install.
    """
    try:
        sync_notes = _facade()._rematerialize(vault_data, home,
                                              _touches(planned, "skills"), _touches(planned, "mcp"))
    except Exception as exc:  # noqa: BLE001 - bump failure is reported, never raises
        sync_notes = [f"{ERROR}materialization failed ({exc})"]
    failed = [n for n in sync_notes if is_error(n)]
    notes.extend(sync_notes)
    if not failed:
        return None
    restore_failures = rollback_pins()
    rolled = t("install failed, pins rolled back to retry next round")
    return 0, [f"{ERROR}{note}" if is_error(note) else note
               for note in failed] + [rolled] + [
        f"{ERROR}{note}" for note in restore_failures], []


def verify_pins(vault_data: Path, home: Path | None, planned: dict,
                verify: Callable[[list[str]], list[str]] | None,
                rollback_pins: Callable[[], list[str]]) -> Failed | None:
    """Step 7: try the moved MCP servers live; any failure puts every pin back and regenerates the old config."""
    servers = sorted({carrier[0] for (_k, where, _o, _n, _f), group in planned.items()
                      if where == "mcp" and group.get("replaced") for carrier in group["carriers"]})
    if verify is None or not servers:
        return None
    try:
        broken = verify(servers)
    except Exception as exc:  # noqa: BLE001 - a check that cannot run cannot vouch for the update
        broken = [t("could not try {names}: {error}", names=", ".join(servers), error=exc)]
    if not broken:
        return None
    restore_failures = rollback_pins()
    try:
        _facade()._rematerialize(vault_data, home, _touches(planned, "skills"), True)
    except Exception as exc:  # noqa: BLE001 - reported below, never raised
        restore_failures.append(t("could not regenerate the configurations ({error})", error=exc))
    return 0, [f"{ERROR}{problem}" for problem in broken] + [
        t("the new version did not work: every pin is back where it was and the configurations regenerated"),
    ] + [f"{ERROR}{note}" for note in restore_failures], []
