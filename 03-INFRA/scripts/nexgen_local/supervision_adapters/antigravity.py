"""agy (Antigravity) as an adapter: a scout and an executor with find_session.

One job: build the two command lines agy really has (`--mode plan --prompt` for a
read-only round, `--prompt-interactive` for a tab), locate the unit's
conversation in agy's local SQLite store in read-only mode, and declare the rest
absent. A session is attached only when uniquely matched by copy folder or brief.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from pathlib import Path

from nexgen_core.paths import resolve_home

from .. import supervision_mcp as mcp_plan
from .. import supervision_processes as processes
from ..supervision_costs import SessionFacts
from . import base

SESSION_WAIT_S = 30.0
POLL_S = 2.0
CREATED_SLACK_MS = 5000

#: The ids `agy models` lists (CLI 0.3.4), and the one place a family the routing
#: tiers name becomes an id the command accepts. A tier writes `gemini-3.8-flash`,
#: `agy` carries `gemini-3.8-flash-high` and `gpt-oss-120b-medium`: handing the family
#: to `--model` lets the CLI decide, and the journal then cannot say what really ran.
#: A release newer than this list still runs, because an id nobody carries travels as
#: given; a new catalogue entry only widens the tuple.
AGY_CATALOGUE = (
    "gemini-3.8-flash-high", "gemini-3.8-flash-medium", "gemini-3.8-flash-low",
    "claude-sonnet-4-6", "claude-opus-4-6-thinking", "gpt-oss-120b-medium",
)


def model_id(model: str) -> str:
    """The catalogue id `agy --model` accepts for this request, or the request itself.

    An id the catalogue carries is kept as it is. A family resolves to the catalogue
    entries that start with `<family>-`, highest effort first, because that is the
    default the owner's tiers expect; a request the catalogue does not carry is passed
    through untouched rather than rewritten into a guess.
    """
    tag = (model or "").strip()
    if not tag or tag in AGY_CATALOGUE:
        return tag
    variants = [entry for entry in AGY_CATALOGUE if entry.startswith(f"{tag}-")]
    if not variants:
        return tag
    for effort in ("-high", "-medium", "-low"):
        for entry in variants:
            if entry.endswith(effort):
                return entry
    return variants[0]


def profile_home(folder: Path) -> Path:
    """The user profile a unit's agy runs in: beside the copy, in the task folder, never in it."""
    return mcp_plan.plan_path(folder, "agy").with_suffix("")


def global_mcp_servers() -> dict[str, dict]:
    """The owner's agy servers (`~/.gemini/config/mcp_config.json`), or none when unreadable."""
    path = resolve_home() / ".gemini" / "config" / "mcp_config.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # nexgen: allow reason="un manifest assente o illeggibile non dichiara server"
        return {}
    servers = data.get("mcpServers") if isinstance(data, dict) else None
    return {str(k): v for k, v in (servers or {}).items() if isinstance(v, dict)}


def _conversations_dir(folder: Path | None = None) -> Path:
    if folder is not None:
        own = profile_home(Path(folder)) / ".gemini" / "antigravity-cli" / "conversations"
        if own.parent.parent.is_dir():
            return own
    custom = os.environ.get("ANTIGRAVITY_HOME")
    if custom:
        p = Path(custom)
        if (p / "conversations").is_dir():
            return p / "conversations"
        return p
    return resolve_home() / ".gemini" / "antigravity-cli" / "conversations"


def _search_terms(folder: Path) -> tuple[bytes, ...]:
    terms = [folder.name, folder.as_posix(), str(folder)]
    if folder.name.startswith("23-unita-"):
        unit = folder.name[len("23-unita-"):]
        terms.extend([f"20-brief-{unit}.md", f"20-brief-{unit}", f"brief-{unit}"])
    return tuple(t.encode("utf-8") for t in terms if t)


def _matches_agy_db(path: Path, terms: tuple[bytes, ...]) -> bool:
    try:
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        try:
            for term in terms:
                try:
                    cur = con.execute("SELECT 1 FROM steps WHERE instr(step_payload, ?) LIMIT 1", (term,))
                    if cur.fetchone():
                        return True
                except sqlite3.Error:  # nexgen: allow reason="step_payload column missing or read failure"
                    pass
        finally:
            con.close()
    except Exception:  # nexgen: allow reason="fallback to file byte scan on lock or non-sqlite error"
        pass
    for f in (path, path.with_name(path.name + "-wal")):
        if f.is_file():
            try:
                raw = f.read_bytes()
                if any(term in raw for term in terms):
                    return True
            except Exception:  # nexgen: allow reason="unreadable wal or locked file ignored"
                pass
    return False


class AntigravityAdapter(base.Adapter):
    """Antigravity's CLI (`agy`), a full scout and an interactive executor."""

    name = "agy"
    label = "agy (Antigravity)"
    executable = "agy"
    session_id_pattern = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
    session_id_description = "UUID come 'a544d85d-f5b3-4741-bbe2-8044c85b348f'"
    capabilities = base.Capabilities(
        open_tab=True, headless=True, find_session=True, send_turn=True, live_state=True, cost=False,
        tokens=False, write_permissions=False, resume=True, scout=True,
        dispose_location=False, session_model=False, last_turn=False, mcp=True,
        deny_push="solo pushurl bloccata della copia (agy non ha un profilo di progetto)",
        limits=(
            "i server MCP si limitano solo con un profilo utente per unità (USERPROFILE): le "
            "conversazioni dell'unità stanno lì, accanto alla copia, e non nell'agy del proprietario"
        ),
    )

    def prepare_mcp(self, task_id: str, folder: Path,
                    mcp: list[str] | tuple[str, ...] | None = None) -> None:
        """Give the unit a user profile of its own whose MCP manifest lists only its servers.

        agy reads its manifest (`~/.gemini/config/mcp_config.json`) from the user's
        home (`USERPROFILE` on Windows, `HOME` on Linux). Assigned lazy servers mount
        `lazy-mcp` with `LAZY_MCP_ONLY`; on Linux `~/.gitconfig` is copied into the
        profile when present so git keeps the owner's configuration under `HOME`.
        """
        home = profile_home(folder)
        assignment = mcp_plan.resolve_assignment(
            mcp, global_mcp_servers(), self.name, self.label,
        )
        chosen = dict(assignment.direct)
        if assignment.lazy and assignment.gateway_entry is not None:
            chosen[assignment.gateway_name] = mcp_plan.with_lazy_only(
                assignment.gateway_entry, assignment.lazy,
            )
        mcp_plan.refuse_literal_secrets(chosen, self.label)
        manifest = home / ".gemini" / "config" / "mcp_config.json"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({"mcpServers": chosen}, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        settings = resolve_home() / ".gemini" / "antigravity-cli" / "settings.json"
        if settings.is_file():
            target = home / ".gemini" / "antigravity-cli" / "settings.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(settings.read_bytes())
        if os.name != "nt":
            gitconfig = resolve_home() / ".gitconfig"
            if gitconfig.is_file():
                (home / ".gitconfig").write_bytes(gitconfig.read_bytes())
        mcp_plan.secure(manifest)

    def mcp_env(self, folder: Path) -> dict[str, str]:
        """Profile home override for agy (`USERPROFILE` on Windows, `HOME` on POSIX)."""
        home = profile_home(folder)
        if not (home / ".gemini" / "config" / "mcp_config.json").is_file():
            raise mcp_plan.McpAssignmentError(mcp_plan.MISSING_PLAN_MESSAGE)
        return {"USERPROFILE": str(home)} if os.name == "nt" else {"HOME": str(home)}

    def tab_argv(self, executable: str, folder: Path, prompt: str, *, session: str = "",
                 model: str = "") -> list[str]:
        """A visible executor tab: edits allowed, the prompt as a pointer, never skip-permissions.

        `agy --model <id>` is the only way this CLI chooses a model, so a model the
        owner named for this run travels on the tab itself, resolved to a catalogue id
        first: the tiers name a family, and `agy` accepts an entry of its own catalogue.
        """
        argv = [executable, "--mode", "accept-edits"]
        target = model_id(model)
        if target:
            argv.extend(["--model", target])
        if session:
            argv.extend(["--conversation", session])
        argv.extend(["--prompt-interactive", prompt])
        return argv

    def headless_argv(self, executable: str, folder: Path, prompt: str, *, session: str = "",
                      model: str = "") -> list[str]:
        """`agy --mode accept-edits [--model <id>] --print <pointer>`: the first conversation, no tab.

        `--print` takes the prompt as its own value, so the pointer comes last and
        right after it: anything between them is read as the prompt (agy says so
        and exits 2). The conversation lands in agy's store, where `find_session`
        reads it back by the copy's folder.
        """
        return self._print_argv(executable, prompt, model=model)

    def send_argv(self, executable: str, session: str, prompt: str, *, model: str = "") -> list[str]:
        """`agy --mode accept-edits --conversation <id> --print <pointer>`: one more turn, no tab."""
        return self._print_argv(executable, prompt, model=model, session=session)

    def measure(self, session: str):
        """Whether a turn of this conversation is still running; agy reports no money here.

        The process table is the only live signal: an `agy` whose command line
        carries the conversation id is a turn in progress, and sending another one
        into it would race the first.
        """
        running = self.running(session)
        now = int(time.time() * 1000)
        return SessionFacts(
            outcome="working" if running else "idle", updated_ms=now,
            idle_ms=None if running else now,
            cost_note="agy non riporta il costo per conversazione",
        )

    def running(self, session: str) -> bool:
        """Whether an `agy` process on this machine is working in this conversation."""
        try:
            table = processes.rows()
        except processes.ProcessError:  # nexgen: allow reason="una tabella illeggibile non prova che il turno lavori"
            return False
        return any(
            session in str(row.get("command_line") or "")
            and Path(str(row.get("name") or "")).name.lower().startswith("agy")
            for row in table
        )

    def _print_argv(self, executable: str, prompt: str, *, model: str = "", session: str = "") -> list[str]:
        """The print-mode command line both turns share, the prompt last as `--print`'s value."""
        argv = [executable, "--mode", "accept-edits"]
        target = model_id(model)
        if target:
            argv.extend(["--model", target])
        if session:
            argv.extend(["--conversation", session])
        argv.extend(["--print", prompt])
        return argv

    def resume_argv(self, executable: str, session: str, folder: Path, prompt: str = "") -> list[str]:
        """`agy --conversation <id> --prompt-interactive <pointer>`: the one resume agy has."""
        return self.tab_argv(executable, folder, prompt, session=session)

    def scout_argv(self, executable: str, prompt: str) -> list[str]:
        """The read-only round the engine already used: `--mode plan --prompt <pointer>`."""
        return [executable, "--mode", "plan", "--prompt", prompt]

    def find_session(
        self, folder: Path, since_ms: int, *, executable: str = "", expected: str = "",
        wait_s: float = SESSION_WAIT_S, poll_s: float = POLL_S, clock=None, sleep=None,
    ) -> base.SessionRef | None:
        """Find the agy conversation SQLite database matching copy folder or brief.

        A unit with its own profile keeps its conversations there; one started
        before profiles existed is still read from the owner's store.
        """
        conv_dir = _conversations_dir(folder)
        if not conv_dir.is_dir():
            return None
        now, pause = clock or time.monotonic, sleep or time.sleep
        deadline = now() + wait_s
        terms = _search_terms(folder)
        while True:
            candidates: list[Path] = []
            for db_file in conv_dir.glob("*.db"):
                if expected and db_file.stem != expected:
                    continue
                try:
                    st = db_file.stat()
                    mtime_ms = int(st.st_mtime * 1000)
                except OSError:  # nexgen: allow reason="file disappeared between glob and stat"
                    continue
                if since_ms and mtime_ms < since_ms - CREATED_SLACK_MS:
                    continue
                if _matches_agy_db(db_file, terms):
                    candidates.append(db_file)
            if len(candidates) > 1:
                ids = ", ".join(c.stem for c in candidates)
                raise base.AdapterError(
                    f"conversazione di agy ambigua per {folder.name}: trovate {len(candidates)} corrispondenze ({ids})"
                )
            if len(candidates) == 1:
                match = candidates[0]
                mtime_ms = int(match.stat().st_mtime * 1000)
                return base.SessionRef(
                    id=match.stem, folder=str(folder), title=match.stem,
                    created_ms=mtime_ms,
                )
            if now() >= deadline:
                return None
            pause(poll_s)
