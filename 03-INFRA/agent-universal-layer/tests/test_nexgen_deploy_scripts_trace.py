"""bootstrap-vps.sh and backup-restore.sh run against fake programs: the commands they issue stay the same.

The scripts run inside a temporary copy of the deploy folder, used as root and as home, with a PATH that holds
only recording stand-ins (docker, git, openssl, sudo, ufw, sshd, id, find, date, curl, tailscale, apt-get,
systemctl, chown) plus plain links to the coreutils the scripts need for their own plumbing. Every call is
written to a log as `name [arg] [arg]`; the log, the exit code, the output and the resulting .env are compared
with the files in deploy_traces/, saved from the scripts as they were before they were split into parts.

To save the traces again after an intended change: NEXGEN_RECORD_TRACES=1 pytest <this file>.
NEXGEN_RUN_SHELL_TESTS=1 runs it on a Windows machine that has Git Bash; the CI Linux job always runs it.
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
TRACES = Path(__file__).resolve().parent / "deploy_traces"
BASH = shutil.which("bash")

RECORD = 'printf "%s" "NAME"; for a in "$@"; do printf " [%s]" "$a"; done; echo; } >> "$FAKE_LOG"'
BODIES = {
    "docker": 'case "$1" in\n  ps) printf "%s" "${FAKE_RUNNING:-}" ;;\n'
              '  run) if [[ "$*" == *"tar czf"* ]]; then\n'
              '         all="$*"; name="${all#*tar czf /backup/}"; name="${name%% *}"; : > "$BACKUP_DIR/$name"\n       fi ;;\nesac',
    "openssl": 'printf "%s\\n" abababababababababababababababababababababababababababababababab',
    "id": 'case "$1" in -u) echo "${FAKE_UID:-1000}" ;; -g) echo 1000 ;; esac',
    "find": 'echo "$1/stale-file"',
    "date": 'echo 20260101T000000Z',
    "git": 'if [ "$1" = init ]; then d="${*: -1}"; mkdir -p "$d/hooks"; : > "$d/HEAD"; fi\n'
           '[ "$1" != "--git-dir=$VAULT_BARE_DIR" ] || [ -n "${FAKE_GIT_HAS_BRANCH:-}" ] || exit 1',
}
FAKES = ["docker", "git", "openssl", "sudo", "ufw", "sshd", "id", "find", "date", "curl", "tailscale",
         "apt-get", "systemctl", "chown", "flock"]
PLUMBING = ["dirname", "basename", "cat", "chmod", "grep", "tail", "cut", "awk", "mktemp", "mv", "ls", "mkdir",
            "tr", "rm", "env", "sed", "head", "sort", "touch", "bash", "sh", "stat", "readlink", "uname"]


def _fake(bin_dir: Path, name: str) -> None:
    body = BODIES.get(name, "true")
    script = f"#!/usr/bin/env bash\n{{ {RECORD.replace('NAME', name)}\n{body}\nexit 0\n"
    path = bin_dir / name
    path.write_text(script.replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def _sandbox(tmp_path: Path, without: tuple[str, ...] = ()) -> tuple[dict, Path, Path]:
    root = tmp_path / "root"
    shutil.copytree(DEPLOY, root, ignore=shutil.ignore_patterns("__pycache__", ".env", "backups", "spaces"))
    bin_dir, tools = tmp_path / "bin", tmp_path / "tools"
    bin_dir.mkdir()
    tools.mkdir()
    for name in FAKES:
        if name not in without:
            _fake(bin_dir, name)
    for name in PLUMBING:
        real = shutil.which(name)
        if real and os.name != "nt":
            (tools / name).symlink_to(real)
    path = f"{bin_dir}{os.pathsep}{tools}" if os.name != "nt" else f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
    home = tmp_path / "home"
    home.mkdir()
    log = tmp_path / "calls.log"
    log.write_text("", encoding="utf-8")
    env = {
        "PATH": path, "HOME": home.as_posix(), "FAKE_LOG": log.as_posix(), "BACKUP_DIR": (tmp_path / "backups").as_posix(),
        "VAULT_BARE_DIR": (tmp_path / "vault.git").as_posix(), "VAULT_WORKTREE_DIR": (tmp_path / "vault").as_posix(),
        "SSH_CONNECTION": "10.0.0.1 5555 10.0.0.2 22", "LC_ALL": "C",
    }
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")
        scratch = tmp_path / "shell-tmp"
        scratch.mkdir()
        env["TMPDIR"] = f"/{tmp_path.drive[0].lower()}{scratch.as_posix()[2:]}"
    return env, root, tmp_path


def _normalise(text: str, tmp_path: Path) -> str:
    forms = {str(tmp_path), tmp_path.as_posix()}
    drive = tmp_path.drive
    if drive:
        forms.add("/" + drive[0].lower() + tmp_path.as_posix()[2:])
    for form in sorted(forms, key=len, reverse=True):
        text = text.replace(form, "<TMP>")
    return text.replace("\r\n", "\n")


def _trace(script: str, args: list[str], tmp_path: Path, *, extra_env=None, stdin="",
           without: tuple[str, ...] = (), prepare=None) -> str:
    env, root, _ = _sandbox(tmp_path, without)
    env.update(extra_env or {})
    if os.name == "nt":
        posix_tmp = f"/{tmp_path.drive[0].lower()}{tmp_path.as_posix()[2:]}"
        env["TMPDIR"] = posix_tmp
        bash_env = tmp_path / "bash-env.sh"
        bash_env.write_text(f'export PATH="{posix_tmp}/bin:$PATH"\n', encoding="utf-8")
        env["BASH_ENV"] = f"{posix_tmp}/bash-env.sh"
    if prepare:
        prepare(root, tmp_path)
    done = subprocess.run([BASH, (root / script).as_posix(), *args], env=env, input=stdin.encode(), cwd=tmp_path,
                          capture_output=True, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    stdout, stderr = done.stdout.decode("utf-8"), done.stderr.decode("utf-8")
    calls = (tmp_path / "calls.log").read_text(encoding="utf-8")
    dotenv = "(no .env)" + chr(10)
    if (root / ".env").is_file():  # only the settings: the template's comments may change freely
        lines = (root / ".env").read_text(encoding="utf-8").splitlines()
        dotenv = "".join(f"{line}" + chr(10) for line in lines if line.strip() and not line.startswith("#"))
    text = (f"exit: {done.returncode}\n--- calls\n{calls}--- stdout\n{stdout}--- stderr\n{stderr}"
            f"--- .env\n{dotenv}")
    return _normalise(text, tmp_path)


def _check(name: str, text: str) -> None:
    target = TRACES / f"{name}.txt"
    if os.environ.get("NEXGEN_RECORD_TRACES"):
        target.write_text(text, encoding="utf-8", newline="\n")
    assert text == target.read_text(encoding="utf-8").replace("\r\n", "\n")


def _dotenv(root: Path, _tmp: Path) -> None:
    # The shipped template, as a person copies it; an existing secret must stay as it is.
    text = (root / ".env.example").read_text(encoding="utf-8")
    text = text.replace("\nVAULT_LIBRARY_TOKEN=\n", "\nVAULT_LIBRARY_TOKEN=keep\n")
    (root / ".env").write_text(text, encoding="utf-8", newline="\n")


def _fresh_copy(root: Path, _tmp: Path) -> None:
    # What a new customer does first: copy the template and change nothing.
    shutil.copyfile(root / ".env.example", root / ".env")


def _dotenv_with_uid(root: Path, tmp: Path) -> None:
    # The template has no VAULT_MCP_UID/GID line and the script's grep for it fails under `set -e` (recorded in
    # bootstrap-no-ufw as it is today); the lines are added here so the later part of the script is traced.
    _dotenv(root, tmp)
    with (root / ".env").open("a", encoding="utf-8", newline="\n") as handle:
        handle.write("VAULT_MCP_UID=\nVAULT_MCP_GID=\n")


def _dotenv_with_spaces(root: Path, tmp: Path) -> None:
    # A server whose vault-mcp is deployed per memory space: the single instance must not be started.
    _dotenv_with_uid(root, tmp)
    for name, port in (("administration", 8788), ("common", 8787)):
        folder = root / "spaces" / name
        folder.mkdir(parents=True)
        (folder / "docker-compose.yml").write_text("services: {}\n", encoding="utf-8")
        (folder / "instance.env").write_text(f"VAULT_MCP_PORT={port}\n", encoding="utf-8", newline="\n")


def _old_archives(root: Path, tmp: Path) -> None:
    backups = tmp / "backups"
    backups.mkdir()
    for index in range(4):
        archive = backups / f"n8n-data_2025010{index}T000000Z.tar.gz"
        archive.write_bytes(b"x")
        os.utime(archive, (1_700_000_000 + index * 100, 1_700_000_000 + index * 100))


def _archive(_root: Path, tmp: Path) -> None:
    (tmp / "n8n-data_x.tar.gz").write_bytes(b"x")


BOOT, BACKUP = "bootstrap-vps.sh", "backup-restore.sh"
SCENARIOS = {
    "bootstrap-user": dict(script=BOOT, prepare=_dotenv_with_uid),
    "bootstrap-root-no-vault": dict(script=BOOT, prepare=_dotenv,
                                    extra_env={"FAKE_UID": "0", "VAULT_MCP_ENABLED": "0"}),
    "bootstrap-no-ufw": dict(script=BOOT, prepare=_dotenv, without=("ufw",), extra_env={"FAKE_GIT_HAS_BRANCH": "1"}),
    "bootstrap-no-env": dict(script=BOOT),
    "bootstrap-spaces": dict(script=BOOT, prepare=_dotenv_with_spaces),
    "bootstrap-fresh-template": dict(script=BOOT, prepare=_fresh_copy),
    "backup-all": dict(script=BACKUP, args=["backup", "all"], prepare=_old_archives,
                       extra_env={"FAKE_RUNNING": "abc123\n", "RETENTION_COUNT": "2"}),
    "backup-hot": dict(script=BACKUP, args=["backup", "n8n"],
                       extra_env={"FAKE_RUNNING": "abc123\n", "BACKUP_HOT": "1"}),
    "restore": dict(script=BACKUP, args=["restore", "<TMP>/n8n-data_x.tar.gz", "n8n-data"], stdin="yes\n",
                    prepare=_archive),
    "rollback": dict(script=BACKUP, args=["rollback", "n8n", "N8N_IMAGE", "n8nio/n8n:2.29.9"]),
    "backup-usage": dict(script=BACKUP, args=["--help"]),
    "backup-unknown": dict(script=BACKUP, args=["bogus"]),
}


@pytest.mark.parametrize("name", sorted(SCENARIOS))
def test_the_commands_a_script_issues_stay_the_same(name, tmp_path):
    if BASH is None or (os.name == "nt" and not os.environ.get("NEXGEN_RUN_SHELL_TESTS")):
        pytest.skip("needs bash (Linux CI, or Git Bash with NEXGEN_RUN_SHELL_TESTS=1)")
    scenario = dict(SCENARIOS[name])
    scenario["args"] = [a.replace("<TMP>", tmp_path.as_posix()) for a in scenario.get("args", [])]
    script = scenario.pop("script")
    args = scenario.pop("args")
    text = _trace(script, args, tmp_path, **scenario)
    if name == "bootstrap-fresh-template":
        assert text.startswith("exit: 0\n"), text[:600]
        assert "docker [compose] [-f] [n8n/docker-compose.yml]" not in text
    _check(name, text)
