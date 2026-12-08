"""Which of Orca's workers and chats are over, so that what they left listed keeps nothing.

One job: read the rows of `worker-list --full` and the `agents` of `worktree ps`, and say
where a worker still holds a terminal and whether a listed chat is a finished worker's.
Pure judgement: no command runs here. Every field that is missing or unknown keeps.

A finished worker's chat stays listed as `done`. So does a chat that is only waiting for
the next message, so `done` alone proves nothing. It is over only when all of this holds:
its session is a worker's (`resource.endpointIncarnation`), every dispatch of that session
is settled and released, Orca holds no process for it, and nothing happened in it after
the last release.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from nexgen_core.i18n import t

FINAL_STATES = ("succeeded", "failed", "stopped")
#: How `resource.endpointIncarnation` names the chat session a worker ran in.
CHAT_SESSION = "structured:"
#: `releaseCompletedAt` is written to the second, the chat's own times to the millisecond.
CLOCK_SLACK_MS = 1000


@dataclass(frozen=True)
class Workers:
    """`holding`: workspace ids with a worker's terminal. `released`: finished chat session -> when (ms)."""

    holding: set[str]
    released: dict[str, float]


def workspace_of(row: dict) -> str:
    return str(((row.get("projection") or {}).get("workspace") or {}).get("id") or "")


def _millis(stamp: object) -> float | None:
    """Orca's `2026-12-08 02:00:17`, which is UTC, as milliseconds."""
    try:
        moment = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:  # nexgen: allow reason="a time that cannot be read proves nothing, so the chat keeps"
        return None
    return (moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp() * 1000


def _handed_on(row: dict, claimed: set[str]) -> bool:
    """An earlier dispatch whose terminal a later one of the same worker took over: that one answers for it."""
    projection = row.get("projection") or {}
    return (row.get("terminalState") is None and row.get("workerState") in FINAL_STATES
            and (projection.get("resource") or {}).get("state") == "transferred"
            and (projection.get("liveness") or {}).get("verdict") == "exited"
            and row.get("dispatchId") in claimed)


def judge_workers(rows: list[dict]) -> tuple[set[str], dict[str, float]]:
    """(workspace ids still held, released chat sessions) from every row of `worker-list --full`."""
    claimed = {earlier for row in rows for earlier in (row.get("resource") or {}).get("priorOwnerDispatchIds") or []}
    holding: set[str] = set()
    released: dict[str, float] = {}
    unsettled: set[str] = set()
    for row in rows:
        is_released = row.get("terminalState") == "released"
        if not is_released and not _handed_on(row, claimed):
            holding.add(workspace_of(row))
        resource = row.get("resource") or {}
        incarnation = str(resource.get("endpointIncarnation") or "")
        if not incarnation.startswith(CHAT_SESSION):
            continue
        session = incarnation.removeprefix(CHAT_SESSION)
        when = _millis(resource.get("releaseCompletedAt"))
        if is_released and row.get("workerState") in FINAL_STATES and when is not None:
            released[session] = max(released.get(session, 0), when)
        else:
            unsettled.add(session)
    return holding, {session: when for session, when in released.items() if session not in unsettled}


def chat_reason(agent: object, released: dict[str, float]) -> str:
    """Why this entry of a workspace's `agents` keeps it, or an empty string for a finished worker's chat."""
    open_in_it = t("an agent is open in it")
    if not isinstance(agent, dict):
        return open_in_it
    main = agent.get("mainAgent") or {}
    if agent.get("state") != "done" or main.get("state", "done") != "done":
        return open_in_it
    # Orca still holds its process, or something it started: somebody can be typing in it right now.
    if agent.get("hasLivePty") or agent.get("structuredHostOwned") or agent.get("children") \
            or agent.get("subagentObservation") == "live":
        return open_in_it
    when = released.get(str(agent.get("orcaSessionId") or ""))
    times = [agent.get("updatedAt"), agent.get("stateStartedAt")]
    if when is None or not all(isinstance(stamp, (int, float)) for stamp in times):
        return open_in_it
    if max(times) > when + CLOCK_SLACK_MS:
        return t("somebody used a finished worker's chat after Orca released it")
    return ""
