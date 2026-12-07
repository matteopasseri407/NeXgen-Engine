"""The files 3.4.0 left to run its update notice are removed, and only those.

The notice is gone from the engine: a logon script that still calls `tool update-notifier` is a command
that does nothing, started at every sign-in. Each file is recognised by what it contains; a file with
the same name that carries something else is the person's and stays.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from nexgen_core import retired_update_check, scheduler  # noqa: E402

STARTUP = Path("AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup/NeXgen Update Check.vbs")
RESIDUE = {
    STARTUP: 'shell.Run """nexgen.cmd"" tool update-notifier --boot", 0, False\n',
    Path(".local/state/nexgen-update-check-hidden.vbs"): 'shell.Run "x tool update-notifier --boot"\n',
    Path(".config/autostart/nexgen-update-check.desktop"): "[Desktop Entry]\nExec=nexgen tool update-notifier --boot\n",
    Path(".config/systemd/user/nexgen-update-check.service"): "[Service]\nExecStart=nexgen tool update-notifier --boot\n",
    Path(".config/systemd/user/nexgen-update-check.timer"): "[Unit]\nDescription=NeXgen Engine Update Check\n",
}


def _write(home: Path, files: dict[Path, str]) -> None:
    for relative, text in files.items():
        (home / relative).parent.mkdir(parents=True, exist_ok=True)
        (home / relative).write_text(text, encoding="utf-8")


def test_every_file_of_the_retired_update_notice_goes(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("APPDATA", raising=False)
    _write(tmp_path, RESIDUE)
    notes: list[str] = []

    retired_update_check.remove_update_check_files(tmp_path, notes.append)

    assert [relative for relative in RESIDUE if (tmp_path / relative).exists()] == []
    assert len(notes) == len(RESIDUE)


def test_a_file_with_the_same_name_that_is_not_the_notice_stays(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("APPDATA", raising=False)
    mine = {relative: "' my own script, nothing to do with the engine\n" for relative in RESIDUE}
    _write(tmp_path, mine)

    retired_update_check.remove_update_check_files(tmp_path, lambda _message: None)

    assert all((tmp_path / relative).is_file() for relative in mine)


def test_the_startup_folder_follows_appdata(tmp_path: Path, monkeypatch) -> None:
    roaming = tmp_path / "elsewhere"
    monkeypatch.setenv("APPDATA", str(roaming))
    startup = roaming / "Microsoft/Windows/Start Menu/Programs/Startup/NeXgen Update Check.vbs"
    startup.parent.mkdir(parents=True)
    startup.write_text(RESIDUE[STARTUP], encoding="utf-8")

    retired_update_check.remove_update_check_files(tmp_path, lambda _message: None)

    assert not startup.exists()


def test_the_scheduler_sweeps_them_even_when_host_changes_are_off(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setenv(scheduler.HOST_MUTATIONS_DISABLED_ENV, "1")
    _write(tmp_path, RESIDUE)

    scheduler.install_scheduler(
        home=tmp_path, engine_root=tmp_path / "engine", vault_data=tmp_path / "vault",
        vault=tmp_path / "vault", log=lambda _message: None,
    )

    assert [relative for relative in RESIDUE if (tmp_path / relative).exists()] == []


#: What 3.4.0 really wrote into the timer: no word of the notice's command, only this description.
REAL_TIMER = (
    "[Unit]\nDescription=Timer per verifica giornaliera aggiornamenti NeXgen Engine\n\n"
    "[Timer]\nOnBootSec=3min\nOnUnitActiveSec=12h\nPersistent=true\n\n[Install]\nWantedBy=timers.target\n"
)
REAL_SERVICE = (
    "[Unit]\nDescription=NeXgen Engine Update Check\n\n[Service]\nType=oneshot\n"
    "ExecStart=/home/u/.local/bin/nexgen tool update-notifier --boot\n"
)
UNITS = Path(".config/systemd/user")


def _fake_systemctl(monkeypatch, home: Path) -> list[tuple[tuple[str, ...], bool]]:
    """A systemctl that only records each call, with whether the timer file was still there."""
    calls: list[tuple[tuple[str, ...], bool]] = []

    def run(args, *, timeout=30):
        calls.append((tuple(args[1:]), (home / UNITS / "nexgen-update-check.timer").is_file()))
        return subprocess.CompletedProcess(list(args), 0, "", "")

    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv(scheduler.HOST_MUTATIONS_DISABLED_ENV, raising=False)
    monkeypatch.setattr(scheduler, "IS_WINDOWS", False)
    monkeypatch.setattr(scheduler, "_resolve_cmd", lambda name: "systemctl")
    monkeypatch.setattr(scheduler, "_run_external", run)
    monkeypatch.setattr(scheduler, "install_systemd_units", lambda **kwargs: True)
    return calls


def _sync(home: Path) -> None:
    scheduler.install_scheduler(
        home=home, engine_root=home / "engine", vault_data=home / "vault",
        vault=home / "vault", log=lambda _message: None,
    )


def test_the_real_340_timer_is_disabled_then_removed(tmp_path: Path, monkeypatch) -> None:
    calls = _fake_systemctl(monkeypatch, tmp_path)
    _write(tmp_path, {UNITS / "nexgen-update-check.timer": REAL_TIMER, UNITS / "nexgen-update-check.service": REAL_SERVICE})

    _sync(tmp_path)

    assert not (tmp_path / UNITS / "nexgen-update-check.timer").exists()
    assert not (tmp_path / UNITS / "nexgen-update-check.service").exists()
    assert calls == [
        (("--user", "disable", "--now", "nexgen-update-check.timer"), True),
        (("--user", "daemon-reload"), False),
    ]


def test_a_timer_of_the_same_name_that_is_the_persons_is_not_disabled(tmp_path: Path, monkeypatch) -> None:
    calls = _fake_systemctl(monkeypatch, tmp_path)
    _write(tmp_path, {UNITS / "nexgen-update-check.timer": "[Unit]\nDescription=my own\n"})

    _sync(tmp_path)

    assert (tmp_path / UNITS / "nexgen-update-check.timer").is_file()
    assert calls == []
