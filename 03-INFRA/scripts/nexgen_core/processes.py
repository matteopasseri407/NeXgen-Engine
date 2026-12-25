"""Launch adapters and bounded cleanup for subprocess trees owned by us."""
from __future__ import annotations

import contextlib
import os
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Iterator


#: PowerShell reads all of these as a single quote, not just the ASCII apostrophe.
_POWERSHELL_QUOTES = "'\u2018\u2019\u201a\u201b"

#: The batch-file suffixes, which is what npm's shims are.
BATCH_SUFFIXES = (".cmd", ".bat")

#: npm's own shims, and the JavaScript entry each wraps, relative to the shim.
#: `npx` lives in the Node installation (`C:\Program Files\nodejs\npx.cmd`), and the
#: npm tree beside it holds the script the shim would have run.
NPM_SHIM_ENTRIES = {
    "npm": "node_modules/npm/bin/npm-cli.js",
    "npx": "node_modules/npm/bin/npx-cli.js",
}


class ShimEntryError(RuntimeError):
    """An npm shim whose Node entry is not beside it: there is nothing left to start."""


@contextlib.contextmanager
def probe_environment(prefix: str = "nexgen-probe-") -> Iterator[dict[str, str]]:
    """An environment in which an interrogated CLI writes nothing into the real home.

    A CLI asked only for its version or its flags still opens its log and state
    directories on start-up, and on a clean machine that append made a second
    install look like a rewrite. The config directory is redirected too, so a
    config the binary cannot parse cannot change the answer about the binary.
    """
    with tempfile.TemporaryDirectory(prefix=prefix) as scratch:
        env = dict(os.environ)
        for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA",
                    "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
            env[key] = scratch
        yield env


def powershell_literal(text: str) -> str:
    """`text` as a PowerShell single-quoted string, safe to splice into a script.

    Doubling only the ASCII apostrophe let a typographic one end the string early: an Italian
    "l\u2019aggiornamento" in a notification body broke the script, and with text from outside
    (a commit subject, a path) that is injection, not just a lost toast.
    """
    return "'" + "".join(ch * 2 if ch in _POWERSHELL_QUOTES else ch for ch in text) + "'"


def launcher_path(target: Path, folder: Path) -> str:
    """`target` as a `.cmd` in `folder` must write it: from the launcher's own place, never through the person's.

    cmd.exe reads a launcher in its own code page, so `C:\\Users\\Nicolò` written in it was another path.
    """
    try:
        return "%~dp0" + os.path.relpath(target, folder)
    except ValueError:  # nexgen: allow reason="another drive: there is no relative way, the next lines find one"
        pass
    if not str(target).isascii():  # cmd.exe expands a variable itself, so the characters are never read from the file
        for name in ("AGENT_STATE_DIR", "XDG_STATE_HOME", "USERPROFILE"):
            if (base := os.environ.get(name)) and Path(target).is_relative_to(base):
                return f"%{name}%{os.sep}{Path(target).relative_to(base)}"
    return str(target)


def vbs_literal(text: str) -> str:
    """`text` for the inside of a VBScript "..." string, in ASCII only.

    Windows Script Host reads a file without a byte-order mark in the Windows code page: a UTF-8 accent became two
    other letters and the path did not exist.
    """
    units = text.encode("utf-16-le")
    codes = (int.from_bytes(units[i:i + 2], "little") for i in range(0, len(units), 2))
    return "".join('""' if c == 34 else chr(c) if c < 128 else f'" & ChrW({c}) & "' for c in codes)


def is_store_python(interpreter: str) -> bool:
    """Whether this interpreter is the Microsoft Store's, directly or as the base of a venv.

    Windows keeps those under a `WindowsApps` folder and can close all their processes at once.
    A venv's own python.exe is elsewhere, so its `pyvenv.cfg` is read for the Python it stands on.
    """
    paths = [interpreter]
    config = Path(interpreter).parent.parent / "pyvenv.cfg"
    if config.is_file():
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines()
        paths += [line.partition("=")[2] for line in lines if line.partition("=")[0].strip() == "home"]
    return any("windowsapps" in path.strip().lower().replace("\\", "/").split("/") for path in paths)


def split_command_line(command: str) -> list[str]:
    """A typed command line as argv for this platform.

    shlex in POSIX mode eats the backslashes of a Windows path (`C:\\tools` becomes
    `C: ools`), and the command then fails over a path that does not exist. The
    non-POSIX mode keeps them, but leaves the quotes inside the tokens, where
    subprocess would escape them again: one matching outer pair is peeled off.
    """
    argv = shlex.split(command, posix=os.name != "nt")
    if os.name != "nt":
        return argv
    return [
        token[1:-1] if len(token) >= 2 and token[0] == token[-1] and token[0] in "\"'" else token
        for token in argv
    ]


def shim_node_argv(executable: str, relative_entry: str, argv: list[str],
                   which: Callable[[str], "str | None"] | None = None) -> list[str] | None:
    """`node <entry beside the shim>` plus `argv`, or None when that cannot start.

    One job: turn a Windows batch shim into the program node runs. A `.cmd` is
    started by `cmd.exe`, which splits an unquoted path at its spaces (`npx` under
    `Program Files` died as `"C:\\Program" is not recognized`) and re-reads `&`,
    `|`, `^` and `%` inside any argument. npm puts the JavaScript it wraps beside
    the shim, and node runs that with an argument list. None means "not startable
    here": the caller decides whether that is a lost alert or a refused launch.

    `which` defaults to the module's own lookup at call time, so a caller that
    replaces `shutil.which` is the one that is asked.
    """
    shim = Path(executable)
    if shim.suffix.lower() not in BATCH_SUFFIXES:
        return None
    entry = shim.parent / relative_entry
    node = (which or shutil.which)("node")
    if not entry.is_file() or not node:
        return None
    return [node, str(entry), *argv]


def windows_command_argv(argv: list[str]) -> list[str]:
    """Resolve npm command shims to node and their entry, and start other batch files through cmd.exe.

    `npx` and `npm` are the two the engine launches itself, and their shims sit in
    the Node installation, under `Program Files`: a path with a space in it, which
    `cmd.exe` cannot be handed. They therefore never take the interpreter road. A
    batch file npm did not write has no entry to run, and keeps `cmd.exe`.
    """
    if os.name != "nt" or not argv:
        return list(argv)
    executable = shutil.which(argv[0])
    if not executable:
        return list(argv)
    if executable.casefold().endswith(BATCH_SUFFIXES):
        entry = NPM_SHIM_ENTRIES.get(Path(executable).stem.casefold())
        if entry is not None:
            launched = shim_node_argv(executable, entry, list(argv[1:]))
            if launched is None:
                expected = Path(executable).parent / entry
                raise ShimEntryError(
                    f"{executable} is an npm shim that cannot be started: either {expected} is not "
                    "beside it, or node is not on PATH. The engine runs npm shims through node, never "
                    "through cmd.exe, because a path under Program Files breaks at its space there")
            return launched
        return ["cmd.exe", "/d", "/s", "/c", executable, *argv[1:]]
    # Anything else starts by name as well as by path: keeping the caller's
    # own argv means what a caller sees is what it asked for.
    return list(argv)


def _has_console() -> bool:
    """Whether this Windows process is on a console its children would simply inherit.

    A console without a window counts: `GetConsoleWindow` answers 0 there, and a child given
    `CREATE_NO_WINDOW` gets a console of its own, so output it was meant to inherit is lost.
    """
    import ctypes

    windll = getattr(ctypes, "windll", None)  # absent off Windows, where only a test says "nt"
    return windll is not None and bool(windll.kernel32.GetConsoleCP())


#: Set to "0" to keep heavy work at normal priority.
LOW_PRIORITY_VAR = "NEXGEN_LOW_PRIORITY"
_BELOW_NORMAL, _IDLE = 0x00004000, 0x00000040
_POSIX_NICENESS = 10


def lower_priority(pid: int = 0) -> bool:
    """Put this process, or `pid`, below normal priority, so heavy work leaves the computer usable.

    Children inherit it: Windows hands a below-normal class down to what a process starts,
    POSIX hands down the niceness. Skipped in CI and when `NEXGEN_LOW_PRIORITY=0`. False
    when nothing was changed on purpose or the system refused; it is never an error.
    """
    switch = os.environ.get(LOW_PRIORITY_VAR, "").strip()
    if switch == "0" or (not switch and os.environ.get("CI")):
        return False
    try:
        if os.name != "nt":
            if pid:
                os.setpriority(os.PRIO_PROCESS, pid, max(_POSIX_NICENESS, os.getpriority(os.PRIO_PROCESS, pid)))
            else:
                os.nice(max(0, _POSIX_NICENESS - os.nice(0)))  # relative: a nested run must not sink further
            return True
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32")  # type: ignore[attr-defined]
        kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        kernel32.GetPriorityClass.argtypes = [wintypes.HANDLE]
        kernel32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        # query limited and set information; our own handle needs neither opening nor closing
        process = kernel32.OpenProcess(0x1200, False, pid) if pid else kernel32.GetCurrentProcess()
        if kernel32.GetPriorityClass(process) == _IDLE:
            return False  # already lower than what is asked for
        done = bool(kernel32.SetPriorityClass(process, _BELOW_NORMAL))
        if pid:
            kernel32.CloseHandle(process)
        return done
    except (OSError, AttributeError):  # nexgen: allow reason="a system that refuses leaves the work at normal priority"
        return False


def no_window_kwargs() -> dict[str, Any]:
    """Popen/run kwargs for every process the engine starts: no console window, ever.

    Windows opens a window only for a console child whose parent has no console
    (desktop CLIs, MCP gateways, a process started with no window). A child of a
    process that has one joins it, so nothing is added there: a command typed in
    a terminal keeps its output, its prompts and Ctrl+C. No-op on POSIX.
    """
    if os.name != "nt" or _has_console():
        return {}
    kwargs: dict[str, Any] = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    try:
        info = subprocess.STARTUPINFO()  # type: ignore[attr-defined]
        info.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 0x00000001)
        kwargs["startupinfo"] = info
    except (AttributeError, OSError):
        pass
    return kwargs


def detached_kwargs(windows: bool | None = None) -> dict[str, Any]:
    """Popen kwargs for what stays running after the command that started it: apart from the terminal, never visible.

    On Windows it gets a console of its own that is never shown, which what it starts inherits. With no console at
    all (`DETACHED_PROCESS`) each console program below it opens a visible one, the real Python behind a venv's
    `python.exe` included. The new group keeps Ctrl+C in the terminal away from it.
    """
    if not (os.name == "nt" if windows is None else windows):
        return {"start_new_session": True}
    kwargs = no_window_kwargs()  # empty when this process has a console: the new one is asked for all the same
    kwargs["creationflags"] = kwargs.get("creationflags", 0x08000000) | 0x00000200  # NO_WINDOW | NEW_PROCESS_GROUP
    return kwargs


def force_stop_process_tree(
    proc: subprocess.Popen, *, process_group: int | None = None, timeout: float = 5.0,
) -> bool:
    """Kill owned descendants and reap the launcher within one cleanup budget.

    Only pass a POSIX group created by this caller with start_new_session.
    A parent can have exited while its children still own inherited pipes.
    Windows taskkill /T handles npm shims as well as direct executables.
    """
    # POSIX without a group has nothing left to signal; on Windows the
    # launcher can return while its children (npm shims, workers) stay
    # alive, so the tree kill below must still run.
    if os.name == "posix" and process_group is None and proc.poll() is not None:
        return True
    deadline = time.monotonic() + max(0.0, timeout)
    tree_killed = False
    if os.name == "posix" and process_group is not None:
        try:
            os.killpg(process_group, signal.SIGKILL)
            tree_killed = True
        except OSError:
            pass
    elif os.name == "nt" and getattr(proc, "pid", None) is not None:
        remaining = deadline - time.monotonic()
        if remaining > 0:
            try:
                result = subprocess.run(
                    ["taskkill.exe", "/PID", str(proc.pid), "/T", "/F"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=min(3.0, remaining), check=False,
                    **no_window_kwargs(),
                )
                tree_killed = result.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                pass
    if not tree_killed:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=max(0.0, deadline - time.monotonic()))
    except TypeError:  # compatibility with lightweight test doubles
        proc.wait()
    except (OSError, subprocess.TimeoutExpired):
        return False
    return True
