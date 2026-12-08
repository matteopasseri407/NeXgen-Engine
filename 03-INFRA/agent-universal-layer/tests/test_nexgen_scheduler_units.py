"""The systemd units the guard installs must name the machine's real engine and credentials.

On a headless server the engine lived in `~/KnowledgeVault/03-INFRA` while the
unit recorded the fallback `~/.nexgen-engine/03-INFRA`, so every guard cycle
rewrote configuration with paths that do not exist. And the unit started with
none of the connector environment, so every server whose manifest entry has a
`require_env` gate dropped out of the render.

Two more things are pinned here: the unit's PATH follows nvm's default Node
instead of the version an earlier unit happened to declare first, and the doctor
notices a unit whose engine folder has since been moved or deleted.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import i18n, scheduler  # noqa: E402
from nexgen_core.checks import host_checks  # noqa: E402
from nexgen_core.report import Severity  # noqa: E402

BUILDERS = ("_systemd_service_content", "_systemd_heartbeat_content")


@pytest.mark.parametrize("builder", BUILDERS)
def test_the_unit_records_the_engine_root_actually_in_use(tmp_path: Path, builder: str) -> None:
    """The engine root used to be left out when it matched the vault's layer, so the
    guard fell back to `~/.nexgen-engine/03-INFRA` at the next cycle."""
    home = tmp_path / "home"
    vault = tmp_path / "KnowledgeVault"
    engine = vault / "03-INFRA"

    text = getattr(scheduler, builder)(home, engine, vault, vault)

    # systemd.syntax(7) doubles a backslash inside a quoted value; a Linux path has none.
    quoted = str(engine).replace("\\", "\\\\")
    assert f'Environment="AGENT_ENGINE_ROOT={quoted}"' in text


# ------------------------------------------------------- the PATH of the unit


def _nvm_tree(home: Path, versions: tuple[str, ...]) -> dict[str, Path]:
    """`~/.nvm/versions/node/<v>/bin` for each version, as nvm lays them out."""
    bins: dict[str, Path] = {}
    for version in versions:
        path = home / ".nvm" / "versions" / "node" / f"v{version}" / "bin"
        path.mkdir(parents=True)
        bins[version] = path
    return bins


def _write_default_alias(home: Path, value: str) -> None:
    alias = home / ".nvm" / "alias"
    alias.mkdir(parents=True, exist_ok=True)
    (alias / "default").write_text(value + "\n", encoding="utf-8")


def _write_unit_path(home: Path, path: str) -> None:
    """The unit as the previous cycle left it: the one place the old PATH survives."""
    unit = home / ".config" / "systemd" / "user" / "agent-sync.service"
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text("[Service]\n" + scheduler._systemd_env_line("PATH", path) + "\n", encoding="utf-8")


def test_the_unit_path_follows_nvm_default_and_drops_the_other_nodes(tmp_path: Path, monkeypatch) -> None:
    """After `nvm alias default`, the old version's bin must not stay ahead of the new one."""
    home = tmp_path / "home"
    bins = _nvm_tree(home, ("22.1.0", "24.22.1"))
    _write_default_alias(home, "24.22.1")
    monkeypatch.setattr(scheduler, "_tool_dirs", lambda: [str(bins["22.1.0"]), "/opt/other/bin"])
    _write_unit_path(home, os.pathsep.join([str(bins["22.1.0"]), "/usr/bin"]))

    entries = scheduler._scheduler_path(home).split(os.pathsep)

    assert str(bins["24.22.1"]) in entries
    assert str(bins["22.1.0"]) not in entries
    assert "/opt/other/bin" in entries


def test_the_unit_path_is_a_fixed_point_of_itself(tmp_path: Path, monkeypatch) -> None:
    """Two runs produce the same unit: the guard must not rewrite and reload it every cycle."""
    home = tmp_path / "home"
    _nvm_tree(home, ("22.1.0", "24.22.1"))
    _write_default_alias(home, "v24.22.1")
    monkeypatch.setattr(scheduler, "_tool_dirs", lambda: ["/opt/other/bin"])

    first = scheduler._scheduler_path(home)
    _write_unit_path(home, first)
    second = scheduler._scheduler_path(home)

    assert second == first


def test_an_alias_naming_another_alias_is_followed_one_level(tmp_path: Path) -> None:
    """`nvm alias default lts/*` writes an alias, not a version."""
    home = tmp_path / "home"
    bins = _nvm_tree(home, ("24.22.1",))
    _write_default_alias(home, "lts")
    (home / ".nvm" / "alias" / "lts").write_text("v24.22.1\n", encoding="utf-8")

    entries = scheduler._scheduler_path(home).split(os.pathsep)

    assert str(bins["24.22.1"]) in entries


def test_an_alias_that_names_no_installed_version_keeps_todays_behaviour(tmp_path: Path, monkeypatch) -> None:
    """Inventing a Node the machine does not have is worse than a stale order."""
    home = tmp_path / "home"
    old = tmp_path / "old-node" / "bin"
    old.mkdir(parents=True)
    _write_default_alias(home, "24.22.1")
    monkeypatch.setattr(scheduler, "_tool_dirs", lambda: [str(old)])

    entries = scheduler._scheduler_path(home).split(os.pathsep)

    assert str(old) in entries


# --------------------------------------------- the retired update-check task


def test_the_retired_update_check_task_and_its_wrapper_are_removed(tmp_path: Path, monkeypatch) -> None:
    """3.4.0 left a logon task that runs a stub doing nothing; a sync sweeps both away.

    The delete command lives in `_delete_scheduled_task`, which this test replaces:
    no test touches the real Task Scheduler.
    """
    home = tmp_path / "home"
    wrapper = home / ".local" / "state" / "nexgen-update-check-hidden.vbs"
    wrapper.parent.mkdir(parents=True)
    wrapper.write_text("stub", encoding="utf-8")
    deleted: list[str] = []
    notes: list[str] = []
    monkeypatch.setattr(scheduler, "_delete_scheduled_task", lambda name: deleted.append(name) or True)

    scheduler._remove_legacy_update_check(home, notes.append)

    assert deleted == ["NeXgen Agent Chrome", "NeXgen Engine Update Check"]
    assert not wrapper.exists()
    assert any("update-check" in note for note in notes)
    assert any("NeXgen Agent Chrome" in note for note in notes)


def test_installing_the_tasks_sweeps_the_retired_update_check_first(tmp_path: Path, monkeypatch) -> None:
    """The sweep runs even when the rest of the install cannot: the leftover is not kept."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.delenv(scheduler.HOST_MUTATIONS_DISABLED_ENV, raising=False)
    swept: list[Path] = []
    monkeypatch.setattr(scheduler, "_remove_legacy_update_check", lambda h, log: swept.append(h))

    installed = scheduler.install_scheduled_task(
        home=home, engine_root=tmp_path / "engine", vault_data=tmp_path / "vault",
        vault=tmp_path / "vault", branch="main", log=lambda _message: None,
    )

    assert installed is False  # no shim yet: the old path still returns before installing
    assert swept == [home]



def _unit_with_engine(home: Path, name: str, engine: Path) -> None:
    unit = home / ".config" / "systemd" / "user" / name
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text("[Service]\n" + scheduler._systemd_env_line("AGENT_ENGINE_ROOT", str(engine)) + "\n",
                    encoding="utf-8")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the check reads Linux systemd units only")
def test_a_unit_whose_engine_folder_vanished_is_a_failure(tmp_path: Path) -> None:
    """A moved checkout leaves a unit that starts a Python which cannot find the engine."""
    home = tmp_path / "home"
    _unit_with_engine(home, "agent-sync.service", tmp_path / "moved-away")

    outcome = host_checks.check_unit_engine_root(home)

    assert outcome.severity is Severity.BROKEN
    assert "nexgen sync" in (outcome.action or "")


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="the check reads Linux systemd units only")
def test_a_unit_whose_engine_folder_exists_is_green(tmp_path: Path) -> None:
    home = tmp_path / "home"
    engine = tmp_path / "engine" / "03-INFRA"
    engine.mkdir(parents=True)
    _unit_with_engine(home, "agent-heartbeat.service", engine)

    assert host_checks.check_unit_engine_root(home).severity is Severity.OK


def test_no_unit_is_not_a_failure(tmp_path: Path, monkeypatch) -> None:
    """A machine without units has nothing to judge: skipped, so `doctor --strict` stays green."""
    monkeypatch.setattr(host_checks, "sys", SimpleNamespace(platform="linux"))
    assert host_checks.check_unit_engine_root(tmp_path / "home").severity is Severity.SKIPPED


def test_a_unit_that_names_no_engine_folder_stays_undetermined(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(host_checks, "sys", SimpleNamespace(platform="linux"))
    unit = tmp_path / ".config" / "systemd" / "user" / "agent-sync.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("[Service]\n", encoding="utf-8")
    assert host_checks.check_unit_engine_root(tmp_path).severity is Severity.UNDETERMINED


# ------------------------------------------- installing the units themselves


def _fake_systemctl(monkeypatch, *, returncode: int = 0) -> list[list[str]]:
    """Record the systemctl commands instead of running them.

    There is no real systemctl on Windows and the suite must not run one on
    Linux either: the home is a temp folder, so what this checks is the files
    and the exact argv, not systemd. `_resolve_cmd` is redirected too, so a
    real systemctl installed on the machine is never picked up.
    """
    calls: list[list[str]] = []

    def run(args, *, timeout=30):  # noqa: ANN001, ANN202 - mirrors _run_external
        calls.append(list(args))
        return subprocess.CompletedProcess(list(args), returncode, "", "")

    monkeypatch.setattr(scheduler, "_run_external", run)
    monkeypatch.setattr(
        scheduler, "_resolve_cmd", lambda name: "/fake/bin/systemctl" if name == "systemctl" else None
    )
    return calls


def _unit_sandbox(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A fake home that already has the guard shim the units refuse to arm without."""
    home = tmp_path / "home"
    (home / ".local" / "bin").mkdir(parents=True)
    (home / ".local" / "bin" / "agent-sync").write_text("", encoding="utf-8")
    vault = tmp_path / "KnowledgeVault"
    return home, vault / "03-INFRA", vault


def test_install_systemd_units_writes_the_five_units_and_enables_both_timers(
    tmp_path: Path, monkeypatch
) -> None:
    """The one path that writes and enables the guard units has no other test."""
    monkeypatch.delenv("NEXGEN_DISABLE_HOST_MUTATIONS", raising=False)
    home, engine, vault = _unit_sandbox(tmp_path)
    calls = _fake_systemctl(monkeypatch)
    logged: list[str] = []

    assert scheduler.install_systemd_units(
        home=home, engine_root=engine, vault_data=vault, vault=vault, log=logged.append
    )

    unit_dir = home / ".config" / "systemd" / "user"
    assert {path.name for path in unit_dir.iterdir()} == {
        "agent-sync.service",
        "agent-sync.timer",
        "agent-alert@.service",
        "agent-heartbeat.service",
        "agent-heartbeat.timer",
    }
    service = (unit_dir / "agent-sync.service").read_text(encoding="utf-8")
    assert "[Service]" in service and f"ExecStart={scheduler._guard_shim(home)}" in service
    assert 'AGENT_ENGINE_ROOT=' in service
    assert "OnUnitActiveSec=30min" in (unit_dir / "agent-sync.timer").read_text(encoding="utf-8")
    assert "ExecStart=%h/.local/bin/nexgen notify-failure %i" in (
        unit_dir / "agent-alert@.service"
    ).read_text(encoding="utf-8")
    assert "OnUnitActiveSec=1h" in (unit_dir / "agent-heartbeat.timer").read_text(encoding="utf-8")
    assert calls == [
        ["/fake/bin/systemctl", "--user", "daemon-reload"],
        ["/fake/bin/systemctl", "--user", "enable", "--now", "agent-sync.timer", "agent-heartbeat.timer"],
    ]

    # A second run with the same content rewrites nothing, so it must not reload the daemon.
    calls.clear()
    assert scheduler.install_systemd_units(
        home=home, engine_root=engine, vault_data=vault, vault=vault, log=logged.append
    )
    assert calls == [["/fake/bin/systemctl", "--user", "enable", "--now",
                      "agent-sync.timer", "agent-heartbeat.timer"]]


def test_install_systemd_units_without_systemctl_keeps_the_files_and_says_so(
    tmp_path: Path, monkeypatch
) -> None:
    """A machine without systemctl still gets the units, and the caller is told they are not armed."""
    monkeypatch.delenv("NEXGEN_DISABLE_HOST_MUTATIONS", raising=False)
    home, engine, vault = _unit_sandbox(tmp_path)
    monkeypatch.setattr(scheduler, "_resolve_cmd", lambda name: None)
    monkeypatch.setattr(scheduler, "_run_external", lambda *a, **k: pytest.fail("systemctl was called"))
    logged: list[str] = []

    assert not scheduler.install_systemd_units(
        home=home, engine_root=engine, vault_data=vault, vault=vault, log=logged.append
    )

    assert (home / ".config" / "systemd" / "user" / "agent-sync.timer").is_file()
    assert any("systemctl not found" in line for line in logged)


def test_install_systemd_units_without_a_shim_writes_nothing(tmp_path: Path, monkeypatch) -> None:
    """Never arm a timer against a command that does not exist yet."""
    monkeypatch.setattr(i18n, "_language", "en")  # the log line is read in English whatever the machine speaks
    monkeypatch.delenv("NEXGEN_DISABLE_HOST_MUTATIONS", raising=False)
    home = tmp_path / "home"
    vault = tmp_path / "KnowledgeVault"
    monkeypatch.setattr(scheduler, "_run_external", lambda *a, **k: pytest.fail("systemctl was called"))
    logged: list[str] = []

    assert not scheduler.install_systemd_units(
        home=home, engine_root=vault / "03-INFRA", vault_data=vault, vault=vault, log=logged.append
    )

    assert not (home / ".config" / "systemd" / "user").exists()
    assert any("timer not armed" in line for line in logged)


def test_a_refused_daemon_reload_is_a_warning_that_says_what_to_do(tmp_path: Path, monkeypatch) -> None:
    """It used to reach the person as a ticked line."""
    monkeypatch.delenv("NEXGEN_DISABLE_HOST_MUTATIONS", raising=False)
    home, engine, vault = _unit_sandbox(tmp_path)
    monkeypatch.setattr(scheduler, "_resolve_cmd", lambda name: "/fake/bin/systemctl")
    monkeypatch.setattr(scheduler, "_run_external", lambda args, **k: subprocess.CompletedProcess(
        args, 1 if "daemon-reload" in args else 0, "", "Failed to connect to bus"))
    logged: list[str] = []

    assert not scheduler.install_systemd_units(
        home=home, engine_root=engine, vault_data=vault, vault=vault, log=logged.append
    )

    failure = [line for line in logged if "Failed to connect to bus" in line]
    assert len(failure) == 1 and failure[0].startswith("[WARN] ") and "nexgen sync" in failure[0]
