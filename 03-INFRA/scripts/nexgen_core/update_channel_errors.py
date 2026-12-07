"""What a channel can refuse to do, as errors an update turns into exit codes.

One job: the three channel error types. `update_channel` re-exports them, so `update_channel.ChannelError` stays
the name callers and tests use.
"""
from __future__ import annotations

from nexgen_core.errors import NexgenError


class ChannelError(NexgenError, RuntimeError):
    """A channel cannot answer right now, and the reason is actionable."""


class ChannelRefused(ChannelError):
    """The channel answered, and the answer must not be installed (exit 70)."""


class ChannelNotProved(ChannelRefused):
    """Nothing newer is ready yet: no gate has judged it, or it carries no signature.

    It is a refusal in the sense that nothing is installed, but it is not an
    event: it clears itself at the next push the gates or the keys accept, and
    it arrives every hour while a commit waits. The heartbeat turns exit 70 into
    an alert, so this one carries a quiet exit instead: a warning that repeats
    without anything to fix only teaches people to ignore the real ones.
    """
