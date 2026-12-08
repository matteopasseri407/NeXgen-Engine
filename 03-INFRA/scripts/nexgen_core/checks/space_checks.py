"""This computer holds exactly the keys of the spaces the registry gives it.

One job: compare the key names this machine has (deposit or environment) with the spaces `spaces.yaml` gives it,
both ways: a missing key is a fault, a key of a space it is not given is a warning. Names only, never a value.
With no registry there is nothing to say about keys. It also names a Vault whose folder rules (rooms) still
sit under their old file name, which was the other thing called spaces.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.i18n import t
from nexgen_core.report import CheckOutcome, Severity
from nexgen_core.spaces import node
from nexgen_core.spaces.reader import SpacesError

#: The folder rules of one notes server (`vault_mcp_server.rooms`): the new name, and the old one it still reads.
ROOMS_FILE = Path("03-INFRA") / "agent-universal-layer" / "rooms.yaml"
OLD_ROOMS_FILE = Path("03-INFRA") / "agent-universal-layer" / "spaces.yaml"


def _old_rooms_file(vault_data: Path) -> list[CheckOutcome]:
    """The rename the person has to make. Order matters: an older server does not know the new name."""
    if not (Path(vault_data) / OLD_ROOMS_FILE).is_file():
        return []
    old, new = OLD_ROOMS_FILE.as_posix(), ROOMS_FILE.as_posix()
    if (Path(vault_data) / ROOMS_FILE).is_file():
        return [CheckOutcome(
            id="spaces.rooms_file", severity=Severity.BROKEN,
            message=t("Both {new} and {old} exist: the notes server refuses to serve until one is left", new=new, old=old),
            action=t("Keep every rule in {new}, delete {old}, then run 'nexgen vault push'.", new=new, old=old),
        )]
    return [CheckOutcome(
        id="spaces.rooms_file", severity=Severity.WARN,
        message=t("The folder rules of the notes server are still in {old}: they are now called rooms, "
                  "and the old name is read for this release only", old=old),
        action=t("First rebuild the server ('nexgen deploy vault-mcp'): an older one does not know the new name "
                 "and would open every room. Then run 'git mv {old} {new}' in the Vault, make its first line "
                 "'rooms:' and run 'nexgen vault push'.", old=old, new=new),
    )]


def _missing(rows: list[dict]) -> list[CheckOutcome]:
    found = []
    tokens = [row for row in rows if not row["token_present"]]
    if tokens:
        found.append(CheckOutcome(
            id="spaces.token_missing", severity=Severity.BROKEN,
            message=t("This computer is given spaces whose token it does not have: {names}",
                      names=", ".join(f"{row['space']} ({row['token']})" for row in tokens)),
            action=t("At this computer's keyboard, run: {commands}",
                     commands="; ".join(f"nexgen secret set {row['token']} --this-host" for row in tokens)),
        ))
    addresses = [row for row in rows if not row["address_present"]]
    if addresses:
        found.append(CheckOutcome(
            id="spaces.address_missing", severity=Severity.WARN,
            message=t("These spaces have no address here, so their connector is not mounted: {names}",
                      names=", ".join(f"{row['space']} ({row['address']})" for row in addresses)),
            action=t("At this computer's keyboard, run: {commands}",
                     commands="; ".join(f"nexgen secret set {row['address']} --this-host" for row in addresses)),
        ))
    return found


def check_spaces(vault_data: Path) -> list[CheckOutcome]:
    """The registry is readable, this computer's keys match it, and no folder rules sit under the old name."""
    return _old_rooms_file(vault_data) + _check_registry(vault_data)


def _check_registry(vault_data: Path) -> list[CheckOutcome]:
    """The registry is readable, and this computer's keys match it."""
    try:
        registry = node.registry_of_vault(vault_data)
    except SpacesError as exc:
        return [CheckOutcome(id="spaces.registry", severity=Severity.BROKEN,
                             message=t("The spaces registry is not valid: {error}", error=exc),
                             action=exc.problems[0].remedy)]
    if registry is None:
        return []
    computer = node.computer_name()
    held = node.key_names_here()
    rows = node.status(registry, computer, held)
    found = _missing(rows)
    extra = node.extra_tokens(registry, computer, held)
    if extra:
        found.append(CheckOutcome(
            id="spaces.token_extra", severity=Severity.WARN,
            message=t("This computer holds tokens of spaces it is not given: {names}",
                      names=", ".join(f"{space} ({token})" for space, token in extra)),
            action=t("Revoke them on the server, then run: {commands}",
                     commands="; ".join(f"nexgen secret remove {token}" for _space, token in extra)),
        ))
    if not rows:
        found.append(CheckOutcome(
            id="spaces.none_here", severity=Severity.WARN,
            message=t("The spaces registry gives no space to this computer ('{computer}').", computer=computer),
            action=t("If that is wrong, run: nexgen space grant <space> {computer}", computer=computer),
        ))
    if not found:
        found.append(CheckOutcome(
            id="spaces.keys", severity=Severity.OK,
            message=t("This computer holds the keys of its {count} space(s), and no other", count=len(rows)),
        ))
    return found
