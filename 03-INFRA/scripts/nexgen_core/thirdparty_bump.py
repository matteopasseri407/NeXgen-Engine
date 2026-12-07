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

from nexgen_core.action_notes import ERROR, is_error  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.i18n import t  # noqa: E402
from nexgen_core.marks import safe_text  # noqa: E402 - sys.path shim for cloned checkout
from nexgen_core.files import atomic_write_text as _atomic_write  # noqa: E402,F401 - tests replace it here
from nexgen_core.paths import (  # noqa: E402
    mcp_manifest,
    resolve_engine_root,
    resolve_home,
    resolve_state_dir,
    resolve_vault_data,
    skills_manifest,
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

def _schedule_item(
    planned: dict,
    notes: list[str],
    is_approved: Callable[[tuple, str, str | None], bool],
    item: dict,
    where: str,
    old: str,
    new: str,
    carriers: list,
    field: str | None,
) -> bool:
    # Approval compares versions (what the verdicts judged); old/new
    # are replacement strings (SHAs or pkg@version tokens).
    vold, vnew = str(item.get("pinned") or ""), str(item.get("upstream") or "")
    kind = str((_target_of(item)).get("kind") or "")
    blocked = [n for (n, f) in carriers if not is_approved((kind, vold, vnew), n, f)]
    if blocked:
        other = blocked[0]
        notes.append(t("'{what}': held back, '{other}' shares the pin and is not approved",
                       what=item.get("what"), other=other))
        return False
    key = (str((_target_of(item)).get("kind") or ""), where, old, new, field)
    group = planned.setdefault(key, {"items": [], "carriers": []})
    group["items"].append(item)
    for carrier in carriers:
        if carrier not in group["carriers"]:
            group["carriers"].append(carrier)
    return True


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
    skills_path = skills_manifest(vault_data)
    mcp_path = mcp_manifest(vault_data)
    try:
        skills_text = skills_path.read_text(encoding="utf-8")
    except OSError as exc:
        return 0, [f"{ERROR}cannot read {skills_path}: {exc}"], []
    try:
        mcp_text = mcp_path.read_text(encoding="utf-8") if mcp_path.is_file() else ""
    except OSError as exc:
        return 0, [f"{ERROR}cannot read {mcp_path}: {exc}"], []

    try:
        from nexgen_core.config import load_mcp_manifest, load_skills_manifest

        skills_raw = load_skills_manifest(skills_path).get("skills", {})
        mcp_raw = load_mcp_manifest(mcp_path).get("servers", {}) if mcp_path.is_file() else {}
    except Exception as exc:  # noqa: BLE001 - bump failure is reported, never raises
        return 0, [f"{ERROR}cannot parse manifests, refusing to bump on corrupt config ({type(exc).__name__})"], []

    def _approved(change: tuple, name: str, field: str | None) -> bool:
        """This carrier approves exactly this change (kind, old, new).

        Git pins approve per field: a commit approval never covers a
        deps.rev with the same SHA. Npm approvals cover the whole entry:
        install token and deps spec name the same package upgrade.
        """
        kind, old, new = change
        for cand in raisable:
            target = cand.get("target") or {}
            if (target.get("kind") != kind
                    or str(cand.get("pinned") or "") != old
                    or str(cand.get("upstream") or "") != new
                    or (target.get("skill") != name and target.get("server") != name)):
                continue
            if field in ("commit", "deps.rev") and target.get("field") != field:
                continue
            return True
        return False

    def _skill_carriers_of_sha(sha: str) -> list[tuple[str, str]]:
        """(entry, field) pairs pinned to this SHA, by commit or git dep."""
        carriers = []
        for n, e in skills_raw.items():
            if not isinstance(e, dict):
                continue
            if e.get("origin") == "github" and e.get("commit") == sha:
                carriers.append((n, "commit"))
            deps = e.get("deps") or {}
            if (isinstance(deps, dict) and deps.get("kind") == "git"
                    and str(deps.get("rev") or "") == sha):
                carriers.append((n, "deps.rev"))
        return carriers

    def _skill_carriers_of_token(token: str) -> list[str]:
        carriers = []
        for n, e in skills_raw.items():
            if not isinstance(e, dict):
                continue
            install = e.get("install") or []
            tokens = [str(x) for x in install] if isinstance(install, list) else []
            deps = e.get("deps") or {}
            spec = str(deps.get("spec") or "") if isinstance(deps, dict) else ""
            if token in tokens or token == spec:
                carriers.append(n)
        return carriers

    def _mcp_carriers_of_token(token: str) -> list[str]:
        from nexgen_core.depwatch import _command_tokens  # noqa: E402

        carriers = []
        for n, srv in mcp_raw.items():
            if isinstance(srv, dict) and token in _command_tokens(srv):
                carriers.append(n)
        return carriers

    notes: list[str] = []
    planned: dict[tuple, dict] = {}

    def _schedule(item: dict, where: str, old: str, new: str,
                  carriers: list, field: str | None) -> bool:
        return _schedule_item(planned, notes, _approved, item, where, old, new, carriers, field)

    for item in raisable:
        target = _target_of(item)
        old, new = str(item.get("pinned") or ""), str(item.get("upstream") or "")
        if not old or not new or old == new:
            continue
        kind = str(target.get("kind") or "")
        if kind == "git-commit":
            # One field per change: a commit approval never touches a
            # deps.rev with the same SHA, even in the same entry.
            field = str(target.get("field") or "commit")
            carriers = [(n, f) for (n, f) in _skill_carriers_of_sha(old) if f == field]
            if not carriers:
                notes.append(t("'{what}': pin already moved, skipped", what=item.get("what")))
                continue
            _schedule(item, "skills", old, new, carriers, field)
        elif kind == "npm-version":
            package = str(target.get("package") or "")
            token_old, token_new = f"{package}@{old}", f"{package}@{new}"
            if target.get("manifest") == "mcp":
                carriers = [(n, None) for n in _mcp_carriers_of_token(token_old)]
                if not carriers:
                    notes.append(t("'{what}': pin already moved, skipped", what=item.get("what")))
                    continue
                _schedule(item, "mcp", token_old, token_new, carriers, None)
            else:
                entry = skills_raw.get(str(target.get("skill") or "")) or {}
                if entry.get("origin") == "upstream":
                    # The bytes come from the vendor's own installer, never
                    # from this pin: rewriting the spec alone would claim a
                    # version that isn't installed. Held for the installer.
                    notes.append(t("'{what}': upstream-owned, update it with its installer",
                                   what=item.get("what")))
                    continue
                carriers = [(n, None) for n in _skill_carriers_of_token(token_old)]
                if not carriers:
                    notes.append(t("'{what}': pin already moved, skipped", what=item.get("what")))
                    continue
                _schedule(item, "skills", token_old, token_new, carriers, None)
        else:
            notes.append(t("'{what}': no precise target, skipped", what=item.get("what")))

    if not planned:
        return 0, notes, []

    # Field-scoped replacements: only the approved carriers' own pin lines
    # change. A comment mentioning the same string, or a held field with
    # the same SHA, can never be dragged along.
    new_skills, new_mcp = skills_text, mcp_text
    for (kind, where, old, new, field), group in planned.items():
        if where == "skills":
            new_skills, replaced = _replace_in_entries(new_skills, group["carriers"], old, new)
        else:
            new_mcp, replaced = _replace_in_entries(new_mcp, group["carriers"], old, new)
        group["replaced"] = replaced
        if not replaced:
            for item in group["items"]:
                notes.append(t("'{what}': pin already moved, skipped", what=item.get("what")))

    def _write_phase() -> tuple[int, list[str], dict[str, Path]]:
        return _write_bump(skills_path, mcp_path, skills_text, mcp_text,
                           new_skills, new_mcp, vault_data, home)

    phase_ok, phase_notes, phase_backups = _write_phase()
    notes.extend(phase_notes)
    if not phase_ok:
        return 0, notes, []

    # Pins are written but the bytes aren't installed yet. If the
    # materialization fails, the pins go back too: a manifest claiming a
    # version nobody installed would never retry the install.

    def _rollback_pins() -> list[str]:
        return _rollback_bump(skills_path, mcp_path, phase_backups)

    bumps = 0
    moved: list[dict] = []
    for (kind, where, old, new, _field), group in planned.items():
        if not group.get("replaced"):
            continue
        for item in group["items"]:
            bumps += 1
            moved.append(item)
            if kind == "git-commit":
                notes.append(t("'{what}': pin {old} -> {new}",
                               what=item.get("what"), old=old[:9], new=new[:9]))
            else:
                notes.append(t("'{what}': {old} -> {new}",
                               what=item.get("what"), old=old, new=new))

    if sync:
        try:
            sync_notes = _rematerialize(vault_data, home,
                                        any(w == "skills" for _, w, _, _, _ in planned),
                                        any(w == "mcp" for _, w, _, _, _ in planned))
        except Exception as exc:  # noqa: BLE001 - bump failure is reported, never raises
            sync_notes = [f"{ERROR}materialization failed ({exc})"]
        failed = [n for n in sync_notes if is_error(n)]
        notes.extend(sync_notes)
        if failed:
            restore_failures = _rollback_pins()
            rolled = t("install failed, pins rolled back to retry next round")
            return 0, [f"{ERROR}{note}" if is_error(note) else note
                       for note in failed] + [rolled] + [
                f"{ERROR}{note}" for note in restore_failures], []
        servers = sorted({carrier[0] for (_k, where, _o, _n, _f), group in planned.items()
                          if where == "mcp" and group.get("replaced") for carrier in group["carriers"]})
        if verify is not None and servers:
            try:
                broken = verify(servers)
            except Exception as exc:  # noqa: BLE001 - a check that cannot run cannot vouch for the update
                broken = [t("could not try {names}: {error}", names=", ".join(servers), error=exc)]
            if broken:
                restore_failures = _rollback_pins()
                try:
                    _rematerialize(vault_data, home, any(w == "skills" for _, w, _, _, _ in planned), True)
                except Exception as exc:  # noqa: BLE001 - reported below, never raised
                    restore_failures.append(t("could not regenerate the configurations ({error})", error=exc))
                return 0, [f"{ERROR}{problem}" for problem in broken] + [
                    t("the new version did not work: every pin is back where it was and the configurations regenerated"),
                ] + [f"{ERROR}{note}" for note in restore_failures], []
    return bumps, notes, moved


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
        results = rend.render_all(write=True)
        # Same rule as the guard: success only when every target made it.
        failed = sorted(cli for cli, ok in results.items() if not ok)
        if failed:
            notes.append(ERROR + t("MCP render failed for: {clis}", clis=", ".join(
                f"{cli} ({rend.last_errors[cli]})" if rend.last_errors.get(cli) else cli for cli in failed
            )))
        else:
            notes.append(t("MCP configurations regenerated for every CLI"))
    return notes


def _live_verifier(home: Path, vault_data: Path) -> Callable[[list[str]], list[str]]:
    """Tries the servers whose pin just moved, the way the CLIs would start them (network: npx fetches the new one)."""

    def verify(names: list[str]) -> list[str]:
        from nexgen_core.mcp_check import verify_servers
        from nexgen_core.renderer import McpRenderer

        print(t("Trying the new versions before keeping them: {names}", names=", ".join(names)))
        renderer = McpRenderer(vault_data=vault_data, engine_root=resolve_engine_root(home), home=home)
        return verify_servers(renderer, names)

    return verify


def bump_batch(
    *,
    home: Path | None = None,
    vault_data: Path | None = None,
    state_dir: Path | None = None,
    input_fn: Callable[[str], str] = input,
    sync: bool = True,
    verify: Callable[[list[str]], list[str]] | None = None,
) -> int:
    """The one-yes command: shows every BATCH pin in plain words, moves
    them on a single yes, leaves HOLD items untouched. AUTO pins already
    moved on their own in the hourly beat and never appear here."""
    resolved_home = resolve_home(home)
    resolved_vault = resolve_vault_data(resolved_home, override=vault_data)
    resolved_state = resolve_state_dir(resolved_home, override=state_dir)

    payload = _read_guard(resolved_state)
    if not _guard_fresh(payload):
        print(t("Verdicts are stale or missing, recomputing them now (bounded network checks)..."))
        payload = refresh_verdicts(resolved_home, resolved_vault, resolved_state)
    if not payload:
        print(t("No verdicts available right now (offline?). Nothing moved."), file=sys.stderr)
        return 1

    auto, batch, held = collect_plan(payload)
    if auto:
        print(safe_text(t("{count} identical-bytes pins already moved on their own:",
                count=len(auto))))
        for item in auto:
            print(safe_text(f"  - {item.get('what')}: {item.get('plain') or ''}"))
    raisable = batch
    if not raisable:
        print(safe_text(t("Nothing vetted to raise. {held} items stay held.", held=len(held))))
        for item in held:
            print(safe_text(f"  - {item.get('what')}: {item.get('plain') or ''}"))
        return 0

    print(safe_text(t("These {count} updates passed the deterministic checks:", count=len(raisable))))
    for item in raisable:
        print(safe_text(f"  - {item.get('what')}: {item.get('plain') or ''}"))
        print(f"    {item.get('pinned')} -> {item.get('upstream')}")
    if held:
        print(safe_text(t("{held} items stay held (never touched by this command):", held=len(held))))
        for item in held:
            print(safe_text(f"  - {item.get('what')}: {item.get('plain') or ''}"))

    try:
        answer = input_fn(safe_text(t("Raise these {count} pins? [s/N] ", count=len(raisable))))
    except EOFError:
        return 0
    if answer.strip().lower() not in {"s", "si", "y", "yes"}:
        print(t("Nothing moved."))
        return 0

    from nexgen_core.lock import EXIT_BUSY_MANUAL, HostLock, LockTimeoutError, host_mutation  # noqa: E402

    try:
        # The bump rewrites manifests and re-materializes skills, which is
        # exactly what a guard cycle does: it takes the host lock too.
        with HostLock(lock_path=resolved_state / "third-party-bump.lock",
                      timeout=30, command_name="third-party-bump"), \
                host_mutation("third-party-bump", state_dir=resolved_state, timeout=30):
            bumps, notes, moved = apply_plan(
                raisable, resolved_vault, sync=sync, home=resolved_home,
                verify=verify if verify is not None else (_live_verifier(resolved_home, resolved_vault) if sync else None),
            )
            if moved:
                # Same finalization as the silent path: without the commit
                # the next updater stops on a dirty tree, and without the
                # record the shell lane never announces the interactive bump.
                _commit_manifests(resolved_vault, moved, auto=False)
                _record_applied(resolved_state, moved)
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
