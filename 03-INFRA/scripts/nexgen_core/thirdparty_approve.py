"""What a person's `--approve` may move, and what it never may.

One job: decide, from the guardian's own reasons, whether a held item can be applied once a person said
yes. The guardian stays the only judge: this module never re-judges, it only reads which kind of hold the
guardian wrote.

A hold is one of two things. Either the change is real but needs a person to read it (a touched script,
a bigger diff, a minor or major npm jump): the person says yes and it moves. Or the guardian found
evidence that the source was tampered with or cannot be inspected (a commit that is not reachable,
history that was rewritten, a link or an executable file inside the skill, a new script or hook wiring):
no yes moves that, because the yes was given to a description of the change and the change is not what
the description says. The allowlist below is the first kind; every reason not on it is refused, so a new
guardian rule is refused until someone decides otherwise here.
"""
from __future__ import annotations

import getpass

from nexgen_core.i18n import t

#: The beginnings of the guardian's reasons a person's yes can lift.
APPROVABLE_REASONS = (
    "non-prose files touched",
    "too big to batch blindly",
    "minor jump",
    "major jump",
)


def approval_problem(item: dict) -> str | None:
    """Why a yes cannot move this held item, or None when it can.

    An item with no precise target is not movable at all (a module's component is replaced where it
    runs), and an item whose every reason is on the allowlist is movable.
    """
    if not isinstance(item.get("target"), dict):
        return t("It is replaced where it runs, not from a manifest: nothing here can apply it.")
    reasons = [str(r) for r in item.get("reasons") or []]
    if reasons and all(r.startswith(APPROVABLE_REASONS) for r in reasons):
        return None
    return t("The guardian found something an approval cannot lift ({reason}): read it with --show and edit the manifest by hand if you still want it.",
             reason=reasons[0] if reasons else t("no reason recorded"))


def approver(by: str | None) -> str:
    """Who said yes: the name given, else the account the command runs as."""
    if by and by.strip():
        return by.strip()
    try:
        return getpass.getuser()
    except (OSError, KeyError):  # nexgen: allow reason="a machine with no account name still records the approval, as unknown"
        return "unknown"
