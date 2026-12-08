"""Which processes `nexgen orca clean` calls an orphaned helper, and how it closes them.

Every process here is made up, as a table the test writes, except in the last two tests,
which close processes the test itself started. No test signals anything else.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from nexgen_core import clean_keep, orphan_helpers, process_table
from nexgen_core.process_table import Entry
from nexgen_core.processes import no_window_kwargs

NOW = 1_000_000.0
OLD = NOW - 3600
BRIDGE = ("node", "/srv/engine/agent-universal-layer/mcp/mcp-http-bridge.mjs", "https://vault.example.org/x")


def proc(pid: int, ppid: int, *argv: str, **more) -> Entry:
    name = more.pop("name", None) or argv[0].replace("\\", "/").rsplit("/", 1)[-1]
    return Entry(pid, ppid, name, argv, more.pop("created", OLD), more.pop("mine", True), more.pop("unit", ""))


def found(entries: list[Entry], *, windows: bool = False, keep: tuple[str, ...] = ()) -> list[int]:
    return [o.pid for o in orphan_helpers.find(entries, keep, now=NOW, windows=windows, own_pid=-1)]


def test_linux_a_helper_taken_in_by_an_adopter_is_an_orphan():
    adopters = [proc(2, 1, "/usr/lib/systemd/systemd", "--user", name="systemd"),
                proc(3, 1, "/opt/orca-provider-exec", name="orca-provider-e"),
                proc(4, 1, "/opt/orca-agents", name="orca-agents")]
    helpers = [proc(10 + a.pid, a.pid, *BRIDGE) for a in adopters] + [proc(20, 1, *BRIDGE)]

    assert found(adopters + helpers) == [12, 13, 14, 20]


def test_linux_a_living_session_above_keeps_the_helper():
    table = [proc(2, 1, "/opt/orca-agents", name="orca-agents"),
             proc(3, 2, "node", "/usr/lib/node_modules/@anthropic-ai/claude-code/cli.js"),
             proc(4, 3, "sh", "-c", "npx firecrawl-mcp"), proc(5, 4, "npx", "firecrawl-mcp"),
             proc(6, 1, "codex"), proc(7, 6, "python3", "/srv/engine/mcp/lazy-mcp.py"),
             proc(8, 1, "/opt/Orca/orca-ide"), proc(9, 8, *BRIDGE),
             proc(30, 1, "tmux"), proc(31, 30, "bash"), proc(32, 31, "npx", "firecrawl-mcp"),
             proc(40, 777, *BRIDGE)]  # a parent that cannot be seen proves nothing

    assert found(table) == []


def test_windows_a_parent_gone_or_younger_than_its_child_makes_an_orphan():
    reused = proc(50, 4, "C:/Windows/explorer.exe", created=NOW - 60)
    table = [reused, proc(51, 50, *BRIDGE), proc(60, 999, *BRIDGE),
             proc(70, 998, "cmd.exe", "/c", "npx firecrawl-mcp"), proc(71, 70, "node.exe", "npx-cli.js", "firecrawl-mcp"),
             proc(80, 997, "claude.exe"), proc(81, 80, *BRIDGE),
             proc(90, 91, *BRIDGE), Entry(91, 0, "", (), None)]  # a parent nobody may read

    assert found(table, windows=True) == [51, 60, 70]  # 71 goes with 70, its top


def test_only_the_closed_list_old_enough_and_never_a_browser_with_a_window_or_a_model_server():
    table = [proc(10, 1, "chrome", "--headless=new", "--remote-debugging-pipe"),
             proc(11, 1, "chrome", "--remote-debugging-pipe"), proc(12, 1, "chrome", "--headless"),
             proc(13, 1, "vim", "/srv/engine/mcp/lazy-mcp.py"), proc(14, 1, "llama-server", "--port", "8080"),
             proc(15, 1, "opencode", "serve"), proc(16, 1, "node", "/srv/app/server.js"),
             proc(17, 1, *BRIDGE, created=NOW - 60), proc(18, 1, *BRIDGE, mine=False),
             proc(19, 1, *BRIDGE, unit="vault-bridge.service")]

    assert found(table) == [10]


def test_the_keep_list_covers_a_folder_and_a_piece_of_a_command_line(tmp_path):
    keep_file = clean_keep.keep_file(tmp_path)
    keep_file.parent.mkdir(parents=True)
    keep_file.write_text("# mine\n\n/srv/engine/agent-universal-layer\nfirecrawl-mcp\n", encoding="utf-8")
    keep = clean_keep.load(tmp_path)

    assert found([proc(10, 1, *BRIDGE), proc(11, 1, "npx", "firecrawl-mcp")], keep=keep) == []
    assert found([proc(10, 1, *BRIDGE)]) == [10]
    assert clean_keep.load(tmp_path / "nobody") == ()


def test_what_is_printed_carries_no_key():
    signed_in = "someone:pw" + chr(64) + "vault.example.org"
    line = (f"node bridge.mjs https://{signed_in}/mcp-0a1b2c3d?k=1 --api-key fc-123 "
            "--token=abc q1w2e3r4t5y6u7i8o9p0a1s2d3")

    assert orphan_helpers.shown(line) == "node bridge.mjs https://vault.example.org/... --api-key ... --token=... ..."


def test_closing_is_gentle_first_forced_after_and_spares_a_browser_with_a_window():
    table = [proc(10, 1, *BRIDGE), proc(11, 10, "node", "worker.js"), proc(12, 10, "chrome", "https://example.org")]
    alive = list(table)
    sent: list[tuple[int, bool]] = []

    def send(pid: int, force: bool) -> None:
        sent.append((pid, force))
        if force or pid == 11:
            alive[:] = [e for e in alive if e.pid != pid]

    orphans = orphan_helpers.find(table, now=NOW, windows=False, own_pid=-1)
    orphan_helpers.close(orphans, processes=lambda: list(alive), send=send, wait=0)

    assert sent == [(10, False), (11, False), (10, True)]
    assert [o.verdict for o in orphans] == ["forced"] and [e.pid for e in alive] == [12]


def test_a_number_given_to_another_process_since_the_listing_is_not_signalled():
    orphans = orphan_helpers.find([proc(10, 1, *BRIDGE)], now=NOW, windows=False, own_pid=-1)
    sent: list[int] = []

    orphan_helpers.close(orphans, processes=lambda: [proc(10, 1, "editor", created=NOW)],
                         send=lambda pid, force: sent.append(pid), wait=0)

    assert sent == [] and orphans[0].verdict == "closed"


def test_the_linux_table_reads_parent_start_and_unit(tmp_path):
    (tmp_path / "stat").write_text("cpu 1\nbtime 1000\n", encoding="utf-8")
    folder = tmp_path / "42"
    folder.mkdir()
    (folder / "stat").write_text("42 (orca-provider-e) S 7 " + "0 " * 17 + "500 0\n", encoding="utf-8")
    (folder / "cmdline").write_bytes(b"node\0bridge\0")
    (folder / "cgroup").write_text("0::/user.slice/app.scope\n", encoding="utf-8")

    entry = process_table.linux_table(tmp_path, ticks=100, uid=folder.stat().st_uid)[0]

    assert entry == Entry(42, 7, "orca-provider-e", ("node", "bridge"), 1005.0, True, "app.scope")


def test_a_linux_zombie_is_not_running_so_closing_it_succeeds(tmp_path):
    """A process that ended stays in /proc, state Z, until its parent collects it."""
    (tmp_path / "stat").write_text("btime 1000\n", encoding="utf-8")
    folder = tmp_path / "42"
    folder.mkdir()
    (folder / "cgroup").write_text("0::/app.scope\n", encoding="utf-8")

    def become(state: str, command: bytes) -> None:
        (folder / "stat").write_text(f"42 (python) {state} 1 " + "0 " * 17 + "500 0\n", encoding="utf-8")
        (folder / "cmdline").write_bytes(command)

    def table() -> list[Entry]:
        return process_table.linux_table(tmp_path, ticks=100, uid=folder.stat().st_uid)

    become("S", b"python3\0lazy-mcp.py\0")
    orphans = orphan_helpers.find(table(), now=NOW, windows=False, own_pid=-1)
    sent: list[tuple[int, bool]] = []

    def send(pid: int, force: bool) -> None:
        sent.append((pid, force))
        become("Z", b"")

    orphan_helpers.close(orphans, processes=table, send=send, wait=0)

    assert [o.verdict for o in orphans] == ["closed"] and sent == [(42, False)] and table() == []


def _sleeper(*extra: str) -> subprocess.Popen:
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", *extra], **no_window_kwargs())


def test_this_computers_table_shows_a_process_the_test_started_with_its_parent():
    child = _sleeper("lazy-mcp.py")
    try:
        entry = next(e for e in process_table.running() if e.pid == child.pid)
        assert entry.ppid == os.getpid() or Path(sys.executable).parent.name == "Scripts"  # a venv's launcher
        assert "lazy-mcp.py" in entry.argv and entry.created is not None and entry.mine
    finally:
        child.kill()
        child.wait()


def test_a_real_process_started_by_the_test_is_closed():
    child = _sleeper("lazy-mcp.py")
    try:
        entry = next(e for e in process_table.running() if e.pid == child.pid)
        orphan = orphan_helpers.Orphan(child.pid, "python", "lazy-mcp.py", 11, entry.created)
        everything = process_table.running
        # Only the test's own process and what it started are visible to the closing.
        mine = lambda: [e for e in everything() if e.pid == child.pid or e.ppid == child.pid]  # noqa: E731

        orphan_helpers.close([orphan], processes=mine, wait=3)

        assert orphan.verdict in ("closed", "forced") and child.wait(timeout=10) is not None
    finally:
        child.kill()
        child.wait()
