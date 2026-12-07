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

#: Writing commands outside the person's short help page.
HIDDEN_WRITES = frozenset({
    ("role", "set"), ("deploy", "vault-mcp"), ("modules", "set"), ("modules", "add"),
    ("modules", "remove"), ("stack", "up"), ("pull",), ("guard",), ("runtime", "ensure"),
    ("vault", "publish"), ("publish",), ("skills", "bump"), ("mcp", "bump"),
})
HIDDEN_READS = frozenset({
    ("runtime", "check"), ("tool", "now"), ("maintainer", "status"), ("preflight",),
    ("upgrades",), ("inventory",), ("vault", "lifecycle"), ("skills", "find"), ("skills", "show"),
    ("skills", "path"), ("skills", "validate"), ("stack", "status"), ("stack", "logs"),
    ("modules", "list"), ("mcp", "trials"), ("mcp", "list"), ("thirdparty", "status"),
    ("council",), ("quota",), ("models",), ("openclaw",),
    ("vault",), ("skills",), ("stack",), ("deploy",), ("modules",), ("tool",),
    ("thirdparty",), ("role",), ("team",), ("orca",), ("secret",),
})

#: The dispatcher hands these complete argument vectors to a different parser.
EXCEPTIONS = {
    ("local",): "The local parser's status, use and stop are checked by their own tests.",
    ("release",): "Maintainer keyboard flow publishes externally and has its own resumable steps.",
    ("tool", "open"): "Launches an interactive application.",
    ("tool", "chrome"): "Runs a browser in the foreground.",
}

#: Writing commands still needing a real preview and machine result; never pretend these are complete.
TODO_WRITES = {
    ("import",): "Apply writes manifests and needs a machine result.",
    ("config",): "An optional value changes remotes configuration.",
    ("notify",): "The test option sends a desktop alert.",
    ("heartbeat",): "The scheduled beat records liveness and runs maintenance.",
    ("notify-failure",): "Sends an alert and records its delivery state.",
    ("bootstrap-alerts",): "Diagnostics can send and record an alert.",
    ("vault", "quarantine"): "The delete option removes a quarantine branch.",
    ("skills", "sync"): "Materializes views and can quarantine legacy paths.",
    ("skills", "adopt"): "Changes managed skill copies; preview exists but JSON does not.",
    ("skills", "index"): "Regenerates a skill index.",
    ("stack", "down"): "Stops containers and needs a real preview and result.",
    ("tool", "update-notifier"): "Changes the update notification setup.",
    ("mcp", "try"): "Creates and applies a trial configuration.",
    ("mcp", "promote"): "Promotes a trial into the manifest.",
    ("mcp", "drop"): "Removes a trial and its rendered configuration.",
    ("mcp", "check"): "Runs connector processes and needs a safe bounded preview.",
    ("maintainer", "register"): "Changes maintainer identity and trust configuration.",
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
