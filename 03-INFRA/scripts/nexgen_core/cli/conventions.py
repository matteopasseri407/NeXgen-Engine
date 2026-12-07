"""The three words every command a person can see agrees on, and which commands they apply to.

One job: say, for each command the help shows, whether it writes (then it has `--dry-run` and `--json`),
whether it can ask a question (then it has `--yes`), and where its options live when the command forwards
them to another parser. A test walks the whole parser against this table, so a new visible command that
is not listed here, or lists the wrong thing, fails there instead of reaching a person.
"""
from __future__ import annotations

import argparse

#: Visible commands that change something: each must offer `--dry-run` (look, change nothing) and `--json`.
WRITES = frozenset({
    ("sync",), ("update",), ("skills", "update"), ("mcp", "update"), ("skills", "target"), ("mcp", "target"),
    ("mcp", "add"), ("mcp", "remove"), ("skills", "add"), ("skills", "remove"), ("vault", "push"), ("vault", "groom"),
    ("init",), ("local", "use"), ("local", "stop"), ("secret", "set"), ("secret", "remove"),
})

#: Visible commands that only read: each still offers `--json` when it prints a result.
READS = frozenset({
    ("plan",), ("doctor",), ("info",), ("skills", "list"), ("mcp", "plan"), ("team", "plan"), ("team", "offer"),
    ("orca", "plan"), ("vault", "map"), ("secret", "status"), ("secret", "list"), ("local", "status"),
})

#: Visible commands that can stop and ask a person: each must offer `--yes` so nothing waits on a keyboard.
ASKS = frozenset({("update",), ("vault", "groom"), ("init",)})

#: Commands that hand their options to another parser, so the options are read from there.
def forwarded_options() -> dict[tuple[str, ...], argparse.ArgumentParser]:
    """The parser that owns the options of a command that forwards them."""
    from nexgen_core import updater

    return {("update",): updater.build_parser()}
