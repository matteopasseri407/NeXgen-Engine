"""`nexgen skill add` and `nexgen skill remove`: declare or drop one skill without editing the manifest by hand.

A bot in a chat and the Orca panel run these two commands, so neither asks anything and both answer with one
payload. A local Vault skill is declared as it is. A third-party one is pinned to the commit of today and judged
first by the guardian that judges updates (`skill_add_judge`): prose and small passes, a change a person must
read waits for `--approve` (the same word as `skills update --approve`), and what an approval can never lift
(a new script, hook wiring, a link, an executable file) is refused. Only the entry's own lines are written or
removed, through the same locked, backed-up edit as `skill target`; nothing of the skill is executed and
nothing is materialized here (the payload says `needs_sync`, and the command aligns unless told not to).
"""
from __future__ import annotations

import json
import re

from nexgen_core.config import SKILL_TARGETS, load_skills_manifest
from nexgen_core.depwatch_git import remote_head
from nexgen_core.i18n import t
from nexgen_core.manifest_text import delete_entry, entry_span, insert_entry
from nexgen_core.paths import resolve_home, resolve_state_dir, resolve_vault_data, skills_manifest
from nexgen_core.skill_add_judge import judge_new_skill
from nexgen_core.skill_sources import COMMIT_SHA_RE, is_foreign_skill, is_safe_skill_name
from nexgen_core.skill_targets import _edit_manifest
from nexgen_core.thirdparty_approve import approval_problem
from nexgen_core.thirdparty_guard_scope import BATCH

_REPO = r"([A-Za-z0-9][\w.-]*/[A-Za-z0-9][\w.-]*?)"
_GITHUB_FORMS = (re.compile(rf"^(?:github:)?{_REPO}(?:\.git)?$"), re.compile(rf"^https://github\.com/{_REPO}(?:\.git)?/?$"))
Result = tuple[int, str, "dict | None"]


def parse_source(source: str) -> tuple[str, str | None] | None:
    """('vault', None) or ('github', 'owner/name'); None for anything else."""
    text = source.strip()
    if text == "vault":
        return "vault", None
    for form in _GITHUB_FORMS:
        match = form.match(text)
        if match:
            return "github", match.group(1)
    return None


def _entry_lines(name: str, origin: str, repo: str | None, pin: str | None, path: str | None,
                 clis: list[str] | None) -> list[str]:
    lines = [f"  {name}:", f"    origin: {origin}"]
    if origin == "github":
        lines += [f"    repo: {repo}", f"    commit: {pin}"]
        lines += [f"    path: {json.dumps(path)}"] if path else []
        lines.append("    exposure: lazy")
    if clis:
        lines.append("    targets: [" + ", ".join(json.dumps(cli) for cli in clis) + "]")
    return lines


def _declared(manifest) -> tuple[dict | None, str]:
    try:
        return load_skills_manifest(manifest).get("skills") or {}, ""
    except Exception as exc:  # noqa: BLE001 - config error is reported, never raises
        return None, t("cannot read the skills manifest ({error}); fix it first", error=exc)


def _refusal(name: str, source: str, clis: list[str] | None, skills: dict) -> str | None:
    """Why this request cannot work, or None."""
    if not is_safe_skill_name(name):
        return t("'{name}' cannot be a skill name: it has to be a plain folder name", name=name)
    if is_foreign_skill(name):
        return t("'{name}' belongs to Orca, which installs and updates it itself", name=name)
    unknown = [cli for cli in clis or [] if cli not in SKILL_TARGETS]
    if unknown:
        return t("unknown CLI '{cli}' (known: {known})", cli=unknown[0], known=", ".join(sorted(SKILL_TARGETS)))
    if parse_source(source) is None:
        return t("'{source}' is not a source: use 'vault' or a GitHub repository (owner/name)", source=source)
    if name in skills:
        return t("'{name}' is already in the skills manifest: switch it with 'nexgen skill target' or take it out with 'nexgen skill remove' first", name=name)
    return None


def _payload(name: str, origin: str, entry: str, dry_run: bool) -> dict:
    return {"name": name, "before": False, "after": True, "changed": True, "needs_sync": True,
            "dry_run": dry_run, "origin": origin, "waiting": False, "entry": entry}


def _judged(name: str, repo: str, scope: str, approve: bool, command: str) -> tuple[Result | None, dict]:
    """The guardian's answer: a result to return as it is (refusal, or waiting), or None to go on; plus the facts."""
    head = remote_head(repo)
    if not head or not COMMIT_SHA_RE.match(head):
        return (2, t("cannot reach '{repo}' to pin it: try again when you are online", repo=repo), None), {}
    finding = judge_new_skill(f"skill '{name}' (github {repo})", repo, head, scope)
    facts = {"pin": head, "verdict": finding.verdict, "reasons": finding.reasons, "plain": finding.plain}
    if finding.verdict == BATCH:
        return None, facts
    problem = approval_problem({"target": {}, "reasons": finding.reasons})
    if problem:
        return (2, problem, None), facts
    if approve:
        return None, facts
    message = t("'{name}' needs your yes before it is turned on ({reason}). Read it, then run: {command}",
                name=name, reason=finding.reasons[0], command=command)
    waiting = {"name": name, "before": False, "after": False, "changed": False, "needs_sync": False,
               "dry_run": False, "waiting": True, "command": command, **facts}
    return (0, message, waiting), facts


def add_skill(name: str, source: str, *, clis: list[str] | None = None, path: str | None = None,
              approve: bool = False, dry_run: bool = False, home=None, vault_data=None) -> Result:
    """Declares one skill; the answer is (exit code, sentence, payload), the payload None on a refusal."""
    home_dir = resolve_home(home)
    vault = resolve_vault_data(home_dir, vault_data)
    manifest = skills_manifest(vault)
    skills, problem = _declared(manifest)
    if skills is None:
        return 2, problem, None
    refusal = _refusal(name, source, clis, skills)
    if refusal:
        return 2, refusal, None
    origin, repo = parse_source(source)  # type: ignore[misc]
    facts: dict = {}
    if origin == "vault":
        if not (vault / "03-INFRA" / "agent-universal-layer" / "skills" / name / "SKILL.md").is_file():
            return 2, t("there is no folder '{name}' with a SKILL.md in the Vault's skills: create it there first", name=name), None
    else:
        command = f"nexgen skill add {name} --source {source}" + (f" --path {path}" if path else "") + " --approve"
        stop, facts = _judged(name, repo, path or ".", approve, command)  # type: ignore[arg-type]
        if stop:
            return stop
    lines = _entry_lines(name, origin, repo, facts.get("pin"), path, clis)
    payload = {**_payload(name, origin, "\n".join(lines), dry_run), **facts}
    if dry_run:
        return 0, t("dry run (nothing written). Entry to add under 'skills:':\n{entry}", entry=payload["entry"]), payload
    return _write(name, manifest, resolve_state_dir(home_dir), lines, payload)


def _write(name: str, manifest, state_dir, lines: list[str], payload: dict) -> Result:
    def edit(raw_text: str):
        if entry_span(raw_text, name) is not None:
            return None, t("'{name}' is already in the skills manifest: nothing was written.", name=name)
        return insert_entry(raw_text, "skills", lines), ""

    ok, message, backup = _edit_manifest(manifest, state_dir, edit)
    if not ok:
        return 2, message, None
    return 0, t("skill '{name}' added to the skills manifest. Backup: {backup}.", name=name, backup=backup), payload


def _kept_folder(vault, name: str, payload: dict) -> str:
    """A skill written in the Vault is the person's content: its folder stays, and the answer says so.

    Returns the sentence for the person, empty when there is no folder; the same goes into the payload.
    """
    folder = vault / "03-INFRA" / "agent-universal-layer" / "skills" / name
    if payload["origin"] != "vault" or not folder.is_dir():
        return ""
    note = t("The folder stays ({path}): delete it yourself if you do not need it.", path=folder)
    payload.update(kept_folder=str(folder), note=note)
    return " " + note


def remove_skill(name: str, *, dry_run: bool = False, home=None, vault_data=None) -> Result:
    """Takes one skill's entry out of the manifest: only its own lines go, the engine's skills stay."""
    home_dir = resolve_home(home)
    vault = resolve_vault_data(home_dir, vault_data)
    manifest = skills_manifest(vault)
    skills, problem = _declared(manifest)
    if skills is None:
        return 2, problem, None
    entry = skills.get(name)
    if not isinstance(entry, dict):
        return 2, t("no skill named '{name}' in the skills manifest", name=name), None
    if entry.get("origin") == "engine":
        return 2, t("'{name}' ships with the engine and cannot be removed: turn it off for a CLI with 'nexgen skill target {name} --cli <cli> off'", name=name), None
    payload = {"name": name, "before": True, "after": False, "changed": True, "needs_sync": True,
               "dry_run": dry_run, "origin": entry.get("origin", "vault")}
    kept = _kept_folder(vault, name, payload)
    if dry_run:
        return 0, t("dry run (nothing written): skill '{name}' would be removed from the skills manifest.", name=name) + kept, payload

    def edit(raw_text: str):
        new_text = delete_entry(raw_text, name)
        if new_text is None:
            return None, t("cannot find the block of '{name}' in the skills manifest; remove it by hand.", name=name)
        return new_text, ""

    ok, message, backup = _edit_manifest(manifest, resolve_state_dir(home_dir), edit)
    if not ok:
        return 2, message, None
    return 0, t("skill '{name}' removed from the skills manifest. Backup: {backup}.", name=name, backup=backup) + kept, payload
