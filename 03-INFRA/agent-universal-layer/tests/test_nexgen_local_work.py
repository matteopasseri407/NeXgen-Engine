"""`nexgen local work`: the local model does a list of jobs and only proven work is committed.

The bot is replaced by a function that edits files the way the model would: no message leaves, no model runs.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.processes import no_window_kwargs  # noqa: E402
from nexgen_local import cli, work, work_bot, work_guard, work_list  # noqa: E402

CHECK = [sys.executable, "-c", "import sys; sys.exit(0 if open('a.txt').read() == 'two\\n' else 'Error: not two')"]


def git(folder: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=folder, capture_output=True, text=True, check=True,
                          **no_window_kwargs()).stdout.strip()


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A clean space on its own branch, a home of its own, and a computer nobody is using."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("NEXGEN_HOME", str(home))
    monkeypatch.setenv("NEXGEN_LOCAL_MODELS", str(home / "local-models.yaml"))
    monkeypatch.setattr(work_guard, "idle_seconds", lambda: 3600.0)
    monkeypatch.setattr(work_guard, "memory", lambda: (32.0, 40.0))
    monkeypatch.setattr(work_guard.video_memory, "game_running", lambda names: None)
    space = tmp_path / "space"
    space.mkdir()
    git(space, "init", "-q", "-b", "main")
    for key, value in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false"),
                       ("core.hooksPath", str(tmp_path / "no-hooks"))):
        git(space, "config", key, value)
    (space / "a.txt").write_text("one\n", newline="\n")
    (space / "other.txt").write_text("keep\n", newline="\n")
    git(space, "add", "-A")
    git(space, "commit", "-q", "-m", "start")
    git(space, "switch", "-q", "-c", "work/one")
    return tmp_path


def job(**extra) -> dict:
    return {"name": "j", "title": "Say two", "instruction": "make a.txt say two", "paths": ["a.txt"],
            "checks": [CHECK], **extra}


def listed(box: Path, *jobs: dict) -> Path:
    path = box / "list.json"
    path.write_text(json.dumps({"jobs": list(jobs)}), encoding="utf-8")
    return path


def model(space: Path, *turns: dict, seen: list | None = None):
    """A fake transport: each turn writes its files; the messages it was sent are kept in `seen`."""
    queue = list(turns)

    def ask(title, message, seconds):
        if seen is not None:
            seen.append(message)
        files = queue.pop(0) if queue else {}
        reply = files.pop("reply", "done")
        for name, text in files.items():
            (space / name).write_text(text, newline="\n")
        return work_bot.Reply(text=reply, tokens_in=100, tokens_out=7, model="small")

    return ask


def run(box: Path, *jobs: dict, turns: tuple = (), seen: list | None = None, rules=None) -> list[dict]:
    space = work.check_space(box / "space")
    return work.run(space, work_list.load(listed(box, *jobs), space), box / "out.jsonl",
                    rules or work_guard.Settings(), None, model(space, *turns, seen=seen), lambda line: None)


def test_proven_work_is_committed_and_recorded(box):
    (row,) = run(box, job(), turns=({"a.txt": "two\n"},))
    space = box / "space"
    assert (row["outcome"], row["attempts"], row["tokens_in"], row["tokens_out"]) == ("done", 1, 100, 7)
    assert git(space, "log", "-1", "--format=%s") == "Say two" and not git(space, "status", "--porcelain")
    assert json.loads((box / "out.jsonl").read_text(encoding="utf-8"))["commit"] == row["commit"]
    assert run(box, job()) == []  # a closed job is not done twice


def test_a_red_check_goes_back_to_the_model_and_then_passes(box):
    seen: list = []
    (row,) = run(box, job(), turns=({"a.txt": "three\n"}, {"a.txt": "two\n"}), seen=seen)
    assert (row["outcome"], row["attempts"]) == ("done", 2)
    assert "Error: not two" in seen[1]


def test_out_of_attempts_the_folder_is_put_back(box):
    space = box / "space"
    (row,) = run(box, job(attempts=2, paths=["a.txt", "new.txt"]),
                 turns=({"a.txt": "three\n", "new.txt": "x\n"}, {"a.txt": "four\n"}))
    assert (row["outcome"], row["attempts"], row["commit"]) == ("failed", 2, "")
    assert (space / "a.txt").read_text() == "one\n" and not (space / "new.txt").exists()
    assert not git(space, "status", "--porcelain") and git(space, "log", "--format=%s") == "start"


def test_a_file_outside_the_paths_is_refused_and_the_checks_do_not_run(box):
    seen: list = []
    proof = [sys.executable, "-c", "open('../ran', 'a').write('x')"]
    (row,) = run(box, job(attempts=2, checks=[proof]), turns=({"other.txt": "changed\n"},), seen=seen)
    assert row["outcome"] == "failed" and "other.txt" in seen[1]
    assert not (box / "ran").exists() and (box / "space" / "other.txt").read_text() == "keep\n"


def test_a_hidden_check_judges_without_being_shown(box):
    space = box / "space"
    (box / "secret.py").write_text("raise SystemExit('SECRET-CASE')\n")
    hidden = {"from": "secret.py", "to": "hidden_check.py", "run": [sys.executable, "hidden_check.py"]}
    seen: list = []
    (row,) = run(box, job(attempts=2, hidden=[hidden]), turns=({"a.txt": "two\n"},), seen=seen)
    assert row["outcome"] == "failed" and "cannot see" in seen[1]
    assert "SECRET-CASE" not in "".join(seen) and "SECRET-CASE" not in row["reason"]
    assert not (space / "hidden_check.py").exists() and not git(space, "status", "--porcelain")


def test_the_words_are_searched_and_listed_in_the_first_message(box):
    seen: list = []
    run(box, job(words=["keep"]), turns=({"a.txt": "two\n"},), seen=seen)
    assert "other.txt: 1" in seen[0]


def test_a_model_may_give_up(box):
    (row,) = run(box, job(), turns=({"reply": "CANNOT DO: unclear"},))
    assert (row["outcome"], row["attempts"]) == ("declined", 1)


def test_a_stop_asked_ends_the_run_and_restores_what_was_half_done(box):
    space = box / "space"

    def ask(title, message, seconds):
        (space / "a.txt").write_text("three\n", newline="\n")
        assert cli.main(["work", "--stop"]) == 0
        return work_bot.Reply(text="done")

    jobs = work_list.load(listed(box, job(), job(name="k")), space)
    rows = work.run(space, jobs, box / "out.jsonl", work_guard.Settings(), None, ask, lambda line: None)
    assert [(row["name"], row["outcome"]) for row in rows] == [("j", "stopped")]
    assert not git(space, "status", "--porcelain")
    assert work.finished(box / "out.jsonl") == set()  # tried again next time


@pytest.mark.parametrize("measure, said", [
    (("idle_seconds", lambda: 30.0), "a person is at the computer"),
    (("memory", lambda: (1.0, 40.0)), "memory is short"),
    (("memory", lambda: (32.0, 95.0)), "memory is short"),
])
def test_it_stops_by_itself_before_sending_anything(box, monkeypatch, measure, said):
    monkeypatch.setattr(work_guard, *measure)
    assert said in work_guard.reason_to_stop(work_guard.Settings(), None)
    assert run(box, job(), turns=({"a.txt": "two\n"},)) == []


def test_a_game_or_the_end_time_stops_and_an_unknown_presence_does_not(box, monkeypatch):
    monkeypatch.setattr(work_guard, "idle_seconds", lambda: None)
    assert work_guard.reason_to_stop(work_guard.Settings(), None) is None
    assert "person" in " ".join(work_guard.unmeasured(work_guard.Settings()))
    assert "end time" in work_guard.reason_to_stop(work_guard.Settings(), work_guard.end_time("2000-01-01T00:00"))
    monkeypatch.setattr(work_guard.video_memory, "game_running", lambda names: "racer")
    assert "racer" in work_guard.reason_to_stop(work_guard.Settings(), None)


def test_a_dirty_space_is_refused(box):
    (box / "space" / "a.txt").write_text("mine\n")
    with pytest.raises(work_list.WorkError) as caught:
        work.check_space(box / "space")
    assert caught.value.code == "dirty_space"
    assert (box / "space" / "a.txt").read_text() == "mine\n"


@pytest.mark.parametrize("switch", [["switch", "-q", "main"], ["switch", "-q", "--detach"]])
def test_the_main_branch_and_a_detached_head_are_refused(box, switch):
    git(box / "space", *switch)
    with pytest.raises(work_list.WorkError) as caught:
        work.check_space(box / "space")
    assert caught.value.code == "main_branch"


@pytest.mark.parametrize("wrong", [
    {"paths": ["../x"]}, {"paths": [".git/config"]}, {"checks": []}, {"surprise": 1}, {"attempts": 0},
    {"hidden": [{"from": "space/a.txt", "to": "h.py", "run": ["x"]}]},
])
def test_a_wrong_list_is_refused(box, wrong):
    with pytest.raises(work_list.WorkError):
        work_list.load(listed(box, job(**wrong)), (box / "space").resolve())


def bot(box: Path, permissions: list, agent: str = "opencode") -> None:
    folder = box / "home" / ".orca" / "bots" / "local"
    (folder / ".opencode").mkdir(parents=True, exist_ok=True)
    (folder / "bot.json").write_text(json.dumps({"name": "Local", "agent": agent}))
    (folder / ".opencode" / "opencode.json").write_text(json.dumps({"permissions": permissions}))


DENY = [{"action": "*", "resource": "*", "effect": "deny"}, {"action": "edit", "resource": "*", "effect": "allow"}]


def test_a_bot_with_a_terminal_gets_no_work(box):
    bot(box, DENY)
    work_bot.check_bot("local")
    for extra in ({"action": "shell", "resource": "git *", "effect": "allow"},
                  {"action": "task", "resource": "*", "effect": "ask"}):
        bot(box, [*DENY, extra])
        with pytest.raises(work_list.WorkError) as caught:
            work_bot.check_bot("Local")
        assert caught.value.code == "bot_has_terminal"


def test_the_answer_is_read_from_the_turn_that_holds_the_mark(tmp_path):
    database = tmp_path / "opencode.db"
    with sqlite3.connect(database) as db:
        db.execute("CREATE TABLE session_message (id, session_id, seq, type, data, time_created)")
        db.execute("CREATE TABLE session_part (message_id, type, ordinal, data)")
        answer = {"tokens": {"input": 10, "output": 3, "reasoning": 2, "cache": {"read": 5}}, "model": {"id": "m"}}
        for row in (("u", "s", 1, "user", "do it [mark-1]"), ("a", "s", 2, "assistant", json.dumps(answer))):
            db.execute("INSERT INTO session_message VALUES (?,?,?,?,?,100)", row)
        db.execute("INSERT INTO session_part VALUES ('a', 'text', 1, ?)", (json.dumps({"text": "done"}),))
    assert work_bot.read_turn("mark-1", 0, database) is None  # the turn has not ended
    with sqlite3.connect(database) as db:
        db.execute("INSERT INTO session_message VALUES ('i', 's', 3, 'idle', '{}', 100)")
    assert work_bot.read_turn("mark-1", 0, database) == work_bot.Reply("done", 15, 5, "m")


def test_one_message_leaves_and_no_answer_in_time_stops():
    sent: list = []
    reply = work_bot.ask("Local", "T", "hello", 5, send=lambda *a: sent.append(a), read=lambda mark, since: work_bot.Reply("ok"))
    assert reply.text == "ok" and len(sent) == 1 and sent[0][2].startswith("hello")
    with pytest.raises(work_list.WorkError) as caught:
        work_bot.ask("Local", "T", "hello", 0, send=lambda *a: None, read=lambda mark, since: None)
    assert caught.value.code == "no_answer"


def test_the_command_runs_a_list_end_to_end_with_a_fake_transport(box, monkeypatch, capsys):
    space = box / "space"
    bot(box, DENY)
    (box / "home" / "local-models.yaml").write_text("models: []\nwork: {bot: Local, idle_minutes: 5}\n")
    fake = model(space, {"a.txt": "two\n"})
    monkeypatch.setattr(work_bot, "ask", lambda name, title, message, seconds: fake(title, message, seconds))
    command = ["work", str(listed(box, job())), "--space", str(space), "--json"]
    assert cli.main([*command, "--dry-run"]) == 0
    assert json.loads(capsys.readouterr().out)["jobs"] == ["j"] and git(space, "log", "--format=%s") == "start"
    assert cli.main(command) == 0
    said = json.loads(capsys.readouterr().out)
    assert [row["outcome"] for row in said["jobs"]] == ["done"] and said["left"] == []
    assert git(space, "log", "-1", "--format=%s") == "Say two" and (box / "list.results.jsonl").is_file()


def test_what_the_checks_leave_behind_is_neither_blamed_on_the_model_nor_committed(box):
    space = box / "space"
    litter = [sys.executable, "-c", "open('report.txt', 'w').write('x'); open('other.txt', 'w').write('y')"]
    seen: list = []
    (row,) = run(box, job(checks=[litter, CHECK]), turns=({"a.txt": "three\n"}, {"a.txt": "two\n"}), seen=seen)
    assert (row["outcome"], row["attempts"]) == ("done", 2) and "may not change" not in seen[1]
    assert git(space, "show", "--name-only", "--format=", "HEAD") == "a.txt"
    assert not (space / "report.txt").exists() and not git(space, "status", "--porcelain")


def test_a_run_that_loses_the_bot_records_what_was_spent_and_puts_the_folder_back(box):
    space = box / "space"
    replies = [{"a.txt": "three\n"}]

    def ask(title, message, seconds):
        if not replies:
            raise work_list.WorkError("no_answer", "gone quiet")
        (space / "a.txt").write_text(replies.pop()["a.txt"], newline="\n")
        return work_bot.Reply("done", 100, 7)

    jobs = work_list.load(listed(box, job(), job(name="k")), space)
    (row,) = work.run(space, jobs, box / "out.jsonl", work_guard.Settings(), None, ask, lambda line: None)
    assert (row["outcome"], row["attempts"], row["tokens_in"], row["reason"]) == ("stopped", 2, 100, "gone quiet")
    assert not git(space, "status", "--porcelain")
