"""Windows process operations for the pinned local inference runtime."""

from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from functools import lru_cache
from pathlib import Path

_QUERY = 0x1000  # PROCESS_QUERY_LIMITED_INFORMATION
_TERMINATE = 0x0001
_SYNCHRONIZE = 0x00100000
_STILL_ACTIVE = 259
_INVALID_PARAMETER = 87  # OpenProcess reports this for a nonexistent PID.


@lru_cache(maxsize=1)
def _kernel():
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    kernel.GetProcessTimes.argtypes = (
        wintypes.HANDLE, ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME), ctypes.POINTER(wintypes.FILETIME),
    )
    kernel.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD),
    )
    kernel.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    kernel.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel.WaitForSingleObject.restype = wintypes.DWORD
    return kernel


def process_alive(pid: int) -> bool:
    """Treat an unreadable process as a potential live lease owner."""
    kernel = _kernel()
    handle = kernel.OpenProcess(_QUERY, False, pid)
    if not handle:
        return ctypes.get_last_error() != _INVALID_PARAMETER
    try:
        code = wintypes.DWORD()
        return not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == _STILL_ACTIVE
    finally:
        kernel.CloseHandle(handle)


def process_started_at(pid: int) -> int | None:
    """Windows process creation token (FILETIME ticks), or None when unreadable."""
    if pid <= 0:
        return None
    kernel = _kernel()
    handle = kernel.OpenProcess(_QUERY, False, int(pid))
    if not handle:
        return None
    try:
        creation, exit_code, kernel_time, user_time = (wintypes.FILETIME() for _ in range(4))
        if not kernel.GetProcessTimes(
            handle, ctypes.byref(creation), ctypes.byref(exit_code),
            ctypes.byref(kernel_time), ctypes.byref(user_time),
        ):
            return None
        return (creation.dwHighDateTime << 32) | creation.dwLowDateTime
    finally:
        kernel.CloseHandle(handle)


def _matches(kernel, handle, target: str) -> bool:
    buffer = ctypes.create_unicode_buffer(32768)
    length = wintypes.DWORD(len(buffer))
    return bool(kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length))) and (
        os.path.normcase(os.path.realpath(buffer.value)) == target
    )


def runtime_pids(executable: Path) -> list[int]:
    kernel = _kernel()
    enum = ctypes.WinDLL('psapi', use_last_error=True).EnumProcesses
    enum.argtypes = (ctypes.POINTER(wintypes.DWORD), wintypes.DWORD, ctypes.POINTER(wintypes.DWORD))
    for capacity in (4096, 16384, 65536):
        pids, size = (wintypes.DWORD * capacity)(), wintypes.DWORD()
        if not enum(pids, ctypes.sizeof(pids), ctypes.byref(size)):
            return []
        if size.value < ctypes.sizeof(pids):
            break
    else:
        return []  # An incomplete scan cannot prove the process is unique.
    target = os.path.normcase(os.path.realpath(executable))
    found = []
    for pid in pids[:size.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = kernel.OpenProcess(_QUERY, False, pid)
        if handle:
            try:
                if _matches(kernel, handle, target):
                    found.append(pid)
            finally:
                kernel.CloseHandle(handle)
    return found


def terminate_pid(pid: int, timeout_s: float, *, expected_executable: Path) -> bool:
    """Check and stop the executable using one process handle to avoid PID reuse."""
    kernel = _kernel()
    handle = kernel.OpenProcess(_QUERY | _TERMINATE | _SYNCHRONIZE, False, pid)
    if not handle:
        return not process_alive(pid)
    try:
        if not _matches(kernel, handle, os.path.normcase(os.path.realpath(expected_executable))):
            return False
        kernel.TerminateProcess(handle, 1)
        return kernel.WaitForSingleObject(handle, int(timeout_s * 1000)) == 0
    finally:
        kernel.CloseHandle(handle)
