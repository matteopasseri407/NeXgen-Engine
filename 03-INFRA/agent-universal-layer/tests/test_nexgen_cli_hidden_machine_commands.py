"""The hidden write commands accept machine output and a no-write preview."""
from __future__ import annotations

import sys
import json
import argparse
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from nexgen_core.cli import build_parser  # noqa: E402
from nexgen_core.cli import deploy_cmds, engine, module_cmds, role_cmds, runtime_cmds, stack_cmds  # noqa: E402
from nexgen_core.cli import conventions  # noqa: E402
from nexgen_core import bootstrap_runtime  # noqa: E402


@pytest.mark.parametrize("argv", [
    ["role", "set", "server"], ["deploy", "vault-mcp"], ["modules", "set", "browser", "local"],
    ["modules", "add", "."], ["modules", "remove", "."], ["stack", "up"],
    ["pull"], ["runtime", "ensure"], ["guard"], ["doctor", "--fix"],
])
def test_hidden_writers_accept_machine_options(argv):
    """The parser does not silently discard the two machine options."""
    args, unknown = build_parser().parse_known_args([*argv, "--dry-run", "--json"])
    assert not unknown
    assert args.dry_run and args.json


def test_role_preview_never_writes_and_returns_one_object(monkeypatch, capsys):
    """The preview shows the requested role without recording it."""
    monkeypatch.setattr(role_cmds.roles, "declare_role", lambda *a: pytest.fail("wrote role"))
    args = build_parser().parse_args(["role", "set", "server", "--dry-run", "--json"])
    assert args.func(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed"] is False
    assert result["role"] == "server"
    assert result["dry_run"] is True


def test_role_json_reports_first_change_and_repeated_noop(monkeypatch, tmp_path, capsys):
    """The machine can tell the first declaration from repeating it."""
    monkeypatch.setattr(role_cmds.roles, "role_record_path", lambda home=None: tmp_path / "role.json")
    for changed in (True, False):
        args = build_parser().parse_args(["role", "set", "server", "--json"])
        assert args.func(args) == 0
        assert json.loads(capsys.readouterr().out)["changed"] is changed


def test_module_preview_validates_without_writing(monkeypatch, tmp_path, capsys):
    """An existing module is validated but its state file is left untouched."""
    monkeypatch.setenv("AGENT_ENGINE_ROOT", str(SCRIPTS.parent))  # this checkout's catalog, not an installed one
    monkeypatch.setattr(module_cmds, "_vault", lambda args: tmp_path)
    monkeypatch.setattr(module_cmds, "write_state_file", lambda *a, **k: pytest.fail("wrote module state"))
    args = build_parser().parse_args(["modules", "set", "browser", "local", "--dry-run", "--json"])
    assert args.func(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed"] is False
    assert result["dry_run"] is True
    assert "browser" in result["message"]


def test_preview_never_repairs_the_runtime(monkeypatch, tmp_path):
    """An incomplete engine runtime must not install dependencies during a preview."""
    monkeypatch.setattr(bootstrap_runtime, "resolve_runtime_dir", lambda: tmp_path)
    monkeypatch.setattr(bootstrap_runtime, "_engine_clone", lambda: tmp_path)
    assert bootstrap_runtime.heal_running_environment(
        ["role", "set", "server", "--dry-run"], entry="nexgen", prefix=str(tmp_path),
        environ={}, missing=lambda: ["yaml"], ensure=lambda *a, **k: pytest.fail("repaired runtime"),
    ) is None


def test_deploy_preview_does_not_deploy(monkeypatch, capsys):
    """The server's preview never starts a deployment."""
    from nexgen_core import roles
    from nexgen_core.deploy import vault_mcp
    monkeypatch.setattr(roles, "declared_role", lambda **kw: roles.SERVER_ROLE)
    monkeypatch.setattr(vault_mcp, "deploy", lambda *a, **k: pytest.fail("deployed"))
    args = build_parser().parse_args(["deploy", "vault-mcp", "--dry-run", "--json"])
    assert deploy_cmds.cmd_vault_mcp(args) == 0
    assert json.loads(capsys.readouterr().out)["changed"] is False


def test_stack_preview_does_not_start_services(monkeypatch, capsys):
    """The preview validates service names without starting containers."""
    from nexgen_core.stack import runner
    monkeypatch.setattr(runner, "up", lambda *a, **k: pytest.fail("started services"))
    args = build_parser().parse_args(["stack", "up", "vault-library", "--dry-run", "--json"])
    assert stack_cmds.cmd_up(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed"] is False
    assert result["services"] == ["vault-library"]


def test_stack_json_reports_the_completed_write(monkeypatch, tmp_path, capsys):
    """The successful start writes the connector variables and reports that action."""
    from nexgen_core.stack import runner, secrets
    monkeypatch.setattr(runner, "up", lambda *a: ["vault-library started"])
    monkeypatch.setattr(secrets, "read_env_file", lambda path: {})
    monkeypatch.setattr(secrets, "workstation_env_path", lambda: tmp_path / "stack.conf")
    monkeypatch.setattr(secrets, "write_workstation_env", lambda path, values: path.write_text("written"))
    args = build_parser().parse_args(["stack", "up", "vault-library", "--json"])
    assert stack_cmds.cmd_up(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed"] is True
    assert (tmp_path / "stack.conf").read_text() == "written"


def test_runtime_preview_does_not_provision(monkeypatch, capsys):
    """The preview cannot provision or install dependencies."""
    monkeypatch.setattr(runtime_cmds, "installed_as_package", lambda: False)
    monkeypatch.setattr(runtime_cmds.runtime, "ensure_runtime", lambda *a, **k: pytest.fail("provisioned"))
    args = build_parser().parse_args(["runtime", "ensure", "--dry-run", "--json"])
    assert runtime_cmds.cmd_runtime(args) == 0
    assert json.loads(capsys.readouterr().out)["changed"] is False


def test_plan_registration_uses_the_engine_facade(monkeypatch):
    """Existing patches on the original engine module stay effective."""
    def fake(args):
        return 41
    monkeypatch.setattr(engine, "cmd_plan", fake)
    assert build_parser().parse_args(["plan"]).func is fake


@pytest.mark.parametrize("mode", ["pull", "guard"])
def test_alignment_preview_does_not_run_guard(monkeypatch, capsys, mode):
    """Neither preview runs a guard transaction or mutates the Vault."""
    from nexgen_core import deposit_env, guard
    monkeypatch.setattr(deposit_env, "load_deposit_into_environment", lambda: None)
    monkeypatch.setattr(guard, "GuardRunner", lambda: pytest.fail("ran guard"))
    monkeypatch.setattr(engine, "cmd_plan", lambda args: print('{"planned_actions": []}') or 0)
    monkeypatch.setattr(engine, "_unusable_machine", lambda args: None)
    args = build_parser().parse_args([mode, "--dry-run", "--json"])
    assert args.func(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["changed"] is False
    assert result["mode"] == mode


def test_all_parser_leaves_are_classified():
    """Hidden verbs and aliases are checked as well as the person's help page."""
    def walk(parser, path=()):
        for action in parser._actions:
            if not isinstance(action, argparse._SubParsersAction):
                continue
            seen = set()
            for name, child in action.choices.items():
                if id(child) in seen:
                    continue
                seen.add(id(child))
                child_path = (*path, "skills" if name == "skill" else name)
                children = [a for a in child._actions if isinstance(a, argparse._SubParsersAction)]
                if children:
                    if child.get_default("func") is not None and not any(a.required for a in children):
                        yield child_path, child
                    yield from walk(child, child_path)
                else:
                    yield child_path, child

    known = conventions.WRITES | conventions.READS | conventions.HIDDEN_WRITES | conventions.HIDDEN_READS
    known |= set(conventions.EXCEPTIONS)
    leaves = dict(walk(build_parser()))
    missing = sorted(" ".join(path) for path in leaves if path not in known)
    assert not missing, missing
    assert all(conventions.EXCEPTIONS.values())
    assert "--json" in {o for a in leaves[("mcp", "check")]._actions for o in a.option_strings}
    for path in conventions.HIDDEN_WRITES:
        options = {o for a in leaves[path]._actions for o in a.option_strings}
        assert {"--json", "--dry-run"} <= options, path

@pytest.mark.parametrize("argv", [["nightly", "on"], ["nightly", "off"], ["nightly", "status"]])
def test_removed_nightly_schedule_verbs_are_not_registered(argv):
    assert tuple(argv) not in conventions.HIDDEN_WRITES
    assert tuple(argv) not in conventions.HIDDEN_READS
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(argv)
    assert exc.value.code == 2
