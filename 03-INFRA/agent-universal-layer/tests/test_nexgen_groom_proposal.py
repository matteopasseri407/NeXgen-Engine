"""A yes given after a preview runs exactly that preview: same text, same Vault commit, no second model call."""
# ruff: noqa: F811
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from test_vault_groom import TRANCHE, FakeRunner, commit_file, init_repo, make_write_effect  # noqa: E402

from nexgen_core import i18n  # noqa: E402
from nexgen_core.cli import main  # noqa: E402
from nexgen_core.vault import groom  # noqa: E402
from nexgen_core.vault.runner import RunResult  # noqa: E402


class CountingRunner(FakeRunner):
    """Never a process or a model: counts the propose passes and keeps what the write pass was handed."""

    proposed = 0
    written: list[str] = []

    def run_readonly(self, prompt):
        self.proposed += 1
        return RunResult(text=self.propose_text, exit_code=0)

    def run_write(self, prompt, workdir):
        self.written.append(prompt)
        return super().run_write(prompt, workdir)


@pytest.fixture
def desk(tmp_path, monkeypatch):
    i18n.set_language("en")
    vault = init_repo(tmp_path / "vault")
    commit_file(vault, "notes/example.md", "verbose content\n", "seed")
    for name, value in (("KNOWLEDGE_VAULT_PATH", vault), ("AGENT_VAULT_DATA", vault),
                        ("NEXGEN_HOME", tmp_path / "home"), ("GROOM_STATE_DIR", tmp_path / "state"),
                        ("AGENT_ENGINE_ROOT", tmp_path / "engine"), ("GROOM_NOPUSH", "1")):
        monkeypatch.setenv(name, str(value))
    monkeypatch.delenv("GROOM_LOG", raising=False)
    monkeypatch.setattr("nexgen_core.keyboard.present", lambda: False)
    runner = CountingRunner(propose_text=TRANCHE,
                            write_effect=make_write_effect("notes/example.md", "compressed content\n"))
    runner.written = []
    monkeypatch.setattr(groom, "get_runner", lambda *args: runner)
    runner.vault, runner.state = vault, tmp_path / "state"
    return runner


def _json(capsys, *argv):
    code = main(["vault", "groom", *argv, "--json"])
    return code, json.loads(capsys.readouterr().out)


def _note(desk):
    return (desk.vault / "notes" / "example.md").read_text(encoding="utf-8")


def test_yes_runs_the_text_the_preview_showed_without_proposing_again(desk, capsys):
    _, seen = _json(capsys)
    desk.propose_text = "| `notes/other.md` | delete | something nobody read |\n"

    code, reply = _json(capsys, "apply", "--yes", "--proposal", seen["proposal"])

    assert (code, reply["ok"], reply["changed"]) == (0, True, True)
    assert desk.proposed == 1
    assert len(desk.written) == 1 and TRANCHE in desk.written[0] and "notes/other.md" not in desk.written[0]
    assert _note(desk) == "compressed content\n"


def test_without_an_id_the_last_preview_is_the_one(desk, capsys):
    _json(capsys)
    desk.propose_text = TRANCHE.replace("too verbose", "seen the second time")
    _json(capsys)

    code, _ = _json(capsys, "apply", "--yes")

    assert code == 0 and desk.proposed == 2 and "seen the second time" in desk.written[0]


@pytest.mark.parametrize("spoil", ["no preview", "unknown id", "vault moved", "vault dirty", "text edited", "failed preview"])
def test_a_preview_that_no_longer_holds_is_refused_and_nothing_runs(desk, capsys, spoil):
    argv = ["apply", "--yes"]
    if spoil != "no preview":
        _, seen = _json(capsys)
    if spoil == "unknown id":
        argv += ["--proposal", "../../outside"]
    elif spoil == "vault moved":
        commit_file(desk.vault, "notes/new.md", "x\n", "moved")
    elif spoil == "vault dirty":
        (desk.vault / "notes" / "example.md").write_text("edited\n", encoding="utf-8")
    elif spoil == "text edited":
        record = desk.state / "proposals" / f"{seen['proposal']}.json"
        record.write_text(record.read_text(encoding="utf-8").replace("too verbose", "all of it"), encoding="utf-8")
    elif spoil == "failed preview":
        desk.propose_text = "  \n"
        _json(capsys)

    code, reply = _json(capsys, *argv)

    assert code == 5 and reply["ok"] is False and desk.written == []
    assert "for a new preview" in reply["error"] and "--proposal <id>" in reply["remedy"]


def test_a_preview_of_uncommitted_notes_is_shown_but_not_kept(desk, capsys):
    (desk.vault / "notes" / "draft.md").write_text("not committed\n", encoding="utf-8")

    code, reply = _json(capsys)

    assert code == 0 and "proposal" not in reply
    assert any("was not saved" in line for line in reply["output"])


def test_a_vault_that_moves_while_the_person_types_is_not_written(desk, capsys, monkeypatch):
    _, seen = _json(capsys)
    monkeypatch.setattr("nexgen_core.keyboard.present", lambda: True)
    shown = []

    def answer(_prompt):
        commit_file(desk.vault, "notes/new.md", "x\n", "moved")
        return "yes"

    monkeypatch.setattr("builtins.input", answer)
    code = main(["vault", "groom", "apply", "--proposal", seen["proposal"]])
    shown.append(capsys.readouterr().out)

    assert code != 0 and desk.written == [] and _note(desk) == "verbose content\n"
    assert TRANCHE.strip() in shown[0]
