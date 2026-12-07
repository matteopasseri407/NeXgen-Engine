"""Keep the engine's own log warnings out of the doctor's stderr and fold the repeats.

One job: while the checks run, collect every WARNING the engine logs (a manifest loaded by thirty checks logs its
retired-target warning thirty times), hand back each distinct message once with its count, and let nothing reach
stderr in the meantime. The doctor turns them into notices of its own, so the person reads each cause once.
"""
from __future__ import annotations

import contextlib
import logging


class _Collector(logging.Handler):
    """Counts formatted WARNING records by message, in the order they first appeared."""

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.counts: dict[str, int] = {}

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        self.counts[message] = self.counts.get(message, 0) + 1


@contextlib.contextmanager
def capture_log_warnings():
    """Yield a list that, after the block, holds `(message, count)` for each distinct warning logged inside."""
    collector = _Collector()
    root = logging.getLogger()
    previous_level = root.level
    root.addHandler(collector)
    if previous_level > logging.WARNING or previous_level == logging.NOTSET:
        root.setLevel(logging.WARNING)
    found: list[tuple[str, int]] = []
    try:
        yield found
    finally:
        root.removeHandler(collector)
        root.setLevel(previous_level)
        found.extend(collector.counts.items())
