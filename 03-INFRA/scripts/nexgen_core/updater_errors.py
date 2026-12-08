"""What can go wrong in an update, and the exit codes a wrapper reads from it.

One job: the error types and exit codes of `nexgen update`. `updater.py` re-exports every name, so
`updater.UpdateError` and `updater.EXIT_REFUSED` stay what callers and tests have always used.
"""
from __future__ import annotations

from pathlib import Path

from nexgen_core.errors import NexgenError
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
