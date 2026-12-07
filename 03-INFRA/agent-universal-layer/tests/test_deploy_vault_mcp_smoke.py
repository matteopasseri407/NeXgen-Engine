from __future__ import annotations

import asyncio
import importlib.util
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace


def test_smoke_checks_the_full_write_sequence(monkeypatch, capsys):
    monkeypatch.setenv("SMOKE_TOKEN", "test-token")
    script = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "ci-smoke.py"
    spec = importlib.util.spec_from_file_location("vault_mcp_ci_smoke", script)
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    calls = []

    class Session:
        def __init__(self, *_args):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            pass

        async def initialize(self):
            calls.append("initialize")

        async def list_tools(self):
            calls.append("list_tools")
            return SimpleNamespace(tools=[SimpleNamespace(name=name) for name in smoke.REQUIRED_TOOLS])

        async def call_tool(self, name, args):
            calls.append((name, args))
            if name == "create_note" and args["note_path"].startswith("99-SECRETS/"):
                return SimpleNamespace(is_error=True, content=[])
            if name == "update_section" and args["content"].endswith("must not land\n"):
                return SimpleNamespace(is_error=True, content=[])
            if name == "read_note" and args["note_ref"].endswith("ci-smoke.md"):
                data = {"content": "hello from ci", "content_hash": "note-hash"}
            elif name == "read_note":
                data = {"content": "new body from ci\nkeep body", "sections": [
                    {"heading": "## Edit", "content_hash": "section-hash"}, {"heading": "## Keep"},
                ]}
            elif name == "map_overview":
                data = {"notes": 1, "hubs": [], "broken_count": 0, "orphans_count": 0}
            elif name == "create_note" and args["note_path"].endswith("advisory.md"):
                data = {"committed": True, "unresolved_links": [{"target": "ci-ghost-target"}]}
            else:
                action = {"create_note": "created", "update_note": "updated", "update_section": "updated_section"}[name]
                data = {"action": action, "committed": True}
            return SimpleNamespace(structured_content=data)

    @asynccontextmanager
    async def transport(*_args, **_kwargs):
        yield object(), object()

    monkeypatch.setattr(smoke, "ClientSession", Session)
    monkeypatch.setattr(smoke, "streamable_http_client", transport)
    asyncio.run(smoke._smoke(object()))
    assert [entry if isinstance(entry, str) else entry[0] for entry in calls] == [
        "initialize", "list_tools", "create_note", "read_note", "update_note", "create_note",
        "read_note", "update_section", "read_note", "update_section", "create_note", "map_overview", "create_note",
    ]
    assert calls[4][1]["expected_hash"] == "note-hash"
    assert calls[7][1]["expected_hash"] == calls[9][1]["expected_hash"] == "section-hash"
    assert "vault-mcp smoke: OK" in capsys.readouterr().out
