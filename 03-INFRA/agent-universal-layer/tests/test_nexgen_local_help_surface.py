"""The command surface after the retirements of the lane's own model loop.

The retired verbs (relay, mail, calendar, workflow, patch, jobs, research,
explore, the lane's own MCP server, and later `eval`, `doctor` and `tier`)
must not come back by accident: they were removed because nothing on the
owner's machine ever used them, and a help line is the cheapest way to
notice that one quietly returned.
"""
from __future__ import annotations

import re

import pytest

from nexgen_local import cli

#: Every verb the lane offers. A new verb is added here on purpose.
EXPECTED_COMMANDS = ["status", "use", "stop", "add", "remove", "list", "gate", "work"]

#: Verbs retired on 2026-10-24, plus the lane's own evaluation surface retired
#: on 2026-12-05 and `sup` retired on 2026-12-06. None of them may reach the subcommand list.
RETIRED_COMMANDS = [
    "run", "relay", "mail-propose", "mails", "mail-send", "cal-propose", "cals", "cal-apply",
    "wf-propose", "wfs", "wf-run", "propose", "proposals", "apply", "mcp",
    "research", "explore", "close", "eval", "doctor", "tier", "sup",
    "drive-propose", "drive-upload", "drive-mcp",
]


def _subcommands(text: str) -> list[str]:
    """The verbs argparse prints in braces at the top of a help screen."""
    match = re.search(r"\{([a-z0-9,\-]+)\}", text)
    assert match, f"no command list in help output:\n{text}"
    return match.group(1).split(",")


def test_top_level_help_lists_only_the_kept_verbs(capsys) -> None:
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--help"])
    assert exit_info.value.code == 0
    printed = capsys.readouterr().out

    assert _subcommands(printed) == EXPECTED_COMMANDS
    for retired in RETIRED_COMMANDS:
        assert retired not in _subcommands(printed)


def test_the_description_states_the_read_only_surface(capsys) -> None:
    """The one-line description is what every launcher shows; it must not sell writes."""
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    printed = capsys.readouterr().out
    assert "read-only" in printed
    for claim in ("patch proposals", "sends", "publishes"):
        assert claim not in printed


@pytest.mark.parametrize("verb", ["eval", "doctor", "tier"])
def test_the_retired_lane_verbs_are_unknown(verb: str, capsys) -> None:
    """`eval`, `doctor` and `tier` went with the lane's model loop: an unknown command, not a stub."""
    with pytest.raises(SystemExit) as exit_info:
        cli.main([verb, "--help"])
    assert exit_info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err


def test_retired_run_is_refused_not_run(capsys) -> None:
    """The `run` stub is gone: the verb now fails as an unknown command instead of printing a notice."""
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["run", "question about focus"])
    assert exit_info.value.code == 2
    assert "invalid choice" in capsys.readouterr().err
