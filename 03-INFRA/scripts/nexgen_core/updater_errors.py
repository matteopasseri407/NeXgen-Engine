"""What can go wrong in an update, and the exit codes a wrapper reads from it.

One job: the error types and exit codes of `nexgen update`. `updater.py` re-exports every name, so
`updater.UpdateError` and `updater.EXIT_REFUSED` stay what callers and tests have always used.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.errors import NexgenError
from nexgen_core.i18n import t
from nexgen_core.lock import EXIT_BUSY_MANUAL

#: Exit codes the heartbeat turns into alerts. 0 and 1 keep their old meaning.
EXIT_REFUSED = 70
EXIT_ROLLED_BACK = 71
EXIT_ROLLBACK_FAILED = 72
#: Asked for a yes with no keyboard to give it: a bot reads this and reruns with --yes.
EXIT_NEEDS_CONFIRMATION = 2


class UpdateError(NexgenError, RuntimeError):
    """A safe, actionable update failure."""


class UpdateRefused(UpdateError):
    """The release signature is wrong, or made by a key this install does not pin."""

    exit_code = EXIT_REFUSED


class StepTimeout(UpdateError):
    """A command ran past the limit of its step and was stopped; `waited` is how long it was given."""

    def __init__(self, message: str, *, waited: float):
        super().__init__(message)
        self.waited = waited


class InTheWay(UpdateError):
    """The new version changes files the person changed too: nothing moved, and the files are named."""

    step = "merge"
    #: How many names fit in the sentence before "and N more".
    SHOWN = 8

    def __init__(self, files: list[str], folder: Path):
        more = len(files) - self.SHOWN
        named = "".join(f"\n  {name}" for name in files[: self.SHOWN]) + (f"\n  +{more}" if more > 0 else "")
        self.files = tuple(files)
        self.remedy = t(
            "Move your copy of what is listed out of {folder}, to the Desktop for example, then run 'nexgen update --yes' "
            "again: the new version takes its place and you can copy your changes back into it.", folder=folder,
        )
        super().__init__(
            t("The new version changes files that you changed too, so nothing was installed and nothing of yours was touched:")
            + f"{named}\n{self.remedy}"
        )


class ConfirmationNeeded(UpdateError):
    """The update needs a yes and there is no keyboard to give it."""

    exit_code = EXIT_NEEDS_CONFIRMATION
    step = "confirm"
    remedy = "Run 'nexgen update --yes' to install the update the plan above describes."


class LockBusy(UpdateError):
    """Another sync holds the host lock: the manual update gives up with the code a wrapper retries on."""

    exit_code = EXIT_BUSY_MANUAL


class PostMergeError(UpdateError):
    """An update mutation began and recovery needs the previous engine ref.

    `step` and `cause` are what the person is told; `notes` is what going back could not do.
    """

    step = ""
    cause = ""
    notes: tuple[str, ...] = ()

    def __init__(self, message: str, *, previous_head: str, engine_repo: Path):
        super().__init__(message)
        self.previous_head = previous_head
        self.engine_repo = engine_repo
