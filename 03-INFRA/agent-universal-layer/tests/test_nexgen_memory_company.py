"""A company install: the spaces registry and the role are written through the registry's own API."""
# ruff: noqa: F811 - the `computer` fixture is imported by name, which is how pytest finds it
from __future__ import annotations

import socket

from nexgen_core.memory import company, record, status
from nexgen_core.spaces import load
from nexgen_core.spaces.model import READ, WRITE
from test_nexgen_memory_setup import REPO_ROOT, URL, _init, computer  # noqa: F401 - the fake computer fixture

HOST = socket.gethostname()
COMPANY = ("--for", "company", "--memory", "server", "--server-url", URL)


def _registry_file(vault):
    return vault / "03-INFRA" / "agent-universal-layer" / "mcp" / "spaces.yaml"


def _persisted(monkeypatch):
    monkeypatch.setattr("nexgen_core.memory.machine_env.persist", lambda name, value, home=None: True)


def test_missing_role_check_accepts_any_role_assigned_to_the_computer(computer):
    path = _registry_file(computer)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"spaces:\n  common:\n    title: Common\n    connector: vault-library\n    repo: common\n"
        f"    port: 8781\n    nodes: all\nroles:\n  first:\n    spaces: {{}}\n"
        f"  second:\n    spaces: {{}}\nnodes:\n  {HOST}: [first, second]\n",
        encoding="utf-8")

    assert not any("computer's role" in what for what, _how in company.missing(computer, HOST, "second"))


def test_it_writes_the_common_space_and_the_chosen_ones_for_this_computer(computer, capsys, monkeypatch):
    _persisted(monkeypatch)

    code, report = _init(computer, capsys, *COMPANY, "--spaces", "administration,staff", "--yes")

    registry = load(_registry_file(computer))
    assert code == 0 and list(registry.spaces) == ["common", "administration", "staff"]
    assert registry.access(HOST) == {"common": WRITE, "administration": WRITE, "staff": WRITE}
    assert registry.spaces["administration"].connector == "vault-administration"
    assert record.load().form == "company" and record.load().computer == HOST
    commands = [step["command"] for step in report["todo"]]
    assert "nexgen secret set VAULT_ADMINISTRATION_TOKEN --this-host" in commands
    assert "nexgen secret set VAULT_LIBRARY_TOKEN --this-host" in commands


def test_a_role_nobody_declared_is_left_to_a_person_and_a_declared_one_is_assigned(computer, capsys, monkeypatch):
    _persisted(monkeypatch)
    _code, report = _init(computer, capsys, *COMPANY, "--company-role", "office", "--yes")
    path = _registry_file(computer)

    assert f"nexgen role assign {HOST} office" in [step["command"] for step in report["todo"]]
    assert load(path).role_of(HOST) is None
    path.write_text(path.read_text(encoding="utf-8") + "roles:\n  office:\n    spaces:\n      read: []\n", encoding="utf-8")
    _init(computer, capsys, *COMPANY, "--company-role", "office", "--yes")

    assert load(path).role_of(HOST).name == "office"


def test_a_space_that_already_exists_is_never_granted_by_the_installer(computer, capsys, monkeypatch):
    _persisted(monkeypatch)
    path = _registry_file(computer)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "spaces:\n  common:\n    title: Company\n    connector: vault-library\n    repo: knowledge-vault\n"
        "    port: 8787\n    nodes: all\n  administration:\n    title: Admin\n    connector: vault-administration\n"
        "    repo: vault-administration\n    port: 8788\n    nodes: [office-1]\n    read_only_nodes: []\n",
        encoding="utf-8")
    before = path.read_bytes()

    code, report = _init(computer, capsys, *COMPANY, "--spaces", "administration", "--yes")

    assert code == 0 and path.read_bytes() == before
    assert load(path).grant("administration", HOST) is None and load(path).grant("common", HOST)[0] != READ
    assert f"nexgen space grant administration {HOST}" in [step["command"] for step in report["todo"]]


def test_a_preview_writes_no_registry_and_a_broken_one_is_said(computer, capsys):
    code, _report = _init(computer, capsys, *COMPANY, "--spaces", "staff", "--dry-run")
    path = _registry_file(computer)

    assert code == 0 and not path.exists()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("spaces:\n  common: {titel: x}\n", encoding="utf-8")
    code, report = _init(computer, capsys, *COMPANY, "--yes")

    assert code == 2 and report["remedy"] and record.load() is None


def test_another_name_for_this_computer_is_refused(computer, capsys):
    code, report = _init(computer, capsys, *COMPANY, "--computer-name", "not-" + HOST, "--yes")

    assert code == 2 and HOST in report["error"] and not _registry_file(computer).exists()


def test_status_names_the_missing_keys_of_each_space(computer, capsys, monkeypatch):
    _persisted(monkeypatch)
    _init(computer, capsys, *COMPANY, "--spaces", "staff", "--yes")

    missing = [m["how"] for m in status.read(computer, REPO_ROOT / "03-INFRA").as_dict()["missing"]]

    assert "nexgen secret set VAULT_STAFF_TOKEN --this-host" in missing
    assert "nexgen secret set VAULT_STAFF_URL --this-host" in missing


def test_the_next_steps_say_ahead_how_the_common_space_takes_the_first_notes(computer, capsys, monkeypatch):
    _persisted(monkeypatch)

    _code, report = _init(computer, capsys, *COMPANY, "--yes")

    commands = [step["command"] for step in report["todo"]]
    opened = commands.index("touch /opt/knowledge-vault.git/nexgen-allow-push")
    assert commands[opened + 1] == "nexgen vault push"
    assert commands[opened + 2] == "rm /opt/knowledge-vault.git/nexgen-allow-push"

