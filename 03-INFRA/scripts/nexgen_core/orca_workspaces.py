"""This computer's Orca workspaces and who is still inside each, read with Orca's public commands.

nexgen: one-job reason="read Orca's workspaces, open agents, terminals and workers, and refuse to answer from a partial list"
One job: answer which workspaces exist here and which of them somebody still uses,
and run the one removal command. Everything here fails closed: a command that does
not answer, or a list Orca says it cut short, raises `OrcaSilent`, because an
unread worker or terminal must never look like an empty workspace.

Every call names `--environment local`: a paired server chosen by the environment
variables must not be listed here and then judged by this computer's files.
"""
from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass

from nexgen_core.i18n import t
from nexgen_core.orca_finished import Workers, chat_reason, judge_workers
from nexgen_core.processes import no_window_kwargs

READ_TIMEOUT_SECONDS = 30
REMOVE_TIMEOUT_SECONDS = 180  #: Orca stops the workspace's terminals, then deletes its folder
LIST_LIMIT = "10000"
WORKER_PAGE = "100"


class OrcaSilent(Exception):
    """Orca did not give a complete answer, so nothing can be called unused."""


def key(worktree_id: str) -> str:
    """A workspace id as one comparable text: Windows spells the same path two ways."""
    text = worktree_id.replace("\\", "/").rstrip("/")
    return text.casefold() if os.name == "nt" else text


def _call(binary: str, *args: str, timeout: int = READ_TIMEOUT_SECONDS) -> tuple[bool, dict, str]:
    """One Orca command: (it succeeded, its `result` object, what it said when it did not)."""
    try:
        done = subprocess.run([binary, *args, "--environment", "local", "--json"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
                              check=False, **no_window_kwargs())
    except (OSError, subprocess.SubprocessError) as exc:
        return False, {}, str(exc)
    try:
        data = json.loads(done.stdout or "")
    except ValueError:  # nexgen: allow reason="a reply that is not JSON is shown as the text it was"
        return False, {}, " ".join(f"{done.stdout} {done.stderr}".split())[:200]
    if not isinstance(data, dict):
        return False, {}, str(data)[:200]
    result = data.get("result") if isinstance(data.get("result"), dict) else {}
    if done.returncode == 0 and data.get("ok") is not False:
        return True, result, ""
    error = data.get("error")
    said = error.get("message") if isinstance(error, dict) else error
    return False, result, " ".join(str(said or done.stderr).split())[:200]


def _rows(binary: str, field: str, *args: str) -> tuple[list[dict], dict]:
    """The rows under `field`, whole, with the rest of the reply."""
    ok, result, said = _call(binary, *args)
    rows = result.get(field)
    if not ok or not isinstance(rows, list):
        raise OrcaSilent(t("'orca {command}' did not answer: {said}", command=" ".join(args[:2]), said=said))
    if result.get("truncated"):
        raise OrcaSilent(t("'orca {command}' returned only part of its list.", command=" ".join(args[:2])))
    return [row for row in rows if isinstance(row, dict)], result


def _next_cursor(reply: dict, command: tuple[str, ...]) -> object:
    """Where the next page is: beside the rows, or under `page` in the `--full` view."""
    page = reply.get("page") if isinstance(reply.get("page"), dict) else {}
    cursor = reply.get("nextCursor") or page.get("nextCursor")
    if page.get("hasMore") and not cursor:
        raise OrcaSilent(t("'orca {command}' returned only part of its list.", command=" ".join(command)))
    return cursor


def _paged(binary: str, field: str, *args: str) -> tuple[list[dict], dict]:
    """Every page of a cursor list, with the first page's reply."""
    rows, first = _rows(binary, field, *args)
    cursor, seen = _next_cursor(first, args[:2]), set()
    while cursor:
        if cursor in seen:
            raise OrcaSilent(t("'orca {command}' returned only part of its list.", command=" ".join(args[:2])))
        seen.add(cursor)
        more, page = _rows(binary, field, *args, "--cursor", str(cursor))
        rows += more
        cursor = _next_cursor(page, args[:2])
    return rows, first


def workspaces(binary: str) -> list[dict]:
    """Every workspace Orca knows here, each with the agents it sees open in it (`worktree ps`)."""
    return _rows(binary, "worktrees", "worktree", "ps", "--limit", LIST_LIMIT)[0]


def terminals(binary: str) -> list[dict]:
    return _rows(binary, "terminals", "terminal", "list", "--limit", LIST_LIMIT)[0]


def project_setups(binary: str) -> list[dict]:
    """Where each project is set up, as Orca registers it (`project setups`)."""
    return _rows(binary, "setups", "project", "setups")[0]


def close_terminal(binary: str, handle: str) -> tuple[bool, str]:
    ok, _result, said = _call(binary, "terminal", "close", "--terminal", handle)
    return ok, said


def open_workers(binary: str) -> Workers:
    """Where a worker still has its terminal, and which workers' chats are over.

    Called from a coordinator's own terminal, Orca lists only that Run's workers and
    says so in `scope`: then every Run is asked in turn.
    """
    command = ("orchestration", "worker-list", "--full", "--limit", WORKER_PAGE)
    rows, first = _paged(binary, "workers", *command)
    scope = first.get("scope")
    if not isinstance(scope, dict) or scope.get("source") != "all":
        runs, _ = _paged(binary, "runs", "orchestration", "run-list", "--limit", WORKER_PAGE)
        for run in runs:
            rows += _paged(binary, "workers", *command, "--run", str(run.get("id")))[0]
    if any(not isinstance(row.get("projection"), dict) for row in rows):
        raise OrcaSilent(t("'orca {command}' answered in a form this version cannot read.", command=" ".join(command[:2])))
    holding, released = judge_workers(rows)
    return Workers({key(workspace) for workspace in holding}, released)


@dataclass(frozen=True)
class Occupancy:
    """Who is inside the workspaces right now."""

    workers: Workers
    agents: set[str]
    shells: dict[str, int]

    def reason(self, row: dict) -> str:
        """Why somebody is still in this workspace, or an empty string."""
        here = key(str(row.get("worktreeId", "")))
        if here in self.workers.holding:
            return t("a worker still has its terminal open in it")
        if here in self.agents:
            return t("an agent is open in it")
        for agent in row.get("agents") or []:
            why = chat_reason(agent, self.workers.released)
            if why:
                return why
        if row.get("isActive"):
            return t("it is the workspace open in Orca right now")
        if row.get("unverifiableTerminalCount"):
            return t("Orca cannot say what one of its terminals is running")
        return ""


def occupancy(binary: str, workers: Workers) -> Occupancy:
    """The agents and plain shells per workspace, beside the workers already read."""
    agents: set[str] = set()
    shells: dict[str, int] = {}
    for terminal in terminals(binary):
        here = key(str(terminal.get("worktreeId", "")))
        if terminal.get("agentIdentity") or terminal.get("agent"):
            agents.add(here)
        else:
            shells[here] = shells.get(here, 0) + 1
    return Occupancy(workers, agents, shells)


def remove(binary: str, worktree_id: str) -> tuple[bool, str]:
    """`orca worktree rm` for one workspace: never forced, and its branch stays."""
    ok, _result, said = _call(binary, "worktree", "rm", "--worktree", f"id:{worktree_id}",
                              timeout=REMOVE_TIMEOUT_SECONDS)
    return ok, said
