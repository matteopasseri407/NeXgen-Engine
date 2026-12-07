"""`nexgen skills update` / `nexgen mcp update`: look at upstream, apply what is safe, say what happened.

One job: take the guardian's verdicts and turn them into one run: apply what the guardian cleared (and
what a person approved by name), leave the rest waiting with the exact command that would move it, and
return the summary (`thirdparty_summary`). The guardian stays the only judge and `thirdparty_bump`
stays the one place that rewrites pins; this module only decides which verdicts reach it, and records
the outcome. It never reads a keyboard: a bot in a chat runs it and reads the JSON.

The hourly beat calls `beat_update` here with the same machinery, limited by one setting.
"""
from __future__ import annotations

import os
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from nexgen_core import thirdparty_summary as summary
from nexgen_core.action_notes import ERROR, is_error
from nexgen_core.depwatch import STATUS_FILE_NAME, PinFinding, run_depwatch
from nexgen_core.i18n import t
from nexgen_core.paths import (
    mcp_manifest,
    resolve_engine_root,
    resolve_home,
    resolve_state_dir,
    resolve_vault_data,
    skills_manifest,
)
from nexgen_core.thirdparty_approve import approval_problem, approver
from nexgen_core.thirdparty_bump import (
    _backup,
    _commit_manifests,
    _live_verifier,
    _record_applied,
    _rematerialize,
    _rollback_bump,
    apply_plan,
    read_guard_payload,
)
from nexgen_core.thirdparty_names import short_name
from nexgen_core.thirdparty_publish import publish_updates
from nexgen_core.thirdparty_snapshot import worsened
from nexgen_core.vault_readonly import readonly_reason

#: The one setting for the hourly beat: `all` (default) applies what is cleared, `auto` only what is
#: byte-identical, `off` nothing. Same family as `NEXGEN_AUTO_UPDATE` for the engine itself.
BEAT_MODE_ENV = "NEXGEN_THIRDPARTY_AUTO"
_OFF = {"off", "0", "false", "no", "none"}

#: What a held item's name gets in the command a person copies.
_VERB = {"skill": "skills", "mcp": "mcp"}


@dataclass(frozen=True)
class Machine:
    """Where one run works, and the seams a test (or a platform without a network) replaces."""

    home: Path
    vault: Path
    state: Path
    sync: bool = True
    verify: Callable[[list[str]], list[str]] | None = None
    #: Takes the doctor photograph; None means the real one when this machine materializes, none otherwise.
    snapshot: Callable[[], dict[str, str]] | None = None
    #: Publishes the manifests (vault, files, message); None means the Vault's own publication.
    publish: Callable[[Path, list[Path], str], tuple[bool, str]] | None = None


def beat_tiers(environ: Mapping[str, str] | None = None) -> tuple[str, ...]:
    """Which guardian tiers the hourly beat applies by itself, from the one setting."""
    value = (os.environ if environ is None else environ).get(BEAT_MODE_ENV, "").strip().lower()
    if value in _OFF:
        return ()
    return ("auto",) if value == "auto" else ("auto", "batch")


def _kind(item: dict) -> str:
    what = str(item.get("what") or "")
    return "mcp" if what.startswith("MCP server") else "module" if what.startswith("module ") else "skill"


def _command(kind: str, name: str, *, approve: bool) -> str:
    return f"nexgen {_VERB[kind]} update " + (f"--approve {name}" if approve else name)


def _waiting(item: dict, tier: str, *, refused: str | None = None, held_back: bool = False) -> dict:
    """One item that did not move, with the reason in a sentence and the command that would move it."""
    kind, name = _kind(item), short_name(item.get("what"))
    approvable = tier != "hold" or approval_problem(item) is None
    if refused:
        reason = refused
    elif held_back:
        reason = t("It was put back after the last try: approve it to try again.")
    else:
        reason = str(item.get("plain") or "")
    if held_back or (tier == "hold" and approvable):
        command = _command(kind, name, approve=True)
    elif tier == "hold":
        command = f"nexgen {_VERB[kind]} update --show {name}"
    else:
        command = _command(kind, name, approve=False)
    return {"name": name, "kind": kind, "from": item.get("pinned"), "to": item.get("upstream"), "tier": tier,
            "reason": reason, "approvable": approvable, "refused": refused is not None, "command": command}


def _retired(finding: PinFinding) -> dict:
    kind = "mcp" if finding.what.startswith("MCP server") else "skill"
    manifest = "mcp/manifest.yaml" if kind == "mcp" else "skills.manifest.yaml"
    return {"name": short_name(finding.what), "kind": kind, "version": finding.pinned,
            "publisher_says": finding.deprecated,
            "todo": t("The publisher withdrew this version: pick another one and edit {manifest}.",
                      manifest=manifest)}


def inspect_upstream(home: Path, vault: Path, state: Path, *,
                     watch: Callable[..., object] | None = None) -> tuple[dict, list[PinFinding]]:
    """Asks upstream now and has the guardian judge it: the verdict payload and every finding.

    Writes only into `state`; a caller that must write nothing passes a scratch folder.
    """
    from nexgen_core.beat import Heartbeat
    from nexgen_core.thirdparty_guard import run_guardian

    result = (watch or run_depwatch)(vault_data=vault, state_dir=state)
    scopes = Heartbeat(state_dir=state, vault_data=vault, engine_root=resolve_engine_root(home), home=home)._skill_scopes()
    run_guardian(result.findings, state, skill_scopes=scopes)
    return read_guard_payload(state) or {}, list(result.findings)


def _entries(payload: dict) -> list[tuple[str, dict]]:
    """Every verdict as (tier, item), through the bump's own split: an item with no precise target is a hold."""
    from nexgen_core import thirdparty_bump

    auto, batch, held = thirdparty_bump.collect_plan(payload)
    return ([("auto", item) for item in auto] + [("batch", item) for item in batch]
            + [("hold", item) for item in held])


def _select(entries: list[tuple[str, dict]], findings: list[PinFinding], scope: str | None,
            names: tuple[str, ...]) -> tuple[list, list]:
    """The verdict items and findings this run is about: only skills and MCP servers, only the asked scope and names."""
    def wanted(kind: str, name: str) -> bool:
        return kind in ("skill", "mcp") and scope in (None, kind) and (not names or name in names)

    items = [(tier, item) for tier, item in entries if wanted(_kind(item), short_name(item.get("what")))]
    seen = [f for f in findings if wanted("mcp" if f.what.startswith("MCP server") else
                                          "module" if f.what.startswith("module ") else "skill",
                                          short_name(f.what))]
    return items, seen


def _check_names(names: tuple[str, ...], entries: list[tuple[str, dict]], findings: list[PinFinding]) -> None:
    """A name nobody declared is a mistake worth saying out loud, not an empty success."""
    known = {short_name(item.get("what")) for _tier, item in entries} | {short_name(f.what) for f in findings}
    for name in names:
        if name not in known:
            raise ValueError(t("No third-party item called '{name}' is declared on this machine.", name=name))


def _photographer(machine: Machine) -> Callable[[], dict[str, str]] | None:
    if machine.snapshot is not None or not machine.sync:
        return machine.snapshot
    from nexgen_core.thirdparty_snapshot import take

    return lambda: take(machine.home, machine.vault, machine.state)


def _put_back(machine: Machine, backups: dict[str, Path]) -> list[str]:
    """Restores both manifests from the copies taken before the run and regenerates what was written from them."""
    failures = _rollback_bump(skills_manifest(machine.vault), mcp_manifest(machine.vault), backups)
    if machine.sync:
        try:
            failures += [n for n in _rematerialize(machine.vault, machine.home, True, True) if is_error(n)]
        except Exception as exc:  # noqa: BLE001 - reported as a failed restore, never raised
            failures.append(ERROR + t("could not regenerate the configurations ({error})", error=exc))
    return failures


def _apply(machine: Machine, raisable: list[dict], *, auto: bool = False) -> tuple[list[dict], list[str]]:
    """Moves the pins under the same locks as every other bump; returns what moved and the notes.

    The doctor is photographed before and after. If a check got worse, the manifests come back from the
    copies taken first (the restore the bump itself uses) and nothing is committed.
    """
    from nexgen_core.lock import HostLock, host_mutation

    photograph = _photographer(machine)
    with HostLock(lock_path=machine.state / "third-party-bump.lock", timeout=30, command_name="third-party-bump"),             host_mutation("third-party-bump", state_dir=machine.state, timeout=30):
        verify = machine.verify
        if verify is None and machine.sync:
            verify = _live_verifier(machine.home, machine.vault)
        before = photograph() if photograph else None
        copies = {key: _backup(path) for key, path in (("skills", skills_manifest(machine.vault)),
                                                       ("mcp", mcp_manifest(machine.vault)))}
        copies = {key: path for key, path in copies.items() if path is not None}
        try:
            _bumps, notes, moved = apply_plan(raisable, machine.vault, sync=machine.sync, home=machine.home,
                                              verify=verify)
            worse = worsened(before, photograph()) if moved and photograph else []
            if worse:
                failures = _put_back(machine, copies)
                return [], notes + [ERROR + t("The doctor got worse after the update ({checks}): every pin is back where it was.",
                                               checks=", ".join(worse))] + [ERROR + f for f in failures]
            if moved:
                _commit_manifests(machine.vault, moved, auto=auto)
                _record_applied(machine.state, moved)
        finally:
            for copy in copies.values():
                copy.unlink(missing_ok=True)
    return moved, notes


def _updated_entry(item: dict, approved_by: str | None, now: float) -> dict:
    entry = {"name": short_name(item.get("what")), "kind": _kind(item), "from": item.get("pinned"),
             "to": item.get("upstream"), "target": item.get("target")}
    if approved_by:
        entry.update({"approved_by": approved_by, "approved_at": now})
    return entry


def _note_for(item: dict, notes: list[str]) -> str:
    """The note that names this item, which is why it did not move."""
    what = str(item.get("what"))
    for note in notes:
        if f"'{what}'" in note:
            return note.split(f"'{what}': ", 1)[-1]
    return t("It was not applied.")


def _decide(tier: str, item: dict, asked: bool, held_back: bool, tiers: tuple[str, ...]) -> tuple[bool, str | None]:
    """(moves, refusal): whether this item is applied now, and why an approval was turned down."""
    if tier == "hold":
        if not asked:
            return False, None
        problem = approval_problem(item)
        return problem is None, problem
    return (tier in tiers and not held_back) or asked, None


def process(payload: dict, findings: list[PinFinding], machine: Machine, *, scope: str | None,
            names: tuple[str, ...] = (), approve: tuple[str, ...] = (), by: str | None = None,
            check: bool = False, tiers: tuple[str, ...] = ("auto", "batch"), now: float | None = None) -> dict:
    """One run over the verdicts in `payload`; returns the summary, and saves it unless this is only a look."""
    now = time.time() if now is None else now
    run = summary.empty(now)
    entries = _entries(payload)
    _check_names(tuple(names) + tuple(approve), entries, findings)
    state = summary.read_state(machine.state)
    items, seen = _select(entries, findings, scope, tuple(names) + (tuple(approve) if names else ()))
    raisable: list[dict] = []
    tier_of: dict[str, str] = {}
    approved_by: dict[str, str] = {}
    for tier, item in items:
        name, what = short_name(item.get("what")), str(item.get("what"))
        asked = name in approve
        held_back = summary.is_held_back(state["held_back"], name, str(item.get("upstream")))
        moves, refusal = _decide(tier, item, asked, held_back and not asked, tiers)
        if moves and not check:
            raisable.append(item)
            tier_of[what] = tier
            if tier == "hold" or asked:
                approved_by[what] = approver(by)
        else:
            run["waiting"].append(_waiting(item, tier, refused=refusal, held_back=held_back and not asked))
    run["retired"] = [_retired(f) for f in seen if f.deprecated]
    run["unchanged"] = sum(1 for f in seen if f.upstream is not None and not f.stale and not f.deprecated)

    held_back_now = list(state["held_back"])
    if raisable:
        moved, notes = _apply(machine, raisable, auto=all(tier_of[str(i.get('what'))] == 'auto' for i in raisable))
        moved_whats = {str(i.get("what")) for i in moved}
        failed = [n for n in notes if is_error(n)]
        run["updated"] = [_updated_entry(i, approved_by.get(str(i.get("what"))), now) for i in moved]
        for item in raisable:
            if str(item.get("what")) in moved_whats:
                continue
            if failed:
                reason = failed[0].removeprefix(ERROR)
                run["rolled_back"].append({"name": short_name(item.get("what")), "kind": _kind(item), "reason": reason})
                held_back_now.append({"name": short_name(item.get("what")), "kind": _kind(item),
                                      "version": item.get("upstream"), "reason": reason, "at": now})
            else:
                run["waiting"].append({**_waiting(item, tier_of[str(item.get("what"))]), "reason": _note_for(item, notes)})
        run["ok"] = not failed
    announce(machine, run)
    if not check:
        summary.record(machine.state, run, held_back=held_back_now if held_back_now != state["held_back"] else None)
    return run


def announce(machine: Machine, run: dict) -> None:
    """Publishes what moved and records whether that worked, in the summary."""
    if not run["updated"]:
        return
    run["published"], note = publish_updates(machine.vault, [u["name"] for u in run["updated"]], machine.publish)
    if note:
        run["notes"].append(note)


def machine_for(home: Path | None, vault_data: Path | None, state_dir: Path | None, *, sync: bool = True,
                verify=None, snapshot=None, publish=None) -> Machine:
    """The machine a command works on: this one unless a test (or `--vault`-like override) says otherwise."""
    resolved_home = resolve_home(home)
    return Machine(resolved_home, resolve_vault_data(resolved_home, override=vault_data),
                   resolve_state_dir(resolved_home, override=state_dir), sync=sync, verify=verify, snapshot=snapshot,
                   publish=publish)


def run_update(*, scope: str, names: tuple[str, ...] = (), approve: tuple[str, ...] = (), by: str | None = None,
               check: bool = False, home: Path | None = None, vault_data: Path | None = None,
               state_dir: Path | None = None, sync: bool = True, verify=None, watch=None, snapshot=None, publish=None,
               now: float | None = None) -> dict:
    """The command: ask upstream now, then `process`. With `check` nothing is written anywhere."""
    machine = machine_for(home, vault_data, state_dir, sync=sync, verify=verify, snapshot=snapshot, publish=publish)
    reason = None if check else readonly_reason(machine.vault, home=machine.home)
    if reason:
        # A clone that may only read would commit the pins as work nobody can publish.
        raise RuntimeError(t("This machine does not write the Vault: {reason}", reason=reason))
    if check:
        with tempfile.TemporaryDirectory(prefix="nexgen-tp-check-") as scratch:
            payload, findings = inspect_upstream(machine.home, machine.vault, Path(scratch), watch=watch)
    else:
        payload, findings = inspect_upstream(machine.home, machine.vault, machine.state, watch=watch)
    return process(payload, findings, machine, scope=scope, names=names, approve=approve, by=by, check=check,
                   now=now)


def _findings_from_watch(state: Path) -> list[PinFinding]:
    """What the watch just left in the state folder, as findings: the beat judged them an instant ago."""
    import json

    try:
        data = json.loads((state / "nexgen" / STATUS_FILE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="no readable watch file means no withdrawn versions to list; the update itself does not depend on it"
        return []
    pins = data.get("pins") if isinstance(data, dict) else None
    return [PinFinding(kind=str(p.get("kind")), what=str(p.get("what")), pinned=str(p.get("pinned")),
                       upstream=p.get("upstream"), stale=bool(p.get("stale")), deprecated=p.get("deprecated"))
            for p in pins or [] if isinstance(p, dict)]


def beat_update(payload: dict, vault_data: Path | None, home: Path | None, state_dir: Path | None, *,
                sync: bool = True) -> dict:
    """The hourly beat's run: the same machinery, limited by `NEXGEN_THIRDPARTY_AUTO`, never raising, never notifying.

    Returns the small dict the beat has always put in its answer, now with what waits and what was put back.
    """
    from nexgen_core.lock import LockTimeoutError

    try:
        if not _entries(payload):
            return {"ok": True, "applied": 0}
        machine = machine_for(home, vault_data, state_dir, sync=sync)
        run = process(payload, _findings_from_watch(machine.state), machine, scope=None, tiers=beat_tiers())
        failed = [r["reason"] for r in run["rolled_back"]]
        return {"ok": run["ok"], "applied": len(run["updated"]), "error": "; ".join(failed) if failed else None,
                "waiting": len(run["waiting"]), "rolled_back": len(run["rolled_back"]), "published": run["published"]}
    except LockTimeoutError:
        return {"ok": True, "applied": 0, "busy": True}
    except Exception as exc:  # noqa: BLE001 - the beat reports a failed update in its answer, never raises
        return {"ok": False, "error": str(exc)}
