"""One-yes batch apply for guardian-vetted third-party pins.

The guardian judges; this module moves. It only touches pins the guardian
already marked AUTO (provably identical bytes) or BATCH (safe-shaped and
small), and only after one explicit human yes listing every pin with its
plain-language reason. HOLD items are never rewritten by this path.

Pin edits are surgical string replacements of the exact old pin (a full
commit SHA or a `pkg@version` token), so manifest comments and layout
survive byte for byte. Both manifests are backed up next to themselves
before any write, revalidated after, and only then materialized.
"""
from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import keyboard  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.action_notes import is_error  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import t  # noqa: E402
from nexgen_core.marks import safe_text  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.files import atomic_write_text as _atomic_write  # noqa: E402,F401 - tests replace it here
from nexgen_core.paths import (  # noqa: E402
    resolve_engine_root,
    resolve_home,
    resolve_state_dir,
    resolve_vault_data,
)

from nexgen_core.thirdparty_bump_apply import (  # noqa: E402,F401 - moved out; re-exported for every caller
    _schedule_item,
    moved_pins,
    read_manifests,
    replace_pins,
    schedule_changes,
)
from nexgen_core.thirdparty_bump_finish import (  # noqa: E402,F401 - moved out; re-exported for every caller
    _rematerialize,
    install_pins,
    verify_pins,
)
from nexgen_core.thirdparty_bump_plan import (  # noqa: E402,F401 - moved out; re-exported for every caller
    _replace_in_entries,
    _target_of,
    collect_plan,
)
from nexgen_core.thirdparty_bump_record import (  # noqa: E402,F401 - moved out; re-exported for every caller
    APPLIED_FILE_NAME,
    APPLIED_KEEP_DAYS,
    _commit_manifests,
    _record_applied,
    _short_name,
)
from nexgen_core.thirdparty_bump_write import (  # noqa: E402,F401 - moved out; re-exported for every caller
    _backup,
    _restore,
    _revalidate,
    _rollback_bump,
    _write_bump,
)
from nexgen_core.thirdparty_bump_verdicts import (  # noqa: E402,F401 - moved out; re-exported for every caller
    GUARD_FILE_NAME,
    GUARD_FRESH_HOURS,
    _guard_file,
    _guard_fresh,
    _read_guard,
    read_guard_payload,
    refresh_verdicts,
)

def apply_plan(
    raisable: list[dict], vault_data: Path, *, sync: bool = True,
    home: Path | None = None,
    verify: Callable[[list[str]], list[str]] | None = None,
) -> tuple[int, list[str], list[dict]]:
    """Rewrites the pins atomically, revalidates, and materializes.

    `verify`, given the names of the MCP servers whose pin moved, tries them live and returns what failed; any
    failure puts every pin back and regenerates the configurations from the old ones.

    Callers hold the bump lock around this call (see bump_batch and
    auto_apply): reads, planning and writes stay one critical section,
    so two parallel bumps can never compute on the same text and have
    the second silently undo the first.
    """
    manifests, problem = read_manifests(vault_data)
    if manifests is None:
        return 0, problem, []
    planned, notes = schedule_changes(raisable, manifests)
    if not planned:
        return 0, notes, []

    new_skills, new_mcp = replace_pins(planned, manifests, notes)
    phase_ok, phase_notes, backups = _write_bump(
        manifests.skills_path, manifests.mcp_path, manifests.skills_text, manifests.mcp_text,
        new_skills, new_mcp, vault_data, home)
    notes.extend(phase_notes)
    if not phase_ok:
        return 0, notes, []

    def _rollback_pins() -> list[str]:
        # Pins are written but the bytes aren't installed yet: if that fails, the pins go back too.
        return _rollback_bump(manifests.skills_path, manifests.mcp_path, backups)

    bumps, moved = moved_pins(planned, notes)

    if sync:
        failed = (install_pins(vault_data, home, planned, notes, _rollback_pins)
                  or verify_pins(vault_data, home, planned, verify, _rollback_pins))
        if failed:
            return failed
    return bumps, notes, moved


def _live_verifier(home: Path, vault_data: Path) -> Callable[[list[str]], list[str]]:
    """Tries the servers whose pin just moved, the way the CLIs would start them (network: npx fetches the new one)."""

    def verify(names: list[str]) -> list[str]:
        from nexgen_core.mcp_check import verify_servers
        from nexgen_core.renderer import McpRenderer

        print(t("Trying the new versions before keeping them: {names}", names=", ".join(names)))
        renderer = McpRenderer(vault_data=vault_data, engine_root=resolve_engine_root(home), home=home)
        return verify_servers(renderer, names)

    return verify


def _print_items(items: list[dict]) -> None:
    for item in items:
        print(safe_text(f"  - {item.get('what')}: {item.get('plain') or ''}"))


def _load_verdicts(home: Path, vault_data: Path, state_dir: Path) -> dict:
    """Step 1: the guardian's verdicts, recomputed when stale or missing."""
    payload = _read_guard(state_dir)
    if not _guard_fresh(payload):
        print(t("Verdicts are stale or missing, recomputing them now (bounded network checks)..."))
        payload = refresh_verdicts(home, vault_data, state_dir)
    return payload


def _show_proposal(raisable: list[dict], held: list[dict]) -> None:
    """Step 3: every pin that would move, in plain words, and the ones that stay held."""
    print(safe_text(t("These {count} updates passed the deterministic checks:", count=len(raisable))))
    for item in raisable:
        print(safe_text(f"  - {item.get('what')}: {item.get('plain') or ''}"))
        print(f"    {item.get('pinned')} -> {item.get('upstream')}")
    if held:
        print(safe_text(t("{held} items stay held (never touched by this command):", held=len(held))))
        _print_items(held)


def _apply_locked(home: Path, vault_data: Path, state_dir: Path, raisable: list[dict],
                  sync: bool, verify: Callable[[list[str]], list[str]] | None) -> list[str]:
    """Step 5: apply under the bump and host locks, then commit and record what moved."""
    from nexgen_core.lock import HostLock, host_mutation  # noqa: E402

    # The bump rewrites manifests and re-materializes skills, which is
    # exactly what a guard cycle does: it takes the host lock too.
    with HostLock(lock_path=state_dir / "third-party-bump.lock",
                  timeout=30, command_name="third-party-bump"),             host_mutation("third-party-bump", state_dir=state_dir, timeout=30):
        _bumps, notes, moved = apply_plan(
            raisable, vault_data, sync=sync, home=home,
            verify=verify if verify is not None else (_live_verifier(home, vault_data) if sync else None),
        )
        if moved:
            # Same finalization as the silent path: without the commit
            # the next updater stops on a dirty tree, and without the
            # record the shell lane never announces the interactive bump.
            _commit_manifests(vault_data, moved, auto=False)
            _record_applied(state_dir, moved)
    return notes


def bump_batch(
    *,
    home: Path | None = None,
    vault_data: Path | None = None,
    state_dir: Path | None = None,
    input_fn: Callable[[str], str] = keyboard.ask,
    sync: bool = True,
    verify: Callable[[list[str]], list[str]] | None = None,
) -> int:
    """The one-yes command: shows every BATCH pin in plain words, moves
    them on a single yes, leaves HOLD items untouched. AUTO pins already
    moved on their own in the hourly beat and never appear here."""
    resolved_home = resolve_home(home)
    resolved_vault = resolve_vault_data(resolved_home, override=vault_data)
    resolved_state = resolve_state_dir(resolved_home, override=state_dir)

    payload = _load_verdicts(resolved_home, resolved_vault, resolved_state)
    if not payload:
        print(t("No verdicts available right now (offline?). Nothing moved."), file=sys.stderr)
        return 1

    auto, batch, held = collect_plan(payload)
    if auto:
        print(safe_text(t("{count} identical-bytes pins already moved on their own:",
                count=len(auto))))
        _print_items(auto)
    raisable = batch
    if not raisable:
        print(safe_text(t("Nothing vetted to raise. {held} items stay held.", held=len(held))))
        _print_items(held)
        return 0

    _show_proposal(raisable, held)
    try:
        answer = input_fn(safe_text(t("Raise these {count} pins? [s/N] ", count=len(raisable))))
    except EOFError:
        print(t("Nobody can type here, so nothing moved. After the person's yes, run for each item: "
                "nexgen skills update --approve <name> (an MCP server: nexgen mcp update --approve <name>)"),
              file=sys.stderr)
        return 2
    if answer.strip().lower() not in {"s", "si", "y", "yes"}:
        print(t("Nothing moved."))
        return 0

    from nexgen_core.lock import EXIT_BUSY_MANUAL, LockTimeoutError  # noqa: E402

    try:
        notes = _apply_locked(resolved_home, resolved_vault, resolved_state, raisable, sync, verify)
    except LockTimeoutError:
        print(t("Another bump is already running, retry in a minute."))
        return EXIT_BUSY_MANUAL
    failed = [n for n in notes if is_error(n)]
    for note in notes:
        print(("  ✗ " if is_error(note) else "  ✓ ") + note)
    return 1 if failed else 0


def auto_apply(
    payload: dict,
    vault_data: Path | None,
    home: Path | None,
    state_dir: Path | None,
    sync: bool = True,
) -> dict:
    """The hourly beat's path: the guardian's cleared pins move on their own, and the summary is written.

    The work lives in `thirdparty_update.beat_update` (which tiers move is one setting there); this entry
    point stays because the beat and its tests have always called it. Never raises, never notifies.
    """
    from nexgen_core.thirdparty_update import beat_update

    return beat_update(payload, vault_data, home, state_dir, sync=sync)
