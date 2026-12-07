"""Planning a bump: read the manifests, decide which pins may move, rewrite the pin text.

One job: the steps of `apply_plan` that run before anything is written. Each step is one function that
returns what the next one needs; `thirdparty_bump.apply_plan` calls them in order and `thirdparty_bump`
re-exports `_schedule_item`.
"""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from nexgen_core.action_notes import ERROR
from nexgen_core.i18n import t
from nexgen_core.paths import mcp_manifest, skills_manifest
from nexgen_core.thirdparty_bump_plan import _replace_in_entries, _target_of


class Manifests(NamedTuple):
    skills_path: Path
    mcp_path: Path
    skills_text: str
    mcp_text: str
    skills_raw: dict
    mcp_raw: dict


def read_manifests(vault_data: Path) -> tuple[Manifests | None, list[str]]:
    """Step 1: the text and the parsed entries of both manifests, or the note that says why not."""
    skills_path = skills_manifest(vault_data)
    mcp_path = mcp_manifest(vault_data)
    try:
        skills_text = skills_path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, [f"{ERROR}cannot read {skills_path}: {exc}"]
    try:
        mcp_text = mcp_path.read_text(encoding="utf-8") if mcp_path.is_file() else ""
    except OSError as exc:
        return None, [f"{ERROR}cannot read {mcp_path}: {exc}"]

    try:
        from nexgen_core.config import load_mcp_manifest, load_skills_manifest

        skills_raw = load_skills_manifest(skills_path).get("skills", {})
        mcp_raw = load_mcp_manifest(mcp_path).get("servers", {}) if mcp_path.is_file() else {}
    except Exception as exc:  # noqa: BLE001 - bump failure is reported, never raises
        return None, [f"{ERROR}cannot parse manifests, refusing to bump on corrupt config ({type(exc).__name__})"]
    return Manifests(skills_path, mcp_path, skills_text, mcp_text, skills_raw, mcp_raw), []


def _approved(raisable: list[dict], change: tuple, name: str, field: str | None) -> bool:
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


def _skill_carriers_of_sha(skills_raw: dict, sha: str) -> list[tuple[str, str]]:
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


def _skill_carriers_of_token(skills_raw: dict, token: str) -> list[str]:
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


def _mcp_carriers_of_token(mcp_raw: dict, token: str) -> list[str]:
    from nexgen_core.depwatch import _command_tokens  # noqa: E402

    carriers = []
    for n, srv in mcp_raw.items():
        if isinstance(srv, dict) and token in _command_tokens(srv):
            carriers.append(n)
    return carriers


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


def _moved_note(item: dict) -> str:
    return t("'{what}': pin already moved, skipped", what=item.get("what"))


def _plan_npm_pin(item: dict, target: dict, old: str, new: str, manifests: Manifests,
                  schedule: Callable[..., bool], notes: list[str]) -> None:
    package = str(target.get("package") or "")
    token_old, token_new = f"{package}@{old}", f"{package}@{new}"
    if target.get("manifest") == "mcp":
        carriers = [(n, None) for n in _mcp_carriers_of_token(manifests.mcp_raw, token_old)]
        if not carriers:
            notes.append(_moved_note(item))
            return
        schedule(item, "mcp", token_old, token_new, carriers, None)
        return
    entry = manifests.skills_raw.get(str(target.get("skill") or "")) or {}
    if entry.get("origin") == "upstream":
        # The bytes come from the vendor's own installer, never
        # from this pin: rewriting the spec alone would claim a
        # version that isn't installed. Held for the installer.
        notes.append(t("'{what}': upstream-owned, update it with its installer",
                       what=item.get("what")))
        return
    carriers = [(n, None) for n in _skill_carriers_of_token(manifests.skills_raw, token_old)]
    if not carriers:
        notes.append(_moved_note(item))
        return
    schedule(item, "skills", token_old, token_new, carriers, None)


def _plan_git_pin(item: dict, target: dict, old: str, new: str, manifests: Manifests,
                  schedule: Callable[..., bool], notes: list[str]) -> None:
    # One field per change: a commit approval never touches a
    # deps.rev with the same SHA, even in the same entry.
    field = str(target.get("field") or "commit")
    carriers = [(n, f) for (n, f) in _skill_carriers_of_sha(manifests.skills_raw, old) if f == field]
    if not carriers:
        notes.append(_moved_note(item))
        return
    schedule(item, "skills", old, new, carriers, field)


def schedule_changes(raisable: list[dict], manifests: Manifests) -> tuple[dict, list[str]]:
    """Step 2: group the approved pin moves by (kind, manifest, old, new, field); every refusal is a note."""
    notes: list[str] = []
    planned: dict[tuple, dict] = {}

    def _is_approved(change: tuple, name: str, field: str | None) -> bool:
        return _approved(raisable, change, name, field)

    def _schedule(item: dict, where: str, old: str, new: str,
                  carriers: list, field: str | None) -> bool:
        return _schedule_item(planned, notes, _is_approved, item, where, old, new, carriers, field)

    for item in raisable:
        target = _target_of(item)
        old, new = str(item.get("pinned") or ""), str(item.get("upstream") or "")
        if not old or not new or old == new:
            continue
        kind = str(target.get("kind") or "")
        if kind == "git-commit":
            _plan_git_pin(item, target, old, new, manifests, _schedule, notes)
        elif kind == "npm-version":
            _plan_npm_pin(item, target, old, new, manifests, _schedule, notes)
        else:
            notes.append(t("'{what}': no precise target, skipped", what=item.get("what")))
    return planned, notes


def replace_pins(planned: dict, manifests: Manifests, notes: list[str]) -> tuple[str, str]:
    """Step 3: field-scoped replacements; only the approved carriers' own pin lines change.

    A comment mentioning the same string, or a held field with the same SHA, can never be dragged along.
    """
    new_skills, new_mcp = manifests.skills_text, manifests.mcp_text
    for (kind, where, old, new, field), group in planned.items():
        if where == "skills":
            new_skills, replaced = _replace_in_entries(new_skills, group["carriers"], old, new)
        else:
            new_mcp, replaced = _replace_in_entries(new_mcp, group["carriers"], old, new)
        group["replaced"] = replaced
        if not replaced:
            for item in group["items"]:
                notes.append(_moved_note(item))
    return new_skills, new_mcp


def moved_pins(planned: dict, notes: list[str]) -> tuple[int, list[dict]]:
    """Step 5: count and name the pins that really moved, one note each."""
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
    return bumps, moved
