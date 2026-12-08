"""An Orca service with its own XDG_CONFIG_HOME: the doctor names what its bots do not see, and the remedy."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from nexgen_core.checks import orca_checks, orca_config_home  # noqa: E402

UNIT = "[Service]\nExecStart=/usr/bin/orca serve\n"
REDIRECT = "Environment=XDG_CONFIG_HOME=%h/.config/orca-env\n"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A scratch home where the user has a `gh` sign-in and one per-machine environment file."""
    monkeypatch.setattr(orca_checks, "_linux", lambda: True)
    config = tmp_path / ".config"
    (config / "systemd" / "user").mkdir(parents=True)
    (config / "gh").mkdir()
    (config / "environment.d").mkdir()
    (config / "environment.d" / "50-machine.conf").write_text("A=1\n", encoding="utf-8")
    return tmp_path


def _unit(home: Path, text: str, name: str = "orca-server.service") -> None:
    (home / ".config" / "systemd" / "user" / name).write_text(text, encoding="utf-8")


def _link(home: Path, source: str, target: str) -> str:
    config = (home / ".config").as_posix()
    return f"ln -s {config}/{source} {config}/orca-env/{target}"


def _quoted(command: str) -> str:
    return command.replace("'", "")


def test_a_service_with_its_own_config_home_is_told_what_its_bots_miss(home):
    _unit(home, UNIT + REDIRECT)

    found = orca_config_home.check_orca_config_home(home)

    assert found.severity.name == "WARN" and found.id == "orca.config_home"
    assert "orca-env" in found.message and "gh" in found.message and "environment.d" in found.message
    assert _link(home, "gh", "gh") in _quoted(found.action)
    assert _link(home, "environment.d", "environment.d") in _quoted(found.action)


@pytest.mark.parametrize("where", ["dropin", "environment-file", "exec-start"])
def test_the_redirect_is_found_wherever_the_unit_declares_it(home, where):
    if where == "dropin":
        _unit(home, UNIT)
        dropin = home / ".config" / "systemd" / "user" / "orca-server.service.d"
        dropin.mkdir()
        (dropin / "20-config.conf").write_text("[Service]\n" + REDIRECT, encoding="utf-8")
    elif where == "environment-file":
        _unit(home, UNIT + "EnvironmentFile=-%h/orca.env\n")
        (home / "orca.env").write_text('XDG_CONFIG_HOME="~/.config/orca-env"\n', encoding="utf-8")
    else:
        _unit(home, "[Service]\nExecStart=/usr/bin/env XDG_CONFIG_HOME=%h/.config/orca-env /usr/bin/orca serve\n")

    assert orca_config_home.check_orca_config_home(home).severity.name == "WARN"


def test_only_the_files_the_service_lacks_are_asked_for(home):
    _unit(home, UNIT + REDIRECT)
    service = home / ".config" / "orca-env"
    (service / "gh").mkdir(parents=True)  # its own sign-in counts
    (service / "environment.d").mkdir()
    (service / "environment.d" / "10-own.conf").write_text("B=2\n", encoding="utf-8")

    found = orca_config_home.check_orca_config_home(home)

    assert _quoted(found.action).count("ln -s") == 1
    assert _link(home, "environment.d/50-machine.conf", "environment.d/50-machine.conf") in _quoted(found.action)

    (service / "environment.d" / "50-machine.conf").write_text("A=1\n", encoding="utf-8")
    assert orca_config_home.check_orca_config_home(home).severity.name == "OK"


@pytest.mark.parametrize("text", [UNIT, UNIT + "Environment=XDG_CONFIG_HOME=%h/.config\n",
                                  "[Service]\nExecStart=/usr/bin/other serve\n" + REDIRECT])
def test_nothing_to_say_without_a_redirected_orca_service(home, text):
    _unit(home, text)

    assert orca_config_home.check_orca_config_home(home) is None


def test_nothing_to_say_off_linux(home, monkeypatch):
    _unit(home, UNIT + REDIRECT)
    monkeypatch.setattr(orca_checks, "_linux", lambda: False)

    assert orca_config_home.check_orca_config_home(home) is None
