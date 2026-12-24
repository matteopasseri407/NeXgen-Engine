"""Read each Windows process's program, working directory, command line, parent and start time.

One job: hand `folder_users` and `process_table` the raw rows. Windows has no public call for another
process's working directory, so it is read from the process's own parameter block,
the way psutil does it, with ctypes. Only query and read rights are asked for.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes

_QUERY_AND_READ, _QUERY_LIMITED = 0x0410, 0x1000
_BASIC_INFORMATION, _WOW64_INFORMATION = 0, 26
#: Pointer size, then where the parameter block is in the PEB, and the folder and command in that block.
_LAYOUT_64 = (8, 0x20, 0x38, 0x70)
_LAYOUT_32 = (4, 0x10, 0x24, 0x40)
#: By pointer size: where the environment block and its length are in the parameter block.
_ENVIRONMENT = {8: (0x80, 0x3F0), 4: (0x48, 0x290)}


def _libraries():
    """kernel32, ntdll and shell32 with the signatures this module uses."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    ntdll = ctypes.WinDLL("ntdll")  # type: ignore[attr-defined]
    shell32 = ctypes.WinDLL("shell32")  # type: ignore[attr-defined]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    kernel32.ReadProcessMemory.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
    ntdll.NtQueryInformationProcess.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG, ctypes.c_void_p]
    shell32.CommandLineToArgvW.restype = ctypes.POINTER(wintypes.LPWSTR)
    shell32.CommandLineToArgvW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
    return kernel32, ntdll, shell32


def _read(kernel32, handle, address: int, size: int) -> bytes:
    """`size` bytes of the other process, or nothing when they cannot be read."""
    buffer = ctypes.create_string_buffer(size)
    if not address or not kernel32.ReadProcessMemory(handle, address, buffer, size, None):
        return b""
    return buffer.raw


def _number(kernel32, handle, address: int, size: int) -> int:
    return int.from_bytes(_read(kernel32, handle, address, size), "little")


def _text(kernel32, handle, address: int, pointer: int) -> str:
    """A UNICODE_STRING: its length, then its buffer one pointer further."""
    length = _number(kernel32, handle, address, 2)
    if not length:
        return ""
    return _read(kernel32, handle, _number(kernel32, handle, address + pointer, pointer), length).decode(
        "utf-16-le", "replace")


def _parameters(kernel32, ntdll, handle) -> tuple[tuple[int, int, int, int], int]:
    """The layout and the address of the process's parameter block; 0 when it cannot be found."""
    wow = ctypes.c_size_t()  # not zero for a 32-bit process, whose blocks are laid out differently
    status = ntdll.NtQueryInformationProcess(handle, _WOW64_INFORMATION, ctypes.byref(wow), ctypes.sizeof(wow), None)
    if status == 0 and wow.value:
        layout, peb = _LAYOUT_32, wow.value
    else:
        basic = (ctypes.c_size_t * 6)()
        if ntdll.NtQueryInformationProcess(handle, _BASIC_INFORMATION, ctypes.byref(basic), ctypes.sizeof(basic), None):
            return _LAYOUT_64, 0
        layout, peb = _LAYOUT_64, basic[1]
    return layout, _number(kernel32, handle, peb + layout[1], layout[0])


def environment(pid: int) -> list[str] | None:
    """The `NAME=value` words of a process's environment, or None when they cannot be read."""
    kernel32, ntdll, _shell32 = _libraries()
    handle = kernel32.OpenProcess(_QUERY_AND_READ, False, pid)
    if not handle:
        return None
    try:
        layout, parameters = _parameters(kernel32, ntdll, handle)
        if not parameters:
            return None
        at_block, at_size = _ENVIRONMENT[layout[0]]
        size = min(_number(kernel32, handle, parameters + at_size, layout[0]), 1 << 20)
        block = _read(kernel32, handle, _number(kernel32, handle, parameters + at_block, layout[0]), size)
    finally:
        kernel32.CloseHandle(handle)
    return block.decode("utf-16-le", "replace").split("\0") if block else None


def _folder_and_command(kernel32, ntdll, handle) -> tuple[str, str]:
    """The working directory and command line from the process's parameter block."""
    (pointer, _, at_folder, at_command), parameters = _parameters(kernel32, ntdll, handle)
    if not parameters:
        return "", ""
    return (_text(kernel32, handle, parameters + at_folder, pointer),
            _text(kernel32, handle, parameters + at_command, pointer))


def _split(kernel32, shell32, command: str) -> list[str]:
    """A command line as Windows itself splits it."""
    count = ctypes.c_int()
    words = shell32.CommandLineToArgvW(command, ctypes.byref(count)) if command else None
    if not words:
        return []
    try:
        return [words[i] for i in range(count.value)]
    finally:
        kernel32.LocalFree(words)


def _row(libraries, pid: int) -> tuple[int, str, str, list[str]] | None:
    """(pid, program, working directory, argv), or None for a process that cannot be opened."""
    kernel32, ntdll, shell32 = libraries
    # query and read memory; failing that, the limited right still gives the program's path
    handle = kernel32.OpenProcess(_QUERY_AND_READ, False, pid) or kernel32.OpenProcess(_QUERY_LIMITED, False, pid)
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(buffer))
        exe = buffer.value if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)) else ""
        cwd, command = _folder_and_command(kernel32, ntdll, handle)
    finally:
        kernel32.CloseHandle(handle)
    return pid, exe, cwd, _split(kernel32, shell32, command)


def _every_id(kernel32) -> list[int]:
    if ctypes.sizeof(ctypes.c_void_p) != 8:
        raise OSError("a 32-bit Python cannot read another process's folder")
    ids = (wintypes.DWORD * 65536)()
    used = wintypes.DWORD()
    if not kernel32.K32EnumProcesses(ids, ctypes.sizeof(ids), ctypes.byref(used)):
        raise OSError(f"Windows error {ctypes.get_last_error()}")
    return list(ids[:used.value // ctypes.sizeof(wintypes.DWORD)])


def rows() -> list[tuple[int, str, str, list[str]]]:
    """Every process this user may open. OSError when they cannot be listed at all."""
    libraries = _libraries()
    return [row for pid in _every_id(libraries[0]) if (row := _row(libraries, pid)) is not None]


def _parent_and_start(libraries, pid: int) -> tuple[int, float | None]:
    """(parent pid, start time in seconds since 1970); (0, None) for a process that cannot be opened."""
    kernel32, ntdll, _shell32 = libraries
    handle = kernel32.OpenProcess(_QUERY_LIMITED, False, pid)
    if not handle:
        return 0, None
    try:
        basic = (ctypes.c_size_t * 6)()
        refused = ntdll.NtQueryInformationProcess(
            handle, _BASIC_INFORMATION, ctypes.byref(basic), ctypes.sizeof(basic), None)
        times = [wintypes.FILETIME() for _ in range(4)]
        if refused or not kernel32.GetProcessTimes(handle, *(ctypes.byref(one) for one in times)):
            return 0, None
    finally:
        kernel32.CloseHandle(handle)
    ticks = (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime  # 100 ns since 1601
    return basic[5], ticks / 1e7 - (369 * 365 + 89) * 86400  # 1601 to 1970 in seconds


def cpu_seconds(pids: list[int]) -> dict[int, float]:
    """Processor time each process has used so far; one that cannot be asked is left out."""
    kernel32, found = _libraries()[0], {}
    for pid in pids:
        handle = kernel32.OpenProcess(_QUERY_LIMITED, False, pid)
        if not handle:
            continue
        try:
            times = [wintypes.FILETIME() for _ in range(4)]
            if kernel32.GetProcessTimes(handle, *(ctypes.byref(one) for one in times)):
                found[pid] = sum((one.dwHighDateTime << 32) | one.dwLowDateTime for one in times[2:]) / 1e7
        finally:
            kernel32.CloseHandle(handle)
    return found


def connected() -> set[int]:
    """The processes with an established TCP connection, IPv4 or IPv6. OSError when not listable."""
    iphlpapi = ctypes.WinDLL("iphlpapi")  # type: ignore[attr-defined]
    found = set()
    # (address family, bytes per row, offset of the state, offset of the owner)
    for family, width, state_at, pid_at in ((2, 24, 0, 20), (23, 56, 48, 52)):
        size = wintypes.DWORD(0)
        for _attempt in range(5):  # the table may grow between asking its size and reading it
            buffer = ctypes.create_string_buffer(size.value or 4)
            code = iphlpapi.GetExtendedTcpTable(buffer, ctypes.byref(size), False, family, 5, 0)  # OWNER_PID_ALL
            if code != 122:  # ERROR_INSUFFICIENT_BUFFER
                break
        if code:
            raise OSError(f"Windows error {code} reading the TCP table")
        raw = buffer.raw
        for index in range(int.from_bytes(raw[:4], "little")):
            row = raw[4 + index * width:4 + (index + 1) * width]
            if int.from_bytes(row[state_at:state_at + 4], "little") == 5:  # ESTABLISHED
                found.add(int.from_bytes(row[pid_at:pid_at + 4], "little"))
    return found


def table() -> list[tuple[int, int, str, list[str], float | None]]:
    """(pid, parent, program, argv, start) of every process, also the ones that cannot be read."""
    libraries = _libraries()
    found = []
    for pid in _every_id(libraries[0]):
        row = _row(libraries, pid)
        parent, created = _parent_and_start(libraries, pid)
        found.append((pid, parent, row[1] if row else "", row[3] if row else [], created))
    return found
