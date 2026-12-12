"""A company's memory: the first version of the spaces registry and this computer's role.

One job: express the installer's answers as changes of `spaces.yaml` through the registry's own
API (`nexgen_core.spaces`), never in a format of its own, and say what is left to a person.
It needs the engine's libraries: import it inside a function, never at the top of what the
installer loads before its environment exists.

A computer is given only the spaces this run creates. A space that already exists is somebody's
decision: the run names the command that grants it and changes nothing.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.memory.choice import COMMON_SPACE, Choice, ChoiceError
from nexgen_core.paths import mcp_manifest, resolve_state_dir
from nexgen_core.spaces import changes, edit, node, parse
from nexgen_core.spaces.edit import ChangeError
from nexgen_core.spaces.reader import SpacesError


def registry_path(vault: Path) -> Path:
    return node.registry_path(mcp_manifest(Path(vault)))


def _change(choice: Choice, text: str) -> str:
    if not text.strip():  # the first one also writes the common space, given to every computer
        text = changes.add(text, COMMON_SPACE, title="Company knowledge", connector="vault-library",
                           repo="knowledge-vault", port=None, nodes=[])
    for name in choice.spaces:
        if name not in parse(text).spaces:
            text = changes.add(text, name, title=name.replace("-", " ").capitalize(), connector=f"vault-{name}",
                               repo=f"vault-{name}", port=None, nodes=[choice.computer])
    if choice.role and choice.role in parse(text).roles:
        text = changes.assign(text, choice.computer, choice.role)
    return text


def _refused(exc: Exception) -> ChoiceError:
    remedy = exc.problems[0].remedy if isinstance(exc, SpacesError) else getattr(exc, "remedy", "nexgen doctor")
    return ChoiceError(str(exc), remedy)


def preview(vault: Path, choice: Choice) -> tuple[str, str]:
    """(registry as it is, registry as it would be), reading only."""
    path = registry_path(vault)
    try:
        old = edit.read_text(path) if path.is_file() else ""
        new = _change(choice, old)
        parse(new, path)
    except (SpacesError, ChangeError) as exc:
        raise _refused(exc) from exc
    return old, new


def write(vault: Path, choice: Choice, home: Path | None = None) -> bool:
    """Writes the registry; True when it changed."""
    try:
        old, new = edit.write(registry_path(vault), lambda text: _change(choice, text),
                              state_dir=resolve_state_dir(home), dry_run=False)
    except (SpacesError, ChangeError) as exc:
        raise _refused(exc) from exc
    return old != new


def _step(step_id: str, who: str, command: str, note: str) -> dict[str, str]:
    return {"id": step_id, "who": who, "command": command, "note": note}


def steps(choice: Choice, old: str, new: str) -> list[dict[str, str]]:
    """What no installer does: tokens, server instances, grants and role definitions."""
    registry = parse(new)
    found = [_step(f"space-{number}", "bot" if item["where"] == "here" else "person", item["command"] or "",
                   t("[{where}] {what}", where=item["where"], what=item["what"]))
             for number, item in enumerate(changes.next_steps(old, new), 1)]
    granted = registry.access(choice.computer)
    for name in choice.spaces:
        if name not in granted:
            found.append(_step(f"grant-{name}", "person", f"nexgen space grant {name} {choice.computer}",
                               t("The space '{name}' already exists: whoever runs the company decides who gets it.",
                                 name=name)))
    if choice.role and choice.role not in registry.roles:
        found.append(_step("declare-role", "person", f"nexgen role assign {choice.computer} {choice.role}",
                           t("First write the role '{role}' under 'roles:' in {path}, then run this.",
                             role=choice.role, path="spaces.yaml")))
    return found


def missing(vault: Path, computer: str, role: str) -> list[tuple[str, str]]:
    """What a company computer still lacks, as `(what, how)`; names only, never a value."""
    try:
        registry = node.registry_of_vault(Path(vault))
    except SpacesError as exc:
        return [(t("a valid spaces registry"), exc.problems[0].remedy)]
    if registry is None:
        return [(t("the spaces registry"), "nexgen init --for company")]
    found: list[tuple[str, str]] = []
    for row in node.status(registry, computer):
        for name, present in ((row["address"], row["address_present"]), (row["token"], row["token_present"])):
            if row["space"] != COMMON_SPACE and not present:
                found.append((name, f"nexgen secret set {name} --this-host"))
    held = {item.name for item in registry.roles_of(computer)}
    if role and role not in held:
        found.append((t("this computer's role '{role}'", role=role), f"nexgen role assign {computer} {role}"))
    return found
