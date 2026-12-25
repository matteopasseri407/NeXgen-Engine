"""`nexgen init` and the memory: the questions' options, the changes between forms, and what stays alone.

A fake computer: a vault with the template files, a fake home, no real alignment, no real server.
"""
from __future__ import annotations

import builtins
import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import bootstrap, keyboard  # noqa: E402
from nexgen_core.memory import choice, local, record, status  # noqa: E402
from nexgen_core.mcp_state import load_mcp_state  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
URL = "https://memory.example.com/mcp"


@pytest.fixture
def computer(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(home))
    monkeypatch.setenv("APPDATA", str(home / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "local"))
    monkeypatch.setenv("NEXGEN_DISABLE_HOST_MUTATIONS", "1")
    for name in ("VAULT_LIBRARY_URL", "VAULT_LIBRARY_TOKEN", "NEXGEN_SECRETS_ENV"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr("nexgen_core.machine_variables.machine_gives", lambda name, home: False)
    vault = tmp_path / "vault"
    for folder in ("01-NOTES", "02-PROJECTS", "04-NOW", "99-SECRETS"):
        (vault / folder).mkdir(parents=True)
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
    monkeypatch.setattr(keyboard, "present", lambda: False)
    return vault


def _init(computer: Path, capsys, *args: str) -> tuple[int, dict]:
    code = bootstrap.main([*args, "--json", "--root", str(computer)])
    return code, json.loads(capsys.readouterr().out)


def _person(monkeypatch, answers: list[str]) -> list[str]:
    asked: list[str] = []
    queue = list(answers)

    def answer(prompt=""):
        asked.append(prompt)
        return queue.pop(0) if queue else ""

    monkeypatch.setattr(keyboard, "present", lambda: True)
    monkeypatch.setattr(builtins, "input", answer)
    return asked


def test_yes_alone_on_a_new_computer_keeps_the_memory_here(computer, capsys):
    code, report = _init(computer, capsys, "--yes")

    assert code == 0 and report["memory"]["form"] == "minimal"
    assert local.connected() and record.load().form == "minimal"
    assert "VAULT_LIBRARY_URL" not in os.environ


def test_from_this_computer_to_a_server_keeps_the_notes_and_says_how_to_move_them(computer, capsys, monkeypatch):
    monkeypatch.setattr("nexgen_core.memory.machine_env.persist", lambda name, value, home=None: True)
    note = computer / "01-NOTES" / "mine.md"
    _init(computer, capsys, "--yes")
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text("# mine\n", encoding="utf-8")

    code, report = _init(computer, capsys, "--memory", "server", "--server-url", "https://memory.example.com")

    assert code == 0 and report["memory"] == {**report["memory"], "form": "server", "current": "minimal"}
    assert record.load().url == URL and not local.connected()
    assert note.read_text(encoding="utf-8") == "# mine\n"
    steps = {step["id"]: step for step in report["todo"]}
    assert steps["memory-token"]["command"] == "nexgen secret set VAULT_LIBRARY_TOKEN --this-host"
    assert "push memory-server HEAD:main" in steps["move-notes"]["command"]


def test_the_server_address_reaches_later_programs_on_linux(computer, capsys, monkeypatch, tmp_path):
    from nexgen_core.memory import machine_env

    monkeypatch.setenv("VAULT_LIBRARY_URL", "before")
    monkeypatch.setattr(machine_env, "os", _Posix())
    assert machine_env.persist("VAULT_LIBRARY_URL", URL, tmp_path)
    assert f"VAULT_LIBRARY_URL={URL}" in (tmp_path / ".config" / "environment.d" / "50-nexgen-memory.conf").read_text(
        encoding="utf-8")


class _Posix:
    name = "posix"

    def __getattr__(self, attr):
        return getattr(os, attr)


def test_running_it_again_shows_the_form_and_changes_nothing(computer, capsys):
    _init(computer, capsys, "--yes")
    before = record.record_path().read_text(encoding="utf-8")

    code, report = _init(computer, capsys, "--yes")

    assert code == 0 and report["memory"]["changes"] is False and report["memory"]["form"] == "minimal"
    assert record.record_path().read_text(encoding="utf-8") == before


def test_a_filled_profile_without_a_memory_is_set_up_like_a_first_install(computer, capsys):
    """A reinstall, or a second computer with the same Vault: the profile is filled, this computer has nothing."""
    profile = computer / "99-INDEX" / "USER-PROFILE.md"
    profile.write_text("## Installation profile\n\n- **profile**: `MULTI`\n", encoding="utf-8")

    code, report = _init(computer, capsys, "--yes")

    assert code == 0 and report["memory"]["changes"] is True and report["memory"]["form"] == "minimal"
    assert local.connected() and "vault-library" in load_mcp_state()["servers"]
    assert record.load().form == "minimal"


def test_a_filled_profile_without_a_memory_asks_the_questions_not_whether_to_change(computer, monkeypatch):
    (computer / "99-INDEX" / "USER-PROFILE.md").write_text("- **profile**: `MINIMAL`\n", encoding="utf-8")
    asked = _person(monkeypatch, [])

    assert bootstrap.main(["--root", str(computer)]) == 0

    assert len(asked) == 2 and not any("change it" in question for question in asked)
    assert record.load().form == "minimal" and local.connected()


def test_the_detailed_first_install_sets_the_memory_up_too(computer, capsys, monkeypatch):
    monkeypatch.setattr(bootstrap, "guided_profile", lambda: ("MINIMAL", "LOCAL-ONLY"))
    _person(monkeypatch, [])

    assert bootstrap.main(["--advanced", "--root", str(computer)]) == 0

    assert record.load().form == "minimal"


def test_a_server_left_half_way_never_changes_on_its_own(computer, capsys):
    _init(computer, capsys, "--memory", "new-server", "--yes")
    before = record.record_path().read_text(encoding="utf-8")

    _code, report = _init(computer, capsys, "--yes")

    assert report["memory"]["changes"] is False and record.record_path().read_text(encoding="utf-8") == before


def test_a_server_address_already_set_is_never_replaced_by_the_local_default(computer, capsys, monkeypatch):
    monkeypatch.setenv("VAULT_LIBRARY_URL", URL)

    _code, report = _init(computer, capsys, "--yes")

    assert report["memory"]["form"] == "server" and report["memory"]["changes"] is False
    assert not local.connected()


def test_preparing_a_server_keeps_the_memory_here_meanwhile(computer, capsys):
    _code, report = _init(computer, capsys, "--memory", "new-server", "--yes")

    assert record.load().pending == "server" and local.connected()
    steps = {step["id"]: step["command"] for step in report["todo"]}
    assert "bootstrap-vps.sh" in steps["prepare-server"]
    assert steps["connect-server"].startswith("nexgen init --memory server --server-url ")


@pytest.mark.parametrize("args", [["--check"], ["--dry-run"]])
def test_a_preview_says_what_it_would_do_and_writes_nothing(computer, capsys, args):
    code, report = _init(computer, capsys, *args, "--memory", "server", "--server-url", URL)

    assert code == 0 and report["memory"]["form"] == "server" and report["memory"]["plan"]
    assert record.load() is None and "VAULT_LIBRARY_URL" not in os.environ


@pytest.mark.parametrize("args", [
    ["--memory", "server"],
    ["--server-url", "https://user:secret@localhost"],
    ["--server-url", "https://memory.example.com/mcp?token=abc"],
    ["--for", "company", "--yes"],
    ["--spaces", "administration"],
    ["--memory", "server", "--server-url", URL, "--for", "company", "--spaces", "Bad Name"],
])
def test_options_that_cannot_be_applied_say_so_before_anything_is_written(computer, capsys, args):
    code, report = _init(computer, capsys, *args)

    assert code == 2 and report["ok"] is False and report["error"] and report["remedy"]
    assert "secret@" not in json.dumps(report) and "token=abc" not in json.dumps(report)
    assert record.load() is None


def test_a_person_is_asked_two_questions_and_gets_the_minimal_form_with_enter(computer, monkeypatch):
    asked = _person(monkeypatch, [])

    assert bootstrap.main(["--root", str(computer)]) == 0

    assert len(asked) == 2 and record.load().form == "minimal"


def test_a_company_person_is_asked_the_role_and_the_spaces(monkeypatch):
    from nexgen_core.memory import questions
    import argparse

    parser = argparse.ArgumentParser()
    choice.add_options(parser)
    asked = _person(monkeypatch, ["c", "1", URL, "office", "administration, client-nda"])

    made = choice.from_args(questions.ask(parser.parse_args([])))

    assert len(asked) == 5
    assert "spaces" in asked[-1] and "rooms" not in asked[-1]  # rooms are folder rules
    assert (made.computer, made.role, made.spaces) == (socket.gethostname(), "office", ("administration", "client-nda"))


def test_status_names_what_the_server_form_still_lacks(computer, capsys, monkeypatch):
    monkeypatch.setattr("nexgen_core.memory.machine_env.persist",
                        lambda name, value, home=None: bool(os.environ.update({name: value}) or True))
    _init(computer, capsys, "--server-url", URL)

    found = status.read(computer, REPO_ROOT / "03-INFRA")

    assert found.memory.form == "server" and found.as_dict()["complete"] is False
    assert [m["how"] for m in found.as_dict()["missing"]] == ["nexgen secret set VAULT_LIBRARY_TOKEN --this-host"]
    monkeypatch.setenv("VAULT_LIBRARY_TOKEN", "fake")
    assert status.read(computer, REPO_ROOT / "03-INFRA").as_dict()["complete"] is True


def test_status_of_the_minimal_form_is_complete_on_a_git_folder(computer, capsys):
    _init(computer, capsys, "--yes")
    subprocess.run(["git", "-C", str(computer), "init", "-q"], check=True, timeout=60,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    found = status.read(computer, REPO_ROOT / "03-INFRA")

    assert found.as_dict()["complete"] is True, found.line()


def test_an_old_installation_without_a_server_is_only_told_how_to_set_one_up(computer):
    found = status.read(computer, REPO_ROOT / "03-INFRA")

    assert found.memory.form == "none" and "nexgen init --memory local" in found.line()
    assert record.load() is None


def test_local_still_means_one_machine_where_a_server_address_is_already_set(computer, capsys, monkeypatch):
    monkeypatch.setenv("VAULT_LIBRARY_URL", URL)

    code, report = _init(computer, capsys, "--local")

    assert code == 0 and report["memory"]["changes"] is False
    assert "- **profile**: `MINIMAL`" in (computer / "99-INDEX" / "USER-PROFILE.md").read_text(encoding="utf-8")


def test_the_address_is_written_where_the_persons_session_reads_it_even_under_a_redirected_config(
        monkeypatch, tmp_path):
    """A program started by a service with its own XDG_CONFIG_HOME (Orca on a laptop) wrote where nobody looked."""
    from nexgen_core.memory import machine_env

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "orca-env"))
    monkeypatch.setenv("VAULT_LIBRARY_URL", "before")
    monkeypatch.setattr(machine_env, "os", _Posix())

    assert machine_env.persist("VAULT_LIBRARY_URL", URL, tmp_path / "home")
    assert (tmp_path / "home" / ".config" / "environment.d" / "50-nexgen-memory.conf").is_file()
    assert not (tmp_path / "orca-env").exists()
