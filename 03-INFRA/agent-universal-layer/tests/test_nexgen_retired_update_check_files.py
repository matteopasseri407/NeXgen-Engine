"""The files 3.4.0 left to run its update notice are removed, and only those.

The notice is gone from the engine: a logon script that still calls `tool update-notifier` is a command
that does nothing, started at every sign-in. Each file is recognised by what it contains; a file with
the same name that carries something else is the person's and stays.
"""
from __future__ import annotations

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
