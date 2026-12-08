"""`nexgen skill list --json`: the declared skills as a bot can read them.

The human list is a name, the CLIs and a description; a bot asked "which skills
are on for Codex" needs origin, exposure, targets, whether the bytes are in the
library, and the pin.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core.cli import build_parser  # noqa: E402
from nexgen_core.skill_manifest import list_payload  # noqa: E402
from nexgen_core.skills import main as skills_main  # noqa: E402


def _manifest(sandbox) -> Path:
    return sandbox.skills_dir / "skills.manifest.yaml"


def test_payload_has_the_declared_fields(sandbox):
    rows = list_payload(home=sandbox.home, vault_data=sandbox.vault)["skills"]
    by_name = {row["name"]: row for row in rows}

    assert [row["name"] for row in rows] == sorted(by_name), "sorted by name, as the human list is"
    assert set(by_name) == {"fake-skill-a", "fake-skill-excluded"}
    skill = by_name["fake-skill-a"]
    assert set(skill) == {"name", "origin", "exposure", "targets", "in_library", "pin"}
    assert skill["origin"] == "vault"
    assert skill["exposure"] == "lazy"
    assert skill["targets"] == ["claude", "codex"]
    assert skill["in_library"] is False
    assert skill["pin"] == ""


def test_no_targets_declared_means_every_cli(sandbox):
    manifest = _manifest(sandbox)
    manifest.write_text(
        manifest.read_text(encoding="utf-8") + "\n  fake-no-targets:\n    origin: vault\n",
        encoding="utf-8",
    )

    rows = {row["name"]: row for row in list_payload(home=sandbox.home, vault_data=sandbox.vault)["skills"]}

    assert rows["fake-no-targets"]["targets"] == ["claude", "codex", "antigravity", "opencode", "openclaw", "dsh"]


def test_a_materialized_skill_says_so(sandbox):
    from nexgen_core.skills import SkillMaterializer

    SkillMaterializer(vault_data=sandbox.vault, home=sandbox.home).materialize(apply=True)

    rows = {row["name"]: row for row in list_payload(home=sandbox.home, vault_data=sandbox.vault)["skills"]}

    assert rows["fake-skill-a"]["in_library"] is True


def test_the_human_list_says_on_which_clis_each_skill_is_on(sandbox, capsys):
    from nexgen_core import i18n

    i18n.set_language("en")
    manifest = _manifest(sandbox)
    manifest.write_text(
        manifest.read_text(encoding="utf-8")
        + "\n  fake-everywhere:\n    origin: vault\n    targets: [claude, codex, antigravity, opencode, openclaw, dsh]\n"
        + "  fake-nowhere:\n    origin: vault\n    targets: []\n",
        encoding="utf-8",
    )

    assert skills_main(["list"]) == 0
    on = {line.split("\t")[0]: line.split("\t")[1] for line in capsys.readouterr().out.splitlines()}

    assert (on["fake-skill-a"], on["fake-everywhere"], on["fake-nowhere"]) == ("claude,codex", "all", "-")


def test_the_human_list_is_unchanged(sandbox, capsys):
    assert skills_main(["list"]) == 0
    out = capsys.readouterr().out
    names = [line.split("\t", 1)[0] for line in out.splitlines()]
    assert names == ["fake-skill-a", "fake-skill-excluded"]
    assert all("\t" in line for line in out.splitlines()), "still a name and a description, not JSON"


def test_the_command_is_wired_and_prints_json(sandbox, capsys):
    args = build_parser().parse_args(["skill", "list", "--json"])

    assert args.func(args) == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) == {"skills"}
    assert payload["skills"][0]["name"] == "fake-skill-a"


def test_broken_manifest_raises_and_cli_emits_json_error(sandbox, capsys):
    import pytest
    from nexgen_core.cli import main as cli_main
    from nexgen_core.config import ConfigError

    _manifest(sandbox).write_text("skills:\n  broken: [unclosed\n", encoding="utf-8")
    with pytest.raises(ConfigError):
        list_payload(home=sandbox.home, vault_data=sandbox.vault)

    rc = cli_main(["skills", "list", "--json"])
    assert rc != 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["error"]
    assert payload["remedy"]


def test_empty_manifest_cli_emits_json_error(sandbox, capsys):
    from nexgen_core.cli import main as cli_main

    _manifest(sandbox).write_text("", encoding="utf-8")
    rc = cli_main(["skill", "list", "--json"])
    assert rc != 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert payload["error"]
    assert payload["remedy"]
