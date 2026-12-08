"""A space's repository takes no push: its notes come from the vault server, with one way in for the owner.

The shipped provisioning script runs here against real git in a temporary folder. On Windows it runs in
the bash that ships with Git; without `flock`, a stand-in runs the command it is given.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "deploy" / "vault-mcp" / "provision-vault-repo.sh"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _bash() -> str:
    """Git's own bash on Windows: the `bash` on PATH there may be another system's launcher."""
    if os.name != "nt":
        return "bash"
    git = Path(shutil.which("git")).resolve()
    return str(next(root / "bin" / "bash.exe" for root in git.parents if (root / "bin" / "bash.exe").is_file()))


def _run(args: list[str], env: dict, *, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(args, env=env, check=check, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", creationflags=NO_WINDOW)


def _provisioned(tmp_path: Path, **extra: str) -> tuple[dict, Path, Path, Path]:
    tools = tmp_path / "bin"
    tools.mkdir()
    if shutil.which("flock") is None:
        (tools / "flock").write_text('#!/usr/bin/env bash\nshift\nexec "$@"\n', encoding="utf-8", newline="\n")
        (tools / "flock").chmod(0o755)
    bare, worktree, clone = tmp_path / "vault.git", tmp_path / "vault", tmp_path / "clone"
    env = {**os.environ, "PATH": f"{tools}{os.pathsep}{os.environ['PATH']}", "VAULT_BARE_DIR": bare.as_posix(),
           "VAULT_WORKTREE_DIR": worktree.as_posix(), **extra}
    _run([_bash(), SCRIPT.as_posix()], env)
    _run(["git", "init", "-q", "--initial-branch=main", str(clone)], env)
    (clone / "Note.md").write_bytes(b"x\n")
    for args in (["config", "user.email", "t@example.com"], ["config", "user.name", "t"], ["add", "-A"],
                 ["commit", "-q", "-m", "pushed"]):
        _run(["git", "-C", str(clone), *args], env)
    return env, bare, worktree, clone


def _push(env: dict, bare: Path, clone: Path) -> subprocess.CompletedProcess:
    return _run(["git", "-C", str(clone), "push", bare.as_posix(), "main"], env, check=False)


def test_a_push_into_a_space_is_refused_until_the_owner_opens_the_door(tmp_path):
    env, bare, worktree, clone = _provisioned(tmp_path, VAULT_SINGLE_DOOR="1")

    refused = _push(env, bare, clone)

    assert refused.returncode != 0 and "push refused" in refused.stderr
    assert not (worktree / "Note.md").exists()
    (bare / "nexgen-allow-push").write_bytes(b"")
    allowed = _push(env, bare, clone)
    assert allowed.returncode == 0, allowed.stderr
    assert (worktree / "Note.md").is_file()


def test_a_door_left_open_closes_by_itself(tmp_path):
    env, bare, _worktree, clone = _provisioned(tmp_path, VAULT_SINGLE_DOOR="1")
    flag = bare / "nexgen-allow-push"
    flag.write_bytes(b"")
    os.utime(flag, (1_700_000_000, 1_700_000_000))

    assert _push(env, bare, clone).returncode != 0


def test_a_private_vault_takes_pushes_as_it_always_did(tmp_path):
    env, bare, worktree, clone = _provisioned(tmp_path)

    done = _push(env, bare, clone)

    assert done.returncode == 0, done.stderr
    assert not (bare / "hooks" / "pre-receive").exists() and (worktree / "Note.md").is_file()


def _common(tmp_path: Path) -> tuple[dict, Path, Path, Path]:
    """The `common` repository with history, its door closed except for `03-INFRA/`."""
    env, bare, worktree, clone = _provisioned(tmp_path)
    assert _push(env, bare, clone).returncode == 0
    _run([_bash(), SCRIPT.as_posix()], {**env, "VAULT_SINGLE_DOOR": "1", "VAULT_DOOR_ALLOWS": "03-INFRA/"})
    return env, bare, worktree, clone


def _commit(env: dict, clone: Path, path: str, text: str = "y\n") -> None:
    target = clone / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))
    for args in (["add", "-A"], ["commit", "-q", "-m", path]):
        _run(["git", "-C", str(clone), *args], env)


def test_the_common_space_takes_a_push_of_infrastructure_files_alone(tmp_path):
    env, bare, worktree, clone = _common(tmp_path)
    _commit(env, clone, "03-INFRA/agent-universal-layer/mcp/spaces.yaml")
    _commit(env, clone, "03-INFRA/città.md")

    done = _push(env, bare, clone)

    assert done.returncode == 0, done.stderr
    assert (worktree / "03-INFRA" / "agent-universal-layer" / "mcp" / "spaces.yaml").is_file()


def test_a_push_that_also_carries_a_note_is_refused_and_says_how_to_align(tmp_path):
    env, bare, worktree, clone = _common(tmp_path)
    _commit(env, clone, "03-INFRA/manifest.yaml")
    _commit(env, clone, "01-PROJECTS/Plan.md")

    refused = _push(env, bare, clone)

    assert refused.returncode != 0 and "01-PROJECTS/Plan.md" in refused.stderr
    assert "first alignment" in refused.stderr and "nexgen vault push" in refused.stderr
    assert not (worktree / "03-INFRA").exists()


def test_a_note_added_and_taken_back_on_the_way_is_still_refused(tmp_path):
    env, bare, _worktree, clone = _common(tmp_path)
    _commit(env, clone, "Secret.md")
    _run(["git", "-C", str(clone), "rm", "-q", "Secret.md"], env)
    _commit(env, clone, "03-INFRA/manifest.yaml")

    assert _push(env, bare, clone).returncode != 0


def test_moving_a_note_into_the_infrastructure_folder_is_refused(tmp_path):
    env, bare, _worktree, clone = _common(tmp_path)
    (clone / "03-INFRA").mkdir()
    _run(["git", "-C", str(clone), "mv", "Note.md", "03-INFRA/Note.md"], env)
    _run(["git", "-C", str(clone), "commit", "-q", "-m", "moved"], env)

    refused = _push(env, bare, clone)

    assert refused.returncode != 0 and "Note.md" in refused.stderr


def test_a_rewrite_or_another_branch_is_refused_even_with_infrastructure_files_only(tmp_path):
    env, bare, _worktree, clone = _common(tmp_path)
    _commit(env, clone, "03-INFRA/a.md")
    assert _push(env, bare, clone).returncode == 0
    _run(["git", "-C", str(clone), "commit", "-q", "--amend", "-m", "rewritten"], env)

    forced = _run(["git", "-C", str(clone), "push", "--force", bare.as_posix(), "main"], env, check=False)
    other = _run(["git", "-C", str(clone), "push", bare.as_posix(), "main:other"], env, check=False)

    assert forced.returncode != 0 and other.returncode != 0
