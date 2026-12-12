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
    ("sync",), ("update",), ("skills", "update"), ("mcp", "update"), ("skills", "target"), ("mcp", "target"), ("orca", "clean"),
    ("mcp", "add"), ("mcp", "remove"), ("skills", "add"), ("skills", "remove"), ("vault", "push"), ("vault", "groom"),
    ("init",), ("local", "use"), ("local", "stop"),
    ("local", "add"), ("local", "remove"), ("secret", "set"), ("secret", "remove"),
    ("mcp", "exposure"), ("team", "adopt"), ("orca", "apply"), ("vault", "unsaved"),
    ("vault", "dream"),
})

#: Visible commands that only read: each still offers `--json` when it prints a result.
READS = frozenset({
    ("plan",), ("doctor",), ("info",), ("skills", "list"), ("mcp", "plan"), ("team", "plan"), ("team", "offer"),
    ("orca", "plan"), ("orca", "quota"), ("vault", "map"), ("secret", "status"), ("secret", "list"), ("local", "status"),
    ("local", "list"),
})

#: Visible commands that can stop and ask a person: each must offer `--yes` so nothing waits on a keyboard.
ASKS = frozenset({("update",), ("vault", "groom"), ("init",)})

#: Writing commands outside the person's short help page.
HIDDEN_WRITES = frozenset({
    ("role", "set"), ("deploy", "vault-mcp"), ("modules", "set"), ("modules", "add"),
    ("modules", "remove"), ("stack", "up"), ("pull",), ("guard",), ("runtime", "ensure"),
    ("vault", "publish"), ("publish",), ("skills", "bump"), ("mcp", "bump"),
    ("mcp", "try"), ("mcp", "promote"), ("mcp", "drop"),
    ("skills", "sync"), ("skills", "adopt"), ("skills", "index"),
    ("import",), ("stack", "down"), ("vault", "quarantine"), ("config",),
    ("secret", "set-host"), ("secret", "rename"), ("browser", "mode"),
    ("space", "add"), ("space", "remove"), ("space", "grant"), ("space", "revoke"),
    ("role", "assign"), ("role", "unassign"), ("nightly", "on"), ("nightly", "off"), ("nightly", "run"),
})
HIDDEN_READS = frozenset({
    ("runtime", "check"), ("tool", "now"), ("maintainer", "status"), ("preflight",),
    ("upgrades",), ("inventory",), ("vault", "lifecycle"), ("skills", "find"), ("skills", "show"),
    ("skills", "path"), ("skills", "validate"), ("stack", "status"), ("stack", "logs"),
    ("modules", "list"), ("mcp", "trials"), ("mcp", "list"), ("mcp", "check"), ("thirdparty", "status"),
    ("council",), ("quota",), ("models",), ("openclaw",),
    ("usage",), ("bootstrap-alerts",), ("mcp", "bridge"), ("tool", "quota"), ("tool", "usage"),  # retired: one line
    ("vault",), ("skills",), ("stack",), ("deploy",), ("modules",), ("tool",),
    ("thirdparty",), ("role",), ("team",), ("orca",), ("secret",), ("browser",),
    ("nightly",), ("nightly", "status"),
    ("space",), ("space", "list"), ("space", "show"),
    ("secret", "get"), ("secret", "set-oauth"),  # always refused, nothing changes
    ("memory",), ("memory", "status"),
})

#: The dispatcher hands these complete argument vectors to a different parser.
EXCEPTIONS = {
    ("secret", "doctor"): "Old verb of a Vault's own manager: runs 'doctor' and 'secret status' in turn.",
    ("local",): "The local parser's verbs are checked by their own tests.",
    ("release",): "Maintainer keyboard flow publishes externally and has its own resumable steps.",
    ("tool", "open"): "Launches an interactive application.",
    ("tool", "chrome"): "Retired verb: says what replaced it and exits 2, changing nothing.",
    ("tool", "update-notifier"): "Retired no-op that old shell hooks and boot tasks still call; it changes nothing.",
    ("heartbeat",): "Run hourly by the scheduler this engine installs, not by a person or a bot.",
    ("notify-failure",): "Run by a systemd unit when the guard fails to start; its only job is that alert.",
    ("notify",): "Shows a sample alert on this computer's screen, which only someone looking at it can judge.",
    ("maintainer", "register"): "Declares this installation trusted to ship releases: the maintainer's own keyboard, never a bot.",
}

#: The only commands that take options this parser does not know: they hand them to a tool with its own parser.
#: Anywhere else an unknown option is a typo, and swallowing it runs the command without what was asked.
FORWARDS = frozenset({
    ("update",), ("vault", "groom"), ("vault", "map"), ("vault", "lifecycle"), ("tool", "now"), ("tool", "open"),
})

#: Commands that hand their options to another parser, so the options are read from there.
def forwarded_options() -> dict[tuple[str, ...], argparse.ArgumentParser]:
    """The parser that owns the options of a command that forwards them."""
    from nexgen_core import updater

    return {("update",): updater.build_parser()}
