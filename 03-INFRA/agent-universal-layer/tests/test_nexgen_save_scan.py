"""Only a Vault write that succeeded silences the save reminder, in the shape each CLI really keeps.

The rows are the shapes read in real session logs: Claude's call and its result, a tool search that only
names a tool, Codex's `McpToolCall`, Antigravity's steps, and the lazy gateway in front of the Vault.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[1] / "hooks"
NODE = shutil.which("node") or "node"
READER = HOOKS / "nexgen-save-scan.mjs"


def _scan(tmp_path: Path, rows: list[dict], cwd: str = "") -> dict:
    log = tmp_path / "session.jsonl"
    log.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    script = (
        "const { scanTranscript } = await import(process.argv[1]);\n"
        "const { readFileSync } = await import('node:fs');\n"
        "console.log(JSON.stringify(scanTranscript(readFileSync(process.argv[2], 'utf8'), process.argv[3])));\n"
    )
    done = subprocess.run(
        [NODE, "--input-type=module", "-e", script, READER.as_uri(), str(log), cwd],
        capture_output=True, text=True, encoding="utf-8", timeout=60, check=False,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _claude_call(name: str, args: dict, call_id: str = "toolu_1") -> dict:
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": call_id, "name": name, "input": args}]}}


def _claude_result(call_id: str = "toolu_1", **extra) -> dict:
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": call_id, "content": "text", **extra}]}}


def _codex_mcp(server: str, tool: str, status: str = "completed", args: dict | None = None, error: bool = False) -> dict:
    return {"type": "event_msg", "payload": {"type": "item_completed", "item": {
        "type": "McpToolCall", "id": "exec-1", "server": server, "tool": tool, "arguments": args or {},
        "status": status, "result": {"content": [], "isError": error}}}}


@pytest.mark.parametrize("server", ["vault_library", "vault-library"])
def test_a_completed_codex_vault_write_is_seen(tmp_path, server):
    assert _scan(tmp_path, [_codex_mcp(server, "update_section")])["wrote"] is True


@pytest.mark.parametrize("row", [
    _codex_mcp("vault_library", "update_section", status="failed", error=True),
    _codex_mcp("vault_library", "update_section", error=True),
    _codex_mcp("vault_library", "read_note"),
    _codex_mcp("other", "update_section"),
])
def test_a_failed_or_reading_codex_call_is_not_a_write(tmp_path, row):
    assert _scan(tmp_path, [row])["wrote"] is False


def test_a_refused_claude_write_does_not_silence_the_reminder(tmp_path):
    write = _claude_call("mcp__vault-library__update_section", {})
    assert _scan(tmp_path, [write, _claude_result(is_error=True)]) == {"calls": 1, "wrote": False}
    assert _scan(tmp_path, [write, _claude_result(is_error=False)]) == {"calls": 1, "wrote": True}


def test_looking_up_the_tool_is_not_a_write(tmp_path):
    search = _claude_call("ToolSearch", {"query": "select:mcp__vault-library__append_note"})
    found = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": [
        {"type": "tool_reference", "tool_name": "mcp__vault-library__append_note"}]}]}}
    assert _scan(tmp_path, [search, found]) == {"calls": 1, "wrote": False}


def test_a_repeated_request_row_does_not_count_the_call_twice(tmp_path):
    call = _claude_call("Bash", {})
    blob = {"type": "api-request-blob", "message": call["message"]}
    assert _scan(tmp_path, [call, blob])["calls"] == 1


@pytest.mark.parametrize("forwarder", ["lazy_call", "lazy_mutate"])
def test_a_write_through_the_lazy_gateway_counts(tmp_path, forwarder):
    args = {"server": "vault-library", "tool": "append_note", "arguments": {}}
    assert _scan(tmp_path, [_claude_call(f"mcp__lazy-mcp__{forwarder}", args)])["wrote"] is True
    assert _scan(tmp_path, [_codex_mcp("lazy_mcp", forwarder, args=args)])["wrote"] is True
    agy = {"step_index": 1, "type": "PLANNER_RESPONSE", "tool_calls": [
        {"name": "call_mcp_tool", "args": {"ServerName": "lazy-mcp", "ToolName": forwarder, "Arguments": args}}]}
    assert _scan(tmp_path, [agy])["wrote"] is True


def test_the_lazy_gateway_reading_or_writing_elsewhere_is_not_a_vault_write(tmp_path):
    for args in ({"server": "vault-library", "tool": "read_note"}, {"server": "notes", "tool": "append_note"}):
        assert _scan(tmp_path, [_claude_call("mcp__lazy-mcp__lazy_call", args)])["wrote"] is False


def test_an_antigravity_write_that_ended_in_error_is_not_a_write(tmp_path):
    call = {"step_index": 1, "type": "PLANNER_RESPONSE", "tool_calls": [
        {"name": "call_mcp_tool", "args": {"ServerName": "vault-library", "ToolName": "create_note"}}]}
    failed = {"step_index": 2, "type": "GENERIC", "status": "ERROR", "content": "refused"}
    done = {"step_index": 2, "type": "MCP_TOOL", "status": "DONE", "content": "written"}
    assert _scan(tmp_path, [call, failed])["wrote"] is False
    assert _scan(tmp_path, [call, done])["wrote"] is True


def test_every_cli_gets_the_log_reader_beside_the_script():
    """The script imports the reader: a deploy that left it behind would break every reminder."""
    from nexgen_core.save_reminders import REMINDER_SOURCES

    assert READER.name in REMINDER_SOURCES
    assert f'from "./{READER.name}"' in (HOOKS / "nexgen-save-reminder.mjs").read_text(encoding="utf-8")


def _bot_home(tmp_path: Path) -> Path:
    """An Orca bot's home as Orca writes it: `bot.json` and `SOUL.md`, and its own memory."""
    home = tmp_path / "bots" / "Wanderer"
    (home / "memory").mkdir(parents=True)
    (home / "bot.json").write_text('{"name": "Wanderer"}', encoding="utf-8")
    (home / "SOUL.md").write_text("# Wanderer\n", encoding="utf-8")
    return home


def test_write_and_edit_on_a_bot_own_memory_are_saves(tmp_path):
    home = _bot_home(tmp_path)
    for tool, target in (("Write", home / "MEMORY.md"), ("Edit", home / "memory" / "notes.md"),
                         ("write", home / "MEMORY.md"), ("replace_file_content", home / "memory" / "a b.md")):
        row = _claude_call(tool, {"file_path": str(target), "content": "what lasts"})
        assert _scan(tmp_path, [row])["wrote"] is True, tool


@pytest.mark.parametrize("row", [
    _claude_call("Read", {"file_path": "MEMORY.md"}),  # reading it is not writing it
    _claude_call("Grep", {"pattern": "Polish", "path": "MEMORY.md"}),
])
def test_reading_a_bot_memory_is_not_a_save(tmp_path, row):
    assert _scan(tmp_path, [row], cwd=str(_bot_home(tmp_path)))["wrote"] is False


def test_the_same_file_outside_a_bot_home_is_not_a_save(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    row = _claude_call("Write", {"file_path": str(project / "MEMORY.md"), "content": "x"})
    assert _scan(tmp_path, [row])["wrote"] is False


def test_a_shell_command_that_writes_a_bot_memory_counts_from_the_bots_folder(tmp_path):
    home = _bot_home(tmp_path)
    for command in ("printf 'x\\n' >> MEMORY.md", "cat notes >> memory/2026-12-11.md",
                    f"tee -a {home / 'MEMORY.md'}", f"Add-Content -Path {home / 'memory' / 'day.md'} -Value x"):
        row = _claude_call("Bash", {"command": command})
        assert _scan(tmp_path, [row], cwd=str(home))["wrote"] is True, command
    # The bare name means that bot's file only where that bot runs.
    assert _scan(tmp_path, [_claude_call("Bash", {"command": "printf x >> MEMORY.md"})], cwd=str(tmp_path))["wrote"] is False


def test_a_shell_command_that_only_reads_a_bot_memory_is_not_a_save(tmp_path):
    home = _bot_home(tmp_path)
    for command in ("cat MEMORY.md", "sed -n 1,20p memory/day.md", "grep x MEMORY.md > /tmp/out"):
        row = _claude_call("Bash", {"command": command})
        assert _scan(tmp_path, [row], cwd=str(home))["wrote"] is False, command


def test_a_failed_write_to_a_bot_memory_is_not_a_save(tmp_path):
    home = _bot_home(tmp_path)
    call = _claude_call("Write", {"file_path": str(home / "MEMORY.md"), "content": "x"})
    assert _scan(tmp_path, [call, _claude_result(is_error=True)]) == {"calls": 1, "wrote": False}
