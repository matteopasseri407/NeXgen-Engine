"""The first run for someone who is not technical: one question, or none.

`nexgen init` used to ask how many CLIs, how many machines and where the
services live. A person starting a small company cannot answer those, and a
bot that runs the command has no keyboard to answer on. The contract pinned
here: without a keyboard the command never waits; `--yes` asks nothing; a
terminal gets at most two questions in plain words; `--advanced` brings the
old three back; `--json` says what was done and what is left, in order.
"""
from __future__ import annotations

import builtins
import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import bootstrap, first_run, first_run_report  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A vault with the template files, a fake home, and no real alignment."""
    home = tmp_path / "home"
    home.mkdir()
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(home))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    # Whatever memory server the host knows about is not this fake computer's.
    monkeypatch.delenv("VAULT_LIBRARY_URL", raising=False)
    monkeypatch.setattr("nexgen_core.machine_variables.machine_gives", lambda name, home: False)
    vault = tmp_path / "vault"
    for name in bootstrap.SCAFFOLD_FILES:
        target = vault / name
        target.parent.mkdir(parents=True, exist_ok=True)
        source = REPO_ROOT / name
        target.write_text(source.read_text(encoding="utf-8") if source.is_file() else "x\n", encoding="utf-8")
    monkeypatch.setattr(bootstrap, "detect_clis", lambda home=None: ["claude"])
    monkeypatch.setattr(bootstrap, "align_now", lambda timeout=900.0: (True, "Machine aligned."))
    monkeypatch.setattr(bootstrap, "remaining_problems", lambda: (0, []))
    monkeypatch.setattr(bootstrap, "install_launchers", lambda root, home=None: "")
    monkeypatch.setattr(bootstrap.bootstrap_runtime, "provision_before_prerequisites", lambda argv, check=False: None)
    return vault


def _no_keyboard(monkeypatch):
    """stdin that is not a terminal, and an input() that fails the test if it is called."""
    def refuse(*_a, **_k):
        raise AssertionError("the installer waited for the keyboard")

    monkeypatch.setattr(builtins, "input", refuse)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)


def _keyboard(monkeypatch, answers):
    """A terminal that answers in order and counts the questions."""
    asked: list[str] = []
    queue = list(answers)

    def answer(prompt=""):
        asked.append(prompt)
        return queue.pop(0) if queue else ""

    monkeypatch.setattr(builtins, "input", answer)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    return asked


def test_without_a_keyboard_it_never_waits_and_says_which_command_to_use(machine, monkeypatch, capsys):
    _no_keyboard(monkeypatch)

    assert bootstrap.main(["--root", str(machine)]) == 0

    assert "nexgen init --yes" in capsys.readouterr().out


def test_yes_asks_nothing_and_gets_to_the_end(machine, monkeypatch, capsys):
    _no_keyboard(monkeypatch)

    assert bootstrap.main(["--yes", "--root", str(machine)]) == 0

    out = capsys.readouterr().out
    assert "Ready." in out or "Pronto." in out
    profile = (machine / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")
    assert "- **profile**: `MINIMAL`" in profile, "the default is one machine: nothing to ask about"
    assert "- **clis**: `claude`" in profile, "the installed assistants are detected, not asked"


def test_missing_git_identity_is_not_reported_as_ready(machine, monkeypatch, capsys):
    """Un Ubuntu pulito non sa chi sei, e l'installazione finisce lo stesso.

    Git identity is the one thing a fresh machine does not have yet. It is
    said once, with the command that fixes it, and it is not a failed install:
    the files are written and the machine is aligned without a first commit.
    """
    _no_keyboard(monkeypatch)
    message = ('Git does not know who you are yet, so the setup was not recorded. Run: '
               'git config --global user.email "you@example.com" and '
               'git config --global user.name "Your Name"')
    monkeypatch.setattr(bootstrap, "commit_setup",
                        lambda root, paths: (first_run.NO_IDENTITY, message))

    assert bootstrap.main(["--yes", "--root", str(machine)]) == 0

    out = capsys.readouterr().out
    assert message in out
    assert "Nothing else is required." not in out
    assert "still need attention" not in out, "un'identità git mancante non è un problema da correggere"


def test_a_setup_that_really_failed_still_exits_non_zero(machine, monkeypatch, capsys):
    """L'avviso non deve diventare un permesso: un errore vero resta un errore."""
    _no_keyboard(monkeypatch)
    monkeypatch.setattr(bootstrap, "commit_setup",
                        lambda root, paths: (first_run.FAILED, "Setup could not be recorded: locked"))

    assert bootstrap.main(["--yes", "--root", str(machine)]) == 1

    out = capsys.readouterr().out
    assert "locked" in out
    assert "Nothing else is required." not in out



def test_local_is_the_same_answer_as_yes(machine, monkeypatch):
    _no_keyboard(monkeypatch)

    assert bootstrap.main(["--local", "--root", str(machine)]) == 0
    assert "- **profile**: `MINIMAL`" in (machine / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")


def test_a_terminal_gets_at_most_two_questions_in_plain_words(machine, monkeypatch):
    asked = _keyboard(monkeypatch, [])

    assert bootstrap.main(["--root", str(machine)]) == 0

    assert 1 <= len(asked) <= 2
    text = " ".join(asked).lower()
    for jargon in ("cli", "mcp", "remote", "module", "dialect"):
        assert jargon not in text, f"the question uses a word a person does not know: {jargon}"


def test_a_memory_on_a_server_makes_the_install_multi_machine(machine, monkeypatch):
    _keyboard(monkeypatch, ["", "2", "https://memory.example.com", ""])
    monkeypatch.setattr(bootstrap.memory_apply, "apply", lambda choice, home=None: [(True, "x")])

    assert bootstrap.main(["--root", str(machine)]) == 0

    assert "- **profile**: `MULTI`" in (machine / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")


def test_advanced_keeps_the_three_fine_questions(machine, monkeypatch):
    asked = _keyboard(monkeypatch, ["2+", "1", "h"])

    assert bootstrap.main(["--advanced", "--root", str(machine)]) == 0

    assert len(asked) == 3
    assert "- **profile**: `MULTI`" in (machine / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")


def test_json_is_one_object_on_stdout_with_what_was_done_and_what_is_left(machine, monkeypatch, capsys):
    _no_keyboard(monkeypatch)

    assert bootstrap.main(["--yes", "--json", "--root", str(machine)]) == 0

    out = capsys.readouterr().out
    report = json.loads(out)  # nothing else on stdout: a bot parses the whole of it
    assert report["ok"] is True
    assert report["profile"] == "MINIMAL" and report["assistants"] == ["claude"]
    assert any(step["id"] == "profile" and step["ok"] for step in report["done"])
    ids = [step["id"] for step in report["todo"]]
    assert ids.index("orca-plan") < ids.index("write-to-bot"), "the steps are in the order a person does them"
    orca = next(step for step in report["todo"] if step["id"] == "orca-plan")
    assert orca["command"] == "nexgen orca plan"


def test_json_without_yes_still_asks_nothing(machine, monkeypatch, capsys):
    _no_keyboard(monkeypatch)

    assert bootstrap.main(["--json", "--root", str(machine)]) == 0

    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_json_with_check_writes_nothing(machine, monkeypatch, capsys):
    _no_keyboard(monkeypatch)
    before = (machine / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")

    bootstrap.main(["--check", "--json", "--root", str(machine)])

    json.loads(capsys.readouterr().out)
    assert (machine / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8") == before


def test_a_machine_with_nothing_installed_is_told_what_to_install_first():
    steps = first_run_report.next_steps(profile="MINIMAL", assistants=[], desktop_new=[], aligned=True, problems=0)

    assert steps[0]["id"] == "install-assistant"
    assert [s["id"] for s in steps][-2:] == ["orca-plan", "write-to-bot"]


def test_problems_left_come_first_with_the_doctor_command():
    steps = first_run_report.next_steps(profile="MINIMAL", assistants=["claude"], desktop_new=[], aligned=False, problems=3)

    assert steps[0]["id"] == "doctor" and steps[0]["command"] == "nexgen doctor"


def test_every_command_the_report_names_exists_in_the_parser():
    from nexgen_core.cli import build_parser

    parser = build_parser()
    steps = first_run_report.next_steps(profile="MULTI", assistants=[], desktop_new=["x"], aligned=False, problems=1)
    for step in steps:
        words = step["command"].split()
        if not words:
            continue
        assert words[0] == "nexgen"
        parser.parse_args(words[1:])
