"""The helper processes an agent left behind when its session ended, and their closing.

nexgen: one-job reason="say which known helpers nobody's session owns any more, and close them"
One job. A process is an orphan only when all of this holds: its command line is one of the
known helpers, it has run for more than ten minutes, and climbing its parents through shells,
launchers and other helpers reaches nobody: a parent that is gone, or on Linux one of the
processes that only adopt (init, the user's systemd, Orca's launchers). An agent CLI, Orca or
any other living program on the way keeps it. Whatever cannot be read keeps it too.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

from nexgen_core import clean_keep, process_table
from nexgen_core.process_table import Entry
from nexgen_core.processes import no_window_kwargs

MIN_AGE_SECONDS = 600
GENTLE_SECONDS = 5.0

#: The closed list: what the engine and the CLIs start beside a session.
HELPERS = re.compile(
    r"mcp-http-bridge\.mjs|lazy-mcp(\.py)?\b|vault-library-mcp|"
    r"nexgen[-_]local(\.exe|\.cmd|\.cli)?[\"']? +drive-mcp|"
    r"@playwright[/\\]mcp|\bplaywright-mcp\b|@modelcontextprotocol[/\\]server-|\bmcp-server-[a-z0-9-]+|"
    r"\b(firecrawl-mcp|n8n-mcp)\b", re.IGNORECASE)
#: Only these programs can be running a helper: an editor with the file open is not one.
RUNNERS = re.compile(r"^(node|nodejs|npm|npx|uv|uvx|bun|deno|py|python[\d.]*|pythonw|sh|dash|bash|cmd|"
                     r"nexgen-local|mcp-server-[a-z0-9-]+|(playwright|firecrawl|n8n)-mcp|vault-library-mcp)$")
BROWSERS = re.compile(r"^(chrome|chromium(-browser)?|msedge|chrome-headless-shell|headless_shell|brave|firefox)$")
#: A headless browser counts only when something drives it, as an agent's tools do.
DRIVEN = re.compile(r"--remote-debugging-(pipe|port)|playwright|puppeteer", re.IGNORECASE)
#: Shells and launchers: the climb goes through them.
PASSING = re.compile(r"^(cmd|sh|dash|bash|env|npm|npx|uv|uvx|conhost|timeout|setsid|nohup)$")
LAUNCHER_SCRIPT = re.compile(r"(npm|npx)-cli\.js")
AGENTS = frozenset({"claude", "codex", "opencode", "opencode2", "agy", "antigravity", "gemini", "grok", "openclaw",
                    "dsh", "cursor-agent", "copilot", "pi", "omp", "aider", "goose", "qwen", "kimi", "devin",
                    "codebuddy", "amp"})
AGENT_SCRIPT = re.compile(r"claude-code|@openai[/\\]codex|gemini-cli|opencode-ai|openclaw[/\\]|@github[/\\]copilot")
#: Linux processes that take in other people's children (`comm` keeps 15 characters).
ADOPTERS = frozenset({"systemd", "init", "orca-agents", "orca-provider-e", "orca-provider-exec"})
#: Never listed, whatever else matches: the local model servers.
NEVER = re.compile(r"llama[-_]server|\bollama\b|\bvllm\b|lm[-_ ]?studio|\bstrata\b|\bunsloth\b|opencode[\"']? +serve"
                   # shared by everything on the computer: ending a signing agent can raise a password window
                   r"|(?:^|[/\\])(?:gpg-agent|keyboxd|scdaemon|dirmngr|ssh-agent|adb|dockerd|containerd|com\.docker[.\w]*"
                   r"|docker desktop)(?:\.exe)?(?=[\"' ]|$)|nexgen[-_ ]local(?:\.\w+)?[\"']? +gate\b|gate_filter\.py",
                   re.IGNORECASE)


#: A command line can carry a key, and what is printed reaches a chat.
#: Addresses are left out whole, host included: an internal one must not be shown either.
ADDRESS = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s]+|\blocalhost(?::\d+)?\b|(?<![\w.@])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\w.])"
                     r"|\b(?:[a-z0-9-]+\.)+[a-z]{2,}:\d+\b|\[[0-9a-f:]+\](?::\d+)?", re.IGNORECASE)
NAMED_SECRET = re.compile(r"((?:token|key|secret|password|authorization|bearer|header)[\w-]*(?:[=:]\s*|\s+))[^\s]+",
                          re.IGNORECASE)
OPAQUE = re.compile(r"(?<![\w])(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{24,}(?![\w])")


def shown(line: str) -> str:
    """The command line as `--json` may carry it: no address and no key-like value."""
    line = ADDRESS.sub("...", line)
    return OPAQUE.sub("...", NAMED_SECRET.sub(r"\1...", line))[:200]


@dataclass
class Orphan:
    pid: int
    name: str
    command: str
    minutes: int
    created: float
    verdict: str = "orphan"  #: `orphan`, then `closed`, `forced` or `still running`
    kind: str = "server"  #: `bridge`, `server` or `browser`
    server: str = ""  #: the configured MCP server, when the command line says which
    words: tuple[str, ...] = ()  #: the raw command line, to find that name; never shown

    def to_dict(self) -> dict:
        return {key: value for key, value in asdict(self).items() if key not in ("created", "words")}


def _program(text: str) -> str:
    name = re.split(r"[/\\]", text)[-1].lower()
    return re.sub(r"\.(exe|cmd|bat|js|mjs|sh)$", "", name)


def _names(entry: Entry) -> set[str]:
    return {_program(word) for word in (entry.name, entry.argv[0] if entry.argv else "") if word}


def _line(entry: Entry) -> str:
    return " ".join(entry.argv)


def _is_browser(entry: Entry) -> bool:
    return any(BROWSERS.match(name) for name in _names(entry))


def _is_orca(entry: Entry) -> bool:
    return any(name.startswith("orca") for name in _names(entry)) and not _names(entry) & ADOPTERS


def is_helper(entry: Entry) -> bool:
    line = _line(entry)
    if not line or NEVER.search(line) or _is_orca(entry):
        return False
    if _is_browser(entry):
        # Chrome writes its whole command line as one word on Linux, so the line is searched, not the words.
        return "--headless" in line and bool(DRIVEN.search(line))
    return any(RUNNERS.match(name) for name in _names(entry)) and bool(HELPERS.search(line))


def _kind(entry: Entry) -> str:
    """What sort of helper this is: an MCP bridge, an MCP server or a headless browser."""
    if _is_browser(entry):
        return "browser"
    return "bridge" if "mcp-http-bridge" in _line(entry) else "server"


def _owns_a_session(entry: Entry) -> bool:
    """An agent CLI or Orca: whoever is under it is somebody's helper still."""
    if _names(entry) & ADOPTERS:
        return False
    if _names(entry) & AGENTS or _is_orca(entry):
        return True
    words = entry.argv[1:3]  # a CLI run by node or a shell is named by its script
    return any(_program(w) in AGENTS and ("/" in w or "\\" in w) for w in words) \
        or bool(AGENT_SCRIPT.search(" ".join(entry.argv[:3])))


def _passes(entry: Entry) -> bool:
    return bool(any(PASSING.match(name) for name in _names(entry)) or is_helper(entry)
                or LAUNCHER_SCRIPT.search(_line(entry)))


def parent_gone(child: Entry, parent: Entry | None, windows: bool) -> bool:
    """Whether who started `child` is over. `parent` is the process now wearing its parent number."""
    if windows:
        if parent is None:
            return True
        if parent.created is None or child.created is None:
            return False
        return parent.created > child.created  # the number was given again to a younger process
    if child.ppid <= 1:
        return True
    return parent is not None and bool(_names(parent) & ADOPTERS or parent.name in ADOPTERS)


def _abandoned(entry: Entry, by_pid: dict[int, Entry], windows: bool) -> bool:
    child, seen = entry, {entry.pid}
    while True:
        parent = by_pid.get(child.ppid)
        if parent_gone(child, parent, windows):
            return True
        if parent is None or (windows and (parent.created is None or child.created is None)):
            return False
        if parent.pid in seen or _owns_a_session(parent) or not parent.argv or not _passes(parent):
            return False
        seen.add(parent.pid)
        child = parent


def _unit_of_its_own(entry: Entry) -> bool:
    """A systemd service's process is the service manager's business, not a leftover."""
    return entry.unit.endswith(".service") and not entry.unit.startswith(("user@", "orca"))


def spared(child: Entry, keep: tuple[str, ...]) -> bool:
    """A browser with a window, Orca, a model server and kept entries are never ended with their parent."""
    line = _line(child)
    headed = _is_browser(child) and "--headless" not in line and "--type=" not in line
    return headed or _is_orca(child) or bool(NEVER.search(line)) or clean_keep.covers(keep, line)


def tree(top: Entry, entries: list[Entry], keep: tuple[str, ...] = (),
         spare: Callable[[Entry, tuple[str, ...]], bool] = spared) -> list[Entry]:
    """`top` and everything it started, without what `spare` leaves running (and its own)."""
    found, waiting = [top], [top]
    while waiting:
        parent = waiting.pop()
        for child in entries:
            if child.ppid != parent.pid or child in found:
                continue
            if child.created is not None and parent.created is not None and child.created < parent.created:
                continue  # an older process only wears a reused parent number
            if spare(child, keep):
                continue
            found.append(child)
            waiting.append(child)
    return found


def find(entries: list[Entry], keep: tuple[str, ...] = (), *, now: float | None = None,
         windows: bool | None = None, own_pid: int | None = None) -> list[Orphan]:
    """The orphaned helpers, one per tree: closing the top one closes what it started."""
    now = time.time() if now is None else now
    windows = os.name == "nt" if windows is None else windows
    by_pid = {e.pid: e for e in entries}
    ours, at = set(), os.getpid() if own_pid is None else own_pid
    while at in by_pid and at not in ours:
        ours.add(at)
        at = by_pid[at].ppid
    found = {}
    for entry in entries:
        if (not entry.mine or entry.pid in ours or entry.created is None or now - entry.created < MIN_AGE_SECONDS
                or not is_helper(entry) or _unit_of_its_own(entry) or clean_keep.covers(keep, _line(entry))
                or not _abandoned(entry, by_pid, windows)):
            continue
        found[entry.pid] = Orphan(entry.pid, _program(entry.name) or "?", shown(_line(entry)),
                                  int((now - entry.created) // 60), entry.created,
                                  kind=_kind(entry), words=entry.argv)
    inside = {child.pid for top in found for child in tree(by_pid[top], entries, keep)[1:]}
    return [orphan for pid, orphan in sorted(found.items()) if pid not in inside]


def signal_process(pid: int, force: bool) -> None:
    """Ask one process to end, or end it. A process already gone is not an error."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill.exe", "/PID", str(pid), *(["/F"] if force else [])], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False,
                           **no_window_kwargs())
        else:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):  # nexgen: allow reason="what is still running is reported afterwards"
        pass


def close(orphans: list[Orphan], keep: tuple[str, ...] = (), *,
          processes: Callable[[], list[Entry]] | None = None,
          send: Callable[[int, bool], None] | None = None, wait: float = GENTLE_SECONDS) -> None:
    """Close each orphan's tree: gently first, by force after a few seconds. Sets each verdict."""
    processes, send = processes or process_table.running, send or signal_process
    entries = processes()  # read again: a number may have been given to another process since the listing
    by_pid = {e.pid: e for e in entries}
    trees = {}
    for orphan in orphans:
        top = by_pid.get(orphan.pid)
        if top is None or top.created != orphan.created:
            orphan.verdict = "closed"
            continue
        trees[orphan.pid] = {(e.pid, e.created) for e in tree(top, entries, keep)}
    everyone = set().union(*trees.values())

    def ask(force: bool) -> set[int]:
        """Signal what is still running, wait, and return what is left after the wait."""
        left = {pid for pid, _ in everyone & {(e.pid, e.created) for e in processes()}}
        for pid in sorted(left):
            send(pid, force)
        deadline = time.monotonic() + wait
        while left:
            left = {pid for pid, _ in everyone & {(e.pid, e.created) for e in processes()}}
            if time.monotonic() >= deadline:
                break
            time.sleep(0.2 if left else 0)
        return left

    stubborn = ask(False)
    remaining = ask(True) if stubborn else set()
    for orphan in orphans:
        if orphan.pid in trees:
            pids = {pid for pid, _ in trees[orphan.pid]}
            orphan.verdict = "still running" if pids & remaining else "forced" if pids & stubborn else "closed"
