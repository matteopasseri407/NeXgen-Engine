"""The groom deletes the sessions that were one run, and never a conversation.

One job: pin what `sessions_run_prune` selects, what it refuses to touch, and that
the groom calls it through the same runner as the compaction, so the chat list
loses the run rows without the job that made them being switched off.
"""
from __future__ import annotations

import json
import subprocess

from nexgen_core.openclaw import sessions_groom, sessions_run_prune

HEARTBEAT_ID = "4d6b9092-0c5b-44d0-b95e-646b86ebf275"
OTHER_JOB_ID = "e300429f-84f6-4b42-aa17-35dc38d8085d"
NOW = 1_800_000_000_000


def heartbeat_job(**overrides):
    job = {"id": HEARTBEAT_ID, "name": "Heartbeat (main)", "enabled": True}
    job.update(overrides)
    return job


def ordinary_job(**overrides):
    job = {"id": OTHER_JOB_ID, "name": "Memory Dreaming Promotion", "enabled": True}
    job.update(overrides)
    return job


def row(key, **overrides):
    base = {"key": key, "agentId": "main", "status": None}
    base.update(overrides)
    return base


class FakeCli:
    """The verbs this pass uses, answered from a table, with every delete recorded."""

    def __init__(self, jobs=None, sessions=None, delete_reply=(0, '{"ok": true}', "")):
        self.jobs = [heartbeat_job()] if jobs is None else jobs
        self.sessions = sessions or []
        self.delete_reply = delete_reply
        self.deleted: list[str] = []
        self.argvs: list[list[str]] = []

    def answer(self, argv):
        if argv[1] == "gateway":
            return 0, '{"sessions": []}', ""
        if argv[1] == "automations":
            return 0, json.dumps({"jobs": self.jobs}), ""
        if argv[2] == "list":
            return 0, json.dumps({"sessions": self.sessions}), ""
        self.deleted.append(argv[3])
        if callable(self.delete_reply):
            return self.delete_reply(argv[3])
        return self.delete_reply

    def __call__(self, argv, _timeout=60, **_kwargs):
        self.argvs.append(list(argv))
        return subprocess.CompletedProcess(argv, *self.answer(argv))


def prune(cli, entries, dry_run=False):
    shown: list[str] = []
    removed = sessions_run_prune.prune_runs(
        entries, "openclaw", run=cli, dry_run=dry_run, emit=shown.append,
    )
    return removed, shown


def test_a_quiet_heartbeat_run_is_deleted_with_the_documented_command():
    cli = FakeCli()

    removed, _shown = prune(cli, [row(f"agent:main:cron:{HEARTBEAT_ID}")])

    assert removed == [f"agent:main:cron:{HEARTBEAT_ID}"]
    assert cli.deleted == [f"agent:main:cron:{HEARTBEAT_ID}"]
    assert cli.argvs[-1] == [
        "openclaw", "sessions", "delete", f"agent:main:cron:{HEARTBEAT_ID}", "--yes", "--json",
    ]


def test_a_heartbeat_run_that_is_answering_is_left_alone():
    """Deleting the row under a run that is still writing would lose that run."""
    cli = FakeCli()

    for status in ("running", "active", "starting"):
        removed, _shown = prune(cli, [row(f"agent:main:cron:{HEARTBEAT_ID}", status=status)])
        assert removed == [], status

    assert cli.deleted == []


def test_a_cron_run_of_a_job_that_is_not_the_heartbeat_is_kept():
    """Only the monitor's own run is a row nobody opens; another job's run is not this pass's."""
    cli = FakeCli(jobs=[ordinary_job()])

    removed, _shown = prune(cli, [row(f"agent:main:cron:{OTHER_JOB_ID}")])

    assert removed == []
    assert cli.deleted == []


def test_a_dashboard_chat_born_in_a_run_session_is_never_deleted():
    """It hangs off the run by its parent key, and it is a conversation somebody answered in."""
    cli = FakeCli()
    chat = row(
        "agent:main:dashboard:6f838412-52bb-424b-9836-b152841325cc",
        parentKey=f"agent:main:cron:{HEARTBEAT_ID}",
        parent=f"agent:main:cron:{HEARTBEAT_ID}",
    )

    removed, _shown = prune(cli, [chat])

    assert removed == []
    assert cli.deleted == []


def test_the_main_chat_of_an_agent_is_never_deleted():
    cli = FakeCli()

    removed, _shown = prune(cli, [row("agent:main:main"), row("agent:capo:main")])

    assert removed == []
    assert cli.deleted == []


def test_a_parity_measure_is_deleted():
    cli = FakeCli()

    removed, _shown = prune(cli, [row("agent:main:parity-deepseek-v4-flash")])

    assert removed == ["agent:main:parity-deepseek-v4-flash"]
    assert cli.deleted == ["agent:main:parity-deepseek-v4-flash"]


def test_a_preview_names_the_run_sessions_and_deletes_nothing():
    cli = FakeCli()

    removed, shown = prune(
        cli,
        [row(f"agent:main:cron:{HEARTBEAT_ID}"), row("agent:main:parity-run")],
        dry_run=True,
    )

    assert removed == []
    assert cli.deleted == []
    assert shown == [
        f"agent:main:cron:{HEARTBEAT_ID}: a run session, would be deleted",
        "agent:main:parity-run: a run session, would be deleted",
    ]


def test_a_delete_the_cli_refuses_is_reported_and_not_a_failure():
    cli = FakeCli(delete_reply=(1, "", "Error: the gateway refused the command."))

    removed, shown = prune(cli, [row("agent:main:parity-x")])

    assert removed == []
    assert "the gateway refused the command" in shown[0]


def test_an_unreadable_scheduler_still_finds_the_parity_measures():
    """No job list means no heartbeat run can be recognised; it never means the lane is skipped."""
    deleted: list[str] = []

    def unreadable_jobs(argv, timeout=60):
        if argv[1] == "automations":
            return subprocess.CompletedProcess(argv, 1, "", "Error: not reachable")
        deleted.append(argv[3])
        return subprocess.CompletedProcess(argv, 0, '{"ok": true}', "")

    removed = sessions_run_prune.prune_runs(
        [row(f"agent:main:cron:{HEARTBEAT_ID}"), row("agent:main:parity-x")],
        "openclaw", run=unreadable_jobs, emit=lambda _line: None,
    )

    assert removed == ["agent:main:parity-x"]
    assert deleted == ["agent:main:parity-x"]


def test_the_groom_deletes_a_heartbeat_run_after_the_compaction(monkeypatch, tmp_path):
    """The wiring, through the groom's own runner: no real CLI is ever touched."""
    cli = FakeCli(sessions=[row(f"agent:main:cron:{HEARTBEAT_ID}")])
    monkeypatch.setattr(sessions_groom.subprocess, "run", cli)

    report = sessions_groom.groom(openclaw="openclaw", now_ms=NOW, emit=lambda _line: None, home=tmp_path)

    assert cli.deleted == [f"agent:main:cron:{HEARTBEAT_ID}"]
    assert f"agent:main:cron:{HEARTBEAT_ID}: deleted" in report.lines


def test_a_preview_of_the_groom_lists_the_run_sessions_and_deletes_nothing(monkeypatch, tmp_path):
    cli = FakeCli(sessions=[row("agent:main:parity-x")])
    monkeypatch.setattr(sessions_groom.subprocess, "run", cli)

    report = sessions_groom.groom(
        openclaw="openclaw", now_ms=NOW, dry_run=True, emit=lambda _line: None, home=tmp_path,
    )

    assert cli.deleted == []
    assert "agent:main:parity-x: a run session, would be deleted" in report.lines


def test_deleting_a_run_never_archives_the_job(monkeypatch, tmp_path):
    """`sessions archive` switches every job bound to the session off: only `delete` is ever asked."""
    cli = FakeCli(sessions=[row(f"agent:main:cron:{HEARTBEAT_ID}")])
    monkeypatch.setattr(sessions_groom.subprocess, "run", cli)

    sessions_groom.groom(openclaw="openclaw", now_ms=NOW, emit=lambda _line: None, home=tmp_path)

    verbs = [argv[2] for argv in cli.argvs if argv[1] == "sessions"]
    assert "archive" not in verbs
