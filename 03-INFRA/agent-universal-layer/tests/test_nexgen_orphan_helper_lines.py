"""What `nexgen orca clean` says about an orphaned helper: its kind, the server's name, age and pid.

No command line and no address ever reaches the text or the JSON. Every process is made up.
"""
from __future__ import annotations

import json

from nexgen_core import i18n, orphan_helpers
from nexgen_core.cli import orca_clean_cmds
from test_nexgen_orphan_helpers import NOW, proc

URL = "https://notes.internal.example:8443/mcp"
BRIDGE = ("node", "/srv/engine/agent-universal-layer/mcp/mcp-http-bridge.mjs", URL, "NOTES_TOKEN", "mcp-remote@1")
SERVERS = {"notes": {"transport": "http", "url": URL, "auth": {"env": "NOTES_TOKEN"}},
           "browser": {"command": "npx", "args": ["-y", "@playwright/mcp@0.0.86", "--extension"]}}


def orphans(*processes):
    return orphan_helpers.find(list(processes), now=NOW, windows=False, own_pid=-1)


def printed(capsys, found) -> str:
    orca_clean_cmds.orphan_helper_names.name(found, SERVERS)
    i18n.set_language("en")
    try:
        orca_clean_cmds._print_helpers(orca_clean_cmds.Table(orca=False, helpers=found))
    finally:
        i18n.set_language(None)
    return capsys.readouterr().out


def test_one_line_each_with_kind_server_age_and_pid(capsys):
    found = orphans(
        proc(10, 1, *BRIDGE), proc(11, 1, "node", "/n/node_modules/@playwright/mcp/cli.js", "--extension"),
        proc(12, 1, "chrome", "--headless=new", "--remote-debugging-pipe"))

    out = printed(capsys, found)

    assert "- MCP bridge notes, 60 min, pid 10\n" in out
    assert "- MCP server browser, 60 min, pid 11\n" in out
    assert "- headless browser, 60 min, pid 12\n" in out
    assert "://" not in out and "internal.example" not in out and "/srv/" not in out


def test_more_than_five_of_a_kind_become_one_line(capsys):
    found = orphans(*(proc(100 + n, 1, *BRIDGE, created=NOW - 660 - 60 * n) for n in range(6)))

    out = printed(capsys, found)

    assert "- 6 orphaned MCP bridges, the oldest 16 minutes old\n" in out
    assert "pid" not in out


def test_the_json_keeps_every_helper_and_no_address():
    found = orphans(proc(10, 1, *BRIDGE), proc(11, 1, "python3", "lazy-mcp.py", "--host", "192.0.2.7:8000",
                                               "--other", "localhost:9"))
    orca_clean_cmds.orphan_helper_names.name(found, SERVERS)

    rows = orca_clean_cmds.Table(orca=False, helpers=found).payload()["helpers"]
    text = json.dumps(rows)

    assert [(r["pid"], r["kind"], r["server"]) for r in rows] == [(10, "bridge", "notes"), (11, "server", "")]
    assert "internal.example" not in text and "192.0.2.7" not in text and "localhost" not in text
