"""Deterministic process and scratch-directory handling for the acceptance tests.

These modules start detached supervisors and pollers that write into a temporary state directory. Two properties of
the machine, not of the behaviour under test, made the same runs intermittent:

* a fresh interpreter importing off a busy disk can need longer than a fixed few seconds before it writes its first
  marker, so the wait is bounded but load-tolerant and ends early if the process is gone;
* a terminated process releases its file handles a moment after its process object signals, so a directory removed
  immediately after a kill can fail with WinError 32 on a half-written `.campaign-supervision.<rand>.tmp`.

The waits below are bounded, and the removal retries only a sharing violation, for a directory whose holders are
processes the caller already killed and reaped.

Shutdown latency bounds are timed from the moment the `shutdown` command returns, not from when it was launched. The
command is a fresh interpreter that makes several fsync'd writes (outage ledger, ownership, heartbeat), and one such
write on this hard disk measured 1.2 s under the live collector's load, so a FULL run saw a 3.9 s total for a poller
that woke in under 0.1 s. Ownership flips inside that command and a running poller re-reads it every 0.2 s, so the
behaviour under test (no sleeping out the 30 s cadence or the in-flight poll) starts once the request is persisted.
The bounds themselves are unchanged, and the command's own duration is reported in each failure message.
"""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

MARKER_TIMEOUT_SECONDS = 60.0
REMOVAL_TIMEOUT_SECONDS = 5.0


def wait_for_file(path: Path, *, timeout: float = MARKER_TIMEOUT_SECONDS,
                  alive: Callable[[], bool] | None = None) -> bool:
    """Wait for a child's marker without assuming how fast a cold interpreter starts on this disk."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.is_file():
            return True
        if alive is not None and not alive():
            return path.is_file()
        time.sleep(0.05)
    return path.is_file()


def join(process: subprocess.Popen, timeout: float = 10.0) -> None:
    """Terminate and reap a child so its handles are released before the state directory is removed."""
    if process.poll() is None:
        try:
            process.kill()
        except OSError:
            pass
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        pass


def remove_tree(directory: Path, *, timeout: float = REMOVAL_TIMEOUT_SECONDS) -> None:
    """Remove a scratch directory whose only holders are processes the caller already killed and reaped."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            shutil.rmtree(directory)
            return
        except FileNotFoundError:
            return
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.05)
