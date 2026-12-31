"""Command line: check, gate, audit, report, smoke, init, ci."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import gates
from .config import Config, ConfigError, load, load_gate
from .health import report, run_smoke
from .leaks import check_leaks
from .gitutil import STAGED, Change, GitError, files_at, fork_point, git, parents, repo_root, resolve_base
from .shellgate import check_shell
from .sizes import split_queue
from .scaffold import init_project
from .violations import CODE_EXT, SHELL_EXT

from nexgen_core.processes import no_window_kwargs


def _staged_base(root: Path) -> str:
    """HEAD, or the empty tree before the first commit."""
    has_head = git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).strip()
    return "HEAD" if has_head else resolve_base(root)


def _engine_repo_refusal(root: Path) -> int:
    """Refuses `init` and the pre-push gate inside the engine's own repository.

    The discipline workflow is a product feature in a person's projects, and it stays open
    there. In the engine's own tree its hooks and gates are the publisher's, so they run only
    on a machine registered as maintainer: everyone else gets one message naming the check.
    """
    from ..maintainer import engine_repo_refusal

    message = engine_repo_refusal(root)
    if not message:
        return 0
    print(message, file=sys.stderr)
    return 1


def _scope(args: argparse.Namespace) -> tuple[Path, Config, str, str | None]:
    root = repo_root(Path.cwd())
    if args.staged:
        base, head = _staged_base(root), STAGED
    else:
        base, head = resolve_base(root, args.base), args.head
    return root, load_gate(root, base, head), base, head


def cmd_check(args: argparse.Namespace, per_commit: bool = False, leaked: list | None = None) -> int:
    root, cfg, base, head = _scope(args)
    out = gates.run(root, cfg, base, head, per_commit, leaked=leaked,
                    all_errors=getattr(args, "all_errors", False))
    print(gates.render(out))
    return 0 if out.ok else 1


def cmd_gate(args: argparse.Namespace) -> int:
    root = repo_root(Path.cwd())
    if (refused := _engine_repo_refusal(root)):
        return refused
    # A quick check like the others: it takes seconds, and while it is red no proof starts.
    leaked = [] if args.staged else check_leaks(root, resolve_base(root, args.base), args.head or "HEAD")
    return cmd_check(args, per_commit=True, leaked=leaked)


def cmd_audit(args: argparse.Namespace) -> int:
    """The split queue and the shell debt at HEAD, listed: an audit never refuses anything."""
    root = repo_root(Path.cwd())
    cfg = load(root, "HEAD")
    changes = [Change(p, "A", None, text) for p, text in files_at(root, "HEAD", CODE_EXT + SHELL_EXT).items()]
    found = split_queue(changes, cfg) + check_shell(changes, cfg)
    print("\n".join(f"DEBT {v}" for v in found) or "No debt found.")
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    print(report(repo_root(Path.cwd())))
    return 0


def cmd_smoke(args: argparse.Namespace) -> int:
    return run_smoke(repo_root(Path.cwd()))


def cmd_init(args: argparse.Namespace) -> int:
    root = repo_root(Path.cwd())
    if (refused := _engine_repo_refusal(root)):
        return refused
    lines, protected = init_project(root, args.smoke)
    print("\n".join(lines))
    return 0 if protected else 1


def cmd_ci(args: argparse.Namespace) -> int:
    """What the CI job runs: picks base, head and strictness from the event, so the YAML holds no logic."""
    root = repo_root(Path.cwd())
    pull_request = args.event == "pull_request"
    # A pull request is judged on its own branch tip, not on GitHub's synthetic merge commit.
    head = "HEAD^2" if pull_request and len(parents(root, "HEAD")) > 1 else "HEAD"
    base_ref = f"origin/{args.base_ref}" if pull_request else "origin/main"
    usable_before = not pull_request and args.before.strip("0") and _object_exists(root, args.before)
    pushed_before = args.before if usable_before else None
    base = pushed_before or fork_point(root, base_ref, head) or resolve_base(root)
    release = (pull_request and args.head_ref == "developer" and args.base_ref == "main") or \
        (not pull_request and args.head_ref == "main")
    out = gates.run(root, load_gate(root, base, head), base, head, per_commit=not release, release=release)
    print(gates.render(out))
    return 0 if out.ok else 1


def _object_exists(root: Path, sha: str) -> bool:
    return subprocess.run(["git", "-C", str(root), "cat-file", "-e", f"{sha}^{{commit}}"], capture_output=True, **no_window_kwargs()).returncode == 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="discipline")
    sub = parser.add_subparsers(dest="command", required=True)

    def scoped(name: str, func, help_: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_)
        p.add_argument("--base", help="compare against this revision (default: fork point)")
        p.add_argument("--head", help="compare this revision (default: working tree)")
        p.add_argument("--staged", action="store_true", help="check the index against HEAD")
        p.set_defaults(func=func)
        return p

    scoped("check", cmd_check, "shell/PowerShell gate, test integrity and the size alarm")
    gate = scoped("gate", cmd_gate, "check plus the per-commit proofs, which start only when the quick checks pass")
    gate.add_argument("--all-errors", action="store_true", help="run the proofs too when a quick check is already red")
    sub.add_parser("audit", help="list the split queue and the shell debt across the repo").set_defaults(func=cmd_audit)
    sub.add_parser("report", help="plain-Italian health report").set_defaults(func=cmd_report)
    sub.add_parser("smoke", help="run the project's real-flow command").set_defaults(func=cmd_smoke)
    init = sub.add_parser("init", help="set up this project: config, decision log, git hooks")
    init.add_argument("--smoke", default="", help="the command that proves the program really works")
    init.set_defaults(func=cmd_init)
    ci = sub.add_parser("ci", help="CI entry point")
    for flag in ("event", "before", "base-ref", "head-ref"):
        ci.add_argument(f"--{flag}", default="")
    ci.set_defaults(func=cmd_ci)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (GitError, ConfigError) as err:
        print(f"discipline: {err}", file=sys.stderr)
        return 1
