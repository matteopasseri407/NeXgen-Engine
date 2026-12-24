"""What a brand new install finds ready: the skills, the save reminder and the basic automations.

An empty home, a vault made of the shipped templates and no Orca. What only Orca can do (create the bot and
the automations) is not proven here.
"""
from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_nexgen_init_short  # noqa: E402
from test_nexgen_init_short import REPO_ROOT, _no_keyboard  # noqa: E402

from nexgen_core import bootstrap, i18n, save_reminders  # noqa: E402
from nexgen_core.cli import main  # noqa: E402

machine = test_nexgen_init_short.machine  # the fixture, used by name
SKILLS = Path("03-INFRA") / "agent-universal-layer" / "skills"


def test_init_then_orca_plan_has_the_rules_the_reminder_and_the_basic_rounds(machine, monkeypatch, capsys, tmp_path):
    example = SKILLS / "skills.manifest.yaml.example"
    (machine / SKILLS).mkdir(parents=True, exist_ok=True)
    (machine / example).write_text((REPO_ROOT / example).read_text(encoding="utf-8"), encoding="utf-8")
    _no_keyboard(monkeypatch)
    assert bootstrap.main(["--yes", "--root", str(machine)]) == 0

    declared = yaml.safe_load((machine / SKILLS / "skills.manifest.yaml").read_text(encoding="utf-8"))["skills"]
    for skill in ("nexgen-orchestrate", "nexgen-working-style", "vault-save", "vault-close"):
        assert declared[skill]["origin"] == "engine" and declared[skill]["targets"], skill
    assert save_reminders.read_settings(machine).enabled is True

    monkeypatch.setenv("AGENT_VAULT_DATA", str(machine))
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(REPO_ROOT / "03-INFRA"))
    monkeypatch.delenv("ORCA_CLI_COMMAND", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    i18n.set_language("en")
    capsys.readouterr()
    assert main(["orca", "plan", "--json"]) == 0

    steps = {step["id"]: step for step in json.loads(capsys.readouterr().out)["steps"]}
    rounds = {name: shlex.split(step["command"]) for name, step in steps.items() if name.startswith("automation:machine:")}
    assert {name: words[words.index("--precheck") + 1] for name, words in rounds.items()} == {
        "automation:machine:weekly-health-check": "nexgen doctor --check",
        "automation:machine:daily-end-of-work-cleanup": "nexgen orca clean --apply --unattended"}
    # The cheap model is named once Orca can say which agent the bot runs on: the plan says it waits for the bot.
    assert all(steps[name]["status"] == "todo" and "bot to exist first" in steps[name]["note"] for name in rounds)
